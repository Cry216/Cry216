"""Fetch Cry216 public GitHub activity & languages and render Geass HUD stats SVGs.

Uses Python standard library only so GitHub Actions executes it with zero
external dependencies. Only queries PUBLIC non-fork repositories owned by
the configured username so private repository data is never exposed.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Cry216")
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
            }
          }
        }
      }
    }
  }
}
"""

LANG_COLORS_DARK = {
    "Python": "#4ade80",
    "HTML": "#f43f5e",
    "TypeScript": "#38bdf8",
    "CSS": "#f5c542",
    "JavaScript": "#fb923c",
    "Shell": "#a78bfa",
    "Rust": "#fb7185",
    "Go Template": "#67e8f9",
}

LANG_COLORS_LIGHT = {
    "Python": "#16a34a",
    "HTML": "#e11d48",
    "TypeScript": "#0284c7",
    "CSS": "#ca8a04",
    "JavaScript": "#ea580c",
    "Shell": "#7c3aed",
    "Rust": "#be123c",
    "Go Template": "#0891b2",
}

THEMES = {
    "dark": {
        "bg_left": "#15070e",
        "bg_mid": "#0c1017",
        "bg_right": "#071610",
        "tile_bg": "#11161f",
        "tile_stroke": "#242c37",
        "divider": "#261b24",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dim": "#64748b",
        "emerald": "#5ce68a",
        "crimson": "#f43f5e",
        "rose": "#fb7185",
        "gold": "#f5c542",
        "bar_bg": "#1a1f29",
        "lang_colors": LANG_COLORS_DARK,
        "other_color": "#94a3b8",
    },
    "light": {
        "bg_left": "#fff1f2",
        "bg_mid": "#ffffff",
        "bg_right": "#ecfdf5",
        "tile_bg": "#ffffff",
        "tile_stroke": "#e2e8f0",
        "divider": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#475569",
        "dim": "#94a3b8",
        "emerald": "#15803d",
        "crimson": "#e11d48",
        "rose": "#be123c",
        "gold": "#b45309",
        "bar_bg": "#e2e8f0",
        "lang_colors": LANG_COLORS_LIGHT,
        "other_color": "#64748b",
    },
}


