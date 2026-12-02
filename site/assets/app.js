"use strict";

(() => {
  // Keep in sync with pipeline/fields.py (a test checks this). Plain JSON between the markers.
  const FIELDS = /* fields:start */ [
    {
      "id": "engineering",
      "label": "Software engineer",
      "audience": "software engineers",
      "note": "AI, web, backend, DevOps, security, systems",
      "topics": {
        "ai": "AI and coding agents",
        "web": "Web and frontend",
        "backend": "Backend and databases",
        "devops": "DevOps and SRE",
        "cloud": "Kubernetes and cloud native",
        "security": "Security",
        "systems": "Linux and systems",
        "languages": "Programming languages",
        "oss": "Open source",
        "career": "Career and craft"
      }
    },
    {
      "id": "data",
      "label": "Data scientist or ML researcher",
      "audience": "data scientists and ML researchers",
      "note": "Machine learning, data engineering, statistics, charts",
      "topics": {
        "ml": "Machine learning research",
        "dataeng": "Data engineering and analytics",
        "stats": "Statistics and data science",
        "dataviz": "Data visualization"
      }
    },
    {
      "id": "design",
      "label": "Designer",
      "audience": "designers",
      "note": "UX, graphic design, type, objects",
      "topics": {
        "ux": "UX and product design",
        "visual": "Graphic design and branding",
        "type": "Typography",
        "objects": "Industrial design and objects"
      }
    },
    {
      "id": "product",
      "label": "Founder or product manager",
      "audience": "founders and product managers",
      "note": "Startups, product, growth, strategy",
      "topics": {
        "startups": "Startups and founders",
        "product": "Product management",
        "growth": "Growth and marketing",
        "strategy": "Tech business and strategy"
      }
    },
    {
      "id": "medicine",
      "label": "Doctor, nurse or med student",
      "audience": "doctors, nurses and med students",
      "note": "Clinical evidence, public health, mental health, drugs",
      "topics": {
        "clinical": "Clinical medicine and evidence",
        "publichealth": "Public health",
        "mentalhealth": "Mental health and psychiatry",
        "biotech": "Drugs and biotech",
        "medlife": "Life in medicine"
      }
    },
    {
      "id": "science",
      "label": "Scientist or researcher",
      "audience": "scientists and researchers",
      "note": "Biology, physics, climate, the brain",
      "topics": {
        "biology": "Biology and life",
        "physics": "Physics, chemistry and math",
        "climate": "Climate and environment",
        "brain": "Mind and brain",
        "research": "How science works"
      }
    },
    {
      "id": "space",
      "label": "Space and astronomy",
      "audience": "space and astronomy fans",
      "note": "Rockets, telescopes, planets",
      "topics": {
        "spaceflight": "Rockets and spaceflight",
        "astronomy": "Astronomy and the universe",
        "planetary": "Planets and exploration"
      }
    },
    {
      "id": "finance",
      "label": "Finance or economics",
      "audience": "people in finance and economics",
      "note": "Markets, economics, money, banking",
      "topics": {
        "markets": "Markets and investing",
        "economics": "Economics",
        "money": "Personal finance",
        "banking": "Banking and fintech"
      }
    },
    {
      "id": "writing",
      "label": "Writer or journalist",
      "audience": "writers and journalists",
      "note": "Craft, books, journalism, essays",
      "topics": {
        "craft": "Writing craft",
        "books": "Books and publishing",
        "journalism": "Journalism and media",
        "essays": "Ideas and essays"
      }
    },
    {
      "id": "architecture",
      "label": "Architect or urbanist",
      "audience": "architects and urbanists",
      "note": "Buildings, cities, homes, transport",
      "topics": {
        "buildings": "Architecture and buildings",
        "cities": "Cities and urbanism",
        "homes": "Homes and interiors",
        "transport": "Transport and transit"
      }
    },
    {
      "id": "education",
      "label": "Teacher",
      "audience": "teachers",
      "note": "Teaching, learning science, schools, universities",
      "topics": {
        "teaching": "Teaching practice",
        "learning": "How people learn",
        "schools": "Schools and education",
        "highered": "Universities"
      }
    },
    {
      "id": "film",
      "label": "Filmmaker or video creator",
      "audience": "filmmakers and video creators",
      "note": "Filmmaking, editing and VFX, YouTube, movies",
      "topics": {
        "filmmaking": "Filmmaking and cinematography",
        "post": "Editing, VFX and animation",
        "creators": "YouTube and creators",
        "screen": "Movies and TV"
      }
    },
    {
      "id": "games",
      "label": "Game developer",
      "audience": "game developers",
      "note": "Game design, engines, art, the industry",
      "topics": {
        "gamedesign": "Game design",
        "gamedev": "Game programming and engines",
        "gameart": "Game art",
        "gamebiz": "The games industry"
      }
    }
  ] /* fields:end */;
  // The site's name, for page titles and the calendar reminder. pipeline/publish.py has the same one.
  const SITE_NAME = "Daily Pull";
  const TOPICS = Object.assign({}, ...FIELDS.map((f) => f.topics));
  const FIELD_OF = Object.fromEntries(FIELDS.flatMap((f) => Object.keys(f.topics).map((t) => [t, f.id])));
  const EVERYTHING = "all";  // "Something else": pick from every field
  const AMOUNTS = [1, 3, 5];
  const DEFAULT_AMOUNT = 3;
  const PREFS_KEY = "dp.prefs.v1";
  const READ_KEY = "dp.read.v1";
  const THEME_KEY = "dp.theme.v1";  // also read by theme.js before the page paints
  // The home page and every field page (/design/, /medicine/) resolve paths from the site root:
  // field pages carry <base href="../">.
  const ROOT = new URL(".", document.baseURI);
  const PAGE_FIELD = FIELDS.some((f) => f.id === document.documentElement.dataset.field)
    ? document.documentElement.dataset.field : null;
  const LATE_AFTER_MS = 3 * 60 * 60 * 1000;
  const KEEP_READ_MS = 30 * 24 * 60 * 60 * 1000;

  const $ = (id) => document.getElementById(id);
  const VIEWS = ["loading", "error", "field", "setup", "today"];

  // Storage that keeps working in memory when localStorage is blocked or full.
  const store = {
    get(key, fallback) {
      try {
        const raw = localStorage.getItem(key);
        return raw === null ? fallback : JSON.parse(raw);
      } catch {
        return fallback;
      }
    },
    set(key, value) {
      try {
        localStorage.setItem(key, JSON.stringify(value));
      } catch {
        /* private mode or quota: state still lives in memory for this visit */
      }
    },
  };

  let prefs = pagePrefs(loadPrefs());
  let readMap = loadRead();
  let data = null;
  let extra = 0;
  let showAll = false;
  let draftField = null;  // the field whose topics the setup form shows

  // Saved before fields existed: {topics, count} with engineering topics. The field is then
  // the one the first topic belongs to.
  function loadPrefs() {
    const p = store.get(PREFS_KEY, null);
    if (!p || !Array.isArray(p.topics)) return null;
    const topics = p.topics.filter((t) => Object.hasOwn(TOPICS, t));
    if (!topics.length) return null;
    const known = p.field === EVERYTHING || FIELDS.some((f) => f.id === p.field);
    return {
      field: known ? p.field : FIELD_OF[topics[0]],
      topics,
      count: AMOUNTS.includes(p.count) ? p.count : DEFAULT_AMOUNT,
    };
  }

  function fieldById(id) {
    return FIELDS.find((f) => f.id === id) || null;
  }

  function fieldUrl(id) {
    return fieldById(id) ? new URL(`${id}/`, ROOT).href : ROOT.href;
  }

  // A field page shows its own field: the reader's saved topics when they are for this field,
  // otherwise all of its topics. Nothing is saved until the reader changes something.
  function pagePrefs(saved) {
    if (!PAGE_FIELD || (saved && saved.field === PAGE_FIELD)) return saved;
    return {
      field: PAGE_FIELD,
      topics: Object.keys(fieldById(PAGE_FIELD).topics),
      count: saved ? saved.count : DEFAULT_AMOUNT,
    };
  }

  function loadRead() {
    const raw = store.get(READ_KEY, {});
    const cutoff = Date.now() - KEEP_READ_MS;
    const out = {};
    if (raw && typeof raw === "object") {
      for (const [id, ts] of Object.entries(raw)) if (typeof ts === "number" && ts > cutoff) out[id] = ts;
    }
    return out;
  }

  // Someone who opened a shared field page and has never saved topics or ticked a read here.
  const firstVisit = () => PAGE_FIELD && !store.get(PREFS_KEY, null) && !Object.keys(readMap).length;

  const isRead = (id) => Object.hasOwn(readMap, id);
  function setRead(id, value) {
    if (value) readMap[id] = Date.now();
    else delete readMap[id];
    store.set(READ_KEY, readMap);
  }

  // After a reader's own action, focus moves to the new view's heading, so keyboard and screen
  // reader users keep their place. The first view of a visit leaves focus alone.
  let moveFocus = false;
  const andFocus = (fn) => (...args) => {
    moveFocus = true;
    fn(...args);
  };

  function show(name) {
    for (const v of VIEWS) $(`view-${v}`).hidden = v !== name;
    $("edit-topics").hidden = name !== "today";
    $("foot").hidden = name === "loading";  // drawn early, the footer jumps when the list arrives
    $("keys").hidden = name !== "today";
    $("remind").hidden = name !== "today";
    window.scrollTo(0, 0);
    const heading = $(`view-${name}`).querySelector("h1");
    if (moveFocus && heading) {
      heading.focus();
      moveFocus = false;
    }
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function safeUrl(value) {
    try {
      const u = new URL(value);
      return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
    } catch {
      return null;
    }
  }


  // ---------- data ----------

  function validPick(p) {
    return p && typeof p.id === "string" && typeof p.title === "string" && safeUrl(p.url)
      && Array.isArray(p.topics);
  }

  const tidy = (p) => ({
    ...p,
    score: Number(p.score) || 0,
    // Measured by the build; missing when the article couldn't be measured. Never guessed.
    minutes: Number(p.minutes) >= 1 ? Math.round(Number(p.minutes)) : null,
    signals: Array.isArray(p.signals) ? p.signals.filter((s) => typeof s === "string") : [],
    excerpt: typeof p.excerpt === "string" ? p.excerpt : "",
    domain: typeof p.domain === "string" ? p.domain : "",
  });

  async function fetchJson(url) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 10000);
    try {
      const res = await fetch(url, { cache: "no-cache", signal: ctrl.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      if (!json || !Array.isArray(json.picks)) throw new Error("unexpected data");
      json.picks = json.picks.filter(validPick).map(tidy);
      json.classics = (Array.isArray(json.classics) ? json.classics : []).filter(validPick).map(tidy);
      return json;
    } finally {
      clearTimeout(timer);
    }
  }

  const uniqueById = (items) => [...new Map(items.map((p) => [p.id, p])).values()];

  // Only the files for the reader's fields (about 20 KB each). Every field, or a build without
  // per-field files, falls back to the whole list.
  async function fetchData(all) {
    const whole = () => fetchJson(new URL("data/today.json", ROOT)).then((d) => ({ ...d, full: true }));
    if (all || !prefs) return whole();
    const ids = [...new Set(prefs.topics.map((t) => FIELD_OF[t]))];
    try {
      const parts = await Promise.all(ids.map((id) => fetchJson(new URL(`data/${id}.json`, ROOT))));
      return {
        ...parts[0],
        picks: uniqueById(parts.flatMap((d) => d.picks)),
        classics: uniqueById(parts.flatMap((d) => d.classics)),
        full: false,
      };
    } catch {
      return whole();
    }
  }

  async function load() {
    show("loading");
    try {
      data = await fetchData(showAll);
      renderToday();
    } catch {
      $("error-text").textContent = navigator.onLine === false
        ? "You're offline. Connect to the internet, then try again."
        : "The list didn't come through. Try again in a moment.";
      show("error");
    }
  }

  // ---------- first visit: what do you do? ----------

  // Each field is a real link to its page, so it can be opened in a new tab and crawled. A plain
  // click stays on this page and shows the list at once. "Something else" has no page: it asks
  // for topics.
  function buildFields() {
    const list = $("field-list");
    list.textContent = "";
    const choices = [...FIELDS, { id: EVERYTHING, label: "Something else", note: "Pick topics from every field" }];
    for (const f of choices) {
      const li = el("li");
      const pick = f.id === EVERYTHING ? el("button", "field-pick") : el("a", "field-pick");
      if (f.id === EVERYTHING) pick.type = "button";
      else pick.href = fieldUrl(f.id);
      pick.dataset.field = f.id;
      pick.append(el("span", "field-name", f.label), el("span", "field-note", f.note));
      li.append(pick);
      list.append(li);
    }
  }

  function openFields() {
    $("field-cancel").hidden = !prefs;
    document.title = `What do you do? ${SITE_NAME}`;
    show("field");
  }

  // One tap: a field shows today's reads in all of its topics. A reader who picks the field they
  // already have keeps their own topics. Topics and the count stay one tap away, under Topics.
  function pickField(id) {
    const field = fieldById(id);
    if (!prefs || prefs.field !== id) {
      prefs = { field: id, topics: Object.keys(field.topics), count: prefs ? prefs.count : DEFAULT_AMOUNT };
      data = null;  // another field's file
    }
    store.set(PREFS_KEY, prefs);
    if (PAGE_FIELD && id !== PAGE_FIELD) {
      window.location.assign(fieldUrl(id));  // another field lives at its own address
      return;
    }
    extra = 0;
    showAll = false;
    route();
  }

  // ---------- topics ----------

  function topicBox(id, label, checked) {
    const row = el("label", "topic");
    const input = el("input");
    input.type = "checkbox";
    input.name = "topic";
    input.value = id;
    input.checked = checked;
    row.append(input, document.createTextNode(label));
    return row;
  }

  function topicGroup(field, chosen, withLegend) {
    const group = el("fieldset", "topic-group");
    if (withLegend) group.append(el("legend", "", field.label));
    const grid = el("div", "topic-grid");
    for (const [id, label] of Object.entries(field.topics)) grid.append(topicBox(id, label, chosen.has(id)));
    group.append(grid);
    return group;
  }

  function buildAmount() {
    const amount = $("amount");
    amount.textContent = "";
    for (const n of AMOUNTS) {
      const option = el("label");
      const input = el("input");
      input.type = "radio";
      input.name = "count";
      input.value = String(n);
      option.append(input, document.createTextNode(String(n)));
      amount.append(option);
    }
  }

  // `fresh`: a new choice, so the saved topics don't carry over. A field then starts with all of
  // its own topics ticked; "Something else" (every field) starts with none.
  function openSetup(fieldId, fresh) {
    draftField = fieldId;
    const field = fieldById(fieldId);
    const keep = prefs && !fresh ? prefs.topics : [];
    const chosen = new Set(field && fresh ? [...keep, ...Object.keys(field.topics)] : keep);

    const grid = $("topic-grid");
    const others = $("other-fields");
    grid.textContent = "";
    others.textContent = "";
    if (field) {
      grid.append(topicGroup(field, chosen, false));
      for (const f of FIELDS) if (f !== field) others.append(topicGroup(f, chosen, true));
      $("more-fields").open = FIELDS.some((f) => f !== field && Object.keys(f.topics).some((t) => chosen.has(t)));
      $("more-fields").hidden = false;
      $("setup-field").textContent = field.label;
      $("setup-lede").textContent = "Untick what you don't care about. Each day you get only the best reads in the rest.";
    } else {
      for (const f of FIELDS) grid.append(topicGroup(f, chosen, true));
      $("more-fields").hidden = true;
      $("setup-field").textContent = "Every field";
      $("setup-lede").textContent = "Tick the topics you want. Each day you get only the best reads in them.";
    }

    const count = prefs ? prefs.count : DEFAULT_AMOUNT;
    document.querySelectorAll('input[name="count"]').forEach((i) => { i.checked = Number(i.value) === count; });
    $("setup-error").hidden = true;
    $("setup-cancel").hidden = !prefs;
    $("setup-save").textContent = prefs ? "Save topics" : "Show my reads";
    document.title = `Pick your topics: ${SITE_NAME}`;
    show("setup");
  }

  function saveSetup(event) {
    event.preventDefault();
    const topics = [...document.querySelectorAll('input[name="topic"]:checked')].map((i) => i.value);
    if (!topics.length) {
      // The error sits right above the first box, which gets focus, so both are in view.
      $("setup-error").hidden = false;
      document.querySelector('input[name="topic"]').focus();
      $("setup-error").scrollIntoView({ block: "nearest" });
      return;
    }
    const count = Number(document.querySelector('input[name="count"]:checked')?.value) || DEFAULT_AMOUNT;
    prefs = { field: draftField || FIELD_OF[topics[0]], topics, count };
    store.set(PREFS_KEY, prefs);
    if (PAGE_FIELD && prefs.field !== PAGE_FIELD) {
      window.location.assign(fieldUrl(prefs.field));  // another field lives at its own address
      return;
    }
    extra = 0;
    showAll = false;
    data = null;  // the topics may span other fields' files
    moveFocus = true;
    route();
  }

  // ---------- today ----------

  function pool() {
    const chosen = new Set(prefs.topics);
    return data.picks
      .filter((p) => showAll || p.topics.some((t) => chosen.has(t)))
      .sort((a, b) => b.score - a.score);
  }

  // One classic a day for readers of 3 or 5, from their topics. It rotates daily among them.
  function classicForToday() {
    if (prefs.count < 3 || showAll) return null;
    const mine = data.classics.filter((c) => c.topics.some((t) => prefs.topics.includes(t)));
    if (!mine.length) return null;
    const day = Math.floor(Date.parse(`${data.date}T00:00:00Z`) / 86400000) || 0;
    return mine[day % mine.length];
  }

  // A list's date ("2026-12-02") as that calendar day in the reader's time zone, so it never
  // shows as the day before or after.
  function dateOf(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso));
    return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), 12) : null;
  }

  function formatDate(iso) {
    const d = dateOf(iso);
    return d ? d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" }) : "";
  }

  // The reader's own date, "Thursday, November 26": the newest list is today's list wherever
  // they are. The day and month never split across lines.
  function paintDate() {
    const d = new Date();
    const dayMonth = d.toLocaleDateString(undefined, { day: "numeric", month: "long" }).replace(/ /g, "\u00a0");
    $("today-date").textContent = `${d.toLocaleDateString(undefined, { weekday: "long" })}, ${dayMonth}`;
  }

  function untilNext() {
    const t = Date.parse(data.next_refresh_at);
    if (Number.isNaN(t)) return "";
    const ms = t - Date.now();
    if (ms <= 60000) return "Next pull any minute now.";
    const h = Math.floor(ms / 3600000);
    const m = Math.floor((ms % 3600000) / 60000);
    return `Next pull in ${h ? `${h}h ${m}m` : `${m}m`}.`;
  }

  function isLate() {
    const t = Date.parse(data.next_refresh_at);
    return !Number.isNaN(t) && Date.now() > t + LATE_AFTER_MS;
  }

  function topicLabel(p) {
    const mine = showAll ? p.topics[0] : p.topics.find((t) => prefs.topics.includes(t));
    return TOPICS[mine] || "";
  }

  function lengthLabel(p) {
    if (p.kind === "repo") return "Repo";
    if (p.kind === "video") return p.minutes ? `${p.minutes} min watch` : "Video";
    return p.minutes ? `${p.minutes} min read` : "";
  }

  function newTabLink(text, href, className) {
    const a = el("a", className || "", text);
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  }

  function readItem(p, isClassic) {
    const li = el("li", isClassic ? "read classic" : "read");
    li.dataset.id = p.id;
    const done = isRead(p.id);
    li.classList.toggle("is-read", done);

    if (isClassic) {
      const label = el("p", "classic-label");
      label.append(el("span", "", Number.isInteger(p.year) ? `Classic from ${p.year}` : "Classic"));
      li.append(label);
    }

    const tick = el("button", "tick");
    tick.type = "button";
    tick.setAttribute("aria-pressed", String(done));
    tick.setAttribute("aria-label", `Read: ${p.title}`);  // the state is in aria-pressed
    tick.title = done ? "Mark as unread" : "Mark as read";

    const body = el("div", "body");
    const h2 = el("h2");
    h2.append(newTabLink(p.title, safeUrl(p.url)));
    body.append(h2);

    // Why it is here, as plain facts. Without votes or editors, the post's own summary.
    if (p.signals.length) {
      const text = p.signals.join(", ");
      body.append(el("p", "signals", text[0].toUpperCase() + text.slice(1)));
    } else if (p.excerpt) {
      body.append(el("p", "excerpt", p.excerpt));
    }

    const meta = el("p", "meta");
    if (p.domain) meta.append(el("span", "", p.domain));
    const length = lengthLabel(p);
    if (length) meta.append(el("span", "", length));
    if (["discussion", "release", "paper", "newsletter"].includes(p.kind)) {
      meta.append(el("span", "", p.kind[0].toUpperCase() + p.kind.slice(1)));
    }
    const label = topicLabel(p);
    if (label) meta.append(el("span", "", label));
    const discussion = p.discussion && safeUrl(p.discussion);
    if (discussion) meta.append(newTabLink("Discussion", discussion));
    body.append(meta);

    li.append(tick, body);
    return li;
  }

  function renderToday() {
    const all = pool();
    const classic = classicForToday();
    const visible = all.slice(0, prefs.count - (classic ? 1 : 0) + extra);

    paintDate();

    const notice = $("notice");
    if (isLate()) {
      notice.textContent = `This is the list from ${formatDate(data.date)}. Today's list is running late and should be here soon.`;
      notice.hidden = false;
    } else if (showAll) {
      notice.textContent = "Showing today's best from every field. Your topics are unchanged.";
      notice.hidden = false;
    } else {
      notice.hidden = true;
    }

    const list = $("reads");
    list.textContent = "";
    for (const p of visible) list.append(readItem(p, false));
    if (classic && visible.length) list.append(readItem(classic, true));
    list.hidden = !visible.length;
    $("empty").hidden = visible.length > 0;
    $("after").hidden = !visible.length;

    const remaining = all.length - visible.length;
    const more = $("more");
    more.hidden = remaining <= 0;
    more.textContent = `Show ${Math.min(prefs.count, remaining)} more`;

    // The build lands a few minutes either side of the hour: "around 6:00 AM", not "05:47 AM".
    const refresh = Date.parse(data.next_refresh_at);
    const hour = new Date(refresh + 30 * 60000);
    hour.setMinutes(0, 0, 0);
    const time = Number.isNaN(refresh) ? "" : hour.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }).replace(/ /g, "\u00a0");
    const field = fieldById(prefs.field);
    $("today-for").hidden = !field || showAll;
    $("today-for").textContent = !field ? ""
      : firstVisit() ? `A few good reads for ${field.audience}, new every morning. Tick one when you've read it.`
      : `For ${field.audience}`;
    const feed = $("foot-feed");
    feed.hidden = !field;
    if (field) {
      feed.textContent = `Follow the reads for ${field.audience} in any feed reader: `;
      feed.append(newTabLink("RSS feed", new URL(`${field.id}/feed.xml`, ROOT).href));
      feed.append(document.createTextNode("."));
    }
    // "Ranked by people" only when it is true of the reads on screen.
    const sources = data.source_count || "hundreds of";
    const voted = visible.some((p) => p.signals.length);
    $("foot-sources").textContent = (voted
      ? `Ranked by people, not AI: votes on Hacker News, Lobsters, Tildes, GitHub and Mastodon, picks from newsletter editors, and ${sources} sources in all.`
      : `Picked from ${sources} blogs, journals and magazines, without AI.`)
      + (time ? ` A new list arrives every day around ${time}.` : "");

    // Tabs and bookmarks keep the field: "3 reads for designers: Daily Pull".
    const shown = list.children.length;
    const reads = `${shown} ${shown === 1 ? "read" : "reads"}`;
    document.title = !shown && field ? `${SITE_NAME} for ${field.audience}`
      : field && !showAll ? `${reads} for ${field.audience}: ${SITE_NAME}`
      : `${reads} today: ${SITE_NAME}`;
    show("today");
    updateDone();
  }

  function updateDone() {
    const items = [...document.querySelectorAll("#reads .read")];
    const allRead = items.length > 0 && items.every((li) => li.classList.contains("is-read"));
    const done = $("done");
    done.hidden = !allRead;
    done.textContent = `All read. ${untilNext()}`;
  }

  function toggleItem(li, value) {
    const id = li.dataset.id;
    const next = value === undefined ? !isRead(id) : value;
    setRead(id, next);
    // Someone reading a shared field page gets it back next time, from the home page or an
    // installed app too. Saved topics from another field are never replaced.
    if (next && PAGE_FIELD && !store.get(PREFS_KEY, null)) store.set(PREFS_KEY, prefs);
    li.classList.toggle("is-read", next);
    const tick = li.querySelector(".tick");
    tick.setAttribute("aria-pressed", String(next));
    tick.title = next ? "Mark as unread" : "Mark as read";
    updateDone();
  }

  // ---------- remind me every day ----------

  // An iCalendar file (RFC 5545) made in the browser: one event that repeats every day at the
  // reader's chosen time and links to their page. The time is "floating" (no time zone), so it
  // stays at 08:00 wherever the reader is. Nothing is sent anywhere.
  const pad = (n) => String(n).padStart(2, "0");
  const icsText = (s) => s.replace(/[\\;,]/g, (c) => `\\${c}`).replace(/\r?\n/g, "\\n");
  const utf8 = new TextEncoder();

  // Content lines stop at 75 octets and go on after CRLF and a space. Characters are never split.
  function fold(line) {
    const parts = [];
    let part = "";
    let size = 0;
    for (const ch of line) {
      const n = utf8.encode(ch).length;
      if (size + n > (parts.length ? 74 : 75)) {
        parts.push(part);
        part = "";
        size = 0;
      }
      part += ch;
      size += n;
    }
    parts.push(part);
    return parts.join("\r\n ");
  }

  function randomId() {
    if (crypto.randomUUID) return crypto.randomUUID();
    return [...crypto.getRandomValues(new Uint8Array(16))].map((b) => pad(b.toString(16))).join("");
  }

  function reminderFile(time, now = new Date()) {
    const [hour, minute] = time.split(":");
    const field = fieldById(prefs.field);
    const url = fieldUrl(prefs.field);
    const what = `A few good reads${field ? ` for ${field.audience}` : ""}, new every morning: ${url}`;
    const day = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}`;
    const stamp = now.toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");
    const lines = [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      `PRODID:-//${SITE_NAME}//Daily reminder//EN`,
      "CALSCALE:GREGORIAN",
      "METHOD:PUBLISH",
      "BEGIN:VEVENT",
      `UID:${randomId()}`,
      `DTSTAMP:${stamp}`,
      `DTSTART:${day}T${hour}${minute}00`,
      "DURATION:PT15M",
      "RRULE:FREQ=DAILY",
      `SUMMARY:${icsText(`${SITE_NAME}: today's reads`)}`,
      `DESCRIPTION:${icsText(what)}`,
      `URL:${url}`,
      "BEGIN:VALARM",
      "ACTION:DISPLAY",
      `DESCRIPTION:${icsText(`${SITE_NAME}: today's reads`)}`,
      "TRIGGER:PT0S",
      "END:VALARM",
      "END:VEVENT",
      "END:VCALENDAR",
    ];
    return lines.map(fold).join("\r\n") + "\r\n";
  }

  function downloadReminder() {
    const picked = $("remind-time").value;
    const time = /^\d{2}:\d{2}/.test(picked) ? picked.slice(0, 5) : "08:00";
    const link = el("a");
    link.href = URL.createObjectURL(new Blob([reminderFile(time)], { type: "text/calendar;charset=utf-8" }));
    link.download = `${SITE_NAME.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-reminder.ics`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    $("remind-done").hidden = false;
  }

  // ---------- theme ----------

  const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
  const currentTheme = () => document.documentElement.dataset.theme || (darkQuery.matches ? "dark" : "light");

  function paintThemeToggle() {
    const next = currentTheme() === "dark" ? "light" : "dark";
    const button = $("theme-toggle");
    button.textContent = next === "dark" ? "Dark" : "Light";
    button.setAttribute("aria-label", `Switch to the ${next} theme`);
    // The browser bar (and an installed app's title bar) follows a theme the reader picked,
    // not only the system one.
    if (document.documentElement.dataset.theme) {
      const bg = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
      document.querySelectorAll('meta[name="theme-color"]').forEach((m) => { m.content = bg; });
    }
  }

  function setTheme(theme) {
    document.documentElement.dataset.theme = theme;
    store.set(THEME_KEY, theme);
    paintThemeToggle();
  }

  // ---------- routing and events ----------

  // The address bar names what you see: a reader of one field gets that field's own page address
  // (/design/), with no "#" anywhere. "Something else" stays on the home page.
  function syncAddress() {
    if (PAGE_FIELD || !prefs || !fieldById(prefs.field)) return;
    // Relative links in <head> (icon, feed) would re-resolve against the new address.
    document.querySelectorAll("link[href]").forEach((l) => l.setAttribute("href", l.href));
    try {
      window.history.replaceState(null, "", fieldUrl(prefs.field));
    } catch {
      /* some embedded views refuse it: the home page still works */
    }
  }

  function route() {
    if (!prefs) {
      openFields();
      return;
    }
    syncAddress();
    if (!data) load();
    else renderToday();
  }

  function bind() {
    document.querySelector(".mark").href = ROOT.href;
    document.querySelector(".skip").addEventListener("click", (event) => {
      event.preventDefault();
      $("main").focus();
    });
    $("setup-form").addEventListener("submit", saveSetup);
    $("theme-toggle").addEventListener("click", () => setTheme(currentTheme() === "dark" ? "light" : "dark"));
    darkQuery.addEventListener("change", paintThemeToggle);
    $("setup-form").addEventListener("change", () => { $("setup-error").hidden = true; });
    $("setup-cancel").addEventListener("click", andFocus(route));
    $("field-cancel").addEventListener("click", andFocus(route));
    $("change-field").addEventListener("click", andFocus(openFields));
    $("field-list").addEventListener("click", (event) => {
      const pick = event.target.closest(".field-pick");
      if (!pick) return;
      // A new tab or window: the browser opens the field's page.
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      moveFocus = true;
      const id = pick.dataset.field;
      // "Something else" has no default topics, so it asks for them.
      if (id === EVERYTHING) openSetup(EVERYTHING, !prefs || prefs.field !== EVERYTHING);
      else pickField(id);
    });
    $("edit-topics").addEventListener("click", andFocus(() => openSetup(prefs.field, false)));
    $("empty-edit").addEventListener("click", andFocus(() => openSetup(prefs.field, false)));
    $("empty-all").addEventListener("click", andFocus(() => {
      showAll = true;
      if (data && data.full) renderToday();
      else load();
    }));
    $("retry").addEventListener("click", andFocus(load));
    $("remind-get").addEventListener("click", downloadReminder);
    $("more").addEventListener("click", () => {
      const before = document.querySelectorAll("#reads .read").length;
      extra += prefs.count;
      renderToday();
      document.querySelectorAll("#reads .read h2 a")[before]?.focus();
    });

    $("reads").addEventListener("click", (event) => {
      const li = event.target.closest(".read");
      if (!li) return;
      if (event.target.closest(".tick")) toggleItem(li);
      else if (event.target.closest("h2 a")) toggleItem(li, true);
    });
    $("reads").addEventListener("auxclick", (event) => {
      const li = event.target.closest(".read");
      if (li && event.button === 1 && event.target.closest("h2 a")) toggleItem(li, true);
    });

    document.addEventListener("keydown", (event) => {
      if (event.metaKey || event.ctrlKey || event.altKey || $("view-today").hidden) return;
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) return;
      const links = [...document.querySelectorAll("#reads .read h2 a")];
      if (!links.length) return;
      const at = links.indexOf(document.activeElement);
      if (event.key === "j") {
        event.preventDefault();
        links[Math.min(at + 1, links.length - 1)].focus();
      } else if (event.key === "k") {
        event.preventDefault();
        links[Math.max(at - 1, 0)].focus();
      } else if (event.key === "o" && at >= 0) {
        event.preventDefault();
        links[at].click();
      } else if (event.key === "x" && at >= 0) {
        event.preventDefault();
        toggleItem(links[at].closest(".read"));
      }
    });

    // A tab left open overnight picks up the new list when you come back to it.
    document.addEventListener("visibilitychange", async () => {
      if (document.visibilityState !== "visible" || !data || !prefs) return;
      paintDate();  // past midnight, the heading moves on
      if (Date.now() < Date.parse(data.next_refresh_at)) {
        updateDone();
        return;
      }
      try {
        const fresh = await fetchData();
        if (fresh.generated_at !== data.generated_at) {
          data = fresh;
          extra = 0;
          showAll = false;
          if (!$("view-today").hidden) renderToday();
        } else if (isLate() && $("notice").hidden && !$("view-today").hidden) {
          renderToday();  // still no new list: say it is late
        }
      } catch {
        /* keep showing what we have */
      }
    });

    // Another tab changed topics or read state.
    window.addEventListener("storage", (event) => {
      if (event.key === PREFS_KEY) {
        prefs = pagePrefs(loadPrefs());
        data = null;
      }
      if (event.key === READ_KEY) readMap = loadRead();
      if (event.key === THEME_KEY) {
        const theme = store.get(THEME_KEY, null);
        if (theme === "dark" || theme === "light") document.documentElement.dataset.theme = theme;
        paintThemeToggle();
      }
      if ((event.key === PREFS_KEY || event.key === READ_KEY) && !$("view-today").hidden) route();
    });
  }

  buildFields();
  buildAmount();
  paintThemeToggle();
  bind();
  route();
})();
