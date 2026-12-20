"""Keep only jobs posted in the last N days (default 30).

Where the date comes from, in order:
1. The source itself (API field / RSS pubDate) - most jobs.
2. The job page: the schema.org JobPosting "datePosted" that most career
   sites embed for Google Jobs.
3. The day Fisherman first saw it - the job then drops out N days later.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta
from typing import Optional

import httpx

from ..collectors.base import parse_date
from ..models import Job, utcnow

log = logging.getLogger(__name__)

JSONLD_RE = re.compile(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
DATEPOSTED_RE = re.compile(r'"datePosted"\s*:\s*"([^"]+)"')


def date_from_html(html: str) -> Optional[str]:
    for block in JSONLD_RE.findall(html):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            m = DATEPOSTED_RE.search(block)
            if m:
                return parse_date(m.group(1))
            continue
        for item in data if isinstance(data, list) else [data, *(data.get("@graph", []) if isinstance(data, dict) else [])]:
            if isinstance(item, dict) and item.get("datePosted"):
                return parse_date(item["datePosted"])
    m = DATEPOSTED_RE.search(html)
    return parse_date(m.group(1)) if m else None


def fill_missing_dates(jobs: list[Job], http: httpx.Client, max_fetches: int = 60) -> None:
    fetched = 0
    for j in jobs:
        if j.posted_at:
            continue
        if fetched < max_fetches:
            fetched += 1
            try:
                r = http.get(j.url)
                if r.status_code == 200:
                    d = date_from_html(r.text)
                    if d:
                        j.posted_at, j.date_source = d, "page"
                        continue
            except httpx.HTTPError as e:
                log.debug("date fetch failed for %s: %s", j.url, e)
        j.date_source = "first_seen"


def is_fresh(job: Job, max_age_days: int, now: Optional[datetime] = None) -> bool:
    now = now or utcnow()
    try:
        d = datetime.fromisoformat(job.effective_date)
    except (TypeError, ValueError):
        return True
    return d >= now - timedelta(days=max_age_days)
