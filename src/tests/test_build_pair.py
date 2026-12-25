from datetime import datetime, timezone
import json
import pytest
from handover.build_pair import PairError, restore_pair, snapshot_pair, tree_entries, verify_pair, sha_file, tree_digest


def test_program_and_data_pair_snapshot_verify_rollback(tmp_path):
    program = tmp_path / "program.zip"; program.write_bytes(b"build v1")
    data = tmp_path / "data"; data.mkdir(); (data / "state.json").write_text('{"generation":1}')
    pair = tmp_path / "pair"
    m = snapshot_pair(pair, program_zip=program, data_dir=data, label="v1", created_at=datetime(2026,12,25,5,0,tzinfo=timezone.utc))
    assert verify_pair(pair)["program"]["sha256"] == sha_file(program)
    assert m["data"]["treeSha256"] == tree_digest(tree_entries(data))

    # simulate upgrade: program bytes and data changed
    program.write_bytes(b"build v2"); (data / "state.json").write_text('{"generation":2}')
    restore_pair(pair, target_program=program, target_data=data)
    assert program.read_bytes() == b"build v1"
    assert json.loads((data / "state.json").read_text()) == {"generation":1}
    assert verify_pair(pair)["label"] == "v1"

    # tampered pair is refused on restore
    (pair / "program.zip").write_bytes(b"tampered")
    with pytest.raises(PairError): verify_pair(pair)
    with pytest.raises(PairError): restore_pair(pair, target_program=program, target_data=data)
