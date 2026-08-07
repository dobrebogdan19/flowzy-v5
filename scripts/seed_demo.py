#!/usr/bin/env python3
"""
FlowzyAI v5.0 - Database Seed Script
Creates demo clients for testing and presentations

Usage:
    python scripts/seed_demo.py              # Create all demo clients
    python scripts/seed_demo.py --clean      # Delete demo clients first
    python scripts/seed_demo.py --client demo_salon  # Create specific client
"""

import asyncio
import argparse
import sys
from pathlib import Path
from datetime import datetime, timedelta, date, time, timezone

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import AsyncSessionLocal, init_db
from app.models import Client, Appointment, Usage, AppointmentStatus
from sqlalchemy import select, delete


# =============================================================================
# DEMO DATA
# =============================================================================

DEMO_CLIENTS = {
    "demo_salon": {
        "business_name": "Salon Bella Demo",
        "business_type": "beauty",
        "bot_name": "Sofia",
        "plan": "professional",
        "contact": {
            "phone": "0722 000 001",
            "email": "demo@bellasalon.ro",
            "address": "Str. Demo 123, București"
        },
        "schedule": {
            "monday": {"start": 9, "end": 18},
            "tuesday": {"start": 9, "end": 18},
            "wednesday": {"start": 9, "end": 18},
            "thursday": {"start": 9, "end": 18},
            "friday": {"start": 9, "end": 17},
            "saturday": {"start": 10, "end": 14},
            "sunday": None
        },
        "widget_config": {
            "primary_color": "#ec4899",
            "bot_avatar": "💇‍♀️",
            "welcome_message": "Bună! Sunt Sofia, asistenta virtuală Salon Bella. 💜 Cu ce te pot ajuta?"
        },
        "knowledge_base": """
🏠 SALON BELLA - DEMO

📍 SERVICII ȘI PREȚURI:

TUNS:
• Tuns damă - 80 RON (45 min)
• Tuns bărbați - 50 RON (30 min)
• Tuns copii - 40 RON (20 min)

VOPSIT:
• Vopsit simplu - 150 RON (90 min)
• Vopsit cu reflexe - 200 RON (120 min)
• Balayage - 300 RON (180 min)

COAFAT:
• Coafat simplu - 80 RON (45 min)
• Coafat ocazie - 150 RON (60 min)
• Coafat mireasă - 300 RON (90 min)

MANICHIURĂ:
• Manichiură simplă - 50 RON (30 min)
• Manichiură gel - 100 RON (60 min)
• Pedichiură - 80 RON (45 min)

⏰ PROGRAM:
Luni - Vineri: 09:00 - 18:00
Sâmbătă: 10:00 - 14:00
Duminică: Închis

📞 CONTACT:
Tel: 0722 000 001
Email: demo@bellasalon.ro
Adresă: Str. Demo 123, București
"""
    },
    
    "demo_clinic": {
        "business_name": "Clinica Derma Demo",
        "business_type": "medical",
        "bot_name": "Ana",
        "plan": "professional",
        "contact": {
            "phone": "0722 000 002",
            "email": "demo@dermaclinic.ro",
            "address": "Bd. Sănătății 45, București"
        },
        "schedule": {
            "monday": {"start": 8, "end": 17},
            "tuesday": {"start": 8, "end": 17},
            "wednesday": {"start": 8, "end": 17},
            "thursday": {"start": 8, "end": 17},
            "friday": {"start": 8, "end": 15},
            "saturday": None,
            "sunday": None
        },
        "widget_config": {
            "primary_color": "#0ea5e9",
            "bot_avatar": "🏥",
            "welcome_message": "Bună ziua! Sunt Ana, asistenta virtuală Clinica Derma. Cu ce vă pot ajuta?"
        },
        "knowledge_base": """
🏥 CLINICA DERMA - DEMO

📋 SERVICII ȘI PREȚURI:

CONSULTAȚII:
• Consultație dermatologică - 200 RON (30 min)
• Consultație control - 150 RON (20 min)
• Dermatoscopie - 100 RON (15 min)

TRATAMENTE:
• Tratament acnee - 300 RON (45 min)
• Peeling chimic - 250 RON (30 min)
• Mezoterapie facială - 400 RON (45 min)
• Tratament laser - 500 RON (30 min)

ESTETICĂ:
• Botox - 800 RON (30 min)
• Acid hialuronic - 1000 RON (45 min)
• Lifting non-chirurgical - 1500 RON (60 min)

⏰ PROGRAM:
Luni - Joi: 08:00 - 17:00
Vineri: 08:00 - 15:00
Weekend: Închis

👨‍⚕️ MEDICI:
Dr. Maria Popescu - Dermatologie
Dr. Ion Ionescu - Estetică

📞 CONTACT:
Tel: 0722 000 002
Email: demo@dermaclinic.ro
"""
    },
    
    "demo_starter": {
        "business_name": "Cafenea Demo",
        "business_type": "food",
        "bot_name": "Barista Bot",
        "plan": "starter",
        "contact": {
            "phone": "0722 000 003",
            "email": "demo@cafenea.ro",
            "address": "Str. Cafelei 7, București"
        },
        "widget_config": {
            "primary_color": "#78350f",
            "bot_avatar": "☕",
            "welcome_message": "Bună! Sunt Barista Bot. Cu ce te pot ajuta azi? ☕"
        },
        "knowledge_base": """
☕ CAFENEA DEMO - STARTER PLAN

📋 MENIU:

CAFEA:
• Espresso - 8 RON
• Cappuccino - 12 RON
• Latte - 14 RON
• Americano - 10 RON
• Flat White - 14 RON

BĂUTURI RECI:
• Ice Coffee - 16 RON
• Frappe - 18 RON
• Cold Brew - 16 RON

DESERTURI:
• Cheesecake - 22 RON
• Brownie - 18 RON
• Croissant - 12 RON

⏰ PROGRAM:
Luni - Vineri: 07:00 - 21:00
Sâmbătă - Duminică: 08:00 - 22:00

📍 Str. Cafelei 7, București

NOTĂ: Pentru planul Starter, programările se fac telefonic la 0722 000 003.
"""
    }
}


