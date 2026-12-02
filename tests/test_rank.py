import time

from pipeline import config, rank, sources


def cand(title="Some title here", source="Blog", points=0, comments=0, text="", hints=(), prior=None,
         editors=(), url=None, published=None):
    # Each source links its own site, so the same-source penalty sees it as one source.
    site = source.lower().replace(" ", "-")
    return sources.candidate(source, title, url or f"https://{site}.example.com/{abs(hash(title + source))}",
                             text=text, points=points, comments=comments, hints=hints, prior=prior,
                             editors=editors, published=published or time.time())


# ---------- topics ----------

def test_keyword_topics_match_whole_words_only():
    assert rank.keyword_topics("Running Kubernetes operators in production") == ["cloud"]
    assert "ai" in rank.keyword_topics("How AI agents write code")
    assert rank.keyword_topics("She said it was fine") == []


def test_a_single_body_word_does_not_set_a_topic():
    c = cand("Datacenters in space approved", text="with the deployment of 100,000 satellites")
    assert rank.topics_for(c) == []
    c = cand("Datacenters in space approved", text="deployment, incident, outage and on-call")
    assert rank.topics_for(c)[0] == "devops"


def test_title_beats_hints_and_ties_go_to_the_narrower_topic():
    assert rank.topics_for(cand("1Password security incident"))[0] == "security"
    assert rank.topics_for(cand("Rust compiler internals", hints=["web"])) == ["languages", "web"]


def test_hints_more_places_agree_on_come_first():
    a = cand("Ladybird first alpha", source="Simon", hints=["ai"], url="https://ladybird.org/a")
    b = cand("Ladybird first alpha", source="JS Weekly", hints=["web"], url="https://ladybird.org/a")
    c = cand("Ladybird first alpha", source="Frontend Focus", hints=["web"], url="https://ladybird.org/a")
    merged = sources.dedupe([a, b, c])[0]
    assert rank.topics_for(merged)[0] == "web"


def test_a_fields_own_source_keeps_its_posts_in_that_field():
    assert rank.topics_for(cand("Novel agents for resistant hypertension", hints=["clinical"])) == ["clinical"]
    assert "ai" in rank.topics_for(cand("Novel agents for resistant hypertension"))  # no source tags: any field


def test_hints_from_other_fields_only_widen_where_keywords_point():
    science = ["physics", "biology", "astronomy"]  # a science magazine that also covers space
    assert rank.topics_for(cand("A new map of the Martian surface", hints=science)) == ["planetary"]
    assert rank.topics_for(cand("Notes from the lab", hints=science)) == ["physics", "biology"]


def test_model_releases_and_visualizations_from_hacker_news_reach_data():
    # The day's best-voted stories for data people, which used to reach no field (2 December).
    def topics(title):
        return rank.topics_for(cand(title, source="Hacker News", points=300))

    assert topics("Amazon Ergo: A fast, cost-effective open-weights model") == ["ml"]
    assert topics("Clairic and Clairic-flash are now open-weight") == ["ml"]
    assert topics("Caveling-2-Mini (post-trained/fine-tuned Inkling-2-Mini)") == ["ml"]
    assert topics("Micromorts – visualizing your chances of dying doing everyday activities") == ["dataviz"]
    assert topics("Lifting weights twice a week") == []


def test_generalist_sources_are_placed_by_keywords_only():
    hints = {spec[0]: spec[2] for spec in config.FEEDS}

    def topics(title, source):
        return rank.topics_for(cand(title, source=source, hints=hints[source]))

    # Off-topic posts that their source's topics used to lock into a field (2 December).
    assert topics("The internet killed original fiction", "Works in Progress") == ["craft"]
    assert topics("Christopher Nolan on Michael Caine", "Daring Fireball") == []
    assert not {config.FIELD_OF[t] for t in topics("My Essay on Michael Levin in LIFE", "Not Boring")} & {"product"}
    # On-topic posts still land where they belong.
    assert topics("How to make a lovable city", "Works in Progress") == ["cities"]
    assert topics("Antitrust and the App Store business model", "Daring Fireball")[0] == "strategy"


