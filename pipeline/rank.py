"""Rank candidates without AI, for every field.

A link's score comes from people, not a model:
- votes, compared within each site (top of Lobsters ties with top of Hacker News),
- agreement: every extra independent place that has the same link (another site, a newsletter
  editor, an expert's blog) adds a bonus,
- a few plain rules against noise: politics, hiring threads and non-English posts are dropped,
  clickbait titles and flame wars are pushed down, old blog posts slowly sink.
"""

from __future__ import annotations

import bisect
import re
import time
from collections import defaultdict
from urllib.parse import urlparse

from . import config, sources


def _words(words) -> re.Pattern:
    alts = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    return re.compile(r"(?<![\w-])(?:" + alts + r")(?![\w-])", re.I)


_TOPIC_PATTERNS = {topic: _words(words) for topic, words in config.KEYWORDS.items()}
CODE_FIELDS = {f["id"] for f in config.FIELDS if f.get("code")}
_CRAFT = _words(config.CLASSIC_CRAFT_WORDS)
_WEAK = set(config.CLASSIC_WEAK_WORDS)
_IDIOMS = re.compile("|".join(config.CLASSIC_IDIOMS), re.I)
_POLITICS = _words(config.POLITICS)
_NOISE = re.compile("|".join(config.NOISE_TITLES), re.I)
_CLICKBAIT = re.compile("|".join(config.CLICKBAIT), re.I)

_EN = {"the", "and", "of", "to", "a", "in", "is", "for", "on", "with", "how", "why", "what", "your", "you",
       "it", "this", "that", "from", "are", "we", "i", "an", "be", "not", "my", "at", "as", "by", "new"}
_OTHER = {"de", "la", "el", "los", "las", "que", "y", "un", "una", "para", "como", "em", "um", "uma", "do",
          "da", "dos", "das", "não", "und", "der", "die", "ist", "mit", "für", "le", "les", "des", "et", "est",
          "pour", "une", "du", "il", "di", "che", "per", "het", "een", "van", "och"}

VOTE_LABELS = [  # in the order they are shown
    ("Hacker News", "{n} points on Hacker News"),
    ("Lobsters", "{n} votes on Lobsters"),
    ("Reddit", "{n} upvotes on Reddit"),
    ("Tildes", "{n} votes on Tildes"),
    ("Mastodon", "shared by {n} people on Mastodon"),
    ("GitHub Trending", "{n} stars today on GitHub"),
    ("DEV", "{n} reactions on DEV"),
]


# ---------- topics ----------

def keyword_hits(text: str, fields: set[str] | None = None) -> dict[str, int]:
    """Keyword matches per topic. With `fields`, only topics in those fields count."""
    hits = {}
    for topic, pattern in _TOPIC_PATTERNS.items():
        if fields and config.FIELD_OF[topic] not in fields:
            continue
        n = len(pattern.findall(text or ""))
        if n:
            hits[topic] = n
    return hits


_PRIORITY = {t: i for i, t in enumerate(config.TOPIC_PRIORITY)}


def _order(weights: dict[str, int]) -> list[str]:
    return sorted(weights, key=lambda t: (-weights[t], _PRIORITY.get(t, 99)))


def keyword_topics(text: str) -> list[str]:
    return _order(keyword_hits(text))


def topics_for(c: dict) -> list[str]:
    """Up to three topics: title keywords first, then the human tags of the source, then the body.

    The body only counts with two or more hits, so one stray word ("deployment of satellites")
    does not put a story under DevOps. A source that names its topics keeps the story inside the
    fields of those topics: a medical journal's "novel agents" is not about AI.
    """
    hints = [h for h in c.get("hints", []) if h in config.FIELD_OF]
    fields = {config.FIELD_OF[h] for h in hints} or None
    title, body = keyword_hits(c["title"], fields), keyword_hits(c.get("text", ""), fields)
    weight = {t: 2 * n + body.get(t, 0) for t, n in title.items()}
    from_title = _order(weight)
    from_body = _order({t: n for t, n in body.items() if n >= 2 and t not in weight})
    # Hints from other fields only widen where keywords may point ("Quanta" may write about Mars);
    # a story no keyword placed falls back to the source's own field.
    own = [h for h in hints if config.FIELD_OF[h] == config.FIELD_OF[hints[0]]]
    if from_title and own and all(config.FIELD_OF[t] != config.FIELD_OF[own[0]] for t in from_title):
        own = []  # a science magazine's rocket story is about space, not biology
    return list(dict.fromkeys(from_title + own + from_body))[:3]


