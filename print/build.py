#!/usr/bin/env python3
"""生薬図鑑（印刷用）を herbs_data.txt から生成する。

python3 build.py  ->  kampo_herbs.html
node to_pdf.js    ->  kampo_herbs.pdf
"""
import html
import json
import math
import random
import zlib
from pathlib import Path

HERE = Path(__file__).parent
PER_PAGE = 10

CATS = {
    "A": ("解表薬", "#4f7f4a"),
    "B": ("清熱薬", "#2f7f9a"),
    "C": ("瀉下薬", "#7a5a2a"),
    "D": ("祛風湿薬", "#5a6a8a"),
    "E": ("化湿薬", "#6a8a3a"),
    "F": ("利水滲湿薬", "#2a6aa0"),
    "G": ("温裏薬", "#c0452a"),
    "H": ("理気薬", "#c07a1a"),
    "I": ("消食薬", "#9a7a2a"),
    "V": ("駆虫薬", "#7a6a5a"),
    "J": ("止血薬", "#a02a3a"),
    "K": ("活血化瘀薬", "#b8304a"),
    "L": ("化痰止咳平喘薬", "#3a8a7a"),
    "M": ("安神薬", "#6a4a9a"),
    "N": ("平肝熄風薬", "#4a5aa0"),
    "O": ("開竅薬", "#8a3a8a"),
    "P": ("補気薬", "#b8902a"),
    "Q": ("補血薬", "#a8324a"),
    "R": ("補陰薬", "#3a7aa0"),
    "S": ("補陽薬", "#b85a2a"),
    "T": ("収渋薬", "#6a6a3a"),
    "U": ("日本の民間薬", "#5a7a5a"),
}


# ---------------------------------------------------------------- colours
def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def shade(h, f):
    """f>0 で明るく、f<0 で暗く"""
    r, g, b = hex2rgb(h)
    if f >= 0:
        r, g, b = (int(c + (255 - c) * f) for c in (r, g, b))
    else:
        r, g, b = (int(c * (1 + f)) for c in (r, g, b))
    return "#%02x%02x%02x" % (r, g, b)


def lum(h):
    r, g, b = hex2rgb(h)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


# ---------------------------------------------------------------- svg helpers
def f(x):
    return f"{x:.1f}"


def blob(cx, cy, r, rnd, n=9, jag=0.25, sx=1.0, sy=1.0, rot=0):
    """ランダムな不定形の閉曲線"""
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = r * (1 + rnd.uniform(-jag, jag))
        x, y = rr * math.cos(a) * sx, rr * math.sin(a) * sy
        c, s = math.cos(rot), math.sin(rot)
        pts.append((cx + x * c - y * s, cy + x * s + y * c))
    d = f"M{f((pts[0][0] + pts[-1][0]) / 2)},{f((pts[0][1] + pts[-1][1]) / 2)} "
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]
        d += f"Q{f(p[0])},{f(p[1])} {f((p[0] + q[0]) / 2)},{f((p[1] + q[1]) / 2)} "
    return d + "Z"


def scatter(rnd, n, rmin=10, rmax=36, sep=10, tries=400):
    """皿の中にほどよく散らした座標"""
    out = []
    for _ in range(tries):
        if len(out) >= n:
            break
        a = rnd.uniform(0, 2 * math.pi)
        d = math.sqrt(rnd.uniform(0, 1)) * rmax
        x, y = 50 + d * math.cos(a), 50 + d * math.sin(a)
        if all((x - p[0]) ** 2 + (y - p[1]) ** 2 > sep * sep for p in out):
            out.append((x, y))
    while len(out) < n:
        out.append((50 + rnd.uniform(-rmax, rmax) * .7, 50 + rnd.uniform(-rmax, rmax) * .7))
    return out


def g_rot(x, y, deg, inner):
    return f'<g transform="translate({f(x)},{f(y)}) rotate({f(deg)})">{inner}</g>'


def taper(points, w0, w1):
    """中心線に沿って太さが変わる帯（根など）"""
    left, right = [], []
    n = len(points)
    for i, (x, y) in enumerate(points):
        if i == 0:
            dx, dy = points[1][0] - x, points[1][1] - y
        elif i == n - 1:
            dx, dy = x - points[i - 1][0], y - points[i - 1][1]
        else:
            dx, dy = points[i + 1][0] - points[i - 1][0], points[i + 1][1] - points[i - 1][1]
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        w = w0 + (w1 - w0) * i / (n - 1)
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    pts = left + right[::-1]
    return "M" + " L".join(f"{f(a)},{f(b)}" for a, b in pts) + "Z"


def curve(rnd, x0, y0, ang, length, n=8, bend=0.25):
    pts = [(x0, y0)]
    a = ang
    step = length / (n - 1)
    for _ in range(n - 1):
        a += rnd.uniform(-bend, bend)
        x0 += step * math.cos(a)
        y0 += step * math.sin(a)
        pts.append((x0, y0))
    return pts


# ---------------------------------------------------------------- drawings
def d_slice(r, c, dk, lt, wheel=False, marble=False):
    s = ""
    for (x, y) in scatter(r, 6, rmax=30, sep=22):
        rad = r.uniform(11, 15)
        sy = r.uniform(.8, 1)
        rot = r.uniform(0, 180)
        inner = f'<ellipse rx="{f(rad)}" ry="{f(rad * sy)}" fill="{c}" stroke="{dk}" stroke-width="1.6"/>'
        inner += f'<ellipse rx="{f(rad * .62)}" ry="{f(rad * sy * .62)}" fill="none" stroke="{dk}" stroke-width=".7" opacity=".7"/>'
        if marble:
            for _ in range(6):
                inner += f'<path d="{blob(r.uniform(-6, 6), r.uniform(-6, 6), r.uniform(2, 4), r)}" fill="{lt}" opacity=".8"/>'
        else:
            k = 14 if wheel else 9
            for i in range(k):
                a = 2 * math.pi * i / k
                r0 = rad * (.12 if wheel else .25)
                r1 = rad * (.92 if wheel else .58)
                inner += (f'<line x1="{f(r0 * math.cos(a))}" y1="{f(r0 * math.sin(a) * sy)}" '
                          f'x2="{f(r1 * math.cos(a))}" y2="{f(r1 * math.sin(a) * sy)}" '
                          f'stroke="{dk}" stroke-width="{1.1 if wheel else .6}" opacity=".7"/>')
            inner += f'<circle r="{f(rad * .14)}" fill="{dk}" opacity=".6"/>'
        s += g_rot(x, y, rot, inner)
    return s


def d_cube(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 7, rmax=28, sep=19):
        w = r.uniform(12, 16)
        h = w * r.uniform(.8, 1.1)
        inner = (f'<path d="M{f(-w/2)},{f(-h/2)} l5,-4 h{f(w)} v{f(h)} l-5,4 Z" fill="{dk}"/>'
                 f'<path d="M{f(-w/2)},{f(-h/2)} l5,-4 h{f(w)} l-5,4 Z" fill="{lt}"/>'
                 f'<rect x="{f(-w/2)}" y="{f(-h/2)}" width="{f(w)}" height="{f(h)}" rx="1.5" fill="{c}" stroke="{dk}" stroke-width=".8"/>')
        for i in range(3):
            yy = -h / 2 + h * (i + 1) / 4
            inner += f'<line x1="{f(-w/2+2)}" y1="{f(yy)}" x2="{f(w/2-2)}" y2="{f(yy + r.uniform(-1, 1))}" stroke="{dk}" stroke-width=".4" opacity=".5"/>'
        s += g_rot(x, y, r.uniform(-30, 30), inner)
    return s


def d_lump(r, c, dk, lt, glossy=False):
    s = ""
    for (x, y) in scatter(r, 5, rmax=26, sep=24):
        rad = r.uniform(11, 15)
        s += f'<path d="{blob(x, y, rad, r, n=10, jag=.3)}" fill="{c}" stroke="{dk}" stroke-width="1.2"/>'
        for _ in range(3):
            s += f'<path d="{blob(x + r.uniform(-5, 5), y + r.uniform(-5, 5), rad * .3, r, n=6, jag=.4)}" fill="{dk}" opacity=".35"/>'
        s += f'<ellipse cx="{f(x - rad * .35)}" cy="{f(y - rad * .35)}" rx="{f(rad * .3)}" ry="{f(rad * .15)}" fill="#fff" opacity="{.55 if glossy else .3}" transform="rotate(-30 {f(x)} {f(y)})"/>'
    return s


def d_stone(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 4, rmax=22, sep=26):
        rad = r.uniform(12, 15)
        s += f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rad)}" fill="{c}" stroke="{dk}" stroke-width="1.2"/>'
        for k in range(3):
            s += f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rad * (.3 + .2 * k))}" fill="none" stroke="{dk}" stroke-width=".5" opacity=".5"/>'
        s += f'<ellipse cx="{f(x - 4)}" cy="{f(y - 5)}" rx="4" ry="2" fill="#fff" opacity=".6"/>'
    return s