def test_classics_about_code_stay_in_fields_about_code():
    topics = rank.classic_topics("Professor Frisby's Mostly Adequate Guide to Functional Programming")
    assert "highered" not in topics and "career" in topics
    assert rank.classic_topics("If the moon were only 1 pixel: A tediously accurate solar system model") == \
        ["planetary"]


def test_a_weak_word_needs_a_second_keyword_to_place_a_classic():
    for title in ["Sega Saturn Architecture – A practical analysis", "Animated Factorization",
                  "How one ED mobilized his department during a mass casualty incident",
                  "Stop Making Students Use Eclipse", "Smashing the Stack for Fun and Profit"]:
        assert rank.classic_topics(title) == [], title
    assert rank.classic_topics("A Roadmap to Interstellar Flight") == ["astronomy"]  # not product
    assert rank.classic_topics("Saturn's moon Titan has methane lakes") == ["planetary"]
    assert rank.classic_topics("Teachers, not students, decide what the classroom reads")[0] == "teaching"
    assert rank.classic_topics("Batteries included with Emacs") == ["career"]


def test_classic_topics_include_craft_essays():
    assert "career" in rank.classic_topics("Things every programmer should know about time")
    assert rank.classic_topics("Let's build a simple database") == ["backend"]


# ---------- filters ----------

def test_keep_drops_politics_hiring_and_non_english():
    assert rank.keep(cand("Postgres vacuum explained"))
    assert not rank.keep(cand("Trump signs order on AI"))
    assert not rank.keep(cand("Ask HN: Who is hiring? (December 2026)"))
    assert not rank.keep(cand("Como utilizar o DevOps Guidance para avaliar a maturidade das equipes"))
    assert not rank.keep(cand("Kubernetes 入門 ガイド のための 完全な チュートリアル"))
    assert rank.keep(cand("Leader election in Raft, step by step"))


# ---------- scores ----------

def test_votes_are_compared_within_each_site():
    hn = [cand(f"HN story {n}", source="Hacker News", points=p) for n, p in enumerate([100, 300, 900])]
    lob = [cand(f"Lobsters story {n}", source="Lobsters", points=p) for n, p in enumerate([5, 20, 60])]
    blog = cand("A blog post", prior=7.0)
    rank.base_scores(hn + lob + [blog])
    assert hn[2]["base"] == lob[2]["base"] == 9.0      # top of each site ties
    assert hn[0]["base"] == lob[0]["base"] == 4.0
    assert blog["base"] == 7.0


def test_videos_start_below_reads_from_equally_trusted_sources():
    post = cand("A long essay", prior=6.0)
    video = cand("A long video", prior=6.0)
    video["kind"] = "video"
    voted = cand("A trailer", source="Tildes", points=28)
    voted["kind"] = "video"
    rank.base_scores([post, video, voted])
    assert post["base"] == 6.0
    assert video["base"] == 6.0 - config.VIDEO_PRIOR_PENALTY
    assert voted["base"] == config.VOTE_SCALE["Tildes"][0] + config.VOTE_SCALE["Tildes"][1] / 2  # votes decide


def test_agreement_between_places_adds_up():
    url = "https://example.com/same"
    copies = [cand("Same story", source="Hacker News", points=200, url=url),
              cand("Same story", source="Lobsters", points=30, url=url),
              cand("Same story", source="SRE Weekly", editors=["SRE Weekly"], prior=5.5, url=url)]
    rank.base_scores(copies)
    merged = sources.dedupe(copies)[0]
    assert merged["places"] == ["Hacker News", "Lobsters", "SRE Weekly"]
    alone = cand("Other story", source="Hacker News", points=200)
    rank.base_scores([alone])
    assert rank.score(merged) - rank.score(alone) >= 2 * config.AGREEMENT_BONUS - 0.01


def test_clickbait_and_flamewars_are_pushed_down():
    plain = cand("How we cut Postgres latency", source="Hacker News", points=300, comments=80)
    bait = cand("10 things every developer should know", source="Hacker News", points=300, comments=80)
    war = cand("Tabs are better than spaces", source="Hacker News", points=100, comments=400)
    rank.base_scores([plain, bait, war])
    assert rank.score(bait) < rank.score(plain)
    assert rank.score(war) < rank.score(plain)


