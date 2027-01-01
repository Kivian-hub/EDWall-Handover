"""Separate portable decision records from private machine-local sign-in data."""
from contextlib import closing, contextmanager
import sqlite3
from .epc_workflow import live, require_access


@contextmanager
def storage(auth):
    workspace = getattr(auth, "supply_state", None)
    with closing(sqlite3.connect(workspace or auth.path)) as db:
        if workspace is not None:
            db.execute("PRAGMA trusted_schema=OFF")
            require_access(db.execute("PRAGMA quick_check").fetchall() == [("ok",)])
            require_access(not db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'auth_%'"
                                          " OR type IN ('trigger','view')").fetchall())
            db.execute("ATTACH DATABASE ? AS accounts", (str(auth.path),))
        with db:
            yield db
