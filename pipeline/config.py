"""Static configuration: the fields and topics readers can choose, the sources we read and
every ranking constant. Each field's topics, keywords and sources live in pipeline/fields.py."""

import os

from .fields import FIELDS

# Where the site lives, for links in the RSS feeds. The daily workflow sets it from GitHub Pages,
# so a custom domain needs no code change.
SITE_URL = os.environ.get("DAILYPULL_SITE_URL") or "https://rahulshendre.github.io/dailypull/"
if not SITE_URL.endswith("/"):
    SITE_URL += "/"

# Topic id -> label, over every field. Ids are unique across fields.
TOPICS = {t: label for f in FIELDS for t, label in f["topics"].items()}
FIELD_OF = {t: f["id"] for f in FIELDS for t in f["topics"]}

KINDS = ["article", "discussion", "repo", "release", "paper", "video", "newsletter"]

# Topic tagging. Matched as whole words, case-insensitive. A title match counts; the body text needs two.
KEYWORDS = {t: words for f in FIELDS for t, words in f["keywords"].items()}

FEEDS = [spec for f in FIELDS for spec in f["feeds"]]

# Mastodon instances whose public "trending links" we read (no key needed).
MASTODON_INSTANCES = ["hachyderm.io", "fosstodon.org"]  # tech servers; mastodon.social trends are general news

# Read through Reddit's official API when REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET are set.
SUBREDDITS = ["programming", "ExperiencedDevs", "devops", "sre", "kubernetes", "netsec", "linux", "rust",
              "golang", "Python", "javascript", "webdev", "MachineLearning", "LocalLLaMA", "ClaudeAI",
              "selfhosted"]
SUBREDDIT_TOPICS = {
    "programming": [], "ExperiencedDevs": ["career"], "devops": ["devops"], "sre": ["devops"],
    "kubernetes": ["cloud"], "netsec": ["security"], "linux": ["systems"], "rust": ["languages"],
    "golang": ["languages"], "Python": ["languages"], "javascript": ["web"], "webdev": ["web"],
    "MachineLearning": ["ai"], "LocalLLaMA": ["ai"], "ClaudeAI": ["ai"], "selfhosted": ["systems", "oss"],
}

# Lobsters and dev.to tags mapped to our topics.
TAG_TOPICS = {
    "ai": "ai", "vibecoding": "ai", "machinelearning": "ai", "llm": "ai",
    "web": "web", "javascript": "web", "css": "web", "browsers": "web", "react": "web", "webdev": "web",
    "frontend": "web",
    "databases": "backend", "distributed": "backend", "api": "backend", "backend": "backend",
    "devops": "devops", "sre": "devops", "monitoring": "devops",
    "kubernetes": "cloud", "docker": "cloud", "cloud": "cloud", "aws": "cloud", "virtualization": "cloud",
    "security": "security", "privacy": "security", "cybersecurity": "security",
    "linux": "systems", "unix": "systems", "hardware": "systems", "performance": "systems",
    "networking": "systems", "osdev": "systems", "systems": "systems",
    "rust": "languages", "go": "languages", "python": "languages", "plt": "languages", "c": "languages",
    "c++": "languages", "haskell": "languages", "ruby": "languages", "java": "languages", "zig": "languages",
    "lisp": "languages", "elixir": "languages", "typescript": "languages",
    "release": "oss", "opensource": "oss", "law": "oss",
    "culture": "career", "person": "career", "job": "career", "practices": "career", "career": "career",
    "productivity": "career",
    "games": "gamedev", "gamedev": "gamedev",
}

# Tildes (tildes.net) groups, each with the topics its link posts usually belong to. Votes there are
# people too, from every field. Read through each group's public Atom feed.
TILDES_GROUPS = {group: topics for f in FIELDS for group, topics in f["tildes"].items()}
TILDES_MIN_VOTES = 3
TILDES_PAUSE = 1.5         # seconds between Tildes requests: it is a small site

# When two topics match equally, the narrower one wins ("security incident" is security, not devops).
# Engineering first in its own order, then every other field's topics in the order they are listed.
TOPIC_PRIORITY = ["security", "ai", "cloud", "web", "backend", "systems", "languages", "devops", "oss", "career"]
TOPIC_PRIORITY += [t for t in TOPICS if t not in TOPIC_PRIORITY]

MAX_AGE_HOURS = 120       # blog posts older than this are skipped
PER_FEED = 8              # newest posts taken from each feed
PER_HOST = 4              # requests to one site at a time
RETRY_PAUSE = 5.0         # seconds before the one retry after a dropped or timed-out connection
MAX_CANDIDATES = 3000     # best candidates kept after scoring
MIN_CANDIDATES = 100      # fewer than this means sources are broken: fail instead of publishing junk
HISTORY_DAYS = 14         # a link shown in the last N days is not shown again
REFRESH_UTC = (0, 17)     # first daily try (cron "17 */3 * * *" in daily.yml)

