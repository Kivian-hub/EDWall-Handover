"""Separate the published standalone suite and the explicit sibling integration suite."""

from pathlib import Path

import pytest

INTEGRATION = {"test_addressed_e04.py", "test_e04_draft.py", "test_exchange_integration.py"}


def pytest_addoption(parser):
    parser.addoption("--with-integration", action="store_true",
                     help="Require installed EDWall Contracts and Audit, including the E04 and E18 checks")


def pytest_sessionstart(session):
    if session.config.getoption("--with-integration"):
        missing = [name for name in sorted(INTEGRATION) if not Path(__file__).with_name(name).is_file()]
        if missing:
            raise pytest.UsageError("Missing required integration checks: " + ", ".join(missing))


def pytest_ignore_collect(collection_path, config):
    if collection_path.name in INTEGRATION and not config.getoption("--with-integration"):
        return True
    return None


def pytest_terminal_summary(terminalreporter, config):
    label = "standalone + Contracts/Audit integration" if config.getoption("--with-integration") else (
        "standalone only (use --with-integration for Contracts/Audit)")
    terminalreporter.write_line("Handover scope: " + label)