def d_rhizome(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 3, rmax=18, sep=26):
        rot = r.uniform(-40, 40)
        inner = ""
        n = r.randint(3, 4)
        for i in range(n):
            cx = (i - (n - 1) / 2) * 10
            cy = r.uniform(-3, 3)
            rr = r.uniform(6, 8.5)
            inner += f'<path d="{blob(cx, cy, rr, r, n=8, jag=.2, sx=1.2)}" fill="{c}" stroke="{dk}" stroke-width="1.1"/>'
            inner += f'<path d="M{f(cx - 2)},{f(cy - rr * .8)} q3,{f(rr * .8)} 0,{f(rr * 1.6)}" fill="none" stroke="{dk}" stroke-width=".7" opacity=".7"/>'
        for _ in range(3):
            bx = r.uniform(-15, 15)
            inner += f'<ellipse cx="{f(bx)}" cy="{f(-8)}" rx="2.5" ry="4" fill="{lt}" stroke="{dk}" stroke-width=".6"/>'
        for _ in range(5):
            bx = r.uniform(-16, 16)
            inner += f'<line x1="{f(bx)}" y1="6" x2="{f(bx + r.uniform(-3, 3))}" y2="{f(r.uniform(10, 14))}" stroke="{dk}" stroke-width=".6"/>'
        s += g_rot(x, y, rot, inner)
    return s


def d_root(r, c, dk, lt):
    s = ""
    for k in range(3):
        x0 = 30 + k * 18 + r.uniform(-4, 4)
        pts = curve(r, x0, 14 + r.uniform(0, 6), math.pi / 2 + r.uniform(-.35, .35), r.uniform(60, 72), bend=.18)
        s += f'<path d="{taper(pts, r.uniform(4.5, 6.5), .6)}" fill="{c}" stroke="{dk}" stroke-width="1"/>'
        for i in range(1, len(pts) - 2):
            px, py = pts[i]
            s += f'<line x1="{f(px - 3)}" y1="{f(py)}" x2="{f(px + 3)}" y2="{f(py + 1)}" stroke="{dk}" stroke-width=".5" opacity=".6"/>'
            if r.random() < .4:
                side = r.choice([-1, 1])
                s += f'<path d="M{f(px)},{f(py)} q{f(side * 6)},{f(3)} {f(side * 10)},{f(9)}" fill="none" stroke="{dk}" stroke-width=".6"/>'
    return s


def d_ginseng(r, c, dk, lt):
    s = ""
    for k, (x0, sc) in enumerate([(36, 1.0), (64, .9)]):
        inner = ""
        inner += f'<path d="M0,-34 C3,-34 5,-30 4,-24 L-4,-24 C-5,-30 -3,-34 0,-34Z" fill="{dk}"/>'
        inner += f'<path d="{taper([(0,-24),(1,-12),(0,0),(-1,6)], 7, 8)}" fill="{c}" stroke="{dk}" stroke-width="1"/>'
        inner += f'<path d="{taper([(-3,6),(-7,16),(-11,28),(-13,36)], 4.5, .6)}" fill="{c}" stroke="{dk}" stroke-width="1"/>'
        inner += f'<path d="{taper([(3,6),(6,16),(8,28),(12,38)], 4.5, .6)}" fill="{c}" stroke="{dk}" stroke-width="1"/>'
        for yy in (-18, -12, -6, 0):
            inner += f'<line x1="-5" y1="{yy}" x2="5" y2="{yy + 1}" stroke="{dk}" stroke-width=".5" opacity=".7"/>'
        for _ in range(8):
            px, py = r.uniform(-12, 12), r.uniform(12, 34)
            inner += f'<line x1="{f(px)}" y1="{f(py)}" x2="{f(px + r.uniform(-6, 6))}" y2="{f(py + r.uniform(4, 9))}" stroke="{dk}" stroke-width=".4"/>'
        s += f'<g transform="translate({x0},{50 + (k * 4)}) scale({sc}) rotate({r.uniform(-10, 10):.1f})">{inner}</g>'
    return s


def d_tuber(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 8, rmax=27, sep=15):
        L = r.uniform(9, 13)
        inner = (f'<path d="M{f(-L)},0 Q0,{f(-L * .45)} {f(L)},0 Q0,{f(L * .45)} {f(-L)},0Z" fill="{c}" stroke="{dk}" stroke-width=".9" opacity=".95"/>'
                 f'<path d="M{f(-L * .6)},{f(-1)} Q0,{f(-L * .3)} {f(L * .6)},-1" fill="none" stroke="#fff" stroke-width="1" opacity=".55"/>'
                 f'<line x1="{f(-L * .3)}" y1="1" x2="{f(L * .3)}" y2="2" stroke="{dk}" stroke-width=".5" opacity=".5"/>')
        s += g_rot(x, y, r.uniform(0, 180), inner)
    return s


def d_fibrous(r, c, dk, lt):
    s = f'<path d="{blob(50, 24, 9, r, jag=.2, sx=1.4)}" fill="{dk}" stroke="{shade(dk, -.3)}" stroke-width="1"/>'
    for i in range(34):
        x0 = 50 + r.uniform(-10, 10)
        pts = curve(r, x0, 26, math.pi / 2 + r.uniform(-.7, .7), r.uniform(35, 58), n=6, bend=.25)
        d = "M" + " L".join(f"{f(a)},{f(b)}" for a, b in pts)
        s += f'<path d="{d}" fill="none" stroke="{c if i % 3 else dk}" stroke-width="{r.uniform(.8, 1.6):.1f}" stroke-linecap="round"/>'
    return s


def d_sticks(r, c, dk, lt, n=14, w=1.8, nodes=True, ends=False):
    s = ""
    for _ in range(n):
        x, y = 50 + r.uniform(-24, 24), 50 + r.uniform(-24, 24)
        L = r.uniform(16, 26)
        inner = f'<rect x="{f(-L)}" y="{f(-w)}" width="{f(2 * L)}" height="{f(2 * w)}" rx="{f(w)}" fill="{c}" stroke="{dk}" stroke-width=".6"/>'
        if nodes:
            for k in range(-2, 3):
                inner += f'<line x1="{f(k * L / 2.5)}" y1="{f(-w)}" x2="{f(k * L / 2.5)}" y2="{f(w)}" stroke="{dk}" stroke-width="1"/>'
        if ends:
            inner += f'<ellipse cx="{f(L - .5)}" cy="0" rx="1.2" ry="{f(w)}" fill="{lt}" stroke="{dk}" stroke-width=".5"/>'
        s += g_rot(x, y, r.uniform(0, 180), inner)
    return s


def d_hook(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 5, rmax=24, sep=18):
        inner = (f'<rect x="-14" y="-2" width="28" height="4" rx="2" fill="{c}" stroke="{dk}" stroke-width=".7"/>'
                 f'<path d="M2,-2 C2,-10 10,-14 12,-8" fill="none" stroke="{c}" stroke-width="3" stroke-linecap="round"/>'
                 f'<path d="M2,2 C2,10 -8,14 -10,8" fill="none" stroke="{c}" stroke-width="3" stroke-linecap="round"/>'
                 f'<path d="M2,-2 C2,-10 10,-14 12,-8" fill="none" stroke="{dk}" stroke-width=".6"/>'
                 f'<path d="M2,2 C2,10 -8,14 -10,8" fill="none" stroke="{dk}" stroke-width=".6"/>')
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_bark(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 4, rmax=20, sep=15):
        L = r.uniform(22, 30)
        w = r.uniform(5, 7)
        inner = (f'<rect x="{f(-L)}" y="{f(-w)}" width="{f(2 * L)}" height="{f(2 * w)}" rx="2" fill="{c}" stroke="{dk}" stroke-width="1"/>'
                 f'<rect x="{f(-L + 2)}" y="{f(-w * .35)}" width="{f(2 * L - 4)}" height="{f(w * .7)}" fill="{dk}" opacity=".35"/>'
                 f'<path d="M{f(L)},0 m0,{f(-w)} a{f(w * .6)},{f(w)} 0 1,1 0,{f(2 * w)}" fill="{lt}" stroke="{dk}" stroke-width=".8"/>'
                 f'<path d="M{f(L + w * .25)},{f(-w * .4)} a{f(w * .3)},{f(w * .4)} 0 1,1 0,{f(w * .8)}" fill="none" stroke="{dk}" stroke-width=".7"/>')
        for k in range(5):
            xx = r.uniform(-L + 3, L - 3)
            inner += f'<line x1="{f(xx)}" y1="{f(-w + 1)}" x2="{f(xx + 3)}" y2="{f(-w + 3)}" stroke="{dk}" stroke-width=".5" opacity=".6"/>'
        s += g_rot(x, y, r.uniform(-50, 50), inner)
    return s


def leaf_path(L, W):
    return f"M{f(-L)},0 C{f(-L * .4)},{f(-W)} {f(L * .4)},{f(-W)} {f(L)},0 C{f(L * .4)},{f(W)} {f(-L * .4)},{f(W)} {f(-L)},0Z"


def d_leaf(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 4, rmax=18, sep=16):
        L, W = r.uniform(16, 22), r.uniform(8, 11)
        inner = f'<path d="{leaf_path(L, W)}" fill="{c}" stroke="{dk}" stroke-width="1"/>'
        inner += f'<line x1="{f(-L)}" y1="0" x2="{f(L)}" y2="0" stroke="{dk}" stroke-width=".8"/>'
        for k in range(1, 5):
            xx = -L + 2 * L * k / 5
            inner += f'<line x1="{f(xx)}" y1="0" x2="{f(xx + 5)}" y2="{f(-W * .6)}" stroke="{dk}" stroke-width=".5"/>'
            inner += f'<line x1="{f(xx)}" y1="0" x2="{f(xx + 5)}" y2="{f(W * .6)}" stroke="{dk}" stroke-width=".5"/>'
        inner += f'<path d="M{f(-L * .6)},{f(-W * .3)} q{f(L * .5)},{f(-W * .4)} {f(L)},0" fill="none" stroke="{lt}" stroke-width="1" opacity=".6"/>'
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_herb(r, c, dk, lt):
    s = d_sticks(r, shade(c, -.15), dk, lt, n=8, w=1.3, nodes=True)
    for _ in range(10):
        x, y = 50 + r.uniform(-26, 26), 50 + r.uniform(-26, 26)
        L, W = r.uniform(5, 8), r.uniform(2.5, 4)
        s += g_rot(x, y, r.uniform(0, 360), f'<path d="{leaf_path(L, W)}" fill="{c}" stroke="{dk}" stroke-width=".5"/><line x1="{f(-L)}" y1="0" x2="{f(L)}" y2="0" stroke="{dk}" stroke-width=".4"/>')
    return s


