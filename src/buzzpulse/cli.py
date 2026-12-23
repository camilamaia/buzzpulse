"""The buzzpulse command: run the monitor once, in a loop, or mark the pending rows as sent.

Each step turns itself on when its credential is in the .env (read from the current
directory), and --no-x and --no-slack turn them off:
  X        X_BEARER_TOKEN. Paid per post read, every --x-interval seconds. Continues
           from the since_id in the State tab; without one it starts at the topic's X
           start time (X_START_TIME, or TOPIC_<NAME>_X_START_TIME), else at the last
           scan, else 10 minutes before now.
  Slack    SLACK_WEBHOOK_URL, or SLACK_USER_TOKEN (xoxp-, posts as you) or
           SLACK_BOT_TOKEN (xoxb-), + SLACK_CHANNEL_ID, shared by the topics unless one
           has its own (TOPIC_<NAME>_SLACK_CHANNEL_ID or _SLACK_WEBHOOK_URL). Accounts
           with 1000+ followers get a standalone message, the rest go grouped. With
           several topics every message starts with the topic's name.

SHEET_TAB or TOPIC_<NAME>_SHEET_TAB names each topic's tab (default "<Name> mentions"),
SHEET_OVERVIEW_TAB, SHEET_LOG_TAB and SHEET_STATE_TAB the other three (defaults
"Overview", "Log", "State") and TIMEZONE the zone of the times shown (default UTC).

Usage (python -m buzzpulse is the same command):
    uv run buzzpulse --dry-run          # collect, show the new rows and the messages; write and send nothing
    uv run buzzpulse --once             # one run and exit (cron, or a GitHub Actions workflow)
    uv run buzzpulse                    # keep running, every 5 minutes
    uv run buzzpulse --mark-slack-sent  # mark every row still to send as skipped, without sending, and exit
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from datetime import datetime

import truststore

from buzzpulse import clock
from buzzpulse.clock import Zone
from buzzpulse.delivery import mark_slack_sent
from buzzpulse.overview import write_notes
from buzzpulse.style import style_tabs
from buzzpulse.env import load_dotenv, sources_off
from buzzpulse.errors import ConfigError, SheetsError, SlackError
from buzzpulse.monitor import run_once
from buzzpulse.sheets import Sheets
from buzzpulse.sinks.slack import Slack
from buzzpulse.topics import Topic, load_topics

__all__ = ["build_parser", "main", "parse_since", "run"]


def build_parser() -> argparse.ArgumentParser:
    """Build the command's argument parser."""
    ap = argparse.ArgumentParser(
        prog="buzzpulse", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--once", action="store_true", help="one run and exit")
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="write and send nothing; show the new rows and the messages",
    )
    ap.add_argument("--interval", type=int, default=300, help="seconds between runs (default 300)")
    ap.add_argument("--days", type=int, default=7, help="search window in days (default 7)")
    ap.add_argument(
        "--x-interval", type=int, default=600, help="seconds between X queries (default 600)"
    )
    ap.add_argument(
        "--slack-since",
        help="mark as skipped, instead of sending, the posts earlier than this time in TIMEZONE (e.g. 2026-12-08T12:00)",
    )
    ap.add_argument("--no-x", action="store_true", help="do not query the X API")
    ap.add_argument("--no-slack", action="store_true", help="do not post to Slack")
    ap.add_argument(
        "--mark-slack-sent",
        action="store_true",
        help="mark every row still to send as skipped, without sending, and exit",
    )
    ap.add_argument(
        "--style-tabs",
        action="store_true",
        help="give the monitor's tabs their look again (header, widths, banding, formats), rewrite the overview, and exit",
    )
    return ap


def parse_since(raw: str | None) -> datetime | None:
    """--slack-since as a time in TIMEZONE (an offset in the value wins)."""
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        sys.exit(f"--slack-since: not an ISO date: {raw!r}")
    return dt if dt.tzinfo else dt.replace(tzinfo=clock.zone().tz)