# ---------- editors' picks ----------
# Hand-curated newsletters and link feeds. Every link an editor picked is a vote from a person.
# (name, feed URL, topics, style) where style "issue" reads every link of an issue, "linkblog"
# takes the first outside link of each post and "links" takes each entry's own link.
EDITORS = [spec for f in FIELDS for spec in f["editors"]]
EDITOR_MAX_AGE_DAYS = 10  # weekly newsletters: only the latest issue
EDITOR_MAX_LINKS = 25     # per newsletter
EDITOR_PRIOR = 5.5        # starting score of a link only an editor has picked
SKIP_LINK_HOSTS = {
    "twitter.com", "x.com", "bsky.app", "mastodon.social", "fosstodon.org", "hachyderm.io", "threads.net",
    "linkedin.com", "facebook.com", "instagram.com", "meetup.com", "lu.ma", "eventbrite.com", "discord.gg",
    "discord.com", "t.me", "reddit.com", "patreon.com",
}

# ---------- scoring ----------
# Votes are compared within each site: a story's score is lo + span * (its rank among that
# site's stories today, 0 to 1). So 300 points on Hacker News and 40 on Lobsters can tie.
VOTE_SCALE = {
    "Hacker News": (4.0, 5.0),
    "Lobsters": (4.0, 5.0),
    "Mastodon": (2.0, 3.0),    # trending links on tech servers: a lot of general news
    "Reddit": (3.0, 4.5),
    "Tildes": (3.0, 4.5),      # small, careful community; votes on every field
    "GitHub Trending": (2.5, 4.0),
    "DEV": (1.0, 2.5),         # mostly beginner posts; the best of a day still makes it
}
AGREEMENT_BONUS = 1.2      # per extra independent place (site, editor, blog) with the same link
AGREEMENT_MAX = 4.0
CLICKBAIT_PENALTY = 3.0
FLAMEWAR_PENALTY = 2.0     # far more comments than votes usually means an argument, not a read
AGE_PENALTY_PER_DAY = 0.3  # for blog posts and editors' picks
VIDEO_PRIOR_PENALTY = 1.0  # a video without votes starts this far below its channel's prior
SOURCE_PENALTY = 0.8       # each extra pick from the same source in a field costs this much, to keep lists varied
HN_WINDOW_HOURS = 48       # Hacker News stories from the last two days...
HN_MIN_POINTS = 60         # ...that at least this many people voted for
HN_MAX_STORIES = 500
PICKS_PER_TOPIC = 6
MAX_PICKS = 360
MIN_PICK_SCORE = 2.0       # a topic with nothing this good shows fewer reads instead of filler

# Reading time: each picked article is fetched once and its words counted (pipeline/length.py).
WORDS_PER_MINUTE = 230
MIN_ARTICLE_WORDS = 200    # less than this is a login wall, a paywall or a JavaScript page: show no time
LENGTH_TIMEOUT = 15.0      # seconds per page
LENGTH_CONCURRENCY = 16
LENGTH_MAX_BYTES = 3_000_000

# Dropped outright.
# Checked against titles only ("leader election" in a Raft post is fine, so no bare "election").
POLITICS = ["trump", "biden", "kamala", "presidential", "midterms", "electoral", "republican", "republicans", "democrat",
            "democrats", "gop", "maga", "white house", "putin", "netanyahu", "gaza", "hamas", "zelensky",
            "senator", "congressman", "congresswoman"]
NOISE_TITLES = [r"who is hiring", r"who wants to be hired", r"seeking freelancer", r"^security updates for ",
                r"^\[?sponsor(ed)?\]?\b",
                # journal housekeeping and community chat threads
                r"^(correction|corrections|erratum|errata|corrigendum|retraction note|notice of retraction)\b",
                r"^in this issue\b", r"\bfree talk\b", r"^weekly .*thread\b", r"\bmegathread\b",
                r"^(what are you|what have you been) (reading|watching|playing)\b",
                # shopping, weekly open threads, hashtag-only video shorts
                r"\b(black friday|cyber monday|prime day)\b", r"\blimited[- ]time\b", r"\b\d+[- ]hours? only\b",
                r"\b\d+% off\b", r"\bwebinar\b", r"^friday squid blogging", r"#\w+.*#\w+",
                # explicit content and one-line obituaries ("Name, RIP")
                r"\bporn\b", r",\s*rip\s*$",
                # job ads, fundraisers and course sales: news about the source, not a read
                r"^job openings?\b", r"^we(.?re| are) hiring\b", r"\bis hiring\s*!?$", r"\(yc [a-z]\d+\) is hiring\b",
                r"\bfundraiser\b", r"\blast call for enrol?lment\b",
                # paid posts marked in the title: LWN "[$]", STAT+, Monevator "[Members]"
                r"^\[\$\]", r"^stat\+:", r"\[members?\]",
                # gambling placements
                r"\bbetting platforms?\b", r"\bsportsbooks?\b", r"\bonline casinos?\b"]

