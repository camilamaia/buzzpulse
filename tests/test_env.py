"""env.py: the .env, list variables and tab names."""

from __future__ import annotations

import os

from buzzpulse.env import env_list, load_dotenv, tab_name


def test_load_dotenv_strips_one_pair_of_quotes_and_keeps_inner_ones(tmp_path, monkeypatch):
    for name in ("T_A", "T_B", "T_C", "T_D"):
        monkeypatch.delenv(name, raising=False)  # so the values set below are undone
    env = tmp_path / ".env"
    env.write_text('T_A="one"\nT_B="acme.io",acmeio\nT_C=\'"acme cloud"\'\n# a comment\nT_D = spaced \nno equals sign\n')
    load_dotenv(env)
    assert os.environ["T_A"] == "one"
    assert os.environ["T_B"] == '"acme.io",acmeio'
    assert os.environ["T_C"] == '"acme cloud"'
    assert os.environ["T_D"] == "spaced"


def test_load_dotenv_does_not_override_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("T_A", "shell")
    (tmp_path / ".env").write_text("T_A=file\n")
    load_dotenv(tmp_path / ".env")
    assert os.environ["T_A"] == "shell"


def test_load_dotenv_without_a_file_is_fine(tmp_path):
    load_dotenv(tmp_path / "missing")


def test_env_list_splits_and_drops_blanks(monkeypatch):
    monkeypatch.setenv("T_L", " a, b ,,c ")
    assert env_list("T_L") == ("a", "b", "c")
    assert env_list("T_UNSET", ("x",)) == ("x",)
    monkeypatch.setenv("T_E", " , ")
    assert env_list("T_E", ("d",)) == ("d",)


def test_tab_name_defaults_and_overrides(monkeypatch):
    assert (tab_name("overview"), tab_name("log"), tab_name("state")) == ("Overview", "Log", "State")
    monkeypatch.setenv("SHEET_LOG_TAB", "Runs")
    assert tab_name("log") == "Runs"
