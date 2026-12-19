#!/usr/bin/env python3
"""
Forsa Jobs collector
====================

Pulls public job feeds from five free, public APIs, normalizes every posting
into one schema, de-duplicates, enriches with a light classifier and writes:

    data/jobs.json   the normalized dataset used by the dashboard
    data/meta.json   run metadata (per-source counts, timings, categories)

Sources
-------
    RemoteOK    https://remoteok.com/api
    Arbeitnow   https://www.arbeitnow.com/api/job-board-api?page=N
    Remotive    https://remotive.com/api/remote-jobs
    Jobicy      https://jobicy.com/api/v2/remote-jobs
    Himalayas   https://himalayas.app/jobs/api

All five are public endpoints published for this purpose. Each source is
credited in the dashboard footer and on every job card, as RemoteOK's API
terms require.

Usage
-----
    python3 collector/collect.py                 # fetch everything, write data/
    python3 collector/collect.py --offline-ok    # keep going if a source fails
    python3 collector/collect.py --max 600       # cap the dataset size

Stdlib only: no pip install needed on the collector box.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import unescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
UA = {
    "User-Agent": "ForsaJobsCollector/1.0 (+https://github.com/22joeuni/forsa-jobs)",
    "Accept": "application/json",
}

# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

def get_json(url, retries=3, timeout=35):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", "replace")
            return json.loads(raw)
        except Exception as exc:  # noqa: BLE001 - we report and retry
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


# --------------------------------------------------------------------------
# Text helpers
# --------------------------------------------------------------------------

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.I | re.S)


def strip_html(value, limit=1400):
    if not value:
        return ""
    text = SCRIPT_RE.sub(" ", str(value))
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", text, flags=re.I)
    text = TAG_RE.sub(" ", text)
    text = unescape(text)
    text = WS_RE.sub(" ", text).replace(" \n", "\n").strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "…"
    return text


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")


def to_iso(value):
    """Best-effort ISO-8601 (UTC) from epoch ints, ISO strings or date strings."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(int(value), tz=timezone.utc).isoformat()
        text = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------------
# Enrichment: category, seniority, skills, country
# --------------------------------------------------------------------------

CATEGORIES = {
    "engineering": "هندسة برمجيات",
    "data": "بيانات وذكاء اصطناعي",
    "design": "تصميم",
    "product": "منتجات",
    "marketing": "تسويق",
    "sales": "مبيعات",
    "support": "دعم عملاء",
    "finance": "مالية ومحاسبة",
    "writing": "محتوى وكتابة",
    "ops": "عمليات وإدارة",
    "other": "أخرى",
}

CATEGORY_KEYWORDS = {
    "engineering": [
        "engineer", "developer", "software", "backend", "frontend", "full stack", "fullstack",
        "devops", "sre", "platform", "mobile", "android", "ios", "python", "javascript",
        "typescript", "react", "node", "golang", "rust", "java", "php", "laravel", "django",
        "qa", "test engineer", "security engineer", "cloud", "kubernetes", "infrastructure",
        "architect", "programmer", "embedded", "firmware", "wordpress", "shopify",
    ],
    "data": [
        "data", "analyst", "analytics", "machine learning", "ml", "ai", "artificial intelligence",
        "scientist", "nlp", "llm", "bi ", "business intelligence", "etl", "warehouse", "statistic",
    ],
    "design": [
        "design", "designer", "ux", "ui", "figma", "graphic", "brand", "illustrat", "motion",
        "creative", "photoshop", "video editor",
    ],
    "product": ["product manager", "product owner", "product lead", "head of product", "pm "],
    "marketing": [
        "marketing", "growth", "seo", "content marketing", "social media", "performance marketing",
        "email marketing", "brand manager", "affiliate", "ppc", "ads",
    ],
    "sales": [
        "sales", "account executive", "account manager", "business development", "sdr", "bdr",
        "partnership", "revenue", "customer success", "pre-sales",
    ],
    "support": [
        "support", "customer service", "helpdesk", "help desk", "technical support",
        "customer care", "moderator",
    ],
    "finance": [
        "finance", "financial", "accountant", "accounting", "bookkeep", "payroll", "controller",
        "audit", "tax", "treasury", "payment operations", "billing",
    ],
    "writing": [
        "writer", "copywriter", "editor", "translator", "translat", "content writer", "technical writer",
        "proofread", "journalist",
    ],
    "ops": [
        "operations", "recruiter", "recruiting", "hr ", "people ops", "office manager",
        "project manager", "program manager", "logistics", "supply chain", "coordinator",
        "assistant", "administrator", "consultant",
    ],
}

