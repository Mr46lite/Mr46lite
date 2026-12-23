#!/usr/bin/env python3
"""Regenerates the Holo Card SVGs for a GitHub profile README using the GitHub GraphQL API.

Runs with zero external dependencies (Python 3 standard library only).
"""

import collections
import datetime
import html
import json
import os
import re
import sys
import textwrap
import urllib.parse
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "Mr46lite"
DISPLAY_NAME = os.environ.get("DISPLAY_NAME", "").strip()
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(REPO_ROOT, "assets")
README_PATH = os.path.join(REPO_ROOT, "README.md")

FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
MONO = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"

HOLO_DEFS = """
  <defs>
    <linearGradient id="holoBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#a855f7">
        <animate attributeName="stop-color" values="#a855f7;#22d3ee;#ec4899;#a855f7" dur="8s" repeatCount="indefinite"/>
      </stop>
      <stop offset="35%" stop-color="#22d3ee">
        <animate attributeName="stop-color" values="#22d3ee;#34d399;#a855f7;#22d3ee" dur="8s" repeatCount="indefinite"/>
      </stop>
      <stop offset="70%" stop-color="#34d399">
        <animate attributeName="stop-color" values="#34d399;#ec4899;#22d3ee;#34d399" dur="8s" repeatCount="indefinite"/>
      </stop>
      <stop offset="100%" stop-color="#ec4899">
        <animate attributeName="stop-color" values="#ec4899;#a855f7;#34d399;#ec4899" dur="8s" repeatCount="indefinite"/>
      </stop>
    </linearGradient>
    <linearGradient id="foilSheen" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.06"/>
      <stop offset="50%" stop-color="#22d3ee" stop-opacity="0.03"/>
      <stop offset="100%" stop-color="#ec4899" stop-opacity="0.06"/>
    </linearGradient>
    <linearGradient id="cardBg" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#111322"/>
      <stop offset="100%" stop-color="#0b0c15"/>
    </linearGradient>
  </defs>
"""

LANG_META = {
    "TypeScript": ("TS", "#3178c6", "#ffffff", "#3b82f6"),
    "JavaScript": ("JS", "#facc15", "#0f172a", "#facc15"),
    "Python":     ("PY", "#3b82f6", "#ffffff", "#38bdf8"),
    "HTML":       ("HT", "#e34f26", "#ffffff", "#ef4444"),
    "CSS":        ("CS", "#a855f7", "#ffffff", "#c084fc"),
    "C":          ("C",  "#64748b", "#ffffff", "#94a3b8"),
    "C++":        ("C+", "#f34b7d", "#ffffff", "#f472b6"),
    "C#":         ("C#", "#178600", "#ffffff", "#4ade80"),
    "Java":       ("JV", "#b07219", "#ffffff", "#f59e0b"),
    "Go":         ("GO", "#00add8", "#ffffff", "#22d3ee"),
    "Rust":       ("RS", "#dea584", "#0f172a", "#fb923c"),
    "Shell":      ("SH", "#22c55e", "#0f172a", "#4ade80"),
    "Jupyter Notebook": ("NB", "#da5b0b", "#ffffff", "#fb923c"),
}

