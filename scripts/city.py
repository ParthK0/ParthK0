"""Turns a GitHub contribution calendar into an isometric storm city (SVG)."""
import datetime as dt, html, json, math, os, random, re, sys, urllib.request

user, out = sys.argv[1], sys.argv[2]
req = urllib.request.Request(f"https://github.com/users/{user}/contributions",
                             headers={"User-Agent": "city", "X-Requested-With": "XMLHttpRequest"})
page = urllib.request.urlopen(req, timeout=30).read().decode()

cells = {}
for tag in re.findall(r"<td[^>]*data-date[^>]*>", page):
    a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
    cells[a["id"]] = a["data-date"]
days = {}
for cid, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>\s*([^<]+)', page):
    if cid in cells:
        m = re.match(r"([\d,]+) contribution", text)
        days[dt.date.fromisoformat(cells[cid])] = int(m[1].replace(",", "")) if m else 0
if len(days) < 300:
    sys.exit("Could not read the calendar; GitHub's page layout may have changed.")

dates = sorted(days)
start = dates[0] - dt.timedelta((dates[0].weekday() + 1) % 7)
total, peak = sum(days.values()), max(days.values()) or 1
best = max(dates, key=days.get)
W, H, TW, TH, OX, OY = 1100, 630, 17, 8, 125, 118
random.seed(3)

def pos(d):
    week, dow = divmod((d - start).days, 7)
    return OX + (week - dow) * TW, OY + (week + dow) * TH

def height(n):
    return 0 if n == 0 else 10 + 120 * math.sqrt(n / peak)

def poly(pts, fill, extra=""):
    return f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="{fill}" {extra}/>'

def link(d):
    return f"https://github.com/{user}?tab=overview&amp;from={d}&amp;to={d}"

def visitors(limit=12):
    """Usernames from issues titled 'Add my car', newest first. Only logins are used."""
    head = {"User-Agent": "city", "Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        head["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    url = f"https://api.github.com/repos/{user}/{user}/issues?state=all&per_page=100"
    try:
        issues = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=30))
    except OSError as e:
        print("Visitor cars skipped:", e)
        return []
    names = [i["user"]["login"] for i in issues
             if "pull_request" not in i and i["title"].strip().lower() == "add my car"]
    return list(dict.fromkeys(names))[:limit]

guests = visitors()
sky = "#0D1117"

def at(week, dow):
    return OX + (week - dow) * TW, OY + (week + dow) * TH

weeks = (dates[-1] - start).days // 7 + 1

def road(dow, cars, seconds, names=()):
    ends = [at(-.5, dow - .6), at(weeks, dow - .6), at(weeks, dow + .6), at(-.5, dow + .6)]
    (x0, y0), (x1, y1) = at(-.5, dow), at(weeks, dow)
    out = [poly(ends, "#191627"), f'<path d="M{x0},{y0} L{x1},{y1}" stroke="#554780" stroke-dasharray="7 9"/>']
    cars += len(names)
    for i in range(cars):
        color = ("#F0ABFC", "#E5484D", "#E8E6F2", "#A78BFA")[i % 4]
        car = poly([(-9, -8), (-3, -8), (9, -1), (9, 4), (3, 4), (-9, -3)], color) + '<circle cx="9" cy="2" r="2" fill="#FFF7C2"/>'
        if i < len(names):
            n = html.escape(names[i])
            car = f'<a href="https://github.com/{n}" target="_blank">{car}<text y="{-13 - 11 * (i % 2)}" text-anchor="middle" font-size="10">@{n}</text></a>'
        out.append(f'<g transform="translate({x0+(x1-x0)*i/cars},{y0+(y1-y0)*i/cars})">{car}<animateTransform attributeName="transform" type="translate" from="{x0},{y0}" to="{x1},{y1}" dur="{seconds}s" begin="-{i * seconds / cars:.1f}s" repeatCount="indefinite"/></g>')
    return "".join(out)

def tree(x, y, rng):
    s = rng.uniform(.8, 1.25); leaf = rng.choice(("#3F6B5C", "#4F7D68", "#6B5B95"))
    trunk = f'<rect x="{x-1}" y="{y-5}" width="2" height="6" fill="#4A3B52"/>'
    if rng.random() < .5:
        return trunk + f'<circle cx="{x}" cy="{y-5-5*s:.1f}" r="{5.5*s:.1f}" fill="{leaf}"/>'
    return trunk + poly([(x - 6*s, y - 4), (x, y - 4 - 15*s), (x + 6*s, y - 4)], leaf)

def box(x, y, w, t, h, top):
    return (poly([(x-w, y-h), (x, y+t-h), (x, y+t), (x-w, y)], "#3B3160")
            + poly([(x, y+t-h), (x+w, y-h), (x+w, y), (x, y+t)], "#282142")
            + poly([(x, y-t-h), (x+w, y-h), (x, y+t-h), (x-w, y-h)], top))

