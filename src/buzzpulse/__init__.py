"""Monitor of mentions of a topic across social networks, forums and the press.

A topic is a set of search terms with its filters and destinations, read from the
environment or the .env. The monitor collects what matches them, keeps one row per
mention in a Google spreadsheet, which is also its memory, and posts the new ones to
Slack. The command is ``buzzpulse``; ``python -m buzzpulse`` is the same.

The package, one concept per module:

    cli.py          the command: arguments, configuration, the loop
    monitor.py      one run: collect, merge into the tab, send, log
    topics.py       the topics, read from the environment: terms, patterns, tab, channel
    env.py          the .env, list variables and the names of the monitor's tabs
    errors.py       the errors the package raises
    clock.py        the display time zone and the times written to the spreadsheet
    sheets.py       Google Sheets through a service account: tabs, reads, writes
    rows.py         the columns of a tab, a mention as a row, the score
    merge.py        what a run changes in a tab: new rows, refreshed metrics, counts
    tab.py          reading and writing a topic's tab
    delivery.py     the Slack step: which rows go, and the record in column O
    overview.py     the readers' note in the overview tab
    style.py        the look of the tabs: frozen header, widths, banding, formats
    runlog.py       the Log tab
    state.py        the State tab: the X cursor
    collectors/     one module per source, each runs on its own and exposes fetch()
    sinks/          Slack: the sender and the messages

This namespace exports what a script needs to read the configuration and catch the
package's errors; the collectors stay out of it so that running one loads only the
standard library.
"""

from importlib.metadata import PackageNotFoundError, version

from buzzpulse.env import load_dotenv
from buzzpulse.errors import BuzzpulseError, ConfigError, FetchError, SheetsError, SlackError
from buzzpulse.topics import Topic, load_topics

__all__ = [
    "BuzzpulseError",
    "ConfigError",
    "FetchError",
    "SheetsError",
    "SlackError",
    "Topic",
    "__version__",
    "load_dotenv",
    "load_topics",
]

try:
    __version__ = version("buzzpulse")
except PackageNotFoundError:  # a checkout that is not installed
    __version__ = "0"
