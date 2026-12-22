"""The errors the package raises. Each one says what went wrong, never a secret."""

from __future__ import annotations

__all__ = ["BuzzpulseError", "ConfigError", "FetchError", "SheetsError", "SlackError"]


class BuzzpulseError(Exception):
    """Base of the package's errors."""


class ConfigError(BuzzpulseError):
    """A variable is missing or does not parse."""


class FetchError(BuzzpulseError):
    """A source could not be read: the API or feed returned an error, was malformed, or the retries ran out."""


class SheetsError(BuzzpulseError):
    """Missing credential, or the Sheets API refused a call."""


class SlackError(BuzzpulseError):
    """Missing credential, or Slack refused the message."""
