"""Daily email with the new matching jobs, sent from your own Gmail to yourself."""
from __future__ import annotations

import html
import smtplib
from email.message import EmailMessage

from ..models import Job, Profile
from ..pipeline.dealbreakers import FLAG_LABELS
from ..pipeline.salary import salary_text

GROUPS = [("remote", "🌍 Remote"), ("hybrid", "🏢 Hybrid"), ("onsite", "📍 On-site"), ("unknown", "❔ Unclear")]


def render(profile: Profile, jobs: list[Job]) -> tuple[str, str]:
    subject = f"Fisherman: {len(jobs)} new job{'s' if len(jobs) != 1 else ''} for {profile.seed_title or 'you'}"
    parts = [f"<h2 style='font-family:sans-serif'>{len(jobs)} new matching jobs</h2>"]
    flagged = sum(1 for j in jobs if j.flags)
    if flagged:
        parts.append(f"<p style='font-family:sans-serif;color:#c2410c'>🟠 {flagged} of them mention something that may "
                     f"rule you out (work permit, language, salary…) - check the orange lines.</p>")
    for key, label in GROUPS:
        group = [j for j in jobs if j.work_type == key]
        if not group:
            continue
        parts.append(f"<h3 style='font-family:sans-serif'>{label} ({len(group)})</h3><ul style='font-family:sans-serif'>")
        for j in group:
            flag = " ⚠️ check location" if j.needs_review else ""
            posted = (f"date unknown · first seen {j.effective_date[:10]}" if j.date_source == "first_seen"
                      else f"posted {j.effective_date[:10]}")
            pay = salary_text(j)
            bait = "".join(
                f"<br><small style='color:#c2410c'>🟠 {html.escape(FLAG_LABELS.get(f.kind, f.kind))}: "
                f"{html.escape(f.text)}</small>" for f in j.flags)
            parts.append(
                f"<li style='margin-bottom:8px'><a href='{html.escape(j.url, quote=True)}'><b>{html.escape(j.title)}</b></a>"
                f" — {html.escape(j.company)}<br><small>{html.escape(j.location_scope or j.location_raw)}"
                f" · {posted}{(' · ' + html.escape(pay)) if pay else ''} · via {html.escape(j.source)}{flag}</small>"
                f"{bait}</li>"
            )
        parts.append("</ul>")
    parts.append("<p style='font-family:sans-serif;color:#888'><small>Open your Fisherman app to save, track or hide jobs.</small></p>")
    return subject, "\n".join(parts)


def send_digest(profile: Profile, jobs: list[Job], secrets: dict) -> None:
    sender = secrets.get("GMAIL_ADDRESS")
    password = secrets.get("GMAIL_APP_PASSWORD")
    if not (sender and password):
        raise RuntimeError("GMAIL_ADDRESS / GMAIL_APP_PASSWORD secrets are not set")
    subject, body = render(profile, jobs)
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = profile.email_to or sender
    msg.set_content(f"{len(jobs)} new jobs. View this email as HTML, or open the Fisherman app.")
    msg.add_alternative(body, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(sender, password)
        s.send_message(msg)
