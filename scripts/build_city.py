#!/usr/bin/env python3
"""Build Storm City (animated isometric GitHub contribution SVG) with
Deployment Weather districts and Strike-the-City visitor pins.

Uses pure Python standard library so it runs anywhere with zero installs.
Palette is sampled directly from proflie.png (solid flat colors, no neon).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import math
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_USERNAME = os.environ.get("GH_USERNAME", "ParthK0")

DISTRICTS = [
    {
        "id": "aetherface",
        "label": "AETHERFACE",
        "repo": "ParthK0/FaceRecognitionJavaFX",
        "url": None,
    },
    {
        "id": "electiq",
        "label": "ELECTIQ",
        "repo": "ParthK0/election",
        "url": None,
    },
    {
        "id": "quantacraft",
        "label": "QUANTACRAFT",
        "repo": "ParthK0/Quantacraft",
        "url": "https://quantacraft.vercel.app",
    },
    {
        "id": "forged",
        "label": "FORGED",
        "repo": "ParthK0/forged-tracker",
        "url": None,
    },
    {
        "id": "alphaforge",
        "label": "ALPHAFORGE",
        "repo": "ParthK0/AlphaForge",
        "url": None,
    },
]

# Solid flat palette sampled from proflie.png
PALETTE = {
    "bg": "#0F0F15",
    "sky_band_1": "#14141D",
    "sky_band_2": "#191924",
    "cloud_dark": "#1B1B26",
    "cloud_mid": "#242433",
    "cloud_edge": "#343448",
    "storm_cloud": "#262333",
    "storm_cloud_edge": "#4B384A",
    "base_top": "#181822",
    "base_left": "#12121A",
    "base_right": "#0B0B10",
    "grid_line": "#272736",
    "plot_empty_top": "#1F1F2D",
    "plot_empty_stroke": "#2C2C3E",
    # Building tiers: (top, left, right)
    "tiers": [
        ("#3F3F54", "#2B2B3A", "#1C1C27"),  # level 1
        ("#5D5C76", "#3D3C50", "#272636"),  # level 2
        ("#8B8AA3", "#56556D", "#363547"),  # level 3
        ("#B8B7C9", "#74738C", "#4A4960"),  # level 4
        ("#DDDCE8", "#9695AD", "#605F78"),  # peak day
    ],
    "window_lit": "#E5E4F0",
    "window_soft": "#9C9BB3",
    "window_red": "#D95F76",
    "window_dark": "#1A1A25",
    "bolt_core": "#F5F4FA",
    "bolt_accent": "#DF657D",
    "beacon": "#E2536F",
    "beacon_ring": "#D95F76",
    "text_primary": "#F2F1F7",
    "text_secondary": "#9A99B0",
    "text_muted": "#66657D",
    "panel_bg": "#14141C",
    "panel_alt": "#1A1A25",
    "panel_border": "#2A2A3B",
    "rain": "#3C3C52",
    "rain_storm": "#8A4A5B",
    "status_clear": "#DDDCE8",
    "status_storm": "#E2536F",
    "status_calm": "#8B8AA3",
    "status_unknown": "#5D5C76",
}


# ---------------------------------------------------------------------------
# Data Fetching
# ---------------------------------------------------------------------------

def _http_get(url: str, headers: dict[str, str] | None = None, timeout: int = 12) -> tuple[int, str]:
    req_headers = {"User-Agent": "ParthK0-StormCity/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        body = resp.read().decode("utf-8", "ignore")
        return status, body


def fetch_contributions_graphql(username: str, token: str) -> list[dict[str, Any]] | None:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "ParthK0-StormCity/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data or not data.get("data", {}).get("user"):
        return None
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days: list[dict[str, Any]] = []
    for week in weeks:
        for d in week["contributionDays"]:
            days.append(
                {
                    "date": d["date"],
                    "count": int(d["contributionCount"]),
                    "level": level_map.get(d["contributionLevel"], 0),
                }
            )
    days.sort(key=lambda x: x["date"])
    return days


def fetch_contributions_public(username: str) -> list[dict[str, Any]]:
    _, page = _http_get(
        f"https://github.com/users/{username}/contributions",
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=15,
    )
    # Match td cells with id, data-date, data-level (either order)
    cell_pattern_1 = re.findall(
        r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"[^>]*data-level="(\d)"',
        page,
    )
    cell_pattern_2 = re.findall(
        r'id="(contribution-day-component-[^"]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"',
        page,
    )
    cells: list[tuple[str, str, int]] = []
    if cell_pattern_1:
        cells = [(d, cid, int(lvl)) for d, cid, lvl in cell_pattern_1]
    elif cell_pattern_2:
        cells = [(d, cid, int(lvl)) for cid, d, lvl in cell_pattern_2]
    else:
        raise RuntimeError("Could not parse contribution cells from GitHub public page.")

    tip_map: dict[str, int] = {}
    for cid, tip in re.findall(r'for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)</tool-tip>', page):
        tip_clean = html.unescape(tip).strip()
        if tip_clean.lower().startswith("no contribution"):
            tip_map[cid] = 0
        else:
            m = re.match(r"([\d,]+)\s+contribution", tip_clean, re.IGNORECASE)
            tip_map[cid] = int(m.group(1).replace(",", "")) if m else 0

    days = []
    for date_str, cid, lvl in cells:
        count = tip_map.get(cid, 0)
        if count == 0 and lvl > 0:
            count = lvl  # defensive fallback if tooltip format changes
        days.append({"date": date_str, "count": count, "level": lvl})
    days.sort(key=lambda x: x["date"])
    return days


def fetch_contributions(username: str, token: str | None) -> list[dict[str, Any]]:
    if token:
        try:
            days = fetch_contributions_graphql(username, token)
            if days:
                return days
        except Exception as exc:
            print(f"[warn] GraphQL fetch failed ({exc}); falling back to public page.")
    return fetch_contributions_public(username)


def check_deployment_weather(token: str | None, offline: bool = False) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    api_headers = {"Accept": "application/vnd.github+json"}
    if token:
        api_headers["Authorization"] = f"bearer {token}"

    for d in DISTRICTS:
        entry = {
            "id": d["id"],
            "label": d["label"],
            "repo": d["repo"],
            "url": d["url"],
            "weather": "calm",
            "detail": "NO CI",
        }
        if offline:
            results.append(entry)
            continue

        site_ok: bool | None = None
        site_code: int | None = None
        if d["url"]:
            try:
                status, _ = _http_get(d["url"], headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
                site_code = status
                site_ok = 200 <= status < 400
            except urllib.error.HTTPError as e:
                site_code = e.code
                site_ok = False
            except Exception:
                site_ok = False

        ci_conclusion: str | None = None
        ci_missing = False
        try:
            _, body = _http_get(
                f"https://api.github.com/repos/{d['repo']}/actions/runs?per_page=1",
                headers=api_headers,
                timeout=8,
            )
            data = json.loads(body)
            runs = data.get("workflow_runs") or []
            if runs:
                run = runs[0]
                if run.get("status") == "completed":
                    ci_conclusion = (run.get("conclusion") or "").lower()
                else:
                    ci_conclusion = "running"
            else:
                ci_missing = True
        except urllib.error.HTTPError as e:
            if e.code == 404:
                entry["weather"] = "unknown"
                entry["detail"] = "PRIVATE"
                results.append(entry)
                continue
            ci_missing = True
        except Exception:
            ci_missing = True

        # Combine live site + CI status into district weather
        if site_ok is False or ci_conclusion in {"failure", "timed_out", "action_required"}:
            entry["weather"] = "storm"
            if site_ok is False:
                entry["detail"] = f"DOWN {site_code}" if site_code else "SITE DOWN"
            else:
                entry["detail"] = "CI FAIL"
        elif site_ok is True:
            entry["weather"] = "clear"
            entry["detail"] = f"LIVE {site_code}"
        elif ci_conclusion == "success":
            entry["weather"] = "clear"
            entry["detail"] = "CI PASS"
        elif ci_conclusion == "running":
            entry["weather"] = "calm"
            entry["detail"] = "BUILDING"
        elif ci_missing:
            entry["weather"] = "calm"
            entry["detail"] = "NO CI"
        else:
            entry["weather"] = "calm"
            entry["detail"] = (ci_conclusion or "IDLE").upper()[:9]

        results.append(entry)
    return results


def load_strikes(strikes_path: Path) -> list[dict[str, Any]]:
    if not strikes_path.exists():
        return []
    try:
        data = json.loads(strikes_path.read_text(encoding="utf-8"))
        strikes = data.get("strikes", [])
        if isinstance(strikes, list):
            return strikes
    except Exception as exc:
        print(f"[warn] Could not read strikes file: {exc}")
    return []


# ---------------------------------------------------------------------------
# Stats & Geometry
# ---------------------------------------------------------------------------

def format_date_short(date_str: str) -> str:
    parsed = dt.date.fromisoformat(date_str)
    return f"{parsed.day} {parsed.strftime('%b %Y').upper()}"


def compute_stats(days: list[dict[str, Any]]) -> dict[str, Any]:
    total = sum(d["count"] for d in days)
    active_days = sum(1 for d in days if d["count"] > 0)

    longest = 0
    run = 0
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
            # Allow today with 0 commits if yesterday had commits
            if d is days[-1] and len(days) > 1 and days[-2]["count"] > 0:
                continue
            break

    peak_day = max(days, key=lambda d: (d["count"], d["date"]))
    latest_day = days[-1]
    return {
        "total": total,
        "active_days": active_days,
        "longest_streak": longest,
        "current_streak": current,
        "peak_date": peak_day["date"],
        "peak_count": peak_day["count"],
        "peak_label": format_date_short(peak_day["date"]),
        "latest_date": latest_day["date"],
        "latest_count": latest_day["count"],
    }


def seed_int(key: str) -> int:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16)


def tower_height(count: int, max_count: int) -> float:
    if count <= 0 or max_count <= 0:
        return 0.0
    # Smooth power curve so moderate days form a crisp skyline and peak dominates
    return 11.0 + math.pow(count / max_count, 0.68) * 168.0


def pick_strike_target(strike: dict[str, Any], days_by_date: dict[str, dict[str, Any]], days: list[dict[str, Any]]) -> str:
    target = strike.get("date")
    if target and target in days_by_date:
        return target
    # Deterministic fallback onto an active tower so the pin sits on a real building
    active = [d["date"] for d in days if d["count"] > 0]
    if not active:
        return days[-1]["date"]
    idx = seed_int(f"{strike.get('user', 'visitor')}-{strike.get('timestamp', '')}") % len(active)
    return active[idx]


# ---------------------------------------------------------------------------
# SVG Renderer
# ---------------------------------------------------------------------------

def render_storm_city_svg(
    username: str,
    days: list[dict[str, Any]],
    weather: list[dict[str, Any]],
    strikes: list[dict[str, Any]],
    stats: dict[str, Any],
) -> str:
    W, H = 1200, 620
    # Isometric tile half-dimensions (wide architectural skyline filling canvas)
    tw = 15.6  # half-width per step
    th = 3.35  # half-height per step

    # Build grid coordinates (col = week index 0..N-1, row = Sun=0..Sat=6)
    first_date = dt.date.fromisoformat(days[0]["date"])
    # GitHub calendar weeks start on Sunday (Python weekday: Mon=0..Sun=6 -> (weekday+1)%7)
    first_row = (first_date.weekday() + 1) % 7
    grid_items: list[dict[str, Any]] = []
    days_by_date: dict[str, dict[str, Any]] = {}
    max_col = 0
    for i, d in enumerate(days):
        offset = first_row + i
        col = offset // 7
        row = offset % 7
        max_col = max(max_col, col)
        item = {**d, "col": col, "row": row}
        grid_items.append(item)
        days_by_date[d["date"]] = item

    num_cols = max_col + 1
    num_rows = 7

    # Anchor isometric grid so it fills the canvas horizontally and sits cleanly above bottom bar
    # x = ox + (col - row) * tw ; y = oy + (col + row) * th
    x_left_edge = (-0.85 - (num_rows - 1 + 0.85)) * tw
    x_right_edge = ((num_cols - 1 + 0.85) - (-0.85)) * tw
    ox = W / 2.0 - (x_left_edge + x_right_edge) / 2.0
    oy = 292.0

    def iso(col: float, row: float, z: float = 0.0) -> tuple[float, float]:
        x = ox + (col - row) * tw
        y = oy + (col + row) * th - z
        return x, y

    def pt(x: float, y: float) -> str:
        return f"{x:.1f},{y:.1f}"

    def poly(points: list[tuple[float, float]]) -> str:
        return " ".join(pt(x, y) for x, y in points)

    max_count = max(stats["peak_count"], 1)
    peak_date = stats["peak_date"]
    latest_date = stats["latest_date"]

    # Map strikes to tower dates (keep latest 6 distinct pins on the skyline)
    strike_by_date: dict[str, dict[str, Any]] = {}
    for s in strikes[-12:]:
        tdate = pick_strike_target(s, days_by_date, days)
        strike_by_date[tdate] = s
    if len(strike_by_date) > 6:
        keys = list(strike_by_date.keys())[-6:]
        strike_by_date = {k: strike_by_date[k] for k in keys}

    # District column spans (5 districts across num_cols)
    district_spans: list[tuple[int, int, dict[str, Any]]] = []
    for idx, dist in enumerate(weather):
        c_start = int(round(idx * num_cols / len(weather)))
        c_end = int(round((idx + 1) * num_cols / len(weather))) - 1
        district_spans.append((c_start, max(c_start, c_end), dist))

    parts: list[str] = []
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Storm City contribution skyline for {html.escape(username)}">')

    # CSS animations (solid flat style — crisp opacity/transform transitions, no blur mud)
    parts.append("""<style>
  .title { font-family: ui-sans-serif, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; font-weight: 800; letter-spacing: 0.08em; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }
  @keyframes lightningFlash {
    0%, 2.2% { opacity: 1; }
    3.6%, 72%, 77%, 81%, 100% { opacity: 0; }
    73.2%, 78.2% { opacity: 1; }
    74.8% { opacity: 0.28; }
  }
  @keyframes roofFlash {
    0%, 2.2% { opacity: 0.88; }
    3.6%, 72%, 77%, 81%, 100% { opacity: 0; }
    73.2%, 78.2% { opacity: 0.92; }
  }
  @keyframes skyFlash {
    0%, 2.2% { opacity: 0.08; }
    3.6%, 72%, 77%, 81%, 100% { opacity: 0; }
    73.2%, 78.2% { opacity: 0.13; }
  }
  @keyframes miniBolt {
    0%, 3.0% { opacity: 0.92; }
    4.6%, 84%, 90%, 100% { opacity: 0; }
    85.8%, 88.2% { opacity: 0.95; }
  }
  @keyframes beaconPulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.2; }
  }
  @keyframes ringExpand {
    0% { r: 3.5px; opacity: 0.9; stroke-width: 1.4; }
    100% { r: 16px; opacity: 0; stroke-width: 0.4; }
  }
  @keyframes winFlickerA {
    0%, 42%, 100% { opacity: 1; }
    45%, 52% { opacity: 0.18; }
    54%, 82% { opacity: 0.92; }
    85% { opacity: 0.35; }
  }
  @keyframes winFlickerB {
    0%, 20%, 60%, 100% { opacity: 0.95; }
    24%, 38% { opacity: 0.15; }
    64%, 72% { opacity: 0.4; }
  }
  @keyframes rainFall {
    0% { transform: translate(0px, -18px); opacity: 0; }
    15% { opacity: 0.55; }
    85% { opacity: 0.45; }
    100% { transform: translate(-22px, 110px); opacity: 0; }
  }
  @keyframes cloudDrift {
    0%, 100% { transform: translateX(0px); }
    50% { transform: translateX(18px); }
  }
  .bolt-main { animation: lightningFlash 5.8s linear infinite; }
  .bolt-roof { animation: roofFlash 5.8s linear infinite; }
  .sky-flash { animation: skyFlash 5.8s linear infinite; }
  .bolt-mini { animation: miniBolt 4.7s linear infinite; }
  .beacon-dot { animation: beaconPulse 1.5s ease-in-out infinite; }
  .beacon-ring { animation: ringExpand 1.9s ease-out infinite; }
  .win-a { animation: winFlickerA 6.4s steps(1, end) infinite; }
  .win-b { animation: winFlickerB 8.1s steps(1, end) infinite; }
  .rain-drop { animation: rainFall 2.2s linear infinite; }
  .cloud-drift { animation: cloudDrift 18s ease-in-out infinite; }
