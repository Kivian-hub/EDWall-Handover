"""A failed bind cannot create or modify a receiver workspace."""

from types import SimpleNamespace

import pytest

from handover.server_local import HOST, ThreadingWSGIServer, WSGIRequestHandler, serve


def test_occupied_listener_precedes_workspace_and_auth(tmp_path):
    with ThreadingWSGIServer((HOST, 0), WSGIRequestHandler) as busy:
        args = SimpleNamespace(port=busy.server_port, data_dir=tmp_path, auth_db=tmp_path / "new.sqlite")
        with pytest.raises(ValueError, match="local port is unavailable"):
            serve(args)
        assert not list(tmp_path.iterdir())