def test_old_blog_posts_sink():
    now = time.time()
    fresh = cand("Fresh post", prior=7.0, published=now)
    old = cand("Old post", prior=7.0, published=now - 3 * 86400)
    rank.base_scores([fresh, old])
    assert rank.score(old, now) < rank.score(fresh, now)


def test_signals_say_why_in_plain_facts():
    url = "https://example.com/x"
    copies = [cand("X", source="Lobsters", points=88, url=url), cand("X", source="Hacker News", points=1412, url=url),
              cand("X", source="Golang Weekly", editors=["Golang Weekly"], url=url),
              cand("X", source="Postgres Weekly", editors=["Postgres Weekly"], url=url)]
    merged = sources.dedupe(copies)[0]
    assert rank.signals(merged) == ["1,412 points on Hacker News", "88 votes on Lobsters",
                                    "picked by Golang Weekly and Postgres Weekly"]
    assert rank.signals(cand("A blog post")) == []


# ---------- selection ----------

def test_select_caps_topics_and_varies_sources():
    cands = [cand(f"LLM agents part {n}", source="Hacker News", points=500 - n) for n in range(10)]
    cands += [cand(f"Ransomware report {n}", source="Krebs", prior=6.0) for n in range(2)]
    cands += [cand(f"Rust compiler notes {n}", source="Lobsters", points=40) for n in range(3)]
    rank.base_scores(cands)
    for c in cands:
        c["score"] = rank.score(c)
    picks = rank.select(cands, per_topic=3)
    firsts = [p["topics"][0] for p in picks]
    assert firsts.count("ai") == 3 and firsts.count("security") == 2 and firsts.count("languages") == 3
    scores = [p["score"] for p in picks]
    assert scores == sorted(scores, reverse=True)
    assert [p["cand"]["source"] for p in picks[:3]] != ["Hacker News"] * 3


def test_source_penalty_counts_within_a_field():
    rust = [cand(f"Rust compiler notes {n}", source="Hacker News") for n in range(3)]
    space = cand("Starship flight test recap", source="Hacker News")
    for c in rust + [space]:
        c["score"] = 9.0
    picks = rank.select(rust + [space])
    assert next(p for p in picks if p["topics"][0] == "spaceflight")["score"] == 9.0
    assert sorted(p["score"] for p in picks if p["topics"][0] == "languages") == [7.4, 8.2, 9.0]


def test_hacker_news_stories_from_different_sites_are_not_one_source():
    hn = [cand(f"Rust compiler notes {n}", source="Hacker News", url=f"https://blog{n}.example/rust") for n in range(3)]
    same_site = cand("Rust borrow checker essay", source="Hacker News", url="https://blog0.example/borrow")
    for c in hn + [same_site]:
        c["score"] = 9.0
    picks = {p["cand"]["url"]: p["score"] for p in rank.select(hn + [same_site])}
    assert [picks[c["url"]] for c in hn] == [9.0, 9.0, 9.0]
    assert picks[same_site["url"]] == 9.0 - config.SOURCE_PENALTY


def test_one_story_under_two_links_is_picked_once_per_field():
    def story(title, source, url, score):
        c = cand(title, source=source, url=url)
        c["score"] = score
        return c

    gemma = [story("CellGemma – Model built to help accelerate discovery of new cancer therapies", "Hacker News",
                   "https://deepmind.google/models/cellgemma/", 8.2),
             story("CellGemma: Predicting cell responses to help accelerate cancer research", "Hacker News",
                   "https://blog.google/technology/research/cellgemma/", 6.1)]
    spirits = [story("Animal Spirits: The Economy is Booming", "A Wealth of Common Sense",
                     "https://awealthofcommonsense.com/2026/12/animal-spirits", 5.9),
               story("Animal Spirits: The Economy is Booming", "The Irrelevant Investor",
                     "https://theirrelevantinvestor.com/2026/12/animal-spirits", 5.9)]
    for c in spirits:
        c["hints"] = ["markets"]
    picks = rank.select(gemma + spirits)
    assert [p["cand"]["url"] for p in picks] == [gemma[0]["url"], spirits[0]["url"]]


