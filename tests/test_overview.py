"""overview.py: the readers' note follows the configuration, and is written a fixed height."""

from __future__ import annotations

from buzzpulse.overview import NOTES_LAST_COL, NOTES_ROWS, notes, write_notes
from buzzpulse.topics import load_topics


def test_notes_name_the_channel(make_topic):
    t = make_topic(SLACK_CHANNEL_NAME="#mentions")
    (text,) = notes((t,))[1]
    assert "posts the new ones to #mentions in Slack (" in text


def test_notes_say_that_the_label_opens_the_messages_with_several_topics(monkeypatch):
    monkeypatch.setenv("SLACK_CHANNEL_NAME", "#mentions")
    monkeypatch.setenv("TOPICS", "acme,globex")
    monkeypatch.setenv("TOPIC_ACME_TERMS", "acme")
    monkeypatch.setenv("TOPIC_GLOBEX_TERMS", "globex")
    (text,) = notes(load_topics())[1]
    assert "to #mentions in Slack, each message starting with the topic's name (" in text


def test_write_notes_writes_the_note_as_a_rectangle_of_a_fixed_height(sheet, topic):
    write_notes(sheet, [topic])
    assert "Overview" in sheet.tabs()
    assert sheet.calls == [("ensure_rows", "Overview", NOTES_ROWS)]
    ((rng, values),) = sheet.written
    assert rng == f"'Overview'!A1:{NOTES_LAST_COL}{NOTES_ROWS}"
    assert len(values) == NOTES_ROWS
    assert {len(row) for row in values} == {len(values[0])}
    assert values[-1] == [""] * len(values[0])