def d_spike(r, c, dk, lt):
    s = ""
    for k in range(4):
        x0, y0 = 50 + r.uniform(-22, 22), 50 + r.uniform(-14, 14)
        rot = r.uniform(-60, 60)
        inner = f'<line x1="-24" y1="0" x2="24" y2="0" stroke="{dk}" stroke-width="1.2"/>'
        for i in range(12):
            xx = -18 + i * 3.4
            sz = 3.2 * (1 - abs(i - 5) / 12)
            for side in (-1, 1):
                inner += f'<ellipse cx="{f(xx)}" cy="{f(side * sz * .9)}" rx="{f(sz)}" ry="{f(sz * .7)}" fill="{c if (i + side) % 2 else lt}" stroke="{dk}" stroke-width=".4"/>'
        s += g_rot(x0, y0, rot, inner)
    return s


def d_flower(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 7, rmax=26, sep=17):
        R = r.uniform(7, 9)
        inner = ""
        n = 12
        for i in range(n):
            a = 360 * i / n
            inner += f'<ellipse cx="0" cy="{f(-R * .55)}" rx="{f(R * .22)}" ry="{f(R * .5)}" fill="{c}" stroke="{dk}" stroke-width=".4" transform="rotate({a:.0f})"/>'
        inner += f'<circle r="{f(R * .35)}" fill="{shade(c, -.35)}"/>'
        for _ in range(6):
            inner += f'<circle cx="{f(r.uniform(-2, 2))}" cy="{f(r.uniform(-2, 2))}" r=".5" fill="{lt}"/>'
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_bud(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 8, rmax=26, sep=13):
        L = r.uniform(9, 13)
        inner = (f'<path d="M{f(-L)},0 C{f(-L * .3)},{f(-L * .45)} {f(L * .7)},{f(-L * .4)} {f(L)},0 C{f(L * .7)},{f(L * .4)} {f(-L * .3)},{f(L * .45)} {f(-L)},0Z" fill="{c}" stroke="{dk}" stroke-width=".8"/>'
                 f'<line x1="{f(-L - 5)}" y1="0" x2="{f(-L)}" y2="0" stroke="{dk}" stroke-width="1.2"/>')
        for k in range(3):
            xx = -L * .4 + k * L * .4
            inner += f'<path d="M{f(xx)},{f(-L * .3)} q2,{f(L * .3)} 0,{f(L * .6)}" fill="none" stroke="{dk}" stroke-width=".5" opacity=".7"/>'
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_clove(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 9, rmax=27, sep=12):
        inner = (f'<path d="{taper([(-12,0),(-4,0),(4,0)], .8, 2.2)}" fill="{c}" stroke="{dk}" stroke-width=".5"/>'
                 f'<path d="M4,-3 L9,-5 L7,0 L9,5 L4,3Z" fill="{c}" stroke="{dk}" stroke-width=".5"/>'
                 f'<circle cx="8" cy="0" r="2.8" fill="{shade(c, .2)}" stroke="{dk}" stroke-width=".5"/>')
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_threads(r, c, dk, lt):
    s = ""
    for _ in range(90):
        x, y = 50 + r.gauss(0, 13), 50 + r.gauss(0, 13)
        if (x - 50) ** 2 + (y - 50) ** 2 > 38 ** 2:
            continue
        a = r.uniform(0, math.pi)
        L = r.uniform(4, 9)
        x2, y2 = x + L * math.cos(a), y + L * math.sin(a)
        cx, cy = (x + x2) / 2 + r.uniform(-2, 2), (y + y2) / 2 + r.uniform(-2, 2)
        col = r.choice([c, dk, shade(c, .2)])
        s += f'<path d="M{f(x)},{f(y)} Q{f(cx)},{f(cy)} {f(x2)},{f(y2)}" fill="none" stroke="{col}" stroke-width="{r.uniform(.6, 1.2):.1f}" stroke-linecap="round"/>'
    return s


def d_seed(r, c, dk, lt):
    s = ""
    n = 46
    for _ in range(n):
        x, y = 50 + r.gauss(0, 12), 50 + r.gauss(0, 12)
        if (x - 50) ** 2 + (y - 50) ** 2 > 36 ** 2:
            continue
        rx = r.uniform(2.6, 3.6)
        inner = (f'<ellipse rx="{f(rx)}" ry="{f(rx * .62)}" fill="{shade(c, r.uniform(-.12, .1))}" stroke="{dk}" stroke-width=".5"/>'
                 f'<ellipse cx="{f(-rx * .3)}" cy="{f(-rx * .2)}" rx="{f(rx * .35)}" ry="{f(rx * .15)}" fill="#fff" opacity="{.5 if lum(c) < .4 else .6}"/>')
        s += g_rot(x, y, r.uniform(0, 180), inner)
    return s


def d_nut(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 9, rmax=27, sep=15):
        L = r.uniform(7, 9)
        inner = (f'<path d="M{f(-L)},0 C{f(-L)},{f(-L * .8)} {f(L * .4)},{f(-L * .7)} {f(L)},0 C{f(L * .4)},{f(L * .7)} {f(-L)},{f(L * .8)} {f(-L)},0Z" fill="{c}" stroke="{dk}" stroke-width=".8"/>'
                 f'<path d="M{f(-L * .6)},0 Q0,{f(-L * .2)} {f(L * .8)},0" fill="none" stroke="{dk}" stroke-width=".5" opacity=".7"/>'
                 f'<ellipse cx="{f(-L * .3)}" cy="{f(-L * .35)}" rx="{f(L * .3)}" ry="{f(L * .12)}" fill="#fff" opacity=".45"/>')
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_fruit(r, c, dk, lt, n=13, rr=(5, 7)):
    s = ""
    for (x, y) in scatter(r, n, rmax=28, sep=12):
        R = r.uniform(*rr)
        s += f'<path d="{blob(x, y, R, r, n=9, jag=.12)}" fill="{shade(c, r.uniform(-.1, .1))}" stroke="{dk}" stroke-width=".8"/>'
        s += f'<path d="M{f(x - R * .5)},{f(y + R * .1)} q{f(R * .5)},{f(-R * .5)} {f(R)},0" fill="none" stroke="{dk}" stroke-width=".5" opacity=".6"/>'
        s += f'<ellipse cx="{f(x - R * .35)}" cy="{f(y - R * .4)}" rx="{f(R * .3)}" ry="{f(R * .17)}" fill="#fff" opacity=".45"/>'
    return s


def d_goji(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 16, rmax=29, sep=10):
        inner = (f'<ellipse rx="6" ry="2.8" fill="{c}" stroke="{dk}" stroke-width=".6"/>'
                 f'<path d="M-4,0 q4,-1.5 8,0" fill="none" stroke="{dk}" stroke-width=".4" opacity=".6"/>'
                 f'<circle cx="6" cy="0" r=".8" fill="{lt}"/>'
                 f'<ellipse cx="-2" cy="-1.2" rx="2" ry=".6" fill="#fff" opacity=".5"/>')
        s += g_rot(x, y, r.uniform(0, 180), inner)
    return s


def d_jujube(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 6, rmax=24, sep=20):
        inner = f'<ellipse rx="12" ry="8.5" fill="{c}" stroke="{dk}" stroke-width="1"/>'
        for k in range(4):
            yy = r.uniform(-6, 6)
            inner += f'<path d="M{f(r.uniform(-9, -4))},{f(yy)} q{f(r.uniform(4, 7))},{f(r.uniform(-3, 3))} {f(r.uniform(8, 13))},{f(r.uniform(-1, 1))}" fill="none" stroke="{dk}" stroke-width=".7"/>'
        inner += '<ellipse cx="-4" cy="-4" rx="4" ry="1.6" fill="#fff" opacity=".35"/>'
        inner += f'<circle cx="12" cy="0" r="1.3" fill="{shade(c, .4)}"/>'
        s += g_rot(x, y, r.uniform(0, 180), inner)
    return s


def d_fruitslice(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 5, rmax=24, sep=22):
        R = r.uniform(11, 14)
        inner = f'<circle r="{f(R)}" fill="{c}" stroke="{dk}" stroke-width="1.4"/>'
        inner += f'<circle r="{f(R * .78)}" fill="{shade(c, .45)}"/>'
        k = r.randint(7, 10)
        for i in range(k):
            a = 2 * math.pi * i / k
            inner += f'<line x1="0" y1="0" x2="{f(R * .78 * math.cos(a))}" y2="{f(R * .78 * math.sin(a))}" stroke="{c}" stroke-width="1"/>'
        for i in range(5):
            a = 2 * math.pi * i / 5 + .3
            inner += f'<ellipse cx="{f(R * .35 * math.cos(a))}" cy="{f(R * .35 * math.sin(a))}" rx="1.4" ry=".8" fill="{dk}"/>'
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_peel(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 5, rmax=22, sep=20):
        p = blob(x, y, r.uniform(11, 14), r, n=8, jag=.35, sx=1.3, sy=.8, rot=r.uniform(0, 3))
        s += f'<path d="{p}" fill="{c}" stroke="{dk}" stroke-width="1"/>'
        s += f'<path d="{blob(x + 1, y + 1, 7, r, n=7, jag=.3, sx=1.2, sy=.6)}" fill="{shade(c, .5)}" opacity=".8"/>'
        for _ in range(10):
            s += f'<circle cx="{f(x + r.uniform(-9, 9))}" cy="{f(y + r.uniform(-6, 6))}" r=".6" fill="{dk}" opacity=".6"/>'
    return s


