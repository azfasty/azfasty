#!/usr/bin/env python3
import datetime as dt
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("STATS_USER", "azfasty")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT = sys.argv[1] if len(sys.argv) > 1 else "dist"

BG, LINE, TITLE, TEXT, DIM = "#0d0d0d", "#1f1f1f", "#f2f2f2", "#9a9a9a", "#5a5a5a"
FONT = "ui-monospace,SFMono-Regular,'JetBrains Mono',Menlo,Consolas,monospace"
SHADES = ["#f2f2f2", "#c8c8c8", "#a0a0a0", "#7a7a7a", "#5a5a5a", "#444444", "#333333", "#262626"]


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(json.dumps(body["errors"]))
    return body["data"]


def fetch():
    base = gql(
        """query($u:String!){ user(login:$u){
            createdAt
            followers{ totalCount }
            repositories(ownerAffiliations:OWNER, privacy:PUBLIC, isFork:false, first:100){
                totalCount
                nodes{ stargazerCount languages(first:10, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name } } } }
            }
            contributionsCollection{
                totalCommitContributions restrictedContributionsCount
                contributionCalendar{ totalContributions }
            }
        }}""",
        u=USER,
    )["user"]

    days = {}
    start = dt.datetime.fromisoformat(base["createdAt"].replace("Z", "+00:00")).date()
    today = dt.datetime.now(dt.timezone.utc).date()
    cur = start
    while cur <= today:
        end = min(cur.replace(year=cur.year + 1) - dt.timedelta(days=1), today)
        cal = gql(
            """query($u:String!,$f:DateTime!,$t:DateTime!){ user(login:$u){
                contributionsCollection(from:$f, to:$t){ contributionCalendar{ weeks{ contributionDays{ date contributionCount } } } }
            }}""",
            u=USER, f=f"{cur}T00:00:00Z", t=f"{end}T23:59:59Z",
        )["user"]["contributionsCollection"]["contributionCalendar"]
        for w in cal["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
        cur = end + dt.timedelta(days=1)
    return base, days, today


def streaks(days, today):
    dates = sorted(days)
    longest = run = 0
    best_start = best_end = run_start = None
    for d in dates:
        if days[d] > 0:
            if run == 0:
                run_start = d
            run += 1
            if run > longest:
                longest, best_start, best_end = run, run_start, d
        else:
            run = 0
    current = 0
    cur_start = cur_end = None
    d = today
    if days.get(str(d), 0) == 0:
        d -= dt.timedelta(days=1)
    while days.get(str(d), 0) > 0:
        current += 1
        cur_end = cur_end or str(d)
        cur_start = str(d)
        d -= dt.timedelta(days=1)
    return current, cur_start, cur_end, longest, best_start, best_end


def fmt_day(s):
    if not s:
        return "—"
    d = dt.date.fromisoformat(s)
    return d.strftime("%b %-d, %Y").lower()


def card(w, h, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<style>text{{font-family:{FONT}}}</style>'
        f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="6" fill="{BG}" stroke="{LINE}"/>'
        f"{body}</svg>\n"
    )


def stats_svg(base, days):
    repos = base["repositories"]
    cc = base["contributionsCollection"]
    rows = [
        ("contributions (year)", cc["contributionCalendar"]["totalContributions"]),
        ("contributions (all time)", sum(days.values())),
        ("public commits (year)", cc["totalCommitContributions"]),
        ("stars", sum(n["stargazerCount"] for n in repos["nodes"])),
        ("public repos", repos["totalCount"]),
        ("followers", base["followers"]["totalCount"]),
    ]
    out = [f'<text x="24" y="34" fill="{TITLE}" font-size="15" font-weight="700">~/ $ stats</text>']
    for i, (k, v) in enumerate(rows):
        y = 64 + i * 21
        out.append(f'<text x="24" y="{y}" fill="{TEXT}" font-size="12.5">{escape(k)}</text>')
        out.append(f'<text x="336" y="{y}" fill="{TITLE}" font-size="12.5" font-weight="700" text-anchor="end">{v:,}</text>')
    return card(360, 190, "".join(out))


def langs_svg(base, n=8):
    total = {}
    for repo in base["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            total[e["node"]["name"]] = total.get(e["node"]["name"], 0) + e["size"]
    top = sorted(total.items(), key=lambda kv: -kv[1])[:n]
    s = sum(v for _, v in top) or 1
    out = [f'<text x="24" y="34" fill="{TITLE}" font-size="15" font-weight="700">~/ $ langs</text>']
    x, bw = 24.0, 312.0
    out.append(f'<clipPath id="r"><rect x="24" y="50" width="{bw}" height="8" rx="4"/></clipPath><g clip-path="url(#r)">')
    for i, (_, v) in enumerate(top):
        wv = bw * v / s
        out.append(f'<rect x="{x:.2f}" y="50" width="{wv + 0.5:.2f}" height="8" fill="{SHADES[i % len(SHADES)]}"/>')
        x += wv
    out.append("</g>")
    for i, (name, v) in enumerate(top):
        cx = 24 + (i % 2) * 160
        y = 86 + (i // 2) * 24
        out.append(f'<circle cx="{cx + 5}" cy="{y - 4}" r="5" fill="{SHADES[i % len(SHADES)]}"/>')
        out.append(f'<text x="{cx + 16}" y="{y}" fill="{TEXT}" font-size="12">{escape(name.lower())} <tspan fill="{DIM}">{100 * v / s:.1f}%</tspan></text>')
    return card(360, 190, "".join(out))


def streak_svg(days, today):
    total = sum(days.values())
    first = min((d for d, c in days.items() if c > 0), default=None)
    cur, cs, ce, best, bs, be = streaks(days, today)
    cols = [
        (f"{total:,}", "total contributions", f"{fmt_day(first)} – present"),
        (f"{cur}", "current streak", f"{fmt_day(cs)} – {fmt_day(ce)}" if cur else "start one today"),
        (f"{best}", "longest streak", f"{fmt_day(bs)} – {fmt_day(be)}" if best else "—"),
    ]
    out = []
    w = 740
    for i, (num, label, sub) in enumerate(cols):
        cx = w / 6 * (2 * i + 1)
        big = i == 1
        if big:
            out.append(f'<circle cx="{cx}" cy="70" r="38" fill="none" stroke="{TITLE}" stroke-width="3"/>')
        out.append(f'<text x="{cx}" y="{80 if big else 78}" fill="{TITLE}" font-size="{28 if big else 26}" font-weight="700" text-anchor="middle">{num}</text>')
        out.append(f'<text x="{cx}" y="138" fill="{TITLE if big else "#c8c8c8"}" font-size="13" text-anchor="middle">{label}</text>')
        out.append(f'<text x="{cx}" y="160" fill="#7a7a7a" font-size="11" text-anchor="middle">{escape(sub)}</text>')
    for i in (1, 2):
        out.append(f'<line x1="{w / 3 * i}" y1="30" x2="{w / 3 * i}" y2="165" stroke="{LINE}"/>')
    return card(w, 195, "".join(out))


def main():
    base, days, today = fetch()
    os.makedirs(OUT, exist_ok=True)
    for name, svg in (("stats.svg", stats_svg(base, days)), ("langs.svg", langs_svg(base)), ("streak.svg", streak_svg(days, today))):
        with open(os.path.join(OUT, name), "w") as f:
            f.write(svg)
    print("ok", sum(days.values()), "contributions")


main()
