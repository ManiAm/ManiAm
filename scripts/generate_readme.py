#!/usr/bin/env python3
"""
Dynamically generates the GitHub profile README.

Fetches live data from the GitHub API and blog RSS feed,
then renders a Jinja2 template into README.md.
"""

import os
import re
import random
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import requests
from jinja2 import Environment, FileSystemLoader

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
GITHUB_USERNAME = "ManiAm"
GITHUB_API = "https://api.github.com"
BLOG_RSS_URLS = [
    "https://blog.homelabtech.dev/content/index.xml",
    "https://blog.homelabtech.dev/index.xml",
    "https://blog.homelabtech.dev/feed",
    "https://blog.homelabtech.dev/rss",
    "https://blog.homelabtech.dev/feed.xml",
]
TOP_REPOS_COUNT = 5
RECENT_REPOS_COUNT = 5
BLOG_POSTS_COUNT = 5

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = REPO_ROOT / "templates"
OUTPUT_FILE = REPO_ROOT / "README.md"
PICS_DIR = REPO_ROOT / "pics"

# GitHub's official language colours (linguist)
LANG_COLORS = {
    "Python": "#3572A5",
    "C++": "#f34b7d",
    "C": "#555555",
    "Shell": "#89e051",
    "JavaScript": "#f1e05a",
    "TypeScript": "#2b7489",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Dockerfile": "#384d54",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "Java": "#b07219",
    "Ruby": "#701516",
    "Makefile": "#427819",
    "Jinja": "#a52a22",
    "Jupyter Notebook": "#DA5B0B",
    "HCL": "#844fba",
    "CMake": "#DA3434",
    "Nix": "#7e7eff",
    "TeX": "#3D6117",
    "Vue": "#41b883",
    "Svelte": "#ff3e00",
    "Kotlin": "#A97BFF",
    "Swift": "#F05138",
    "PHP": "#4F5D95",
    "Perl": "#0298c3",
    "Lua": "#000080",
    "R": "#198CE7",
    "PowerShell": "#012456",
    "SCSS": "#c6538c",
    "Dart": "#00B4AB",
    "Scala": "#c22d40",
    "Haskell": "#5e5086",
    "Elixir": "#6e4a7e",
    "Erlang": "#B83998",
    "Zig": "#ec915c",
    "Assembly": "#6E4C13",
    "Other": "#8b8b8b",
}


def github_headers():
    """Build GitHub API request headers, with optional auth token."""
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