def d_pulp(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 9, rmax=26, sep=14):
        R = r.uniform(7, 9)
        s += f'<path d="{blob(x, y, R, r, n=8, jag=.35)}" fill="{shade(c, r.uniform(-.15, .1))}" stroke="{shade(dk, -.2)}" stroke-width=".8"/>'
        for _ in range(3):
            s += f'<path d="M{f(x + r.uniform(-5, 0))},{f(y + r.uniform(-4, 4))} q3,{f(r.uniform(-3, 3))} {f(r.uniform(5, 8))},0" fill="none" stroke="{shade(dk, -.3)}" stroke-width=".6"/>'
        s += f'<ellipse cx="{f(x - 2)}" cy="{f(y - 3)}" rx="2.5" ry="1" fill="#fff" opacity=".4"/>'
    return s


def d_mineral(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 5, rmax=24, sep=22):
        n = r.randint(5, 7)
        pts = []
        for i in range(n):
            a = 2 * math.pi * i / n + r.uniform(-.2, .2)
            R = r.uniform(9, 14)
            pts.append((x + R * math.cos(a), y + R * math.sin(a) * .85))
        d = "M" + " L".join(f"{f(a)},{f(b)}" for a, b in pts) + "Z"
        stroke = shade(c, -.45) if lum(c) > .7 else dk
        s += f'<path d="{d}" fill="{c}" stroke="{stroke}" stroke-width="1"/>'
        for i in range(0, n, 2):
            s += f'<line x1="{f(x + r.uniform(-2, 2))}" y1="{f(y + r.uniform(-2, 2))}" x2="{f(pts[i][0])}" y2="{f(pts[i][1])}" stroke="{stroke}" stroke-width=".5" opacity=".6"/>'
        for i in range(4):
            yy = y - 6 + i * 4
            s += f'<line x1="{f(x - 6)}" y1="{f(yy)}" x2="{f(x + 6)}" y2="{f(yy + 1.5)}" stroke="{stroke}" stroke-width=".4" opacity=".35"/>'
    return s


def d_crystal(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 7, rmax=26, sep=17):
        w, h = r.uniform(4, 6), r.uniform(9, 14)
        inner = (f'<path d="M0,{f(-h)} L{f(w)},{f(-h * .6)} L{f(w)},{f(h * .6)} L0,{f(h)} L{f(-w)},{f(h * .6)} L{f(-w)},{f(-h * .6)}Z" fill="{c}" stroke="#8a9aa6" stroke-width=".8" opacity=".9"/>'
                 f'<path d="M0,{f(-h)} L0,{f(h)} M{f(-w)},{f(-h * .6)} L0,{f(-h * .3)} L{f(w)},{f(-h * .6)}" fill="none" stroke="#9aaab6" stroke-width=".5"/>'
                 f'<path d="M{f(-w * .6)},{f(-h * .3)} L{f(-w * .6)},{f(h * .4)}" stroke="#fff" stroke-width="1.2" opacity=".8"/>')
        s += g_rot(x, y, r.uniform(-60, 60), inner)
    return s


def d_resin(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 10, rmax=27, sep=13):
        R = r.uniform(4.5, 7)
        inner = (f'<path d="M0,{f(-R * 1.5)} C{f(R)},{f(-R * .4)} {f(R)},{f(R)} 0,{f(R)} C{f(-R)},{f(R)} {f(-R)},{f(-R * .4)} 0,{f(-R * 1.5)}Z" fill="{c}" stroke="{dk}" stroke-width=".6" opacity=".92"/>'
                 f'<ellipse cx="{f(-R * .3)}" cy="{f(-R * .1)}" rx="{f(R * .2)}" ry="{f(R * .4)}" fill="#fff" opacity=".55"/>')
        s += g_rot(x, y, r.uniform(-90, 90), inner)
    return s


def d_wood(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 7, rmax=24, sep=12):
        L, w = r.uniform(14, 22), r.uniform(3, 5)
        inner = f'<path d="M{f(-L)},{f(-w)} L{f(L)},{f(-w * .6)} L{f(L * .9)},{f(w)} L{f(-L * .95)},{f(w * .7)}Z" fill="{c}" stroke="{shade(dk, -.2)}" stroke-width=".7"/>'
        for k in range(3):
            yy = -w * .5 + k * w * .5
            inner += f'<path d="M{f(-L + 2)},{f(yy)} q{f(L * .5)},{f(r.uniform(-1.5, 1.5))} {f(2 * L - 4)},0" fill="none" stroke="{shade(dk, -.3)}" stroke-width=".4" opacity=".8"/>'
        s += g_rot(x, y, r.uniform(-40, 40) + r.choice([0, 90]), inner)
    return s


def d_shavings(r, c, dk, lt):
    s = ""
    for _ in range(26):
        x, y = 50 + r.uniform(-24, 24), 50 + r.uniform(-24, 24)
        a = r.uniform(0, 360)
        L = r.uniform(10, 18)
        s += g_rot(x, y, a, f'<path d="M{f(-L)},0 C{f(-L / 2)},-8 {f(L / 2)},8 {f(L)},0" fill="none" stroke="{r.choice([c, dk, lt])}" stroke-width="{r.uniform(1.4, 2.6):.1f}" stroke-linecap="round"/>')
    return s


def d_calyx(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 5, rmax=24, sep=22):
        inner = ""
        for i in range(4):
            inner += f'<path d="M0,0 C6,-3 10,-8 12,-2 C11,2 5,3 0,0Z" fill="{c}" stroke="{dk}" stroke-width=".7" transform="rotate({i * 90 + r.uniform(-8, 8):.0f})"/>'
        inner += f'<circle r="4" fill="{shade(c, .25)}" stroke="{dk}" stroke-width=".7"/><circle r="1.4" fill="{dk}"/>'
        s += g_rot(x, y, r.uniform(0, 90), inner)
    return s


def d_membrane(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 5, rmax=22, sep=18):
        s += f'<path d="{blob(x, y, r.uniform(10, 13), r, n=11, jag=.35, sx=1.2)}" fill="{c}" stroke="{dk}" stroke-width=".7" opacity=".85"/>'
        for _ in range(4):
            s += f'<path d="M{f(x - 8)},{f(y + r.uniform(-6, 6))} q4,-2 8,0 t8,0" fill="none" stroke="{dk}" stroke-width=".5" opacity=".7"/>'
    return s


def d_powder(r, c, dk, lt):
    s = f'<path d="M14,70 C24,40 40,26 50,26 C60,26 76,40 86,70 Q50,78 14,70Z" fill="{c}" stroke="{dk}" stroke-width="1"/>'
    s += f'<path d="M30,46 C38,34 46,30 52,30" fill="none" stroke="#fff" stroke-width="2" opacity=".5"/>'
    for _ in range(120):
        x, y = r.uniform(18, 82), r.uniform(30, 72)
        s += f'<circle cx="{f(x)}" cy="{f(y)}" r=".45" fill="{r.choice([dk, lt])}" opacity=".7"/>'
    return s


def d_tube(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 6, rmax=24, sep=14):
        L, w = r.uniform(13, 19), r.uniform(3, 4)
        inner = (f'<rect x="{f(-L)}" y="{f(-w)}" width="{f(2 * L)}" height="{f(2 * w)}" rx="1" fill="{c}" stroke="{dk}" stroke-width=".8"/>'
                 f'<ellipse cx="{f(L)}" cy="0" rx="1.6" ry="{f(w)}" fill="{lt}" stroke="{dk}" stroke-width=".6"/>'
                 f'<ellipse cx="{f(L)}" cy="0" rx=".8" ry="{f(w * .5)}" fill="{shade(dk, -.4)}"/>')
        for k in range(6):
            xx = -L + (k + .5) * 2 * L / 6
            inner += f'<line x1="{f(xx)}" y1="{f(-w)}" x2="{f(xx + 1)}" y2="{f(w)}" stroke="{dk}" stroke-width=".5" opacity=".7"/>'
        s += g_rot(x, y, r.uniform(-70, 70), inner)
    return s


def d_oyster(r, c, dk, lt):
    s = ""
    for (x, y, rot) in [(38, 42, -20), (62, 60, 30)]:
        inner = f'<path d="M0,-22 C14,-20 18,4 10,20 C2,26 -10,24 -14,12 C-18,-2 -12,-20 0,-22Z" fill="{c}" stroke="{dk}" stroke-width="1.2"/>'
        for k in range(1, 5):
            sc = 1 - k * .18
            inner += f'<path d="M0,{f(-22 * sc)} C{f(14 * sc)},{f(-20 * sc)} {f(18 * sc)},{f(4 * sc)} {f(10 * sc)},{f(20 * sc)}" fill="none" stroke="{dk}" stroke-width=".6" opacity=".7" transform="translate(0,{f(k * 3)})"/>'
        s += g_rot(x, y, rot, inner)
    return s


