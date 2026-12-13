
import os
import requests
from config import Config


def _resolve_script_url():
    """
    Resolves the Google Apps Script Web App URL in priority order:
    1. Runtime environment variable GOOGLE_SHEETS_SCRIPT_URL
    2. Optional DB setting 'google_sheets_script_url'
    3. Config.GOOGLE_SHEETS_SCRIPT_URL (which includes deployment fallback)
    """
    env_url = (os.environ.get("GOOGLE_SHEETS_SCRIPT_URL") or "").strip()
    if env_url:
        return env_url

    try:
        from core.db import get_setting
        db_url = (get_setting("google_sheets_script_url") or "").strip()
        if db_url:
            return db_url
    except Exception:
        pass

    return (Config.GOOGLE_SHEETS_SCRIPT_URL or "").strip()


def send_to_google_sheets(attendance_data):
    """
    Sends employee IN/OUT attendance to Google Sheets.
    """
    script_url = _resolve_script_url()

    if not script_url:
        print("Google Sheets URL is not configured.", flush=True)
        return False

    try:
        response = requests.post(
            script_url,
            json=attendance_data,
            timeout=15
        )

        response.raise_for_status()

        result = response.json()

        if result.get("success") is not True:
            print("Google Sheets rejected the record:", result, flush=True)
            return False

        print("Google Sheets sync successful:", result, flush=True)
        return True

    except (requests.RequestException, ValueError) as e:
        print("Google Sheets sync failed:", e, flush=True)
        return False