# Feed categories (RSS <category>, Atom <category term>) that mark a post as not a read: for
# subscribers only, paid for by an advertiser, a sale or a job ad. Matched lowercased and whole.
# Jane Friedman labels paid posts "Premium Content", Remap "Subscriber Only", Grist "Sponsored".
SKIP_CATEGORIES = {
    "premium content", "subscriber only", "subscribers only", "members only", "member exclusive",
    "paid post", "sponsored", "sponsored content", "sponsored post", "sponsored posts", "sponsor",
    "partner content", "partner-content", "advertorial", "advertisement feature", "press release",
    "press releases", "deals", "sale", "gift guide", "gift guides", "giveaways", "job_listing", "job listing",
    "job listings", "job opening", "job openings", "webinar", "webinars",
}
# Categories that mean that for one source only. Stratechery's "Daily Update" is for subscribers;
# at Nielsen Norman Group "Announcement" is a job ad and "Event" a conference sale; "Jobs" at
# Statistical Modeling and Azimuth are job ads. Elsewhere the same words label real articles.
SKIP_SOURCE_CATEGORIES = {
    "Stratechery": {"daily update"},
    "Nielsen Norman Group": {"announcement", "event"},
    "Statistical Modeling": {"jobs"},
    "Azimuth": {"jobs"},
    "Monevator": {"membership"},
    "Tearsheet": {"partner", "announcement"},
    "Digital Production": {"subscribers"},
}

# General news and consumer tech sites. Their stories reach every feed, but they are news, not
# reads: kept only when people voted for them on Hacker News, Lobsters or Tildes or an editor
# picked them, and even then they start lower. Subdomains count too.
GENERAL_NEWS = {
    "bbc.co.uk", "bbc.com", "theguardian.com", "nytimes.com", "washingtonpost.com", "cnn.com", "reuters.com",
    "apnews.com", "npr.org", "nbcnews.com", "cbsnews.com", "abcnews.go.com", "foxnews.com", "aljazeera.com",
    "independent.co.uk", "telegraph.co.uk", "dailymail.co.uk", "sky.com", "euronews.com", "dw.com",
    "france24.com", "theatlantic.com", "newyorker.com", "vox.com", "time.com", "usatoday.com", "latimes.com",
    "politico.com", "politico.eu", "axios.com", "bloomberg.com", "wsj.com", "ft.com", "economist.com",
    "cnbc.com", "businessinsider.com", "forbes.com", "fortune.com", "theverge.com", "engadget.com",
    "gizmodo.com", "mashable.com", "cnet.com", "techradar.com", "techdirt.com", "futurism.com",
}
VOUCHING_VOTES = ("Hacker News", "Lobsters", "Tildes")
# A vouched link ranks ahead of the rest of its topic from this score on: the top four fifths of
# the day's Hacker News or Lobsters stories, about the top half of Tildes posts, an editor's pick
# from the last day or two. Below it (two votes on Lobsters, a week-old pick) a link competes on
# its score: on 2 December a strict rule put EMCrit and First10EM under a BBC story.
VOUCHED_MIN_SCORE = 5.0
GENERAL_NEWS_PENALTY = 2.0
# Lowered, not dropped.
CLICKBAIT = [r"^\d+\s+(things|ways|tips|reasons|tools|mistakes|habits|secrets|tricks|lessons|libraries|books)\b",
             r"you won.?t believe", r"blow your mind", r"must[- ]know", r"nobody tells you",
             r"every (developer|programmer|engineer) should", r"\bstop using\b", r"ultimate guide",
             r"cheat ?sheet", r"interview (questions|preparation|prep)", r"\bin \d+ minutes\b", r"game[- ]changer"]

# ---------- classics ----------
# Old posts that Hacker News readers keep posting again: their titles end in a year, like "(2015)".
CLASSIC_MIN_POINTS = 150
CLASSIC_MIN_AGE_YEARS = 3       # the article itself is at least this old
CLASSIC_FIRST_YEAR = 1960
CLASSIC_HISTORY_DAYS = 3650     # each classic is shown once
# Extra title words that place a classic under "Career and craft" (general programming essays).
# A classic with these words, or any engineering keyword, stays out of fields that aren't about code.
CLASSIC_CRAFT_WORDS = ["programmer", "programmers", "programming", "software", "engineer", "engineers",
                       "engineering", "code", "coding", "debugging", "bug", "bugs", "computer", "computers",
                       "hacker", "hackers", "complexity", "emacs", "vim", "llvm", "lru", "freebsd"]
# Keywords that in old Hacker News titles mostly mean something else ("Sega Saturn", "A Roadmap to
# Interstellar Flight", "Animated Factorization", "LLVM for Grad Students", "The Hair Dryer
# Incident"). Alone they place no classic; with a second keyword from the same field they count
# ("Saturn's moon Titan"). "Moon", "cancer" and "CEO" stay strong: they were right more often.
CLASSIC_WEAK_WORDS = ["saturn", "planet", "planets", "roadmap", "roadmaps", "battery", "batteries", "randomized",
                      "student", "students", "animated", "incident"]
CLASSIC_IDIOMS = [r"\bfor fun and profit\b"]  # "Smashing the Stack for Fun and Profit" is not about business