def building(d, n):
    rng = random.Random(d.isoformat())  # same date, same design on every rebuild
    x, y = pos(d); h = height(n); r = math.sqrt(n / peak)
    top = "#F0ABFC" if d == best else "#D8CCF5" if r > .66 else "#A996DB" if r > .4 else "#7A68AE"
    w = (TW - 2) * rng.uniform(.72, 1); t = w * (TH - 1) / (TW - 2)
    style = rng.choice(("flat", "antenna", "tiered", "pyramid", "dome", "tank"))
    base = h * .68 if style == "tiered" else h
    parts = [poly([(x, y+t), (x+w, y), (x+w+9, y+4), (x+6, y+t+4)], "#000", 'opacity=".35"'),
             box(x, y, w, t, base, top),
             f'<path d="M{x-w:.1f},{y-base:.1f} L{x},{y+t-base:.1f} L{x+w:.1f},{y-base:.1f} M{x},{y+t-base:.1f} V{y+t:.1f}" fill="none" stroke="#E8E6F2" stroke-opacity=".28"/>']
    roof = y - h
    if style == "tiered":
        parts.append(box(x, y - h * .68, w * .6, t * .6, h * .32, top))
    elif style == "antenna":
        parts.append(f'<path d="M{x},{roof} v-16" stroke="#E8E6F2"/><circle class="w1" cx="{x}" cy="{roof-16}" r="2" fill="#E5484D"/>')
    elif style == "pyramid":
        parts.append(poly([(x-w, roof), (x, roof+t), (x, roof-15)], "#8B7BB5") + poly([(x, roof+t), (x+w, roof), (x, roof-15)], "#554780"))
    elif style == "dome":
        parts.append(f'<path d="M{x-w*.6:.1f},{roof} a{w*.6:.1f},{w*.6:.1f} 0 0 1 {w*1.2:.1f},0 z" fill="#C4B5FD"/>')
    elif style == "tank":
        parts.append(f'<path d="M{x-4},{roof} v-5 m8,5 v-5" stroke="#8B7BB5"/><rect x="{x-6}" y="{roof-13}" width="12" height="8" rx="2" fill="#6D5A9E"/>')
    lit = rng.choice(("#F5D0FE", "#FFF1B8", "#BAE6FD")); gap = rng.choice((8, 10, 13)); wide = rng.choice((3, 5))
    limit = h * .68 if style == "tiered" else h
    for k in range(int((limit - 6) // gap)):
        for side in (-1, 1):
            if rng.random() < .5:
                cls = f' class="w{rng.randint(1,3)}"' if rng.random() < .12 else ""
                parts.append(f'<rect{cls} x="{x + side*w*.5 - wide/2:.1f}" y="{y + t*.5 - 8 - k*gap:.1f}" width="{wide}" height="4" fill="{lit}" opacity=".8"/>')
    return f'<a href="{link(d)}" target="_blank"><g class="b"><title>{d:%d %b %Y}: {n} contributions</title>{"".join(parts)}</g></a>'

city = [road(-1.4, 5, 22)]
for d in sorted(dates, key=lambda d: (pos(d)[1], pos(d)[0])):  # back to front
    x, y = pos(d)
    if days[d]:
        city.append(building(d, days[d]))
        continue
    city.append(poly([(x, y-TH+1), (x+TW-2, y), (x, y+TH-1), (x-TW+2, y)], "#1D1930"))
    rng = random.Random(d.isoformat())
    if rng.random() < .3:
        city.append(tree(x, y, rng))
city.append(road(7.6, 6, 17, guests))
for week in range(2, weeks, 3):
    city.append(tree(*at(week, 9), random.Random(week)))

LANDMARKS = [("AetherFace", "FaceRecognitionJavaFX", "#67E8F9", 500, 221),
             ("PROBE", None, "#FBBF24", 650, 296),
             ("AlphaForge", "AlphaForge", "#86EFAC", 800, 371)]
for name, repo, color, x, y in LANDMARKS:
    art = poly([(x, y-14), (x+30, y), (x, y+14), (x-30, y)], "#231E38", f'stroke="{color}"')
    if name == "AetherFace":  # watchtower with a scanning eye
        art += box(x, y, 12, 6, 62, "#8B7BB5") + f'<circle cx="{x}" cy="{y-82}" r="12" fill="#0D1117" stroke="{color}" stroke-width="3"/><circle class="w1" cx="{x}" cy="{y-82}" r="4" fill="{color}"/>'
    elif name == "PROBE":  # radio dish
        art += box(x, y, 14, 7, 30, "#8B7BB5") + f'<path d="M{x},{y-37} v-20" stroke="#E8E6F2" stroke-width="2"/><path d="M{x-18},{y-68} q18,28 36,0 z" fill="{color}"/><circle class="w2" cx="{x}" cy="{y-75}" r="3" fill="{color}"/>'
    else:  # forge with rising chart
        for i, h in enumerate((24, 42, 64)):
            art += box(x - 16 + i * 16, y - 4 + i * 4, 7, 4, h, color)
    art += f'<text x="{x}" y="{y+30}" text-anchor="middle" font-size="13" font-weight="700">{name}</text>'
    if repo:
        art = f'<a href="https://github.com/{user}/{repo}" target="_blank">{art}</a>'
    city.append(f'<g class="b">{art}</g>')

n1, e1, s1, w1 = at(-1.2, -2.4), at(weeks + .4, -2.4), at(weeks + .4, 9.6), at(-1.2, 9.6)
down = lambda p: (p[0], p[1] + 16)
slab = (poly([w1, s1, down(s1), down(w1)], "#251F3D") + poly([s1, e1, down(e1), down(s1)], "#1A1630")
        + poly([n1, e1, s1, w1], "#141122", 'stroke="#554780"'))
for week in range(0, weeks, 4):
    x, y = at(week, 6.5)
    city.append(f'<path d="M{x},{y} v-15" stroke="#6D5A9E" stroke-width="1.5"/><circle cx="{x}" cy="{y-16}" r="6" fill="#FDE68A" opacity=".14"/><circle cx="{x}" cy="{y-16}" r="2" fill="#FDE68A"/>')

bx, by = pos(best); by -= height(days[best])
pts = [(bx + (random.uniform(-28, 28) if i < 9 else 0), by * i / 9) for i in range(10)]
bolt = "M" + " L".join(f"{x:.0f},{y:.0f}" for x, y in pts)
tx, ty = pos(dates[-1]); ty -= height(days[dates[-1]]) + 16

streak = longest = 0
for d in dates:
    streak = streak + 1 if days[d] else 0
    longest = max(longest, streak)
stars = "".join(f'<circle cx="{random.randint(0,W)}" cy="{random.randint(0,260)}" r="1" fill="#E8E6F2" opacity=".5"/>' for _ in range(70))

open(out, "w").write(f'''<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="{H}" viewBox="-70 0 1180 {H}">
<style>text{{font-family:'Segoe UI',-apple-system,Helvetica,Arial,sans-serif;fill:#ECEAF6}}
.w1{{animation:b 3s steps(1) infinite}}.w2{{animation:b 5s steps(1) infinite}}.w3{{animation:b 7s steps(1) infinite}}
@keyframes b{{50%{{opacity:.1}}}}
.z{{opacity:0;animation:z 6s linear infinite}}@keyframes z{{0%,7%,11%{{opacity:1}}9%,16%,100%{{opacity:0}}}}
.t{{animation:b 1.6s steps(1) infinite}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.z{{opacity:.8}}}}</style>
<defs><linearGradient id="sk" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#0D1117"/><stop offset="1" stop-color="#1B1630"/></linearGradient>
<radialGradient id="haze"><stop stop-color="#8B5CF6" stop-opacity=".28"/><stop offset="1" stop-color="#8B5CF6" stop-opacity="0"/></radialGradient></defs>
<rect x="-70" width="1180" height="{H}" rx="18" fill="url(#sk)"/><rect x="-69.5" y=".5" width="1179" height="{H-1}" rx="18" fill="none" stroke="#2E2845"/>
<ellipse cx="560" cy="380" rx="560" ry="300" fill="url(#haze)"/>{stars}
{slab}
{"".join(city)}
<path class="z" d="{bolt}" fill="none" stroke="#E879F9" stroke-width="7" opacity=".3"/><path class="z" d="{bolt}" fill="none" stroke="#FBE8FF" stroke-width="2"/>
<circle class="t" cx="{tx:.0f}" cy="{ty:.0f}" r="4" fill="#E5484D"/>
<text x="1070" y="56" text-anchor="end" font-size="30" font-weight="800">Storm City</text>
<text x="1070" y="86" text-anchor="end" font-size="16">{total:,} contributions in the last year</text>
<text x="40" y="572" font-size="16">Longest streak: {longest} days</text>
<text x="40" y="600" font-size="16">Lightning strikes {best:%d %B %Y}: {days[best]} contributions</text>
<text x="1070" y="112" text-anchor="end" font-size="13" opacity=".7">Updated {dt.datetime.now(dt.timezone.utc):%d %b %Y, %H:%M} UTC</text>
</svg>''')
print(total, longest, best, days[best])

svg = open(out).read()
open(out.replace("city.svg", "index.html"), "w").write(
    '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
    f'<title>{user} | 3D Contribution City</title><style>body{{margin:0;background:#0D1117}}svg{{width:100%;min-width:900px;height:auto}}'
    '.b:hover{filter:brightness(1.8);cursor:pointer}p{font:16px sans-serif;text-align:center}a{cursor:pointer}p a{color:#F0ABFC}</style>'
    '<p><a href="3d.html" target="_blank" rel="noopener noreferrer">Fly around in 3D</a></p>' + svg)

data = dict(user=user, sky=sky, guests=guests,
            days=[[(d - start).days // 7, (d - start).days % 7, str(d), days[d], round(height(days[d]) / 8, 2)] for d in dates],
            marks=[[n, r, c] for n, r, c, *_ in LANDMARKS])
template = open(os.path.join(os.path.dirname(__file__), "3d.html")).read()
open(out.replace("city.svg", "3d.html"), "w").write(template.replace("__DATA__", json.dumps(data)))