SENIORITY_RULES = [
    ("intern", ["intern", "internship", "praktik", "trainee", "werkstudent", "ausbildung"]),
    ("junior", ["junior", "entry level", "graduate", "einsteiger"]),
    ("lead", ["lead", "principal", "staff engineer", "head of", "head ", "chief", "vp ", "cto", "director"]),
    ("senior", ["senior", "sr.", "sr ", "erfahren", "expert"]),
]

SKILL_VOCAB = [
    "python", "javascript", "typescript", "react", "vue", "angular", "node.js", "next.js",
    "django", "flask", "fastapi", "laravel", "php", "java", "spring", "kotlin", "swift",
    "go", "golang", "rust", "c++", "c#", ".net", "ruby", "rails", "sql", "postgres",
    "postgresql", "mysql", "mongodb", "redis", "supabase", "firebase", "aws", "gcp", "azure",
    "docker", "kubernetes", "terraform", "linux", "git", "ci/cd", "graphql", "rest api",
    "figma", "photoshop", "illustrator", "after effects", "blender", "webflow", "wordpress",
    "shopify", "seo", "google ads", "meta ads", "hubspot", "salesforce", "excel", "tableau",
    "power bi", "looker", "pandas", "numpy", "pytorch", "tensorflow", "scikit-learn", "llm",
    "openai", "langchain", "n8n", "zapier", "make", "airtable", "notion", "jira", "numpy",
    "sap", "quickbooks", "xero", "stripe", "twilio", "telegram", "n8n",
    "excel", "powerpoint", "microsoft office", "agile", "scrum", "kanban",
    "project management", "digital marketing", "email marketing", "copywriting",
    "content marketing", "account management", "customer service", "recruiting",
    "accounting", "bookkeeping", "payroll", "data analysis", "data entry",
    "canva", "adobe", "sap", "salesforce crm", "crm", "api", "rest", "html", "css",
    "tailwind", "bootstrap", "flutter", "react native", "swiftui", "kotlin",
    "jenkins", "github actions", "nginx", "postgres", "sqlite", "bigquery",
    "snowflake", "dbt", "airflow", "kafka", "spark", "hadoop", "r", "matlab",
]