def d_abalone(r, c, dk, lt):
    s = ('<defs><linearGradient id="nacre" x1="0" y1="0" x2="1" y2="1">'
         '<stop offset="0" stop-color="#cfe6e4"/><stop offset=".35" stop-color="#e6d6ee"/>'
         '<stop offset=".7" stop-color="#d4e8d0"/><stop offset="1" stop-color="#e8e0c8"/></linearGradient></defs>')
    s += f'<path d="M20,58 C16,32 40,16 62,22 C82,28 88,50 78,66 C66,82 30,82 20,58Z" fill="url(#nacre)" stroke="#8a8a80" stroke-width="1.2"/>'
    s += '<path d="M30,60 C30,44 44,32 60,34 C72,36 76,50 70,60" fill="none" stroke="#a8a8a0" stroke-width=".8"/>'
    for i in range(6):
        t = i / 5
        x, y = 26 + t * 50, 52 - math.sin(t * math.pi) * 26
        s += f'<circle cx="{f(x)}" cy="{f(y)}" r="2" fill="#6a6a60"/>'
    return s


def d_turtle(r, c, dk, lt):
    s = f'<ellipse cx="50" cy="50" rx="30" ry="34" fill="{c}" stroke="{dk}" stroke-width="1.4"/>'
    s += f'<line x1="50" y1="18" x2="50" y2="82" stroke="{dk}" stroke-width="1"/>'
    for yy in (32, 44, 56, 68):
        s += f'<path d="M24,{yy} Q50,{yy + 4} 76,{yy}" fill="none" stroke="{dk}" stroke-width=".9"/>'
    for k in range(8):
        s += f'<path d="M{f(50 + (k % 2 * 2 - 1) * 30)},{f(28 + k // 2 * 12)} q{f((k % 2 * 2 - 1) * 5)},4 0,8" fill="none" stroke="{dk}" stroke-width="1"/>'
    s += '<ellipse cx="40" cy="36" rx="7" ry="3" fill="#fff" opacity=".3"/>'
    return s


def d_antler(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 5, rmax=24, sep=22):
        R = r.uniform(10, 13)
        inner = f'<circle r="{f(R)}" fill="{dk}"/>'
        inner += f'<circle r="{f(R * .85)}" fill="{shade(c, .35)}"/>'
        for _ in range(26):
            a, d = r.uniform(0, 2 * math.pi), math.sqrt(r.random()) * R * .7
            inner += f'<circle cx="{f(d * math.cos(a))}" cy="{f(d * math.sin(a))}" r=".7" fill="{c}"/>'
        for i in range(24):
            a = 2 * math.pi * i / 24
            inner += f'<line x1="{f(R * math.cos(a))}" y1="{f(R * math.sin(a))}" x2="{f((R + 1.8) * math.cos(a))}" y2="{f((R + 1.8) * math.sin(a))}" stroke="{dk}" stroke-width=".5"/>'
        s += g_rot(x, y, 0, inner)
    return s


def d_cordyceps(r, c, dk, lt):
    s = ""
    for k in range(4):
        x0, y0 = 26 + k * 15, 30 + r.uniform(-4, 8)
        rot = r.uniform(-15, 15)
        inner = ""
        pts = [(0, 0), (2, 8), (3, 16), (2, 24)]
        inner += f'<path d="{taper(pts, 3.2, 2.4)}" fill="{c}" stroke="{dk}" stroke-width=".7"/>'
        for i in range(1, 9):
            yy = i * 2.8
            inner += f'<line x1="-1" y1="{f(yy)}" x2="5.5" y2="{f(yy)}" stroke="{dk}" stroke-width=".5"/>'
        inner += f'<path d="M0,0 C-1,-10 1,-18 -1,-28" fill="none" stroke="#5a3a20" stroke-width="1.8" stroke-linecap="round"/>'
        s += g_rot(x0, y0 + 12, rot, inner)
    return s


def d_block(r, c, dk, lt):
    s = ""
    for k in range(3):
        x, y = 50 + (k - 1) * 4, 34 + k * 14
        inner = (f'<path d="M-24,-5 l6,-4 h40 l-6,4Z" fill="{shade(c, .25)}"/>'
                 f'<path d="M16,-5 l6,-4 v8 l-6,4Z" fill="{shade(c, -.3)}"/>'
                 f'<rect x="-24" y="-5" width="40" height="8" fill="{c}" stroke="#000" stroke-width=".5"/>'
                 f'<line x1="-20" y1="-3" x2="10" y2="-3" stroke="#fff" stroke-width="1" opacity=".35"/>')
        s += g_rot(x, y, r.uniform(-8, 8), inner)
    return s


def d_syrup(r, c, dk, lt):
    s = (f'<ellipse cx="50" cy="44" rx="32" ry="10" fill="#e8e4dc" stroke="#9a948a" stroke-width="1"/>'
         f'<path d="M18,44 C20,70 34,80 50,80 C66,80 80,70 82,44" fill="#e8e4dc" stroke="#9a948a" stroke-width="1"/>'
         f'<ellipse cx="50" cy="46" rx="27" ry="7.5" fill="{c}"/>'
         f'<ellipse cx="42" cy="44" rx="8" ry="2" fill="#fff" opacity=".45"/>'
         f'<path d="M58,20 C58,30 54,36 54,46" fill="none" stroke="{c}" stroke-width="3" stroke-linecap="round"/>')
    return s


def d_scale(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 8, rmax=26, sep=14):
        inner = (f'<path d="M-10,0 C-6,-6 6,-6 10,0 C6,4 -6,4 -10,0Z" fill="{c}" stroke="#a89878" stroke-width=".7" opacity=".95"/>'
                 f'<path d="M-7,-1 Q0,-4 7,-1" fill="none" stroke="#fff" stroke-width=".8" opacity=".7"/>')
        for k in (-4, 0, 4):
            inner += f'<line x1="{k}" y1="-3" x2="{k + 1}" y2="2.5" stroke="#b8a888" stroke-width=".4"/>'
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_bulb(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 6, rmax=24, sep=19):
        R = r.uniform(8, 10)
        inner = (f'<path d="M0,{f(-R)} C{f(R * 1.1)},{f(-R)} {f(R * 1.1)},{f(R)} 0,{f(R)} C{f(-R * 1.1)},{f(R)} {f(-R * 1.1)},{f(-R)} 0,{f(-R)}Z" fill="{c}" stroke="#a89878" stroke-width=".8"/>'
                 f'<path d="M0,{f(-R)} C{f(R * .5)},{f(-R * .3)} {f(R * .4)},{f(R * .6)} 0,{f(R)}" fill="none" stroke="#a89878" stroke-width=".8"/>'
                 f'<ellipse cx="{f(-R * .45)}" cy="{f(-R * .3)}" rx="{f(R * .2)}" ry="{f(R * .35)}" fill="#fff" opacity=".6"/>')
        s += g_rot(x, y, r.uniform(-30, 30), inner)
    return s


def d_star(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 7, rmax=25, sep=17):
        pts = []
        for i in range(10):
            a = math.pi * i / 5
            R = 9 if i % 2 == 0 else 4.5
            pts.append((R * math.cos(a), R * math.sin(a)))
        d = "M" + " L".join(f"{f(a)},{f(b)}" for a, b in pts) + "Z"
        inner = f'<path d="{d}" fill="{c}" stroke="{dk}" stroke-width=".8" stroke-linejoin="round"/>'
        for i in range(0, 10, 2):
            inner += f'<line x1="0" y1="0" x2="{f(pts[i][0] * 1.25)}" y2="{f(pts[i][1] * 1.25)}" stroke="{dk}" stroke-width=".6"/>'
        s += g_rot(x, y, r.uniform(0, 72), inner)
    return s


def d_strip(r, c, dk, lt):
    s = ""
    for k in range(5):
        y0 = 26 + k * 12
        pts = [(18 + i * 8, y0 + math.sin(i * .9 + k) * 3) for i in range(9)]
        s += f'<path d="{taper(pts, 3.4, 2.4)}" fill="{c}" stroke="{dk}" stroke-width=".7"/>'
        for (px, py) in pts[1:-1]:
            s += f'<line x1="{f(px)}" y1="{f(py - 3)}" x2="{f(px)}" y2="{f(py + 3)}" stroke="{dk}" stroke-width=".5"/>'
    return s


def d_cicada(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 3, rmax=20, sep=24):
        inner = (f'<ellipse cx="0" cy="4" rx="7" ry="11" fill="{c}" stroke="{dk}" stroke-width=".9" opacity=".9"/>'
                 f'<ellipse cx="0" cy="-9" rx="6" ry="4.5" fill="{c}" stroke="{dk}" stroke-width=".9"/>'
                 f'<circle cx="-4" cy="-11" r="1.6" fill="{dk}"/><circle cx="4" cy="-11" r="1.6" fill="{dk}"/>'
                 f'<path d="M0,-6 L0,2" stroke="{dk}" stroke-width="1"/>')
        for k in range(4):
            yy = 4 + k * 3
            inner += f'<path d="M-6,{yy} Q0,{yy + 1.5} 6,{yy}" fill="none" stroke="{dk}" stroke-width=".5"/>'
        for side in (-1, 1):
            for k in range(3):
                yy = -5 + k * 5
                inner += f'<path d="M{side * 5},{yy} l{side * 6},{-2 + k * 2} l{side * 2},4" fill="none" stroke="{dk}" stroke-width=".9"/>'
        s += g_rot(x, y, r.uniform(-40, 40), inner)
    return s


