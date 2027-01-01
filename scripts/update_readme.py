"""Redraw the numbers in the profile README from live GitHub data.

Updates the front picture, the fireworks, the career timeline and the text around them. Runs daily from
.github/workflows/update-readme.yml; by hand: GITHUB_TOKEN=$(gh auth token) python3 scripts/update_readme.py
"""
import json, math, os, random, re, sys, urllib.request
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import quote_plus

ROOT = Path(__file__).resolve().parent.parent
ME = 'gagan-baghel'
SEARCH = f'is:pr is:merged author:{ME} -user:{ME} -repo:PallaviBobde/interview-ai-frontend'  # client work, not open source
FEATURED = ['huggingface/transformers', 'docling-project/docling', 'pcottle/learnGitBranching', 'recharts/recharts',
            'gelenmedya/rustyfiles', 'allinurl/goaccess', 'compiler-explorer/compiler-explorer', 'expo/exact', 'docsifyjs/docsify']
# Firework colours. A project in neither list is drawn as a developer tool.
AI = set('transformers docling unstructured qdrant-client pygraphistry PyTables agentic_security compromise agentbus openchamber rakazo DeepCode'.split())
APPS = set('rustyfiles Thaw vicinae persona f3-nation smalltv-mod pdfcraft'.split())
# Timeline: name, what it is, start, colour, repo (None if private), last commit if the repo can't be read.
PROJECTS = [
    ('IntelleCraft', 'learning platform', '2024-07-11', '#5C9DF0', 'EdTechPlatform', '2026-11-13'),
    ('Linkstore', 'creator storefronts', '2024-11-16', '#49B4CC', 'linkstore', '2026-09-24'),
    ('Kostry', 'branching fiction', '2026-01-14', '#FF6A3D', 'Kostry', '2026-11-17'),
    ('MediFlow', 'clinic software', '2026-02-24', '#3FBFA6', 'ClinicManagementSystem', '2026-09-03'),
    ('Relate', 'peer support', '2026-07-04', '#9B7BE8', 'crosspath', '2026-07-17'),
    ('LexOrchestrate', 'legal AI', '2026-07-09', '#E8455F', None, '2026-12-19'),
    ('Forge', 'AI agent teams', '2026-08-05', '#F2A23C', 'forge', '2026-12-30'),
    ('Receiptful', 'expenses', '2026-08-08', '#B4B866', 'receiptful', '2026-09-03'),
    ('career-ops studio', '', '2026-09-04', '#8693E6', 'career-ops-studio', '2026-09-24'),
]
# Smaller projects: a short twig on the day each one started.
SMALLER = [
    ('Email Manager', 'inbox cleaner', '2021-06-26'),
    ('JavaScript builds', '', '2022-05-20'),
    ('Design Patterns', '', '2022-05-30'),
    ('Data structures', 'in C++', '2022-08-27'),
    ('Telegram IoT Bot', '', '2023-02-07'),
    ('AI Image Generator', '', '2023-02-20'),
    ('Spotify clone', '', '2024-01-14'),
    ('ButtlerAI', 'Gemini chat', '2024-07-10'),
    ('Bright Smiles', 'dental site', '2024-07-29'),
    ('Legal Excellence', 'law firm site', '2024-12-18'),
    ('Supes', 'motorcycle brand', '2025-12-15'),
    ('PersonaPost', 'LinkedIn writer', '2025-12-19'),
    ('Consistency Manager', 'sprint tracker', '2025-12-29'),
    ('7 websites', 'CINEVERSE, Wagasa, Balanz and more', '2026-03-07'),
    ('AI Clinic Receptionist', 'books by phone', '2026-03-15'),
    ('dataScraper', 'ETL pipeline', '2026-04-24'),
    ('Gym Manager', 'memberships and billing', '2026-08-01'),
    ('6 brand sites', 'ELECTRA, LUXORIA and more', '2026-08-07'),
    ('Glow Salon', 'booking', '2026-08-08'),
    ('Serene Marketplace', 'home services', '2026-08-08'),
    ('Discovery Intelligence', 'call reports', '2026-08-08'),
    ('Fitope', 'fitness and nutrition', '2026-09-12'),
    ('PAP', 'post a plan', '2026-09-12'),
    ('ShopSync', 'commerce app', '2026-09-24'),
    ('Dwello', 'property manager', '2026-11-29'),
    ('JD Resume', '', '2026-12-25'),
]
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
STILL = '@media (prefers-reduced-motion:reduce){*{animation:none!important}}'


