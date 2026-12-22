"""overview.py: the readers' note follows the configuration."""

from __future__ import annotations

from buzzpulse.overview import notes
from buzzpulse.topics import load_topics


def test_notes_name_the_channel_and_the_label_with_several_topics(monkeypatch):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setenv("SLACK_CHANNEL_NAME", "#mentions")
    (text,) = notes(load_topics())[1]
    assert "posts the new ones to #mentions in Slack (" in text

    monkeypatch.setenv("TOPICS", "acme,globex")
    monkeypatch.setenv("TOPIC_ACME_TERMS", "acme")
    monkeypatch.setenv("TOPIC_GLOBEX_TERMS", "globex")
    (text,) = notes(load_topics())[1]
    assert "to #mentions in Slack, each message starting with the topic's name (" in text