def fetch_github_stats(username: str, token: str) -> dict:
    payload = json.dumps({
        "query": GRAPHQL_QUERY,
        "variables": {"login": username},
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{username}-profile-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    if body.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {body['errors']}")

    data = body.get("data") or {}
    user = data.get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found in GraphQL response: {username}")

    cal = (user.get("contributionsCollection") or {}).get("contributionCalendar") or {}
    days = [
        day
        for week in (cal.get("weeks") or [])
        if week
        for day in (week.get("contributionDays") or [])
        if day
    ]
    active_days = sum(1 for d in days if int(d.get("contributionCount", 0)) > 0)
    peak_day = max((int(d.get("contributionCount", 0)) for d in days), default=0)

    lang_totals: dict[str, int] = {}
    repos = user.get("repositories") or {}
    for repo in (repos.get("nodes") or []):
        if not repo:
            continue
        for edge in ((repo.get("languages") or {}).get("edges") or []):
            if not edge or not edge.get("node"):
                continue
            name = edge["node"].get("name")
            size = int(edge.get("size", 0))
            if name and size > 0:
                lang_totals[name] = lang_totals.get(name, 0) + size

    sorted_langs = sorted(lang_totals.items(), key=lambda kv: -kv[1])
    total_bytes = sum(v for _, v in sorted_langs) or 1

    top_langs: list[tuple[str, float]] = []
    other_bytes = 0
    for idx, (name, size) in enumerate(sorted_langs):
        if idx < 4:
            top_langs.append((name, size * 100.0 / total_bytes))
        else:
            other_bytes += size
    if other_bytes > 0:
        top_langs.append(("Other", other_bytes * 100.0 / total_bytes))

    return {
        "total_contributions": int(cal.get("totalContributions", 0)),
        "active_days": active_days,
        "public_repos": int(repos.get("totalCount", 0)),
        "peak_day": peak_day,
        "languages": top_langs,
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def render_stats_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    langs = stats["languages"]
    bar_x = 452
    bar_y = 70
    bar_w = 404
    bar_h = 11

    bar_segments = []
    cursor_x = float(bar_x)
    bar_end = float(bar_x + bar_w)
    for idx, (name, pct) in enumerate(langs):
        remaining = max(0.0, bar_end - cursor_x)
        if remaining <= 0.0:
            break
        color = t["lang_colors"].get(name, t["other_color"])
        if idx == len(langs) - 1:
            seg_w = remaining
        else:
            seg_w = min(remaining, max(2.0, bar_w * (pct / 100.0)))
        bar_segments.append(
            f'    <rect x="{cursor_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" fill="{color}" />'
        )
        cursor_x += seg_w

    legend_items = []
    for idx, (name, pct) in enumerate(langs[:6]):
        col = idx % 2
        row = idx // 2
        lx = 452 + col * 206
        ly = 104 + row * 24
        color = t["lang_colors"].get(name, t["other_color"])
        safe_name = html.escape(name)
        pct_str = f"{pct:.1f}%"
        legend_items.append(
            f'  <circle cx="{lx + 5}" cy="{ly - 4}" r="4" fill="{color}" />\n'
            f'  <text x="{lx + 16}" y="{ly}" class="lang-name">{safe_name}</text>\n'
            f'  <text x="{lx + 190}" y="{ly}" text-anchor="end" class="lang-pct">{pct_str}</text>'
        )

    synced = html.escape(stats["synced_date"])
    safe_user = html.escape(USERNAME)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="174" viewBox="0 0 880 174" role="img" aria-label="{safe_user} GitHub activity HUD">
  <defs>
    <linearGradient id="hudBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg_left']}" />
      <stop offset="50%" stop-color="{t['bg_mid']}" />
      <stop offset="100%" stop-color="{t['bg_right']}" />
    </linearGradient>
    <linearGradient id="hudBorder" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['crimson']}" stop-opacity="0.85" />
      <stop offset="50%" stop-color="{t['gold']}" stop-opacity="0.55" />
      <stop offset="100%" stop-color="{t['emerald']}" stop-opacity="0.9" />
    </linearGradient>
    <clipPath id="barClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5.5" />
    </clipPath>
  </defs>
  <style>
    .hdr {{ font: 600 10.5px 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; letter-spacing: 1.5px; }}
    .sync {{ font: 400 10.5px 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace; fill: {t['dim']}; }}
    .kpi-val {{ font: 700 21px 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace; fill: {t['text']}; }}
    .kpi-em {{ fill: {t['emerald']}; }}
    .kpi-cr {{ fill: {t['rose']}; }}
    .kpi-gd {{ fill: {t['gold']}; }}
    .kpi-lbl {{ font: 400 10.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t['muted']}; }}
    .sec-hdr {{ font: 600 10.5px 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; letter-spacing: 1.3px; }}
    .lang-name {{ font: 500 12px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t['text']}; }}
    .lang-pct {{ font: 500 11.5px 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; }}
  </style>

  <rect x="0.5" y="0.5" width="879" height="173" rx="13" fill="url(#hudBg)" stroke="url(#hudBorder)" stroke-width="1.2" />

  <path d="M 12 24 L 12 12 L 24 12" fill="none" stroke="{t['crimson']}" stroke-width="1.6" stroke-linecap="round" />
  <path d="M 856 12 L 868 12 L 868 24" fill="none" stroke="{t['emerald']}" stroke-width="1.6" stroke-linecap="round" />
  <path d="M 12 150 L 12 162 L 24 162" fill="none" stroke="{t['crimson']}" stroke-width="1.6" stroke-linecap="round" opacity="0.7" />
  <path d="M 856 162 L 868 162 L 868 150" fill="none" stroke="{t['emerald']}" stroke-width="1.6" stroke-linecap="round" opacity="0.7" />

  <circle cx="34" cy="24" r="3.5" fill="{t['crimson']}" />
  <text x="46" y="28" class="hdr">ACTIVITY // LIVE TELEMETRY</text>
  <text x="846" y="28" text-anchor="end" class="sync">synced {synced} UTC</text>
  <line x1="24" y1="39" x2="856" y2="39" stroke="{t['divider']}" />

  <rect x="24" y="50" width="186" height="50" rx="8" fill="{t['tile_bg']}" fill-opacity="0.82" stroke="{t['emerald']}" stroke-opacity="0.35" />
  <text x="38" y="75" class="kpi-val kpi-em">{stats['total_contributions']}</text>
  <text x="38" y="91" class="kpi-lbl">contributions (last year)</text>

  <rect x="222" y="50" width="186" height="50" rx="8" fill="{t['tile_bg']}" fill-opacity="0.82" stroke="{t['tile_stroke']}" />
  <text x="236" y="75" class="kpi-val">{stats['active_days']}</text>
  <text x="236" y="91" class="kpi-lbl">active coding days</text>

  <rect x="24" y="110" width="186" height="50" rx="8" fill="{t['tile_bg']}" fill-opacity="0.82" stroke="{t['crimson']}" stroke-opacity="0.35" />
  <text x="38" y="135" class="kpi-val kpi-cr">{stats['public_repos']}</text>
  <text x="38" y="151" class="kpi-lbl">public repositories</text>

  <rect x="222" y="110" width="186" height="50" rx="8" fill="{t['tile_bg']}" fill-opacity="0.82" stroke="{t['gold']}" stroke-opacity="0.35" />
  <text x="236" y="135" class="kpi-val kpi-gd">{stats['peak_day']}</text>
  <text x="236" y="151" class="kpi-lbl">peak day commits</text>

  <line x1="430" y1="50" x2="430" y2="160" stroke="{t['divider']}" />

  <text x="452" y="61" class="sec-hdr">CODEBASE LANGUAGES</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5.5" fill="{t['bar_bg']}" />
  <g clip-path="url(#barClip)">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_items)}
</svg>
"""


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("Missing GITHUB_TOKEN / GH_TOKEN environment variable", file=sys.stderr)
        return 1

    stats = fetch_github_stats(USERNAME, token)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        svg = render_stats_svg(stats, theme)
        out_path = ASSETS_DIR / f"stats-{theme}.svg"
        out_path.write_text(svg, encoding="utf-8", newline="\n")
        print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
