"""cli.py: the arguments, the configuration from the environment, the senders, the loop and the command."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from buzzpulse import cli, clock
from buzzpulse.cli import announce, build_parser, configure, loop, main, parse_since, senders
from buzzpulse.clock import Zone
from buzzpulse.errors import SlackError
from buzzpulse.topics import load_topics


def test_parser_defaults():
    args = build_parser().parse_args([])
    assert (args.interval, args.days, args.x_interval, args.slack_since) == (300, 7, 600, None)
    assert not (
        args.once
        or args.dry_run
        or args.no_x
        or args.no_slack
        or args.mark_slack_sent
        or args.style_tabs
    )


def test_parser_reads_every_option():
    args = build_parser().parse_args(
        [
            "--once",
            "--dry-run",
            "--interval",
            "60",
            "--days",
            "3",
            "--x-interval",
            "120",
            "--slack-since",
            "2026-12-08T12:00",
            "--no-x",
            "--no-slack",
            "--mark-slack-sent",
            "--style-tabs",
        ]
    )
    assert (
        args.once,
        args.dry_run,
        args.no_x,
        args.no_slack,
        args.mark_slack_sent,
        args.style_tabs,
    ) == (True,) * 6
    assert (args.interval, args.days, args.x_interval, args.slack_since) == (
        60,
        3,
        120,
        "2026-12-08T12:00",
    )


@pytest.mark.parametrize("raw", [None, ""])
def test_parse_since_without_a_value_is_none(raw):
    assert parse_since(raw) is None


def test_parse_since_puts_a_naive_time_in_the_display_zone():
    clock.configure(Zone("Asia/Tokyo", "JST", ZoneInfo("Asia/Tokyo")))
    assert parse_since("2026-12-08T12:00") == datetime(2026, 12, 8, 3, 0, tzinfo=UTC)


def test_parse_since_keeps_an_offset_in_the_value():
    assert parse_since("2026-12-08T12:00+02:00").utcoffset() == timedelta(hours=2)


def test_parse_since_rejects_junk():
    with pytest.raises(SystemExit, match="not an ISO date"):
        parse_since("not a date")


def test_configure_reads_the_topics_the_spreadsheet_and_the_zone(monkeypatch):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setenv("TIMEZONE", "Asia/Tokyo")
    monkeypatch.setattr(cli.Sheets, "from_env", lambda: "a sheet")
    topics, sheet = configure(dry_run=False)
    assert [t.name for t in topics] == ["mentions"]
    assert sheet == "a sheet"
    assert clock.zone().name == "Asia/Tokyo"


def test_configure_exits_on_a_bad_configuration():
    with pytest.raises(SystemExit, match="configuration: TERMS is not set"):
        configure(dry_run=True)


def test_configure_exits_on_a_source_that_does_not_exist(monkeypatch):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setenv("SOURCES_OFF", "reddit")
    with pytest.raises(SystemExit, match="configuration: SOURCES_OFF names no source: reddit"):
        configure(dry_run=True)


def test_configure_runs_without_a_spreadsheet_in_dry_run(monkeypatch):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setattr(cli.Sheets, "from_env", lambda: None)
    _, sheet = configure(dry_run=True)
    assert sheet is None


def test_configure_exits_without_a_spreadsheet_otherwise(monkeypatch):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setattr(cli.Sheets, "from_env", lambda: None)
    with pytest.raises(SystemExit, match="set SPREADSHEET_ID"):
        configure(dry_run=False)


def test_senders_make_one_sender_per_topic_with_slack(monkeypatch):
    monkeypatch.setenv("TOPICS", "a,b")
    monkeypatch.setenv("TOPIC_A_TERMS", "x")
    monkeypatch.setenv("TOPIC_B_TERMS", "y")
    monkeypatch.setenv("TOPIC_A_SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/x")
    monkeypatch.setattr(cli, "Slack", lambda channel_id, webhook: ("slack", channel_id, webhook))
    assert senders(load_topics()) == {"a": ("slack", None, "https://hooks.slack.com/services/x")}


def test_senders_skip_a_topic_whose_credential_is_missing(monkeypatch):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setenv("SLACK_CHANNEL_ID", "C1")

    def no_credential(channel_id, webhook):
        raise SlackError("set SLACK_BOT_TOKEN or SLACK_USER_TOKEN")

    monkeypatch.setattr(cli, "Slack", no_credential)
    assert senders(load_topics()) == {}


def test_announce_says_which_steps_are_on_and_how_often_it_runs(capsys):
    announce(
        build_parser().parse_args([]), sheet="a sheet", slacks={"acme": "a sender"}, with_x=True
    )
    out, err = capsys.readouterr()
    assert out == "X on · spreadsheet on · slack acme · every 300s\n"
    assert err == ""


def test_announce_warns_when_slack_is_off(capsys):
    announce(build_parser().parse_args(["--once"]), sheet=None, slacks={}, with_x=False)
    out, err = capsys.readouterr()
    assert out == "X off · spreadsheet off · slack off\n"
    assert "warning: Slack is off" in err


def test_loop_runs_once_with_the_window_and_the_slack_since(monkeypatch):
    runs = []
    monkeypatch.setattr(cli, "run_once", lambda *args: runs.append(args))
    args = build_parser().parse_args(["--once", "--days", "3", "--slack-since", "2026-12-08T12:00"])
    loop(args, topics=("t",), sheet="a sheet", slacks={}, with_x=True)
    assert runs == [
        (("t",), "a sheet", {}, 3, True, False, datetime(2026, 12, 8, 12, 0, tzinfo=UTC))
    ]


def test_loop_outlives_a_failing_run(monkeypatch, capsys):
    def fail(*args):
        raise RuntimeError("down")

    monkeypatch.setattr(cli, "run_once", fail)
    loop(build_parser().parse_args(["--once"]), (), None, {}, False)
    assert "RuntimeError: down" in capsys.readouterr().err


def test_loop_sleeps_between_runs_and_polls_x_by_its_own_interval(monkeypatch):
    """--interval 300 and --x-interval 600: X is polled on the first run and every second one after it."""
    polled, slept, now = [], [], [1000.0]
    monkeypatch.setattr(
        cli,
        "run_once",
        lambda topics, sheet, slacks, days, with_x, dry_run, since: polled.append(with_x),
    )
    monkeypatch.setattr(cli.time, "time", lambda: now[0])

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds
        if len(slept) == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", sleep)
    with pytest.raises(KeyboardInterrupt):
        loop(build_parser().parse_args([]), (), None, {}, True)
    assert slept == [300, 300, 300]
    assert polled == [True, False, True]


@pytest.fixture
def command(monkeypatch, tmp_path):
    """Run the command from an empty directory (no .env), without touching the system certificates; the arguments go in."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.truststore, "inject_into_ssl", lambda: None)

    def run(*argv: str) -> None:
        monkeypatch.setattr(cli.sys, "argv", ["buzzpulse", *argv])
        main()

    return run