LEVEL_COLORS = {
    "NONE": "#181b2e",
    "FIRST_QUARTILE": "#4c1d95",
    "SECOND_QUARTILE": "#6d28d9",
    "THIRD_QUARTILE": "#22d3ee",
    "FOURTH_QUARTILE": "#34d399",
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    name
    bio
    createdAt
    followers { totalCount }
    pinnedItems(first: 4, types: REPOSITORY) {
      nodes {
        ... on Repository {
          name
          description
          url
          homepageUrl
          isEmpty
          updatedAt
          stargazerCount
          forkCount
          primaryLanguage { name color }
        }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        description
        url
        homepageUrl
        isEmpty
        updatedAt
        stargazerCount
        forkCount
        primaryLanguage { name color }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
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


def fetch_github_data(username: str, token: str) -> dict:
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required to query the GitHub GraphQL API.")
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{username}-holo-card-updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    user = data.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user '{username}' not found.")
    return user


def identicon_svg(x: float, y: float, size: float) -> str:
    cell = size / 5.0
    grid = [
        [1, 0, 0, 0, 1],
        [1, 0, 0, 0, 1],
        [1, 0, 1, 0, 1],
        [1, 1, 0, 1, 1],
        [0, 0, 0, 0, 0],
    ]
    rects = []
    for r in range(5):
        for c in range(5):
            if grid[r][c]:
                rx = x + c * cell
                ry = y + r * cell
                rects.append(
                    f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{cell+0.4:.1f}" height="{cell+0.4:.1f}" fill="#c05c7e"/>'
                )
    return "\n    ".join(rects)


def get_lang_meta(lang_name: str, fallback_color: str | None = None):
    if lang_name in LANG_META:
        return LANG_META[lang_name]
    code = (lang_name[:2] if lang_name else "??").upper()
    col = fallback_color or "#6366f1"
    return (code, col, "#ffffff", col)


def format_homepage_host(url: str | None) -> str:
    if not url:
        return ""
    parsed = urllib.parse.urlparse(url.strip())
    host = parsed.netloc or parsed.path
    return host.removeprefix("www.").rstrip("/")


def wrap_two_lines(text: str, width: int, fallback: str = "Explore source on GitHub.") -> tuple[str, str]:
    clean = " ".join((text or "").split())
    if not clean:
        clean = fallback
    lines = textwrap.wrap(clean, width=width)
    if not lines:
        return ("", "")
    if len(lines) == 1:
        return (lines[0], "")
    second = lines[1]
    if len(lines) > 2:
        second = second[: max(0, width - 3)].rstrip() + "..."
    return (lines[0], second)


def select_featured_repos(user: dict, login: str) -> list[dict]:
    """Prefer pinned repositories, then backfill with substantive public repos."""
    pinned = [
        r for r in (user.get("pinnedItems", {}).get("nodes") or [])
        if r and r.get("name", "").lower() != login.lower()
    ]
    seen = {r["name"].lower() for r in pinned}
    featured = list(pinned[:4])

    if len(featured) < 4:
        repo_nodes = user.get("repositories", {}).get("nodes") or []
        candidates = []
        for r in repo_nodes:
            rname = r.get("name", "")
            if not rname or rname.lower() == login.lower() or rname.lower() in seen:
                continue
            has_substance = (
                not r.get("isEmpty", False)
                and (r.get("primaryLanguage") or r.get("description") or r.get("homepageUrl"))
            )
            if has_substance:
                candidates.append(r)

        candidates.sort(
            key=lambda r: (
                1 if r.get("homepageUrl") else 0,
                r.get("stargazerCount", 0),
                r.get("updatedAt") or "",
            ),
            reverse=True,
        )
        for r in candidates:
            if len(featured) >= 4:
                break
            featured.append(r)
            seen.add(r["name"].lower())

    return featured


def compute_streaks(weeks: list) -> tuple[int, int]:
    days = []
    for w in weeks:
        days.extend(w.get("contributionDays", []))
    days.sort(key=lambda d: d["date"])

    best = 0
    run = 0
    for d in days:
        if d["contributionCount"] > 0:
            run += 1
            best = max(best, run)
        else:
            run = 0

    today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    idx = len(days) - 1
    if idx >= 0 and days[idx]["date"] == today_str and days[idx]["contributionCount"] == 0:
        idx -= 1
    current = 0
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        current += 1
        idx -= 1
    return current, best


def plural(n: int, word: str, plural_word: str | None = None) -> str:
    if n == 1:
        return f"1 {word}"
    return f"{n} {plural_word or word + 's'}"


def build_svgs(user: dict) -> list[dict]:
    login = user["login"]
    name = DISPLAY_NAME or user.get("name") or login
    bio = user.get("bio") or "Building and learning on GitHub."
    since_year = (user.get("createdAt") or "2026")[:4]
    current_year = str(datetime.datetime.now(datetime.timezone.utc).year)

    repo_nodes = user.get("repositories", {}).get("nodes", [])
    substantive_repos = [
        r for r in repo_nodes
        if r.get("name", "").lower() != login.lower()
        and not r.get("isEmpty", False)
        and (r.get("primaryLanguage") or r.get("description") or r.get("homepageUrl"))
    ]
    total_repos = len(substantive_repos) or user.get("repositories", {}).get("totalCount", len(repo_nodes))
    total_stars = sum(r.get("stargazerCount", 0) for r in repo_nodes)

    # Aggregate language bytes across owned public repos
    lang_bytes = collections.Counter()
    lang_colors = {}
    for r in repo_nodes:
        for edge in r.get("languages", {}).get("edges", []):
            lname = edge["node"]["name"]
            lang_bytes[lname] += edge["size"]
            if edge["node"].get("color"):
                lang_colors[lname] = edge["node"]["color"]

    total_bytes = sum(lang_bytes.values()) or 1
    num_languages = len(lang_bytes)
    top_langs = []
    for lname, size in lang_bytes.most_common(5):
        pct = max(1, round((size / total_bytes) * 100))
        code, bg, fg, bar_col = get_lang_meta(lname, lang_colors.get(lname))
        top_langs.append((lname, code, bg, fg, pct, bar_col))

    if not top_langs:
        top_langs = [("Code", "CD", "#6366f1", "#ffffff", 100, "#6366f1")]

    # Featured 4 repos (pinned first, then substantive public repos)
    featured = select_featured_repos(user, login)
    working_on = featured[0]["name"] if featured else login

    # Contributions & streaks
    cal = user.get("contributionsCollection", {}).get("contributionCalendar", {})
    total_contribs = cal.get("totalContributions", 0)
    weeks = cal.get("weeks", [])
    current_streak, best_streak = compute_streaks(weeks)

    # Subtitle from top 2 languages
    top_two = " · ".join(l[0] for l in top_langs[:2])
    dev_subtitle = f"{top_two} developer"

    # 1. HERO SVG
    hero_powers = []
    for i, (lname, code, bg, fg, pct, _) in enumerate(top_langs[:3]):
        y = 228 + i * 26
        hero_powers.append(f"""    <g transform="translate(20, {y})">
      <rect x="0" y="0" width="16" height="16" rx="3" fill="{bg}"/>
      <text x="8" y="11.5" text-anchor="middle" fill="{fg}" font-family="{FONT}" font-size="8.5" font-weight="800">{html.escape(code)}</text>
      <text x="24" y="12.5" fill="#e2e8f0" font-family="{FONT}" font-size="12.5" font-weight="600">{html.escape(lname)}</text>
      <text x="250" y="12.5" text-anchor="end" fill="#a5b4fc" font-family="{MONO}" font-size="11.5" font-weight="700">{pct} PWR</text>
    </g>""")

    fourth_stat_value = str(total_stars) if total_stars > 0 else f"{best_streak}d"
    fourth_stat_label = "STARS" if total_stars > 0 else "BEST STREAK"

    hero_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="360" viewBox="0 0 860 360">
{HOLO_DEFS}
  <rect x="2" y="2" width="856" height="356" rx="18" fill="#090a12" stroke="#1e2235" stroke-width="1.5"/>

  <g transform="translate(36, 22) rotate(-1.5 145 155)">
    <rect x="0" y="0" width="290" height="312" rx="16" fill="url(#cardBg)" stroke="url(#holoBorder)" stroke-width="3.5"/>
    <rect x="2" y="2" width="286" height="308" rx="14" fill="url(#foilSheen)"/>
    <text x="20" y="34" fill="#f8fafc" font-family="{FONT}" font-size="17" font-weight="800">{html.escape(name)}</text>

    <rect x="20" y="48" width="250" height="148" rx="10" fill="#eef1f6"/>
    {identicon_svg(85, 62, 120)}

    <text x="20" y="216" fill="#7dd3fc" font-family="{MONO}" font-size="9.5" letter-spacing="1.2" font-weight="600">FIRST EDITION · {total_repos} PROJECTS · SINCE {since_year}</text>

{chr(10).join(hero_powers)}
  </g>

  <g transform="translate(375, 48)">
    <text x="0" y="16" fill="#67e8f9" font-family="{MONO}" font-size="11" letter-spacing="2" font-weight="700">COLLECTOR'S EDITION · {current_year}</text>
    <text x="0" y="62" fill="#ffffff" font-family="{FONT}" font-size="38" font-weight="900">@{html.escape(login)}</text>
    <text x="0" y="92" fill="#94a3b8" font-family="{FONT}" font-size="15" font-weight="500">{html.escape(dev_subtitle)}</text>

    <rect x="0" y="120" width="212" height="74" rx="12" fill="#111322" stroke="#22263e" stroke-width="1.2"/>
    <text x="18" y="156" fill="#22d3ee" font-family="{FONT}" font-size="26" font-weight="800">{total_contribs}</text>
    <text x="18" y="178" fill="#64748b" font-family="{MONO}" font-size="10" letter-spacing="1.4" font-weight="700">CONTRIBUTIONS</text>

    <rect x="228" y="120" width="212" height="74" rx="12" fill="#111322" stroke="#22263e" stroke-width="1.2"/>
    <text x="246" y="156" fill="#c084fc" font-family="{FONT}" font-size="26" font-weight="800">{total_repos}</text>
    <text x="246" y="178" fill="#64748b" font-family="{MONO}" font-size="10" letter-spacing="1.4" font-weight="700">PROJECTS</text>

    <rect x="0" y="210" width="212" height="74" rx="12" fill="#111322" stroke="#22263e" stroke-width="1.2"/>
    <text x="18" y="246" fill="#34d399" font-family="{FONT}" font-size="26" font-weight="800">{num_languages}</text>
    <text x="18" y="268" fill="#64748b" font-family="{MONO}" font-size="10" letter-spacing="1.4" font-weight="700">LANGUAGES</text>

    <rect x="228" y="210" width="212" height="74" rx="12" fill="#111322" stroke="#22263e" stroke-width="1.2"/>
    <text x="246" y="246" fill="#f472b6" font-family="{FONT}" font-size="26" font-weight="800">{fourth_stat_value}</text>
    <text x="246" y="268" fill="#64748b" font-family="{MONO}" font-size="10" letter-spacing="1.4" font-weight="700">{fourth_stat_label}</text>
  </g>
</svg>
"""

    # 2. BIO SVG (focus & stack instead of repeating hero counters)
    bio_full = f"{bio.rstrip()} Currently building {working_on}."
    bio_l1, bio_l2 = wrap_two_lines(bio_full, 78, fallback="Building and learning on GitHub.")
    top_stack = " · ".join(l[0] for l in top_langs[:3])
    live_host = format_homepage_host(featured[0].get("homepageUrl") if featured else None)
    bio_meta = f"STACK · {top_stack}" + (f"   |   LIVE · {live_host}" if live_host else "")

    bio_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="175" viewBox="0 0 860 175">
{HOLO_DEFS}
  <rect x="2" y="2" width="856" height="171" rx="16" fill="url(#cardBg)" stroke="url(#holoBorder)" stroke-width="2.5"/>
  <rect x="4" y="4" width="852" height="167" rx="14" fill="url(#foilSheen)"/>

  <text x="34" y="40" fill="#67e8f9" font-family="{MONO}" font-size="11" letter-spacing="2" font-weight="700">ABOUT · FOCUS</text>
  <text x="34" y="76" fill="#ffffff" font-family="{FONT}" font-size="28" font-weight="800">{html.escape(name)}</text>
  <text x="34" y="106" fill="#cbd5e1" font-family="{FONT}" font-size="14.5">{html.escape(bio_l1)}</text>
  <text x="34" y="128" fill="#cbd5e1" font-family="{FONT}" font-size="14.5">{html.escape(bio_l2)}</text>
  <text x="34" y="154" fill="#818cf8" font-family="{MONO}" font-size="11.5" font-weight="600">{html.escape(bio_meta)}</text>

  <circle cx="758" cy="88" r="56" fill="#eef1f6" stroke="url(#holoBorder)" stroke-width="3.5"/>
  <g transform="translate(718, 52)">
    {identicon_svg(0, 0, 80)}
  </g>
</svg>
"""

    os.makedirs(ASSETS_DIR, exist_ok=True)
    with open(os.path.join(ASSETS_DIR, "holo-hero.svg"), "w", encoding="utf-8") as f:
        f.write(hero_svg)
    with open(os.path.join(ASSETS_DIR, "holo-bio.svg"), "w", encoding="utf-8") as f:
        f.write(bio_svg)

    # 3. FOUR REPO CARDS
    for idx in range(4):
        num = f"{idx + 1:02d}"
        live_badge = ""
        if idx < len(featured):
            r = featured[idx]
            rname = r["name"]
            pl = r.get("primaryLanguage") or {}
            lname = pl.get("name") or "Code"
            host = format_homepage_host(r.get("homepageUrl"))
            fallback_desc = (
                f"Live app at {host}."
                if host
                else f"Built with {lname} — explore source on GitHub."
            )
            d1, d2 = wrap_two_lines(r.get("description") or "", 44, fallback=fallback_desc)
            stars = r.get("stargazerCount", 0)
            forks = r.get("forkCount", 0)
            code, bg, fg, _ = get_lang_meta(lname, pl.get("color"))
            if host:
                live_badge = f"""  <rect x="330" y="20" width="66" height="22" rx="11" fill="#0f293a" stroke="#22d3ee" stroke-width="1"/>
  <text x="363" y="34.5" text-anchor="middle" fill="#67e8f9" font-family="{MONO}" font-size="9.5" font-weight="700">LIVE ↗</text>"""
        else:
            rname, d1, d2, stars, forks, lname = ("Coming Soon", "Next project in progress.", "", 0, 0, "Code")
            code, bg, fg = ("CD", "#6366f1", "#ffffff")

        card_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="422" height="162" viewBox="0 0 422 162">
{HOLO_DEFS}
  <rect x="2" y="2" width="418" height="158" rx="15" fill="url(#cardBg)" stroke="url(#holoBorder)" stroke-width="2.2"/>
  <rect x="4" y="4" width="414" height="154" rx="13" fill="url(#foilSheen)"/>

  <text x="26" y="36" fill="#67e8f9" font-family="{MONO}" font-size="10.5" letter-spacing="1.8" font-weight="700">CARD #{num}</text>
{live_badge}
  <text x="26" y="66" fill="#ffffff" font-family="{FONT}" font-size="20" font-weight="800">{html.escape(rname)}</text>
  <text x="26" y="92" fill="#cbd5e1" font-family="{FONT}" font-size="13.5">{html.escape(d1)}</text>
  <text x="26" y="112" fill="#94a3b8" font-family="{FONT}" font-size="13.5">{html.escape(d2)}</text>

  <g transform="translate(26, 130)">
    <text x="0" y="12" fill="#a5b4fc" font-family="{MONO}" font-size="12" font-weight="600">★ {stars}    ⑂ {forks}</text>
    <rect x="92" y="-2" width="22" height="17" rx="3.5" fill="{bg}"/>
    <text x="103" y="10" text-anchor="middle" fill="{fg}" font-family="{FONT}" font-size="8.5" font-weight="800">{html.escape(code)}</text>
    <text x="122" y="11.5" fill="#e2e8f0" font-family="{FONT}" font-size="12.5" font-weight="600">{html.escape(lname)}</text>
  </g>
</svg>
"""
        with open(os.path.join(ASSETS_DIR, f"card-{num}.svg"), "w", encoding="utf-8") as f:
            f.write(card_svg)

    # 4. POWERS SVG
    max_pct = max(l[4] for l in top_langs) or 1
    bar_max = 530
    power_rows = []
    for i, (lname, code, bg, fg, pct, bar_col) in enumerate(top_langs):
        y = 66 + i * 32
        bar_w = max(24, int(bar_max * (pct / max_pct) * 0.92))
        power_rows.append(f"""  <g transform="translate(34, {y})">
    <rect x="0" y="0" width="22" height="18" rx="4" fill="{bg}"/>
    <text x="11" y="12.5" text-anchor="middle" fill="{fg}" font-family="{FONT}" font-size="9" font-weight="800">{html.escape(code)}</text>
    <text x="32" y="13.5" fill="#f8fafc" font-family="{FONT}" font-size="14" font-weight="700">{html.escape(lname)}</text>
    <rect x="176" y="4" width="{bar_max}" height="10" rx="5" fill="#1e2238"/>
    <rect x="176" y="4" width="{bar_w}" height="10" rx="5" fill="{bar_col}"/>
    <text x="790" y="13.5" text-anchor="end" fill="#a5b4fc" font-family="{MONO}" font-size="13" font-weight="700">{pct}%</text>
  </g>""")

    powers_h = max(140, 78 + len(top_langs) * 32)
    powers_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="{powers_h}" viewBox="0 0 860 {powers_h}">
{HOLO_DEFS}
  <rect x="2" y="2" width="856" height="{powers_h - 4}" rx="16" fill="url(#cardBg)" stroke="url(#holoBorder)" stroke-width="2.5"/>
  <rect x="4" y="4" width="852" height="{powers_h - 8}" rx="14" fill="url(#foilSheen)"/>
  <text x="34" y="40" fill="#67e8f9" font-family="{MONO}" font-size="11" letter-spacing="2" font-weight="700">POWERS</text>
{chr(10).join(power_rows)}
</svg>
"""
    with open(os.path.join(ASSETS_DIR, "holo-powers.svg"), "w", encoding="utf-8") as f:
        f.write(powers_svg)

    # 5. SEASON SVG (last 26 weeks — skip overwrite if calendar weeks weren't supplied)
    if weeks:
        recent_weeks = weeks[-26:]
        pad_cols = 26 - len(recent_weeks)
        grid_cells = []
        for col in range(26):
            week_days = recent_weeks[col - pad_cols].get("contributionDays", []) if col >= pad_cols else []
            for row in range(7):
                cx = 34 + col * 16
                cy = 68 + row * 16
                level = week_days[row]["contributionLevel"] if row < len(week_days) else "NONE"
                fill = LEVEL_COLORS.get(level, "#181b2e")
                grid_cells.append(f'<rect x="{cx}" y="{cy}" width="11.5" height="11.5" rx="2.5" fill="{fill}"/>')

        season_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="214" viewBox="0 0 860 214">
{HOLO_DEFS}
  <rect x="2" y="2" width="856" height="210" rx="16" fill="url(#cardBg)" stroke="url(#holoBorder)" stroke-width="2.5"/>
  <rect x="4" y="4" width="852" height="206" rx="14" fill="url(#foilSheen)"/>

  <text x="34" y="40" fill="#67e8f9" font-family="{MONO}" font-size="11" letter-spacing="2" font-weight="700">SEASON · 26 WEEKS</text>
  <g>
    {"".join(grid_cells)}
  </g>

  <g transform="translate(535, 52)">
    <text x="0" y="14" fill="#67e8f9" font-family="{MONO}" font-size="10" letter-spacing="1.6" font-weight="700">CURRENT STREAK</text>
    <text x="0" y="38" fill="#ffffff" font-family="{FONT}" font-size="22" font-weight="800">{plural(current_streak, "day")}</text>

    <text x="0" y="68" fill="#67e8f9" font-family="{MONO}" font-size="10" letter-spacing="1.6" font-weight="700">BEST STREAK</text>
    <text x="0" y="92" fill="#ffffff" font-family="{FONT}" font-size="22" font-weight="800">{plural(best_streak, "day")}</text>

    <text x="0" y="122" fill="#67e8f9" font-family="{MONO}" font-size="10" letter-spacing="1.6" font-weight="700">CONTRIBUTIONS THIS YEAR</text>
    <text x="0" y="146" fill="#ffffff" font-family="{FONT}" font-size="22" font-weight="800">{total_contribs}</text>
  </g>
</svg>
"""
        with open(os.path.join(ASSETS_DIR, "holo-season.svg"), "w", encoding="utf-8") as f:
            f.write(season_svg)

    return featured


def sync_readme_links(featured: list[dict]) -> None:
    if not os.path.isfile(README_PATH) or not featured:
        return
    with open(README_PATH, "r", encoding="utf-8") as f:
        content = f.read()
    for idx, repo in enumerate(featured[:4]):
        num = f"{idx + 1:02d}"
        pattern = rf'(<a href=")[^"]+(">\s*<img src="\./assets/card-{num}\.svg" alt=")[^"]+(")'
        content = re.sub(
            pattern,
            lambda m, r=repo, n=num: f'{m.group(1)}{r["url"]}{m.group(2)}Card #{n} — {r["name"]}{m.group(3)}',
            content,
        )
    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(content)


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--snapshot":
        with open(sys.argv[2], "r", encoding="utf-8") as f:
            user = json.load(f)
    else:
        user = fetch_github_data(USERNAME, TOKEN)
    featured = build_svgs(user)
    sync_readme_links(featured)
    print(f"Updated Holo Card SVGs for @{user['login']}.")


if __name__ == "__main__":
    main()
