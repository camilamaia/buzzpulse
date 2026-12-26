# Sources

| Source | How | Key | Reach |
| --- | --- | --- | --- |
| Bluesky | public API at `api.bsky.app` (searchPosts, getProfiles) | no | author's followers |
| Hacker News | Algolia API, stories and comments | no | author's karma |
| Google News | search RSS, the editions you list | no | the outlet |
| Bing News | search RSS, the markets you list | no | the outlet |
| Mastodon | public hashtag timelines on the instances you list | no | author's followers |
| Discourse | `/search.json` of the forums you list | no | views of the thread |
| X | API v2 recent search, paid per post read | `X_BEARER_TOKEN` | author's followers |

Reddit and LinkedIn are out: Reddit requires OAuth and has blocked new apps, and
LinkedIn has no path without an account.

`SOURCES_OFF` turns sources off by name (`SOURCES_OFF=googlenews,bingnews`, see
[Configuration](configuration.md#everything-else)); the readers' note says which.

Every collector takes a `since` date (default: 7 days ago), queries the topic's terms,
deduplicates and returns the [normalized record](#normalized-record) described at the
end. What each one does, taken from the code:

## Bluesky (`buzzpulse.collectors.bluesky`)

- **Endpoint:** `app.bsky.feed.searchPosts` on `api.bsky.app`, sorted by latest,
  100 per page, paged until the cursor runs out (some queries refuse the second
  page with HTTP 403; the newest 100 are kept). No login.
- **Terms:** one text query per term (`BLUESKY_TERMS`, default the
  topic's terms). Plus, with `DOMAIN`, a search restricted to posts
  that link to that domain, which catches posts that share a link without naming the
  topic.
- **Reach:** the author's follower count, from `app.bsky.actor.getProfiles` in
  batches of 25.
- **Engagement:** likes, reposts (reposts plus quotes) and replies. Bluesky has no
  view count.
- **Keeps only:** everything the search returns. It matches the text, the links,
  the link card (URL, title, description) and the image alt texts, so a post can
  come back without the topic in its text; the topic's exclude pattern is checked
  on all of them.
- **Dedupe:** by the post's `at://` URI. `extra` keeps the DID, the URI, whether the
  post is a reply, its languages and `embed_text` (the links, link card and alt
  texts, which the topic's exclude pattern is matched on too).

## Hacker News (`buzzpulse.collectors.hackernews`)

- **Endpoint:** Algolia `search_by_date` at `hn.algolia.com`, tags `story` and
  `comment`, 100 per page, with `created_at_i` filtered by `since`.
- **Terms:** the topic's terms (`HACKERNEWS_TERMS` to override).
  Algolia also matches looser words, so a hit only stays if its title, text or link
  URL matches the topic pattern (`PATTERN`).
- **Reach:** the author's karma, from `users/<name>`. A deleted profile counts as 0
  and the hit is kept.
- **Engagement:** points as likes and the comment count as replies. No reposts, no
  views.
- **Text:** the title plus the story or comment body with HTML stripped, up to 600
  characters. `extra` says whether it is a story or a comment, the parent story and
  the linked URL.

## Google News (`buzzpulse.collectors.googlenews`)

- **Endpoint:** the search RSS at `news.google.com/rss/search`, one feed per term
  per edition.
- **Terms:** the topic's terms (`NEWS_TERMS` to override).
- **Editions:** `GOOGLE_NEWS_EDITIONS` (default `en-US`). Each edition indexes
  different outlets. An entry is `hl` alone (`en-US` means `gl` `US` and `ceid`
  `US:en`) or `hl/gl/ceid` when the derived values are not right (Brazil is
  `pt-BR/BR/BR:pt-419`).
- **Filter:** Google also matches looser words, so an article only stays if its
  title matches the topic's headline pattern (`HEADLINE`, default the
  topic pattern). `extra.topic_in_title` records whether the title names the topic
  exactly.
- **Reach and engagement:** none. The outlet name goes in `author` and its domain
  in `handle`, to weight by hand later.
- **Links:** Google returns a redirect through `news.google.com`, not the article
  URL. The Slack sink resolves it to the real link when the mention is sent, and the
  monitor writes that link back to the row's URL column. Dedupe is by the item's GUID.

## Bing News (`buzzpulse.collectors.bingnews`)

- **Endpoint:** the search RSS at `bing.com/news/search?format=rss`, one feed per
  term per market.
- **Terms:** the topic's terms (`NEWS_TERMS` to override).
- **Markets:** `BING_NEWS_MARKETS` (default `en-US`).
- **Filter:** the title must match the topic's headline pattern, or the snippet must
  match the topic pattern.
- **Reach and engagement:** none, like Google News. Bing wraps the link in
  `apiclick.aspx?url=`, which the collector unwraps, so the record has the
  article's real URL. Dedupe is by that URL, and the same article seen on both
  Google and Bing is merged by title in `merge.py`.

## Mastodon (`buzzpulse.collectors.mastodon`)

- **Endpoint:** the public hashtag timeline `/api/v1/timelines/tag/<tag>`, 40 per
  page, paged backwards until `since`. Mastodon has no global text search without
  login, so coverage comes only from hashtags.
- **Hashtags:** `HASHTAGS` (default: the topic's terms reduced to
  letters, digits and underscores, so `"acme.io"` becomes `acmeio`).
- **Instances:** `MASTODON_INSTANCES` (default `mastodon.social`, `fosstodon.org`
  and `mastodon.online`). Each instance only knows the posts it federated, so all of
  them are queried and merged. Some instances (`infosec.exchange`, `mstdn.social`,
  `hachyderm.io`) require login on the hashtag timeline (HTTP 422); their posts
  arrive through the others. An instance that is down is reported on stderr and
  skipped.
- **Filter:** the status must match the topic pattern in its text or carry one of
  the hashtags.
- **Reach:** the author's follower count, which comes with the status.
- **Engagement:** favourites as likes, boosts as reposts, replies. No views.
- **Handle:** `@user@instance`, with the instance added when the API returns only
  the local part. Dedupe is by the status URL.

## Discourse (`buzzpulse.collectors.discourse`)

- **Endpoint:** `/search.json` on each forum, with `after:<date>` and
  `order:latest`. Any Discourse forum answers it without a key.
- **Forums:** `DISCOURSE_FORUMS` (hosts). Empty, the collector stays off.
  `--forum <host>` adds one for a single run of the collector on its own.
- **Terms:** the topic's terms (`DISCOURSE_TERMS` to override). The
  post blurb or the thread's title must match the topic pattern.
- **Reach:** the thread's view count (a thread is a Discourse "topic"), fetched from
  `/t/<id>.json` when the search result does not carry it. There is no follower count
  on Discourse.
- **Engagement:** the post's likes and the thread's reply count (posts minus one).
- **Handle:** `user@forum`. `extra` keeps the thread's title and id, the post number
  and whether the post opened the thread. A forum that is down is reported on
  stderr and skipped.

## X (`buzzpulse.collectors.x`)

- **Endpoint:** `/2/tweets/search/recent` on `api.x.com`, 100 per page, with the
  author expanded and, for a reply or a quote, the post it answers. Paid per post
  read, the answered posts included, so it runs only with `X_BEARER_TOKEN` and never
  in `--dry-run`.
- **Query:** `X_QUERY`. The default joins the topic's terms with `OR`
  and excludes retweets: `("acme.io" OR acmeio) -is:retweet`. Write your own to add
  context words, handles or negative terms, as in

  ```
  ("acme.io" OR acmeio OR @acmeio OR (acme (cloud OR outage OR "bare metal"))) -is:retweet -"acme corporation"
  ```

  Retweets are excluded; quotes and replies are kept. X also indexes the body of
  long-form Articles, so an Article can match on text that is not in the post
  itself.
- **Window:** the first scan starts at `X_START_TIME`, else at the previous scan,
  else 10 minutes before now (the recent search reaches back 7 days at most). After
  that it continues from the `since_id` kept in the spreadsheet's State tab, never
  re-reading old posts.
- **Reach:** the author's follower count, plus the verified flag.
- **Engagement:** likes, retweets as reposts, quotes, replies and impressions as
  views. X posts are read once, so their metrics are as of collection time.
- **Text:** the `t.co` links are replaced by where they go (`pic.x.com/…` for a
  photo or video), so the tab, Slack and the judge see the real link: a post that is
  only a link to an Article shows as `x.com/i/article/…`. `extra` says whether the
  post is a reply and carries the post it answers or quotes (`reply_to`,
  `quote_of`: the author's handle and the text), and, when the post is an Article,
  its title and text (`article`), which the judge reads with it.

## Normalized record

Every collector returns the same dictionary per mention:

```
source, url, author, handle, author_followers, text, posted_at,
likes, reposts, comments, views, extra
```

`author_followers` is the author's reach on that source (followers, karma, or `None`
for the press). `extra` holds whatever is specific to the source. The spreadsheet
score is:

```
log10(followers + 1) * 1.5 + log10(engagement + 1) - days / 7
engagement = likes + 2 * replies + 3 * reposts + views / 100
```
