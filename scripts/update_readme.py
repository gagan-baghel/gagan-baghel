"""Redraw the numbers in the profile README from live GitHub data.

Updates the banner, garden, career timeline and the text around them. Runs daily from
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
# Flower colours. A project in neither list is drawn as a developer tool.
AI = set('transformers docling unstructured qdrant-client pygraphistry PyTables agentic_security compromise agentbus openchamber rakazo DeepCode'.split())
APPS = set('rustyfiles Thaw vicinae persona f3-nation smalltv-mod pdfcraft'.split())
# Timeline: name, what it is, start, colour, repo (None if private), last commit if the repo can't be read.
PROJECTS = [
    ('IntelleCraft', 'learning platform', '2024-07-11', '#d99a2b', 'EdTechPlatform', '2026-11-13'),
    ('Linkstore', 'creator storefronts', '2024-11-16', '#1fa99a', 'linkstore', '2026-09-24'),
    ('Kostry', 'branching fiction', '2026-01-14', '#ff6b35', 'Kostry', '2026-11-17'),
    ('MediFlow', 'clinic software', '2026-02-24', '#22a7c4', 'ClinicManagementSystem', '2026-09-03'),
    ('Relate', 'peer support', '2026-07-04', '#c77dff', 'crosspath', '2026-07-17'),
    ('LexOrchestrate', 'legal AI', '2026-07-09', '#d1495b', None, '2026-12-19'),
    ('Forge', 'AI agent teams', '2026-08-05', '#f28b46', 'forge', '2026-12-30'),
    ('Receiptful', 'expenses', '2026-08-08', '#8f9f3a', 'receiptful', '2026-09-03'),
    ('career-ops studio', '', '2026-09-04', '#6f8cff', 'career-ops-studio', '2026-09-24'),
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
TWIGS = ['#4f8ff7', '#e0619a', '#d99a2b', '#1fa99a', '#a371f7', '#d1495b', '#22a7c4', '#8f9f3a']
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


def text(x, y, size, s, fill, weight=400, extra=''):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-family="{SANS}" font-size="{size}" font-weight="{weight}" fill="{fill}" {extra}>{s}</text>'


def line(d, colour, width=3, extra=''):
    return f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" {extra}/>'


def dot(x, y, r, fill, extra=''):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" {extra}/>'


def svg(name, w, h, label, body, css):
    (ROOT / 'assets' / f'{name}.svg').write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{label}">'
        f'<style>{css}{STILL}</style>{body}</svg>\n')


def garden(counts, stars):
    """One flower per project, one petal per merged PR, taller for more stars."""
    order = []
    for i, repo in enumerate(sorted(stars, key=lambda r: (-stars[r], r))):
        order.append(repo) if i % 2 else order.insert(0, repo)
    step = max(20, min(26.6, 775 / max(1, len(order) - 1)))
    width, base = round(max(860, 85 + step * (len(order) - 1))), 390
    for mode, ink, stem, heart in (('dark', '#f0f6fc', '#3f7d5a', '#ffd9a0'), ('light', '#1f2328', '#4a9a6c', '#8a4b12')):
        body = line(f'M40 {base}H{width - 14}', stem, 2, 'opacity=".55"')
        for i, repo in enumerate(order):
            name, petals, rng = repo.split('/')[1], counts[repo], random.Random(repo)
            colour = '#a371f7' if name in AI else '#e0619a' if name in APPS else '#f28b46'
            x = 58 + i * step
            # Rounded to 6px so ordinary star drift does not cause a commit every day.
            height = 6 * round(max(40, 46 + 290 * math.log(max(stars[repo], 150) / 150) / math.log(175000 / 150) + (14 if i % 2 else -14)) / 6)
            height = min(height, 345)
            top, tip, r = base - height, x + rng.uniform(-3, 3), 8 + min(petals, 14) * .55
            leaf, side = base - height * .38, rng.choice((-1, 1))
            g = line(f'M{x:.1f} {base}C{x:.1f} {base - height * .45:.1f} {tip:.1f} {base - height * .55:.1f} {tip:.1f} {top:.1f}', stem, 2)
            g += f'<path d="M{x:.1f} {leaf:.1f}q{side * 13} -2 {side * 15} -14q{-side * 13} 1 {-side * 15} 14" fill="{stem}"/>'
            for j in range(petals):
                turn = 42 * (j - (petals - 1) / 2) if petals < 4 else 360 * j / petals
                g += (f'<ellipse cx="{tip:.1f}" cy="{top - r * .72:.1f}" rx="{max(2.2, min(5.2, 13 / petals ** .5)):.1f}" ry="{r * .72:.1f}" '
                      f'fill="{colour}" fill-opacity=".88" transform="rotate({turn:.1f} {tip:.1f} {top:.1f})"/>')
            g += dot(tip, top, 3.4, heart)
            body += (f'<g class="s" style="transform-origin:{x:.1f}px {base}px;animation-duration:{rng.uniform(5, 8):.1f}s;'
                     f'animation-delay:-{rng.uniform(0, 8):.1f}s">{g}</g>')
            body += (f'<text transform="translate({x + 4:.1f} {base + 16}) rotate(-52)" text-anchor="end" font-family="{SANS}" '
                     f'font-size="13" fill="{ink}">{name}</text>')
        x = 40
        for name, colour in (('AI and data', '#a371f7'), ('Developer tools', '#f28b46'), ('Apps', '#e0619a')):
            body += dot(x + 6, 22, 6, colour) + text(x + 19, 27, 15, name, ink)
            x += 42 + len(name) * 7.6
        svg(f'garden-{mode}', width, 500, f'Garden of {len(counts)} open source projects: one flower per project, one petal per merged '
            'pull request, taller for more stars', body,
            '.s{animation:s 6s ease-in-out infinite alternate}@keyframes s{from{transform:rotate(-1.6deg)}to{transform:rotate(1.6deg)}}')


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
    items.append(dict(name='Open source', about=f'{len(counts)} projects, {sum(counts.values())}+ merged PRs',
                      x=X(year('2026-01-21')), end=right, colour='#3fb950', w=13, main=True))
    items += [dict(name=n, about=a, x=X(year(s)), end=0, colour=TWIGS[i % len(TWIGS)], w=2.5, main=False) for i, (n, a, s) in enumerate(SMALLER)]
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

    for mode, ink, dim in (('dark', '#f0f6fc', '#9198a1'), ('light', '#1f2328', '#59636e')):
        body = ''
        for y in range(2019, int(now) + 1):
            body += line(f'M{X(y):.1f} 6V{bottom + 8}', dim, 1, 'opacity=".16"') + text(X(y), bottom + 28, 15, y, dim, extra='text-anchor="middle"')
        for name, row in sides.items():
            s = -1 if name == 'up' else 1
            for t in row:
                x, y, colour, w = t['x'], t['y'], t['colour'], t['w']
                d = f'M{x:.1f} {trunk}V{y - s * 11}Q{x:.1f} {y} {x + 11:.1f} {y}H{t["end"]:.1f}'
                body += line(d, colour, w, 'opacity=".35"')
                body += line(d, colour, w, f'class="d" pathLength="100" style="animation-delay:{.3 + (x - left) / 900:.2f}s"')
                body += dot(t['end'], y, min(w + 1.5, 11), colour)
                tx, ty, big = (x + 14, y - 14, 20) if w > 6 else (x + 10, y - 9, 15) if t['main'] else (x + 21, y + 4.5, 13.5)
                about = f'<tspan font-size="{big - 2}" font-weight="400" fill="{dim}" dx="6">{t["about"]}</tspan>' if t['about'] else ''
                body += f'<text x="{tx:.1f}" y="{ty:.1f}" font-family="{SANS}" font-size="{big}" font-weight="{700 if t["main"] else 600}" fill="{ink}">{t["name"]}{about}</text>'
        for start, stop, y, colour, title, role in ((2019.5, 2023.45, trunk, '#2563c9', 'B.E. Computer Science', 'Nagpur University'),
                                                    (2023.0, 2023.93, trunk - 44, '#b83a78', 'Anything4Cloud', 'Web Developer'),
                                                    (2023.95, now, trunk, '#7446d0', 'Cybage Software', 'Software Developer, December 2023 to now')):
            body += f'<rect x="{X(start):.1f}" y="{y - 20}" width="{X(stop) - X(start):.1f}" height="40" rx="9" fill="{colour}"/>'
            body += text(X(start) + 10, y - 2, 13.5, title, '#ffffff', 700) + text(X(start) + 10, y + 13, 12, role, '#ffffff')
        body += dot(right - 18, trunk, 6, '#ffffff') + dot(right - 18, trunk, 6, '#ffffff', 'class="h"')
        svg(f'career-{mode}', width, bottom + 40, 'Career tree: Nagpur University 2019 to 2023, Anything4Cloud 2023, Cybage Software since December 2023, '
            'with projects and open source work branching off on the dates they started', body,
            '.d{stroke-dasharray:100;animation:d 1.6s cubic-bezier(.3,.6,.2,1) backwards}@keyframes d{from{stroke-dashoffset:100}to{stroke-dashoffset:0}}'
            f'.h{{transform-origin:{right - 18}px {trunk}px;animation:h 2.4s ease-out infinite}}@keyframes h{{from{{transform:scale(1);opacity:.7}}to{{transform:scale(2.4);opacity:0}}}}')


def swap(source, pattern, new, times=1):
    """Replace, and fail loudly if the text it expects has been edited away."""
    result, found = re.subn(pattern, lambda _: new, source, flags=re.S)
    if found != times:
        sys.exit(f'expected {times} match(es) for {pattern!r}, found {found}; nothing more was written')
    return result


def banner(name, counts):
    path = ROOT / 'assets' / f'{name}.svg'
    s, total = path.read_text(), f'{sum(counts.values())}+'
    s = swap(s, r'\d+\+? pull requests merged into \d+ open', f'{total} pull requests merged into {len(counts)} open')
    s = swap(s, r'(?<=>)\d+ open source projects(?=<)', f'{len(counts)} open source projects')
    s = swap(s, r'(?<=>)and \d+ more projects(?=<)', f'and {len(counts) - len(FEATURED)} more projects')
    s = swap(s, r'(?<=>)\d+\+?(?=</text>\s*<text x="\d+" y="\d+" font-size="17" font-weight="400" fill="#fff4e6" >pull requests)', str(total))
    # A longer number pushes the words beside it to the right.
    start, size = (46, 52) if name == 'hero' else (27, 50)
    s = swap(s, r'x="\d+"(?= y="\d+" font-size="17" font-weight="400" fill="#fff4e6" >)', f'x="{round(start + len(str(total)) * size * .6 + 12)}"', 2)
    for repo in FEATURED:
        shown = 'expo/exact' if repo == 'expo/exact' else repo.split('/')[1]
        row = rf'>{re.escape(shown)}</text>\s*<text [^>]*>'
        s = swap(s, row + r'\d+', re.search(row, s)[0] + str(counts[repo]))
    path.write_text(s)


def main():
    counts, stars, last = fetch()
    total, projects = sum(counts.values()), len(counts)
    readme = ROOT / 'README.md'
    s = readme.read_text()
    shown = int(re.search(r'(\d+)\+? merged pull requests\*\*', s)[1])
    if total < shown * .9:
        sys.exit(f'GitHub reports {total} pull requests but the README shows {shown}; nothing changed')
    s = swap(s, r'\d+\+? pull requests merged into \d+ open', f'{total}+ pull requests merged into {projects} open')
    s = swap(s, r'\d+\+? merged pull requests\*\*', f'{total}+ merged pull requests**')
    s = swap(s, r'A garden of \d+ flowers', f'A garden of {projects} flowers')
    links = ' · '.join(f'[{r.split("/")[1]}](https://github.com/{r}/pulls?q=is%3Apr+author%3A{ME})' for r in sorted(stars, key=lambda r: (-stars[r], r)))
    # Star order drifts, so the list is only rewritten when a project is added or removed.
    block = re.search(r'<summary><b>Browse all \d+ projects</b></summary>\n<br>\n\n(.*?)\n\n</details>', s, re.S)[1]
    if set(re.findall(r'github\.com/([^/]+/[^/]+)/pulls', block)) != set(counts):
        s = s.replace(block, links)
    s = swap(s, r'Browse all \d+ projects', f'Browse all {projects} projects')
    s = swap(s, r'\(https://github\.com/search\?q=[^)]*\)', f'(https://github.com/search?q={quote_plus(SEARCH)}&type=pullrequests)')
    for name in ('hero', 'hero-mobile'):
        banner(name, counts)
    garden(counts, stars)
    career(counts, last, date.today())
    readme.write_text(s)
    print(f'{total} merged pull requests in {projects} projects')


if __name__ == '__main__':
    main()