# ---------------------------------------------------------------------------
# GitHub API helpers
# ---------------------------------------------------------------------------
def fetch_all_repos():
    """Fetch every public repo owned by the user (handles pagination)."""
    repos = []
    page = 1
    while True:
        resp = requests.get(
            f"{GITHUB_API}/users/{GITHUB_USERNAME}/repos",
            headers=github_headers(),
            params={"per_page": 100, "page": page, "type": "owner"},
            timeout=30,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        repos.extend(batch)
        page += 1
    return repos


def fetch_user():
    """Fetch the user profile from the GitHub API."""
    resp = requests.get(
        f"{GITHUB_API}/users/{GITHUB_USERNAME}",
        headers=github_headers(),
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_last_commit(repo_name):
    """Return the most recent commit message and date for a repo."""
    try:
        resp = requests.get(
            f"{GITHUB_API}/repos/{GITHUB_USERNAME}/{repo_name}/commits",
            headers=github_headers(),
            params={"per_page": 1},
            timeout=15,
        )
        if resp.status_code == 200:
            commits = resp.json()
            if commits:
                msg = commits[0]["commit"]["message"].split("\n")[0]
                date = commits[0]["commit"]["committer"]["date"]
                return {"message": msg, "date": date}
    except Exception:
        pass
    return {"message": "", "date": ""}


def relative_time(iso_date_str):
    """Convert an ISO-8601 timestamp to a human-friendly relative string."""
    if not iso_date_str:
        return "unknown"
    dt = datetime.fromisoformat(iso_date_str.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    seconds = (now - dt).total_seconds()

    if seconds < 3600:
        n = max(1, int(seconds / 60))
        return f"{n} minute{'s' if n != 1 else ''} ago"
    if seconds < 86400:
        n = int(seconds / 3600)
        return f"{n} hour{'s' if n != 1 else ''} ago"
    if seconds < 604800:
        n = int(seconds / 86400)
        return f"{n} day{'s' if n != 1 else ''} ago"
    if seconds < 2592000:
        n = int(seconds / 604800)
        return f"{n} week{'s' if n != 1 else ''} ago"
    if seconds < 31536000:
        n = int(seconds / 2592000)
        return f"{n} month{'s' if n != 1 else ''} ago"

    n = int(seconds / 31536000)
    return f"{n} year{'s' if n != 1 else ''} ago"


# ---------------------------------------------------------------------------
# Blog RSS
# ---------------------------------------------------------------------------
def fetch_blog_posts():
    """Try each candidate RSS URL and return parsed posts from the first
    one that succeeds.  Returns an empty list on total failure."""
    for url in BLOG_RSS_URLS:
        try:
            resp = requests.get(url, timeout=15)
            if resp.status_code == 200 and resp.text.strip():
                posts = _parse_rss(resp.text)
                if posts:
                    return posts
        except Exception:
            continue
    return []


def _parse_rss(xml_text):
    """Parse RSS 2.0 or Atom XML into a list of post dicts."""
    posts = []
    try:
        root = ET.fromstring(xml_text)

        # RSS 2.0: <channel><item>…
        items = root.findall(".//item")
        if items:
            for item in items[:BLOG_POSTS_COUNT]:
                posts.append({
                    "title": item.findtext("title", ""),
                    "link": item.findtext("link", ""),
                    "date": _fmt_date(item.findtext("pubDate", "")),
                })
            return posts

        # Atom: <entry>…
        atom_ns = "{http://www.w3.org/2005/Atom}"
        entries = root.findall(f".//{atom_ns}entry")
        for entry in entries[:BLOG_POSTS_COUNT]:
            link_el = entry.find(f"{atom_ns}link")
            posts.append({
                "title": entry.findtext(f"{atom_ns}title", ""),
                "link": link_el.get("href", "") if link_el is not None else "",
                "date": _fmt_date(
                    entry.findtext(f"{atom_ns}published", "")
                    or entry.findtext(f"{atom_ns}updated", "")
                ),
            })
    except Exception:
        pass
    return posts


def _fmt_date(date_str):
    """Best-effort conversion of an RSS/Atom date string to 'Mon DD, YYYY'."""
    if not date_str:
        return ""
    for fmt in (
        "%a, %d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S %Z",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(date_str.strip(), fmt).strftime("%b %d, %Y")
        except ValueError:
            continue
    return date_str


# ---------------------------------------------------------------------------
# Coming Soon tracker
# ---------------------------------------------------------------------------
def parse_coming_soon(catalog_path):
    """Scan CATALOG.md for entries marked *(Coming soon)* and return a list
    of ``{name, url}`` dicts extracted from the preceding ### header."""
    items = []
    try:
        lines = catalog_path.read_text().split("\n")
        for i, line in enumerate(lines):
            if "*(Coming soon)*" in line:
                for j in range(i - 1, max(i - 5, -1), -1):
                    m = re.match(r"###\s+\[(.+?)]\((.+?)\)", lines[j])
                    if m:
                        items.append({"name": m.group(1), "url": m.group(2)})
                        break
    except Exception:
        pass
    return items


def check_coming_soon_status(items, all_repos):
    """For each Coming-Soon item, determine whether the repo has content."""
    repo_map = {r["name"].lower(): r for r in all_repos}
    results = []

    for item in items:
        url, name = item["url"], item["name"]

        if url == "xxx" or not url.startswith("http"):
            results.append({"name": name, "status": "not_started", "commits": 0})
            continue

        repo_slug = url.rstrip("/").split("/")[-1]
        repo = repo_map.get(repo_slug.lower())

        if repo and repo.get("size", 0) > 0:
            commits = _count_commits(repo_slug)
            if commits > 0:
                results.append({"name": name, "status": "in_progress", "commits": commits})
                continue

        results.append({"name": name, "status": "not_started", "commits": 0})

    return results


def _count_commits(repo_name):
    """Return the approximate commit count for a repo via the Link header."""
    try:
        resp = requests.get(
            f"{GITHUB_API}/repos/{GITHUB_USERNAME}/{repo_name}/commits",
            headers=github_headers(),
            params={"per_page": 1},
            timeout=15,
        )
        if resp.status_code != 200:
            return 0
        link = resp.headers.get("Link", "")
        m = re.search(r'page=(\d+)>; rel="last"', link)
        return int(m.group(1)) if m else (1 if resp.json() else 0)
    except Exception:
        return 0


# ---------------------------------------------------------------------------
# Tech stack (from repo topics/tags)
# ---------------------------------------------------------------------------
SKIP_TOPICS = {"python3", "python2", "cpp", "c-language"}

def aggregate_tech_stack(repos, limit=15):
    """Collect the most-used repo topics and return badge markdown."""
    from collections import Counter
    counts = Counter()
    for r in repos:
        for t in r.get("topics", []):
            if t not in SKIP_TOPICS:
                counts[t] += 1

    badges = []
    for tag, count in counts.most_common(limit):
        label = tag.replace("-", " ").title()
        badge_tag = tag.replace("-", "--")  # shields.io uses -- for literal hyphens
        search_url = f"https://github.com/{GITHUB_USERNAME}?tab=repositories&q=topic:{tag}"
        badge_url = f"https://img.shields.io/badge/{badge_tag}-{count}_repos-blue?style=flat-square"
        badges.append(f'[![{label}]({badge_url})]({search_url})')

    return " ".join(badges)


# ---------------------------------------------------------------------------
# Language aggregation
# ---------------------------------------------------------------------------
def aggregate_languages(repos):
    """Build a list of ``{name, percent, bar}`` from primary-language counts."""
    counts = {}
    for r in repos:
        lang = r.get("language")
        if lang:
            counts[lang] = counts.get(lang, 0) + 1

    total = sum(counts.values())
    if total == 0:
        return []

    sorted_langs = sorted(counts.items(), key=lambda x: -x[1])

    results, other = [], 0
    for lang, cnt in sorted_langs:
        pct = round(cnt / total * 100)
        if len(results) < 6 and pct >= 3:
            filled = round(pct * 30 / 100)
            results.append({
                "name": lang,
                "percent": pct,
                "bar": "█" * filled + "░" * (30 - filled),
            })
        else:
            other += cnt

    if other > 0:
        pct = round(other / total * 100)
        filled = round(pct * 30 / 100)
        results.append({
            "name": "Other",
            "percent": pct,
            "bar": "█" * filled + "░" * (30 - filled),
        })

    return results


# ---------------------------------------------------------------------------
# Language SVG chart (replaces the external github-readme-stats service)
# ---------------------------------------------------------------------------
def generate_language_svg(languages, output_path):
    """Generate a compact stacked-bar + legend SVG that mirrors the
    github-readme-stats ``compact`` layout.  Supports light/dark mode
    via a ``prefers-color-scheme`` media query."""
    if not languages:
        return

    width = 300
    bar_h = 8
    rx = 4

    segs = []
    x = 0.0
    for lang in languages:
        w = lang["percent"] / 100 * width
        color = LANG_COLORS.get(lang["name"], LANG_COLORS["Other"])
        segs.append({"x": x, "w": max(w, 0.5), "color": color,
                      "name": lang["name"], "pct": lang["percent"]})
        x += w

    legend_y = bar_h + 14
    col_w = width / 2
    row_h = 18
    n_rows = (len(segs) + 1) // 2
    total_h = legend_y + n_rows * row_h + 2

    lines = [
        f'<svg width="{width}" height="{total_h}" '
        f'viewBox="0 0 {width} {total_h}" fill="none" '
        f'xmlns="http://www.w3.org/2000/svg">',
        "  <style>",
        '    .lang { font: 11px -apple-system,BlinkMacSystemFont,'
        '"Segoe UI",Helvetica,Arial,sans-serif; fill: #24292f; }',
        "    @media (prefers-color-scheme: dark) {",
        "      .lang { fill: #c9d1d9; }",
        "    }",
        "  </style>",
        f'  <clipPath id="bar">',
        f'    <rect width="{width}" height="{bar_h}" rx="{rx}"/>',
        f"  </clipPath>",
        f'  <g clip-path="url(#bar)">',
    ]
    for s in segs:
        lines.append(
            f'    <rect x="{s["x"]:.2f}" width="{s["w"]:.2f}" '
            f'height="{bar_h}" fill="{s["color"]}"/>'
        )
    lines.append("  </g>")

    for i, s in enumerate(segs):
        col, row = i % 2, i // 2
        lx = col * col_w
        ly = legend_y + row * row_h
        lines.append(
            f'  <circle cx="{lx + 5}" cy="{ly + 5.5}" r="5" '
            f'fill="{s["color"]}"/>'
        )
        lines.append(
            f'  <text x="{lx + 14}" y="{ly + 9.5}" class="lang">'
            f'{s["name"]} {s["pct"]}%</text>'
        )

    lines.append("</svg>")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines))


# ---------------------------------------------------------------------------
# Random spotlight
# ---------------------------------------------------------------------------
def pick_spotlight(repos):
    """Deterministically pick a repo that rotates every 5 hours."""
    eligible = [r for r in repos if not r.get("fork") and r.get("description")]
    if not eligible:
        eligible = repos
    if not eligible:
        return None

    window = int(datetime.now(timezone.utc).timestamp() / (5 * 3600))
    repo = random.Random(window).choice(eligible)
    return {
        "name": repo["name"],
        "url": repo["html_url"],
        "description": repo.get("description", ""),
        "language": repo.get("language") or "N/A",
        "stars": repo.get("stargazers_count", 0),
        "updated": relative_time(repo.get("pushed_at", "")),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    print("📡 Fetching GitHub user data...")
    user = fetch_user()

    print("📦 Fetching all repositories...")
    repos = fetch_all_repos()
    owned = [r for r in repos if not r.get("fork")]
    forked = [r["name"] for r in repos if r.get("fork")]
    print(f"   Found {len(owned)} owned repos, {len(forked)} forks ({len(repos)} total)")

    if not owned:
        print("❌ No repos returned — possible API issue. Aborting to protect README.")
        raise SystemExit(1)

    # --- Top starred --------------------------------------------------
    top_starred = sorted(
        owned,
        key=lambda r: r.get("stargazers_count", 0),
        reverse=True,
    )[:TOP_REPOS_COUNT]

    # --- Recently active ----------------------------------------------
    recent_repos = sorted(
        [r for r in owned if r["name"] != GITHUB_USERNAME],
        key=lambda r: r.get("pushed_at", ""),
        reverse=True,
    )[:RECENT_REPOS_COUNT]

    print("🔥 Fetching recent commit messages...")
    recent_data = []
    for r in recent_repos:
        commit = fetch_last_commit(r["name"])
        recent_data.append({
            "name": r["name"],
            "url": r["html_url"],
            "time_ago": relative_time(r.get("pushed_at", "")),
            "message": (commit["message"][:80] or "—"),
        })

    # --- Languages ----------------------------------------------------
    print("📊 Aggregating languages...")
    languages = aggregate_languages(owned)

    print("🎨 Generating language chart SVG...")
    generate_language_svg(languages, PICS_DIR / "top-languages.svg")

    # --- Tech stack ---------------------------------------------------
    print("🛠️  Building tech stack from tags...")
    tech_stack = aggregate_tech_stack(owned)

    # --- Total stars --------------------------------------------------
    total_stars = sum(r.get("stargazers_count", 0) for r in owned)

    # --- Blog posts ---------------------------------------------------
    print("📡 Fetching blog posts...")
    blog_posts = fetch_blog_posts()

    # --- Coming Soon --------------------------------------------------
    catalog_path = TEMPLATE_DIR / "CATALOG.md"
    print("🏗️  Checking 'Coming Soon' items...")
    coming_soon = check_coming_soon_status(
        parse_coming_soon(catalog_path), owned,
    )
    started = sum(1 for c in coming_soon if c["status"] == "in_progress")
    total_coming = len(coming_soon)

    if total_coming > 0:
        progress_pct = round(started / total_coming * 100)
        filled = round(progress_pct * 20 / 100)
        progress_bar = "█" * filled + "░" * (20 - filled)
    else:
        progress_pct = 0
        progress_bar = "░" * 20

    # --- Spotlight ----------------------------------------------------
    print("🎲 Picking spotlight repo...")
    spotlight = pick_spotlight(owned)

    # --- Catalog (static content) ------------------------------------
    catalog_content = ""
    if catalog_path.exists():
        catalog_content = catalog_path.read_text().strip()

    # --- Render -------------------------------------------------------
    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%b %d, %Y at %I:%M %p UTC")

    print("📝 Rendering README...")
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        keep_trailing_newline=True,
    )
    template = env.get_template("README.md.j2")

    readme = template.render(
        user=user,
        total_repos=len(owned),
        total_stars=total_stars,
        followers=user.get("followers", 0),
        recent=recent_data,
        top_starred=top_starred,
        languages=languages,
        blog_posts=blog_posts,
        coming_soon=coming_soon,
        coming_soon_started=started,
        coming_soon_total=total_coming,
        progress_pct=progress_pct,
        progress_bar=progress_bar,
        spotlight=spotlight,
        catalog=catalog_content,
        forked_repos=",".join(forked),
        tech_stack=tech_stack,
        timestamp=timestamp,
    )

    OUTPUT_FILE.write_text(readme)
    print(f"✅ README.md written to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
