"""Local product authentication and capability-based ACL for the Handover Server.

Passwords are PBKDF2-HMAC-SHA256 with per-user salt; sessions are opaque random
tokens stored only as SHA-256 hashes.  This is a self-contained local-server
authentication implementation (not SSO and not a production identity service).
"""

from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3

from .login_limits import LoginLimits

MAX_SESSIONS = 1024

CAPABILITIES = frozenset({"read", "decide", "approve-exception", "withdraw", "admin",
                          "receive-stage", "receive-read", "receive-activate",
                          "rehearsal-stage", "rehearsal-status", "rehearsal-preview", "rehearsal-activate",
                          "delivery-issue", "delivery-read", "delivery-respond"})
ROLE_CAPABILITIES = {
    "scoped": frozenset(),
    "reader": frozenset({"read"}),
    "proposer": frozenset({"read", "decide", "approve-exception"}),
    "reviewer": frozenset({"read", "decide", "approve-exception", "withdraw"}),
    "admin": frozenset({"read", "admin", "withdraw"}),
}


def _iso(at):
    if at.tzinfo is None:
        raise ValueError("At time needs a timezone")
    return at.astimezone(timezone.utc).isoformat()


class AuthStore:
    def __init__(self, path):
        self.login_limits = LoginLimits()
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS auth_users (
                username TEXT PRIMARY KEY, salt TEXT NOT NULL, password_hash TEXT NOT NULL,
                capabilities TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL)""")
            db.execute("CREATE TABLE IF NOT EXISTS auth_scoped (username TEXT PRIMARY KEY)")
            db.execute("""CREATE TABLE IF NOT EXISTS auth_profile_events (
                username TEXT NOT NULL, seq INTEGER NOT NULL, body BLOB NOT NULL,
                PRIMARY KEY(username,seq))""")
            db.execute("""CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash TEXT PRIMARY KEY, username TEXT NOT NULL,
                created_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked_at TEXT)""")

    @staticmethod
    def _hash_password(password, salt):
        value = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 600000)
        return "pbkdf2-sha256$600000$" + value.hex()

    def add_user(self, username, password, *, capabilities=(), role=None, at=None):
        if not isinstance(username, str) or not username.strip() or len(username) > 80:
            raise ValueError("username must be 1..80 characters")
        if not isinstance(password, str) or not 8 <= len(password) <= 256:
            raise ValueError("password must be 8..256 characters")
        caps = set(capabilities)
        if role is not None:
            if role not in ROLE_CAPABILITIES:
                raise ValueError("unknown role")
            caps |= set(ROLE_CAPABILITIES[role])
        if role == "scoped" and caps:
            raise ValueError("Scoped accounts have no global permissions.")
        unknown = caps - CAPABILITIES
        if unknown:
            raise ValueError("unknown capabilities: " + ", ".join(sorted(unknown)))
        salt = secrets.token_bytes(16).hex(); at_text = _iso(at or datetime.now(timezone.utc))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO auth_users (username,salt,password_hash,capabilities,active,created_at) VALUES (?,?,?,?,1,?)",
                       (username, salt, self._hash_password(password, salt), json.dumps(sorted(caps)), at_text))
            if role == "scoped":
                db.execute("INSERT INTO auth_scoped VALUES(?)", (username,))

    def _user(self, username):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT username,salt,password_hash,capabilities,active FROM auth_users WHERE username=?",
                              (username,)).fetchone()

    def authenticate(self, username, password):
        if (not isinstance(username, str) or len(username) > 80
                or not isinstance(password, str) or len(password) > 256):
            return False
        _, valid = self.login_limits.check(username.strip().casefold(),
                                          lambda: self._verify(username, password))
        return bool(valid)

    def _verify(self, username, password):
        row = self._user(username)
        salt = row[1] if row else "00" * 16
        legacy = row is not None and len(row[2]) == 64
        if legacy:
            actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 120000).hex()
        else:
            actual = self._hash_password(password, salt)
        if not row or not row[4] or not hmac.compare_digest(row[2], actual):
            return False
        if legacy:
            upgraded = self._hash_password(password, salt)
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("""UPDATE auth_users SET password_hash=? WHERE username=? AND active=1
                              AND salt=? AND password_hash=?""", (upgraded, username, salt, actual))
                current = db.execute(
                    "SELECT active,password_hash FROM auth_users WHERE username=?", (username,)).fetchone()
                return bool(current and current[0] and hmac.compare_digest(current[1], upgraded))
        return True

    def capabilities(self, username):
        row = self._user(username)
        if not row or not row[4]:
            return frozenset()
        return frozenset(json.loads(row[3]))

    def has_account(self, username):
        return self._user(username) is not None

    def list_usernames(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [r[0] for r in db.execute("SELECT username FROM auth_users WHERE active=1 ORDER BY username")]

    def grant_capability(self, username, capability):
        if capability not in CAPABILITIES:
            raise ValueError("unknown capability: " + str(capability))
        self._change_capability(username, capability, grant=True)

    def revoke_capability(self, username, capability):
        self._change_capability(username, capability, grant=False)

    def _change_capability(self, username, capability, *, grant):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT capabilities FROM auth_users WHERE username=?", (username,)).fetchone()
            if row is None:
                raise KeyError(username)
            if grant and db.execute("SELECT 1 FROM auth_scoped WHERE username=?", (username,)).fetchone():
                raise ValueError("Scoped accounts have no global permissions.")
            caps = set(json.loads(row[0]))
            if grant:
                caps.add(capability)
            else:
                caps.discard(capability)
            db.execute("UPDATE auth_users SET capabilities=? WHERE username=?", (json.dumps(sorted(caps)), username))

    def create_session(self, username, *, at, ttl_seconds=3600):
        row = self._user(username)
        if not row or not row[4]:
            raise ValueError("authentication required")
        token = secrets.token_urlsafe(32)
        expires = at + timedelta(seconds=ttl_seconds)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM auth_users WHERE username=? AND active=1", (username,)).fetchone():
                raise ValueError("authentication required")
            # Keep the operational token cache separate from the immutable profile and decision logs.
            db.execute("DELETE FROM auth_sessions WHERE expires_at<=?", (_iso(at),))
            db.execute("""DELETE FROM auth_sessions WHERE rowid IN (
                SELECT rowid FROM auth_sessions ORDER BY (revoked_at IS NULL) DESC,
                created_at DESC, rowid DESC LIMIT -1 OFFSET ?)""", (MAX_SESSIONS - 1,))
            db.execute("INSERT INTO auth_sessions VALUES (?,?,?,?,NULL)",
                       (hashlib.sha256(token.encode()).hexdigest(), username, _iso(at), _iso(expires)))
        return token

    def resolve_session(self, token, *, at):
        if not isinstance(token, str) or not token:
            return None
        h = hashlib.sha256(token.encode()).hexdigest()
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("""SELECT s.username, s.expires_at, s.revoked_at, u.active
                                FROM auth_sessions s JOIN auth_users u ON u.username=s.username
                                WHERE s.token_hash=?""", (h,)).fetchone()
        if not row: return None
        username, expires, revoked, active = row
        if not active or revoked is not None or expires <= _iso(at):
            return None
        return username

    def revoke_session(self, token, *, at=None):
        if not token: return
        h = hashlib.sha256(token.encode()).hexdigest()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE auth_sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL",
                       (_iso(at or datetime.now(timezone.utc)), h))

    def revoke_user(self, username, *, at=None):
        stamp = _iso(at or datetime.now(timezone.utc))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE auth_users SET active=0 WHERE username=?", (username,))
            db.execute("UPDATE auth_sessions SET revoked_at=? WHERE username=? AND revoked_at IS NULL", (stamp, username))

    def list_sessions(self, username=None):
        with closing(sqlite3.connect(self.path)) as db:
            if username:
                return db.execute("SELECT token_hash,username,created_at,expires_at,revoked_at FROM auth_sessions WHERE username=?", (username,)).fetchall()
            return db.execute("SELECT token_hash,username,created_at,expires_at,revoked_at FROM auth_sessions").fetchall()
