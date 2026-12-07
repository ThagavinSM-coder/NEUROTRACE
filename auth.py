
import csv
import secrets
import hmac
import time
import threading

from pathlib import Path
from http.cookies import SimpleCookie, CookieError

DATA = Path(__file__).resolve().parent / "data"

sessions = {}
attempts = {}
lock = threading.Lock()


def load_csv(filename):
    with open(
        DATA / filename,
        encoding="utf-8-sig",
        newline=""
    ) as f:

        return {
            row["user_id"].strip().upper(): row
            for row in csv.DictReader(f)
        }


def login(user, password, ip):

    user = user.strip().upper()

    with lock:

        now = time.monotonic()

        recent = [
            t for t in attempts.get(ip, [])
            if now - t < 300
        ]

        if len(recent) >= 5:
            return None, 429

        credentials = load_csv("credentials.csv")
        employees = load_csv("employees.csv")

        record = credentials.get(user)

        valid = record is not None and hmac.compare_digest(
            password.encode(),
            record["password"].encode()
        )

        if (
            not record
            or not valid
            or record["status"].strip().lower() != "active"
            or user not in employees
        ):
            attempts[ip] = recent + [now]
            return None, 401

        attempts.pop(ip, None)

        for key, value in list(sessions.items()):
            if value["expires"] <= now:
                sessions.pop(key, None)

        session_token = secrets.token_urlsafe(32)

        sessions[session_token] = {
            "user_id": user,
            "expires": now + 1800
        }

        print(f"[AUTH] Login successful: {user}", flush=True)

        return session_token, 200


def token(headers):

    try:
        cookie = SimpleCookie()
        cookie.load(headers.get("Cookie", ""))

        return cookie["nt_session"].value

    except (KeyError, ValueError, CookieError):
        return ""


def get_employee(headers):

    with lock:

        session_token = token(headers)

        if not session_token:
            print("[AUTH] Session cookie missing", flush=True)
            return None

        session = sessions.get(session_token)

        if not session:
            print("[AUTH] Session not found", flush=True)
            return None

        if session["expires"] <= time.monotonic():
            sessions.pop(session_token, None)
            print("[AUTH] Session expired", flush=True)
            return None

        user = session["user_id"]

        credentials = load_csv("credentials.csv")
        record = credentials.get(user)

        if (
            not record
            or record["status"].strip().lower() != "active"
        ):
            return None

        employees = load_csv("employees.csv")
        employee = employees.get(user)

        if employee:
            print(f"[AUTH] Employee found: {user}", flush=True)
        else:
            print(f"[AUTH] Employee missing: {user}", flush=True)

        return employee


def authorized(headers):
    return get_employee(headers) is not None


def logout(headers):

    with lock:
        sessions.pop(token(headers), None)
