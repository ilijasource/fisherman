"""Read a CV (PDF or DOCX) and let Claude pull out the useful bits."""
from __future__ import annotations

import io

from .. import claude
from ..models import CVSummary

MAX_CHARS = 30000


def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
    elif name.endswith(".docx"):
        import docx

        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        text = "\n".join(parts)
    else:
        raise ValueError("Please upload a PDF or DOCX file")
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not text:
        raise ValueError("No text found in the file (is it a scanned image?)")
    return text


SYSTEM = (
    "You read CVs/resumes and extract facts for a job search. Use only what the CV says; "
    "do not invent anything. Keep the job title in the language and wording that job ads use."
)


def parse_cv(text: str) -> CVSummary:
    if len(text) > MAX_CHARS:
        raise ValueError(
            f"This CV is very long ({len(text):,} characters). Please upload a shorter version (max {MAX_CHARS:,})."
        )
    prompt = (
        "Extract from this CV:\n"
        "- current_title: the most recent job title, normalised to a common job-ad title "
        "(e.g. 'Sr. SWE II' → 'Senior Software Engineer')\n"
        "- seniority: one of intern, junior, mid, senior, lead, principal, manager, director, executive\n"
        "- years_experience: total professional years (number, or null if unclear)\n"
        "- skills: up to 15 most relevant hard skills/tools\n"
        "- industries: industries worked in\n"
        "- languages: spoken languages\n"
        "- summary: 2 sentences about the candidate's profile\n\n"
        f"<cv>\n{text}\n</cv>"
    )
    return claude.ask_structured(prompt, CVSummary, system=SYSTEM, effort="low")
