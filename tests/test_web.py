import io
import os
from pathlib import Path
import re
import tempfile
import unittest

from app.detector import MAX_EMAIL_BYTES
from app.web import create_app

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
CSRF = re.compile(rb'name="csrf" value="([0-9a-f]+)"')


def csrf(client):
    return CSRF.search(client.get("/").data)[1].decode()


def upload(client, raw, filename="email.txt", token=None):
    return client.post("/scan", data={
        "csrf": token if token is not None else csrf(client),
        "email": (io.BytesIO(raw), filename),
    })


class WebTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = {"TESTING": True, "SQLITE_PATH": str(Path(folder.name) / "history.sqlite3"),
                       "DATABASE_URL": "", "DB_SECRET_ARN": ""}
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        result = self.app.test_cli_runner().invoke(args=["init-db"])
        self.assertEqual(result.exit_code, 0, result.output)

    def test_upload_and_history_isolation(self):
        response = upload(self.client, (SAMPLES / "suspicious.txt").read_bytes())
        self.assertEqual(response.status_code, 303)
        result_url = response.location
        page = self.client.get(result_url)
        self.assertIn(b"Likely phishing", page.data)
        self.assertIn(b"numeric IP address", page.data)
        self.assertNotIn(b"192.0.2.42", page.data)
        self.assertNotIn(b"paypa1.example", page.data)
        self.assertEqual(page.headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", page.headers["Content-Security-Policy"])
        self.assertIn(b"Likely phishing", self.client.get("/").data)
        other = self.app.test_client()
        self.assertNotIn(b"Likely phishing", other.get("/").data)
        self.assertEqual(other.get(result_url).status_code, 404)

    def test_bad_upload_csrf_and_size(self):
        self.assertEqual(upload(self.client, b"hello", "sample.jpg").status_code, 400)
        self.assertEqual(upload(self.client, b"hello", token="invalid").status_code, 403)
        self.assertEqual(upload(self.client, b"x" * (MAX_EMAIL_BYTES + 1)).status_code, 400)
        self.assertEqual(upload(self.client, b"x" * (2 * MAX_EMAIL_BYTES)).status_code, 413)

    def test_health_and_database_readiness_are_independent(self):
        isolated = create_app({**self.config, "SQLITE_PATH": self.config["SQLITE_PATH"] + ".empty"})
        client = isolated.test_client()
        self.assertEqual(client.get("/healthz").status_code, 200)
        self.assertEqual(client.get("/readyz").status_code, 503)
        self.assertEqual(self.client.get("/readyz").status_code, 200)

    def test_history_survives_app_restart(self):
        posted = upload(self.client, (SAMPLES / "benign.txt").read_bytes())
        token = self.client.get_cookie("scan_session").value
        other = create_app(self.config).test_client()
        other.set_cookie("scan_session", token)
        self.assertIn(b"Low risk", other.get(posted.location).data)


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "Set TEST_DATABASE_URL to a throwaway PostgreSQL DB")
class PostgresTests(unittest.TestCase):
    def test_two_workers_share_history_and_db_readiness(self):
        config = {"TESTING": True, "DATABASE_URL": os.environ["TEST_DATABASE_URL"], "DB_SECRET_ARN": ""}
        first_app = create_app(config)
        second_app = create_app(config)
        for app in (first_app, second_app):
            initialized = app.test_cli_runner().invoke(args=["init-db"])
            self.assertEqual(initialized.exit_code, 0, initialized.output)
            self.assertEqual(app.test_client().get("/readyz").status_code, 200)
        first = first_app.test_client()
        second = second_app.test_client()
        saved = upload(first, (SAMPLES / "suspicious.txt").read_bytes())
        self.assertEqual(saved.status_code, 303)
        second.set_cookie("scan_session", first.get_cookie("scan_session").value)
        self.assertIn(b"Likely phishing", second.get(saved.location).data)
