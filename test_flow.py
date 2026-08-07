import sys, requests, json
sys.stdout.reconfigure(encoding='utf-8')
BASE = 'http://localhost:8000/api/chat/demo_professional_ro'
sid = None
for i, msg in enumerate(['buna vreau o programare la detartraj','Dobre Bogdan','dobrebogdan585@gmail.com','marti','la 10','la 3 jum','da'], 1):
    r = requests.post(BASE, json={'message': msg, 'session_id': sid})
    d = r.json()
    sid = d.get('session_id', sid)
    print(f'TURN {i}: {msg}')
    print('Bot:', d['message'])
    print('Apt:', d.get('appointment_created', False))
    if d.get('appointment_details'):
        print('Details:', json.dumps(d['appointment_details'], indent=2, ensure_ascii=False))
    print()
