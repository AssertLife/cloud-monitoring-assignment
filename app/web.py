"""Upload an email, show the result, and keep scan history."""
from datetime import datetime, timezone
import hashlib
import hmac
from io import BytesIO
import json
import os
import re
import secrets
import socket
import time

from flask import Flask, Request, abort, g, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from app.detector import DEFAULT_TRUSTED_DOMAINS, MAX_EMAIL_BYTES, scan
from app.store import ScanStore

OWNER_COOKIE = "scan_session"
TOKEN_PATTERN = re.compile(r"[0-9a-f]{64}")
SCAN_ID_PATTERN = re.compile(r"[0-9a-f]{32}")


class InMemoryUploadRequest(Request):
    def _get_file_stream(self, total_content_length, content_type, filename=None, content_length=None):
        return BytesIO()


def create_app(config=None):
    app = Flask(__name__)
    app.request_class = InMemoryUploadRequest
    app.config.from_mapping(
        DATABASE_URL=os.environ.get("DATABASE_URL", ""),
        SQLITE_PATH=os.environ.get("SQLITE_PATH", "history.sqlite3"),
        DB_SECRET_ARN=os.environ.get("DB_SECRET_ARN", ""),
        SECURE_COOKIE=os.environ.get("SECURE_COOKIE") == "1",
        TRUSTED_DOMAINS=os.environ.get("TRUSTED_DOMAINS", DEFAULT_TRUSTED_DOMAINS),
        MAX_CONTENT_LENGTH=MAX_EMAIL_BYTES + 64 * 1024,
        MAX_FORM_PARTS=4,
    )
    if config:
        app.config.update(config)
    store = ScanStore(app.config["DATABASE_URL"], app.config["SQLITE_PATH"], app.config["DB_SECRET_ARN"])
    app.extensions["scan_store"] = store

    @app.cli.command("init-db")
    def init_db():
        store.initialize()
        print("Scan history is ready.")

    @app.before_request
    def start_timer():
        g.start_time = time.monotonic()

    @app.after_request
    def finalize(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; form-action 'self'; "
            "frame-ancestors 'none'; base-uri 'none'"
        )
        response.headers["X-Request-ID"] = secrets.token_hex(8)
        if request.endpoint not in {"health", "static"} or response.status_code >= 400:
            print(json.dumps({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": "request",
                "request_id": response.headers["X-Request-ID"],
                "instance": socket.gethostname(),
                "method": request.method,
                "route": request.url_rule.rule if request.url_rule else "unmatched",
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - g.start_time) * 1000, 1),
                "error_type": g.get("error_type"),
            }), flush=True)
        return response

    def cookie():
        supplied = request.cookies.get(OWNER_COOKIE, "")
        return supplied if TOKEN_PATTERN.fullmatch(supplied) else ""

    def owner(token):
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    def csrf(token):
        return hmac.digest(bytes.fromhex(token), b"upload-email", "sha256").hex()

    @app.get("/")
    def index():
        token = cookie() or secrets.token_hex(32)
        history = store.latest(owner(token))
        selected_id = request.args.get("scan", "")
        result = None
        if selected_id:
            if not SCAN_ID_PATTERN.fullmatch(selected_id):
                abort(404, description="This scan is unavailable in this browser.")
            result = store.get(owner(token), selected_id)
            if result is None:
                abort(404, description="This scan is unavailable in this browser.")
        response = app.make_response(render_template("index.html", csrf=csrf(token),
                                                     result=result, history=history))
        if not cookie():
            response.set_cookie(OWNER_COOKIE, token, secure=app.config["SECURE_COOKIE"],
                                httponly=True, samesite="Strict", max_age=30 * 24 * 3600)
        return response

    @app.post("/scan")
    def upload():
        token = cookie()
        supplied_csrf = request.form.get("csrf", "")
        if not token or not TOKEN_PATTERN.fullmatch(supplied_csrf) or not hmac.compare_digest(csrf(token), supplied_csrf):
            abort(403, description="Reopen the detector and try the upload again.")
        uploaded = request.files.get("email")
        if not uploaded or not uploaded.filename.lower().endswith((".txt", ".eml")):
            abort(400, description="Choose a file ending in .txt or .eml.")
        try:
            result = scan(uploaded.stream.read(MAX_EMAIL_BYTES + 1), app.config["TRUSTED_DOMAINS"])
        except ValueError as exc:
            abort(400, description=str(exc))
        scan_id = store.save(owner(token), result)
        return redirect(url_for("index", scan=scan_id), code=303)

    @app.get("/healthz")
    def health():
        return {"status": "ok", "instance": socket.gethostname()}

    @app.get("/readyz")
    def ready():
        try:
            store.ready()
        except Exception as exc:
            g.error_type = type(exc).__name__
            return {"status": "unavailable", "dependency": "history"}, 503
        return {"status": "ready", "history": "available"}

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return render_template("error.html", code=exc.code, message=exc.description), exc.code

    @app.errorhandler(Exception)
    def server_error(exc):
        g.error_type = type(exc).__name__
        return render_template("error.html", code=500, message="Something went wrong while opening the detector or saving the scan. Try again."), 500

    return app
