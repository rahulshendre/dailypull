# Contributing

Thanks for helping. Daily Pull stays useful only if its sources are good and its page stays small, so changes are judged by one question: does this make the daily list better or quieter?

## Suggest a source

Open an issue with:

- the name and the feed URL (RSS or Atom),
- which field and topics it covers (see `pipeline/fields.py`),
- two or three recent posts that show why people in that field should read it.

Good sources post rarely and well, or are curated by a person. Company marketing, SEO content and general news are usually turned down.

## Report a bad pick

If something on the page should not have been there (spam, an ad, politics, a dead link, the wrong topic), open an issue with the link and the date. Most fixes are a keyword in `pipeline/fields.py` or a rule in `pipeline/config.py`.

## Suggest a field

A field needs at least eight sources that post every week, keywords for each topic, and ideally a community that votes (a Tildes group) or a curated newsletter. Copy one of the blocks in `pipeline/fields.py`, add it to `FIELDS`, and run the build to see what it picks:

```bash
python -m pipeline.build --out /tmp/dailypull --history /tmp/dailypull/history.json
```

The browser keeps its own copy of the field list in `site/assets/app.js`. A test fails until the two match.

## Code changes

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
```

- Keep the page dependency-free: no frameworks, no build step, no third-party requests.
- Keep ranking free of AI models. Scores come from people: votes, editors and agreement.
- Add or update tests with every change. Source parsers are tested against saved fixtures in `tests/fixtures/`, never live sites.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), for example `feat(sources): add the Lobsters RSS feed`.
