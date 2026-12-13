"""Where Fisherman keeps its data.

Everything lives as JSON files in the ``data/`` folder of the user's own
(private) repository:

* ``LocalStorage``  - reads/writes files on disk. Used by GitHub Actions and
  when running the app on your own computer.
* ``GitHubStorage`` - reads/writes the same files through the GitHub API. Used
  when the app runs on Streamlit Community Cloud, where the disk is temporary.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any, Optional

import httpx

from .models import Job, Profile, WatchCompany

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("FISHERMAN_DATA_DIR") or ROOT / "data")


class Storage:
    def read_json(self, name: str, default: Any) -> Any:  # pragma: no cover - interface
        raise NotImplementedError

    def write_json(self, name: str, data: Any, message: str = "") -> None:  # pragma: no cover
        raise NotImplementedError

    # ---- typed helpers -------------------------------------------------
    def load_profile(self) -> Profile:
        return Profile.model_validate(self.read_json("profile.json", {}))

    def save_profile(self, profile: Profile, message: str = "Update profile") -> None:
        self.write_json("profile.json", profile.model_dump(mode="json"), message)

    def load_jobs(self) -> dict[str, Job]:
        raw = self.read_json("jobs.json", [])
        return {j["id"]: Job.model_validate(j) for j in raw if j.get("id")}

    def save_jobs(self, jobs: dict[str, Job], message: str = "Update jobs") -> None:
        ordered = sorted(jobs.values(), key=lambda j: j.effective_date, reverse=True)
        self.write_json("jobs.json", [j.model_dump(mode="json") for j in ordered], message)

    def load_watchlist(self) -> dict[str, WatchCompany]:
        raw = self.read_json("watchlist.json", [])
        out = {}
        for c in raw:
            wc = WatchCompany.model_validate(c)
            out[wc.key] = wc
        return out

    def save_watchlist(self, wl: dict[str, WatchCompany], message: str = "Update watchlist") -> None:
        items = sorted(wl.values(), key=lambda c: (c.ats, c.slug))
        self.write_json("watchlist.json", [c.model_dump(mode="json") for c in items], message)

    def load_state(self) -> dict:
        return self.read_json("state.json", {})

    def save_state(self, state: dict, message: str = "Update state") -> None:
        self.write_json("state.json", state, message)


class LocalStorage(Storage):
    def __init__(self, data_dir: Path = DATA_DIR):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)

    def read_json(self, name: str, default: Any) -> Any:
        p = self.dir / name
        if not p.exists():
            return default
        try:
            return json.loads(p.read_text(encoding="utf-8") or "null") or default
        except json.JSONDecodeError:
            return default

    def write_json(self, name: str, data: Any, message: str = "") -> None:
        p = self.dir / name
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(p)


class GitHubStorage(Storage):
    """Reads/writes data/<name> in a GitHub repo via the Contents API."""

    def __init__(self, repo: str, token: str, branch: Optional[str] = None, folder: str = "data"):
        self.repo = repo
        self.branch = branch
        self.folder = folder
        self.client = httpx.Client(
            base_url="https://api.github.com",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=30,
        )
        self._sha: dict[str, str] = {}

    def _path(self, name: str) -> str:
        return f"/repos/{self.repo}/contents/{self.folder}/{name}"

    def read_json(self, name: str, default: Any) -> Any:
        params = {"ref": self.branch} if self.branch else None
        r = self.client.get(self._path(name), params=params)
        if r.status_code == 404:
            return default
        r.raise_for_status()
        body = r.json()
        self._sha[name] = body["sha"]
        if body.get("content"):
            text = base64.b64decode(body["content"]).decode("utf-8")
        else:  # files > 1 MB come without inline content
            raw = self.client.get(body["download_url"].replace("https://api.github.com", ""))
            text = raw.text if raw.status_code == 200 else httpx.get(body["download_url"]).text
        try:
            return json.loads(text or "null") or default
        except json.JSONDecodeError:
            return default

    def write_json(self, name: str, data: Any, message: str = "") -> None:
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        payload = {
            "message": message or f"Update {name} from app",
            "content": base64.b64encode(text.encode("utf-8")).decode(),
        }
        if self.branch:
            payload["branch"] = self.branch
        if name not in self._sha:
            self.read_json(name, None)
        if name in self._sha:
            payload["sha"] = self._sha[name]
        r = self.client.put(self._path(name), json=payload)
        if r.status_code == 409:  # someone (the daily job) wrote in between: refresh sha, retry once
            self.read_json(name, None)
            payload["sha"] = self._sha.get(name)
            r = self.client.put(self._path(name), json=payload)
        r.raise_for_status()
        self._sha[name] = r.json()["content"]["sha"]

    def repo_is_private(self) -> Optional[bool]:
        r = self.client.get(f"/repos/{self.repo}")
        if r.status_code != 200:
            return None
        return bool(r.json().get("private"))


def get_storage(secrets: Optional[dict] = None) -> Storage:
    """Pick GitHub storage if a token + repo are configured, else local files."""
    secrets = secrets or {}
    token = secrets.get("GH_TOKEN") or os.environ.get("FISHERMAN_GH_TOKEN")
    repo = secrets.get("GH_REPO") or os.environ.get("FISHERMAN_GH_REPO")
    if token and repo:
        return GitHubStorage(repo, token, secrets.get("GH_BRANCH") or os.environ.get("FISHERMAN_GH_BRANCH"))
    return LocalStorage()
