"""Generate assets/generated/stats.svg from live GitHub data.

Runs in GitHub Actions (see .github/workflows/profile.yml). No dependencies.
Env: GITHUB_TOKEN, GH_LOGIN (defaults to GITHUB_REPOSITORY_OWNER).
Local preview with fake data:  python scripts/update_stats.py --demo out.svg
"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import sys
import urllib.request
from xml.sax.saxutils import escape

QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    createdAt
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount date } }
      }
    }
  }
}
"""

FALLBACK_COLORS = ["#a78bfa", "#22d3ee", "#f472b6", "#fbbf24", "#34d399", "#94a3b8"]


def fetch(login: str, token: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-stats-generator"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if payload.get("errors"):
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def demo() -> dict:
    rnd = random.Random(7)
    today = dt.date.today()
    start = today - dt.timedelta(days=364 + today.weekday() + 1)
    days = [{"date": (start + dt.timedelta(d)).isoformat(),
             "contributionCount": max(0, int(rnd.gauss(3, 3))) if rnd.random() > .25 else 0}
            for d in range((today - start).days + 1)]
    weeks = [{"contributionDays": days[i:i + 7]} for i in range(0, len(days), 7)]
    langs = [("TypeScript", "#3178c6", 52000), ("JavaScript", "#f1e05a", 31000), ("PHP", "#4F5D95", 22000),
             ("CSS", "#663399", 15000), ("Python", "#3572A5", 9000), ("Lua", "#000080", 6000), ("HTML", "#e34c26", 4000)]
    return {
        "login": "demo", "createdAt": "2023-01-01T00:00:00Z", "followers": {"totalCount": 42},
        "repositories": {"totalCount": 18, "nodes": [
            {"stargazerCount": 12, "languages": {"edges": [{"size": s, "node": {"name": n, "color": c}} for n, c, s in langs]}}]},
        "contributionsCollection": {"contributionCalendar": {
            "totalContributions": sum(d["contributionCount"] for d in days), "weeks": weeks}},
    }


def streaks(days: list[dict]) -> tuple[int, int]:
    counts = [d["contributionCount"] for d in sorted(days, key=lambda d: d["date"])]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    current = 0
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today not started yet: don't break the streak
        i -= 1
    while i >= 0 and counts[i]:
        current += 1
        i -= 1
    return current, longest


def readable(hex_color: str) -> str:
    """Lighten colors too dark to read on the #07070c background (e.g. Lua's navy)."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return hex_color
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    if 0.2126 * r + 0.7152 * g + 0.0722 * b >= 90:
        return hex_color
    r, g, b = ((c + 255) // 2 for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def render(user: dict) -> str:
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    weekly = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in cal["weeks"]][-52:]
    current, longest = streaks(days)
    repos = user["repositories"]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])

    sizes: dict[str, list] = {}
    for r in repos["nodes"]:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            sizes.setdefault(n, [0, e["node"]["color"]])[0] += e["size"]
    total = sum(v[0] for v in sizes.values()) or 1
    top = sorted(sizes.items(), key=lambda kv: -kv[1][0])[:6]
    langs = [(n, readable(v[1] or FALLBACK_COLORS[i % 6]), v[0] / total) for i, (n, v) in enumerate(top)]
    shown = sum(p for _, _, p in langs)
    if langs and shown < .995:
        langs.append(("Autres", "#475569", 1 - shown))

    W, H = 1200, 480
    out: list[str] = []
    a = out.append

    # KPI tiles
    kpis = [
        ("contributions", fmt(cal["totalContributions"]), "sur les 12 derniers mois", "#a78bfa"),
        ("série en cours", f"{current} j", f"record : {longest} jours", "#22d3ee"),
        ("repos publics", fmt(repos["totalCount"]), f"{fmt(user['followers']['totalCount'])} followers", "#f472b6"),
        ("étoiles reçues", fmt(stars), "sur mes projets publics", "#fbbf24"),
    ]
    for i, (label, value, sub, col) in enumerate(kpis):
        x = 40 + (i % 2) * 278
        y = 86 + (i // 2) * 116
        a(f'''<g class="up" style="animation-delay:{.15 + i * .1:.2f}s">
  <rect x="{x}" y="{y}" width="262" height="100" rx="14" fill="#0f0f18" stroke="#fff" stroke-opacity=".07"/>
  <rect x="{x}" y="{y + 22}" width="3" height="56" rx="1.5" fill="{col}"/>
  <text x="{x + 22}" y="{y + 30}" class="mono" font-size="12" letter-spacing="1" fill="#94a3b8">{escape(label.upper())}</text>
  <text x="{x + 22}" y="{y + 68}" class="sans" font-size="34" font-weight="800" fill="#f8fafc">{escape(value)}</text>
  <text x="{x + 22}" y="{y + 88}" class="mono" font-size="11" fill="{col}" fill-opacity=".85">{escape(sub)}</text>
</g>''')

    # languages
    px, pw = 616, 544
    a(f'''<g class="up" style="animation-delay:.3s">
  <rect x="{px}" y="86" width="{pw}" height="216" rx="14" fill="#0f0f18" stroke="#fff" stroke-opacity=".07"/>
  <text x="{px + 22}" y="116" class="mono" font-size="12" letter-spacing="1" fill="#94a3b8">TOP LANGAGES</text>
  <text x="{px + pw - 22}" y="116" text-anchor="end" class="mono" font-size="11" fill="#475569">par volume de code</text>''')
    bx, bw = px + 22, pw - 44
    a(f'<clipPath id="barclip"><rect x="{bx}" y="134" width="{bw}" height="12" rx="6"/></clipPath><g clip-path="url(#barclip)"><rect x="{bx}" y="134" width="{bw}" height="12" fill="#1e1e2e"/>')
    cx = bx
    for i, (n, col, p) in enumerate(langs):
        w = bw * p
        a(f'<rect class="grow" style="animation-delay:{.5 + i * .08:.2f}s" x="{cx:.1f}" y="134" width="{max(w, .5):.1f}" height="12" fill="{col}"/>')
        cx += w
    a('</g>')
    for i, (n, col, p) in enumerate(langs[:8]):
        x = bx + (i % 2) * (bw / 2 + 10)
        y = 182 + (i // 2) * 30
        a(f'''<g class="fade" style="animation-delay:{.7 + i * .06:.2f}s">
  <circle cx="{x + 6}" cy="{y - 4}" r="5" fill="{col}"/>
  <text x="{x + 20}" y="{y}" class="sans" font-size="14" fill="#e2e8f0">{escape(n)}</text>
  <text x="{x + bw / 2 - 20}" y="{y}" text-anchor="end" class="mono" font-size="13" fill="#94a3b8">{p * 100:.1f}%</text>
</g>''')
    a('</g>')

    # weekly contributions area chart
    cx0, cy0, cw, ch = 40, 340, 1120, 96
    peak = max(weekly) if weekly and max(weekly) else 1
    n = max(len(weekly) - 1, 1)
    pts = [(cx0 + i * cw / n, cy0 + ch - (v / peak) * (ch - 8)) for i, v in enumerate(weekly)]
    line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{line} L{cx0 + cw},{cy0 + ch} L{cx0},{cy0 + ch} Z"
    pi = weekly.index(max(weekly)) if weekly else 0
    pxp, pyp = pts[pi] if pts else (cx0, cy0)
    a(f'''<text x="40" y="326" class="mono" font-size="12" letter-spacing="1" fill="#94a3b8">CONTRIBUTIONS / SEMAINE · 52 SEMAINES</text>
<text x="1160" y="326" text-anchor="end" class="mono" font-size="11" fill="#475569">pic : {peak} en une semaine</text>
<line x1="{cx0}" y1="{cy0 + ch}" x2="{cx0 + cw}" y2="{cy0 + ch}" stroke="#1e1e2e"/>
<path class="fade" style="animation-delay:1.4s" d="{area}" fill="url(#areagrad)"/>
<path class="draw" d="{line}" pathLength="1" stroke="url(#linegrad)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
<g class="fade" style="animation-delay:2.2s"><circle class="ping" cx="{pxp:.1f}" cy="{pyp:.1f}" r="5" fill="#f472b6"/><circle cx="{pxp:.1f}" cy="{pyp:.1f}" r="4.5" fill="#f472b6" stroke="#07070c" stroke-width="2"/></g>''')

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
    body = "\n".join(out)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none">
<style>
  .mono {{ font-family: ui-monospace, 'SFMono-Regular', 'JetBrains Mono', 'Cascadia Code', Consolas, 'Liberation Mono', monospace; }}
  .sans {{ font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, Helvetica, Arial, sans-serif; }}
  .up {{ animation: up .7s cubic-bezier(.2,.8,.2,1) both; }}
  @keyframes up {{ from {{ opacity: 0; transform: translateY(14px); }} to {{ opacity: 1; transform: none; }} }}
  .fade {{ animation: fade .8s ease-out both; }}
  @keyframes fade {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
  .grow {{ transform-box: fill-box; transform-origin: left; animation: grow .9s cubic-bezier(.4,0,.2,1) both; }}
  @keyframes grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
  .draw {{ stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 2s cubic-bezier(.4,0,.2,1) .6s forwards; }}
  @keyframes draw {{ to {{ stroke-dashoffset: 0; }} }}
  .ping {{ transform-box: fill-box; transform-origin: center; animation: ping 2s ease-out infinite; }}
  @keyframes ping {{ from {{ transform: scale(1); opacity: .7; }} to {{ transform: scale(3.5); opacity: 0; }} }}
</style>
<defs>
  <clipPath id="card"><rect width="{W}" height="{H}" rx="22"/></clipPath>
  <linearGradient id="linegrad" x1="0" x2="1"><stop offset="0" stop-color="#a78bfa"/><stop offset=".5" stop-color="#22d3ee"/><stop offset="1" stop-color="#f472b6"/></linearGradient>
  <linearGradient id="areagrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7c3aed" stop-opacity=".35"/><stop offset="1" stop-color="#7c3aed" stop-opacity="0"/></linearGradient>
  <linearGradient id="edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f472b6" stop-opacity=".6"/><stop offset=".5" stop-color="#fff" stop-opacity=".06"/><stop offset="1" stop-color="#22d3ee" stop-opacity=".6"/></linearGradient>
  <radialGradient id="glow" cx="15%" cy="100%" r="60%"><stop offset="0" stop-color="#7c3aed" stop-opacity=".18"/><stop offset="1" stop-color="#7c3aed" stop-opacity="0"/></radialGradient>
</defs>
<g clip-path="url(#card)">
<rect width="{W}" height="{H}" fill="#07070c"/>
<rect width="{W}" height="{H}" fill="url(#glow)"/>
<text x="40" y="54" class="mono" font-size="20" fill="#e2e8f0"><tspan fill="#64748b">//</tspan> stats<tspan fill="#a78bfa">.live</tspan><tspan fill="#94a3b8">()</tspan></text>
<circle class="ping" cx="{W - 300}" cy="48" r="4" fill="#34d399"/><circle cx="{W - 300}" cy="48" r="4" fill="#34d399"/>
<text x="{W - 40}" y="52" text-anchor="end" class="mono" font-size="12" fill="#64748b">auto-généré · {stamp}</text>
{body}
</g>
<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="21.5" stroke="url(#edge)" stroke-width="1.5"/>
</svg>
'''


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "--demo":
        user, out = demo(), sys.argv[2]
    else:
        login = os.environ.get("GH_LOGIN") or os.environ["GITHUB_REPOSITORY_OWNER"]
        user, out = fetch(login, os.environ["GITHUB_TOKEN"]), "assets/generated/stats.svg"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(user))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
