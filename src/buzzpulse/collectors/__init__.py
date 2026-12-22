"""Mention collectors, one module per source. Each exposes fetch(since, ...) and runs on its own (uv run -m buzzpulse.collectors.<source>).

Every collector returns the same record per mention, a dict with: source, url,
author, handle, author_followers, text, posted_at, likes, reposts, comments, views,
extra. author_followers is the author's reach on that source (followers, karma, or
None for the press); extra holds whatever is specific to the source. The collectors
use the standard library only; what they share is here: http.py (one GET of JSON),
rss.py (the search feeds), text.py (text for the table) and cli.py (the command line).
"""

__all__ = ["bingnews", "bluesky", "discourse", "googlenews", "hackernews", "mastodon", "x"]
