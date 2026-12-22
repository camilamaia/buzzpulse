"""The package itself: its version, and python -m buzzpulse."""

from __future__ import annotations

import importlib
import importlib.metadata
import runpy

import buzzpulse
from buzzpulse import cli


def test_version_is_the_installed_one():
    assert buzzpulse.__version__ == importlib.metadata.version("buzzpulse")


def test_version_is_zero_in_a_checkout_that_is_not_installed(monkeypatch):
    def not_installed(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", not_installed)
    try:
        assert importlib.reload(buzzpulse).__version__ == "0"
    finally:
        monkeypatch.undo()
        importlib.reload(buzzpulse)


def test_python_m_buzzpulse_runs_the_command(monkeypatch):
    runs = []
    monkeypatch.setattr(cli, "run", lambda: runs.append("run"))
    runpy.run_module("buzzpulse", run_name="__main__")
    assert runs == ["run"]
