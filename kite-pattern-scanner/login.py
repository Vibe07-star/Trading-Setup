"""Daily Kite login. Kite access tokens expire every morning (~6 AM), so run this once per trading day.

    export KITE_API_KEY=...  KITE_API_SECRET=...
    python login.py                 # opens the login URL, then paste the request_token
    python login.py <request_token> # or pass it directly
"""
import datetime as dt
import json
import os
import sys
import webbrowser

from kiteconnect import KiteConnect

from scanner import config as C

key, secret = os.environ.get("KITE_API_KEY"), os.environ.get("KITE_API_SECRET")
if not key or not secret:
    sys.exit("Set KITE_API_KEY and KITE_API_SECRET first.")

kite = KiteConnect(api_key=key)
if len(sys.argv) > 1:
    req = sys.argv[1]
else:
    url = kite.login_url()
    print("Log in here, then copy `request_token` from the redirect URL:\n ", url)
    try:
        webbrowser.open(url)
    except Exception:
        pass
    req = input("request_token: ").strip()

data = kite.generate_session(req, api_secret=secret)
C.SESSION_FILE.write_text(json.dumps({"access_token": data["access_token"], "date": dt.date.today().isoformat()}))
os.chmod(C.SESSION_FILE, 0o600)
print(f"Logged in as {data.get('user_name', data.get('user_id'))}; token saved to {C.SESSION_FILE.name}")
