#!/usr/bin/env python3
"""
Forsa Jobs — Telegram alert payload builder
===========================================

Turns one normalized job (from data/jobs.json) into the exact `sendMessage`
payload the n8n alert workflow sends to a subscriber.

    python3 telegram/alert.py                    # newest engineering job
    python3 telegram/alert.py --id <job-id>      # a specific job
    python3 telegram/alert.py --out data/telegram-sample.json

The payload is written to data/telegram-sample.json so the demo page can show
the real thing it would send.

Sending for real
----------------
Set both environment variables and the same payload is posted to Telegram:

    export TELEGRAM_BOT_TOKEN="123456:ABC..."
    export TELEGRAM_CHAT_ID="123456789"
    python3 telegram/alert.py --send

The token is read from the environment only — never hard-coded, never logged.
"""

import argparse
import json
import os
import sys
import urllib.request
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS = os.path.join(ROOT, "data", "jobs.json")
DEFAULT_OUT = os.path.join(ROOT, "data", "telegram-sample.json")

SENIORITY_AR = {"intern": "تدريب", "junior": "مبتدئ", "mid": "متوسط", "senior": "خبير", "lead": "قيادي"}
REMOTE_AR = {"remote": "عن بُعد", "onsite": "من المكتب", "hybrid": "هجين"}


def pick_job(job_id=None):
    with open(JOBS, encoding="utf-8") as fh:
        jobs = json.load(fh)
    if job_id:
        for job in jobs:
            if job["id"] == job_id:
                return job
        raise SystemExit(f"job id not found: {job_id}")
    for job in jobs:  # newest remote engineering job with a real source URL
        if job.get("category") == "engineering" and job.get("remote") == "remote" and job.get("url"):
            return job
    return jobs[0]


def build_payload(job, chat_id="123456789", search_name="Python · عن بُعد"):
    """The message n8n sends. HTML parse mode keeps the job data readable in RTL."""
    lines = [
        "🔔 <b>وظيفة جديدة تطابق بحثك</b>",
        f"<i>{escape(search_name)}</i>",
        "",
        f"<b>{escape(job['title'])}</b>",
        f"🏢 {escape(job['company'])}",
        f"📍 {escape(job['country'])} · {escape(REMOTE_AR.get(job['remote'], job['remote']))}",
    ]
    if job.get("salary"):
        lines.append(f"💰 {escape(job['salary'])}")
    if job.get("seniority"):
        lines.append(f"📊 {escape(SENIORITY_AR.get(job['seniority'], job['seniority']))}")
    if job.get("skills"):
        lines.append("🛠 " + " · ".join(escape(skill) for skill in job["skills"][:4]))
    lines += [
        "",
        f"📡 المصدر: {escape(job['source'])}",
        f"🕒 {escape((job.get('posted_at') or '')[:10])}",
    ]

    return {
        "method": "POST",
        "url": "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/sendMessage",
        "body": {
            "chat_id": chat_id,
            "text": "\n".join(lines),
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
            "reply_markup": {
                "inline_keyboard": [[
                    {"text": "قدّم على الوظيفة ↗", "url": job.get("url", "")},
                    {"text": "كل الوظائف", "url": "https://22joeuni.github.io/forsa-jobs/"},
                ]]
            },
        },
        "job_id": job["id"],
        "search": search_name,
    }


def send(payload):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set — payload built but not sent.")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = json.dumps(payload["body"]).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.loads(res.read().decode("utf-8"))
    print("telegram ok:", body.get("ok"), "message_id:", (body.get("result") or {}).get("message_id"))
    return body


def main():
    ap = argparse.ArgumentParser(description="Build (and optionally send) a Telegram job alert")
    ap.add_argument("--id", help="job id from data/jobs.json")
    ap.add_argument("--out", default=DEFAULT_OUT, help="where to write the payload JSON")
    ap.add_argument("--send", action="store_true", help="post it to Telegram (needs bot token + chat id)")
    args = ap.parse_args()

    job = pick_job(args.id)
    payload = build_payload(job, chat_id=os.environ.get("TELEGRAM_CHAT_ID", "123456789"))

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print(f"wrote {args.out} for job {job['id']} ({job['title']} @ {job['company']})")
    print(payload["body"]["text"])

    if args.send:
        send(payload)


if __name__ == "__main__":
    main()
