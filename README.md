# فرصة · Forsa Jobs

An Arabic-first job aggregation platform: a Python collector pulls real jobs from five public
job APIs, normalizes and enriches them, and a static dashboard serves them with search, filters,
saved searches and Telegram alerts.

**Live demo:** https://22joeuni.github.io/forsa-jobs/
**Architecture page:** https://22joeuni.github.io/forsa-jobs/architecture.html
**Telegram alert demo:** https://22joeuni.github.io/forsa-jobs/alerts.html

---

## What is real in this demo

| Piece | Status |
| --- | --- |
| Job dataset (1,049 jobs, 5 sources, real posting dates) | **Real** — collected from public APIs |
| `collector/collect.py` | **Real** — runs and writes `data/jobs.json` + `data/meta.json` |
| Dashboard search / filters / job detail / saved searches | **Real** — runs on the collected data |
| "Closest to my profile" ranking | **Real** — TF-IDF similarity computed in the browser |
| Telegram message payload (`data/telegram-sample.json`) | **Real** — built from a real job row |
| `n8n/*.workflow.json` | **Real workflow definitions**, importable into n8n |
| `supabase/schema.sql` | **Real schema**, ready to run in Supabase |
| Supabase / VPS / live scheduling | **Production shape** — the demo runs on static files |
| Payments on the plans page | **Mock** — UI only, no gateway |

---

## Sources

All five endpoints are free and public. Each job keeps its source name and original URL.

- [RemoteOK](https://remoteok.com/api) — remote jobs, worldwide
- [Arbeitnow](https://www.arbeitnow.com/api/job-board-api) — European job board, paginated
- [Remotive](https://remotive.com/api/remote-jobs) — remote jobs
- [Jobicy](https://jobicy.com/api/v2/remote-jobs) — remote jobs
- [Himalayas](https://himalayas.app/jobs/api) — remote jobs

RemoteOK's API terms ask for attribution and a follow link — the dashboard footer and every
job card credit the source.

---

## Pipeline

```
public APIs ──► collector/collect.py ──► data/jobs.json ──► dashboard (GitHub Pages)
                      │                        │
                      │                        └──► telegram/alert.py ──► Bot API
                      ▼
             n8n (every 6h) ──► Supabase (upsert) ──► n8n alert workflow ──► Telegram
```

1. **Collect** — one request per source, retries, per-source timing.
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
├── collector/collect.py    # the collector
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
posting. RemoteOK, Arbeitnow, Remotive, Jobicy and Himalayas are credited in the UI.
