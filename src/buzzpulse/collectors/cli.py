"""The command line the collectors share: the topic's mentions since a date, as a markdown table and, with --json, a file."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from buzzpulse.errors import FetchError
from buzzpulse.topics import Topic, cli_topic

__all__ = ["Fetch", "Table", "print_table", "run", "since_arg"]

Fetch = Callable[[Topic, datetime, argparse.Namespace], list[dict]]


@dataclass(frozen=True)
class Table:
    """How a collector prints its records: what they are called, the columns, the cells of one record, and the order."""

    noun: str  # in the count line: posts, items, articles
    columns: tuple[str, ...]
    cells: Callable[[dict], Sequence[object]]
    sort_key: Callable[[dict], object]  # the records are listed from the highest down


def since_arg(raw: str | None) -> datetime:
    """--since as a UTC datetime; 7 days ago when not given."""
    if raw:
        return datetime.fromisoformat(raw).replace(tzinfo=UTC)
    return datetime.now(UTC) - timedelta(days=7)


def print_table(mentions: list[dict], table: Table, since: datetime) -> None:
    """Print the count line and the markdown table."""
    print(f"{len(mentions)} {table.noun} since {since.date()}\n")
    print("| " + " | ".join(table.columns) + " |")
    print("|" + " --- |" * len(table.columns))
    for m in mentions:
        print("| " + " | ".join(str(c) for c in table.cells(m)) + " |")


def run(
    doc: str | None,
    fetch: Fetch,
    table: Table,
    add_arguments: Callable[[argparse.ArgumentParser], None] | None = None,
) -> None:
    """Parse the arguments, fetch for the topic and print. Exit with the message on a FetchError, with 130 on Ctrl-C."""
    ap = argparse.ArgumentParser(
        description=doc, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--since", help="earliest date, YYYY-MM-DD (default: 7 days ago)")
    ap.add_argument("--topic", help="topic of TOPICS whose terms to search (default: the first)")
    if add_arguments is not None:
        add_arguments(ap)
    ap.add_argument("--json", help="write the normalized records to this file")
    args = ap.parse_args()
    try:
        topic = cli_topic(args.topic)
        since = since_arg(args.since)
        mentions = sorted(fetch(topic, since, args), key=table.sort_key, reverse=True)
    except FetchError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)
    if args.json:
        Path(args.json).write_text(json.dumps(mentions, ensure_ascii=False, indent=2))
    print_table(mentions, table, since)
