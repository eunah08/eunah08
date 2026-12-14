"""Draw a GitHub-style "Activity overview" card (repos + radar of commits/issues/PRs/reviews).

Usage: python activity_overview.py <github_user> <out_dir>
Needs GITHUB_TOKEN in the environment. Writes activity-overview.svg and activity-overview-dark.svg.
"""
import json
import os
import sys
import urllib.request
from html import escape

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      commitContributionsByRepository(maxRepositories: 100) { repository { nameWithOwner } contributions { totalCount } }
      issueContributionsByRepository(maxRepositories: 100) { repository { nameWithOwner } contributions { totalCount } }
      pullRequestContributionsByRepository(maxRepositories: 100) { repository { nameWithOwner } contributions { totalCount } }
      pullRequestReviewContributionsByRepository(maxRepositories: 100) { repository { nameWithOwner } contributions { totalCount } }
    }
  }
}
"""

THEMES = {
    "": dict(bg="#ffffff", border="#d0d7de", text="#1f2328", muted="#59636e", link="#0969da",
             axis="#216e39", fill="#40c463", dot="#ffffff"),
    "-dark": dict(bg="#0d1117", border="#30363d", text="#e6edf3", muted="#9198a1", link="#4493f8",
                  axis="#39d353", fill="#26a641", dot="#e6edf3"),
}


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        body = json.load(r)
    if "errors" in body:
        raise SystemExit(body["errors"])
    return body["data"]["user"]["contributionsCollection"]


def summarize(c):
    counts = {
        "Commits": c["totalCommitContributions"],
        "Issues": c["totalIssueContributions"],
        "Pull requests": c["totalPullRequestContributions"],
        "Code review": c["totalPullRequestReviewContributions"],
    }
    total = sum(counts.values()) or 1
    pct = {k: round(v * 100 / total) for k, v in counts.items()}
    repos = {}
    for key in ("commit", "issue", "pullRequest", "pullRequestReview"):
        for item in c[f"{key}ContributionsByRepository"]:
            name = item["repository"]["nameWithOwner"]
            repos[name] = repos.get(name, 0) + item["contributions"]["totalCount"]
    ranked = [n for n, _ in sorted(repos.items(), key=lambda kv: -kv[1])]
    return pct, ranked


def wrap_repos(ranked, t, x, y, width_chars=34):
    """Lay out 'Contributed to a, b, c and N other repositories' over several lines."""
    top, rest = ranked[:3], len(ranked) - 3
    tokens = [("Contributed to ", "text")]
    for i, name in enumerate(top):
        tokens.append((name, "link"))
        if i < len(top) - 1:
            tokens.append((", ", "text"))
    if rest > 0:
        tokens.append((f" and {rest} other {'repository' if rest == 1 else 'repositories'}", "text"))
    if not top:
        tokens = [("No public contributions yet", "text")]

    # split tokens into words so lines can break
    words = []
    for s, kind in tokens:
        parts = s.split(" ")
        for i, p in enumerate(parts):
            words.append((p + (" " if i < len(parts) - 1 else ""), kind))
    lines, cur, n = [], [], 0
    for w, kind in words:
        if n + len(w) > width_chars and cur:
            lines.append(cur)
            cur, n = [], 0
        cur.append((w, kind))
        n += len(w)
    if cur:
        lines.append(cur)

    out = []
    for i, line in enumerate(lines):
        spans = "".join(
            f'<tspan fill="{t[kind]}"{" font-weight=\"600\"" if kind == "link" else ""}>{escape(w)}</tspan>'
            for w, kind in line
        )
        out.append(f'<text x="{x}" y="{y + i * 22}" font-size="14">{spans}</text>')
    return "\n  ".join(out)


def render(pct, ranked, t):
    W, H = 760, 290
    cx, cy, R = 575, 150, 92  # radar centre and max arm length

    peak = max(pct.values()) or 1

    def arm(p):  # largest share reaches the end of its arm, like GitHub's chart
        return 0 if p == 0 else max(12, R * p / peak)

    top = (cx, cy - arm(pct["Code review"]))
    right = (cx + arm(pct["Issues"]), cy)
    bottom = (cx, cy + arm(pct["Pull requests"]))
    left = (cx - arm(pct["Commits"]), cy)
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in (top, right, bottom, left))
    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{t["dot"]}" stroke="{t["axis"]}" stroke-width="2"/>'
        for x, y in (top, right, bottom, left)
    )
    font = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"

    def label(x, y, p, name, anchor="middle"):
        return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="12" fill="{t["muted"]}">'
                f'<tspan x="{x}" dy="0">{p}%</tspan><tspan x="{x}" dy="15">{name}</tspan></text>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{font}">
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="6" fill="{t['bg']}" stroke="{t['border']}"/>
  <text x="24" y="40" font-size="14" fill="{t['text']}">Activity overview</text>
  <g transform="translate(24,64)" fill="none" stroke="{t['muted']}" stroke-width="1.3">
    <path d="M2 1h9l3 3v11H2z"/><path d="M5 15v-3h5v3"/>
  </g>
  {wrap_repos(ranked, t, 48, 78)}
  <line x1="390" y1="24" x2="390" y2="{H-24}" stroke="{t['border']}"/>
  <line x1="{cx}" y1="{cy-R-8}" x2="{cx}" y2="{cy+R+8}" stroke="{t['axis']}" stroke-width="2"/>
  <line x1="{cx-R-8}" y1="{cy}" x2="{cx+R+8}" y2="{cy}" stroke="{t['axis']}" stroke-width="2"/>
  <polygon points="{poly}" fill="{t['fill']}" fill-opacity="0.55" stroke="{t['fill']}" stroke-width="3" stroke-linejoin="round"/>
  {dots}
  {label(cx, cy-R-30, pct['Code review'], 'Code review')}
  {label(cx, cy+R+22, pct['Pull requests'], 'Pull requests')}
  {label(cx-R-26, cy-8, pct['Commits'], 'Commits', 'end')}
  {label(cx+R+26, cy-8, pct['Issues'], 'Issues', 'start')}
</svg>
"""


def main():
    login, out_dir = sys.argv[1], sys.argv[2]
    pct, ranked = summarize(fetch(login, os.environ["GITHUB_TOKEN"]))
    os.makedirs(out_dir, exist_ok=True)
    for suffix, theme in THEMES.items():
        with open(os.path.join(out_dir, f"activity-overview{suffix}.svg"), "w", encoding="utf-8") as f:
            f.write(render(pct, ranked, theme))
    print(pct, ranked[:3], len(ranked))


if __name__ == "__main__":
    main()
