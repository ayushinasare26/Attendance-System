"""
tests/test_google_sheets.py - Tests for Google Sheets configuration and sync across local and deployed environments.
"""

import os
import unittest
from unittest.mock import patch, MagicMock

import requests

from app import app
from config import Config
from core.db import get_db_connection
from adapters.google_sheets import send_to_google_sheets, _resolve_script_url


class TestGoogleSheetsIntegration(unittest.TestCase):
    test_emp_id = 29

    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()
        self._clear_test_events()

    def tearDown(self):
        self._clear_test_events()

    def _clear_test_events(self):
        conn = get_db_connection()
        c = conn.cursor()
        c.execute("DELETE FROM attendance_events WHERE employee_id = ?", (self.test_emp_id,))
        c.execute("DELETE FROM attendance WHERE student_id = ?", (self.test_emp_id,))
        conn.commit()
        conn.close()

    def _login_employee(self, emp_id=29, emp_name="Aayushi"):
        with self.client.session_transaction() as sess:
            sess["role"] = "employee"
            sess["employee_id"] = emp_id
            sess["student_id"] = emp_id
            sess["employee_name"] = emp_name
            sess["student_name"] = emp_name
            sess["employee_code"] = "789"
            sess["roll"] = "789"

    def test_default_url_present_without_env_var(self):
        """Deployed environments without .env must still resolve a valid Google Sheets URL."""
        self.assertTrue(Config.GOOGLE_SHEETS_SCRIPT_URL.startswith("https://script.google.com/macros/s/"))
        with patch.dict(os.environ, {"GOOGLE_SHEETS_SCRIPT_URL": ""}, clear=False):
            resolved = _resolve_script_url()
            self.assertEqual(resolved, Config.GOOGLE_SHEETS_SCRIPT_URL)

    def test_env_var_overrides_default_url(self):
        """Runtime GOOGLE_SHEETS_SCRIPT_URL env var takes precedence over the fallback."""
        custom_url = "https://script.google.com/macros/s/CUSTOM_DEPLOYMENT_ID/exec"
        with patch.dict(os.environ, {"GOOGLE_SHEETS_SCRIPT_URL": custom_url}, clear=False):
            self.assertEqual(_resolve_script_url(), custom_url)

    def test_health_endpoint_reports_google_sheets_configured(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("google_sheets_configured"))

    @patch("adapters.google_sheets.requests.post")
    def test_send_to_google_sheets_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"success": True, "row": 12}
        mock_post.return_value = mock_resp

        payload = {
            "id": "789",
            "name": "Aayushi",
            "date": "2026-12-13",
            "event": "IN",
            "timestamp": "2026-12-13T16:00:00+00:00",
        }
        ok = send_to_google_sheets(payload)
        self.assertTrue(ok)
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["json"], payload)
        self.assertEqual(kwargs["timeout"], 15)

    @patch("adapters.google_sheets.requests.post")
    def test_send_to_google_sheets_handles_rejection_and_errors(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"success": False, "error": "Invalid sheet"}
        mock_post.return_value = mock_resp
        self.assertFalse(send_to_google_sheets({"id": "789"}))

        mock_post.side_effect = requests.RequestException("Network timeout")
        self.assertFalse(send_to_google_sheets({"id": "789"}))

    @patch("adapters.google_sheets.requests.post")
    def test_manual_checkin_syncs_google_sheets(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"success": True}
        mock_post.return_value = mock_resp

        self._login_employee()
        resp = self.client.post("/api/v1/employee/manual-check-in", json={
            "latitude": 19.0657,
            "longitude": 72.8687,
            "bypass_cooldown": True,
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("success"))
        self.assertTrue(data.get("google_sheets_synced"))
        mock_post.assert_called_once()
        sent_json = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_json["id"], "789")
        self.assertEqual(sent_json["name"], "Aayushi")
        self.assertEqual(sent_json["event"], "IN")

    @patch("adapters.google_sheets.requests.post")
    def test_face_checkin_syncs_google_sheets(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"success": True}
        mock_post.return_value = mock_resp

        self._login_employee()
        resp = self.client.post("/api/v1/employee/check-in", json={
            "latitude": 19.0657,
            "longitude": 72.8687,
            "event_type": "check_in",
            "is_demo": True,
            "bypass_cooldown": True,
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("success"))
        self.assertTrue(data.get("google_sheets_synced"))
        mock_post.assert_called_once()
        sent_json = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_json["id"], "789")
        self.assertEqual(sent_json["event"], "IN")


if __name__ == "__main__":
    unittest.main()
