#!/usr/bin/env python3
"""
FlowzyAI v5.0 - Usage Cleanup Script
Cleans old usage data and rate limit records

Usage:
    python scripts/cleanup_usage.py                    # Cleanup data older than 90 days
    python scripts/cleanup_usage.py --days 30         # Cleanup data older than 30 days
    python scripts/cleanup_usage.py --dry-run         # Show what would be deleted
    python scripts/cleanup_usage.py --reset-limits    # Reset all rate limits
"""

import asyncio
import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import AsyncSessionLocal, init_db
from app.models import Usage, RateLimit
from sqlalchemy import select, delete, func


# =============================================================================
# CLEANUP FUNCTIONS
# =============================================================================

async def get_usage_stats():
    """Get current usage statistics"""
    async with AsyncSessionLocal() as session:
        # Count usage records
        usage_count = await session.execute(select(func.count(Usage.id)))
        usage_count = usage_count.scalar()
        
        # Count rate limit records
        rate_count = await session.execute(select(func.count(RateLimit.id)))
        rate_count = rate_count.scalar()
        
        # Get oldest usage
        oldest = await session.execute(
            select(Usage.period).order_by(Usage.period.asc()).limit(1)
        )
        oldest_period = oldest.scalar()
        
        return {
            "usage_records": usage_count,
            "rate_limit_records": rate_count,
            "oldest_period": oldest_period
        }


async def cleanup_old_usage(days: int = 90, dry_run: bool = False):
    """
    Delete usage records older than specified days
    
    Args:
        days: Delete records older than this many days
        dry_run: If True, only show what would be deleted
    """
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
    cutoff_period = cutoff_date.strftime("%Y-%m")
    
    print(f"\n🔍 Looking for usage records before {cutoff_period}...")
    
    async with AsyncSessionLocal() as session:
        # Count records to delete
        count_result = await session.execute(
            select(func.count(Usage.id)).where(Usage.period < cutoff_period)
        )
        count = count_result.scalar()
        
        if count == 0:
            print("✅ No old usage records found")
            return
        
        print(f"   Found {count} record(s) to delete")
        
        if dry_run:
            print("   [DRY RUN] No changes made")
            return
        
        # Delete old records
        await session.execute(
            delete(Usage).where(Usage.period < cutoff_period)
        )
        await session.commit()
        
        print(f"✅ Deleted {count} old usage record(s)")


async def cleanup_rate_limits(dry_run: bool = False):
    """
    Delete all rate limit records (they're ephemeral)
    
    Args:
        dry_run: If True, only show what would be deleted
    """
    print("\n🔍 Cleaning rate limit records...")
    
    async with AsyncSessionLocal() as session:
        # Count records
        count_result = await session.execute(select(func.count(RateLimit.id)))
        count = count_result.scalar()
        
        if count == 0:
            print("✅ No rate limit records found")
            return
        
        print(f"   Found {count} record(s) to delete")
        
        if dry_run:
            print("   [DRY RUN] No changes made")
            return
        
        # Delete all rate limits
        await session.execute(delete(RateLimit))
        await session.commit()
        
        print(f"✅ Deleted {count} rate limit record(s)")


async def reset_monthly_usage(client_id: str = None, dry_run: bool = False):
    """
    Reset usage counters for current month
    
    Args:
        client_id: Specific client to reset, or None for all
        dry_run: If True, only show what would be reset
    """
    current_period = datetime.now(timezone.utc).strftime("%Y-%m")
    
    print(f"\n🔍 Resetting usage for period {current_period}...")
    
    async with AsyncSessionLocal() as session:
        query = select(Usage).where(Usage.period == current_period)
        
        if client_id:
            query = query.where(Usage.client_id == client_id)
        
        result = await session.execute(query)
        usages = result.scalars().all()
        
        if not usages:
            print("✅ No usage records found for current period")
            return
        
        print(f"   Found {len(usages)} record(s) to reset")
        
        if dry_run:
            for u in usages:
                print(f"   - {u.client_id}: {u.messages_count} msgs, {u.appointments_count} apts")
            print("   [DRY RUN] No changes made")
            return
        
        for usage in usages:
            usage.messages_count = 0
            usage.appointments_count = 0
            usage.emails_count = 0
        
        await session.commit()
        print(f"✅ Reset {len(usages)} usage record(s)")


async def show_usage_report():
    """Show detailed usage report"""
    print("\n📊 USAGE REPORT")
    print("=" * 60)
    
    async with AsyncSessionLocal() as session:
        # Get all usage grouped by period
        result = await session.execute(
            select(
                Usage.period,
                func.sum(Usage.messages_count).label("total_messages"),
                func.sum(Usage.appointments_count).label("total_appointments"),
                func.sum(Usage.emails_count).label("total_emails"),
                func.count(Usage.client_id).label("client_count")
            ).group_by(Usage.period).order_by(Usage.period.desc()).limit(12)
        )
        
        rows = result.all()
        
        print(f"\n{'Period':<10} {'Clients':<10} {'Messages':<12} {'Appointments':<15} {'Emails'}")
        print("-" * 60)
        
        for row in rows:
            print(f"{row.period:<10} {row.client_count:<10} {row.total_messages:<12} {row.total_appointments:<15} {row.total_emails}")
        
        # Get top clients
        current_period = datetime.now(timezone.utc).strftime("%Y-%m")
        result = await session.execute(
            select(Usage)
            .where(Usage.period == current_period)
            .order_by(Usage.messages_count.desc())
            .limit(5)
        )
        
        top_clients = result.scalars().all()
        
        if top_clients:
            print(f"\n🏆 Top clients this month ({current_period}):")
            for i, u in enumerate(top_clients, 1):
                print(f"   {i}. {u.client_id}: {u.messages_count} messages")


# =============================================================================
# MAIN
# =============================================================================

async def main():
    parser = argparse.ArgumentParser(description="FlowzyAI Usage Cleanup")
    parser.add_argument("--days", type=int, default=90, help="Delete usage older than X days")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be deleted")
    parser.add_argument("--reset-limits", action="store_true", help="Reset all rate limits")
    parser.add_argument("--reset-usage", type=str, help="Reset usage for client (or 'all')")
    parser.add_argument("--report", action="store_true", help="Show usage report")
    
    args = parser.parse_args()
    
    print("\n" + "=" * 60)
    print("🧹 FlowzyAI - Usage Cleanup")
    print("=" * 60)
    
    await init_db()
    
    # Show current stats
    stats = await get_usage_stats()
    print(f"\n📊 Current stats:")
    print(f"   Usage records: {stats['usage_records']}")
    print(f"   Rate limit records: {stats['rate_limit_records']}")
    print(f"   Oldest period: {stats['oldest_period'] or 'N/A'}")
    
    if args.report:
        await show_usage_report()
        return
    
    if args.reset_limits:
        await cleanup_rate_limits(dry_run=args.dry_run)
    
    if args.reset_usage:
        client_id = None if args.reset_usage == "all" else args.reset_usage
        await reset_monthly_usage(client_id=client_id, dry_run=args.dry_run)
    
    if not args.reset_limits and not args.reset_usage:
        await cleanup_old_usage(days=args.days, dry_run=args.dry_run)
        await cleanup_rate_limits(dry_run=args.dry_run)
    
    print("\n✅ Cleanup complete!")


if __name__ == "__main__":
    asyncio.run(main())
