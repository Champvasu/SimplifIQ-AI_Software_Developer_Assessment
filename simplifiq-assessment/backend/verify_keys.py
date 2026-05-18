# -*- coding: utf-8 -*-
"""
verify_keys.py - SimplifIQ Assessment credential verification script.

Run from the backend/ directory:
    python verify_keys.py

Tests (in order):
  1. Gemini API (google-generativeai)
  2. Gmail SMTP  (login only, no email sent)
  3. SerpAPI     (one test search)
  4. Google Service Account JSON (file exists + parseable)
  5. Google Sheets API (fetch spreadsheet metadata)
  6. Google Drive API  (list files in target folder)
"""

import json
import os
import smtplib
import sys
from pathlib import Path

# -- Load .env from simplifiq-assessment/ (parent of backend/) ----------------
try:
    from dotenv import load_dotenv
    _env_path = Path(__file__).parent.parent / ".env"
    load_dotenv(dotenv_path=_env_path)
except ImportError:
    print("[WARN] python-dotenv not installed - reading system env only.")

# -- Colour helpers (plain ASCII for Windows cp1252 safety) -------------------
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
BLUE   = "\033[94m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

results = []   # list of (name, passed, detail)


def check(name, passed, detail=""):
    tag = f"{GREEN}[PASS]{RESET}" if passed else f"{RED}[FAIL]{RESET}"
    print(f"  {tag}  {BOLD}{name}{RESET}")
    if detail:
        for line in detail.splitlines():
            print(f"         {line}")
    results.append((name, passed, detail))


# =============================================================================
print(f"\n{BLUE}{BOLD}=== SimplifIQ Assessment -- Credential Verification ==={RESET}\n")

# -- [1] Gemini API -----------------------------------------------------------
print(f"{BOLD}[1/6] Gemini API (gemini-flash-latest){RESET}")
try:
    import google.generativeai as genai

    key = os.getenv("GEMINI_API_KEY", "")
    if not key:
        check("Gemini API", False, "GEMINI_API_KEY is empty in .env")
    else:
        genai.configure(api_key=key)
        model = genai.GenerativeModel("gemini-flash-latest")
        resp = model.generate_content("Reply with exactly the word: SIMPLIFIQ_OK")
        reply = (resp.text or "").strip()
        if reply:
            check("Gemini API", True, f"Response: {reply[:100]}")
        else:
            check("Gemini API", False, "Empty response received.")
except Exception as exc:
    check("Gemini API", False, str(exc))

# -- [2] Gmail SMTP -----------------------------------------------------------
print(f"\n{BOLD}[2/6] Gmail SMTP{RESET}")
try:
    addr = os.getenv("GMAIL_ADDRESS", "")
    pwd  = os.getenv("GMAIL_APP_PASSWORD", "")
    if not addr or not pwd:
        check("Gmail SMTP", False, "GMAIL_ADDRESS or GMAIL_APP_PASSWORD is empty.")
    else:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as s:
            s.ehlo()
            s.starttls()
            s.login(addr, pwd)
        check("Gmail SMTP", True, f"Authenticated as: {addr}")
except Exception as exc:
    check("Gmail SMTP", False, str(exc))

# -- [3] SerpAPI --------------------------------------------------------------
print(f"\n{BOLD}[3/6] SerpAPI{RESET}")
try:
    import httpx

    serp_key = os.getenv("SERPAPI_KEY", "")
    if not serp_key:
        check("SerpAPI", False, "SERPAPI_KEY is empty in .env")
    else:
        params = {"q": "SimplifIQ AI", "api_key": serp_key, "num": 1}
        r = httpx.get("https://serpapi.com/search", params=params, timeout=20)
        data = r.json()
        if r.status_code == 200 and "organic_results" in data:
            count = len(data["organic_results"])
            check("SerpAPI", True, f"HTTP 200 - {count} organic result(s) returned")
        elif "error" in data:
            check("SerpAPI", False, f"API error: {data['error']}")
        else:
            check("SerpAPI", False, f"Unexpected response (HTTP {r.status_code}): {str(data)[:200]}")
except Exception as exc:
    check("SerpAPI", False, str(exc))