def graphql(query, **variables):
    request = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': query, 'variables': variables}).encode(),
                                     {'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN'], 'User-Agent': 'readme-updater'})
    with urllib.request.urlopen(request, timeout=30) as response:
        reply = json.load(response)
    # A repo that was made private or renamed comes back empty; that must not stop the count.
    errors = [e for e in reply.get('errors', []) if e.get('type') != 'NOT_FOUND']
    if errors or not reply.get('data'):
        sys.exit(f"GitHub API error: {errors or reply}")
    return reply['data']


def fetch():
    counts, stars, after = Counter(), {}, None
    while True:
        page = graphql('''query($q:String!,$after:String){search(query:$q,type:ISSUE,first:100,after:$after){issueCount
            pageInfo{hasNextPage endCursor} nodes{...on PullRequest{repository{nameWithOwner stargazerCount}}}}}''', q=SEARCH, after=after)['search']
        for pr in page['nodes']:
            repo = pr['repository']
            counts[repo['nameWithOwner']] += 1
            stars[repo['nameWithOwner']] = repo['stargazerCount']
        if not page['pageInfo']['hasNextPage']:
            break
        after = page['pageInfo']['endCursor']
    if sum(counts.values()) != page['issueCount']:
        sys.exit('GitHub returned an incomplete list; nothing changed')
    fields = ' '.join(f'p{i}:repository(owner:"{ME}",name:"{p[4]}"){{defaultBranchRef{{target{{...on Commit{{committedDate}}}}}}}}'
                      for i, p in enumerate(PROJECTS) if p[4])
    repos = graphql('{' + fields + '}')
    last = {p[0]: repos[f'p{i}']['defaultBranchRef']['target']['committedDate'][:10] if repos.get(f'p{i}') else p[5] for i, p in enumerate(PROJECTS)}
    return counts, stars, last


RED, INK, MUTE = '#FF4B3E', '#F3F1F7', '#A3A8C0'
KINDS = (('AI and data', '#FF5A4C'), ('Developer tools', '#FFB84D'), ('Apps', '#8FB8FF'))


def n(v):
    return f'{v:.1f}'.rstrip('0').rstrip('.')


def mix(a, b, t):
    return '#' + ''.join(f'{round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t):02X}' for i in (1, 3, 5))


def text(x, y, size, s, fill=INK, weight=400, anchor='start', extra=''):
    return f'<text x="{n(x)}" y="{n(y)}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" {extra}>{s}</text>'


def path(d, colour, width=1, extra='', fill='none'):
    return f'<path d="{d}" fill="{fill}" stroke="{colour}" stroke-width="{width}" {extra}/>'


def dot(x, y, r, fill, extra=''):
    return f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{fill}" {extra}/>'


def oval(x, y, rx, ry, fill, extra=''):
    return f'<ellipse cx="{n(x)}" cy="{n(y)}" rx="{n(rx)}" ry="{n(ry)}" fill="{fill}" {extra}/>'


def rect(x, y, w, h, fill, extra=''):
    return f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" fill="{fill}" {extra}/>'


def fade(name, stops, across=False, extra=''):
    """A linear gradient from (offset, colour, opacity) stops."""
    return (f'<linearGradient id="{name}" {extra or f"""x1="0" y1="0" x2="{int(across)}" y2="{int(not across)}" """}>'
            + ''.join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o, c, a in stops) + '</linearGradient>')


def glow(name, colour, strength):
    return (f'<radialGradient id="{name}"><stop offset="0" stop-color="{colour}" stop-opacity="{strength}"/><stop offset=".45" stop-color="{colour}" '
            f'stop-opacity="{strength * .35:.2f}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/></radialGradient>')


