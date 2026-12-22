"""The readers' note in the overview tab: what the spreadsheet is and how each source is read, from the configuration."""

from __future__ import annotations

from collections.abc import Sequence

from buzzpulse.clock import zone
from buzzpulse.collectors import bingnews, discourse, googlenews, mastodon
from buzzpulse.delivery import SKIPPED
from buzzpulse.env import tab_name
from buzzpulse.runlog import LOG_ROWS
from buzzpulse.sheets import Sheets, a1
from buzzpulse.topics import Topic

__all__ = ["NOTES_LAST_COL", "NOTES_ROWS", "notes", "write_notes"]

NOTES_LAST_COL = "G"
NOTES_ROWS = 100  # the overview tab is written this tall, so a shorter note clears what an older one left


def _terms(*items: str) -> str:
    return ", ".join(items)


def notes(topics: Sequence[Topic]) -> list[list]:
    """Build the readers' note for the overview tab: what the spreadsheet is and how each source is read.

    The facts (terms, patterns, editions, markets, instances, forums, the X queries)
    come from the configuration, so they follow it. Written every run.
    """
    z = zone()
    tabs = _terms(*(b.tab for b in topics))
    channels = sorted({b.slack_channel for b in topics if b.slack_channel})
    where = f"{_terms(*channels)} in Slack" if channels else "Slack"
    if len(topics) > 1:
        where += ", each message starting with the topic's name"
    window = "Last 7 days, every run"
    return [
        [f"How the {tabs} {'tabs are' if len(topics) > 1 else 'tab is'} built"],
        ["The monitor runs every few minutes. Each run reads every source below for each topic, adds the new mentions at the bottom "
         f"of the topic's tab, refreshes the metrics of the ones from the last 7 days and posts the new ones to {where} "
         "(accounts with 1000+ followers get their own message, the rest go grouped in one message per run). "
         "Posts about other things with the same name are left out of the tabs and of Slack, by the topic's exclusion pattern below."],
        [],
        ["Topics"],
        ["Topic", "Tab", "Search terms", "Mastodon hashtags", "Bluesky link domain", "X query", "Leaves out (regex)"],
        *[[b.name, b.tab, _terms(*b.terms), _terms(*("#" + t for t in b.mastodon)), b.bluesky_domain or "", b.x,
           b.exclude.pattern if b.exclude else ""] for b in topics],
        [],
        ["Sources"],
        ["Source", "Where it looks", "Search terms", "Keeps only", "Followers column", "Likes / Reposts / Replies / Views", "Window"],
        ["bluesky", "Public search API of Bluesky, no login", "The topic's terms, plus posts that link to its domain",
         "Everything the search returns (the terms are exact). It matches the text, the links, the link card and the image alt texts, "
         "and the exclusions are checked on all of them", "Author's followers", "Likes, reposts + quotes, replies. Bluesky has no views", window],
        ["hackernews", "Algolia search of Hacker News, stories and comments", "The topic's terms",
         "Title, text or link must match the topic's pattern (the search also matches looser words)", "Author's karma",
         "Points as Likes, comment count as Replies", window],
        ["googlenews", f"Google News search RSS, {_terms(*(e[0] for e in googlenews.editions()))} editions", "The topic's terms",
         "Headline must match the topic's headline pattern (Google also matches looser words)",
         "None (the outlet goes in Author, its domain in Handle)", "None", window],
        ["bingnews", f"Bing News search RSS, {_terms(*bingnews.markets())} markets", "The topic's terms",
         "Headline matches the topic's headline pattern, or the snippet names the topic. The same article on Google and Bing is merged into one row",
         "None", "None", window],
        ["mastodon", f"Public hashtag timelines of {_terms(*mastodon.instances())} (no text search without login)", "The topic's hashtags",
         "Post names the topic or carries one of the hashtags", "Author's followers", "Favourites, boosts, replies. No views", window],
        ["discourse", f"Forum search of {_terms(*discourse.forums()) or 'no forum (DISCOURSE_FORUMS is empty)'}", "The topic's terms",
         "Post or thread title matches the topic's pattern", "Views of the thread (forums have no followers)", "Likes, thread replies", window],
        ["x", "X API v2 recent search, paid per post read", "The topic's X query",
         "What the query returns. X also matches the body of long Articles, so an Article can match on text that is not in the post",
         "Author's followers", "Likes, retweets, replies, impressions as Views. X posts are read once, so their metrics are as of collection time",
         "Only posts newer than the last one read, every run"],
        ["manual (platform)", "Added by hand, with the platform in parentheses, for what the sources above miss (LinkedIn, Telegram, a forum)",
         "Whatever you found", "Chosen by hand", "What the platform shows, when available", "What the platform shows, when available",
         "Not refreshed and not sent to Slack: the monitor leaves rows without a Key alone"],
        [],
        ["Columns of the data tabs"],
        ["Column", "Meaning"],
        [f"Found at ({z.label})", f"When the monitor first saw the mention, in {z.name}"],
        [f"Posted at ({z.label})", f"When it was published, in {z.name}"],
        ["Source", "bluesky, hackernews, googlenews, bingnews, mastodon, discourse or x for the collectors. "
                   "manual (linkedin), manual (telegram), manual (x), manual (outlet) or manual (forum) for rows added by hand"],
        ["Author", "Display name, or the outlet for news"],
        ["Handle", "Link to the author's profile, or to the outlet's site"],
        ["Followers", "The author's reach on that source: followers, karma on Hacker News, thread views on Discourse. Empty for news"],
        ["Likes, Reposts, Replies, Views", "Engagement at the last refresh"],
        ["Score", "Reach and engagement in one number, decaying with age. Sort by it to find what matters first"],
        ["Text", "The post, or the headline for news"],
        ["URL", "Link to the post or article (for Google News, the article's own link once it was sent to Slack)"],
        ["Key", "How the monitor recognizes the mention across runs: the link the source gave. Hidden; do not edit"],
        [f"Slack sent ({z.label})", "When the mention went to Slack. Empty: still to send, so clearing it sends the mention again. "
                                    f"'{SKIPPED}' when it was left out on purpose. Hidden"],
        [],
        ["Score"],
        ["Formula", "log10(followers + 1) x 1.5 + log10(likes + 2 x replies + 3 x reposts + views / 100 + 1) - days since posted / 7"],
        ["Reading it", "A 10k-follower account with no engagement scores about 6. Each 10x in followers adds 1.5, each 10x in engagement adds 1, "
                       "and a week of age takes 1 away"],
        ["Column K", "A single formula in K3 fills the whole column. Do not type in column K"],
        [],
        ["Rules"],
        ["Sorting and deleting", "Rows may be sorted, filtered or moved: the monitor reads the tab before writing and finds each mention by its Key. "
                                 "A deleted row comes back on the next run while its post is within the last 7 days"],
        ["What the monitor writes", f"Columns A:O of {tabs}, and the {tab_name('overview')}, {tab_name('log')} and {tab_name('state')} tabs. "
                                    "Anything you add in other columns or tabs is kept"],
        ["Row 1", "The time of the last run and the count per source for the last 7 days"],
        [f"{tab_name('log')} tab", "One row per topic per run: when, how long, what the sources returned, what was new, refreshed and sent to Slack, "
                                   f"and any error. The newest {LOG_ROWS} rows are kept"],
        ["Not covered", "Reddit (new API apps are blocked), LinkedIn and Telegram (no public search). Mentions there are added by hand as manual rows"],
    ]


def write_notes(sheet: Sheets, topics: Sequence[Topic]) -> None:
    """Write the readers' note to the overview tab, NOTES_ROWS tall so an older, longer note is cleared."""
    tab = tab_name("overview")
    sheet.ensure_tab(tab)
    rows = notes(topics)
    width = max(len(row) for row in rows)
    height = max(len(rows), NOTES_ROWS)
    padded = [row + [""] * (width - len(row)) for row in rows] + [[""] * width] * (height - len(rows))
    sheet.ensure_rows(tab, height)
    sheet.write(a1(tab, f"A1:{NOTES_LAST_COL}{height}"), padded)
