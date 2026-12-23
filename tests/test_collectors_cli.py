"""collectors/cli.py: the command line the collectors share, with a fake fetch."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from buzzpulse.collectors import cli
from buzzpulse.collectors.cli import Table, print_table, run, since_arg
from buzzpulse.errors import FetchError

TABLE = Table("posts", ("Likes", "Text"), lambda m: (m["likes"], m["text"]), lambda m: m["likes"])


def test_since_arg_reads_a_date_as_utc():
    assert since_arg("2026-12-06") == datetime(2026, 12, 6, tzinfo=UTC)


def test_since_arg_defaults_to_seven_days_ago(frozen_now):
    assert since_arg(None) == frozen_now - timedelta(days=7)


def test_print_table_writes_the_count_and_a_markdown_table(capsys):
    print_table([{"likes": 3, "text": "hi"}], TABLE, datetime(2026, 12, 6, tzinfo=UTC))
    assert (
        capsys.readouterr().out
        == "1 posts since 2026-12-06\n\n| Likes | Text |\n| --- | --- |\n| 3 | hi |\n"
    )


@pytest.fixture
def command(monkeypatch, tmp_path):
    """Run the command of a collector from an empty directory (no .env) with TERMS=acme; the arguments go in."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TERMS", "acme")

    def argv(*args: str) -> None:
        monkeypatch.setattr(cli.sys, "argv", ["collector", *args])

    return argv


def test_run_fetches_for_the_topic_sorts_and_writes_the_json(command, tmp_path, capsys):
    out = tmp_path / "out.json"
    command("--since", "2026-12-06", "--json", str(out))
    seen = []

    def fetch(topic, since, args):
        seen.append((topic.name, since))
        return [{"likes": 1, "text": "low"}, {"likes": 5, "text": "high"}]

    run("doc", fetch, TABLE)
    assert seen == [("mentions", datetime(2026, 12, 6, tzinfo=UTC))]
    assert json.loads(out.read_text()) == [
        {"likes": 5, "text": "high"},
        {"likes": 1, "text": "low"},
    ]
    assert "| 5 | high |\n| 1 | low |\n" in capsys.readouterr().out


def test_run_adds_the_collectors_own_arguments(command):
    command("--forum", "meta.discourse.org")
    seen = []

    def fetch(topic, since, args):
        seen.append(args.forum)
        return []

    run(None, fetch, TABLE, lambda ap: ap.add_argument("--forum"))
    assert seen == ["meta.discourse.org"]


def test_run_exits_with_the_fetch_error(command):
    command()

    def down(topic, since, args):
        raise FetchError("HTTP 503 at https://api.example.com")

    with pytest.raises(SystemExit, match="HTTP 503"):
        run(None, down, TABLE)


def test_run_exits_130_on_ctrl_c(command):
    command()

    def interrupted(topic, since, args):
        raise KeyboardInterrupt

    with pytest.raises(SystemExit) as exc_info:
        run(None, interrupted, TABLE)
    assert exc_info.value.code == 130
