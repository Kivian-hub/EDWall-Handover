from pathlib import Path

import pytest

from handover._wire import transport


@pytest.mark.parametrize("winning", [b"same", b"different"])
def test_concurrent_directory_publish(tmp_path, monkeypatch, winning):
    destination = tmp_path / "out"
    rename = Path.rename

    def publish_competitor(stage, target):
        assert target == destination
        target.mkdir()
        (target / "manifest.json").write_bytes(winning)
        return rename(stage, target)

    # Isolate the filesystem race from manifest schema validation.
    def read(root, project, training):
        return (root / "manifest.json").read_bytes(), {}

    monkeypatch.setattr(transport, "read_directory", read)
    monkeypatch.setattr(Path, "rename", publish_competitor)
    if winning == b"same":
        transport.write_directory(destination, b"same", {}, "Example", True)
    else:
        with pytest.raises(transport.ContractError, match="IDEMPOTENCY_CONFLICT"):
            transport.write_directory(destination, b"same", {}, "Example", True)
    assert (destination / "manifest.json").read_bytes() == winning
    assert list(tmp_path.iterdir()) == [destination]