COUNTRY_RULES = [
    ("Worldwide", ["worldwide", "anywhere", "global", "fully remote", "remote", "international"]),
    ("United States", ["usa", "u.s.", "united states", " us,", "us only", "america", "new york",
                       "san francisco", "seattle", "austin", "boston", "chicago", "los angeles",
                       "denver", "atlanta", "miami", "dallas", "remote (us)", "california", "texas"]),
    ("Germany", ["germany", "deutschland", "berlin", "munich", "münchen", "hamburg", "köln", "cologne",
                 "frankfurt", "stuttgart", "düsseldorf", "dusseldorf", "leipzig", "dresden", "bremen",
                 "hannover", "hanover", "nürnberg", "nuremberg", "essen", "dortmund", "bonn",
                 "karlsruhe", "mannheim", "augsburg", "wiesbaden", "münster", "aachen", "freiburg",
                 "kiel", "mainz", "potsdam", "erfurt", "rostock", "kassel", "heidelberg", "darmstadt",
                 "regensburg", "würzburg", "ingolstadt", "ulm", "jena", "magdeburg", "chemnitz",
                 "halle", "bielefeld", "bochum", "wuppertal", "duisburg", "gelsenkirchen", "krefeld",
                 "mönchengladbach", "oberhausen", "lübeck", "erlangen", "fürth", "trier", "koblenz",
                 "siegen", "paderborn", "reutlingen", "heilbronn", "pforzheim", "offenbach",
                 "bergisch", "neuss", "recklinghausen", "bottrop", "bremerhaven", "rüsselsheim",
                 "marburg", "göttingen", "braunschweig", "oldenburg", "osnabrück", "leverkusen",
                 "mülheim", "hagen", "hamm", "ludwigshafen", "cottbus", "gütersloh", "aschaffenburg"]),
    ("United Kingdom", ["uk", "united kingdom", "london", "manchester", "birmingham", "leeds", "edinburgh"]),
    ("Canada", ["canada", "toronto", "vancouver", "montreal", "ottawa", "calgary"]),
    ("Egypt", ["egypt", "cairo", "alexandria", "giza"]),
    ("United Arab Emirates", ["uae", "dubai", "abu dhabi", "united arab emirates"]),
    ("Saudi Arabia", ["saudi", "riyadh", "jeddah", "dammam"]),
    ("Qatar", ["qatar", "doha"]),
    ("Kuwait", ["kuwait"]),
    ("Jordan", ["jordan", "amman"]),
    ("Morocco", ["morocco", "casablanca", "rabat"]),
    ("Tunisia", ["tunisia", "tunis"]),
    ("Algeria", ["algeria", "algiers"]),
    ("India", ["india", "bangalore", "bengaluru", "hyderabad", "pune", "mumbai", "delhi"]),
    ("Pakistan", ["pakistan", "lahore", "karachi", "islamabad"]),
    ("Philippines", ["philippines", "manila", "cebu"]),
    ("France", ["france", "paris", "lyon", "marseille", "toulouse"]),
    ("Netherlands", ["netherlands", "amsterdam", "rotterdam", "utrecht", "hague"]),
    ("Spain", ["spain", "madrid", "barcelona", "valencia"]),
    ("Portugal", ["portugal", "lisbon", "porto"]),
    ("Poland", ["poland", "warsaw", "krakow", "kraków", "wroclaw", "gdańsk", "gdansk"]),
    ("Czechia", ["czech", "prague", "brno"]),
    ("Romania", ["romania", "bucharest", "cluj"]),
    ("Hungary", ["hungary", "budapest"]),
    ("Ukraine", ["ukraine", "kyiv", "lviv"]),
    ("Greece", ["greece", "athens"]),
    ("Italy", ["italy", "rome", "milan", "torino"]),
    ("Belgium", ["belgium", "brussels"]),
    ("Switzerland", ["switzerland", "zurich", "zürich", "geneva", "basel"]),
    ("Austria", ["austria", "vienna", "wien", "graz", "linz"]),
    ("Sweden", ["sweden", "stockholm", "gothenburg"]),
    ("Denmark", ["denmark", "copenhagen"]),
    ("Norway", ["norway", "oslo"]),
    ("Finland", ["finland", "helsinki"]),
    ("Ireland", ["ireland", "dublin"]),
    ("Israel", ["israel", "tel aviv"]),
    ("Turkey", ["turkey", "istanbul", "ankara"]),
    ("Australia", ["australia", "sydney", "melbourne", "brisbane"]),
    ("New Zealand", ["new zealand", "auckland"]),
    ("Singapore", ["singapore"]),
    ("Japan", ["japan", "tokyo"]),
    ("South Korea", ["korea", "seoul"]),
    ("Brazil", ["brazil", "sao paulo", "são paulo"]),
    ("Argentina", ["argentina", "buenos aires"]),
    ("Mexico", ["mexico", "guadalajara"]),
    ("Colombia", ["colombia", "bogota", "bogotá"]),
    ("Chile", ["chile", "santiago"]),
    ("South Africa", ["south africa", "cape town", "johannesburg"]),
    ("Nigeria", ["nigeria", "lagos"]),
    ("Kenya", ["kenya", "nairobi"]),
]


def guess_country(*values, default="Other"):
    blob = " " + " ".join(str(v or "") for v in values).lower() + " "
    for country, needles in COUNTRY_RULES:
        for needle in needles:
            if needle in blob:
                return country
    return default