def svg(name, w, h, label, defs, body, css=''):
    (ROOT / 'assets' / f'{name}.svg').write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{label}" font-family="{SANS}">'
        f'<style>.p{{animation:p 4s ease-in-out infinite}}@keyframes p{{50%{{opacity:.55}}}}{css}{STILL}</style>'
        f'<defs><clipPath id="c"><rect width="{w}" height="{h}" rx="12"/></clipPath>'
        f'<filter id="s" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="2.2"/></filter>{defs}</defs>'
        f'<g clip-path="url(#c)">{body}</g></svg>\n')


def heading(title, lines, phone):
    x = 26 if phone else 40
    return text(x, 58 if phone else 70, 27 if phone else 28, title, INK, 700, extra='letter-spacing="-.6"') + ''.join(
        text(x, (84 if phone else 96) + 19 * i, 13.5, s, '#B4B8C8' if phone else MUTE) for i, s in enumerate(lines))


def fireworks(counts, stars, phone=False):
    """Fireworks over the finish straight: one per project, one bright spark per merged PR, higher for more stars."""
    order = []
    for i, repo in enumerate(sorted(stars, key=lambda r: (-stars[r], r))):
        order.append(repo) if i % 2 else order.insert(0, repo)
    W, B, scale = (414, 470, .62) if phone else (828, 505, 1)  # B: where the sky meets the track
    TR, side = (42, 22) if phone else (58, 52)
    H = B + TR + (110 if phone else 119)
    step = (W - 2 * side) / max(1, len(order) - 1)
    size = n(min(9.5 if phone else 11, step * .92))  # labels shrink before they can touch
    defs = (fade('bg', [(0, '#07080C', 1), (.6, '#0B0A10', 1), (1, '#140B0D', 1)]) + glow('red', '#FF5A3C', .3) + glow('lamp', '#FFE2C4', .45)
            + glow('dark', '#000000', .9) + ''.join(glow(f'k{i}', c, .5) for i, (_, c) in enumerate(KINDS))
            + fade('road', [(0, '#1B1A20', 1), (.25, '#131318', 1), (1, '#0C0C10', 1)])
            + fade('t0', [(0, '#FF3B2A', 0), (1, '#FF5A46', .95)], True) + fade('t1', [(0, '#2E7BFF', 0), (1, '#6BA4FF', .95)], True))
    sky = halos = labels = ''
    placed = []
    for i in sorted(range(len(order)), key=lambda i: (-counts[order[i]], i)):  # the big ones choose their place first
        repo = order[i]
        name, prs, rng = repo.split('/')[1], counts[repo], random.Random(repo)
        x, r = side + i * step, (13 + min(prs, 14) ** .72 * 6.6) * scale
        # Rounded to 6px so ordinary star drift does not cause a commit every day.
        want = 6 * round((84 + 232 * math.log(max(stars[repo], 120) / 120) / math.log(175000 / 120) + (20 if i % 2 else -20)) / 6)
        best = None
        for shift in [0] + [v for q in range(1, 26) for v in (q * 6, -q * 6)]:
            y = B - max(r + 44, min(296 if phone else 345, want + shift))
            cost = sum(max(0, (r + b) * .8 - math.hypot(x - a, y - c)) for a, c, b in placed) + abs(shift) * .22
            if best is None or cost < best[0]:
                best = cost, y
        y = best[1]
        placed.append((x, y, r))
        kind = 0 if name in AI else 2 if name in APPS else 1
        colour = KINDS[kind][1]
        hot = mix(colour, '#FFFFFF', .55)
        defs += fade(f'u{i}', [(0, colour, .03), (.7, colour, .3), (1, hot, .95)], extra=f'gradientUnits="userSpaceOnUse" x1="0" y1="{B}" x2="0" y2="{n(y)}"')
        defs += (f'<radialGradient id="r{i}" gradientUnits="userSpaceOnUse" cx="{n(x)}" cy="{n(y)}" r="{n(r)}"><stop offset="0" stop-color="#FFF" stop-opacity=".95"/>'
                 f'<stop offset=".3" stop-color="{hot}" stop-opacity=".8"/><stop offset=".85" stop-color="{colour}" stop-opacity=".75"/>'
                 f'<stop offset="1" stop-color="{colour}" stop-opacity=".25"/></radialGradient>')
        halos += dot(x, y, r * 1.7, f'url(#k{kind})', f'opacity="{.42 if prs > 3 else .3}"')
        lean = rng.uniform(-1.5, 1.5) * scale
        sky += path(f'M{n(x + lean)} {B}Q{n(x + lean)} {n(B - (B - y) * .45)} {n(x)} {n(y)}', f'url(#u{i})', 1.1)

        def ray(a, length):
            ex, ey, drop = x + length * math.cos(a), y + length * math.sin(a), length * .13
            return (f'M{n(x + 2 * math.cos(a))} {n(y + 2 * math.sin(a))}Q{n(x + length * .6 * math.cos(a))} '
                    f'{n(y + length * .6 * math.sin(a) - drop * .5)} {n(ex)} {n(ey + drop)}'), ex, ey + drop

        bright = fine = dust = tips = ''
        spread = 2 * math.pi if prs > 3 else (0, 0, 1.5, 2.5)[prs]
        width = min(.62, spread / prs * .42) if prs > 3 else .5
        for j in range(prs):
            a = 2 * math.pi * j / prs - math.pi / 2 + .2 if prs > 3 else -math.pi / 2 + spread * (j - (prs - 1) / 2) / max(1, prs - 1)
            d, ex, ey = ray(a, r)
            bright += d
            tips += dot(ex, ey, 1.1 if phone else 1.5, '#FFF')
            for q in range(3 if phone else 6):
                d, ex, ey = ray(a + width * (q / (1 if phone else 2.5) - 1) + rng.uniform(-.05, .05), r * rng.uniform(.5, .88))
                fine += d
                dust += f'M{n(ex)} {n(ey)}h.01'
            for q in range(3):
                b, length = a + rng.uniform(-width, width), r * rng.uniform(.9, 1.22)
                dust += f'M{n(x + length * math.cos(b))} {n(y + length * math.sin(b) + length * .12)}h.01'
        sky += path(fine, f'url(#r{i})', .55, 'opacity=".6"') + path(bright, f'url(#r{i})', 1.2 if phone else 1.7, 'stroke-linecap="round"')
        sky += path(dust, hot, 1.1, f'opacity=".85" stroke-linecap="round" class="w" style="animation-delay:-{rng.uniform(0, 3):.1f}s"') + tips + dot(x, y, 1.9 * (.75 if phone else 1), '#FFF')
        big = repo in FEATURED
        turn = f'translate({n(x + lean + (3 if phone else 4))} {B + TR + (14 if phone else 27)}) rotate({-90 if phone else -50})'
        labels += f'<text transform="{turn}" text-anchor="end" font-size="{size}" font-weight="{600 if big else 400}" fill="{INK if big else "#A9ADBB"}">{name}</text>'
    # grandstands with crowd lights, and floodlights
    rng, stands, crowd, k = random.Random(8), f'M0 {B}', '', W / 828
    for x, w, h in ((0, 150, 20), (170, 120, 30), (318, 96, 16), (440, 170, 34), (640, 84, 18), (742, 90, 26)):
        x, w = x * k, w * k
        stands += f'L{n(x)} {B}L{n(x + 6 * k)} {n(B - h * .5)}L{n(x + w * .16)} {B - h}H{n(x + w)}V{B}'
        crowd += ''.join(f'M{n(rng.uniform(x + 12 * k, x + w - 5 * k))} {n(B - rng.uniform(3, h * .62))}h.01' for _ in range(round(w / 2)))
    night = ''.join(dot(rng.uniform(10, W - 10), rng.uniform(12, 330), rng.choice((.4, .5, .6, .9)), '#EDEBFF', f'opacity="{rng.uniform(.15, .55):.2f}"') for _ in range(60))
    lamps = ''.join(path(f'M{n(x * k)} {B}V{B - 52}', '#2A2530', 1.4) + rect(x * k - 7, B - 58, 14, 5, '#FFF4E8', 'rx="1" opacity=".8"') + oval(x * k, B - 55, 34, 20, 'url(#lamp)')
                    for x in (160, 305, 428, 626, 733))
    # the track: two cars chasing each other, drawn at desktop size and scaled for phones
    cars, road, zoom = json.loads((ROOT / 'scripts' / 'race-cars.json').read_text()), '', .72 if phone else 1
    long, tall = 168, 168 * 120 / 450
    for i, (x, y) in enumerate(((508, 47 - tall * .93), (262, 53 - tall * .93))):
        x -= 230 if phone else 0
        g = ''.join(rect(x - l + 14, y + tall * q, l, t, f'url(#t{i})', f'opacity="{o}"') for l, q, t, o in ((230, .5, 1.6, .9), (150, .3, 1, .6), (190, .74, 1, .55), (90, .62, .8, .5)))
        g += oval(x + long / 2, y + tall * .94, long * .52, 4.2, 'url(#dark)') + oval(x + long / 2, y + tall * .97, long * .6, 7, f'url(#k{2 * i})', 'opacity=".55"')
        road += f'<g class="c{i}">{g}<image x="{n(x)}" y="{n(y)}" width="{long}" height="{n(tall)}" href="{cars[i]}"/></g>'
    kerb = ''.join(rect(x, B, 14, 3.4, '#D8352A' if x // 14 % 2 else '#D9D6DA', 'opacity=".75"') for x in range(0, W, 14))
    track = (rect(0, B, W, TR, 'url(#road)') + kerb + path(f'M0 {B + TR - 4}H{W}', '#FFFFFF', 1.3, 'opacity=".5"')
             + path(f'M0 {n(B + 27 * zoom)}H{W}', '#FFFFFF', 1, 'opacity=".16" stroke-dasharray="26 22" class="d"') + f'<g transform="translate(0 {B}) scale({zoom})">{road}</g>')
    total = sum(counts.values())
    body = (rect(0, 0, W, H, 'url(#bg)') + night + oval(W / 2, B, W * .63, 150, 'url(#red)') + halos + sky + lamps + path(stands + 'Z', '#4A3436', .7, fill='#0B090D')
            + path(crowd, '#FFCFA0', 1, 'opacity=".6" stroke-linecap="round"') + rect(0, B, W, H - B, '#08080B') + track + labels)
    if phone:
        body += heading('Open source', [f'{total}+ pull requests merged in {len(counts)}+ projects.', 'Each bright spark is one. Higher means more stars.'], True)
    else:
        body += heading('Open source', ['Each firework is a project, each bright spark is a merged pull request. Higher means more stars.'], False)
        body += text(W - 40, 70, 28, f'{total}+', INK, 700, 'end', 'letter-spacing="-.6"') + text(W - 40, 96, 12, f'merged in {len(counts)}+ projects', MUTE, anchor='end')
    x = 26 if phone else 40
    for name, colour in KINDS:
        body += dot(x + 5, 126, 4, colour) + text(x + 16, 130, 12, name, '#C9CCD6', 500)
        x += 38 + len(name) * 6.6
    svg('fireworks-mobile' if phone else 'fireworks', W, H, f'Fireworks over a race track: {len(counts)} open source projects, one bright spark per merged pull request', defs, body,
        '.w{animation:w 3.4s ease-in-out infinite}@keyframes w{50%{opacity:.25}}.d{animation:d .5s linear infinite}@keyframes d{to{stroke-dashoffset:48}}'
        '.c0{animation:c0 7s linear -2.6s infinite}.c1{animation:c1 7s linear -2.6s infinite}@keyframes c0{from{transform:translateX(-700px)}to{transform:translateX(830px)}}'
        '@keyframes c1{0%{transform:translateX(-700px)}35%{transform:translateX(-110px)}70%{transform:translateX(430px)}100%{transform:translateX(850px)}}')


def year(iso):
    d = date.fromisoformat(iso)
    return d.year + (d.timetuple().tm_yday - 1) / 366


def career(counts, last, today):
    """A tree: education and jobs are the trunk, projects branch off above and below on the day they started.

    Main projects run to their latest commit; smaller ones are short twigs that only mark the start.
    """
    now = today.year + today.month / 12  # moves once a month, not once a day
    width, left, right = 1000, 30, 905
    widths = {2019: 40, 2020: 40, 2021: 48, 2022: 78, 2023: 132, 2024: 104, 2025: 48}  # busy years get more room

    def X(y):
        x = left
        for yr, w in widths.items():
            if y < yr + 1: return x + (y - yr) * w
            x += w
        return x + (y - 2026) / (now - 2026) * (right - x)

    items = [dict(name=n, about=a, x=X(year(s)), end=X(year(last[n])), colour=c, w=4, main=True) for n, a, s, c, _, _ in PROJECTS]
    items.append(dict(name='Open source', about=f'{len(counts)}+ projects, {sum(counts.values())}+ merged PRs',
                      x=X(year('2026-01-21')), end=right, colour=RED, w=13, main=True))
    items += [dict(name=n, about=a, x=X(year(s)), end=0, colour='#9AA1B3', w=2.5, main=False) for n, a, s in SMALLER]
    items.sort(key=lambda t: t['x'])
    sides = {'up': [], 'down': []}
    turn = {True: 0, False: 0}
    for t in items:  # alternate sides, except 2023: the Anything4Cloud bar sits above the trunk there
        side = 'down' if X(2022.95) < t['x'] < X(2023.95) else ('up', 'down')[turn[t['main']] % 2]
        turn[t['main']] += 1
        sides[side].append(t)
    size = lambda t: 48 if t['w'] > 6 else 33 if t['main'] else 21  # open source is the thickest branch
    span = lambda t: len(t['name']) * (11 if t['w'] > 6 else 8.5 if t['main'] else 7.3) + (7 + len(t['about']) * (7.8 if t['w'] > 6 else 6.4) if t['about'] else 0)  # rough text width
    for row in sides.values():
        for a, b in zip(row, row[1:]):
            b['x'] = max(b['x'], a['x'] + 5 + (a['w'] + b['w']) / 2)
        for t in row:
            room = width - 4 - (t['x'] + (10 if t['main'] else 24))
            if span(t) > room: t['about'] = ''
            t['end'] = max(t['end'], t['x'] + 20) if t['main'] else t['x'] + 12
            t['reach'] = max(t['end'], t['x'] + (10 if t['main'] else 21) + span(t)) + 6
        for i in range(len(row) - 1, -1, -1):  # further out than everything that starts underneath it, so lines never cross
            row[i]['lane'] = 1 + max((o['lane'] for o in row[i + 1:] if o['x'] < row[i]['reach']), default=-1)

    def offsets(row):
        tall = [max((size(t) for t in row if t['lane'] == n), default=0) for n in range(max(t['lane'] for t in row) + 1)]
        return [sum(tall[:n]) for n in range(len(tall) + 1)], tall

    (up, up_h), (down, down_h) = offsets(sides['up']), offsets(sides['down'])
    trunk = 10 + up[-1] + 12 + 20
    bottom = trunk + 20 + 12 + down[-1]
    for t in sides['up']:
        # Lift the oldest ones over the Anything4Cloud bar.
        top = trunk - 32 - (44 if t['x'] < X(2023) else 0) - up[t['lane']] - up_h[t['lane']]
        t['y'] = top + up_h[t['lane']] - (12 if t['w'] > 6 else 7 if t['main'] else 10)
    for t in sides['down']:
        t['y'] = trunk + 32 + down[t['lane']] + (36 if t['w'] > 6 else 26 if t['main'] else 10)

    scale, top = .8, 104
    W, H = 828, round(top + (bottom + 40) * scale + 14)
    defs = fade('bg', [(0, '#0A0B0E', 1), (1, '#07070A', 1)]) + glow('red', RED, .2) + fade('bar', [(0, '#2A2C34', 1), (.12, '#1A1B21', 1), (1, '#101115', 1)])
    lines = marks = ''
    for y in range(2019, int(now) + 1):
        lines += path(f'M{n(X(y))} 6V{n(bottom + 8)}', '#FFFFFF', 1, 'opacity=".055"') + text(X(y), bottom + 28, 15, y, '#8A8FA0', 500, 'middle')
    for i, (s, t) in enumerate([(-1, t) for t in sides['up']] + [(1, t) for t in sides['down']]):
        x, y, colour, wide = t['x'], t['y'], t['colour'], t['w'] > 6
        w = 10 if wide else 2.6 if t['main'] else 1.3
        d = f'M{n(x)} {trunk}V{n(y - s * 11)}Q{n(x)} {n(y)} {n(x + 11)} {n(y)}H{n(t["end"])}'
        defs += fade(f'l{i}', [(0, colour, .5 if wide else .25), (1, colour, 1)], extra=f'gradientUnits="userSpaceOnUse" x1="{n(x)}" y1="{trunk}" x2="{n(t["end"])}" y2="{n(y)}"')
        if t['main']:
            lines += path(d, f'url(#l{i})', w * 2.4, 'opacity=".3" filter="url(#s)"')
            marks += dot(t['end'], y, 8 if wide else 4.6, colour, 'opacity=".5" filter="url(#s)"')
        lines += path(d, f'url(#l{i})', w, 'stroke-linejoin="round"') + (path(d, '#FFE4DF', 1.4, 'opacity=".75" class="p"') if wide else '')
        marks += dot(t['end'], y, 5.5 if wide else 3 if t['main'] else 2.2, '#FFFFFF' if t['main'] else colour)
        tx, ty, big = (x + 14, y - 14, 20) if wide else (x + 10, y - 9, 15) if t['main'] else (x + 20, y + 4.5, 13.5)
        about = f'<tspan font-size="{big - 2}" font-weight="400" fill="#8B8FA0" dx="6">{t["about"]}</tspan>' if t['about'] else ''
        marks += text(tx, ty, big, t['name'] + about, INK if t['main'] else '#C6C9D4', 700 if t['main'] else 500)
    for start, stop, y, colour, title, role in ((2019.5, 2023.45, trunk, '#5C9DF0', 'B.E. Computer Science', 'Nagpur University'),
                                                (2023.0, 2023.93, trunk - 44, '#E9C14A', 'Anything4Cloud', 'Web Developer'),
                                                (2023.95, now, trunk, RED, 'Cybage Software', 'Software Developer, December 2023 to now')):
        a, b = X(start), X(stop)
        marks += rect(a, y - 20, b - a, 40, 'url(#bar)', 'rx="5" stroke="#3A3D48" stroke-width=".8"') + rect(a, y - 20, 4, 40, colour, 'rx="2"') + path(f'M{n(a + 6)} {n(y - 19.6)}H{n(b - 5)}', '#FFFFFF', .9, 'opacity=".45"')
        if b - a > 360:  # the current job is the main straight: dashes and a chequered line
            marks += path(f'M{n(a + 330)} {y}H{n(b - 40)}', '#FFFFFF', 1.2, 'opacity=".28" stroke-dasharray="14 12"')
            marks += ''.join(rect(b - 22 + q * 4, y - 19 + j * 4.75, 4, 4.75, '#E9EBF2', 'opacity=".85"') for q in range(4) for j in range(8) if (q + j) % 2)
        marks += text(a + 11, y - 2, 13.5 if b - a > 130 else 12.5, title, '#FFFFFF', 700) + text(a + 11, y + 13, 12, role, '#A9ADBB')
    svg('career', W, H, CAREER, defs, rect(0, 0, W, H, 'url(#bg)') + oval(600, top + trunk * scale, 460, 300, 'url(#red)') + f'<g transform="translate(18 {top}) scale({scale})">{lines}{marks}</g>'
        + heading('Experience and education', ['The main straight is my career. Every project pulls out on the day it started.'], False))


CAREER = ('Career timeline: Nagpur University 2019 to 2023, Anything4Cloud 2023, Cybage Software since December 2023, '
          'with projects and open source work branching off on the dates they started')


def career_phone(counts):
    """The same timeline as one vertical road, newest first."""
    rows = [(s, n_, a, c, 1) for n_, a, s, c, _, _ in PROJECTS] + [(s, n_, a, '#9AA1B3', 0) for n_, a, s in SMALLER]
    rows += [('2026-01-21', 'Open source', f'{len(counts)}+ projects, {sum(counts.values())}+ merged PRs', RED, 3),
             ('2023-12-13', 'Cybage Software', 'Software Developer, to now', RED, 3), ('2023-01-02', 'Anything4Cloud', 'Web Developer, 2023', '#E9C14A', 3),
             ('2019-07-01', 'B.E. Computer Science', 'Nagpur University, to 2023', '#5C9DF0', 3)]
    y, shown, body = 128, '', ''
    for start, name, about, colour, rank in sorted(rows, reverse=True):
        if start[:4] != shown:
            shown = start[:4]
            y += 12
            body += text(26, y + 5, 14, shown, '#8A8FA0', 600)
        if rank == 3:
            y += 8
            body += rect(98, y - 15, 290, 44, 'url(#bar)', 'rx="5" stroke="#3A3D48" stroke-width=".8"') + rect(98, y - 15, 4, 44, colour, 'rx="2"') + path(f'M82 {y + 7}H98', colour, 2)
            body += text(112, y + 3, 14.5, name, '#FFFFFF', 700) + text(112, y + 20, 12.5, about, '#A9ADBB') + dot(82, y + 7, 5, colour)
            y += 58
        else:
            size = 15 if rank else 13.5
            tail = f'<tspan font-size="{size - 2}" font-weight="400" fill="#9A9EAF" dx="6">{about}</tspan>' if about and len(name) * size * .56 + len(about) * (size - 2) * .52 < 290 else ''
            body += dot(82, y, 4 if rank else 2.6, colour) + text(98, y + 5, size, name + tail, INK if rank else '#C6C9D4', 700 if rank else 500)
            y += 27 if rank else 24
    H = y + 14
    road = path(f'M82 118V{H - 26}', '#1D1E25', 12, 'stroke-linecap="round"') + path(f'M82 118V{H - 26}', '#FFFFFF', 1, 'opacity=".35" stroke-dasharray="9 8"')
    svg('career-mobile', 414, H, CAREER, fade('bar', [(0, '#2A2C34', 1), (1, '#101115', 1)]), rect(0, 0, 414, H, '#08090C') + road + body
        + heading('Experience and education', ['The road so far, newest first.'], True))


def swap(source, pattern, new, times=1):
    """Replace, and fail loudly if the text it expects has been edited away."""
    result, found = re.subn(pattern, lambda _: new, source, flags=re.S)
    if found != times:
        sys.exit(f'expected {times} match(es) for {pattern!r}, found {found}; nothing more was written')
    return result


def front(name, counts):
    """Only the numbers in the front picture change; the car itself is a fixed drawing."""
    path_ = ROOT / 'assets' / f'{name}.svg'
    s = swap(path_.read_text(), r'(?<=>)\d+\+(?=</text>)', f'{sum(counts.values())}+')
    path_.write_text(swap(s, r'across \d+\+ open source projects', f'across {len(counts)}+ open source projects'))


def main():
    counts, stars, last = fetch()
    total, projects = sum(counts.values()), len(counts)
    readme = ROOT / 'README.md'
    s = readme.read_text()
    shown = int(re.search(r'(\d+)\+? merged pull requests\*\*', s)[1])
    if total < shown * .9:
        sys.exit(f'GitHub reports {total} pull requests but the README shows {shown}; nothing changed')
    s = swap(s, r'\d+\+ pull requests merged into \d+\+ open', f'{total}+ pull requests merged into {projects}+ open')
    s = swap(s, r'\d+\+? merged pull requests\*\*', f'{total}+ merged pull requests**')
    s = swap(s, r'Fireworks for \d+\+ open', f'Fireworks for {projects}+ open')
    links = ' · '.join(f'[{r.split("/")[1]}](https://github.com/{r}/pulls?q=is%3Apr+author%3A{ME})' for r in sorted(stars, key=lambda r: (-stars[r], r)))
    # Star order drifts, so the list is only rewritten when a project is added or removed.
    block = re.search(r'<summary><b>Browse all \d+\+ projects</b></summary>\n<br>\n\n(.*?)\n\n</details>', s, re.S)[1]
    if set(re.findall(r'github\.com/([^/]+/[^/]+)/pulls', block)) != set(counts):
        s = s.replace(block, links)
    s = swap(s, r'Browse all \d+\+ projects', f'Browse all {projects}+ projects')
    s = swap(s, r'\(https://github\.com/search\?q=[^)]*\)', f'(https://github.com/search?q={quote_plus(SEARCH)}&type=pullrequests)')
    for name in ('front', 'front-mobile'):
        front(name, counts)
    fireworks(counts, stars)
    fireworks(counts, stars, phone=True)
    career_phone(counts)
    career(counts, last, date.today())
    readme.write_text(s)
    print(f'{total} merged pull requests in {projects} projects')


if __name__ == '__main__':
    main()