def configure(dry_run: bool) -> tuple[tuple[Topic, ...], Sheets | None]:
    """Read the topics, the spreadsheet and the display zone from the environment; exit on a bad configuration."""
    try:
        topics = load_topics()
        sources_off()
        sheet = Sheets.from_env()
    except (ConfigError, SheetsError) as e:
        sys.exit(f"configuration: {e}")
    clock.configure(Zone.from_env())
    if sheet is None and not dry_run:
        sys.exit(
            "configuration: set SPREADSHEET_ID and GOOGLE_SERVICE_ACCOUNT_FILE or GOOGLE_SERVICE_ACCOUNT_JSON "
            "(see .env.example); --dry-run runs without them"
        )
    return topics, sheet


def senders(topics: tuple[Topic, ...]) -> dict[str, Slack]:
    """One Slack sender per topic that has a channel and a credential."""
    slacks: dict[str, Slack] = {}
    for topic in topics:
        if not topic.slack:
            continue
        try:
            slacks[topic.name] = Slack(topic.slack_channel_id, topic.slack_webhook)
        except SlackError:
            pass  # no credential for this channel: the tab is still updated
    return slacks


def announce(
    args: argparse.Namespace, sheet: Sheets | None, slacks: dict[str, Slack], with_x: bool
) -> None:
    """Say which steps are on, and how often the loop runs."""

    def on(v: object) -> str:
        return "on" if v else "off"

    slack_on = (
        ", ".join(sorted(slacks))
        if slacks
        else ("on" if args.dry_run and not args.no_slack else "off")
    )
    print(
        f"X {on(with_x)} · spreadsheet {on(sheet)} · slack {slack_on}"
        + (" · dry-run" if args.dry_run else "")
        + ("" if args.once or args.dry_run else f" · every {args.interval}s")
    )
    if not args.dry_run and not slacks:
        print("warning: Slack is off, only the spreadsheet will be updated", file=sys.stderr)


def loop(
    args: argparse.Namespace,
    topics: tuple[Topic, ...],
    sheet: Sheets | None,
    slacks: dict[str, Slack],
    with_x: bool,
) -> None:
    """Run once, or every --interval seconds, querying X every --x-interval seconds at most. A failing run does not end the loop."""
    slack_since = parse_since(args.slack_since)
    last_x = 0.0
    while True:
        poll_now = with_x and time.time() - last_x >= args.x_interval
        try:
            run_once(topics, sheet, slacks, args.days, poll_now, args.dry_run, slack_since)
            if poll_now:
                last_x = time.time()
        except Exception:  # noqa: BLE001  (the loop outlives any run)
            traceback.print_exc()
        if args.once or args.dry_run:
            break
        time.sleep(args.interval)


def main() -> None:
    """Command line: configure from the environment and run once, in a loop, or the one-off --mark-slack-sent."""
    args = build_parser().parse_args()
    truststore.inject_into_ssl()  # use the system certificates (corporate proxy included)
    load_dotenv()
    topics, sheet = configure(args.dry_run)
    if args.mark_slack_sent:
        mark_slack_sent(sheet, topics)  # type: ignore[arg-type]
        return
    if args.style_tabs:
        print("styled: " + ", ".join(style_tabs(sheet, topics)))  # type: ignore[arg-type]
        write_notes(sheet, topics)  # type: ignore[arg-type]
        return
    with_x = (
        bool(os.environ.get("X_BEARER_TOKEN")) and not args.no_x and not args.dry_run
    )  # dry-run never touches X, which is paid
    slacks = senders(topics) if not args.dry_run and not args.no_slack else {}
    announce(args, sheet, slacks, with_x)
    loop(args, topics, sheet, slacks, with_x)


def run() -> None:
    """Entry point of the buzzpulse command and of python -m buzzpulse: main(), and exit code 130 on Ctrl-C."""
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    run()
