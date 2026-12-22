"""cli.py: the arguments and their parsing."""

from __future__ import annotations

from datetime import timezone

import pytest

from buzzpulse.cli import build_parser, parse_since


def test_parser_defaults():
    args = build_parser().parse_args([])
    assert (args.interval, args.days, args.x_interval) == (300, 7, 600)
    assert not (args.once or args.dry_run or args.no_x or args.no_slack or args.mark_slack_sent)


def test_parse_since_uses_the_display_zone_and_rejects_junk():
    assert parse_since(None) is None
    assert parse_since("2026-12-08T12:00").tzinfo == timezone.utc
    with pytest.raises(SystemExit):
        parse_since("not a date")