def d_seaweed(r, c, dk, lt):
    s = ""
    for k in range(6):
        x0 = 26 + k * 9
        pts = curve(r, x0, 82, -math.pi / 2 + r.uniform(-.3, .3), 58, n=10, bend=.3)
        d = "M" + " L".join(f"{f(a)},{f(b)}" for a, b in pts)
        s += f'<path d="{d}" fill="none" stroke="{dk}" stroke-width="1.4"/>'
        for (px, py) in pts[1::2]:
            side = r.choice([-1, 1])
            s += g_rot(px, py, side * 50, f'<path d="{leaf_path(5, 2)}" fill="{c}" stroke="{dk}" stroke-width=".4"/>')
            s += f'<circle cx="{f(px - side * 3)}" cy="{f(py + 2)}" r="1.6" fill="{shade(c, .2)}" stroke="{dk}" stroke-width=".4"/>'
    return s


def d_marble(r, c, dk, lt):
    return d_slice(r, c, dk, lt, marble=True)


def d_wheel(r, c, dk, lt):
    return d_slice(r, c, dk, lt, wheel=True)


def d_burr(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 8, rmax=26, sep=15):
        inner = ""
        for i in range(18):
            a = 2 * math.pi * i / 18
            inner += f'<line x1="{f(5.5 * math.cos(a))}" y1="{f(3.5 * math.sin(a))}" x2="{f(8.5 * math.cos(a))}" y2="{f(6 * math.sin(a))}" stroke="{dk}" stroke-width=".6"/>'
        inner += f'<ellipse rx="6" ry="4" fill="{c}" stroke="{dk}" stroke-width=".7"/>'
        s += g_rot(x, y, r.uniform(0, 180), inner)
    return s


def d_anise(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 4, rmax=20, sep=24):
        inner = ""
        for i in range(8):
            inner += (f'<path d="M0,0 C3,-3 12,-4 15,0 C12,4 3,3 0,0Z" fill="{c}" stroke="{dk}" stroke-width=".8" transform="rotate({i * 45})"/>'
                      f'<ellipse cx="9" cy="0" rx="2.4" ry="1.4" fill="{shade(c, .45)}" transform="rotate({i * 45})"/>')
        inner += f'<circle r="2.5" fill="{dk}"/>'
        s += g_rot(x, y, r.uniform(0, 45), inner)
    return s


def d_lotus(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 4, rmax=20, sep=26):
        R = r.uniform(12, 14)
        inner = f'<circle r="{f(R)}" fill="{c}" stroke="{dk}" stroke-width="1.2"/><circle r="2.2" fill="{shade(dk, -.2)}"/>'
        for i in range(8):
            a = 2 * math.pi * i / 8
            inner += f'<ellipse cx="{f(R * .58 * math.cos(a))}" cy="{f(R * .58 * math.sin(a))}" rx="2.6" ry="2" fill="{shade(dk, -.2)}" transform="rotate({i * 45} {f(R * .58 * math.cos(a))} {f(R * .58 * math.sin(a))})"/>'
        s += g_rot(x, y, 0, inner)
    return s


def d_mushroom(r, c, dk, lt):
    s = ""
    for (x, y, sc, rot) in [(40, 46, 1.0, -15), (64, 60, .8, 20)]:
        inner = (f'<path d="M-4,4 C-3,14 -2,20 -5,28 L3,28 C3,20 3,12 4,4Z" fill="{shade(c, -.3)}" stroke="{shade(dk, -.3)}" stroke-width=".8"/>'
                 f'<path d="M-22,2 C-24,-14 20,-20 24,-4 C25,4 14,8 0,7 C-12,7 -20,6 -22,2Z" fill="{c}" stroke="{shade(dk, -.3)}" stroke-width="1"/>')
        for k in range(3):
            inner += f'<path d="M{-18 + k * 3},{1 - k * 3} C-8,{-8 - k * 2} 10,{-9 - k * 2} {20 - k * 3},{-1 - k * 2}" fill="none" stroke="{lt}" stroke-width=".6" opacity=".7"/>'
        inner += '<ellipse cx="-6" cy="-9" rx="7" ry="2.2" fill="#fff" opacity=".35"/>'
        s += f'<g transform="translate({x},{y}) scale({sc}) rotate({rot})">{inner}</g>'
    return s


def d_pearl(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 12, rmax=26, sep=13):
        R = r.uniform(4.5, 6.5)
        s += (f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(R)}" fill="{c}" stroke="#b8b0a8" stroke-width=".7"/>'
              f'<circle cx="{f(x + R * .2)}" cy="{f(y + R * .2)}" r="{f(R * .8)}" fill="#e0dcd8" opacity=".5"/>'
              f'<circle cx="{f(x - R * .35)}" cy="{f(y - R * .35)}" r="{f(R * .3)}" fill="#fff"/>')
    return s


def d_scorpion(r, c, dk, lt):
    s = ""
    for (x, y, rot) in [(40, 42, -25), (62, 62, 150)]:
        inner = f'<ellipse cx="0" cy="0" rx="5" ry="9" fill="{c}" stroke="{dk}" stroke-width=".8"/>'
        for k in range(4):
            inner += f'<line x1="-5" y1="{-4 + k * 3}" x2="5" y2="{-4 + k * 3}" stroke="{dk}" stroke-width=".5"/>'
        tail = [(0, 9), (1, 14), (3, 19), (6, 23), (10, 24), (13, 21)]
        for i, (tx, ty) in enumerate(tail):
            inner += f'<circle cx="{tx}" cy="{ty}" r="{2.6 - i * .2:.1f}" fill="{c}" stroke="{dk}" stroke-width=".6"/>'
        inner += f'<path d="M13,21 q4,-1 3,-5" fill="none" stroke="{dk}" stroke-width="1.2"/>'
        for side in (-1, 1):
            inner += f'<path d="M{side * 3},-8 l{side * 5},-6 l{side * 2},-5" fill="none" stroke="{c}" stroke-width="2"/>'
            inner += f'<ellipse cx="{side * 10}" cy="-21" rx="2.6" ry="4" fill="{c}" stroke="{dk}" stroke-width=".6"/>'
            for k in range(4):
                inner += f'<path d="M{side * 4},{-3 + k * 3} l{side * 6},{-2 + k} l{side * 2},3" fill="none" stroke="{dk}" stroke-width=".8"/>'
        s += g_rot(x, y, rot, inner)
    return s


def d_centipede(r, c, dk, lt):
    s = ""
    for k in range(2):
        y0 = 38 + k * 24
        pts = [(16 + i * 6.8, y0 + math.sin(i * .7 + k * 2) * 4) for i in range(11)]
        for i, (px, py) in enumerate(pts):
            s += f'<line x1="{f(px)}" y1="{f(py - 7)}" x2="{f(px)}" y2="{f(py + 7)}" stroke="{shade(c, .3)}" stroke-width="1"/>'
        for i, (px, py) in enumerate(pts):
            s += f'<ellipse cx="{f(px)}" cy="{f(py)}" rx="3.8" ry="3.2" fill="{c if i else "#2a2a20"}" stroke="{dk}" stroke-width=".6"/>'
    return s


def d_larva(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 5, rmax=22, sep=20):
        inner = ""
        for i in range(8):
            a = math.pi * .9 * i / 7
            inner += f'<circle cx="{f(10 * math.cos(a))}" cy="{f(10 * math.sin(a))}" r="{3.6 - abs(i - 3) * .25:.1f}" fill="{c}" stroke="#a8a090" stroke-width=".6"/>'
        inner += '<circle cx="10" cy="0" r="1" fill="#6a6050"/>'
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_seahorse(r, c, dk, lt):
    s = ""
    for (x, y, sc) in [(40, 50, 1.0), (64, 54, .85)]:
        body = [(0, -20), (4, -14), (5, -6), (4, 2), (1, 9), (-2, 14), (-1, 19), (3, 21), (5, 18)]
        inner = f'<path d="{taper(body, 4.5, 1)}" fill="{c}" stroke="{dk}" stroke-width=".8"/>'
        inner += f'<path d="M-1,-22 C3,-26 7,-24 6,-19 L14,-20 L14,-17 L5,-15Z" fill="{c}" stroke="{dk}" stroke-width=".8"/>'
        inner += f'<circle cx="2" cy="-19" r="1.1" fill="{dk}"/>'
        for (bx, by) in body[1:7]:
            inner += f'<line x1="{f(bx - 4)}" y1="{f(by)}" x2="{f(bx + 4)}" y2="{f(by)}" stroke="{dk}" stroke-width=".5"/>'
        s += f'<g transform="translate({x},{y}) scale({sc})">{inner}</g>'
    return s


def d_beads(r, c, dk, lt):
    s = ""
    for k in range(3):
        x0, y0 = 22 + r.uniform(-3, 3), 34 + k * 15
        inner = ""
        for i in range(6):
            inner += f'<ellipse cx="{i * 9}" cy="0" rx="5" ry="4" fill="{c}" stroke="{dk}" stroke-width=".7"/>'
            inner += f'<ellipse cx="{i * 9 - 1.5}" cy="-1.5" rx="1.8" ry=".8" fill="#fff" opacity=".35"/>'
        s += g_rot(x0, y0, r.uniform(-8, 8), inner)
    return s


def d_berry(r, c, dk, lt):
    s = ""
    for (x, y) in scatter(r, 7, rmax=25, sep=17):
        inner = ""
        for i in range(14):
            a, d = r.uniform(0, 2 * math.pi), math.sqrt(r.random()) * 5
            inner += f'<circle cx="{f(d * math.cos(a) * .8)}" cy="{f(d * math.sin(a))}" r="2.3" fill="{shade(c, r.uniform(-.1, .15))}" stroke="{dk}" stroke-width=".4"/>'
        s += g_rot(x, y, r.uniform(0, 360), inner)
    return s


