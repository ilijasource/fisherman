"""The pixel-art moonlit lake drawn at the top of every page.

Sprites are ASCII grids turned into SVG <rect> runs (crisp pixels at any size). The scene is
animated with CSS only (twinkling stars, bobbing boat, jumping fish), and all motion stops for
people who ask their system for reduced motion."""
import math
import random

W, H = 480, 100
LAKE_TOP = 62
rnd = random.Random(7)


def runs(grid, palette, ox, oy):
    """ASCII sprite -> merged <rect> runs. '.' is transparent."""
    out = []
    for y, row in enumerate(grid):
        x = 0
        while x < len(row):
            ch = row[x]
            if ch == '.' or ch == ' ':
                x += 1
                continue
            start = x
            while x < len(row) and row[x] == ch:
                x += 1
            out.append(f'<rect x="{ox + start}" y="{oy + y}" width="{x - start}" height="1" fill="{palette[ch]}"></rect>')
    return ''.join(out)


def disc(cx, cy, r, fill, extra=''):
    out = []
    for dy in range(-r, r + 1):
        half = int(math.floor(math.sqrt(max(r * r - dy * dy, 0)) + 0.35))
        if half <= 0 and abs(dy) == r:
            half = 1
        out.append(f'<rect x="{cx - half}" y="{cy + dy}" width="{2 * half + 1}" height="1" fill="{fill}"{extra}></rect>')
    return ''.join(out)


