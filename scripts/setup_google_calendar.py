"""
FlowzyAI — Google Calendar OAuth Setup Script

Run once per client to authorize Google Calendar access.
Usage:
    python scripts/setup_google_calendar.py <client_id>

Example:
    python scripts/setup_google_calendar.py demo_professional_ro
    python scripts/setup_google_calendar.py demo_professional_en

This will:
1. Open a browser window for Google OAuth authorization
2. Save the token to credentials/token_<client_id>.pickle
3. The server will load it automatically on next startup

Requirements:
- credentials/credentials.json must exist (downloaded from Google Cloud Console)
- google-auth-oauthlib must be installed (it is in requirements.txt)
"""

import sys
import pickle
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

SCOPES = ['https://www.googleapis.com/auth/calendar.events']


def setup_calendar(client_id: str):
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
    except ImportError:
        print("❌ Google libraries not installed.")
        print("   Run: pip install google-auth-oauthlib google-api-python-client")
        sys.exit(1)

    credentials_path = Path("credentials/credentials.json")
    token_path = Path(f"credentials/token_{client_id}.pickle")

    if not credentials_path.exists():
        print(f"❌ credentials/credentials.json not found.")
        print("   Download it from Google Cloud Console:")
        print("   APIs & Services → Credentials → OAuth 2.0 Client IDs → Download JSON")
        sys.exit(1)

    print(f"\n🔐 Setting up Google Calendar for: {client_id}")
    print("   A browser window will open — log in with the Google account")
    print("   whose calendar should receive bookings.\n")

    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
    creds = flow.run_local_server(port=0, access_type='offline', prompt='consent')

    # Save token pickle
    token_path.parent.mkdir(exist_ok=True)
    with open(token_path, 'wb') as f:
        pickle.dump(creds, f)

    print(f"\n✅ Token saved to: {token_path}")

    # Quick test — list upcoming events
    try:
        service = build('calendar', 'v3', credentials=creds)
        events_result = service.events().list(
            calendarId='primary', maxResults=3, singleEvents=True, orderBy='startTime'
        ).execute()
        events = events_result.get('items', [])
        print(f"✅ Calendar API works — {len(events)} upcoming event(s) found on primary calendar.")
    except Exception as e:
        print(f"⚠️  Token saved but calendar test failed: {e}")

    print(f"\n🎉 Done! Restart the server — {client_id} will use Google Calendar automatically.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python scripts/setup_google_calendar.py <client_id>")
        print("Example: python scripts/setup_google_calendar.py demo_professional_ro")
        sys.exit(1)

    setup_calendar(sys.argv[1])
