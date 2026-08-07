#!/usr/bin/env python3
"""
FlowzyAI v5.0 - Database Backup Script
Creates backups of the database and optionally uploads to cloud storage

Usage:
    python scripts/backup_db.py                    # Create local backup
    python scripts/backup_db.py --compress         # Create compressed backup
    python scripts/backup_db.py --keep 7           # Keep only last 7 backups
    python scripts/backup_db.py --export clients   # Export specific table to JSON
"""

import asyncio
import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import get_settings
from app.database import AsyncSessionLocal, init_db
from app.models import Client, Appointment, Usage
from sqlalchemy import select

settings = get_settings()


# =============================================================================
# BACKUP FUNCTIONS
# =============================================================================

def create_backup_dir() -> Path:
    """Ensure backup directory exists"""
    backup_dir = Path(settings.BACKUP_PATH)
    backup_dir.mkdir(exist_ok=True)
    return backup_dir


def get_timestamp() -> str:
    """Get formatted timestamp for backup filename"""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def backup_sqlite(compress: bool = False) -> Path:
    """
    Create backup of SQLite database
    
    Args:
        compress: Whether to compress the backup
    
    Returns:
        Path to backup file
    """
    if not settings.DATABASE_URL.startswith("sqlite"):
        print("⚠️  Not using SQLite, use pg_dump for PostgreSQL")
        return None
    
    # Get source database path
    db_path = settings.DATABASE_URL.replace("sqlite:///", "")
    db_path = Path(db_path)
    
    if not db_path.exists():
        print(f"❌ Database not found: {db_path}")
        return None
    
    # Create backup
    backup_dir = create_backup_dir()
    timestamp = get_timestamp()
    
    if compress:
        backup_file = backup_dir / f"flowzy_backup_{timestamp}.db.gz"
        import gzip
        with open(db_path, 'rb') as f_in:
            with gzip.open(backup_file, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
    else:
        backup_file = backup_dir / f"flowzy_backup_{timestamp}.db"
        shutil.copy2(db_path, backup_file)
    
    print(f"✅ Backup created: {backup_file}")
    print(f"   Size: {backup_file.stat().st_size / 1024:.1f} KB")
    
    return backup_file


def cleanup_old_backups(keep: int = 7):
    """
    Remove old backups, keeping only the most recent ones
    
    Args:
        keep: Number of backups to keep
    """
    backup_dir = create_backup_dir()
    
    # Get all backup files sorted by modification time
    backups = sorted(
        backup_dir.glob("flowzy_backup_*"),
        key=lambda x: x.stat().st_mtime,
        reverse=True
    )
    
    if len(backups) <= keep:
        print(f"📁 {len(backups)} backup(s) found, keeping all")
        return
    
    # Remove old backups
    removed = 0
    for backup in backups[keep:]:
        backup.unlink()
        removed += 1
    
    print(f"🗑️  Removed {removed} old backup(s), kept {keep}")


async def export_to_json(table_name: str) -> Path:
    """
    Export a table to JSON format
    
    Args:
        table_name: Name of table to export (clients, appointments, usages)
    
    Returns:
        Path to JSON file
    """
    await init_db()
    
    backup_dir = create_backup_dir()
    timestamp = get_timestamp()
    json_file = backup_dir / f"{table_name}_{timestamp}.json"
    
    async with AsyncSessionLocal() as session:
        if table_name == "clients":
            result = await session.execute(select(Client))
            data = [c.to_dict() for c in result.scalars().all()]
        elif table_name == "appointments":
            result = await session.execute(select(Appointment))
            data = [a.to_dict() for a in result.scalars().all()]
        elif table_name == "usages":
            result = await session.execute(select(Usage))
            data = [u.to_dict() for u in result.scalars().all()]
        else:
            print(f"❌ Unknown table: {table_name}")
            print("   Available: clients, appointments, usages")
            return None
    
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    
    print(f"✅ Exported {len(data)} records to: {json_file}")
    return json_file


async def full_export() -> Path:
    """
    Export entire database to JSON
    
    Returns:
        Path to JSON file
    """
    await init_db()
    
    backup_dir = create_backup_dir()
    timestamp = get_timestamp()
    json_file = backup_dir / f"flowzy_full_export_{timestamp}.json"
    
    export_data = {
        "export_date": datetime.now(timezone.utc).isoformat(),
        "version": settings.APP_VERSION,
        "clients": [],
        "appointments": [],
        "usages": []
    }
    
    async with AsyncSessionLocal() as session:
        # Export clients
        result = await session.execute(select(Client))
        export_data["clients"] = [c.to_dict() for c in result.scalars().all()]
        
        # Export appointments
        result = await session.execute(select(Appointment))
        export_data["appointments"] = [a.to_dict() for a in result.scalars().all()]
        
        # Export usages
        result = await session.execute(select(Usage))
        export_data["usages"] = [u.to_dict() for u in result.scalars().all()]
    
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(export_data, f, ensure_ascii=False, indent=2, default=str)
    
    print(f"✅ Full export complete: {json_file}")
    print(f"   Clients: {len(export_data['clients'])}")
    print(f"   Appointments: {len(export_data['appointments'])}")
    print(f"   Usages: {len(export_data['usages'])}")
    
    return json_file


def list_backups():
    """List all existing backups"""
    backup_dir = create_backup_dir()
    
    backups = sorted(
        backup_dir.glob("flowzy_*"),
        key=lambda x: x.stat().st_mtime,
        reverse=True
    )
    
    if not backups:
        print("📁 No backups found")
        return
    
    print(f"\n📁 Backups in {backup_dir}:\n")
    print(f"{'Filename':<45} {'Size':<12} {'Date'}")
    print("-" * 70)
    
    for backup in backups:
        size = backup.stat().st_size / 1024
        mtime = datetime.fromtimestamp(backup.stat().st_mtime)
        print(f"{backup.name:<45} {size:>8.1f} KB   {mtime:%Y-%m-%d %H:%M}")


# =============================================================================
# MAIN
# =============================================================================

async def main():
    parser = argparse.ArgumentParser(description="FlowzyAI Database Backup")
    parser.add_argument("--compress", action="store_true", help="Compress backup with gzip")
    parser.add_argument("--keep", type=int, default=7, help="Number of backups to keep")
    parser.add_argument("--export", type=str, help="Export table to JSON (clients/appointments/usages)")
    parser.add_argument("--full-export", action="store_true", help="Export entire database to JSON")
    parser.add_argument("--list", action="store_true", help="List existing backups")
    parser.add_argument("--cleanup", action="store_true", help="Only cleanup old backups")
    
    args = parser.parse_args()
    
    print("\n" + "=" * 60)
    print("💾 FlowzyAI - Database Backup")
    print("=" * 60)
    
    if args.list:
        list_backups()
        return
    
    if args.cleanup:
        cleanup_old_backups(args.keep)
        return
    
    if args.export:
        await export_to_json(args.export)
        return
    
    if args.full_export:
        await full_export()
        return
    
    # Default: create backup
    backup_sqlite(compress=args.compress)
    cleanup_old_backups(args.keep)
    
    print("\n✅ Backup complete!")


if __name__ == "__main__":
    asyncio.run(main())
