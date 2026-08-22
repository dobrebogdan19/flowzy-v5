"""
FlowzyAI v5.0 - Structured Logging
Professional logging with file rotation, JSON format, and context
"""

import io
import logging
import logging.handlers
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any
import traceback

from app.config import get_settings

settings = get_settings()


class JSONFormatter(logging.Formatter):
    """
    JSON formatter for structured logging.
    Perfect for log aggregation tools (ELK, CloudWatch, etc.)
    """
    
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        # Add extra fields if present
        if hasattr(record, 'client_id'):
            log_data['client_id'] = record.client_id
        if hasattr(record, 'endpoint'):
            log_data['endpoint'] = record.endpoint
        if hasattr(record, 'session_id'):
            log_data['session_id'] = record.session_id
        if hasattr(record, 'request_id'):
            log_data['request_id'] = record.request_id
        if hasattr(record, 'duration_ms'):
            log_data['duration_ms'] = record.duration_ms
        if hasattr(record, 'error_type'):
            log_data['error_type'] = record.error_type
        
        # Add exception info if present
        if record.exc_info:
            log_data['exception'] = {
                'type': record.exc_info[0].__name__ if record.exc_info[0] else None,
                'message': str(record.exc_info[1]) if record.exc_info[1] else None,
                'traceback': traceback.format_exception(*record.exc_info) if record.exc_info[0] else None
            }
        
        return json.dumps(log_data, ensure_ascii=False)


class ColoredFormatter(logging.Formatter):
    """
    Colored formatter for console output.
    Makes development logs easier to read.
    """
    
    COLORS = {
        'DEBUG': '\033[36m',     # Cyan
        'INFO': '\033[32m',      # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',     # Red
        'CRITICAL': '\033[41m',  # Red background
    }
    RESET = '\033[0m'
    
    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, self.RESET)
        
        # Build message
        timestamp = datetime.now().strftime('%H:%M:%S')
        level = f"{color}{record.levelname:8}{self.RESET}"
        
        # Add context if present
        context = ""
        if hasattr(record, 'client_id'):
            context += f" [{record.client_id}]"
        if hasattr(record, 'endpoint'):
            context += f" {record.endpoint}"
        
        message = f"{timestamp} | {level} |{context} {record.getMessage()}"
        
        # Add exception if present
        if record.exc_info:
            message += f"\n{self.formatException(record.exc_info)}"
        
        return message


def setup_logging() -> logging.Logger:
    """
    Setup logging configuration.
    Returns the root logger.
    """
    # Create logs directory
    Path(settings.LOGS_PATH).mkdir(exist_ok=True)
    
    # Get root logger
    logger = logging.getLogger("flowzy")
    logger.setLevel(getattr(logging, settings.LOG_LEVEL.upper()))
    
    # Clear existing handlers
    logger.handlers.clear()
    
    # Console handler (colored for development)
    # Reconfigure stdout to UTF-8 so emoji don't crash on Windows (cp1252 default)
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass  # not available when stdout is redirected to a file
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)
    
    if settings.ENVIRONMENT == "development":
        console_handler.setFormatter(ColoredFormatter())
    else:
        console_handler.setFormatter(JSONFormatter())
    
    logger.addHandler(console_handler)
    
    # File handler with rotation
    file_handler = logging.handlers.RotatingFileHandler(
        filename=settings.LOG_FILE,
        maxBytes=settings.LOG_MAX_SIZE,
        backupCount=settings.LOG_BACKUP_COUNT,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(JSONFormatter())
    logger.addHandler(file_handler)
    
    # Error file handler (separate file for errors)
    error_handler = logging.handlers.RotatingFileHandler(
        filename=str(Path(settings.LOGS_PATH) / "errors.log"),
        maxBytes=settings.LOG_MAX_SIZE,
        backupCount=settings.LOG_BACKUP_COUNT,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(JSONFormatter())
    logger.addHandler(error_handler)
    
    return logger


def get_logger(name: str = "flowzy") -> logging.Logger:
    """
    Get a logger instance.

    Usage:
        logger = get_logger(__name__)
        logger.info("Message", extra={"client_id": "abc"})

    T7.1 (D48): `name` is `__name__` at nearly every call site — e.g.
    "app.routers.chat" — which is NOT a descendant of "flowzy", the only
    logger setup_logging() attaches handlers or a level to. An undecorated
    `logging.getLogger("app.routers.chat")` therefore resolved its
    effective level via the unconfigured root logger (WARNING), silently
    dropping every .info()/.debug() call before it reached any handler.
    Namespacing every non-"flowzy" name under "flowzy." makes it a real
    descendant, so it inherits "flowzy"'s level and propagates to its
    handlers - the fix is in routing, not in what any module logs.
    """
    if name and name != "flowzy" and not name.startswith("flowzy."):
        name = f"flowzy.{name}"
    return logging.getLogger(name)


class LogContext:
    """
    Context manager for adding context to log messages.
    
    Usage:
        with LogContext(client_id="abc", endpoint="/chat"):
            logger.info("Processing request")
    """
    
    def __init__(self, **kwargs):
        self.context = kwargs
        self.old_factory = None
    
    def __enter__(self):
        self.old_factory = logging.getLogRecordFactory()
        context = self.context
        
        def record_factory(*args, **kwargs):
            record = self.old_factory(*args, **kwargs)
            for key, value in context.items():
                setattr(record, key, value)
            return record
        
        logging.setLogRecordFactory(record_factory)
        return self
    
    def __exit__(self, *args):
        logging.setLogRecordFactory(self.old_factory)


# Initialize logging on module import
logger = setup_logging()
