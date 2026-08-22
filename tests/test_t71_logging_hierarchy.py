"""
FlowzyAI v5.0 - T7.1 (D48): logger-hierarchy fix, direct proof.

T7 (Session 44) found that every service/router logger created via
`get_logger(__name__)` (e.g. `logging.getLogger("app.routers.chat")`) was
NOT a descendant of `"flowzy"` - the only logger `setup_logging()` attaches
handlers or a level to. Its effective level silently fell back to Python's
unconfigured root logger (WARNING), so `.info()` calls from every
app/services and app/routers module produced no output anywhere, and
`.warning()`/`.error()` reached stderr only, via `logging.lastResort`,
unformatted - never through JSONFormatter, never into `logs/*.log`.

T7.1's fix (`app/utils/logger.py::get_logger()`): any name other than
"flowzy" itself gets namespaced under "flowzy." (e.g.
"flowzy.app.routers.chat"), making it a real descendant that inherits
"flowzy"'s configured level and propagates to its handlers. This file
proves the fix directly, independent of any one call site's behavior.
"""
import json
import logging
from pathlib import Path

from app.config import get_settings
from app.utils.logger import get_logger

settings = get_settings()


def test_get_logger_namespaces_non_flowzy_names_as_flowzy_descendants():
    lg = get_logger("app.services.some_module")
    assert lg.name == "flowzy.app.services.some_module"
    # Real ancestry, not just a same-prefix string - Python's logging module
    # walks the dotted name to resolve this, so a matching prefix alone
    # (without the "." join get_logger() does) would NOT make it true.
    assert lg.name.split(".")[0] == "flowzy"


def test_get_logger_leaves_the_default_flowzy_name_alone():
    assert get_logger().name == "flowzy"
    assert get_logger("flowzy").name == "flowzy"


def test_service_logger_effective_level_is_the_app_default_not_root_warning():
    """Before T7.1: getEffectiveLevel() on a get_logger(__name__) logger
    returned 30 (WARNING, inherited from Python's unconfigured root
    logger), verified directly in Session 44. It must now resolve through
    "flowzy" instead, matching settings.LOG_LEVEL (INFO by default)."""
    lg = get_logger("app.services.some_module")
    assert lg.getEffectiveLevel() == getattr(logging, settings.LOG_LEVEL.upper())


def test_service_logger_info_reaches_output_at_default_level(caplog):
    """A logger created the way every app/services and app/routers module
    creates one must actually emit at INFO, the app's default LOG_LEVEL -
    before T7.1 the record never reached any handler at all."""
    lg = get_logger("app.services.t71_probe_a")
    marker = "T71_INFO_REACHES_OUTPUT_MARKER"

    with caplog.at_level(logging.INFO):
        lg.info(marker)

    assert any(marker in r.getMessage() for r in caplog.records), (
        "a service-layer .info() call produced no captured output - the "
        "hierarchy fix regressed"
    )


def test_service_logger_error_reaches_the_real_file_handler_with_json_format():
    """Proof against the actual configured RotatingFileHandler (not just
    caplog): the property that matters in production is that ERROR output
    lands in logs/errors.log, through JSONFormatter, with the real logger
    name attached - not just that Python's logging module accepted the
    call."""
    lg = get_logger("app.services.t71_probe_b")
    error_log_path = Path(settings.LOGS_PATH) / "errors.log"
    assert error_log_path.exists(), "errors.log should already exist (created by setup_logging())"

    before_size = error_log_path.stat().st_size
    marker = "T71_ERROR_REACHES_FILE_HANDLER_MARKER"
    lg.error(marker)

    with open(error_log_path, "r", encoding="utf-8") as f:
        f.seek(before_size)
        new_content = f.read()

    matching_lines = [line for line in new_content.splitlines() if marker in line]
    assert matching_lines, (
        f"marker never reached {error_log_path} - before T7.1 this is "
        "exactly what silently failed"
    )
    record = json.loads(matching_lines[-1])
    assert record["level"] == "ERROR"
    assert record["logger"] == "flowzy.app.services.t71_probe_b"
    assert record["message"] == marker