def ridge(seed, base, amp, step, fill, x0=0, x1=W, flat=None):
    r = random.Random(seed)
    pts = [f'{x0},{LAKE_TOP}']
    y = base
    for x in range(x0, x1 + step, step):
        y += r.choice([-2, -2, 0, 2, 2]) if amp else 0
        y = max(base - amp, min(base + amp // 2, y))
        if flat and flat[0] <= x <= flat[1]:
            y = max(y, flat[2])
        pts.append(f'{x},{y}')
        pts.append(f'{x + step},{y}')
    pts.append(f'{x1},{LAKE_TOP}')
    return f'<polygon points="{" ".join(pts)}" fill="{fill}"></polygon>'


def pine(x, base, h, fill):
    out = []
    for i in range(h):
        y = base - h + i
        half = max(0, (i * 3) // 4 // 1) // 2 + (1 if i % 3 == 2 else 0)
        out.append(f'<rect x="{x - half}" y="{y}" width="{2 * half + 1}" height="1" fill="{fill}"></rect>')
    out.append(f'<rect x="{x}" y="{base}" width="1" height="2" fill="{fill}"></rect>')
    return ''.join(out)


def line_px(x0, y0, x1, y1, fill):
    out = []
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        out.append(f'<rect x="{x0}" y="{y0}" width="1" height="1" fill="{fill}"></rect>')
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy
    return ''.join(out)


MAN = [
    "..........HHH...............",
    ".........HHHHH..............",
    "........hhhhhhh.............",
    ".........SSSSe..............",
    ".........SSSSS..............",
    "..........BBB...............",
    "........CCCCCCC.............",
    ".......CCCCCCCCSS...........",
    ".......CCCCCcCC.............",
    ".......CCCCCcC..............",
    "...l...PPPPPPPP.............",
    "..lLl..PPPPPPPPPPP..........",
    "RRRRRRRRRRRRRRRRRRRRRRRRRRRR",
    ".WWWWWWWWWWWWWWWWWWWWWWWWWW.",
    "..wwwwwwwwwwwwwwwwwwwwwwww..",
    "....wwwwwwwwwwwwwwwwwwww....",
]
MAN_PAL = {
    'H': '#ff6f86', 'h': '#ffd86b', 'S': '#f4c08e', 'e': '#2a2140', 'B': '#c97b4a',
    'C': '#ffa94d', 'c': '#d9822b', 'P': '#4b5bb5', 'R': '#d08a52', 'W': '#9a5a32',
    'w': '#6b3a20', 'l': '#3a3f66', 'L': '#ffe7a0',
}

FISH = [
    "..ff....",
    ".fffff.t",
    "fffwffft",
    ".fffff.t",
    "..ff....",
]
FISH = [r[::-1] for r in FISH]
FISH_PAL = {'f': '#ff7a8a', 't': '#ff9aa6', 'w': '#fff4f6'}

CLOUD = [
    "....cccc.......",
    "..cccccccc.ccc.",
    "ccccccccccccccc",
]


BIG = [
    ".....fff...",
    "t...fffff..",
    "tt.ffffffe.",
    "ttfffffffff",
    "t..bbbbbbb.",
    ".....fff...",
]
SMALL = [
    "..ff.",
    "tffef",
    "..ff.",
]


def _pal(body, belly):
    return {'f': body, 'b': belly, 't': belly, 'e': '#10163a', 'w': '#fff4f6'}


def jumper(sprite, body, belly, x, y, dx, dy, left, dur, delay, op):
    rows = [r[::-1] for r in sprite] if left else sprite
    w = len(rows[0])
    r1, r2, r3 = ('35deg', '-35deg', '-55deg') if left else ('-35deg', '35deg', '55deg')
    d = -dx if left else dx
    style = (f'--dx:{d}px;--dy:{dy}px;--r1:{r1};--r2:{r2};--r3:{r3};--o:{op};opacity:{op};'
             f'animation-duration:{dur}s;animation-delay:{delay}s')
    fish = f'<g class="fj" style="{style}">' + runs(rows, _pal(body, belly), x, y) + '</g>'
    sx = x + w // 2
    splash = (f'<g class="fsp" style="--dx:{d}px;animation-duration:{dur}s;animation-delay:{delay}s">'
              f'<rect x="{sx - 4}" y="{y}" width="2" height="1" fill="#bfe9ff"></rect><rect x="{sx + 3}" y="{y}" width="2" height="1" fill="#bfe9ff"></rect>'
              f'<rect x="{sx - 1}" y="{y - 2}" width="1" height="1" fill="#bfe9ff"></rect><rect x="{sx + 1}" y="{y - 3}" width="1" height="1" fill="#bfe9ff"></rect></g>')
    return fish + splash


def swimmer(sprite, body, belly, x, y, dx, dur, delay, op):
    style = f'--dx:{dx}px;opacity:{op};animation-duration:{dur}s;animation-delay:{delay}s'
    return f'<g class="fs" style="{style}">' + runs(sprite, _pal(body, belly), x, y) + '</g>'


def far_fish():
    return (jumper(SMALL, '#5fe0d6', '#b8fff9', 250, 65, 10, -7, False, 8, -2, 0.45)
            + swimmer(SMALL, '#ffd86b', '#fff1b8', 150, 65, 60, 16, 0, 0.5)
            + jumper(SMALL, '#b3a6ff', '#e2dcff', 420, 64, 10, -7, True, 10, -6, 0.45)
            + swimmer(SMALL, '#5fe0d6', '#b8fff9', 300, 67, -40, 20, -9, 0.4))


def near_fish():
    return (jumper(BIG, '#ffa94d', '#ffd9a8', 164, 74, 24, -18, False, 11, -3, 0.55)
            + jumper(BIG, '#8be36b', '#d4f7c4', 318, 77, 22, -16, True, 13, -8, 0.55)
            + swimmer(BIG, '#6fb6ff', '#cfe6ff', 228, 79, 50, 18, -4, 0.55)
            + swimmer(BIG, '#ff8bd0', '#ffd3ec', 28, 84, 70, 22, -6, 0.5)
            + jumper(BIG, '#ff8bd0', '#ffd3ec', 424, 75, 20, -15, True, 15, -11, 0.55))


def scene():
    global rnd
    rnd = random.Random(7)  # same stars and glints on every page
    p = []
    # sky bands (stepped, pixel style)
    for y0, y1, c in [(0, 14, '#0a0f2c'), (14, 26, '#0e1538'), (26, 38, '#121b47'), (38, 50, '#172257'), (50, 62, '#1d2a66')]:
        p.append(f'<rect x="0" y="{y0}" width="{W}" height="{y1 - y0}" fill="{c}"></rect>')
    # dithered band edges
    for y0, c in [(14, '#0e1538'), (26, '#121b47'), (38, '#172257'), (50, '#1d2a66')]:
        for x in range(0, W, 4):
            p.append(f'<rect x="{x + (2 if (x // 4) % 2 else 0)}" y="{y0 - 1}" width="1" height="1" fill="{c}"></rect>')
    # stars
    for i in range(70):
        x, y = rnd.randrange(2, W - 2), rnd.randrange(2, 50)
        if 340 < x < 380 and 30 < y < 58:
            continue
        cls = f'tw tw{i % 4}'
        if i % 9 == 0:
            p.append(f'<g class="{cls}"><rect x="{x - 1}" y="{y}" width="3" height="1" fill="#fff6d0"></rect><rect x="{x}" y="{y - 1}" width="1" height="3" fill="#fff6d0"></rect></g>')
        else:
            col = rnd.choice(['#ffffff', '#cfd8ff', '#fff2b8', '#b8f3ef'])
            p.append(f'<rect class="{cls}" x="{x}" y="{y}" width="1" height="1" fill="{col}"></rect>')
    # shooting star
    p.append('<g class="shoot">' + line_px(60, 6, 72, 12, '#fff6d0') + '</g>')
    # moon glow + moon
    p.append('<g class="moonglow">' + disc(362, 44, 15, '#ffd86b', ' opacity="0.07"') + disc(362, 44, 12, '#ffd86b', ' opacity="0.09"') + '</g>')
    p.append(disc(362, 44, 9, '#ffe28a'))
    p.append('<rect x="358" y="40" width="3" height="2" fill="#f2c95c"></rect><rect x="364" y="46" width="2" height="2" fill="#f2c95c"></rect><rect x="360" y="48" width="1" height="1" fill="#f2c95c"></rect><rect x="366" y="40" width="1" height="1" fill="#fff3c4"></rect>')
    # clouds (drift)
    pal = {'c': '#2a3878'}
    p.append('<g class="cloud c1">' + runs(CLOUD, pal, 120, 22) + '</g>')
    p.append('<g class="cloud c2">' + runs(CLOUD, {'c': '#26336f'}, 300, 12) + '</g>')
    # mountains
    p.append(ridge(3, 44, 10, 6, '#1b2560'))
    p.append(ridge(11, 52, 6, 4, '#141c4b', flat=(330, 400, 54)))
    # shore + trees
    p.append(f'<rect x="0" y="{LAKE_TOP - 3}" width="{W}" height="3" fill="#0c1336"></rect>')
    for x, h in [(6, 16), (14, 12), (22, 19), (31, 13), (40, 17), (49, 11), (58, 14), (70, 9), (440, 12), (449, 17), (458, 13), (467, 19), (476, 11)]:
        p.append(pine(x, LAKE_TOP - 3, h, '#0a1030'))
    # fireflies
    for i, (x, y) in enumerate([(30, 50), (48, 44), (62, 54), (84, 49), (452, 47), (470, 53), (18, 41)]):
        p.append(f'<rect class="ff ff{i % 4}" x="{x}" y="{y}" width="1" height="1" fill="#e9ff8f"></rect>')
    # lake
    for y0, y1, c in [(LAKE_TOP, 70, '#123a63'), (70, 80, '#0f3157'), (80, 90, '#0c2849'), (90, H, '#0a203d')]:
        p.append(f'<rect x="0" y="{y0}" width="{W}" height="{y1 - y0}" fill="{c}"></rect>')
    # mirrored mountains (dim)
    p.append(f'<rect x="0" y="{LAKE_TOP}" width="{W}" height="2" fill="#0f2c52"></rect>')
    # moon reflection
    refl = []
    for i, y in enumerate(range(LAKE_TOP + 2, 98, 2)):
        w = max(2, 12 - i // 2 + rnd.choice([-2, 0, 2]))
        refl.append(f'<rect class="sh sh{i % 3}" x="{362 - w // 2 + rnd.choice([-1, 0, 1])}" y="{y}" width="{w}" height="1" fill="#ffe28a" opacity="{max(0.25, 0.9 - i * 0.04):.2f}"></rect>')
    p.append('<g>' + ''.join(refl) + '</g>')
    # water glints
    for i in range(34):
        x, y = rnd.randrange(0, W - 8), rnd.randrange(LAKE_TOP + 3, H - 1)
        p.append(f'<rect class="gl gl{i % 3}" x="{x}" y="{y}" width="{rnd.choice([3, 4, 6])}" height="1" fill="#2f6a9a"></rect>')
    # jumping fish (behind the surface line so it pops out)
    p.append('<g class="fishjump">' + runs(FISH, FISH_PAL, 92, 66) + '</g>')
    p.append('<g class="splash"><rect x="90" y="63" width="2" height="1" fill="#bfe9ff"></rect><rect x="99" y="63" width="2" height="1" fill="#bfe9ff"></rect><rect x="94" y="61" width="1" height="1" fill="#bfe9ff"></rect><rect x="97" y="60" width="1" height="1" fill="#bfe9ff"></rect></g>')
    p.append(far_fish())
    # boat reflection
    p.append('<g class="boatrefl"><rect x="182" y="66" width="24" height="1" fill="#071730"></rect><rect x="185" y="68" width="18" height="1" fill="#071730" opacity="0.7"></rect><rect x="173" y="68" width="4" height="1" fill="#ffd86b" opacity="0.35"></rect></g>')
    # the boat group bobs; the line group sways from the rod tip
    ox, oy = 178, 49
    rod = line_px(ox + 17, oy + 7, ox + 40, oy - 14, '#d9b77a')
    boat = runs(MAN, MAN_PAL, ox, oy)
    lantern_glow = disc(ox + 3, oy + 10, 5, '#ffcf70', ' opacity="0.16"')
    p.append(f'<g class="boat"><g class="lglow">{lantern_glow}</g>{boat}{rod}'
             f'<g class="fline"><path d="M{ox + 40.5} {oy - 13.5} Q {ox + 52} {oy + 2} {ox + 62.5} {oy + 13}" stroke="#d6ddff" stroke-width="0.5" fill="none" opacity="0.75"></path>'
             f'<g class="bobber"><rect x="{ox + 62}" y="{oy + 11}" width="2" height="1" fill="#ff6f86"></rect><rect x="{ox + 62}" y="{oy + 12}" width="2" height="1" fill="#ffffff"></rect></g></g></g>')
    # ripples near the bobber
    p.append(f'<g class="rip"><rect x="{ox + 57}" y="{oy + 14}" width="3" height="1" fill="#7fb8e6"></rect><rect x="{ox + 66}" y="{oy + 14}" width="3" height="1" fill="#7fb8e6"></rect></g>')
    p.append(near_fish())
    return ''.join(p)


def icon(rows, color='currentColor', size=18):
    w, h = len(rows[0]), len(rows)
    body = runs(rows, {'#': color, 'o': '#ffd86b', 'x': '#ff7a8a'}, 0, 0)
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 {w} {h}" shape-rendering="crispEdges" aria-hidden="true">{body}</svg>')


ICONS = {
    'lake': ["............", "....oo......", "...oooo.....", "....oo......", "............", "............", ".##...##...#", "#..#.#..#.#.", "............", "..##...##...", ".#..#.#..#..", "............"],
    'fish': ["............", "............", "....##......", "..######..#.", ".###o###.##.", "#########...", ".########.#.", "..######..##", "....##......", "............", "............", "............"],
    'basket': ["............", "...######...", "..#......#..", "..#......#..", "############", "#.#.#.#.#.##", "############", ".#.#.#.#.#..", ".##########.", ".#.#.#.#.##.", "..########..", "............"],
    'bait': ["......#.....", "......#.....", "......#.....", "......#.....", "......#.....", "......#.....", "..#...#.....", "..#...#.....", "..#..#......", "...##.......", "......xx....", ".....xxxx...", ],
    'sonar': ["............", "....####....", "..##....##..", ".#..####..#.", ".#.#....#.#.", "#.#..##..#.#", "#.#..#o..#.#", ".#.#....#.#.", ".#..####..#.", "..##....##..", "....####....", "............"],
    'spots': ["............", "....####....", "...#xxxx#...", "..#xx..xx#..", "..#x....x#..", "..#xx..xx#..", "...#xxxx#...", "....#xx#....", ".....##.....", ".....##.....", "............", "............"],
    'tackle': ["............", "....####....", "....#..#....", "############", "#..........#", "#....oo....#", "############", "#..........#", "#..........#", "#..........#", "############", "............"],
    'tide': ["............", "............", "..##....##..", ".#..#..#..#.", "#....##....#", "............", "..##....##..", ".#..#..#..#.", "#....##....#", "............", "#..........#", "############"],
    'hook': ["......##....", ".......#....", ".......#....", ".......#....", ".......#....", ".......#....", "..#....#....", "..##...#....", "..#.#..#....", "...#..#.....", "....##......", "............"],
}


SCENE_CSS = """@keyframes tw{0%,100%{opacity:1}50%{opacity:.15}}
.tw{animation:tw 3s steps(3) infinite}
.tw1{animation-duration:4.2s;animation-delay:-.8s}.tw2{animation-duration:2.6s;animation-delay:-1.7s}.tw3{animation-duration:5.4s;animation-delay:-2.3s}
@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(1px)}}
.boat{animation:bob 2.4s steps(2) infinite}
.boatrefl{animation:bob 2.4s steps(2) infinite reverse}
@keyframes sway{0%,100%{transform:rotate(0deg)}50%{transform:rotate(4deg)}}
.fline{transform-origin:218.5px 35.5px;animation:sway 3.4s ease-in-out infinite}
@keyframes dip{0%,100%{transform:translateY(0)}50%{transform:translateY(2px)}}
.bobber{animation:dip 1.4s steps(2) infinite}
.casting .bobber{animation-duration:.35s}
.casting .fline{animation-duration:.9s}
@keyframes shim{0%,100%{transform:translateX(0)}50%{transform:translateX(1px)}}
.sh{animation:shim 1.6s steps(2) infinite}.sh1{animation-delay:-.5s}.sh2{animation-delay:-1.1s}
@keyframes glint{0%,100%{opacity:.9;transform:translateX(0)}50%{opacity:.25;transform:translateX(3px)}}
.gl{animation:glint 4s steps(4) infinite}.gl1{animation-delay:-1.3s}.gl2{animation-delay:-2.6s}
@keyframes ffly{0%,100%{transform:translate(0,0);opacity:1}25%{transform:translate(2px,-2px);opacity:.25}50%{transform:translate(4px,0);opacity:1}75%{transform:translate(2px,2px);opacity:.35}}
.ff{animation:ffly 5s steps(8) infinite}.ff1{animation-delay:-1.2s;animation-duration:6s}.ff2{animation-delay:-2.5s;animation-duration:4.4s}.ff3{animation-delay:-3.3s;animation-duration:7s}
@keyframes drift{0%{transform:translateX(-140px)}100%{transform:translateX(240px)}}
.cloud{animation:drift 95s linear infinite}.c2{animation-duration:140s;animation-delay:-70s}
@keyframes jump{0%,72%{transform:translate(0,0) rotate(0deg);opacity:.45}75%{transform:translate(3px,-9px) rotate(-35deg);opacity:1}79%{transform:translate(8px,-14px) rotate(0deg);opacity:1}83%{transform:translate(13px,-9px) rotate(35deg);opacity:1}86%{transform:translate(16px,0) rotate(55deg);opacity:.45}100%{transform:translate(0,0) rotate(0deg);opacity:.45}}
.fishjump{transform-box:fill-box;transform-origin:center;opacity:.45;animation:jump 9s linear infinite}
.casting .fishjump{animation-duration:2.2s}
@keyframes splash{0%,73%{opacity:0}75%{opacity:1}78%{opacity:0}85%{opacity:0}87%{opacity:1;transform:translateX(16px)}91%{opacity:0;transform:translateX(16px)}100%{opacity:0}}
.splash{opacity:0;animation:splash 9s steps(1) infinite}
.casting .splash{animation-duration:2.2s}
@keyframes rip{0%{transform:scaleX(1);opacity:1}100%{transform:scaleX(2.2);opacity:0}}
.rip{transform-box:fill-box;transform-origin:center;animation:rip 2.4s steps(6) infinite}
@keyframes glow{0%,100%{opacity:1}50%{opacity:.55}}
.lglow{animation:glow 1.8s steps(3) infinite}.moonglow{animation:glow 6s steps(4) infinite}
@keyframes shoot{0%,88%{opacity:0;transform:translate(0,0)}90%{opacity:1;transform:translate(0,0)}96%{opacity:0;transform:translate(40px,20px)}100%{opacity:0;transform:translate(40px,20px)}}
.shoot{opacity:0;animation:shoot 14s linear infinite}
@keyframes fjump{0%,72%{transform:translate(0,0) rotate(0deg);opacity:var(--o)}75%{transform:translate(calc(var(--dx) * .2),calc(var(--dy) * .65)) rotate(var(--r1));opacity:1}79%{transform:translate(calc(var(--dx) * .5),var(--dy)) rotate(0deg);opacity:1}83%{transform:translate(calc(var(--dx) * .8),calc(var(--dy) * .65)) rotate(var(--r2));opacity:1}86%{transform:translate(var(--dx),0) rotate(var(--r3));opacity:var(--o)}100%{transform:translate(0,0) rotate(0deg);opacity:var(--o)}}
.fj{transform-box:fill-box;transform-origin:center;animation:fjump 10s linear infinite}
@keyframes fsplash{0%,73%{opacity:0;transform:translateX(0)}75%{opacity:1;transform:translateX(0)}78%{opacity:0;transform:translateX(0)}85%{opacity:0;transform:translateX(var(--dx))}87%{opacity:1;transform:translateX(var(--dx))}91%{opacity:0;transform:translateX(var(--dx))}100%{opacity:0;transform:translateX(var(--dx))}}
.fsp{opacity:0;animation:fsplash 10s steps(1) infinite}
@keyframes fswim{0%{transform:translateX(0) scaleX(1)}46%{transform:translateX(var(--dx)) scaleX(1)}50%{transform:translateX(var(--dx)) scaleX(-1)}96%{transform:translateX(0) scaleX(-1)}100%{transform:translateX(0) scaleX(1)}}
.fs{transform-box:fill-box;transform-origin:center;animation:fswim 16s steps(30) infinite}
.casting .fj,.casting .fsp{animation-duration:2.6s !important}
@media (prefers-reduced-motion: reduce){*,*::before,*::after{animation:none !important;transition:none !important}}
"""


def svg_document() -> str:
    """The whole scene as a standalone, self-animating SVG file (served from static/scene.svg)."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 100" width="480" height="100" '
            'shape-rendering="crispEdges">'
            f'<title>A fisherman in a rowboat on a moonlit lake</title><style>{SCENE_CSS}</style>{scene()}</svg>\n')


STATIC_SVG = __import__("pathlib").Path(__file__).resolve().parent.parent / "static" / "scene.svg"

if __name__ == "__main__":  # python -m fisherman.scene  → rewrites static/scene.svg after a sprite change
    STATIC_SVG.write_text(svg_document())
    print(f"wrote {STATIC_SVG} ({STATIC_SVG.stat().st_size // 1024} KB)")
