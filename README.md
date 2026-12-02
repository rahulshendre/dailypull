# Daily Pull

[![CI](https://github.com/rahulshendre/dailypull/actions/workflows/ci.yml/badge.svg)](https://github.com/rahulshendre/dailypull/actions/workflows/ci.yml)
[![Daily build](https://github.com/rahulshendre/dailypull/actions/workflows/daily.yml/badge.svg)](https://github.com/rahulshendre/dailypull/actions/workflows/daily.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A few things worth reading today, for the work you do. Ranked by people, not AI.**

**[rahulshendre.github.io/dailypull](https://rahulshendre.github.io/dailypull/)**

Say what you do (engineer, designer, doctor, scientist, founder, writer, teacher and more) and today's reads for it show up at once. Later, untick the topics you don't care about and pick how many reads you want (1, 3 or 5). Every morning the page shows the best of what people upvoted, what newsletter editors picked and one classic that still holds up. No account, no email, no tracking, no feed to scroll. When you are done, you are done.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
  <img alt="Daily Pull showing four reads and a classic from 2002, each with the votes that earned its place" src="docs/screenshot-light.png" width="720">
</picture>

## Contents

- [Features](#features)
- [Fields](#fields)
- [How a link earns its place](#how-a-link-earns-its-place)
- [Architecture](#architecture)
- [Privacy](#privacy)
- [Running locally](#running-locally)
- [Configuration](#configuration)
- [Deployment](#deployment)
- [Operations](#operations)
- [Testing](#testing)
- [Project layout](#project-layout)
- [Contributing](#contributing)
- [Security](#security)
- [License](#license)

## Features

- **13 fields, 59 topics.** The first screen asks what you do, and one tap shows your field's reads with all of its topics. Under **Topics** you can untick some or add topics from any other field.
- **1, 3 or 5 reads a day.** With 3 or 5, one of them is a classic.
- **Every read says why it is there**, in plain facts: "1,285 points on Hacker News, 38 votes on Lobsters, picked by SRE Weekly".
- **Nothing repeats.** A link shown in the last 14 days is not shown again, and each classic appears only once.
- **Real reading times.** Every article is fetched once and its words counted. If a page can't be measured (a paywall, a login wall, a page drawn by JavaScript), no time is shown rather than a guess.
- **Read state.** Tick a read off and its link turns purple. Keyboard: `j` and `k` to move, `o` to open, `x` to mark read.
- **A page per field.** Every field has its own address, like [/design/](https://rahulshendre.github.io/dailypull/design/) or [/medicine/](https://rahulshendre.github.io/dailypull/medicine/). It opens straight to that field's reads and has its own title in link previews, so it can be sent to a friend. After the first visit, the address bar shows your field's page.
- **Remind me every day.** Pick a time and get a calendar file with one event that repeats daily and links to your field's page. The browser makes the file, so nothing is sent anywhere.
- **Installs to the home screen** as a quiet app, with no notifications.
- **Link previews.** Every page has its own share card, made by `scripts/make_cards.py`.
- **RSS for every field.** Follow a field in any feed reader at `/<field>/feed.xml` (for example [/space/feed.xml](https://rahulshendre.github.io/dailypull/space/feed.xml)), or every field at `/feed.xml`. Still no email.
- **Light and dark themes.** Dark follows the system until the reader picks one.
- **Small and fast.** Plain HTML, CSS and JavaScript: no framework, no build step, no third-party requests. A reader downloads only their field's list, about 20 KB.

## Fields

| Field | Topics |
|---|---|
| Software engineer | AI and coding agents, web and frontend, backend and databases, DevOps and SRE, Kubernetes and cloud native, security, Linux and systems, programming languages, open source, career and craft |
| Data scientist or ML researcher | Machine learning research, data engineering and analytics, statistics and data science, data visualization |
| Designer | UX and product design, graphic design and branding, typography, industrial design and objects |
| Founder or product manager | Startups and founders, product management, growth and marketing, tech business and strategy |
| Doctor, nurse or med student | Clinical medicine and evidence, public health, mental health and psychiatry, drugs and biotech, life in medicine |
| Scientist or researcher | Biology and life; physics, chemistry and math; climate and environment; mind and brain; how science works |
| Space and astronomy | Rockets and spaceflight, astronomy and the universe, planets and exploration |
| Finance or economics | Markets and investing, economics, personal finance, banking and fintech |
| Writer or journalist | Writing craft, books and publishing, journalism and media, ideas and essays |
| Architect or urbanist | Architecture and buildings, cities and urbanism, homes and interiors, transport and transit |
| Teacher | Teaching practice, how people learn, schools and education, universities |
| Filmmaker or video creator | Filmmaking and cinematography; editing, VFX and animation; YouTube and creators; movies and TV |
| Game developer | Game design, game programming and engines, game art, the games industry |

"Something else" shows every field's topics with none ticked.

Each field reads its own sources: medical journals and emergency medicine blogs for doctors, NASA, ESA and spaceflight reporters for space, the Nielsen Norman Group and type blogs for designers, and so on. Fields share the crowds: a story that Hacker News or Tildes voted up lands in every field its title belongs to.

## How a link earns its place

No model decides anything. Every score comes from people.

- **Votes, compared within each site.** A story is ranked against the other stories on its own site that day, so the top of Lobsters ties with the top of Hacker News. Hacker News stories come from the last 48 hours with at least 60 points: reads that held up, not what is on top this minute. [Tildes](https://tildes.net), a small non-profit community, adds votes for science, space, health, design, finance, games, film, books and more, one group at a time.
- **Agreement.** The same link on Hacker News and Lobsters, or in two newsletters, or on an expert's blog and Hacker News, gets a bonus for every extra independent place.
- **Editors' picks.** Every link in the latest issue of hand-curated newsletters (SRE Weekly, Golang Weekly, This Week in Rust, Import AI, Sidebar and UX Design Weekly for designers, Abnormal Returns for finance, Graphics Programming Weekly for game developers, Larry Ferlazzo for teachers and others) counts as a vote from a human editor. Sponsor blocks and click trackers are stripped.
- **Expert blogs** (Julia Evans, Brendan Gregg, Nielsen Norman Group, Derek Lowe, Quanta Magazine, Human Transit and others) start high because they post rarely and well. Company marketing and firehoses (Medium tags, trade news, general news) start low.
- **Topics stay in their field.** Topics come from words in the title. A source that names its topics keeps its posts inside its own field, so a medical journal's "novel agents" never shows up under AI agents.
- **News is not a read.** Stories from general news and consumer tech sites (BBC, The Verge and others) need a vote on Hacker News, Lobsters or Tildes or an editor's pick to get in, and even then they start lower.
- **Noise rules.** Politics, hiring threads, sponsor posts, shopping deals, journal corrections and non-English posts are dropped. Clickbait titles and flame wars (far more comments than votes) are pushed down. Old blog posts slowly sink. Each extra pick from the same source in a field costs a little, so no single site floods a list. A topic with nothing good enough that day shows fewer reads rather than filler.

**Classics.** On Hacker News, a repost of an old article gets its year in the title, like "Choose Boring Technology (2015)". If people still upvote it years later, it held up. The build collects those (about 6,000 posts), merges reposts of the same link and offers one per topic each day, from "Typography of Alien" for designers to "I went to 50 different dentists" for doctors. A classic about code stays in the fields about code.

## Architecture

```
 public sources                     once a day (GitHub Actions, from 00:17 UTC)      GitHub Pages
 ──────────────                     ──────────────────────────────────────           ────────────
 Hacker News, Lobsters, Tildes,     pipeline/build.py                                site/
 GitHub Trending, DEV, Mastodon     1. fetch everything (sources.py)        ──▶      index.html + app.js
 15 newsletter editors      ──▶     2. score: votes per site, agreement,             data/today.json
 800+ blogs, journals, YouTube         noise rules (rank.py)
 Reddit (optional)                  3. pick a varied list, 6 per topic at most
 Hacker News reposts (classics)     4. one classic per topic (classics.py)
                                    5. measure reading time (length.py)
                                    6. write site/data/today.json, one
                                       list, page and feed per field
                                       (publish.py)
```

There is no server and no database. A scheduled GitHub Actions job runs the Python pipeline, which writes one JSON file of about 340 picks and 60 classics across every field (about 65 KB gzipped). The static page loads that file and filters it in the browser for the reader's topics. The list of links already shown is kept in the Actions cache between runs.

The pipeline fetches about 870 sources concurrently, in about two minutes. Each request has its own timeout, no site gets more than four requests at a time, and the voting sites are fetched first so they never wait behind the feeds. Its only dependencies are `httpx` and `feedparser`.

## Privacy

- No accounts, cookies, analytics, or third-party scripts, fonts or images.
- Topics, read state and theme live in the browser's `localStorage`. Nothing is sent anywhere.
- The page loads only its own files under a strict Content-Security-Policy (`script-src 'self'`, no inline code).
- Outbound links open with `noopener noreferrer`.

## Running locally

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt

python -m pipeline.build                  # writes the lists, field pages and feeds (about two minutes)
python -m http.server -d site 8000        # open http://localhost:8000
```

## Configuration

No API keys are needed. One optional pair of repository secrets (Settings > Secrets and variables > Actions):

| Name | What it does |
|---|---|
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Adds 16 subreddits through Reddit's official API. Create a "script" app at reddit.com/prefs/apps. Reddit blocks anonymous access. |

Fields and their sources live in `pipeline/fields.py`, one block per field:

- `topics` and `keywords`: what a reader can pick, and the title words that place a story under each topic.
- `feeds`: blogs, journals and magazines. Each entry is `(name, feed_url, [topics], prior, kind)`. `prior` (0 to 10) is where its posts start: 7 for experts who post rarely, 3 to 4 for firehoses.
- `editors`: curated newsletters whose links count as editors' picks.
- `tildes`: the Tildes groups the field reads, with the topics their link posts belong to.

The ranking is tuned in `pipeline/config.py`:

- `VOTE_SCALE`, `AGREEMENT_BONUS`, the penalties, `GENERAL_NEWS` and the noise word lists: the whole ranking, in one place.
- `REFRESH_UTC`: when the page tells readers the next list arrives. It must match the first try of the cron in `.github/workflows/daily.yml`, and a test checks that.

The site's name is `SITE_NAME` in `pipeline/publish.py`, and the same constant in `site/assets/app.js` (a test keeps them equal). The build writes it into the home page, the field pages, the 404 page, the feeds and the app manifest. To rename the site:

1. Change both constants.
2. Run `python scripts/make_cards.py` on a Mac to redraw the share cards.
3. Run the build, then commit the cards, `site/index.html` and `site/404.html`.

## Deployment

The daily workflow publishes `site/` to GitHub Pages with the official Pages actions. No host tokens or secrets are involved.

1. Settings > Pages > Source: **GitHub Actions** (free plans need a public repository).
2. Actions > Daily build > **Run workflow** for the first list. After that the build is tried every three hours from 00:17 UTC. GitHub delays scheduled runs under load and sometimes drops them, so each try first checks whether today's list is already live and stops if it is. **Run workflow** always builds.

With a custom domain, the 404 page's links, the RSS feeds, the canonical and link preview addresses, the sitemap and `robots.txt` are adjusted automatically at deploy time. The share cards print the address, so redraw them with `DAILYPULL_SITE_URL=<new address> python scripts/make_cards.py`, where `<new address>` is the site's new root URL, for example `https://example.org/`. To add one, put the domain in Settings > Pages > Custom domain and point its DNS at GitHub Pages.

GitHub Pages can't send custom response headers, so the page sets its Content-Security-Policy in a meta tag. To host elsewhere, publish the same `site/` folder: `site/vercel.json` (Vercel) and `site/_headers` (Netlify, Cloudflare Pages) add the full set of security headers.

## Operations

- **One broken source never stops the run.** Every source is fetched on its own, and the build log prints the status of each one (`ok 25`, `error HTTPStatusError`, `skipped`).
- **No `substack.com` addresses.** Substack refuses requests from GitHub Actions, so a newsletter is only added when it has its own domain. A test enforces this.
- **Bad days don't ship.** If fewer than 40 candidates come back, the build exits with an error and nothing is published, so yesterday's page stays up.
- **Readers are told when a list is late.** If the new list hasn't arrived, the page says it is showing the previous day's picks.
- **History.** Links shown in the last 14 days and every classic shown in the last 10 years are kept in the Actions cache, so nothing repeats across days or redeploys.
- **Safe reruns.** Run the workflow again at any time from the Actions tab. A rerun on the same day replaces that day's list.

## Testing

```bash
python -m pytest                     # unit and browser tests
PW_CHANNEL=chrome python -m pytest   # use installed Chrome instead of a downloaded Chromium
```

The unit tests cover parsing every source, editor-link extraction (sponsors, trackers, navigation), scoring, agreement, noise rules, general news, topic tagging inside fields, selection, classics, reading time and the build. The browser tests (Playwright) cover the one-tap first visit, the line that explains a shared field page, the reader's local date, focus moving to each view's heading, the calendar file's format, the app manifest, topics from other fields, preferences saved before fields existed, topic filtering, the classic slot, read state across reloads, show more, changing topics, the empty, error and late states, keyboard shortcuts, blocked storage, unsafe links, themes and the mobile layout. CI runs both on every push and pull request.

## Project layout

```
pipeline/
  fields.py      every field: topics, keywords, feeds, editors, Tildes groups
  config.py      community sources and every ranking constant
  sources.py     fetchers and parsers for each source, editor-link extraction
  rank.py        filtering, topic tagging, scoring and selection
  classics.py    Hacker News year-tagged reposts
  length.py      reading time from each article's own text
  build.py       runs the pipeline and writes site/data/today.json
  publish.py     one list (data/<field>.json), page (<field>/) and RSS feed per field,
                 the sitemap, robots.txt and app manifest
  health.py      warnings for silent sources and data/health.json, the feed health report
  archive.py     turns a day's list into its small archive file
archive/         every day's reads (field, topic, title, link, source), committed by daily.yml
site/
  index.html     the page
  assets/        app.js, theme.js, style.css, favicon, icons/ and og/ (share cards)
  404.html, vercel.json, _headers
scripts/
  make_cards.py  draws the share cards (run on a Mac, commit the PNGs)
  make_icons.py  draws the home screen icons from the favicon
tests/           unit tests, Playwright browser tests, fixtures
.github/workflows/
  ci.yml         tests on every push and pull request
  daily.yml      daily build, deploy and archive commit
```

## Contributing

The most useful contribution is a source: a blog, journal, newsletter or community that keeps publishing things people in a field should read. A whole new field is welcome too. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

Please report vulnerabilities privately. See [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
