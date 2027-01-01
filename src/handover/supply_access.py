"""Revocation and reinstatement of one original named Supply assignment.

Authentication records stay in the machine-local accounts database. The
business ledger and the independent original assignment are never rewritten.
"""
from .auth import _iso
from .epc_workflow import live, require_access as check
from .followup import encode
from .intake import exact_text
from .scoped import fingerprint
from .addressed import document

OPERATIONS = {"inspectProfile", "revokeProfile", "restoreProfile"}


def _profile(db, store, user):
    check(user in store.users)
    role = store.users[user]
    check(role in ("R13", "R14", "R15") and user == store.project + "-" + role
          and store.accounts[role] == user)
    row = db.execute("""SELECT u.created_at,u.active FROM auth_users u
        JOIN auth_scoped s ON u.username=s.username
        WHERE u.username=? AND u.capabilities='[]'""", (user,)).fetchone()
    check(row and row[1] in (0, 1))
    profile = dict(project=store.project, scopeSha256=store.pin, account=user,
                   role=role, enrolledAt=row[0], globalPermissions=[])
    return profile, bool(row[1])


def _history(db, profile):
    events = []
    for raw, in db.execute("SELECT body FROM auth_profile_events WHERE username=? ORDER BY seq",
                           (profile["account"],)):
        e = document(raw, "profile-event")
        body = {k:v for k,v in e.items() if k != "id"}
        check(e["id"] == fingerprint(body) and e["profile"] == profile
              and e["previous"] == (events[-1]["id"] if events else None)
              and e["action"] == ("restoreProfile" if len(events)%2 else "revokeProfile")
              and e["actor"] == profile["project"]+"-R17"
              and (not events or e["at"] >= events[-1]["at"]))
        events.append(e)
    return events


def manage(db, store, actor, data, at):
    """Called under the same immediate transaction as the live session check."""
    check(actor == store.project+"-R17" and actor not in store.users)
    profile, active = _profile(db, store, data["account"])
    events = _history(db, profile)
    check(active == (len(events)%2 == 0))
    previous = events[-1]["id"] if events else None
    action = data["action"]
    if action == "inspectProfile":
        check(set(data) == {"action","account"})
        return dict(profile=profile, active=active, previous=previous, history=events)
    check(action in ("revokeProfile","restoreProfile")
          and set(data) == {"action","account","profile","previous","requestId"}
          and data["profile"] == profile and exact_text(data["requestId"])
          and len(data["requestId"]) <= 100)
    if events and events[-1]["requestId"] == data["requestId"]:
        check(events[-1]["action"] == action and events[-1]["previous"] == data["previous"])
        return dict(event=events[-1], replayed=True)
    stamp = _iso(at)
    check(data["previous"] == previous and active == (action == "revokeProfile")
          and (not events or stamp >= events[-1]["at"])
          and all(e["requestId"] != data["requestId"] for e in events))
    user = profile["account"]
    count = db.execute("""UPDATE auth_sessions SET revoked_at=?
                           WHERE username=? AND revoked_at IS NULL""", (stamp,user)).rowcount
    check(db.execute("UPDATE auth_users SET active=? WHERE username=? AND active=?",
                     (int(not active),user,int(active))).rowcount == 1)
    event = dict(action=action, actor=actor, profile=profile, previous=previous, at=stamp,
                 requestId=data["requestId"], invalidatedSessions=count, active=not active,
                 newLoginRequired=True)
    event["id"] = fingerprint(event)
    db.execute("INSERT INTO auth_profile_events VALUES (?,?,?)", (user,len(events)+1,encode(event)))
    return dict(event=event, replayed=False)


def historical_author(db, store, user, at):
    """A later named suspension leaves earlier work intact. Untracked revocation fails closed."""
    if not db.execute("SELECT 1 FROM auth_profile_events WHERE username=?", (user,)).fetchone():
        return bool(live(db, user))
    profile, active = _profile(db, store, user)
    events = _history(db, profile)
    check(active == (len(events)%2 == 0))
    # This local identity may have been enrolled on reopening a portable copy.
    # Verify the original actor again in store.event, independently of local access.
    return sum(event["at"] <= at for event in events) % 2 == 0


def current_link(db, store, user, data):
    """Qualify private links after reinstatement without modifying saved business events."""
    if not db.execute("SELECT 1 FROM auth_profile_events WHERE username=?", (user,)).fetchone():
        return data, None
    profile, active = _profile(db,store,user)
    events = _history(db,profile)
    check(active and events[-1]["action"] == "restoreProfile")
    link = dict(store.subject, accessId=events[-1]["id"])
    if data["action"] == "view":
        return data, link
    check(data.get("subject") == link)
    return dict(data, subject=store.subject), link

