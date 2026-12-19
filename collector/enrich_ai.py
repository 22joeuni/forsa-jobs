#!/usr/bin/env python3
"""
Forsa Jobs — optional AI enrichment pass
========================================

The committed dataset was enriched by the deterministic classifier inside
`collect.py` (category, seniority, skills). This script is the production
version of that step: it sends each job to an LLM and asks for the same three
fields plus a one-line Arabic summary, then writes `data/jobs.ai.json`.

In the deployed pipeline the same prompt lives in an n8n AI node, so the
collector stays dependency-free and the model call is retried and rate-limited
by n8n instead of by a cron script.

Usage
-----
    export AI_API_KEY="sk-..."            # OpenAI-compatible key
    export AI_BASE_URL="https://api.openai.com/v1"   # optional
    export AI_MODEL="gpt-4o-mini"                    # optional
    python3 collector/enrich_ai.py --limit 200

Without a key it exits cleanly and leaves the deterministic dataset untouched,
so `collect.py` keeps working on a machine with no credentials.
"""

import argparse
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN_PATH = os.path.join(ROOT, "data", "jobs.json")
OUT_PATH = os.path.join(ROOT, "data", "jobs.ai.json")

CATEGORIES = [
    "engineering", "data", "design", "product", "marketing",
    "sales", "support", "finance", "writing", "ops", "other",
]

SYSTEM_PROMPT = """You classify job postings. Reply with JSON only:
{"category": one of %s, "seniority": one of ["intern","junior","mid","senior","lead"],
 "skills": [up to 6 lowercase tech/business skills], "summary_ar": "one Arabic sentence"}""" % CATEGORIES


def ask_model(job, api_key, base_url, model):
    body = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Title: {job['title']}\nCompany: {job['company']}\n"
                           f"Location: {job['location']}\n\n{job['description'][:1500]}",
            },
        ],
    }
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=60) as res:
        payload = json.loads(res.read().decode("utf-8"))
    return json.loads(payload["choices"][0]["message"]["content"])


def main():
    ap = argparse.ArgumentParser(description="LLM enrichment pass over data/jobs.json")
    ap.add_argument("--limit", type=int, default=100, help="how many jobs to enrich")
    ap.add_argument("--in", dest="in_path", default=IN_PATH)
    ap.add_argument("--out", dest="out_path", default=OUT_PATH)
    args = ap.parse_args()

    api_key = os.environ.get("AI_API_KEY")
    if not api_key:
        print("AI_API_KEY not set — skipping. The deterministic classifier in collect.py stays in use.")
        return

    base_url = os.environ.get("AI_BASE_URL", "https://api.openai.com/v1")
    model = os.environ.get("AI_MODEL", "gpt-4o-mini")

    with open(args.in_path, encoding="utf-8") as fh:
        jobs = json.load(fh)

    enriched = 0
    for job in jobs[: args.limit]:
        try:
            result = ask_model(job, api_key, base_url, model)
        except Exception as exc:  # noqa: BLE001
            print(f"skip {job['id']}: {exc}", file=sys.stderr)
            continue
        if result.get("category") in CATEGORIES:
            job["category"] = result["category"]
        if result.get("seniority"):
            job["seniority"] = result["seniority"]
        if result.get("skills"):
            job["skills"] = [s.lower() for s in result["skills"]][:6]
        if result.get("summary_ar"):
            job["summary_ar"] = result["summary_ar"]
        job["ai_enriched"] = True
        enriched += 1
        print(f"[{enriched}] {job['title'][:60]} -> {job['category']}/{job['seniority']}")

    with open(args.out_path, "w", encoding="utf-8") as fh:
        json.dump(jobs, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"enriched {enriched} jobs -> {args.out_path}")


if __name__ == "__main__":
    main()