# =============================================================================
# SEED FUNCTIONS
# =============================================================================

async def create_demo_client(session, client_id: str, data: dict) -> Client:
    """Create a single demo client"""
    client = Client(
        client_id=client_id,
        business_name=data["business_name"],
        business_type=data["business_type"],
        bot_name=data["bot_name"],
        plan=data["plan"],
        active=True,
        contact=data["contact"],
        schedule=data.get("schedule"),
        widget_config=data["widget_config"],
        knowledge_base=data["knowledge_base"]
    )
    
    session.add(client)
    await session.flush()
    
    print(f"  ✅ Created client: {client_id} ({data['plan']})")
    return client


async def create_demo_appointments(session, client: Client, count: int = 5):
    """Create demo appointments for a client"""
    if "calendar" not in client.features:
        print(f"  ⏭️  Skipping appointments for {client.client_id} (no calendar)")
        return
    
    services = ["Consultație", "Tratament", "Control"]
    names = ["Ana Popescu", "Ion Ionescu", "Maria Georgescu", "Andrei Popa", "Elena Dumitrescu"]
    
    today = date.today()
    
    for i in range(count):
        apt = Appointment(
            appointment_id=Appointment.generate_id(),
            client_id=client.client_id,
            customer_name=names[i % len(names)],
            customer_email=f"demo{i}@example.ro",
            customer_phone=f"072200000{i}",
            service=services[i % len(services)],
            appointment_date=today + timedelta(days=i + 1),
            appointment_time=time(10 + i, 0),
            status=AppointmentStatus.CONFIRMED.value
        )
        session.add(apt)
    
    await session.flush()
    print(f"  📅 Created {count} appointments for {client.client_id}")


async def create_demo_usage(session, client: Client):
    """Create demo usage data for a client"""
    usage = Usage(
        client_id=client.client_id,
        period=datetime.now(timezone.utc).strftime("%Y-%m"),
        messages_count=42,
        appointments_count=5,
        emails_count=5
    )
    session.add(usage)
    await session.flush()
    print(f"  📊 Created usage for {client.client_id}")


async def clean_demo_data(session):
    """Delete all demo data"""
    print("\n🗑️  Cleaning demo data...")
    
    for client_id in DEMO_CLIENTS.keys():
        await session.execute(delete(Appointment).where(Appointment.client_id == client_id))
        await session.execute(delete(Usage).where(Usage.client_id == client_id))
        await session.execute(delete(Client).where(Client.client_id == client_id))
    
    await session.commit()
    print("  ✅ Demo data cleaned")


async def seed_all(clean: bool = False, specific_client: str = None):
    """Main seeding function"""
    print("\n" + "=" * 60)
    print("🌱 FlowzyAI - Database Seeder")
    print("=" * 60)
    
    await init_db()
    
    async with AsyncSessionLocal() as session:
        if clean:
            await clean_demo_data(session)
        
        clients_to_create = DEMO_CLIENTS
        if specific_client:
            if specific_client not in DEMO_CLIENTS:
                print(f"❌ Unknown client: {specific_client}")
                print(f"   Available: {', '.join(DEMO_CLIENTS.keys())}")
                return
            clients_to_create = {specific_client: DEMO_CLIENTS[specific_client]}
        
        print(f"\n📦 Creating {len(clients_to_create)} demo client(s)...\n")
        
        for client_id, data in clients_to_create.items():
            # Check if exists
            existing = await session.execute(
                select(Client).where(Client.client_id == client_id)
            )
            if existing.scalar_one_or_none():
                print(f"  ⏭️  Skipping {client_id} (already exists)")
                continue
            
            client = await create_demo_client(session, client_id, data)
            await create_demo_appointments(session, client)
            await create_demo_usage(session, client)
        
        await session.commit()
    
    print("\n" + "=" * 60)
    print("✅ Seeding complete!")
    print("=" * 60)
    print("\n📍 Test URLs:")
    for client_id in clients_to_create.keys():
        print(f"   http://localhost:8000/demo/{client_id}")
    print()


# =============================================================================
# MAIN
# =============================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed FlowzyAI database with demo data")
    parser.add_argument("--clean", action="store_true", help="Clean existing demo data first")
    parser.add_argument("--client", type=str, help="Seed only specific client")
    
    args = parser.parse_args()
    
    asyncio.run(seed_all(clean=args.clean, specific_client=args.client))