</style>""")

    # Background + subtle flat sky bands (solid steps, zero gradients)
    parts.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="{PALETTE["bg"]}"/>')
    parts.append(f'<rect x="0" y="0" width="{W}" height="215" fill="{PALETTE["sky_band_1"]}"/>')
    parts.append(f'<rect x="0" y="215" width="{W}" height="95" fill="{PALETTE["sky_band_2"]}"/>')
    # Solid sky flash veil on lightning strike
    parts.append(f'<rect class="sky-flash" x="0" y="0" width="{W}" height="{H - 86}" fill="{PALETTE["bolt_core"]}"/>')

    # Outer frame border
    parts.append(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{PALETTE["panel_border"]}" stroke-width="1"/>')

    # Subtle solid distant storm horizon silhouette (flat stepped skyline blocks)
    horizon_blocks = [
        (0, 290, 56), (56, 268, 44), (100, 304, 62), (162, 282, 50),
        (988, 294, 54), (1042, 272, 48), (1090, 298, 56), (1146, 280, 54),
    ]
    parts.append('<g opacity="0.5">')
    for hx, hy, hw in horizon_blocks:
        parts.append(f'<rect x="{hx}" y="{hy}" width="{hw}" height="{534 - hy}" fill="#14141D"/>')
    parts.append('</g>')

    # Layered solid geometric cloud silhouettes across the upper sky
    parts.append('<g class="cloud-drift">')
    cloud_shapes = [
        (80, 128, 175, 22, PALETTE["cloud_dark"]),
        (135, 114, 102, 16, PALETTE["cloud_mid"]),
        (330, 104, 220, 24, PALETTE["cloud_dark"]),
        (385, 88, 130, 18, PALETTE["cloud_mid"]),
        (680, 118, 210, 22, PALETTE["cloud_dark"]),
        (735, 102, 120, 18, PALETTE["cloud_mid"]),
        (950, 132, 185, 20, PALETTE["cloud_dark"]),
    ]
    for cx, cy, cw, ch, col in cloud_shapes:
        parts.append(f'<rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="{ch / 2:.1f}" fill="{col}"/>')
    parts.append('</g>')

    # Ambient rain streaks across the sky (flat diagonal lines)
    parts.append('<g>')
    for i in range(34):
        rx = 55 + (i * 33) % (W - 110)
        ry = 128 + (seed_int(f"rain-{i}") % 150)
        rlen = 14 + (seed_int(f"rlen-{i}") % 14)
        delay = -((seed_int(f"rdel-{i}") % 22) / 10.0)
        parts.append(
            f'<line class="rain-drop" x1="{rx}" y1="{ry}" x2="{rx - 4}" y2="{ry + rlen}" '
            f'stroke="{PALETTE["rain"]}" stroke-width="1" style="animation-delay:{delay:.1f}s"/>'
        )
    parts.append('</g>')

    # ------------------------------------------------------------------
    # Isometric Base Slab + Grid
    # ------------------------------------------------------------------
    pad = 0.85
    c_min, c_max = -pad, num_cols - 1 + pad
    r_min, r_max = -pad, num_rows - 1 + pad
    slab_depth = 18.0

    p_top = [iso(c_min, r_min), iso(c_max, r_min), iso(c_max, r_max), iso(c_min, r_max)]
    p_left = [
        iso(c_min, r_max),
        iso(c_max, r_max),
        iso(c_max, r_max, -slab_depth),
        iso(c_min, r_max, -slab_depth),
    ]
    p_right = [
        iso(c_max, r_min),
        iso(c_max, r_max),
        iso(c_max, r_max, -slab_depth),
        iso(c_max, r_min, -slab_depth),
    ]

    parts.append(f'<polygon points="{poly(p_left)}" fill="{PALETTE["base_left"]}" stroke="{PALETTE["grid_line"]}" stroke-width="0.8"/>')
    parts.append(f'<polygon points="{poly(p_right)}" fill="{PALETTE["base_right"]}" stroke="{PALETTE["grid_line"]}" stroke-width="0.8"/>')
    parts.append(f'<polygon points="{poly(p_top)}" fill="{PALETTE["base_top"]}" stroke="{PALETTE["cloud_edge"]}" stroke-width="1"/>')

    # District boundary lines & subtle edge ticks on front-left rim of base slab
    for idx, (c_start, c_end, dist) in enumerate(district_spans):
        if idx > 0:
            a = iso(c_start - 0.5, r_min)
            b = iso(c_start - 0.5, r_max)
            parts.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{PALETTE["cloud_edge"]}" stroke-width="1" stroke-dasharray="3 3"/>')
        mid_c = (c_start + c_end) / 2.0
        tx, ty = iso(mid_c, r_max + 0.15, -slab_depth * 0.58)
        dot_color = {
            "clear": PALETTE["status_clear"],
            "storm": PALETTE["status_storm"],
            "calm": PALETTE["status_calm"],
        }.get(dist["weather"], PALETTE["status_unknown"])
        parts.append(f'<circle cx="{tx - 4:.1f}" cy="{ty + 1:.1f}" r="2.6" fill="{dot_color}"/>')
        lx, ly = iso(mid_c, r_max + 0.9, -slab_depth - 14)
        ly = min(H - 96.0, ly)
        parts.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" class="mono" font-size="8.5" '
            f'fill="{dot_color if dist["weather"] == "storm" else PALETTE["text_muted"]}" letter-spacing="0.06em">{html.escape(dist["label"])}</text>'
        )

    # ------------------------------------------------------------------
    # Draw Towers (Painter's Algorithm: back-to-front by col + row)
    # ------------------------------------------------------------------
    grid_items_sorted = sorted(grid_items, key=lambda x: (x["col"] + x["row"], x["col"], x["row"]))
    peak_roof_center: tuple[float, float] = iso(0, 0, 0)
    peak_spire_top: tuple[float, float] = iso(0, 0, 0)
    peak_top_face: list[tuple[float, float]] = []
    latest_spire_top: tuple[float, float] = iso(0, 0, 0)
    strike_coords: list[tuple[str, dict[str, Any], tuple[float, float]]] = []

    gap = 0.08  # tiny crisp architectural separation between adjacent day plots
    w_step = 0.5 - gap

    for item in grid_items_sorted:
        c, r = item["col"], item["row"]
        cnt = item["count"]
        lvl = item["level"]
        dstr = item["date"]
        is_peak = dstr == peak_date
        is_latest = dstr == latest_date
        is_struck = dstr in strike_by_date

        if cnt <= 0:
            plot_pts = [
                iso(c - w_step, r - w_step),
                iso(c + w_step, r - w_step),
                iso(c + w_step, r + w_step),
                iso(c - w_step, r + w_step),
            ]
            parts.append(f'<polygon points="{poly(plot_pts)}" fill="{PALETTE["plot_empty_top"]}" stroke="{PALETTE["plot_empty_stroke"]}" stroke-width="0.45"/>')
            if is_latest:
                latest_spire_top = iso(c, r, 16)
                bx, by = iso(c, r, 0)
                parts.append(f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{latest_spire_top[0]:.1f}" y2="{latest_spire_top[1]:.1f}" stroke="{PALETTE["text_secondary"]}" stroke-width="1"/>')
            continue

        h = tower_height(cnt, max_count)
        tier_idx = 4 if is_peak else max(0, min(3, lvl - 1))
        col_top, col_left, col_right = PALETTE["tiers"][tier_idx]

        # Base footprint & roof footprint
        p_t = [
            iso(c - w_step, r - w_step, h),
            iso(c + w_step, r - w_step, h),
            iso(c + w_step, r + w_step, h),
            iso(c - w_step, r + w_step, h),
        ]
        p_l = [
            iso(c - w_step, r + w_step, 0),
            iso(c + w_step, r + w_step, 0),
            iso(c + w_step, r + w_step, h),
            iso(c - w_step, r + w_step, h),
        ]
        p_r = [
            iso(c + w_step, r - w_step, 0),
            iso(c + w_step, r + w_step, 0),
            iso(c + w_step, r + w_step, h),
            iso(c + w_step, r - w_step, h),
        ]

        parts.append(f'<polygon points="{poly(p_l)}" fill="{col_left}"/>')
        parts.append(f'<polygon points="{poly(p_r)}" fill="{col_right}"/>')
        parts.append(f'<polygon points="{poly(p_t)}" fill="{col_top}"/>')

        # Subtle crisp vertical edge highlight for architectural readability
        e_top = iso(c + w_step, r + w_step, h)
        e_bot = iso(c + w_step, r + w_step, 0)
        parts.append(f'<line x1="{e_top[0]:.1f}" y1="{e_top[1]:.1f}" x2="{e_bot[0]:.1f}" y2="{e_bot[1]:.1f}" stroke="#0F0F15" stroke-opacity="0.35" stroke-width="0.6"/>')

        # Windows on taller buildings (solid tiny rectangles aligned cleanly on faces)
        if h >= 28:
            rows_w = min(14, max(1, int((h - 10) / 11)))
            for wi in range(rows_w):
                wz = 6.0 + wi * 10.5
                if wz + 4.5 > h:
                    break
                # Left face windows (2 columns across c)
                for wc in (-0.20, 0.14):
                    whash = seed_int(f"{dstr}-L-{wi}-{wc}")
                    if whash % 5 in (0, 1):
                        continue
                    w_fill = PALETTE["window_red"] if (is_struck and wi % 3 == 0) or (whash % 29 == 0) else (
                        PALETTE["window_lit"] if whash % 3 == 0 else PALETTE["window_soft"]
                    )
                    cls = ""
                    style_attr = ""
                    if whash % 11 == 0:
                        cls = ' class="win-a"'
                        style_attr = f' style="animation-delay:{(whash % 60) / 10.0:.1f}s"'
                    elif whash % 13 == 0:
                        cls = ' class="win-b"'
                        style_attr = f' style="animation-delay:{(whash % 70) / 10.0:.1f}s"'
                    wx0, wy0 = iso(c + wc - 0.08, r + w_step, wz)
                    wx1, wy1 = iso(c + wc + 0.09, r + w_step, wz)
                    wx2, wy2 = iso(c + wc + 0.09, r + w_step, wz + 3.6)
                    wx3, wy3 = iso(c + wc - 0.08, r + w_step, wz + 3.6)
                    parts.append(f'<polygon{cls}{style_attr} points="{wx0:.1f},{wy0:.1f} {wx1:.1f},{wy1:.1f} {wx2:.1f},{wy2:.1f} {wx3:.1f},{wy3:.1f}" fill="{w_fill}"/>')
                # Right face windows (dimmer depth side)
                for wr in (-0.18, 0.16):
                    whash = seed_int(f"{dstr}-R-{wi}-{wr}")
                    if whash % 3 != 0:
                        continue
                    wx0, wy0 = iso(c + w_step, r + wr - 0.08, wz)
                    wx1, wy1 = iso(c + w_step, r + wr + 0.09, wz)
                    wx2, wy2 = iso(c + w_step, r + wr + 0.09, wz + 3.4)
                    wx3, wy3 = iso(c + w_step, r + wr - 0.08, wz + 3.4)
                    parts.append(f'<polygon points="{wx0:.1f},{wy0:.1f} {wx1:.1f},{wy1:.1f} {wx2:.1f},{wy2:.1f} {wx3:.1f},{wy3:.1f}" fill="{PALETTE["window_soft"]}" opacity="0.68"/>')

        # Stepped penthouse crown for tall towers
        roof_z = h
        if h >= 72 or is_peak:
            cw = w_step * 0.62
            ch = 11.0 if is_peak else 7.0
            c_t = [iso(c - cw, r - cw, h + ch), iso(c + cw, r - cw, h + ch), iso(c + cw, r + cw, h + ch), iso(c - cw, r + cw, h + ch)]
            c_l = [iso(c - cw, r + cw, h), iso(c + cw, r + cw, h), iso(c + cw, r + cw, h + ch), iso(c - cw, r + cw, h + ch)]
            c_r = [iso(c + cw, r - cw, h), iso(c + cw, r + cw, h), iso(c + cw, r + cw, h + ch), iso(c + cw, r - cw, h + ch)]
            parts.append(f'<polygon points="{poly(c_l)}" fill="{col_left}"/>')
            parts.append(f'<polygon points="{poly(c_r)}" fill="{col_right}"/>')
            parts.append(f'<polygon points="{poly(c_t)}" fill="{col_top}"/>')
            roof_z = h + ch
            if is_peak:
                peak_top_face = c_t

        if is_peak:
            spire_h = 26.0
            base_c = iso(c, r, roof_z)
            tip_c = iso(c, r, roof_z + spire_h)
            parts.append(f'<line x1="{base_c[0]:.1f}" y1="{base_c[1]:.1f}" x2="{tip_c[0]:.1f}" y2="{tip_c[1]:.1f}" stroke="{PALETTE["bolt_core"]}" stroke-width="1.6"/>')
            parts.append(f'<circle cx="{tip_c[0]:.1f}" cy="{tip_c[1]:.1f}" r="2.2" fill="{PALETTE["bolt_accent"]}"/>')
            peak_roof_center = base_c
            peak_spire_top = tip_c
            if not peak_top_face:
                peak_top_face = p_t

        if is_latest:
            rod_base = iso(c, r, roof_z)
            latest_spire_top = iso(c, r, roof_z + 18.0)
            parts.append(f'<line x1="{rod_base[0]:.1f}" y1="{rod_base[1]:.1f}" x2="{latest_spire_top[0]:.1f}" y2="{latest_spire_top[1]:.1f}" stroke="{PALETTE["text_secondary"]}" stroke-width="1.1"/>')

        if is_struck:
            strike_coords.append((dstr, strike_by_date[dstr], iso(c, r, roof_z)))

    # ------------------------------------------------------------------
    # District Storm Clouds Overhead (for failing/storm districts!)
    # ------------------------------------------------------------------
    for idx, (c_start, c_end, dist) in enumerate(district_spans):
        if dist["weather"] != "storm":
            continue
        mid_c = (c_start + c_end) / 2.0
        scx, scy = iso(mid_c, 2.0, 200)
        # Keep storm cloud well clear of peak spire if peak sits inside this district
        if abs(scx - peak_spire_top[0]) < 115:
            scx = peak_spire_top[0] - 115 if peak_spire_top[0] > 260 else peak_spire_top[0] + 130
        scy = max(124.0, min(195.0, scy))
        # Flat layered dark storm cloud + rose-crimson edge bar
        parts.append('<g>')
        parts.append(f'<rect x="{scx - 52:.1f}" y="{scy:.1f}" width="104" height="16" rx="8" fill="{PALETTE["storm_cloud"]}" stroke="{PALETTE["storm_cloud_edge"]}" stroke-width="1"/>')
        parts.append(f'<rect x="{scx - 32:.1f}" y="{scy - 12:.1f}" width="64" height="16" rx="8" fill="{PALETTE["storm_cloud"]}" stroke="{PALETTE["storm_cloud_edge"]}" stroke-width="1"/>')
        # Mini crimson rain lines beneath storm district cloud
        for rx_off in (-30, -14, 2, 18, 34):
            parts.append(
                f'<line class="rain-drop" x1="{scx + rx_off:.1f}" y1="{scy + 18:.1f}" '
                f'x2="{scx + rx_off - 4:.1f}" y2="{scy + 34:.1f}" stroke="{PALETTE["rain_storm"]}" '
                f'stroke-width="1.1" style="animation-delay:{-(rx_off % 10) / 10.0:.1f}s"/>'
            )
        # Mini bolt flickering under storm district cloud
        mb = f"{scx:.1f},{scy + 16:.1f} {scx - 7:.1f},{scy + 34:.1f} {scx + 1:.1f},{scy + 36:.1f} {scx - 9:.1f},{scy + 64:.1f}"
        parts.append(f'<polyline class="bolt-mini" points="{mb}" fill="none" stroke="{PALETTE["bolt_accent"]}" stroke-width="2" stroke-linejoin="miter"/>')
        parts.append(
            f'<rect x="{scx - 42:.1f}" y="{scy - 31:.1f}" width="84" height="15" fill="{PALETTE["panel_bg"]}" stroke="{PALETTE["status_storm"]}" stroke-width="0.9"/>'
            f'<text x="{scx:.1f}" y="{scy - 20.5:.1f}" text-anchor="middle" class="mono" font-size="8.2" font-weight="700" fill="{PALETTE["status_storm"]}">{html.escape(dist["label"])} !</text>'
        )
        parts.append('</g>')

    # ------------------------------------------------------------------
    # Main Lightning Strike on Peak Contribution Day (monotonic downward)
    # ------------------------------------------------------------------
    px, py = peak_spire_top
    bolt_top_y = max(14.0, py - 140.0)
    span_y = max(48.0, py - bolt_top_y)

    def bpt(dx: float, frac: float) -> tuple[float, float]:
        return (px + dx, bolt_top_y + span_y * frac)

    main_bolt = [
        bpt(30, 0.00),
        bpt(6, 0.22),
        bpt(20, 0.27),
        bpt(-10, 0.52),
        bpt(8, 0.57),
        bpt(-12, 0.80),
        bpt(5, 0.84),
        bpt(0, 1.00),
    ]
    branch_bolt = [
        bpt(-10, 0.52),
        bpt(-32, 0.68),
        bpt(-22, 0.72),
        bpt(-40, 0.88),
    ]
    branch_right = [
        bpt(6, 0.22),
        bpt(30, 0.36),
        bpt(22, 0.42),
        bpt(38, 0.54),
    ]
    parts.append('<g class="bolt-main">')
    parts.append(f'<polyline points="{poly(main_bolt)}" fill="none" stroke="{PALETTE["bolt_accent"]}" stroke-width="4.6" stroke-linejoin="miter" stroke-linecap="square"/>')
    parts.append(f'<polyline points="{poly(main_bolt)}" fill="none" stroke="{PALETTE["bolt_core"]}" stroke-width="2.0" stroke-linejoin="miter" stroke-linecap="square"/>')
    parts.append(f'<polyline points="{poly(branch_bolt)}" fill="none" stroke="{PALETTE["bolt_accent"]}" stroke-width="2.2" stroke-linejoin="miter"/>')
    parts.append(f'<polyline points="{poly(branch_bolt)}" fill="none" stroke="{PALETTE["bolt_core"]}" stroke-width="1.0" stroke-linejoin="miter"/>')
    parts.append(f'<polyline points="{poly(branch_right)}" fill="none" stroke="{PALETTE["bolt_accent"]}" stroke-width="1.8" stroke-linejoin="miter"/>')
    parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.0" fill="{PALETTE["bolt_core"]}"/>')
    parts.append('</g>')

    # Crisp roof flash polygon on peak day
    if peak_top_face:
        parts.append(f'<polygon class="bolt-roof" points="{poly(peak_top_face)}" fill="{PALETTE["bolt_core"]}"/>')

    # Small static peak-day label tag (placed cleanly right of bolt with generous spacing)
    tag_x = min(W - 180, max(30, px + 58))
    tag_y = max(124, py + 22)
    parts.append(f'<line x1="{px + 3:.1f}" y1="{py:.1f}" x2="{tag_x:.1f}" y2="{tag_y:.1f}" stroke="{PALETTE["text_muted"]}" stroke-width="0.9"/>')
    parts.append(f'<rect x="{tag_x:.1f}" y="{tag_y - 12:.1f}" width="144" height="22" fill="{PALETTE["panel_bg"]}" stroke="{PALETTE["cloud_edge"]}" stroke-width="1"/>')
    parts.append(f'<rect x="{tag_x:.1f}" y="{tag_y - 12:.1f}" width="3" height="22" fill="{PALETTE["bolt_accent"]}"/>')
    parts.append(f'<text x="{tag_x + 10:.1f}" y="{tag_y + 2:.1f}" class="mono" font-size="9.5" font-weight="700" fill="{PALETTE["text_primary"]}">PEAK {stats["peak_count"]} · {html.escape(stats["peak_label"])}</text>')

    # ------------------------------------------------------------------
    # Blinking Red Beacon on Latest Day Tower
    # ------------------------------------------------------------------
    lx, ly = latest_spire_top
    parts.append(f'<circle class="beacon-ring" cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="none" stroke="{PALETTE["beacon_ring"]}" stroke-width="1.2"/>')
    parts.append(f'<circle class="beacon-dot" cx="{lx:.1f}" cy="{ly:.1f}" r="3.4" fill="{PALETTE["beacon"]}"/>')
    parts.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="1.3" fill="{PALETTE["bolt_core"]}"/>')

    # ------------------------------------------------------------------
    # Visitor Strike Pins (from data/strikes.json)
    # ------------------------------------------------------------------
    for s_idx, (s_date, strike, (sx, sy)) in enumerate(strike_coords):
        uname = str(strike.get("user", "visitor")).lstrip("@")[:18]
        label = f"@{uname}"
        tag_w = max(56, len(label) * 6.4 + 14)
        pin_y = max(92.0, sy - 34.0 - (s_idx % 2) * 18.0)
        parts.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{sx:.1f}" y2="{pin_y + 10:.1f}" stroke="{PALETTE["beacon"]}" stroke-width="1.1"/>')
        parts.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="2.2" fill="{PALETTE["beacon"]}"/>')
        parts.append(f'<rect x="{sx - tag_w / 2:.1f}" y="{pin_y - 8:.1f}" width="{tag_w:.1f}" height="17" fill="{PALETTE["panel_bg"]}" stroke="{PALETTE["beacon"]}" stroke-width="1"/>')
        parts.append(f'<text x="{sx:.1f}" y="{pin_y + 3.5:.1f}" text-anchor="middle" class="mono" font-size="9" font-weight="700" fill="{PALETTE["text_primary"]}">{html.escape(label)}</text>')

    # ------------------------------------------------------------------
    # Top HUD (Solid Flat Editorial Blocks)
    # ------------------------------------------------------------------
    # Left Title Block
    parts.append(f'<rect x="28" y="24" width="4" height="44" fill="{PALETTE["beacon"]}"/>')
    parts.append(f'<text x="44" y="48" class="title" font-size="25" fill="{PALETTE["text_primary"]}">STORM CITY</text>')
    parts.append(
        f'<text x="44" y="65" class="mono" font-size="10.5" fill="{PALETTE["text_secondary"]}" letter-spacing="0.06em">'
        f'{html.escape(username.upper())} · 365-DAY CONTRIBUTION SKYLINE</text>'
    )

    # Right Stat Strip (3 solid flat tiles)
    stat_cards = [
        ("CONTRIBUTIONS", f'{stats["total"]:,}', PALETTE["text_primary"]),
        ("LONGEST STREAK", f'{stats["longest_streak"]}D', PALETTE["text_primary"]),
        ("BIGGEST DAY", f'{stats["peak_count"]}', PALETTE["bolt_accent"]),
    ]
    card_w = 132
    card_gap = 8
    start_x = W - 28 - (card_w * len(stat_cards) + card_gap * (len(stat_cards) - 1))
    for i, (s_label, s_val, s_col) in enumerate(stat_cards):
        cx = start_x + i * (card_w + card_gap)
        parts.append(f'<rect x="{cx}" y="24" width="{card_w}" height="46" fill="{PALETTE["panel_bg"]}" stroke="{PALETTE["panel_border"]}" stroke-width="1"/>')
        parts.append(f'<text x="{cx + 12}" y="40" class="mono" font-size="8.2" fill="{PALETTE["text_muted"]}" letter-spacing="0.08em">{s_label}</text>')
        parts.append(f'<text x="{cx + 12}" y="60" class="title" font-size="19" fill="{s_col}" letter-spacing="0.02em">{s_val}</text>')

    # ------------------------------------------------------------------
    # Bottom Bar: Deployment Weather Districts + Strikes Ticker
    # ------------------------------------------------------------------
    bar_y = H - 86
    parts.append(f'<rect x="0" y="{bar_y}" width="{W}" height="86" fill="{PALETTE["panel_bg"]}"/>')
    parts.append(f'<line x1="0" y1="{bar_y}" x2="{W}" y2="{bar_y}" stroke="{PALETTE["panel_border"]}" stroke-width="1"/>')

    # Header row inside bottom bar
    parts.append(f'<text x="28" y="{bar_y + 20}" class="mono" font-size="8.8" font-weight="700" fill="{PALETTE["text_muted"]}" letter-spacing="0.1em">DEPLOYMENT WEATHER · DISTRICTS</text>')

    strike_count = len(strikes)
    if strike_count > 0:
        last_user = str(strikes[-1].get("user", "visitor")).lstrip("@")
        strike_msg = f"STRIKES: {strike_count} · LAST @{last_user}"
    else:
        strike_msg = "STRIKES: 0 · OPEN AN ISSUE TO HIT A TOWER"
    parts.append(
        f'<text x="{W - 28}" y="{bar_y + 20}" text-anchor="end" class="mono" font-size="8.8" '
        f'fill="{PALETTE["beacon"] if strike_count > 0 else PALETTE["text_secondary"]}" letter-spacing="0.05em">{html.escape(strike_msg)}</text>'
    )

    # 5 equal solid district status boxes
    box_y = bar_y + 30
    box_h = 36
    inner_w = W - 56
    d_gap = 10
    d_w = (inner_w - d_gap * (len(weather) - 1)) / len(weather)

    for idx, dist in enumerate(weather):
        dx = 28 + idx * (d_w + d_gap)
        w_state = dist["weather"]
        accent = {
            "clear": PALETTE["status_clear"],
            "storm": PALETTE["status_storm"],
            "calm": PALETTE["status_calm"],
        }.get(w_state, PALETTE["status_unknown"])
        state_word = w_state.upper()
        parts.append(
            f'<rect x="{dx:.1f}" y="{box_y}" width="{d_w:.1f}" height="{box_h}" '
            f'fill="{PALETTE["panel_alt"]}" stroke="{accent if w_state == "storm" else PALETTE["panel_border"]}" stroke-width="1"/>'
        )
        parts.append(f'<rect x="{dx:.1f}" y="{box_y}" width="3" height="{box_h}" fill="{accent}"/>')

        # Crisp flat weather glyph
        gx = dx + 18
        gy = box_y + box_h / 2
        if w_state == "clear":
            parts.append(f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="5.5" fill="{accent}"/>')
        elif w_state == "storm":
            parts.append(f'<rect x="{gx - 7:.1f}" y="{gy - 5:.1f}" width="14" height="6" rx="3" fill="{accent}"/>')
            parts.append(f'<polyline points="{gx + 1:.1f},{gy + 1:.1f} {gx - 3:.1f},{gy + 6:.1f} {gx + 1:.1f},{gy + 6:.1f} {gx - 2:.1f},{gy + 10:.1f}" fill="none" stroke="{PALETTE["bolt_core"]}" stroke-width="1.3"/>')
        elif w_state == "calm":
            parts.append(f'<rect x="{gx - 7:.1f}" y="{gy - 2:.1f}" width="14" height="5" rx="2.5" fill="{accent}"/>')
        else:
            parts.append(f'<rect x="{gx - 4:.1f}" y="{gy - 4:.1f}" width="8" height="8" fill="none" stroke="{accent}" stroke-width="1.3"/>')

        parts.append(
            f'<text x="{dx + 33:.1f}" y="{box_y + 15}" class="title" font-size="10.5" fill="{PALETTE["text_primary"]}" letter-spacing="0.06em">{html.escape(dist["label"])}</text>'
        )
        parts.append(
            f'<text x="{dx + 33:.1f}" y="{box_y + 28}" class="mono" font-size="8.6" fill="{accent}" letter-spacing="0.04em">{state_word} · {html.escape(dist["detail"])}</text>'
        )

    # Tiny legend & update stamp at very bottom
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parts.append(
        f'<text x="28" y="{H - 7}" class="mono" font-size="7.6" fill="{PALETTE["text_muted"]}" letter-spacing="0.06em">'
        f'LIGHTNING = PEAK DAY · RED BEACON = LATEST ({html.escape(stats["latest_date"])}) · CURRENT STREAK {stats["current_streak"]}D</text>'
    )
    parts.append(
        f'<text x="{W - 28}" y="{H - 7}" text-anchor="end" class="mono" font-size="7.6" fill="{PALETTE["text_muted"]}" letter-spacing="0.06em">'
        f'UPDATED {stamp}</text>'
    )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Build Storm City SVG from GitHub contributions.")
    parser.add_argument("--username", default=DEFAULT_USERNAME, help="GitHub username")
    parser.add_argument("--out-dir", default="dist", help="Output directory for city.svg and city-stats.json")
    parser.add_argument("--strikes-file", default="data/strikes.json", help="Path to visitor strikes JSON")
    parser.add_argument("--offline-weather", action="store_true", help="Skip live deployment weather checks")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    days = fetch_contributions(args.username, token)
    if not days:
        raise RuntimeError("No contribution days returned.")

    stats = compute_stats(days)
    weather = check_deployment_weather(token, offline=args.offline_weather)
    strikes = load_strikes(Path(args.strikes_file))

    svg = render_storm_city_svg(args.username, days, weather, strikes, stats)
    svg_path = out_dir / "city.svg"
    svg_path.write_text(svg, encoding="utf-8")

    summary = {
        "username": args.username,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "stats": stats,
        "weather": weather,
        "strikes_count": len(strikes),
    }
    (out_dir / "city-stats.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Export full city dataset for the interactive 3D viewer (both JSON and JS for file:// support)
    first_date = dt.date.fromisoformat(days[0]["date"])
    first_row = (first_date.weekday() + 1) % 7
    days_by_date = {d["date"]: d for d in days}
    enriched_days = []
    max_col = 0
    for i, d in enumerate(days):
        offset = first_row + i
        col = offset // 7
        row = offset % 7
        max_col = max(max_col, col)
        enriched_days.append({**d, "col": col, "row": row})
    resolved_strikes = []
    for s in strikes[-12:]:
        tdate = pick_strike_target(s, days_by_date, days)
        resolved_strikes.append({**s, "target_date": tdate})
    city_data = {
        "username": args.username,
        "generated_at": summary["generated_at"],
        "num_cols": max_col + 1,
        "num_rows": 7,
        "stats": stats,
        "weather": weather,
        "strikes": resolved_strikes,
        "days": enriched_days,
    }
    city_json = json.dumps(city_data)
    (out_dir / "city-data.json").write_text(city_json + "\n", encoding="utf-8")
    (out_dir / "city-data.js").write_text(f"window.__STORM_CITY_DATA__ = {city_json};\n", encoding="utf-8")

    print(
        f"Built {svg_path}: {stats['total']} contributions, "
        f"{stats['longest_streak']}d longest streak, "
        f"peak {stats['peak_count']} on {stats['peak_date']}, "
        f"{len(strikes)} visitor strikes."
    )
    for d in weather:
        print(f"  District {d['label']:12s}: {d['weather']:7s} ({d['detail']})")


if __name__ == "__main__":
    main()