def test_same_story_does_not_merge_a_series_or_look_alikes():
    def same(a, b, source_b="Blog", url_b="https://example.com/b"):
        return rank.same_story(cand(a, url="https://example.com/a"), cand(b, source=source_b, url=url_b))

    assert same("Pantone names Aqua Splash its Colour of the Year for 2027",
                "Pantone Makes a Splash With Its 2027 Colour of the Year", "Design Milk", "https://dm.example/p")
    assert not same("Mapped: The Median Salary in Every U.S. State",  # one source, two posts
                    "Mapped: The Average Electricity Bill in Every U.S. State")
    assert not same("The making of Canada's first Inuit university, Part II",
                    "The making of Canada's first Inuit university, Part I")
    assert not same("Links", "Links", "Other blog", "https://other.example/links")
    assert not same("Unreal Engine 5.9's New Multiplayer System Is INSANE!",
                    "Unreal Engine 5 Tutorial - Online Multiplayer Interactions", "Other", "https://other.example/u")


def scored(title, score, **kw):
    c = cand(title, hints=["security"], **kw)
    c["score"] = score
    return c


def test_links_people_vouched_for_lead_their_topic_and_take_its_places_first():
    blogs = [scored(f"Ransomware blog post {n}", 7.0 - n / 10, source=f"Blog {n}") for n in range(6)]
    voted = scored("Ransomware story with votes", 5.5, source="Hacker News", points=120)
    picked = scored("Ransomware post an editor picked", 5.2, source="Blog 9", editors=["Risky Bulletin"])
    picks = rank.select(blogs + [voted, picked], per_topic=4)
    assert [p["cand"]["title"] for p in picks] == [
        "Ransomware story with votes", "Ransomware post an editor picked",
        "Ransomware blog post 0", "Ransomware blog post 1"]  # the rest still fill the topic, in their order
    assert [p["score"] for p in picks] == [5.5, 5.2, 5.19, 5.18]


def test_weak_or_news_vouching_competes_on_score():
    blog = scored("Ransomware blog post", 6.4, source="Blog")
    weak = scored("Ransomware notes with two votes", 4.1, source="Lobsters", points=2)
    news = scored("Ransomware gang arrested", 5.6, source="Tildes", points=27,
                  url="https://www.bbc.com/news/articles/x")
    picks = rank.select([blog, weak, news])
    assert [(p["cand"]["title"], p["score"]) for p in picks] == [
        ("Ransomware blog post", 6.4), ("Ransomware gang arrested", 5.6), ("Ransomware notes with two votes", 4.1)]


def test_a_topic_nobody_vouched_for_keeps_its_scores():
    blogs = [scored(f"Ransomware blog post {n}", 6.0 - n, source=f"Blog {n}") for n in range(3)]
    assert [p["score"] for p in rank.select(blogs)] == [6.0, 5.0, 4.0]


def test_nothing_under_the_floor_gets_in():
    good, weak = cand("Rust compiler notes"), cand("Rust borrow checker tips")
    good["score"], weak["score"] = 6.0, 1.0
    assert [p["cand"] for p in rank.select([good, weak])] == [good]


def test_select_skips_items_without_a_topic():
    c = cand("Cornwall market news")
    c["base"], c["score"] = 9.0, 9.0
    assert rank.select([c]) == []


# ---------- general news ----------

def test_general_news_needs_people_to_vouch_for_it():
    bbc = cand("Christmas market cancels bookings after AI backlash", source="Mastodon",
               url="https://www.bbc.co.uk/news/articles/x1")
    bbc["votes"] = {"Mastodon": 93}
    assert not rank.keep(bbc)

    verge = cand("Bureau discloses cybersecurity incident", source="Hacker News", url="https://www.theverge.com/x")
    verge["votes"] = {"Hacker News": 300}
    assert rank.keep(verge)

    edited = cand("Outage report from a newspaper", source="SRE Weekly", url="https://www.nytimes.com/x",
                  editors=["SRE Weekly"])
    assert rank.keep(edited)

    tildes = cand("Coral bleaching reversed in a lab", source="Tildes", points=25, url="https://www.bbc.com/x")
    assert rank.keep(tildes)


