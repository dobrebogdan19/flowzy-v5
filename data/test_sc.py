"""Quick test: verify _rejected_time is set when user enters unavailable time."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ.setdefault('OPENAI_API_KEY', 'sk-test')

from app.services.ai_service import extract_all_fields, _extract_time

# --- Test _extract_time ---
for t in ["15", "15:30", "la 15", "ora 15", "12"]:
    print(f"_extract_time({t!r}) = {_extract_time(t)!r}")
print()

# --- Test extract_all_fields with slot validation ---
booking_state = {
    'phase': 'collecting',
    'service': 'detartraj',
    'name': 'Test User',
    'email': 'test@test.com',
    'day': '2026-03-30',
    'day_name': 'LUNI 30 MARTIE',
    'time': None,
    'proposed_time': None,
}

available_days = [
    {
        'date': '2026-03-30',
        'day_name': 'luni',
        'day': '30',
        'month': 'martie',
        'slots': ['12:00', '12:30', '13:00', '13:30', '14:00', '14:30']
    }
]

for msg in ["15", "12", "la ora 15", "15:30", "9"]:
    result = extract_all_fields(msg, booking_state, {'detartraj': 45}, '', available_days)
    rejected = result.get('_rejected_time')
    accepted = result.get('time')
    print(f"msg={msg!r:12} → time={accepted!r:8} _rejected_time={rejected!r}")

print()
print("EXPECTED:")
print("  '15'  → time=None, _rejected_time='15:00'")
print("  '12'  → time='12:00', _rejected_time=None")
print("  '9'   → time=None, _rejected_time='09:00'  (09:00 not in slots)")
