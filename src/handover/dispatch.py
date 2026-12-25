"""Durable local dispatcher for Handover outgoing packages (synthetic training use).

One dispatch is a payload plus a fixed set of named recipients.  Delivery is attempted
independently per recipient; a failed recipient stays retryable while successful
recipients are not delivered again.  State is durable in SQLite and the payload is
stored content-addressed beside it.
"""

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import sqlite3


class DispatchConflict(ValueError):
    pass


def _utc(at):
    if at.tzinfo is None:
        raise ValueError("timezone-aware time required")
    return at.astimezone(timezone.utc).isoformat()


class DispatchStore:
    def __init__(self, path):
        self.path = Path(path)
        self.payload_dir = self.path.parent / (self.path.stem + "-payloads")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.payload_dir.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA busy_timeout=5000")
            db.execute("""CREATE TABLE IF NOT EXISTS dispatches (
                dispatch_id TEXT PRIMARY KEY, payload_sha256 TEXT NOT NULL,
                payload_size INTEGER NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS deliveries (
                dispatch_id TEXT NOT NULL, recipient TEXT NOT NULL, state TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT, updated_at TEXT NOT NULL,
                delivered_at TEXT,
                PRIMARY KEY (dispatch_id, recipient))""")

    def enqueue(self, dispatch_id, recipients, payload, *, actor, at):
        if not dispatch_id.strip(): raise ValueError("dispatch_id required")
        if not recipients: raise ValueError("at least one recipient is required")
        recips = list(recipients)
        if len(set(recips)) != len(recips) or any(not str(x).strip() for x in recips):
            raise ValueError("recipients must be unique non-empty names")
        raw = bytes(payload); digest = sha256(raw).hexdigest()
        stored = self.payload_dir / (digest + ".bin")
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT payload_sha256, payload_size FROM dispatches WHERE dispatch_id=?",
                                 (dispatch_id,)).fetchone()
                if row is not None:
                    if row != (digest, len(raw)): raise DispatchConflict("dispatch ID already has different payload")
                    existing = {r[0] for r in db.execute("SELECT recipient FROM deliveries WHERE dispatch_id=?", (dispatch_id,))}
                    if set(recips) != existing: raise DispatchConflict("dispatch ID already has different recipients")
                    db.rollback(); return self.status(dispatch_id)
                if not stored.exists(): stored.write_bytes(raw)
                at_text = _utc(at)
                db.execute("INSERT INTO dispatches VALUES (?,?,?,?,?)", (dispatch_id, digest, len(raw), actor, at_text))
                for r in recips:
                    db.execute("INSERT INTO deliveries (dispatch_id,recipient,state,attempts,updated_at) VALUES (?,?,?,0,?)",
                               (dispatch_id, r, "pending", at_text))
                db.commit()
            except Exception:
                db.rollback(); raise
        return self.status(dispatch_id)

    def get_payload(self, dispatch_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT payload_sha256 FROM dispatches WHERE dispatch_id=?", (dispatch_id,)).fetchone()
        if not row: return None
        return (self.payload_dir / (row[0] + ".bin")).read_bytes()

    def attempt(self, dispatch_id, deliver, *, at):
        """Attempt every not-yet-delivered recipient independently; durable on errors.
        deliver(recipient, payload_bytes) should raise on unavailability."""
        payload = self.get_payload(dispatch_id)
        if payload is None: raise KeyError(dispatch_id)
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT recipient FROM deliveries WHERE dispatch_id=? AND state!='delivered' ORDER BY recipient", (dispatch_id,)).fetchall()
        for (recipient,) in rows:
            try:
                deliver(recipient, payload)
            except Exception as error:
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute("UPDATE deliveries SET state='retry', attempts=attempts+1, last_error=?, updated_at=? WHERE dispatch_id=? AND recipient=?",
                               ((type(error).__name__ + ": " + str(error))[:500], _utc(at), dispatch_id, recipient))
            else:
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute("UPDATE deliveries SET state='delivered', attempts=attempts+1, last_error=NULL, updated_at=?, delivered_at=? WHERE dispatch_id=? AND recipient=?",
                               (_utc(at), _utc(at), dispatch_id, recipient))
        return self.status(dispatch_id)

    def status(self, dispatch_id):
        with closing(sqlite3.connect(self.path)) as db:
            head = db.execute("SELECT payload_sha256,payload_size,actor,created_at FROM dispatches WHERE dispatch_id=?", (dispatch_id,)).fetchone()
            if head is None: return None
            rows = db.execute("SELECT recipient,state,attempts,last_error,updated_at,delivered_at FROM deliveries WHERE dispatch_id=? ORDER BY recipient", (dispatch_id,)).fetchall()
        state = {"dispatchId": dispatch_id, "payloadSha256": head[0], "payloadSize": head[1],
                 "actor": head[2], "createdAt": head[3], "recipients": [
                    {"recipient": r[0], "state": r[1], "attempts": r[2], "lastError": r[3],
                     "updatedAt": r[4], "deliveredAt": r[5]} for r in rows]}
        state["allDelivered"] = all(r[1] == "delivered" for r in rows)
        state["somePending"] = any(r[1] != "delivered" for r in rows)
        return state

    def dispatches(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [r[0] for r in db.execute("SELECT dispatch_id FROM dispatches ORDER BY rowid")]