# -- [4] Google Service Account JSON -----------------------------------------
print(f"\n{BOLD}[4/6] Google Service Account JSON{RESET}")
sa_creds = None
try:
    from google.oauth2 import service_account

    sa_env = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not sa_env:
        check("Service Account JSON", False, "GOOGLE_SERVICE_ACCOUNT_JSON is empty.")
    else:
        _backend  = Path(__file__).parent
        candidate = _backend / sa_env

        if candidate.exists():
            sa_path = candidate
        elif Path(sa_env).is_absolute() and Path(sa_env).exists():
            sa_path = Path(sa_env)
        else:
            sa_path = None

        _scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]

        if sa_path:
            raw     = json.loads(sa_path.read_text(encoding="utf-8"))
            project = raw.get("project_id", "?")
            email   = raw.get("client_email", "?")
            sa_creds = service_account.Credentials.from_service_account_file(
                str(sa_path), scopes=_scopes
            )
            check("Service Account JSON", True,
                  f"File    : {sa_path.name}\n"
                  f"Project : {project}\n"
                  f"SA email: {email}")
        else:
            # Inline JSON fallback
            info     = json.loads(sa_env)
            sa_creds = service_account.Credentials.from_service_account_info(
                info, scopes=_scopes
            )
            check("Service Account JSON", True,
                  f"Loaded from inline JSON - project: {info.get('project_id','?')}")
except Exception as exc:
    check("Service Account JSON", False, str(exc))

# -- [5] Google Sheets API ----------------------------------------------------
print(f"\n{BOLD}[5/6] Google Sheets API{RESET}")
try:
    from googleapiclient.discovery import build

    sheet_id = os.getenv("GOOGLE_SHEET_ID", "")
    if not sheet_id:
        check("Google Sheets", False, "GOOGLE_SHEET_ID is empty.")
    elif sa_creds is None:
        check("Google Sheets", False, "Skipped - service account credentials unavailable.")
    else:
        svc  = build("sheets", "v4", credentials=sa_creds)
        meta = svc.spreadsheets().get(spreadsheetId=sheet_id).execute()
        title  = meta.get("properties", {}).get("title", "?")
        tabs   = [s["properties"]["title"] for s in meta.get("sheets", [])]
        check("Google Sheets", True,
              f"Sheet title : {title}\n"
              f"Tabs        : {', '.join(tabs) or '(none)'}\n"
              f"Sheet ID    : {sheet_id}")
except Exception as exc:
    check("Google Sheets", False, str(exc))

# -- [6] Google Drive API -----------------------------------------------------
print(f"\n{BOLD}[6/6] Google Drive API{RESET}")
try:
    from googleapiclient.discovery import build

    folder_id = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")
    if not folder_id:
        check("Google Drive", False, "GOOGLE_DRIVE_FOLDER_ID is empty.")
    elif sa_creds is None:
        check("Google Drive", False, "Skipped - service account credentials unavailable.")
    else:
        svc  = build("drive", "v3", credentials=sa_creds)
        q    = f"'{folder_id}' in parents and trashed=false"
        resp = svc.files().list(q=q, fields="files(id,name)", pageSize=5).execute()
        files = resp.get("files", [])
        names = [f["name"] for f in files] or ["(folder is empty — OK)"]
        check("Google Drive", True,
              f"Folder ID   : {folder_id}\n"
              f"Files found : {', '.join(names[:5])}")
except Exception as exc:
    check("Google Drive", False, str(exc))

# -- Summary ------------------------------------------------------------------
total  = len(results)
passed = sum(1 for _, ok, _ in results if ok)
failed = total - passed

print(f"\n{BLUE}{BOLD}{'='*54}{RESET}")
if failed == 0:
    print(f"{BOLD}  Result: {GREEN}All {total}/{total} checks PASSED - ready to run!{RESET}")
else:
    print(f"{BOLD}  Result: {GREEN}{passed}/{total} passed{RESET}  {RED}{failed} FAILED{RESET}")
    print(f"\n  {RED}Failed checks:{RESET}")
    for name, ok, detail in results:
        if not ok:
            print(f"    - {name}")
print(f"{BLUE}{BOLD}{'='*54}{RESET}\n")

sys.exit(0 if failed == 0 else 1)