def d_cuttlebone(r, c, dk, lt):
    s = ""
    for (x, y, rot) in [(42, 44, -30), (60, 60, 20)]:
        inner = f'<ellipse rx="26" ry="10" fill="{c}" stroke="#a8a090" stroke-width="1"/>'
        for k in range(1, 6):
            inner += f'<ellipse cx="{k * 2}" rx="{26 - k * 4}" ry="{10 - k * 1.5}" fill="none" stroke="#c8c0b0" stroke-width=".6"/>'
        s += g_rot(x, y, rot, inner)
    return s


def d_bigfruit(r, c, dk, lt):
    return d_fruit(r, c, dk, lt, n=5, rr=(10, 13))


DRAW = {
    "slice": d_slice, "wheel": d_wheel, "marble": d_marble, "cube": d_cube, "lump": d_lump,
    "stone": d_stone, "rhizome": d_rhizome, "root": d_root, "ginseng": d_ginseng, "tuber": d_tuber,
    "fibrous": d_fibrous, "stem": lambda r, c, dk, lt: d_sticks(r, c, dk, lt, n=16, w=1.4),
    "twig": lambda r, c, dk, lt: d_sticks(r, c, dk, lt, n=9, w=2.6, nodes=False, ends=True),
    "hook": d_hook, "bark": d_bark, "leaf": d_leaf, "herb": d_herb, "spike": d_spike,
    "flower": d_flower, "bud": d_bud, "clove": d_clove, "threads": d_threads, "seed": d_seed,
    "nut": d_nut, "fruit": d_fruit, "goji": d_goji, "jujube": d_jujube, "fruitslice": d_fruitslice,
    "peel": d_peel, "pulp": d_pulp, "mineral": d_mineral, "crystal": d_crystal, "resin": d_resin,
    "wood": d_wood, "shavings": d_shavings, "calyx": d_calyx, "membrane": d_membrane,
    "powder": d_powder, "tube": d_tube, "oyster": d_oyster, "abalone": d_abalone,
    "turtle": d_turtle, "antler": d_antler, "cordyceps": d_cordyceps, "block": d_block,
    "syrup": d_syrup, "scale": d_scale, "bulb": d_bulb, "star": d_star, "strip": d_strip,
    "cicada": d_cicada, "seaweed": d_seaweed, "burr": d_burr, "anise": d_anise, "lotus": d_lotus,
    "mushroom": d_mushroom, "pearl": d_pearl, "scorpion": d_scorpion, "centipede": d_centipede,
    "larva": d_larva, "seahorse": d_seahorse, "beads": d_beads, "berry": d_berry,
    "cuttlebone": d_cuttlebone, "bigfruit": d_bigfruit,
}


def illustration(name, form, color):
    rnd = random.Random(zlib.crc32(name.encode()))
    dk = shade(color, -.45)
    lt = shade(color, .45)
    body = DRAW[form](rnd, color, dk, lt)
    uid = zlib.crc32(name.encode()) % 100000
    plate = (f'<defs><radialGradient id="p{uid}" cx=".45" cy=".4" r=".7">'
             f'<stop offset="0" stop-color="#fbf8f1"/><stop offset="1" stop-color="#ece4d3"/></radialGradient>'
             f'<clipPath id="c{uid}"><circle cx="50" cy="50" r="44"/></clipPath></defs>'
             f'<circle cx="50" cy="50" r="47" fill="#d9ccb2"/>'
             f'<circle cx="50" cy="50" r="44" fill="url(#p{uid})"/>')
    return (f'<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{html.escape(name)}のイラスト">'
            f'{plate}<g clip-path="url(#c{uid})">{body}</g></svg>')


