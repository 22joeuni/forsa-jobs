# فرصة · Forsa Jobs

An Arabic-first job aggregation platform: a Python collector pulls real jobs from three public
job APIs, normalizes and enriches them, and a static dashboard serves them with search, filters,
saved searches and a Telegram alert pipeline.

**This is a demo.** The job data is real and was collected by hand; the schedule, subscriptions and
Telegram alerts are production shape and are not running here.

**Live demo:** https://22joeuni.github.io/forsa-jobs/
**Architecture page:** https://22joeuni.github.io/forsa-jobs/architecture.html
**Telegram alert demo:** https://22joeuni.github.io/forsa-jobs/alerts.html

---

## What is real in this demo

| Piece | Status |
| --- | --- |
| Job dataset (1,015 jobs, 3 sources, real posting dates) | **Real** — collected from public APIs |
| `collector/collect.py` | **Real** — runs and writes `data/jobs.json` + `data/meta.json` |
| Dashboard search / filters / job detail / saved searches | **Real** — runs on the collected data |
| "Closest to my profile" ranking | **Real** — TF-IDF similarity computed in the browser |
| Telegram message payload (`data/telegram-sample.json`) | **Real** — built from a real job row |
| `n8n/*.workflow.json` | **Real workflow definitions**, importable into n8n |
| `supabase/schema.sql` | **Real schema**, ready to run in Supabase |
| Supabase / VPS / live scheduling | **Production shape** — the demo runs on static files |
| Payments on the plans page | **Mock** — UI only, no gateway |

---

## Sources, and why only three

Every job keeps its provider name and the original listing URL, and each card links to that
listing (a follow link, no `nofollow`), with the provider named as the source.

| Source | Terms (checked 2026-12-19) | Status |
| --- | --- | --- |
| [RemoteOK](https://remoteok.com/api) | Link back to the RemoteOK job URL with a follow link and mention RemoteOK as the source; no logo use | **Used** |
| [Arbeitnow](https://www.arbeitnow.com/api/job-board-api) | Free public API, link back to the site, no abuse; commercial use needs a paid plan | **Used** |
| [Jobicy](https://jobicy.com/api/v2/remote-jobs) | Credit Jobicy with a direct link; every apply button goes to the original job URL | **Used** |
| [Remotive](https://remotive.com/api-documentation) | Do not submit its jobs to third-party websites; displaying them to collect signups is a breach of its terms | **Not used** |
| [Himalayas](https://himalayas.app/api) | May be shown on your own site, but must not be passed to other boards or aggregators, including through feeds | **Not used** |

Remotive and Himalayas are excluded on purpose, not by accident: this demo is a third-party site
with signup UI, and it publishes its dataset in a public repo, which is the "feed" their terms rule
out. Both can come back behind a paid API agreement and a private backend.

---

## Pipeline

```
public APIs ──► collector/collect.py ──► data/jobs.json ──► dashboard (GitHub Pages)
                      │                        │
                      │                        └──► telegram/alert.py ──► Bot API
                      ▼
             n8n (every 6h) ──► Supabase (upsert) ──► n8n alert workflow ──► Telegram
```

1. **Collect** — one request per source, retries, per-source timing (RemoteOK, Arbeitnow, Jobicy).
2. **Normalize** — single schema: title, company, country, category (Arabic label), seniority,
   employment type, skills, salary, posted date, original URL, source.
3. **Enrich** — category, seniority and skill extraction. In production this is an n8n AI node
   calling an LLM; the committed dataset uses the deterministic fallback in the collector
   (`collector/enrich_ai.py` shows the optional LLM pass).
4. **Dedupe** — key `(slug(title), slug(company))`, keeping the first posting and filling gaps.
5. **Store** — `jobs.id` is the primary key, so re-runs upsert instead of duplicating.
6. **Serve** — static dashboard reads `data/jobs.json`; filters and ranking run client-side.
7. **Alert** — n8n matches new jobs against `saved_searches`, sends one Telegram message per new
   match, and records it in `alerts_sent` (unique on `search_id, job_id`) so nothing double-sends.

---

## Run it locally

```bash
git clone https://github.com/22joeuni/forsa-jobs
cd forsa-jobs

# refresh the dataset (stdlib only, ~10s)
python3 collector/collect.py --offline-ok

# serve the dashboard
python3 -m http.server 8080
# open http://localhost:8080
```

Build a Telegram payload:

```bash
python3 telegram/alert.py                 # writes data/telegram-sample.json
TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... python3 telegram/alert.py --send
```

---

## Repo layout

```
.
├── index.html              # dashboard: search, filters, cards, drawer, saved searches
├── plans.html              # subscription plans and comparison
├── architecture.html       # pipeline, honest real-vs-production table, code snippets
├── alerts.html             # Telegram alert preview + real payload
├── assets/styles.css       # design system (RTL, dark, animated)
├── assets/app.js           # filtering, TF-IDF ranking, drawer, localStorage
├── data/jobs.json          # the collected dataset
├── data/meta.json          # run metadata: per-source counts, countries, categories
├── data/telegram-sample.json
├── collector/collect.py    # the collector (3 sources, terms documented in the docstring)
├── collector/enrich_ai.py  # optional LLM enrichment pass
├── n8n/                    # importable n8n workflows (collector + alerts)
├── supabase/schema.sql     # tables, indexes, RLS, views, trigger
└── telegram/alert.py       # payload builder / sender
```

---

## Design notes

- Arabic-first RTL UI with English job data, which is how the target clients read job boards.
- No framework, no build step: the dashboard is plain HTML/CSS/JS so it deploys to GitHub Pages
  with a `git push`.
- Filters are mirrored in the URL (`?q=python&country=Germany`), so any view is shareable and
  every screenshot state is reproducible.
- Saved searches and saved jobs live in `localStorage` in the demo; the same shape is stored in
  `saved_searches` when Supabase is connected.

---

## License / attribution

Demo code: MIT. Job data belongs to its original publishers — every row links back to the source
posting, and RemoteOK, Arbeitnow and Jobicy are credited on each card.
