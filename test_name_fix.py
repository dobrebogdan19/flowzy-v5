import asyncio, sys
sys.path.insert(0, '.')

async def test():
    from app.database import AsyncSessionLocal
    from sqlalchemy import select
    from app.models.client import Client
    from app.services.ai_service import extract_all_fields

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Client).where(Client.client_id == 'demo_professional_ro'))
        c = result.scalar_one_or_none()
        sd = c.service_durations
        kb = c.knowledge_base or ''

    days = [{'date': '2026-04-01', 'day_name': 'miercuri', 'day': '1', 'month': 'aprilie', 'slots': ['09:00','10:00','17:00']}]

    state_no_service = {'phase': 'collecting'}
    state_with_service = {'phase': 'collecting', 'service': 'detartraj', 'name': None, 'email': None, 'day': None, 'time': None}

    cases = [
        # (msg, state, expect_name_extracted, label)
        ('vreau programare la detartraj', state_no_service, False, 'no service in state'),
        ('la 5 intr-o zi de miercuri', state_with_service, False, 'day in message'),
        ('miercuri', state_with_service, False, 'only day'),
        ('nu mai am intrebari, vreau programarea?', state_with_service, False, 'booking intent + question'),
        ('la', state_with_service, False, 'too short (2 chars)'),
        ('Dobre Bogdan', state_with_service, True, 'real name'),
        ('Ion', state_with_service, True, 'single name'),
        ('Maria Ionescu', state_with_service, True, 'female name'),
    ]

    all_pass = True
    for msg, state, expect_extracted, label in cases:
        r = extract_all_fields(msg, dict(state), sd, kb, days)
        got = 'name' in r
        ok = (got == expect_extracted)
        all_pass = all_pass and ok
        status = 'PASS' if ok else 'FAIL'
        print(f"  {status}: [{label}] '{msg[:50]}' -> name={r.get('name', 'NOT_EXTRACTED')!r}")

    print()
    print('ALL PASS' if all_pass else 'SOME TESTS FAILED')

asyncio.run(test())
