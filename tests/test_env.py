"""env.py: the .env, list variables and tab names."""

from __future__ import annotations

import pytest

from buzzpulse.env import SOURCES, env_list, load_dotenv, sources_off, tab_name
from buzzpulse.errors import ConfigError


@pytest.mark.parametrize(
    ("line", "value"),
    [
        pytest.param('T_A="one"', "one", id="double-quotes"),
        pytest.param(
            'T_A="acme.io",acmeio',
            '"acme.io",acmeio',
            id="a-quoted-term-in-a-list-keeps-its-quotes",
        ),
        pytest.param("T_A='\"acme cloud\"'", '"acme cloud"', id="single-quotes-around-double-ones"),
        pytest.param("T_A = spaced ", "spaced", id="spaces-around"),
    ],
)
def test_load_dotenv_strips_one_pair_of_quotes_and_keeps_inner_ones(tmp_path, environ, line, value):
    (tmp_path / ".env").write_text(f"# a comment\n{line}\nno equals sign\n")
    load_dotenv(tmp_path / ".env")
    assert environ["T_A"] == value


def test_load_dotenv_does_not_override_the_environment(tmp_path, environ):
    environ["T_A"] = "shell"
    (tmp_path / ".env").write_text("T_A=file\n")
    load_dotenv(tmp_path / ".env")
    assert environ["T_A"] == "shell"


def test_load_dotenv_without_a_file_changes_nothing(tmp_path, environ):
    before = dict(environ)
    load_dotenv(tmp_path / "missing")
    assert environ == before


@pytest.mark.parametrize(
    ("raw", "default", "items"),
    [
        pytest.param(" a, b ,,c ", (), ("a", "b", "c"), id="split-stripped-blanks-dropped"),
        pytest.param(" , ", ("d",), ("d",), id="only-blanks-takes-the-default"),
    ],
)
def test_env_list_splits_a_variable(monkeypatch, raw, default, items):
    monkeypatch.setenv("T_L", raw)
    assert env_list("T_L", default) == items


def test_env_list_unset_takes_the_default():
    assert env_list("T_UNSET", ("x",)) == ("x",)


def test_sources_off_is_empty_unless_configured():
    assert sources_off() == frozenset()


def test_sources_off_reads_the_names_in_any_case(monkeypatch):
    monkeypatch.setenv("SOURCES_OFF", "GoogleNews, bingnews,")
    assert sources_off() == {"googlenews", "bingnews"}


def test_sources_off_refuses_a_name_that_is_no_source(monkeypatch):
    monkeypatch.setenv("SOURCES_OFF", "x,reddit,google news")
    with pytest.raises(
        ConfigError,
        match=r"SOURCES_OFF names no source: google news, reddit \(the sources are bluesky",
    ):
        sources_off()
    assert "googlenews" in SOURCES


def test_tab_name_defaults():
    assert (tab_name("overview"), tab_name("log"), tab_name("state")) == (
        "Overview",
        "Log",
        "State",
    )


def test_tab_name_reads_the_variable(monkeypatch):
    monkeypatch.setenv("SHEET_LOG_TAB", "Runs")
    assert tab_name("log") == "Runs"
