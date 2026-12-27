#!/usr/bin/env python3
"""Generate one unified SVG card from GitHub's GraphQL contribution data."""
import json
import os
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "harshnayan18")
TOKEN = os.environ.get("GH_STATS_TOKEN")
if not TOKEN:
    raise SystemExit(
        "Missing GH_STATS_TOKEN. Add a GitHub token as a repository Actions secret."
    )

today = date.today()
start = today - timedelta(days=364)
query = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays { date contributionCount }
        }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""
payload = {
    "query": query,
    "variables": {
        "login": USERNAME,
        "from": f"{start.isoformat()}T00:00:00Z",
        "to": f"{today.isoformat()}T23:59:59Z",
    },
}
request = urllib.request.Request(
    "https://api.github.com/graphql",
    data=json.dumps(payload).encode(),
    headers={
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
        "User-Agent": "github-profile-analytics",
    },
)
with urllib.request.urlopen(request, timeout=30) as response:
    result = json.load(response)

if result.get("errors"):
    raise SystemExit("GitHub GraphQL error: " + json.dumps(result["errors"]))
user = result["data"]["user"]
if user is None:
    raise SystemExit(f"GitHub user not found: {USERNAME}")

collection = user["contributionsCollection"]
calendar = collection["contributionCalendar"]
days = [
    day
    for week in calendar["weeks"]
    for day in week["contributionDays"]
]
counts = [int(day["contributionCount"]) for day in days]

current_streak = 0
for day in reversed(days):
    if date.fromisoformat(day["date"]) > today:
        continue
    if int(day["contributionCount"]) == 0:
        break
    current_streak += 1

longest_streak = run = 0
for count in counts:
    run = run + 1 if count > 0 else 0
    longest_streak = max(longest_streak, run)

language_totals = {}
for repository in user["repositories"]["nodes"]:
    for edge in repository["languages"]["edges"]:
        language = edge["node"]["name"]
        language_totals[language] = language_totals.get(language, 0) + int(edge["size"])
top_languages = sorted(language_totals.items(), key=lambda item: item[1], reverse=True)[:4]
language_text = "  ·  ".join(name for name, _ in top_languages) or "No public language data"

total = int(calendar["totalContributions"])
commits = int(collection["totalCommitContributions"])
repo_contributions = int(collection["totalRepositoryContributions"])
private = int(collection["restrictedContributionsCount"])

W, H = 1000, 310
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#111827"/><stop offset="1" stop-color="#17152b"/>
  </linearGradient>
  <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#60a5fa"/><stop offset="1" stop-color="#a78bfa"/>
  </linearGradient>
</defs>
<rect x="1" y="1" width="998" height="308" rx="18" fill="url(#bg)" stroke="#374151"/>
<text x="36" y="48" fill="#f8fafc" font-family="Arial,sans-serif" font-size="25" font-weight="700">{escape(USERNAME)} · GitHub activity</text>
<text x="36" y="76" fill="#94a3b8" font-family="Arial,sans-serif" font-size="13">Last 365 days · refreshed automatically by GitHub Actions</text>
<line x1="36" y1="96" x2="964" y2="96" stroke="#374151"/>
'''
metrics = [
    ("CONTRIBUTIONS", total),
    ("COMMITS", commits),
    ("REPOSITORY CONTRIBUTIONS", repo_contributions),
    ("PRIVATE CONTRIBUTIONS", private),
]
xs = [36, 270, 504, 738]
for (label, value), x in zip(metrics, xs):
    svg += f'<text x="{x}" y="139" fill="#94a3b8" font-family="Arial,sans-serif" font-size="11">{label}</text>'
    svg += f'<text x="{x}" y="181" fill="#e2e8f0" font-family="Arial,sans-serif" font-size="34" font-weight="700">{value:,}</text>'
svg += '<line x1="36" y1="207" x2="964" y2="207" stroke="#374151"/>'
svg += f'<text x="36" y="245" fill="#94a3b8" font-family="Arial,sans-serif" font-size="12">CURRENT STREAK</text>'
svg += f'<text x="36" y="278" fill="#60a5fa" font-family="Arial,sans-serif" font-size="25" font-weight="700">{current_streak} days</text>'
svg += f'<text x="270" y="245" fill="#94a3b8" font-family="Arial,sans-serif" font-size="12">LONGEST STREAK · LAST 365 DAYS</text>'
svg += f'<text x="270" y="278" fill="#a78bfa" font-family="Arial,sans-serif" font-size="25" font-weight="700">{longest_streak} days</text>'
svg += f'<text x="504" y="245" fill="#94a3b8" font-family="Arial,sans-serif" font-size="12">TOP LANGUAGES IN PUBLIC REPOSITORIES</text>'
svg += f'<text x="504" y="278" fill="#e2e8f0" font-family="Arial,sans-serif" font-size="15">{escape(language_text)}</text>'
svg += '</svg>\n'

output = Path("assets/github-stats.svg")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(svg, encoding="utf-8")
print(f"Wrote {output}; {total} contributions, {commits} commits.")
