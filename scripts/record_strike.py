#!/usr/bin/env python3
"""Record a visitor's 'Strike the City' issue into data/strikes.json."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path

MAX_STRIKES = 12


def sanitize_username(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9-]", "", raw.lstrip("@")).strip("-")
    return cleaned[:39] or "visitor"


def extract_target_date(text: str) -> str | None:
    match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text or "")
    if not match:
        return None
    candidate = match.group(1)
    try:
        parsed = dt.date.fromisoformat(candidate)
        today = dt.date.today()
        delta = (today - parsed).days
        if 0 <= delta <= 370:
            return candidate
    except ValueError:
        return None
    return None


def main() -> None:
    author = sanitize_username(os.environ.get("ISSUE_AUTHOR", "visitor"))
    title = os.environ.get("ISSUE_TITLE", "")
    body = os.environ.get("ISSUE_BODY", "")
    issue_number = os.environ.get("ISSUE_NUMBER", "")
    strikes_path = Path(os.environ.get("STRIKES_FILE", "data/strikes.json"))

    strikes_path.parent.mkdir(parents=True, exist_ok=True)
    if strikes_path.exists():
        try:
            data = json.loads(strikes_path.read_text(encoding="utf-8"))
        except Exception:
            data = {"strikes": []}
    else:
        data = {"strikes": []}

    strikes = data.get("strikes", [])
    if not isinstance(strikes, list):
        strikes = []

    target_date = extract_target_date(f"{title}\n{body}")
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    entry = {
        "user": author,
        "date": target_date,
        "issue": int(issue_number) if issue_number.isdigit() else None,
        "timestamp": now_iso,
        "id": hashlib.sha1(f"{author}:{now_iso}:{issue_number}".encode("utf-8")).hexdigest()[:8],
    }

    # Replace previous strike from the same user so the skyline stays diverse
    strikes = [s for s in strikes if str(s.get("user", "")).lower() != author.lower()]
    strikes.append(entry)
    strikes = strikes[-MAX_STRIKES:]

    data["strikes"] = strikes
    strikes_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    note = f"target date `{target_date}`" if target_date else "a tower chosen from your username"
    summary = f"Recorded strike from @{author} ({note}). Total active strikes: {len(strikes)}."
    print(summary)

    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as fh:
            fh.write(f"strike_note={note}\n")
            fh.write(f"strike_count={len(strikes)}\n")
            fh.write(f"strike_user={author}\n")


if __name__ == "__main__":
    main()