def classic_topics(title: str) -> list[str]:
    """Topics for a classic. One about code ("... Functional Programming") stays in fields about code,
    so a professor's programming guide never lands under Universities. A weak word ("Sega Saturn",
    "A Roadmap to Interstellar Flight") places a classic only with a second keyword from the same field:
    a classic is a third of a short list, so it must really be about the field."""
    title = _IDIOMS.sub(" ", title)
    found = {t: [w.lower() for w in p.findall(title)] for t, p in _TOPIC_PATTERNS.items()}
    found = {t: words for t, words in found.items() if words}
    per_field = defaultdict(set)
    for t, words in found.items():
        per_field[config.FIELD_OF[t]].update(words)
    topics = _order({t: len(words) for t, words in found.items()
                     if not set(words) <= _WEAK or len(per_field[config.FIELD_OF[t]]) >= 2})
    about_code = bool(_CRAFT.search(title)) or any(config.FIELD_OF[t] == "engineering" for t in topics)
    if about_code:
        topics = [t for t in topics if config.FIELD_OF[t] in CODE_FIELDS]
    if _CRAFT.search(title) and "career" not in topics:
        topics.append("career")
    return topics


# ---------- filters ----------

def is_english(c: dict) -> bool:
    text = f"{c['title']} {c.get('text', '')[:200]}".lower()
    letters = re.findall(r"[^\W\d_]", text)
    if letters and sum(ch.isascii() for ch in letters) / len(letters) < 0.85:
        return False
    words = re.findall(r"[^\W\d_]+", text)
    en = sum(w in _EN for w in words)
    other = sum(w in _OTHER for w in words)
    return not (other >= 2 and other > en)


def is_general_news(url: str) -> bool:
    host = urlparse(url).netloc.lower().split(":")[0]
    return any(host == d or host.endswith("." + d) for d in config.GENERAL_NEWS)


def people_vouched(c: dict) -> bool:
    """People voted for it on Hacker News, Lobsters or Tildes, or a newsletter editor picked it."""
    return bool(c["editors"]) or any(c["votes"].get(site, 0) > 0 for site in config.VOUCHING_VOTES)


def not_a_read(c: dict) -> bool:
    """The feed itself says the post is for subscribers, an ad or a job post."""
    labels = set(c.get("categories", ()))
    return bool(labels & (config.SKIP_CATEGORIES | config.SKIP_SOURCE_CATEGORIES.get(c["source"], set())))


def keep(c: dict) -> bool:
    title = c["title"]
    if is_general_news(c["url"]) and not people_vouched(c):
        return False
    return (len(title) >= 8 and not _POLITICS.search(title) and not _NOISE.search(title)
            and not not_a_read(c) and is_english(c))


# ---------- scores ----------

def base_scores(cands: list[dict]) -> None:
    """Set c["base"] before dedupe: a voting site's stories are ranked against each other,
    everything else starts at its source's prior."""
    by_site = defaultdict(list)
    for c in cands:
        if c["votes"]:
            by_site[next(iter(c["votes"]))].append(c)
    for site, items in by_site.items():
        lo, span = config.VOTE_SCALE[site]
        points = sorted(c["points"] for c in items)
        n = len(points)
        for c in items:
            # Ties share the middle of their ranks, so equal votes never all sink to the bottom.
            mid = (bisect.bisect_left(points, c["points"]) + bisect.bisect_right(points, c["points"]) - 1) / 2
            pct = mid / (n - 1) if n > 1 else 0.5
            c["base"] = lo + span * pct
    for c in cands:
        if "base" not in c:
            prior = c["prior"] if c["prior"] is not None else 6.0
            # The list is for reading: a channel's video starts below an equally trusted blog's post.
            c["base"] = prior - config.VIDEO_PRIOR_PENALTY if c["kind"] == "video" else prior


def score(c: dict, now: float | None = None) -> float:
    now = now or time.time()
    s = c.get("base", 6.0)
    s += min(config.AGREEMENT_MAX, config.AGREEMENT_BONUS * (len(c["places"]) - 1))
    if _CLICKBAIT.search(c["title"]):
        s -= config.CLICKBAIT_PENALTY
    top_votes = max(c["votes"].values(), default=0)
    if c["comments"] >= 40 and c["comments"] > 1.5 * top_votes:
        s -= config.FLAMEWAR_PENALTY
    if not c["votes"] and c.get("published"):
        s -= config.AGE_PENALTY_PER_DAY * max(0.0, (now - c["published"]) / 86400)
    if is_general_news(c["url"]):
        s -= config.GENERAL_NEWS_PENALTY
    return round(max(0.0, min(10.0, s)), 2)