def test_main_with_mark_slack_sent_marks_and_exits(monkeypatch, command):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setattr(cli.Sheets, "from_env", lambda: "a sheet")
    marked = []
    monkeypatch.setattr(
        cli,
        "mark_slack_sent",
        lambda sheet, topics: marked.append((sheet, [t.name for t in topics])),
    )
    monkeypatch.setattr(cli, "loop", lambda *args: pytest.fail("the loop must not run"))
    command("--mark-slack-sent")
    assert marked == [("a sheet", ["mentions"])]


def test_main_with_style_tabs_styles_the_tabs_rewrites_the_overview_and_exits(
    monkeypatch, command, capsys
):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setattr(cli.Sheets, "from_env", lambda: "a sheet")
    done = []
    monkeypatch.setattr(
        cli,
        "style_tabs",
        lambda sheet, topics: done.append(("styled", sheet)) or ["Mentions", "Log"],
    )
    monkeypatch.setattr(cli, "write_notes", lambda sheet, topics: done.append(("notes", sheet)))
    monkeypatch.setattr(cli, "loop", lambda *args: pytest.fail("the loop must not run"))
    command("--style-tabs")
    assert done == [("styled", "a sheet"), ("notes", "a sheet")]
    assert "styled: Mentions, Log" in capsys.readouterr().out


def test_main_in_dry_run_touches_neither_x_nor_slack(monkeypatch, command, capsys):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setenv("X_BEARER_TOKEN", "paid")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/x")
    monkeypatch.setattr(cli.Sheets, "from_env", lambda: None)
    runs = []
    monkeypatch.setattr(
        cli,
        "loop",
        lambda args, topics, sheet, slacks, with_x: runs.append((sheet, slacks, with_x)),
    )
    command("--dry-run")
    assert runs == [(None, {}, False)]
    assert "dry-run" in capsys.readouterr().out


def test_run_exits_130_on_ctrl_c(monkeypatch):
    def interrupted():
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "main", interrupted)
    with pytest.raises(SystemExit) as exc_info:
        cli.run()
    assert exc_info.value.code == 130
