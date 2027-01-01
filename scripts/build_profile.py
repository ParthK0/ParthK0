#!/usr/bin/env python3
"""Generate cohesive profile SVGs matching github-storm-city's exact UI palette.

Palette matches scripts/city.py & scripts/3d.html:
  #0D1117 (sky), #141122 / #1C1830 / #282142 (surfaces),
  #2E2845 / #554780 (borders), #D8CCF5 / #A996DB / #7A68AE (lilac tones),
  #F0ABFC (peak/accent), #E5484D (beacon red), #ECEAF6 (text).

Outputs into --out-dir:
  - banner.svg
  - stats.svg
  - project-01.svg, project-02.svg, project-03.svg
  - receipt.svg
  - section-01.svg .. section-06.svg
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_USERNAME = os.environ.get("GH_USERNAME", "ParthK0")

# Exact UI palette from github-storm-city (city.py / 3d.html)
P = {
    "bg": "#0D1117",
    "panel": "#141122",
    "panel_alt": "#1C1830",
    "panel_hi": "#282142",
    "border": "#2E2845",
    "border_hi": "#554780",
    "text": "#ECEAF6",
    "muted": "#A8A2C0",
    "dim": "#7A68AE",
    "ash": "#A996DB",
    "silver": "#D8CCF5",
    "slate": "#554780",
    "accent": "#F0ABFC",
    "accent_dark": "#3B3160",
    "beacon": "#E5484D",
}

FONT_SANS = 'ui-sans-serif, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif'
FONT_MONO = 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace'


# ---------------------------------------------------------------------------
# GitHub Metadata Fetching (graceful offline fallback)
# ---------------------------------------------------------------------------

def _api_get(url: str, token: str | None) -> Any:
    headers = {
        "User-Agent": "ParthK0-ProfileGen/1.0",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_meta(username: str, token: str | None, offline: bool = False) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "public_repos": 31,
        "total_stars": 0,
        "followers": 0,
        "languages": [("TypeScript", 42), ("Python", 26), ("Java", 18), ("JavaScript", 14)],
        "latest_repo": f"{username}/{username}",
        "latest_sha": "0000000",
        "latest_msg": "Updated Storm City telemetry",
        "latest_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    if offline:
        return meta

    try:
        user = _api_get(f"https://api.github.com/users/{username}", token)
        meta["public_repos"] = int(user.get("public_repos", meta["public_repos"]))
        meta["followers"] = int(user.get("followers", 0))
    except Exception as exc:
        print(f"[warn] User fetch failed: {exc}")

    repos: list[dict[str, Any]] = []
    try:
        repos = _api_get(f"https://api.github.com/users/{username}/repos?per_page=100&sort=pushed", token)
        own = [r for r in repos if not r.get("fork")]
        meta["total_stars"] = sum(int(r.get("stargazers_count", 0)) for r in own)
        lang_counts: dict[str, int] = {}
        for r in own:
            lang = r.get("language")
            if lang and lang not in {"HTML", "CSS"}:
                lang_counts[lang] = lang_counts.get(lang, 0) + 1
        if lang_counts:
            top = sorted(lang_counts.items(), key=lambda x: -x[1])[:4]
            total_l = sum(v for _, v in top)
            meta["languages"] = [(k, max(1, round(v * 100 / total_l))) for k, v in top]
            # Adjust last pct so bars sum cleanly to 100
            diff = 100 - sum(p for _, p in meta["languages"])
            if diff != 0:
                k0, v0 = meta["languages"][0]
                meta["languages"][0] = (k0, max(1, v0 + diff))

        if own:
            latest = own[0]
            meta["latest_repo"] = latest.get("full_name", meta["latest_repo"])
            pushed = latest.get("pushed_at", "")
            if pushed:
                meta["latest_date"] = pushed[:16].replace("T", " ") + " UTC"
            try:
                commits = _api_get(
                    f"https://api.github.com/repos/{meta['latest_repo']}/commits?per_page=1",
                    token,
                )
                if commits:
                    c = commits[0]
                    meta["latest_sha"] = (c.get("sha") or "0000000")[:7]
                    raw_msg = ((c.get("commit") or {}).get("message") or "").splitlines()
                    if raw_msg:
                        meta["latest_msg"] = raw_msg[0].strip()[:68]
            except Exception as exc:
                print(f"[warn] Latest commit fetch failed: {exc}")
    except Exception as exc:
        print(f"[warn] Repos fetch failed: {exc}")

    return meta


def fetch_project_statuses(token: str | None, offline: bool = False) -> dict[str, tuple[str, bool]]:
    """Fetch real CI / live HTTP status for featured projects (no hardcoded text)."""
    defaults = {
        "aetherface": ("STATUS N/A", False),
        "electiq": ("STATUS N/A", False),
        "quantacraft": ("STATUS N/A", False),
    }
    if offline:
        return defaults

    def check_ci(repo: str) -> tuple[str, bool]:
        try:
            data = _api_get(f"https://api.github.com/repos/{repo}/actions/runs?per_page=1", token)
            runs = data.get("workflow_runs") or []
            if not runs:
                return ("NO CI", False)
            run = runs[0]
            if run.get("status") != "completed":
                return ("CI RUNNING", False)
            concl = (run.get("conclusion") or "").lower()
            if concl == "success":
                return ("CI PASS", False)
            if concl in {"failure", "timed_out", "action_required"}:
                return ("CI FAIL", True)
            return (concl.upper()[:11] or "CI IDLE", False)
        except Exception:
            return ("CI N/A", False)

    def check_site(url: str) -> tuple[str, bool]:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                code = getattr(r, "status", 200)
                return (f"LIVE {code}", not (200 <= code < 400))
        except urllib.error.HTTPError as e:
            return (f"DOWN {e.code}", True)
        except Exception:
            return ("SITE DOWN", True)

    return {
        "aetherface": check_ci("ParthK0/FaceRecognitionJavaFX"),
        "electiq": check_ci("ParthK0/election"),
        "quantacraft": check_site("https://quantacraft.vercel.app"),
    }


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def svg_wrap(w: int, h: int, label: str, body: str, extra_style: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{esc(label)}">\n'
        f'<style>\n'
        f'  .sans {{ font-family: {FONT_SANS}; }}\n'
        f'  .mono {{ font-family: {FONT_MONO}; }}\n'
        f'{extra_style}'
        f'</style>\n'
        f'{body}\n'
        f'</svg>\n'
    )


# ---------------------------------------------------------------------------
# 1. Editorial Masthead Banner (banner.svg)
# ---------------------------------------------------------------------------

def render_banner(username: str, stats: dict[str, Any], meta: dict[str, Any]) -> str:
    W, H = 1200, 224
    parts = [
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="{P["bg"]}"/>',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{P["border"]}" stroke-width="1"/>',
        # Left vertical structural index bar
        f'<rect x="0" y="0" width="6" height="{H}" fill="{P["accent"]}"/>',
        # Top hairline metadata strip
        f'<rect x="6" y="0" width="{W - 6}" height="34" fill="{P["panel"]}"/>',
        f'<line x1="6" y1="34" x2="{W}" y2="34" stroke="{P["border"]}" stroke-width="1"/>',
        f'<text x="34" y="21" class="mono" font-size="9.5" fill="{P["muted"]}" letter-spacing="0.12em">PROFILE / {esc(username.upper())} · GALGOTIAS UNIVERSITY · INDIA</text>',
        f'<rect x="{W - 290}" y="12" width="6" height="6" fill="{P["accent"]}" class="blink"/>',
        f'<text x="{W - 276}" y="20" class="mono" font-size="9.2" fill="{P["silver"]}" letter-spacing="0.06em">LAST PUSH · {esc(meta["latest_repo"].split("/")[-1].upper())} ({esc(meta["latest_sha"])})</text>',
        # Name block
        f'<text x="34" y="114" class="sans" font-weight="900" font-size="60" fill="{P["text"]}" letter-spacing="-0.02em">PARTH KHOWAL</text>',
        f'<text x="36" y="144" class="mono" font-size="13" fill="{P["ash"]}" letter-spacing="0.1em">AI &amp; DATA SCIENCE  ·  COMPUTER VISION  ·  FULL-STACK SYSTEMS</text>',
        # Bottom compact telemetry line inside banner
        f'<line x1="34" y1="170" x2="770" y2="170" stroke="{P["border"]}" stroke-width="1"/>',
        f'<text x="34" y="194" class="mono" font-size="10" fill="{P["dim"]}" letter-spacing="0.08em">CONTRIBUTIONS</text>',
        f'<text x="142" y="194" class="mono" font-size="10.5" font-weight="700" fill="{P["text"]}">{stats["total"]:,}</text>',
        f'<text x="218" y="194" class="mono" font-size="10" fill="{P["dim"]}" letter-spacing="0.08em">STREAK</text>',
        f'<text x="275" y="194" class="mono" font-size="10.5" font-weight="700" fill="{P["text"]}">{stats["longest_streak"]}D MAX</text>',
        f'<text x="348" y="194" class="mono" font-size="10" fill="{P["dim"]}" letter-spacing="0.08em">REPOS</text>',
        f'<text x="398" y="194" class="mono" font-size="10.5" font-weight="700" fill="{P["text"]}">{meta["public_repos"]}</text>',
        f'<text x="448" y="194" class="mono" font-size="10" fill="{P["dim"]}" letter-spacing="0.08em">PEAK</text>',
        f'<text x="492" y="194" class="mono" font-size="10.5" font-weight="700" fill="{P["accent"]}">{stats["peak_count"]} ({esc(stats["peak_label"])})</text>',
    ]

    # Right-side crisp solid geometric skyline + neural grid motif (no neon, no glow)
    gx, gy, gw, gh = 815, 34, 385, 190
    parts.append(f'<line x1="{gx}" y1="{gy}" x2="{gx}" y2="{H}" stroke="{P["border"]}" stroke-width="1"/>')
    parts.append(f'<rect x="{gx + 1}" y="{gy + 1}" width="{gw - 2}" height="{gh - 2}" fill="{P["panel"]}"/>')
    # Subtle dot matrix
    for ix in range(13):
        for iy in range(6):
            dx = gx + 24 + ix * 28
            dy = gy + 24 + iy * 28
            parts.append(f'<rect x="{dx - 1}" y="{dy - 1}" width="2" height="2" fill="{P["border_hi"]}" opacity="0.6"/>')

    # Solid stepped mini-skyline inspired by Storm City
    bar_heights = [26, 44, 32, 68, 52, 118, 86, 60, 94, 48, 72, 38, 82, 54, 40]
    bar_w = 18
    base_y = H - 22
    for i, bh in enumerate(bar_heights):
        bx = gx + 24 + i * 22.5
        col = P["accent"] if i == 5 else (P["ash"] if bh >= 80 else (P["slate"] if bh >= 50 else "#2E2E40"))
        parts.append(f'<rect x="{bx:.1f}" y="{base_y - bh}" width="{bar_w}" height="{bh}" fill="{col}"/>')
        if i == 5:
            parts.append(f'<line x1="{bx + bar_w / 2:.1f}" y1="{base_y - bh}" x2="{bx + bar_w / 2:.1f}" y2="{base_y - bh - 26}" stroke="{P["silver"]}" stroke-width="1.4"/>')
            parts.append(f'<circle cx="{bx + bar_w / 2:.1f}" cy="{base_y - bh - 26}" r="2.8" fill="{P["text"]}"/>')

    # Minimal coordinate label (right-aligned so it never touches peak spire)
    parts.append(f'<text x="{W - 24}" y="{gy + 22}" text-anchor="end" class="mono" font-size="8.5" fill="{P["dim"]}" letter-spacing="0.1em">SYS.INDEX / 2026–2027</text>')
    parts.append(f'<line x1="{gx + 24}" y1="{base_y}" x2="{W - 24}" y2="{base_y}" stroke="{P["border_hi"]}" stroke-width="1"/>')

    extra_css = (
        "  @keyframes blinkSq { 0%, 49% { opacity: 1; } 50%, 100% { opacity: 0.2; } }\n"
        "  .blink { animation: blinkSq 1.8s steps(1, end) infinite; }\n"
    )
    return svg_wrap(W, H, f"{username} Profile Banner", "\n".join(parts), extra_css)


# ---------------------------------------------------------------------------
# 2. Section Header Bars (section-01..06.svg)
# ---------------------------------------------------------------------------

def render_section_header(num: str, title: str, subtitle: str = "") -> str:
    W, H = 1200, 38
    body = [
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="{P["bg"]}"/>',
        f'<rect x="0" y="10" width="32" height="20" fill="{P["accent"]}"/>',
        f'<text x="16" y="23.5" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="{P["bg"]}">{esc(num)}</text>',
        f'<text x="44" y="24" class="sans" font-size="13.5" font-weight="800" fill="{P["text"]}" letter-spacing="0.12em">{esc(title)}</text>',
    ]
    rule_x = 56 + len(title) * 10.6
    if subtitle:
        body.append(f'<text x="{W}" y="23" text-anchor="end" class="mono" font-size="9" fill="{P["dim"]}" letter-spacing="0.09em">{esc(subtitle)}</text>')
        rule_end = max(rule_x + 40, W - len(subtitle) * 6.5 - 16)
    else:
        rule_end = W
    body.append(f'<line x1="{rule_x:.1f}" y1="20" x2="{rule_end:.1f}" y2="20" stroke="{P["border"]}" stroke-width="1"/>')
    return svg_wrap(W, H, f"{num} {title}", "\n".join(body))


# ---------------------------------------------------------------------------
# 3. Hardware Spec Sheet + 12-Week Velocity Chart (stats.svg)
# ---------------------------------------------------------------------------

def render_stats_sheet(days: list[dict[str, Any]], stats: dict[str, Any], meta: dict[str, Any]) -> str:
    W, H = 1200, 248
    parts = [
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="{P["panel"]}"/>',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{P["border"]}" stroke-width="1"/>',
    ]

    # Left column: 4 crisp metric tiles (2x2)
    tiles = [
        ("CONTRIBUTIONS", f'{stats["total"]:,}', "LAST 365 DAYS", P["text"]),
        ("LONGEST STREAK", f'{stats["longest_streak"]}D', f'{stats["active_days"]} ACTIVE DAYS', P["text"]),
        ("CURRENT STREAK", f'{stats["current_streak"]}D', f'LATEST {stats["latest_date"]}', P["silver"]),
        ("BIGGEST DAY", f'{stats["peak_count"]}', stats["peak_label"], P["accent"]),
    ]
    tw, th, gap = 186, 100, 12
    for i, (k, v, sub, col) in enumerate(tiles):
        tx = 20 + (i % 2) * (tw + gap)
        ty = 18 + (i // 2) * (th + gap)
        parts.append(f'<rect x="{tx}" y="{ty}" width="{tw}" height="{th}" fill="{P["panel_alt"]}" stroke="{P["border"]}" stroke-width="1"/>')
        if i == 3:
            parts.append(f'<rect x="{tx}" y="{ty}" width="3" height="{th}" fill="{P["accent"]}"/>')
        parts.append(f'<text x="{tx + 14}" y="{ty + 24}" class="mono" font-size="8.8" fill="{P["dim"]}" letter-spacing="0.09em">{esc(k)}</text>')
        parts.append(f'<text x="{tx + 14}" y="{ty + 62}" class="sans" font-size="32" font-weight="800" fill="{col}">{esc(v)}</text>')
        parts.append(f'<text x="{tx + 14}" y="{ty + 84}" class="mono" font-size="8.8" fill="{P["muted"]}" letter-spacing="0.05em">{esc(sub)}</text>')

    # Middle column: Economist-style 12-week commit velocity chart
    cx, cy, cw, ch = 428, 18, 434, 212
    parts.append(f'<rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" fill="{P["panel_alt"]}" stroke="{P["border"]}" stroke-width="1"/>')
    parts.append(f'<text x="{cx + 16}" y="{cy + 24}" class="mono" font-size="9" font-weight="700" fill="{P["muted"]}" letter-spacing="0.09em">WEEKLY VELOCITY · LAST 12 WEEKS</text>')

    # Bucket last 84 days into 12 weeks
    recent = days[-84:]
    weeks: list[int] = []
    for wi in range(12):
        chunk = recent[wi * 7:(wi + 1) * 7]
        weeks.append(sum(d["count"] for d in chunk))
    w_max = max(max(weeks), 1)
    peak_wi = weeks.index(max(weeks))

    chart_x, chart_y, chart_w, chart_h = cx + 22, cy + 48, cw - 44, 128
    # Horizontal gridlines
    for gi in range(4):
        gy = chart_y + gi * (chart_h / 3)
        parts.append(f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x + chart_w}" y2="{gy:.1f}" stroke="{P["border"]}" stroke-width="1"/>')

    bar_gap = 8
    bw = (chart_w - bar_gap * 11) / 12
    trend_pts: list[tuple[float, float]] = []
    for i, val in enumerate(weeks):
        bh = (val / w_max) * (chart_h - 10)
        bx = chart_x + i * (bw + bar_gap)
        by = chart_y + chart_h - bh
        bcol = P["accent"] if i == peak_wi and val > 0 else (P["ash"] if val >= w_max * 0.55 else P["slate"])
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{max(2.0, bh):.1f}" fill="{bcol}"/>')
        trend_pts.append((bx + bw / 2, by))
        # Week label every 2 weeks
        if i % 2 == 0 or i == 11:
            lbl = f"W{i + 1:02d}"
            parts.append(f'<text x="{bx + bw / 2:.1f}" y="{chart_y + chart_h + 18}" text-anchor="middle" class="mono" font-size="8" fill="{P["dim"]}">{lbl}</text>')
        if i == peak_wi and val > 0:
            parts.append(f'<text x="{bx + bw / 2:.1f}" y="{max(chart_y + 8, by - 5):.1f}" text-anchor="middle" class="mono" font-size="8.5" font-weight="700" fill="{P["accent"]}">{val}</text>')

    parts.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in trend_pts)}" fill="none" stroke="{P["text"]}" stroke-width="1.2" opacity="0.55"/>')

    # Right column: Top Languages segmented horizontal bar matrix
    lx, ly, lw, lh = 876, 18, 304, 212
    parts.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" fill="{P["panel_alt"]}" stroke="{P["border"]}" stroke-width="1"/>')
    parts.append(f'<text x="{lx + 16}" y="{ly + 24}" class="mono" font-size="9" font-weight="700" fill="{P["muted"]}" letter-spacing="0.09em">PRIMARY LANGUAGES · BY REPO</text>')

    lang_colors = [P["silver"], P["accent"], P["slate"], "#3B3B4F"]
    # Combined stacked solid bar
    sb_x, sb_y, sb_w, sb_h = lx + 16, ly + 42, lw - 32, 16
    cur_x = sb_x
    for i, (_, pct) in enumerate(meta["languages"]):
        seg_w = sb_w * pct / 100.0
        parts.append(f'<rect x="{cur_x:.1f}" y="{sb_y}" width="{max(2.0, seg_w - 2):.1f}" height="{sb_h}" fill="{lang_colors[i % len(lang_colors)]}"/>')
        cur_x += seg_w

    # Detailed language rows
    for i, (lang, pct) in enumerate(meta["languages"]):
        ry = ly + 82 + i * 27
        col = lang_colors[i % len(lang_colors)]
        parts.append(f'<rect x="{lx + 16}" y="{ry - 8}" width="8" height="8" fill="{col}"/>')
        parts.append(f'<text x="{lx + 32}" y="{ry}" class="sans" font-size="11.5" font-weight="700" fill="{P["text"]}">{esc(lang)}</text>')
        parts.append(f'<text x="{lx + lw - 16}" y="{ry}" text-anchor="end" class="mono" font-size="10.5" fill="{P["muted"]}">{pct}%</text>')
        # Thin baseline bar
        parts.append(f'<rect x="{lx + 16}" y="{ry + 7}" width="{lw - 32}" height="3" fill="{P["bg"]}"/>')
        parts.append(f'<rect x="{lx + 16}" y="{ry + 7}" width="{(lw - 32) * pct / 100:.1f}" height="3" fill="{col}"/>')

    parts.append(
        f'<text x="{lx + 16}" y="{ly + lh - 12}" class="mono" font-size="8.2" fill="{P["dim"]}" letter-spacing="0.06em">'
        f'{meta["public_repos"]} PUBLIC REPOS · {meta["total_stars"]} STARS · SELF-HOSTED</text>'
    )
    return svg_wrap(W, H, "GitHub Telemetry Spec Sheet", "\n".join(parts))


# ---------------------------------------------------------------------------
# 4. Solid Numbered Project Index Cards (project-01..03.svg)
# ---------------------------------------------------------------------------

def render_project_card(
    num: str,
    title: str,
    subtitle: str,
    desc_lines: list[str],
    tags: list[str],
    status: str,
    accent: bool,
    diagram: str,
    status_alert: bool = False,
) -> str:
    W, H = 384, 212
    bar_col = P["accent"] if accent else P["silver"]
    status_col = P["beacon"] if status_alert else P["dim"]
    parts = [
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="{P["panel"]}"/>',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{P["border"]}" stroke-width="1"/>',
        f'<rect x="0" y="0" width="{W}" height="3" fill="{bar_col}"/>',
        # Index + status
        f'<text x="18" y="26" class="mono" font-size="9.5" font-weight="700" fill="{bar_col}" letter-spacing="0.1em">{esc(num)}</text>',
        f'<text x="{W - 18}" y="26" text-anchor="end" class="mono" font-size="8.6" font-weight="700" fill="{status_col}" letter-spacing="0.08em">{esc(status)}</text>',
        f'<line x1="18" y1="36" x2="{W - 18}" y2="36" stroke="{P["border"]}" stroke-width="1"/>',
        # Title + mini geometric icon box on right
        f'<text x="18" y="64" class="sans" font-size="21" font-weight="800" fill="{P["text"]}" letter-spacing="0.01em">{esc(title)}</text>',
        f'<text x="18" y="82" class="mono" font-size="9.5" fill="{P["muted"]}" letter-spacing="0.06em">{esc(subtitle)}</text>',
        f'<rect x="{W - 92}" y="46" width="74" height="44" fill="{P["panel_alt"]}" stroke="{P["border"]}" stroke-width="1"/>',
        diagram,
    ]
    for i, line in enumerate(desc_lines[:3]):
        parts.append(f'<text x="18" y="{112 + i * 18}" class="sans" font-size="11.6" fill="{P["ash"]}">{esc(line)}</text>')

    # Solid flat monochrome tag strip
    tx = 18
    ty = 172
    for tag in tags:
        tw = max(42, len(tag) * 6.5 + 14)
        if tx + tw > W - 18:
            break
        parts.append(f'<rect x="{tx}" y="{ty}" width="{tw:.1f}" height="21" fill="{P["panel_alt"]}" stroke="{P["border"]}" stroke-width="1"/>')
        parts.append(f'<text x="{tx + tw / 2:.1f}" y="{ty + 14}" text-anchor="middle" class="mono" font-size="8.6" fill="{P["silver"]}">{esc(tag)}</text>')
        tx += tw + 6

    return svg_wrap(W, H, f"{num} {title}", "\n".join(parts))


def render_project_cards(statuses: dict[str, tuple[str, bool]]) -> dict[str, str]:
    # Bespoke solid flat mini-diagrams (x: 292..366, y: 46..90)
    diag_face = "\n".join([
        f'<rect x="306" y="54" width="46" height="28" fill="none" stroke="{P["border_hi"]}" stroke-width="1"/>',
        f'<path d="M306,61 L306,54 L313,54 M345,54 L352,54 L352,61 M352,75 L352,82 L345,82 M313,82 L306,82 L306,75" fill="none" stroke="{P["silver"]}" stroke-width="1.3"/>',
        f'<circle cx="321" cy="65" r="2" fill="{P["text"]}"/>',
        f'<circle cx="337" cy="65" r="2" fill="{P["text"]}"/>',
        f'<line x1="322" y1="74" x2="336" y2="74" stroke="{P["ash"]}" stroke-width="1.2"/>',
        f'<circle cx="329" cy="69" r="1.4" fill="{P["accent"]}"/>',
    ])
    diag_elect = "\n".join([
        f'<line x1="308" y1="68" x2="328" y2="57" stroke="{P["border_hi"]}" stroke-width="1.2"/>',
        f'<line x1="308" y1="68" x2="328" y2="79" stroke="{P["border_hi"]}" stroke-width="1.2"/>',
        f'<line x1="328" y1="57" x2="350" y2="68" stroke="{P["accent"]}" stroke-width="1.4"/>',
        f'<line x1="328" y1="79" x2="350" y2="68" stroke="{P["border_hi"]}" stroke-width="1.2"/>',
        f'<circle cx="308" cy="68" r="3.5" fill="{P["silver"]}"/>',
        f'<circle cx="328" cy="57" r="3.5" fill="{P["accent"]}"/>',
        f'<circle cx="328" cy="79" r="3.5" fill="{P["slate"]}"/>',
        f'<circle cx="350" cy="68" r="4" fill="{P["text"]}"/>',
    ])
    diag_quant = "\n".join([
        f'<rect x="303" y="73" width="6" height="10" fill="{P["slate"]}"/>',
        f'<rect x="313" y="67" width="6" height="16" fill="{P["slate"]}"/>',
        f'<rect x="323" y="70" width="6" height="13" fill="{P["ash"]}"/>',
        f'<rect x="333" y="59" width="6" height="24" fill="{P["silver"]}"/>',
        f'<rect x="343" y="63" width="6" height="20" fill="{P["ash"]}"/>',
        f'<rect x="353" y="53" width="6" height="30" fill="{P["accent"]}"/>',
        f'<polyline points="306,72 316,66 326,69 336,58 346,62 356,52" fill="none" stroke="{P["text"]}" stroke-width="1.1"/>',
    ])

    return {
        "project-01.svg": render_project_card(
            "01",
            "AetherFace",
            "SMART ATTENDANCE SYSTEM",
            [
                "Real-time facial recognition using DNN",
                "detection (SSD 300×300), FaceNet vectors,",
                "and live WebRTC camera dashboards.",
            ],
            ["JAVA", "OPENCV", "FACENET", "MYSQL", "WEBRTC"],
            statuses["aetherface"][0],
            False,
            diag_face,
            statuses["aetherface"][1],
        ),
        "project-02.svg": render_project_card(
            "02",
            "ElectIQ",
            "AI ELECTION LEARNING SAAS",
            [
                "Voter education across 6+ nations with",
                "Gemini AI voice assistant, Zod API",
                "validation, Firestore rules, and CI/CD.",
            ],
            ["REACT 19", "GEMINI AI", "FIREBASE", "ZOD"],
            statuses["electiq"][0],
            True,
            diag_elect,
            statuses["electiq"][1],
        ),
        "project-03.svg": render_project_card(
            "03",
            "QuantaCraft",
            "QUANT RESEARCH PLATFORM",
            [
                "Full-stack quantitative analytics built",
                "with Next.js and TypeScript featuring",
                "real-time charts and Vercel deployment.",
            ],
            ["NEXT.JS", "TYPESCRIPT", "TAILWIND", "VERCEL"],
            statuses["quantacraft"][0],
            False,
            diag_quant,
            statuses["quantacraft"][1],
        ),
    }


# ---------------------------------------------------------------------------
# 6. Live Commit Receipt / Colophon Footer (receipt.svg)
# ---------------------------------------------------------------------------

def render_receipt(username: str, stats: dict[str, Any], meta: dict[str, Any]) -> str:
    W, H = 1200, 128
    sha = meta["latest_sha"]
    seed = hashlib.sha256(f"{meta['latest_repo']}:{sha}:{meta['latest_date']}".encode("utf-8")).hexdigest()

    parts = [
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="{P["panel"]}"/>',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{P["border"]}" stroke-width="1"/>',
        f'<rect x="0" y="0" width="4" height="{H}" fill="{P["accent"]}"/>',
        # Dashed receipt top tear line
        f'<line x1="22" y1="30" x2="{W - 22}" y2="30" stroke="{P["border_hi"]}" stroke-width="1" stroke-dasharray="4 4"/>',
        f'<text x="24" y="20" class="mono" font-size="9" font-weight="700" fill="{P["muted"]}" letter-spacing="0.12em">DISPATCH RECEIPT  ·  {esc(username.upper())}</text>',
        f'<text x="{W - 24}" y="20" text-anchor="end" class="mono" font-size="9" fill="{P["dim"]}" letter-spacing="0.08em">SHA {esc(sha.upper())}  ·  {esc(meta["latest_date"])}</text>',
        # Middle commit summary
        f'<text x="24" y="57" class="mono" font-size="9" fill="{P["dim"]}" letter-spacing="0.08em">LATEST REPO</text>',
        f'<text x="24" y="76" class="sans" font-size="16" font-weight="800" fill="{P["text"]}">{esc(meta["latest_repo"])}</text>',
        f'<text x="24" y="99" class="mono" font-size="10.5" fill="{P["ash"]}">“{esc(meta["latest_msg"])}”</text>',
        # Middle numeric column
        f'<line x1="650" y1="42" x2="650" y2="108" stroke="{P["border"]}" stroke-width="1"/>',
        f'<text x="674" y="57" class="mono" font-size="9" fill="{P["dim"]}" letter-spacing="0.08em">CONTRIBUTIONS</text>',
        f'<text x="674" y="79" class="sans" font-size="20" font-weight="800" fill="{P["text"]}">{stats["total"]:,}</text>',
        f'<text x="674" y="99" class="mono" font-size="9" fill="{P["muted"]}">AUTO-REFRESH EVERY 6H</text>',
        # Deterministic barcode derived from commit SHA
        f'<line x1="875" y1="42" x2="875" y2="108" stroke="{P["border"]}" stroke-width="1"/>',
    ]

    bx = 898
    bar_idx = 0
    while bx < W - 30:
        nibble = int(seed[bar_idx % len(seed)], 16)
        bw = 1.6 if nibble < 5 else (3.0 if nibble < 11 else 4.6)
        gap = 2.6 if nibble % 2 == 0 else 4.4
        col = P["accent"] if (bar_idx == 14 or bar_idx == 31) else P["silver"]
        parts.append(f'<rect x="{bx:.1f}" y="46" width="{bw:.1f}" height="46" fill="{col}"/>')
        bx += bw + gap
        bar_idx += 1

    parts.append(f'<text x="898" y="104" class="mono" font-size="8.2" fill="{P["dim"]}" letter-spacing="0.16em">{esc(seed[:20].upper())}</text>')
    return svg_wrap(W, H, "Live Commit Dispatch Receipt", "\n".join(parts))


# ---------------------------------------------------------------------------
# Contribution Calendar Fetching (self-contained, no build_city dependency)
# ---------------------------------------------------------------------------

def fetch_contributions_and_stats(username: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    req = urllib.request.Request(
        f"https://github.com/users/{username}/contributions",
        headers={"User-Agent": "ParthK0-ProfileGen/1.0", "X-Requested-With": "XMLHttpRequest"},
    )
    page = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")

    cells: dict[str, str] = {}
    for tag in re.findall(r"<td[^>]*data-date[^>]*>", page):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        if "id" in attrs and "data-date" in attrs:
            cells[attrs["id"]] = attrs["data-date"]

    by_date: dict[str, int] = {}
    for cid, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>\s*([^<]+)', page):
        if cid in cells:
            m = re.match(r"([\d,]+)\s+contribution", text.strip(), re.IGNORECASE)
            by_date[cells[cid]] = int(m.group(1).replace(",", "")) if m else 0

    if not by_date:
        raise RuntimeError("Could not parse contribution calendar from GitHub.")

    days = [{"date": d, "count": by_date[d]} for d in sorted(by_date)]
    total = sum(d["count"] for d in days)
    active_days = sum(1 for d in days if d["count"] > 0)

    longest = run = 0
    for d in days:
        if d["count"] > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0

    current = 0
    for d in reversed(days):
        if d["count"] > 0:
            current += 1
        else:
            if d is days[-1] and len(days) > 1 and days[-2]["count"] > 0:
                continue
            break

    peak_day = max(days, key=lambda d: (d["count"], d["date"]))
    parsed = dt.date.fromisoformat(peak_day["date"])
    peak_label = f"{parsed.day} {parsed.strftime('%b %Y').upper()}"

    stats = {
        "total": total,
        "active_days": active_days,
        "longest_streak": longest,
        "current_streak": current,
        "peak_date": peak_day["date"],
        "peak_count": peak_day["count"],
        "peak_label": peak_label,
        "latest_date": days[-1]["date"],
        "latest_count": days[-1]["count"],
    }
    return days, stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Generate cohesive Storm City UI profile SVGs.")
    parser.add_argument("--username", default=DEFAULT_USERNAME)
    parser.add_argument("--out-dir", default="dist")
    parser.add_argument("--offline", action="store_true", help="Skip GitHub API calls")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    days, stats = fetch_contributions_and_stats(args.username)
    meta = fetch_github_meta(args.username, token, offline=args.offline)
    statuses = fetch_project_statuses(token, offline=args.offline)

    files: dict[str, str] = {
        "banner.svg": render_banner(args.username, stats, meta),
        "stats.svg": render_stats_sheet(days, stats, meta),
        "receipt.svg": render_receipt(args.username, stats, meta),
        "section-01.svg": render_section_header("01", "PROFILE", "BIO · LINKS"),
        "section-02.svg": render_section_header("02", "TELEMETRY", "SELF-HOSTED · LIVE"),
        "section-03.svg": render_section_header("03", "STORM CITY", "FLAT VIEW · 3D · VISITOR CARS"),
        "section-04.svg": render_section_header("04", "SELECTED WORK", "FEATURED SYSTEMS"),
        "section-05.svg": render_section_header("05", "TECH STACK", "CORE · ML · WEB · OPS"),
        "section-06.svg": render_section_header("06", "DISPATCH", "COMMIT RECEIPT · COLOPHON"),
    }
    files.update(render_project_cards(statuses))

    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")

    print(f"Generated {len(files)} profile SVGs in {out_dir}:")
    print(f"  total={stats['total']} streak={stats['longest_streak']}d peak={stats['peak_count']} ({stats['peak_date']})")
    print(f"  latest_repo={meta['latest_repo']} sha={meta['latest_sha']} langs={meta['languages']}")


if __name__ == "__main__":
    main()