def signals(c: dict) -> list[str]:
    """Why a link is here, in plain facts: '412 points on Hacker News', 'picked by SRE Weekly'."""
    out = [label.format(n=f"{c['votes'][site]:,}") for site, label in VOTE_LABELS if c["votes"].get(site, 0) > 0]
    if c["editors"]:
        names = c["editors"]
        out.append("picked by " + (names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]))
    return out


# ---------- selection ----------

_TITLE_STOP = _EN | {"its", "our", "has", "have", "was", "will", "can", "about", "after", "into", "over", "more",
                     "than", "their", "they", "but", "all", "now", "out", "who", "when"}


def _title_words(title: str) -> list[str]:
    return re.findall(r"[^\W_]+", title.lower())


def same_story(a: dict, b: dict) -> bool:
    """One story under two links: the same title, or, from two different places, the same first
    word (a name like "CellGemma" or "Pantone") and three more words, half of the shorter title.
    Two posts from one place that start alike are a series ("Mapped: ...", "Part II"), not a copy."""
    ta, tb = _title_words(a["title"]), _title_words(b["title"])
    wa = [w for w in ta if len(w) >= 3 and w not in _TITLE_STOP]
    wb = [w for w in tb if len(w) >= 3 and w not in _TITLE_STOP]
    if ta == tb:
        return len(wa) >= 3  # "Links" or "Open thread" from two blogs are not one story
    if not wa or not wb or wa[0] != wb[0] or len(wa[0]) < 5 or variety_key(a) == variety_key(b):
        return False
    shared = set(wa) & set(wb)
    return len(shared) >= 4 and len(shared) >= 0.5 * min(len(set(wa)), len(set(wb)))


def variety_key(c: dict) -> str:
    """What the same-source penalty counts. Voting sites carry links from everywhere, so for them it
    is the linked site: three Hacker News stories from three blogs are not one source."""
    return sources.host_of(c["url"]) if sources.community(c["source"]) in config.VOTE_SCALE else c["source"]


def select(cands: list[dict], per_topic: int = config.PICKS_PER_TOPIC,
           max_total: int = config.MAX_PICKS, min_score: float = config.MIN_PICK_SCORE) -> list[dict]:
    """Best first, but each extra pick from the same source within a field costs a little, no topic
    gets more than `per_topic` picks as its main topic, a story already picked in a field under
    another link is skipped, and nothing under `min_score` gets in.

    Links people vouched for (votes or an editor's pick) come first in their topic when they score
    at least VOUCHED_MIN_SCORE and are not general news: they take the topic's places first, and
    the rest of the topic ranks below them. Other vouched links compete with the rest on score.
    Returns [{"cand", "topics", "score"}], best first."""
    pool = [(c, t) for c in cands if (t := topics_for(c))]
    picks, per_topic_n, per_source = [], defaultdict(int), defaultdict(int)
    kept = defaultdict(list)  # field -> candidates picked there
    keys = {id(c): variety_key(c) for c, _ in pool}

    def source_key(item):
        return keys[id(item[0])], config.FIELD_OF[item[1][0]]

    def effective(item):
        return item[0]["score"] - config.SOURCE_PENALTY * per_source[source_key(item)]

    def fill(left, floor):
        while left and len(picks) < max_total:
            best = max(range(len(left)), key=lambda k: effective(left[k]))
            if effective(left[best]) < floor:
                return  # the best left is not good enough, so nothing after it is either
            c, topics = left.pop(best)
            field = config.FIELD_OF[topics[0]]
            if per_topic_n[topics[0]] >= per_topic or any(same_story(c, other) for other in kept[field]):
                continue
            picks.append({"cand": c, "topics": topics, "score": round(effective((c, topics)), 2)})
            per_topic_n[topics[0]] += 1
            per_source[source_key((c, topics))] += 1
            kept[field].append(c)

    def leads(c):
        return people_vouched(c) and not is_general_news(c["url"])

    vouched, rest = [item for item in pool if leads(item[0])], [item for item in pool if not leads(item[0])]
    fill(vouched, max(min_score, config.VOUCHED_MIN_SCORE))
    first = len(picks)
    fill(vouched + rest, min_score)

    # In a topic, a pick from the second round scores just under the lowest from the first.
    ceiling = {}
    for n, p in enumerate(picks):  # first round, then second, each best first
        topic = p["topics"][0]
        if n < first:
            ceiling[topic] = p["score"]
        elif topic in ceiling and p["score"] >= ceiling[topic]:
            p["score"] = ceiling[topic] = max(0.0, round(ceiling[topic] - 0.01, 2))
    return sorted(picks, key=lambda p: -p["score"])
