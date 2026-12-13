"""Shared helpers for collectors.

A collector is a function ``collect(ctx) -> list[Job]``. It must never raise for
network problems: the pipeline wraps every collector and records failures in
"source health" instead of stopping the whole run.
"""
from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional

import httpx

from ..models import Profile, WatchCompany, iso

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; FishermanJobBoard/1.0; personal job search)"


@dataclass
class Context:
    profile: Profile
    http: httpx.Client
    keywords: list[str]                     # short search terms derived from selected titles
    watchlist: dict[str, WatchCompany] = field(default_factory=dict)
    state: dict = field(default_factory=dict)
    secrets: dict = field(default_factory=dict)
    max_age_days: int = 30


def make_http() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/rss+xml, */*"},
        timeout=httpx.Timeout(25.0, connect=10.0),
        follow_redirects=True,
        transport=httpx.HTTPTransport(retries=2),
    )


TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def strip_html(text: Optional[str], limit: int = 2500) -> str:
    if not text:
        return ""
    text = html.unescape(text)          # Greenhouse double-escapes its HTML
    text = TAG_RE.sub(" ", text)
    text = html.unescape(text)
    return WS_RE.sub(" ", text).strip()[:limit]


def parse_date(value) -> Optional[str]:
    """Accepts unix seconds/ms, ISO strings and RFC-822 (RSS) dates. Returns ISO UTC."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            v = float(value)
            if v > 1e12:  # milliseconds
                v /= 1000
            return iso(datetime.fromtimestamp(v, tz=timezone.utc))
        s = str(value).strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            try:
                dt = parsedate_to_datetime(s)
            except (TypeError, ValueError):
                m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
                if not m:
                    return None
                dt = datetime.fromisoformat(m.group(1))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return iso(dt)
    except (ValueError, OverflowError, OSError):
        return None


def get_json(ctx: Context, url: str, **kw):
    r = ctx.http.get(url, **kw)
    r.raise_for_status()
    return r.json()
