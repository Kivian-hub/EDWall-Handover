"""Readable filenames for the public examples. Exchange member names stay unchanged."""

from pathlib import Path


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
INPUT_NAMES = {"E04": "Requirements.json", "E16": "Observations.json", "E17": "Model.json"}
TRANSFER_NAME = "Transfer.json"


def projection_file(folder, flow):
    return folder / (INPUT_NAMES[flow] if folder == EXAMPLES else flow.lower() + ".json")