def test_general_news_starts_lower():
    blog = cand("Kubernetes upgrade notes", url="https://example.com/k8s", prior=6.0)
    news = cand("Kubernetes upgrade notes", url="https://news.bbc.co.uk/k8s", prior=6.0)
    assert rank.score(blog) - rank.score(news) == config.GENERAL_NEWS_PENALTY
    assert not rank.is_general_news("https://bbc-engineering.example.com/post")


def test_job_ads_fundraisers_and_paid_posts_are_dropped():
    for title in ["We’re hiring a Finance and Operations Manager", "We are hiring a designer",
                  "Job Opening: Senior Experience Designer (Remote, Full-time; Europe)",
                  "Survey Statistics: Blue Rose Research is hiring !", "Acme (YC W24) Is Hiring Founding Engineers",
                  "Episode 169: Our Winter Fundraiser", "The Launch of Our End-of-Year Fundraiser!",
                  "[$] Hardening system-call dispatch", "STAT+: At Epic, Judy Faulkner is firmly in control",
                  "Five questions to ask about the Anthropic IPO [Members]",
                  "LAST CALL FOR ENROLLMENT: AI Engineering Fundamentals",
                  "What Separates Long-Standing Betting Platforms From Short-Lived Scams?"]:
        assert not rank.keep(cand(title)), title
    # The same words inside a real read stay.
    for title in ["He Helped Build Grok. Now He’s Betting Against the Labs.", "How to Interview and Hire ML Engineers",
                  "Latest Fundraising Efforts Show OpenAI & Anthropic on Divergent Paths",
                  "State of the tech job market: late 2026", "Why nobody is hiring junior engineers now",
                  "How STAT got inside Epic Systems", "Making sense of the $ sign in shell scripts"]:
        assert rank.keep(cand(title)), title


def test_feed_categories_drop_paid_posts_ads_and_job_ads():
    def labelled(source, *labels):
        c = cand("A perfectly normal title", source=source)
        c["categories"] = list(labels)
        return c

    assert not rank.keep(labelled("Jane Friedman", "ai", "premium content"))
    assert not rank.keep(labelled("Grist", "sponsored"))
    assert not rank.keep(labelled("Remap", "feature", "subscriber only"))
    assert rank.keep(labelled("Jane Friedman", "fiction craft", "free"))
    # Some labels only mean "not a read" at one source.
    assert not rank.keep(labelled("Stratechery", "daily update", "interviews"))
    assert rank.keep(labelled("Stratechery", "articles"))
    assert not rank.keep(labelled("Nielsen Norman Group", "announcement"))
    assert rank.keep(labelled("Nielsen Norman Group", "article"))
    assert not rank.keep(labelled("Statistical Modeling", "bayesian statistics", "jobs"))
    assert rank.keep(labelled("Stack Overflow Blog", "jobs"))  # an article about the job market


def test_source_specific_categories_name_real_sources():
    names = {spec[0] for spec in config.FEEDS}
    assert set(config.SKIP_SOURCE_CATEGORIES) <= names
    assert all(label == label.lower() for labels in config.SKIP_SOURCE_CATEGORIES.values() for label in labels)
    assert all(label == label.lower() for label in config.SKIP_CATEGORIES)


def test_sponsor_posts_are_dropped():
    assert not rank.keep(cand("Sponsor: AnyPost"))
    assert not rank.keep(cand("Grab the Best Black Friday Deals on 3D Tools"))
    assert not rank.keep(cand("Why You're Failing at Sales (And How to Fix Your Pricing) 24-Hours Only"))
    assert not rank.keep(cand("LIMITED TIME OFFER: All in One Interview Prep"))
    assert not rank.keep(cand("How Busan deals with stairs #daypass #busan"))
    assert not rank.keep(cand("Correction: Trial of semaglutide in adolescents"))
    assert not rank.keep(cand("Midweek Movie Free Talk"))
    assert rank.keep(cand("Writing a C# and F# interop layer"))
    assert not rank.keep(cand("[Sponsored] Try our database"))
    assert rank.keep(cand("Sponsorship models in open source"))
