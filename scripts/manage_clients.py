#!/usr/bin/env python3
"""
FlowzyAI v5.0 - Client Management Script
Manage clients from command line

Usage:
    python scripts/manage_clients.py list                      # List all clients
    python scripts/manage_clients.py show <client_id>          # Show client details
    python scripts/manage_clients.py activate <client_id>      # Activate client
    python scripts/manage_clients.py deactivate <client_id>    # Deactivate client
    python scripts/manage_clients.py upgrade <client_id> professional  # Upgrade plan
    python scripts/manage_clients.py stats <client_id>         # Show client stats
    python scripts/manage_clients.py sync                      # Sync from folders
"""

import asyncio
import argparse
import sys
from pathlib import Path
from datetime import datetime, timezone

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import AsyncSessionLocal, init_db, get_db_session
from app.models import Client, Appointment, Usage, AppointmentStatus
from app.services import ClientService, sync_clients_on_startup
from sqlalchemy import select, func


async def list_clients(show_inactive: bool = False):
    """List all clients"""
    print("\n📋 CLIENT LIST")
    print("=" * 80)
    
    async with AsyncSessionLocal() as session:
        query = select(Client).order_by(Client.created_at.desc())
        if not show_inactive:
            query = query.where(Client.active == True)
        
        result = await session.execute(query)
        clients = result.scalars().all()
        
        if not clients:
            print("No clients found")
            return
        
        print(f"\n{'ID':<20} {'Business':<25} {'Plan':<12} {'Active':<8} {'Last Activity'}")
        print("-" * 80)
        
        for c in clients:
            status = "✅" if c.active else "❌"
            last = c.last_activity.strftime("%Y-%m-%d") if c.last_activity else "Never"
            print(f"{c.client_id:<20} {c.business_name[:24]:<25} {c.plan:<12} {status:<8} {last}")
        
        print(f"\nTotal: {len(clients)} client(s)")


async def show_client(client_id: str):
    """Show detailed client information"""
    async with AsyncSessionLocal() as session:
        service = ClientService(session)
        client = await service.get_client(client_id)
        
        if not client:
            print(f"❌ Client not found: {client_id}")
            return
        
        print("\n" + "=" * 60)
        print(f"📊 CLIENT: {client.client_id}")
        print("=" * 60)
        
        print(f"\n🏢 Business: {client.business_name} ({client.business_type})")
        print(f"   Bot: {client.bot_name}")
        print(f"   Plan: {client.plan.upper()} | Features: {', '.join(client.features)}")
        print(f"   Active: {'Yes ✅' if client.active else 'No ❌'}")
        
        if client.contact:
            print(f"\n📞 Contact: {client.contact.get('phone', 'N/A')} | {client.contact.get('email', 'N/A')}")
        
        # Get current usage
        period = datetime.now(timezone.utc).strftime("%Y-%m")
        result = await session.execute(
            select(Usage).where(Usage.client_id == client_id, Usage.period == period)
        )
        usage = result.scalar_one_or_none()
        
        if usage:
            print(f"\n📊 Usage ({period}):")
            print(f"   Messages: {usage.messages_count}/{client.message_limit}")
            print(f"   Appointments: {usage.appointments_count}")
            print(f"   Emails: {usage.emails_count}")
        
        # Get appointment count
        apt_count = await session.execute(
            select(func.count(Appointment.id)).where(Appointment.client_id == client_id)
        )
        print(f"\n📅 Total Appointments: {apt_count.scalar()}")


async def activate_client(client_id: str):
    """Activate a client"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Client).where(Client.client_id == client_id)
        )
        client = result.scalar_one_or_none()
        
        if not client:
            print(f"❌ Client not found: {client_id}")
            return
        
        client.active = True
        await session.commit()
        print(f"✅ Client {client_id} activated")


async def deactivate_client(client_id: str):
    """Deactivate a client"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Client).where(Client.client_id == client_id)
        )
        client = result.scalar_one_or_none()
        
        if not client:
            print(f"❌ Client not found: {client_id}")
            return
        
        client.active = False
        await session.commit()
        print(f"✅ Client {client_id} deactivated")


async def upgrade_client(client_id: str, new_plan: str):
    """Upgrade client plan"""
    valid_plans = ["starter", "professional", "business"]
    
    if new_plan not in valid_plans:
        print(f"❌ Invalid plan: {new_plan}")
        print(f"   Valid plans: {', '.join(valid_plans)}")
        return
    
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Client).where(Client.client_id == client_id)
        )
        client = result.scalar_one_or_none()
        
        if not client:
            print(f"❌ Client not found: {client_id}")
            return
        
        old_plan = client.plan
        client.plan = new_plan
        await session.commit()
        
        print(f"✅ Client {client_id} upgraded: {old_plan} → {new_plan}")


async def sync_clients():
    """Sync clients from folder structure"""
    print("\n🔄 Syncing clients from folders...")
    
    async with get_db_session() as session:
        stats = await sync_clients_on_startup(session)
        
        print(f"✅ Sync complete!")
        print(f"   Created: {stats['created']}")
        print(f"   Updated: {stats['updated']}")


async def main():
    parser = argparse.ArgumentParser(description="FlowzyAI Client Management")
    subparsers = parser.add_subparsers(dest="command", help="Command")
    
    # List
    list_parser = subparsers.add_parser("list", help="List all clients")
    list_parser.add_argument("--all", action="store_true", help="Include inactive")
    
    # Show
    show_parser = subparsers.add_parser("show", help="Show client details")
    show_parser.add_argument("client_id", help="Client ID")
    
    # Activate/Deactivate
    subparsers.add_parser("activate", help="Activate client").add_argument("client_id")
    subparsers.add_parser("deactivate", help="Deactivate client").add_argument("client_id")
    
    # Upgrade
    upgrade_parser = subparsers.add_parser("upgrade", help="Upgrade client plan")
    upgrade_parser.add_argument("client_id", help="Client ID")
    upgrade_parser.add_argument("plan", help="New plan (starter/professional/business)")
    
    # Sync
    subparsers.add_parser("sync", help="Sync clients from folders")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    await init_db()
    
    if args.command == "list":
        await list_clients(show_inactive=args.all)
    elif args.command == "show":
        await show_client(args.client_id)
    elif args.command == "activate":
        await activate_client(args.client_id)
    elif args.command == "deactivate":
        await deactivate_client(args.client_id)
    elif args.command == "upgrade":
        await upgrade_client(args.client_id, args.plan)
    elif args.command == "sync":
        await sync_clients()


if __name__ == "__main__":
    asyncio.run(main())