# ---------------------------------------------------------------- page
def load():
    rows = []
    for line in (HERE / "herbs_data.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        p = line.split("|")
        assert len(p) == 11, line
        rows.append(dict(zip("name yomi cat src seimi kikei kou toku sho form color".split(), p)))
    names = [d["name"] for d in rows]
    dup = {n for n in names if names.count(n) > 1}
    assert not dup, f"重複: {dup}"
    order = list(CATS)
    rows.sort(key=lambda d: order.index(d["cat"]))  # 安定ソート：分類内はデータ順
    return rows


PHOTOS = {}


def picture(d):
    ph = PHOTOS.get(d["name"])
    if ph and (HERE / ph["local"]).exists():
        return f'<img src="{ph["local"]}" alt="{html.escape(d["name"])}の写真">'
    return illustration(d['name'], d['form'], d['color'])


def card(d, no):
    cat, ccol = CATS[d["cat"]]
    e = html.escape
    seimi = e(d["seimi"]).replace("／", "<span class=sep>／</span>")
    return f"""
<article class="card" style="--cc:{ccol}">
  <div class="pic">{picture(d)}<span class="no">{no:03d}</span></div>
  <div class="txt">
    <header><h2>{e(d['name'])}</h2><span class="yomi">{e(d['yomi'])}</span><span class="tag">{e(cat)}</span></header>
    <dl>
      <dt>基原</dt><dd>{e(d['src'])}</dd>
      <dt>性味</dt><dd>{seimi}　<b class="k">帰経</b> {e(d['kikei'])}</dd>
      <dt>効能</dt><dd class="kou">{e(d['kou'])}</dd>
      <dt>特徴</dt><dd>{e(d['toku'])}</dd>
      <dt>処方</dt><dd>{e(d['sho'])}</dd>
    </dl>
  </div>
</article>"""


CSS = """
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #888; }
body { font-family: "IPAGothic", "IPAPGothic", "Hiragino Sans", "Yu Gothic", "Meiryo", sans-serif; color: #2b2620;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.page { width: 210mm; height: 297mm; margin: 6mm auto; padding: 9mm 9mm 7mm; background: #fffdf8;
        display: flex; flex-direction: column; overflow: hidden; page-break-after: always; break-after: page; }
.page:last-child { page-break-after: auto; break-after: auto; }
@media print { html, body { background: none; } .page { margin: 0; } }
.ph { display: flex; align-items: flex-end; justify-content: space-between; border-bottom: .6mm solid #6b4a2a;
      padding-bottom: 1.5mm; margin-bottom: 3mm; }
.ph h1 { margin: 0; font-size: 13pt; letter-spacing: .12em; color: #4a2f18; }
.ph h1 small { font-size: 7.5pt; letter-spacing: .05em; color: #8a6a4a; margin-left: 2mm; font-weight: normal; }
.ph .cats { font-size: 7pt; color: #6a5a4a; display: flex; gap: 1.6mm; }
.ph .cats span { display: inline-flex; align-items: center; gap: .8mm; }
.ph .cats i { width: 2.4mm; height: 2.4mm; border-radius: 50%; background: var(--c); display: inline-block; }
.grid { flex: 1; display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: repeat(5, 1fr); gap: 2.6mm; }
.card { display: flex; gap: 2.4mm; border: .3mm solid #d8ccb4; border-left: 1.6mm solid var(--cc); border-radius: 1.5mm;
        padding: 2mm 2.2mm 2mm 2mm; background: #fff; overflow: hidden; break-inside: avoid; }
.pic { position: relative; flex: 0 0 33mm; height: 33mm; align-self: center; }
.pic svg { width: 100%; height: 100%; display: block; }
.pic img { width: 100%; height: 100%; display: block; object-fit: cover; border-radius: 2mm; border: .3mm solid #d8ccb4; }
.credits { font-size: 6.2pt; line-height: 1.45; columns: 2; column-gap: 6mm; flex: 1; }
.credits div { break-inside: avoid; display: flex; gap: 1.2mm; }
.credits .n { color: #a8957a; flex: none; width: 5mm; }
.credits .t { color: #4a3a2a; flex: none; }
.credits .m { color: #7a6a58; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pic .no { position: absolute; left: 0; top: 0; font-size: 6pt; color: #fff; background: var(--cc); border-radius: 1mm;
           padding: .2mm 1mm; letter-spacing: .05em; }
.txt { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.txt header { display: flex; flex-wrap: wrap; row-gap: .5mm; align-items: baseline; gap: 1.5mm; border-bottom: .25mm dashed #d8ccb4; padding-bottom: .8mm; margin-bottom: .9mm; }
.txt h2 { margin: 0; font-size: 17pt; letter-spacing: .06em; color: #2b2015; white-space: nowrap; }
.yomi { font-size: 7.8pt; color: #7a6a58; white-space: nowrap; }
.tag { margin-left: auto; font-size: 7pt; color: #fff; background: var(--cc); border-radius: 3mm; padding: .3mm 1.8mm; white-space: nowrap; }
dl { margin: 0; display: grid; grid-template-columns: auto 1fr; column-gap: 1.4mm; row-gap: 1.1mm; font-size: 7.9pt; line-height: 1.42; }
dt { font-size: 6.8pt; color: #fff; background: #8a7358; border-radius: .8mm; padding: 0 .9mm; height: fit-content;
     margin-top: .25mm; line-height: 1.5; }
dd { margin: 0; }
dd.kou { font-weight: bold; color: #3a2a1a; }
b.k { font-size: 6.8pt; color: #fff; background: #a8957a; border-radius: .8mm; padding: 0 .9mm; font-weight: normal; }
.sep { color: #b09a7a; margin: 0 .3mm; }
.pf { display: flex; justify-content: space-between; font-size: 6.4pt; color: #8a7a68; margin-top: 2mm; }
/* 表紙・索引 */
.cover { justify-content: flex-start; }
.cover .title { text-align: center; margin: 14mm 0 6mm; }
.samples { display: flex; justify-content: center; gap: 3mm; margin: 0 6mm 7mm; }
.samples figure { margin: 0; width: 19mm; text-align: center; font-size: 7.5pt; color: #6a5a4a; }
.samples svg { width: 19mm; height: 19mm; display: block; margin-bottom: 1mm; }
.cover .title h1 { font-size: 30pt; letter-spacing: .3em; margin: 0 0 3mm; color: #4a2f18; }
.cover .title p { margin: 0; color: #7a5a3a; font-size: 10pt; letter-spacing: .1em; }
.cover .title .seal { display: inline-block; margin-top: 6mm; border: .8mm solid #b8302a; color: #b8302a; padding: 2mm 3mm;
                      font-size: 11pt; letter-spacing: .2em; border-radius: 1mm; }
.howto { display: grid; grid-template-columns: 1fr 1fr; gap: 5mm; margin: 0 6mm 6mm; font-size: 8.5pt; line-height: 1.65; }
.box { border: .3mm solid #d8ccb4; border-radius: 2mm; padding: 3.5mm 4.5mm; background: #fff; }
.box h3 { margin: 0 0 2mm; font-size: 10pt; color: #4a2f18; border-left: 1.2mm solid #b8902a; padding-left: 2mm; }
.box ul { margin: 0; padding-left: 4.5mm; }
.legend { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1.6mm 3mm; font-size: 8.5pt; }
.legend span { display: flex; align-items: center; gap: 1.6mm; }
.legend i { width: 3.4mm; height: 3.4mm; border-radius: 50%; background: var(--c); flex: none; }
.legend em { margin-left: auto; font-style: normal; color: #8a7a68; font-size: 7.5pt; }
.note { margin: auto 6mm 0; font-size: 7.5pt; color: #7a6a58; line-height: 1.6; border-top: .3mm solid #d8ccb4; padding-top: 2.5mm; }
.index { columns: 4; column-gap: 5mm; font-size: 7.6pt; line-height: 1.62; flex: 1; }
.index h3 { font-size: 8.5pt; margin: 1.6mm 0 .6mm; color: #4a2f18; break-after: avoid; border-bottom: .25mm solid #d8ccb4; }
.index div { display: flex; white-space: nowrap; gap: 1mm; break-inside: avoid; }
.index div .n { color: #a8957a; width: 6mm; flex: none; }
.index div > span:nth-child(2) { overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.index div .y { color: #8a7a68; font-size: 6.6pt; }
.index div .p { margin-left: auto; color: #6a5a4a; flex: none; padding-left: 1mm; }
"""


def kana_row(y):
    rows = "あかさたなはまやらわ"
    bounds = "あかさたなはまやらわん"
    ch = y[0]
    for i in range(len(rows)):
        if bounds[i] <= ch < bounds[i + 1]:
            return rows[i] + "行"
    return "わ行"


def main():
    global PHOTOS
    pj = HERE / "photos.json"
    if pj.exists():
        PHOTOS = json.loads(pj.read_text(encoding="utf-8"))
    rows = load()
    pages = [rows[i:i + PER_PAGE] for i in range(0, len(rows), PER_PAGE)]
    INDEX_PER_PAGE = 175
    n_index = -(-len(rows) // INDEX_PER_PAGE)
    CREDIT_PER_PAGE = 130
    credited = [d for d in rows if d["name"] in PHOTOS and (HERE / PHOTOS[d["name"]]["local"]).exists()]
    n_credit = -(-len(credited) // CREDIT_PER_PAGE)
    total_pages = len(pages) + 1 + n_index + n_credit  # 表紙 + 本文 + 索引 + 写真出典
    out = []

    # 表紙
    counts = {}
    for d in rows:
        counts[d["cat"]] = counts.get(d["cat"], 0) + 1
    legend = "".join(f'<span style="--c:{CATS[k][1]}"><i></i>{CATS[k][0]}<em>{counts[k]}種</em></span>'
                     for k in CATS if k in counts)
    pick = ["人参", "甘草", "桂皮", "大棗", "生姜", "陳皮", "菊花", "枸杞子"]
    byname = {d["name"]: d for d in rows}
    samples = "".join(f'<figure>{illustration(n + "_s", byname[n]["form"], byname[n]["color"])}{n}</figure>' for n in pick)
    out.append(f"""
<section class="page cover">
  <div class="title">
    <p>漢方・中医学</p>
    <h1>生薬図鑑</h1>
    <p>{len(rows)} 種の素材カード</p>
    <div class="seal">保存版</div>
  </div>
  <div class="samples">{samples}</div>
  <div class="howto">
    <div class="box"><h3>カードの見かた</h3><ul>
      <li><b>基原</b>：原料となる植物・動物・鉱物と使用部位</li>
      <li><b>性味</b>：味（酸・苦・甘・辛・鹹など）／性質（寒・涼・平・温・熱）</li>
      <li><b>帰経</b>：主に作用するとされる臓腑・経絡</li>
      <li><b>効能</b>：中医学での主な働き</li>
      <li><b>処方</b>：その生薬を含む代表的な漢方処方</li>
    </ul></div>
    <div class="box"><h3>性味のめやす</h3>
      <b>五味</b><br>酸＝収斂・固渋　苦＝清熱・燥湿・降泄<br>甘＝補益・緩和　辛＝発散・行気・行血<br>鹹＝軟堅・瀉下　淡＝滲湿・利尿<br>
      <b>四気（五性）</b><br>寒・涼＝熱を冷ます　温・熱＝冷えを温める<br>平＝寒熱の偏りが少ない
    </div>
  </div>
  <div class="howto" style="grid-template-columns:1fr">
    <div class="box"><h3>分類（色分け）と収録数</h3><div class="legend">{legend}</div></div>
  </div>
  <p class="note">※ 本資料は学習・参考用です。性味・帰経・効能は代表的な中医学の分類に基づいて簡潔にまとめたもので、文献により異なる場合があります。<br>
  ※ 写真はウィキペディアの記事画像（多くは原料植物）です。写真が見つからないものはイラストで表しています。<br>
  ※ 生薬・漢方薬の服用は、自己判断せず医師・薬剤師・登録販売者にご相談ください。附子・半夏など有毒成分を含むものもあります。</p>
  <div class="pf"><span>漢方・中医学 生薬図鑑</span><span>1 / {total_pages}</span></div>
</section>""")

    # 本文
    index = []
    no = 0
    for pi, chunk in enumerate(pages, start=2):
        cards = []
        for d in chunk:
            no += 1
            cards.append(card(d, no))
            index.append((d, no, pi))
        cats_here = []
        for d in chunk:
            if d["cat"] not in cats_here:
                cats_here.append(d["cat"])
        cats_html = "".join(f'<span style="--c:{CATS[k][1]}"><i></i>{CATS[k][0]}</span>' for k in cats_here)
        out.append(f"""
<section class="page">
  <div class="ph"><h1>生薬図鑑<small>漢方・中医学の素材</small></h1><div class="cats">{cats_html}</div></div>
  <div class="grid">{''.join(cards)}</div>
  <div class="pf"><span>※学習・参考用。服用は医師・薬剤師に相談してください。写真は主に原料植物、イラストはイメージです。</span><span>{pi} / {total_pages}</span></div>
</section>""")

    # 索引（五十音）
    index.sort(key=lambda t: t[0]["yomi"])
    for ii in range(n_index):
        chunk = index[ii * INDEX_PER_PAGE:(ii + 1) * INDEX_PER_PAGE]
        parts, cur = [], None
        for d, n, p in chunk:
            row = kana_row(d["yomi"])
            if row != cur:
                parts.append(f"<h3>{row}{'（つづき）' if cur is None and ii else ''}</h3>")
                cur = row
            parts.append(f'<div><span class="n">{n:03d}</span><span>{html.escape(d["name"])} <span class="y">{html.escape(d["yomi"])}</span></span><span class="p">p.{p}</span></div>')
        pno = len(pages) + 2 + ii
        out.append(f"""
<section class="page">
  <div class="ph"><h1>索引<small>五十音順 {ii + 1}/{n_index}</small></h1><div class="cats"><span>番号はカード左上の数字</span></div></div>
  <div class="index">{''.join(parts)}</div>
  <div class="pf"><span>漢方・中医学 生薬図鑑</span><span>{pno} / {total_pages}</span></div>
</section>""")

    # 写真の出典
    numbers = {d["name"]: n for d, n, p in index}
    for ci in range(n_credit):
        items = []
        for d in credited[ci * CREDIT_PER_PAGE:(ci + 1) * CREDIT_PER_PAGE]:
            ph = PHOTOS[d["name"]]
            who = " / ".join(x for x in (ph.get("artist"), ph.get("license")) if x)
            items.append(f'<div><span class="n">{numbers[d["name"]]:03d}</span><span class="t">{html.escape(d["name"])}</span>'
                         f'<span class="m">{html.escape(ph["file"])}　{html.escape(who)}</span></div>')
        pno = len(pages) + 2 + n_index + ci
        out.append(f"""
<section class="page">
  <div class="ph"><h1>写真の出典<small>Wikipedia / Wikimedia Commons</small></h1><div class="cats"><span>番号・生薬名・ファイル名・作者／ライセンス</span></div></div>
  <div class="credits">{''.join(items)}</div>
  <div class="pf"><span>写真は主にウィキペディア記事の代表画像（多くは植物の写真）です。</span><span>{pno} / {total_pages}</span></div>
</section>""")

    doc = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>生薬図鑑</title><style>{CSS}</style></head>
<body>{''.join(out)}</body></html>"""
    (HERE / "kampo_herbs.html").write_text(doc, encoding="utf-8")
    print(f"{len(rows)} herbs, {total_pages} pages")


if __name__ == "__main__":
    main()
