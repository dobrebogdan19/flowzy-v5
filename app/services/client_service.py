"""
FlowzyAI v5.0 - Client Service
Handles client management, folder sync, and configuration
"""

import json
import secrets
from pathlib import Path
from typing import Optional, List
from datetime import datetime
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Client
from app.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


class ClientService:
    """
    Service for managing clients.
    Handles:
    - Loading clients from database
    - Syncing folders to database (auto-discovery)
    - CRUD operations
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def get_client(self, client_id: str) -> Optional[Client]:
        """Get a client by ID"""
        result = await self.db.execute(
            select(Client).where(Client.client_id == client_id)
        )
        return result.scalar_one_or_none()
    
    async def get_active_client(self, client_id: str) -> Optional[Client]:
        """Get an active client by ID"""
        result = await self.db.execute(
            select(Client).where(
                Client.client_id == client_id,
                Client.active == True
            )
        )
        return result.scalar_one_or_none()
    
    async def get_all_clients(self, active_only: bool = True) -> List[Client]:
        """Get all clients"""
        query = select(Client)
        if active_only:
            query = query.where(Client.active == True)
        query = query.order_by(Client.business_name)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def create_client(self, client_data: dict) -> Client:
        """Create a new client"""
        client = Client(
            client_id=client_data["client_id"],
            business_name=client_data.get("business_name", "Business"),
            business_type=client_data.get("business_type", "general"),
            vertical=client_data.get("vertical"),
            bot_name=client_data.get("bot_name", "Asistent"),
            plan=client_data.get("plan", "starter"),
            active=client_data.get("active", True),
            contact=client_data.get("contact", {}),
            schedule=client_data.get("schedule"),
            widget_config=client_data.get("widget_config", {}),
            email_config=client_data.get("email_config"),
            email_template=client_data.get("email_template"),
            calendar_config=client_data.get("calendar_config"),
            knowledge_base=client_data.get("knowledge_base", ""),
            service_durations=client_data.get("service_durations"),
            slot_duration_minutes=client_data.get("slot_duration_minutes")
        )
        
        self.db.add(client)
        await self.db.flush()
        
        logger.info(f"✅ [{client.client_id}] Created client")
        return client
    
    async def update_client(self, client_id: str, updates: dict) -> Optional[Client]:
        """Update a client"""
        client = await self.get_client(client_id)
        if not client:
            return None
        
        for key, value in updates.items():
            if hasattr(client, key):
                setattr(client, key, value)
        
        client.updated_at = datetime.utcnow()
        await self.db.flush()
        
        logger.info(f"✅ [{client_id}] Updated client")
        return client
    
    async def update_last_activity(self, client_id: str):
        """Update client's last activity timestamp"""
        await self.db.execute(
            update(Client)
            .where(Client.client_id == client_id)
            .values(last_activity=datetime.utcnow())
        )
    
    async def sync_from_folders(self) -> dict:
        """
        Sync clients from folder structure to database.
        
        This is the magic function that allows you to:
        1. Create a folder in clients/{client_id}/
        2. Add config.json and knowledge.txt
        3. Server automatically detects and adds to DB
        
        Returns:
            dict with counts of created, updated, skipped clients
        """
        clients_path = Path(settings.CLIENTS_PATH)
        
        if not clients_path.exists():
            clients_path.mkdir(parents=True, exist_ok=True)
            logger.warning("Created clients directory")
            return {"created": 0, "updated": 0, "skipped": 0, "errors": 0}
        
        stats = {"created": 0, "updated": 0, "skipped": 0, "errors": 0}
        
        for folder in clients_path.iterdir():
            if not folder.is_dir():
                continue
            
            client_id = folder.name
            config_file = folder / "config.json"
            knowledge_file = folder / "knowledge.txt"
            
            # Skip if no config.json
            if not config_file.exists():
                logger.debug(f"Skipping {client_id}: no config.json")
                stats["skipped"] += 1
                continue
            
            try:
                # Load config
                with open(config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                
                # Load knowledge base
                knowledge = ""
                if knowledge_file.exists():
                    with open(knowledge_file, 'r', encoding='utf-8') as f:
                        knowledge = f.read()
                
                # Check if client exists in DB
                existing = await self.get_client(client_id)
                
                if existing:
                    # Update existing client
                    updates = {
                        "business_name": config.get("business_name", existing.business_name),
                        "business_type": config.get("business_type", existing.business_type),
                        "vertical": config.get("vertical", existing.vertical),
                        "bot_name": config.get("bot_name", existing.bot_name),
                        "plan": config.get("plan", existing.plan),
                        "active": config.get("active", existing.active),
                        "contact": config.get("contact", existing.contact),
                        "schedule": config.get("schedule", existing.schedule),
                        "widget_config": config.get("widget_config", existing.widget_config),
                        "email_config": config.get("email_config", existing.email_config),
                        "email_template": config.get("email_template", existing.email_template),
                        "calendar_config": config.get("calendar_config", existing.calendar_config),
                        "knowledge_base": knowledge or existing.knowledge_base,
                        "service_durations": config.get("service_durations", existing.service_durations),
                        "slot_duration_minutes": config.get("slot_duration_minutes", existing.slot_duration_minutes)
                    }
                    # Backfill a key for clients that predate api_key, without
                    # ever overwriting one that already exists.
                    if not existing.api_key:
                        updates["api_key"] = secrets.token_urlsafe(32)
                    await self.update_client(client_id, updates)
                    stats["updated"] += 1
                    logger.info(f"🔄 Updated client from folder: {client_id}")
                else:
                    # Create new client
                    config["client_id"] = client_id
                    config["knowledge_base"] = knowledge
                    await self.create_client(config)
                    stats["created"] += 1
                    logger.info(f"✨ Created client from folder: {client_id}")
                    
            except json.JSONDecodeError as e:
                logger.error(f"❌ Invalid JSON in {client_id}/config.json: {e}")
                stats["errors"] += 1
            except Exception as e:
                logger.error(f"❌ Error syncing {client_id}: {e}")
                stats["errors"] += 1
        
        return stats
    
    async def validate_client_config(self, client_id: str) -> dict:
        """
        Validate a client's configuration.
        Returns dict with validation results and warnings.
        """
        client = await self.get_client(client_id)
        
        if not client:
            return {"valid": False, "errors": ["Client not found"], "warnings": []}
        
        errors = []
        warnings = []
        
        # Required fields
        if not client.business_name:
            errors.append("business_name is required")
        if not client.bot_name:
            warnings.append("bot_name is empty, using default")
        
        # Plan-specific validation
        if client.plan in ["professional", "business"]:
            if not client.schedule:
                warnings.append("schedule not set, using default 9-18 Mon-Fri")
            if not client.email_config:
                warnings.append("email_config not set, email confirmations disabled")
        
        # Knowledge base
        if not client.knowledge_base or len(client.knowledge_base) < 100:
            warnings.append("knowledge_base is short, AI responses may be generic")
        
        # Widget config
        if not client.widget_config:
            warnings.append("widget_config not set, using defaults")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "client_id": client_id,
            "plan": client.plan
        }


async def sync_clients_on_startup(db: AsyncSession) -> dict:
    """
    Convenience function to sync clients during app startup.
    """
    service = ClientService(db)
    return await service.sync_from_folders()