def guess_category(text):
    low = " " + text.lower() + " "
    best, best_hits = "other", 0
    for cat, words in CATEGORY_KEYWORDS.items():
        hits = sum(1 for w in words if w in low)
        if hits > best_hits:
            best, best_hits = cat, hits
    return best


def guess_seniority(text):
    low = " " + text.lower() + " "
    for level, words in SENIORITY_RULES:
        if any(w in low for w in words):
            return level
    return "mid"


def normalize_seniority(value, title=""):
    """Force source-specific level strings into the five levels the UI filters on."""
    low = str(value or "").lower()
    if not low.strip():
        return guess_seniority(title)
    if "intern" in low or "trainee" in low:
        return "intern"
    if "junior" in low or "entry" in low or "associate" in low:
        return "junior"
    if any(w in low for w in ("director", "head of", "lead", "principal", "chief", "vp", "executive", "c-level", "manager")):
        return "lead"
    if "senior" in low or "experienced" in low:
        return "senior"
    return "mid"


_SKILL_PATTERNS = [
    (skill, re.compile(r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"))
    for skill in SKILL_VOCAB
]


def extract_skills(text, limit=6):
    low = " " + str(text or "").lower() + " "
    found = []
    for skill, pattern in _SKILL_PATTERNS:
        if skill not in found and pattern.search(low):
            found.append(skill)
    return found[:limit]


def norm_employment(*values):
    blob = " ".join(str(v or "") for v in values).lower()
    if "intern" in blob or "praktik" in blob or "trainee" in blob:
        return "internship"
    if "part" in blob and "time" in blob:
        return "part-time"
    if "freelanc" in blob or "freiberufl" in blob:
        return "freelance"
    if "contract" in blob or "befristet" in blob:
        return "contract"
    return "full-time"


# --------------------------------------------------------------------------
# Per-source collectors -> normalized dicts
# --------------------------------------------------------------------------

def job_record(**kw):
    """Build one normalized record with derived fields."""
    blob = " ".join(str(kw.get(k) or "") for k in ("title", "tags", "description", "category_raw"))
    cat = kw.get("category") or guess_category(blob)
    return {
        "id": kw["id"],
        "source": kw["source"],
        "source_key": kw["source_key"],
        "title": kw["title"].strip(),
        "company": (kw.get("company") or "—").strip(),
        "company_logo": kw.get("company_logo") or "",
        "location": kw.get("location") or "",
        "country": kw.get("country") or "Other",
        "remote": kw.get("remote", "remote"),
        "category": cat,
        "category_ar": CATEGORIES.get(cat, CATEGORIES["other"]),
        "seniority": normalize_seniority(kw.get("seniority"), kw.get("title") or ""),
        "employment_type": kw.get("employment_type") or "full-time",
        "skills": kw.get("skills") or extract_skills(blob),
        "salary": kw.get("salary") or "",
        "posted_at": kw.get("posted_at"),
        "url": kw.get("url") or "",
        "description": kw.get("description") or "",
    }


def fetch_remoteok():
    payload = get_json("https://remoteok.com/api")
    out = []
    for item in payload:
        if not isinstance(item, dict) or not item.get("position"):
            continue  # first element is the legal notice
        tags = " ".join(item.get("tags") or [])
        title = item["position"]
        desc = strip_html(item.get("description"), 1400)
        out.append(job_record(
            id=f"remoteok-{item.get('id') or slug(title)}",
            source="RemoteOK",
            source_key="remoteok",
            title=title,
            company=item.get("company"),
            company_logo=item.get("company_logo") or "",
            location=item.get("location") or "Worldwide",
            country=guess_country(item.get("location"), "worldwide"),
            remote="remote",
            category=guess_category(f"{title} {tags}"),
            seniority=guess_seniority(f"{title} {tags}"),
            employment_type=norm_employment(item.get("position"), tags),
            skills=extract_skills(f"{title} {tags} {desc}"),
            salary=_salary(item),
            posted_at=to_iso(item.get("date") or item.get("epoch")),
            url=item.get("url") or item.get("apply_url") or "",
            description=desc,
        ))
    return out


def _salary(item):
    lo, hi = item.get("salary_min"), item.get("salary_max")
    if lo and hi and float(lo) > 0:
        return f"${int(float(lo))/1000:.0f}k - ${int(float(hi))/1000:.0f}k"
    return ""


def fetch_arbeitnow(pages=3):
    out = []
    for page in range(1, pages + 1):
        payload = get_json(f"https://www.arbeitnow.com/api/job-board-api?page={page}")
        rows = payload.get("data") or []
        if not rows:
            break
        for item in rows:
            title = item.get("title") or ""
            tags = " ".join(item.get("tags") or [])
            job_types = " ".join(item.get("job_types") or [])
            desc = strip_html(item.get("description"), 1400)
            location = item.get("location") or ""
            out.append(job_record(
                id=f"arbeitnow-{item.get('slug') or slug(title)}",
                source="Arbeitnow",
                source_key="arbeitnow",
                title=title,
                company=item.get("company_name"),
                location=location or ("Remote" if item.get("remote") else "Germany"),
                country=guess_country(location, default="Germany"),
                remote="remote" if item.get("remote") else "onsite",
                category=guess_category(f"{title} {tags} {job_types}"),
                seniority=guess_seniority(f"{title} {job_types}"),
                employment_type=norm_employment(job_types),
                skills=extract_skills(f"{title} {tags} {desc}"),
                posted_at=to_iso(item.get("created_at")),
                url=item.get("url") or "",
                description=desc,
            ))
        if not payload.get("links", {}).get("next"):
            break
    return out


def fetch_remotive():
    payload = get_json("https://remotive.com/api/remote-jobs")
    out = []
    for item in payload.get("jobs") or []:
        title = item.get("title") or ""
        tags = " ".join(item.get("tags") or [])
        desc = strip_html(item.get("description"), 1400)
        out.append(job_record(
            id=f"remotive-{item.get('id')}",
            source="Remotive",
            source_key="remotive",
            title=title,
            company=item.get("company_name"),
            company_logo=item.get("company_logo") or "",
            location=item.get("candidate_required_location") or "Worldwide",
            country=guess_country(item.get("candidate_required_location"), default="Worldwide"),
            remote="remote",
            category=guess_category(f"{item.get('category','')} {title} {tags}"),
            seniority=guess_seniority(f"{title} {tags}"),
            employment_type=norm_employment(item.get("job_type")),
            skills=extract_skills(f"{title} {tags} {desc}"),
            salary=item.get("salary") or "",
            posted_at=to_iso(item.get("publication_date")),
            url=item.get("url") or "",
            description=desc,
        ))
    return out


def fetch_jobicy(count=50):
    payload = get_json(f"https://jobicy.com/api/v2/remote-jobs?count={count}")
    out = []
    for item in payload.get("jobs") or []:
        title = item.get("jobTitle") or ""
        industries = " ".join(item.get("jobIndustry") or [])
        types = " ".join(item.get("jobType") or [])
        desc = strip_html(item.get("jobDescription") or item.get("jobExcerpt"), 1400)
        out.append(job_record(
            id=f"jobicy-{item.get('id')}",
            source="Jobicy",
            source_key="jobicy",
            title=title,
            company=item.get("companyName"),
            company_logo=item.get("companyLogo") or "",
            location=item.get("jobGeo") or "Worldwide",
            country=guess_country(item.get("jobGeo"), default="Worldwide"),
            remote="remote",
            category=guess_category(f"{industries} {title}"),
            seniority=(item.get("jobLevel") or "").lower() or guess_seniority(title),
            employment_type=norm_employment(types),
            skills=extract_skills(f"{title} {industries} {desc}"),
            posted_at=to_iso(item.get("pubDate")),
            url=item.get("url") or "",
            description=desc,
        ))
    return out


def fetch_himalayas(limit=60):
    payload = get_json(f"https://himalayas.app/jobs/api?limit={limit}")
    out = []
    for item in payload.get("jobs") or []:
        title = item.get("title") or ""
        cats = " ".join((item.get("categories") or []) + (item.get("parentCategories") or []))
        desc = strip_html(item.get("excerpt") or item.get("description"), 1400)
        salary = ""
        if item.get("minSalary") and item.get("maxSalary"):
            cur = item.get("currency") or "USD"
            salary = f"{cur} {int(item['minSalary']):,} - {int(item['maxSalary']):,}"
        out.append(job_record(
            id=f"himalayas-{slug(item.get('companySlug'))}-{slug(title)}",
            source="Himalayas",
            source_key="himalayas",
            title=title,
            company=item.get("companyName"),
            company_logo=item.get("companyLogo") or "",
            location=", ".join(item.get("locationRestrictions") or []) or "Worldwide",
            country=guess_country(", ".join(item.get("locationRestrictions") or []), default="Worldwide"),
            remote="remote",
            category=guess_category(f"{cats} {title}"),
            seniority=", ".join(item.get("seniority") or []).lower() or guess_seniority(title),
            employment_type=norm_employment(item.get("employmentType")),
            skills=extract_skills(f"{title} {cats} {desc}"),
            salary=salary,
            posted_at=to_iso(item.get("pubDate")),
            url=item.get("applicationLink") or item.get("guid") or "",
            description=desc,
        ))
    return out


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def dedupe(rows):
    seen = {}
    for row in rows:
        key = (slug(row["title"]), slug(row["company"]))
        if key in seen:
            # keep the earlier posting, but fill gaps from the duplicate
            keep = seen[key]
            for field in ("salary", "company_logo", "description"):
                if not keep.get(field) and row.get(field):
                    keep[field] = row[field]
            continue
        seen[key] = row
    return list(seen.values())


def main():
    ap = argparse.ArgumentParser(description="Collect and normalize public job feeds")
    ap.add_argument("--offline-ok", action="store_true", help="continue when a source fails")
    ap.add_argument("--max", type=int, default=0, help="cap the dataset size")
    args = ap.parse_args()

    sources = [
        ("RemoteOK", fetch_remoteok),
        ("Arbeitnow", lambda: fetch_arbeitnow(3)),
        ("Remotive", fetch_remotive),
        ("Jobicy", lambda: fetch_jobicy(50)),
        ("Himalayas", lambda: fetch_himalayas(60)),
    ]

    rows, stats, errors = [], [], []
    for name, fn in sources:
        started = time.time()
        try:
            batch = fn()
            rows.extend(batch)
            stats.append({"source": name, "jobs": len(batch), "seconds": round(time.time() - started, 1)})
            print(f"[ok]   {name:10s} {len(batch):4d} jobs in {time.time() - started:.1f}s")
        except Exception as exc:  # noqa: BLE001
            errors.append({"source": name, "error": str(exc)})
            print(f"[fail] {name:10s} {exc}", file=sys.stderr)
            if not args.offline_ok:
                raise

    rows = dedupe(rows)
    rows.sort(key=lambda r: r.get("posted_at") or "", reverse=True)
    if args.max:
        rows = rows[: args.max]

    countries = {}
    categories = {}
    for row in rows:
        countries[row["country"]] = countries.get(row["country"], 0) + 1
        categories[row["category"]] = categories.get(row["category"], 0) + 1

    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_jobs": len(rows),
        "sources": stats,
        "errors": errors,
        "countries": dict(sorted(countries.items(), key=lambda kv: -kv[1])[:40]),
        "categories": {
            key: {"count": categories[key], "label_ar": CATEGORIES.get(key, CATEGORIES["other"])}
            for key in sorted(categories, key=lambda k: -categories[k])
        },
        "oldest_posted_at": rows[-1]["posted_at"] if rows else None,
        "newest_posted_at": rows[0]["posted_at"] if rows else None,
    }

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, "jobs.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(DATA_DIR, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)

    size_kb = os.path.getsize(os.path.join(DATA_DIR, "jobs.json")) / 1024
    print(f"\nwrote {len(rows)} jobs ({size_kb:.0f} KB) -> data/jobs.json")
    print(f"countries: {len(countries)}  categories: {len(categories)}")


if __name__ == "__main__":
    main()
