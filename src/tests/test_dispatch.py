"""Tests for durable multi-recipient Handover dispatcher."""

from datetime import datetime, timedelta, timezone

import pytest

from handover.dispatch import DispatchConflict, DispatchStore


AT = datetime.fromisoformat("2026-12-24T12:00:00+00:00")


def test_partial_delivery_retry_and_no_duplicate(tmp_path):
    store = DispatchStore(tmp_path / "dispatch.sqlite")
    payload = b'{"training":true}'
    state = store.enqueue("D-1", ["audit", "three"], payload, actor="handover", at=AT)
    assert state["allDelivered"] is False and all(x["state"] == "pending" for x in state["recipients"])

    sent = []
    def deliver(recipient, body):
        if recipient == "three":
            raise ConnectionError("recipient unavailable")
        sent.append((recipient, body))
    after = store.attempt("D-1", deliver, at=AT + timedelta(seconds=1))
    assert [r["state"] for r in after["recipients"]] == ["delivered", "retry"]
    assert after["allDelivered"] is False and after["somePending"] is True
    assert sent == [("audit", payload)]

    # A fresh store instance (restart) sees the same durable queue; only failed recipient retried.
    restarted = DispatchStore(tmp_path / "dispatch.sqlite")
    assert restarted.status("D-1") == after
    def deliver_later(recipient, body):
        sent.append((recipient, body))
    done = restarted.attempt("D-1", deliver_later, at=AT + timedelta(seconds=2))
    assert done["allDelivered"] is True
    assert [r["attempts"] for r in done["recipients"]] == [1, 2]
    assert sent == [("audit", payload), ("three", payload)]

    # idempotent re-enqueue does not recreate attempts; conflict is rejected
    again = restarted.enqueue("D-1", ["three", "audit"], payload, actor="handover", at=AT)
    assert again["allDelivered"] is True and [r["attempts"] for r in again["recipients"]] == [1, 2]
    with pytest.raises(DispatchConflict):
        restarted.enqueue("D-1", ["audit", "three"], payload + b"x", actor="handover", at=AT)
    with pytest.raises(DispatchConflict):
        restarted.enqueue("D-1", ["audit"], payload, actor="handover", at=AT)
    assert restarted.get_payload("D-1") == payload


def test_enqueue_validation_and_status_missing(tmp_path):
    store = DispatchStore(tmp_path / "dispatch.sqlite")
    with pytest.raises(ValueError):
        store.enqueue("D", [], b"x", actor="a", at=AT)
    with pytest.raises(ValueError):
        store.enqueue("D", ["a", "a"], b"x", actor="a", at=AT)
    assert store.status("missing") is None
    with pytest.raises(KeyError):
        store.attempt("missing", lambda *_: None, at=AT)
