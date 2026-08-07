import asyncio
import json
from datetime import datetime

async def full_diagnostic():
    from app.database import AsyncSessionLocal
    from sqlalchemy import select
    from app.models.client import Client
    from app.services.ai_service import get_ai_service, extract_all_fields, is_booking_intent
    from app.services.calendar_service import get_calendar_service

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Client).where(Client.client_id == 'demo_professional_ro'))
        c = result.scalar_one_or_none()
        if not c:
            print('CLIENT NOT FOUND')
            return

        # 1. Client config
        wc = c.widget_config or {}
        print("=" * 60)
        print("1. CLIENT CONFIG")
        print(f"   plan: {c.plan}")
        print(f"   features: {c.features}")
        print(f"   tone: {wc.get('tone', 'NOT SET')}")
        print(f"   language: {wc.get('language', 'NOT SET')}")
        print(f"   has google_token: {bool(c.google_token)}")
        print(f"   google_token first 20 chars: {str(c.google_token)[:20] if c.google_token else 'NONE'}")
        print(f"   schedule: {json.dumps(c.schedule, indent=2) if c.schedule else 'NONE'}")
        print(f"   service_durations: {c.service_durations}")
        print(f"   slot_duration_minutes: {c.slot_duration_minutes}")

        # 2. Calendar service
        print()
        print("=" * 60)
        print("2. CALENDAR SERVICE")
        try:
            cal = get_calendar_service(c)
            print(f"   service object exists: {cal.service is not None}")
            print(f"   work_hours: {cal.work_hours}")
            days = await cal.get_next_available_days(7)
            print(f"   available days: {len(days)}")
            for d in days:
                print(f"     {d['date']} ({d['day_name']}) - {len(d['slots'])} slots: {d['slots'][:5]}...")
        except Exception as e:
            import traceback
            print(f"   ERROR: {e}")
            traceback.print_exc()
            days = []

        # 3. Booking intent detection
        print()
        print("=" * 60)
        print("3. BOOKING INTENT DETECTION")
        test_msgs = [
            "vreau o programare",
            "nu mai am intrebari, vreau programarea",
            "as dori o programare la detartraj",
            "care e programul vostru",
            "la 5 intr-o zi de miercuri",
        ]
        for msg in test_msgs:
            print(f"   '{msg}' → is_booking_intent: {is_booking_intent(msg)}")

        # 4. Field extraction tests
        print()
        print("=" * 60)
        print("4. FIELD EXTRACTION")

        state_with_service = {'phase': 'collecting', 'service': 'detartraj', 'name': None, 'email': None, 'day': None, 'time': None}
        msg1 = "nu mai am intrebari, vreau programarea, care e programul vostru?"
        ext1 = extract_all_fields(msg1, state_with_service, c.service_durations, c.knowledge_base or "", days)
        print(f"   msg: '{msg1}'")
        print(f"   state: {state_with_service}")
        print(f"   extracted: {ext1}")

        msg2 = "la 5 intr-o zi de miercuri"
        ext2 = extract_all_fields(msg2, state_with_service, c.service_durations, c.knowledge_base or "", days)
        print(f"   msg: '{msg2}'")
        print(f"   extracted: {ext2}")

        msg3 = "miercuri"
        ext3 = extract_all_fields(msg3, state_with_service, c.service_durations, c.knowledge_base or "", days)
        print(f"   msg: '{msg3}'")
        print(f"   extracted: {ext3}")

        # 5. System prompts at each stage
        print()
        print("=" * 60)
        print("5. SYSTEM PROMPTS")
        ai = get_ai_service()

        state_idle = {'phase': 'idle'}
        p_idle = ai.build_system_prompt(c, state_idle, days)
        print("   --- IDLE (first 300 chars) ---")
        print(f"   {p_idle[:300]}")

        state_svc = {'phase': 'collecting', 'service': 'detartraj', 'name': None, 'email': None, 'day': None, 'day_name': None, 'time': None}
        p_svc = ai.build_system_prompt(c, state_svc, days)
        booking_idx = p_svc.find('PROGRAMARE:')
        if booking_idx >= 0:
            print("   --- COLLECTING (service only) BOOKING SECTION ---")
            print(f"   {p_svc[booking_idx:booking_idx+500]}")
        else:
            print("   --- COLLECTING (service only) - 'PROGRAMARE:' NOT FOUND ---")
            print(f"   Full prompt last 500: {p_svc[-500:]}")

        state_day = {'phase': 'collecting', 'service': 'detartraj', 'name': 'Ion', 'email': 'ion@test.com', 'day': None, 'day_name': None, 'time': None}
        p_day = ai.build_system_prompt(c, state_day, days)
        booking_idx2 = p_day.find('PROGRAMARE:')
        if booking_idx2 >= 0:
            print("   --- COLLECTING (day missing) BOOKING SECTION ---")
            print(f"   {p_day[booking_idx2:booking_idx2+500]}")
        else:
            print("   --- COLLECTING (day missing) - 'PROGRAMARE:' NOT FOUND ---")

        if days:
            d0 = days[0]
            state_time = {'phase': 'collecting', 'service': 'detartraj', 'name': 'Ion', 'email': 'ion@test.com', 'day': d0['date'], 'day_name': f"{d0['day_name'].upper()} {d0['day']} {d0['month']}", 'time': None}
            p_time = ai.build_system_prompt(c, state_time, days)
            booking_idx3 = p_time.find('PROGRAMARE:')
            if booking_idx3 >= 0:
                print("   --- COLLECTING (time missing) BOOKING SECTION ---")
                print(f"   {p_time[booking_idx3:booking_idx3+500]}")
            else:
                print("   --- COLLECTING (time missing) - 'PROGRAMARE:' NOT FOUND ---")

        # 6. Token validity test
        print()
        print("=" * 60)
        print("6. GOOGLE TOKEN VALIDITY")
        try:
            cal2 = get_calendar_service(c)
            if cal2.service:
                print("   Calendar service: VALID (authenticated)")
                loop = asyncio.get_event_loop()
                from concurrent.futures import ThreadPoolExecutor
                executor = ThreadPoolExecutor(max_workers=1)
                try:
                    cal_list = await loop.run_in_executor(
                        executor,
                        lambda: cal2.service.calendarList().list().execute()
                    )
                    cals = cal_list.get('items', [])
                    print(f"   Calendars found: {len(cals)}")
                    for cal_item in cals[:3]:
                        print(f"     - {cal_item.get('summary', 'unnamed')} (id: {cal_item.get('id', '?')[:30]})")
                except Exception as e:
                    print(f"   Calendar API call FAILED: {e}")
            else:
                print("   Calendar service: NONE (no valid credentials)")
        except Exception as e:
            import traceback
            print(f"   ERROR: {e}")
            traceback.print_exc()

        # 7. Appointment creation check
        print()
        print("=" * 60)
        print("7. APPOINTMENT CREATION CHECK")
        print(f"   calendar in features: {'calendar' in (c.features or [])}")
        print(f"   email in features: {'email' in (c.features or [])}")
        print(f"   email_config set: {bool(c.email_config)}")

        # 8. Chat.py flow simulation
        print()
        print("=" * 60)
        print("8. CHAT.PY FLOW SIMULATION")
        print("   Simulating: user says 'vreau programare la detartraj' from idle")

        msg_test = "vreau programare la detartraj"
        is_intent = is_booking_intent(msg_test)
        print(f"   is_booking_intent: {is_intent}")

        state_sim = {'phase': 'idle'}
        if is_intent:
            state_sim['phase'] = 'collecting'
            print(f"   Phase transition: idle → collecting")

        ext_sim = extract_all_fields(msg_test, state_sim, c.service_durations, c.knowledge_base or "", days)
        print(f"   extract_all_fields result: {ext_sim}")
        for k, v in ext_sim.items():
            state_sim[k] = v
        print(f"   State after extraction: {state_sim}")

        msg_test2 = "nu mai am intrebari, vreau programarea, care e programul vostru?"
        is_intent2 = is_booking_intent(msg_test2)
        print(f"   Next msg: '{msg_test2}'")
        print(f"   is_booking_intent: {is_intent2}")
        ext_sim2 = extract_all_fields(msg_test2, state_sim, c.service_durations, c.knowledge_base or "", days)
        print(f"   extract_all_fields result: {ext_sim2}")

asyncio.run(full_diagnostic())
