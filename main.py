#!/usr/bin/env python3
"""Corgi Astronaut Slurping Ramen in Zero Gravity -- v3 painterly edition.

Pure-stdlib rasterizer (no external assets): layered translucent gradient
blobs, hundreds of individual fur strokes, rim light and glow passes build
one original 1024x1024 picture, written to /output/entry.png (falling back
to ./entry.png when /output is absent).
"""
import math
import os
import struct
import zlib

S = 2            # supersample factor
W = H = 1024
CW, CH = W * S, H * S
buf = bytearray(CW * CH * 3)
_seed = [987654321]


def rnd():
    _seed[0] = (_seed[0] * 1103515245 + 12345) % (2 ** 31)
    return _seed[0] / 2 ** 31


_tables = {}


def blend_span(y, x0, x1, color, alpha):
    """Alpha-blend a horizontal span at C speed via bytes.translate."""
    key = (color, round(alpha, 3))
    tabs = _tables.get(key)
    if tabs is None:
        a = alpha
        tabs = [bytes(int(v * (1 - a) + color[k] * a) for v in range(256))
                for k in range(3)]
        _tables[key] = tabs
    i0 = (y * CW + x0) * 3
    i1 = (y * CW + x1 + 1) * 3
    seg = bytearray(buf[i0:i1])
    for k in range(3):
        seg[k::3] = seg[k::3].translate(tabs[k])
    buf[i0:i1] = seg


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    cr, sr = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + 2
    ay = max(0, int((cy - ext) * S))
    by = min(CH, int((cy + ext) * S))
    A = (cr / rx) ** 2 + (sr / ry) ** 2
    for y in range(ay, by):
        fy = y / S - cy
        B = 2 * fy * (cr * sr / rx ** 2 - sr * cr / ry ** 2)
        C = (fy * sr / rx) ** 2 + (fy * cr / ry) ** 2 - 1
        disc = B * B - 4 * A * C
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        x0 = max(0, int(((-B - sq) / (2 * A) + cx) * S))
        x1 = min(CW - 1, int(((-B + sq) / (2 * A) + cx) * S))
        if x1 < x0:
            continue
        if alpha >= 1.0:
            i0 = (y * CW + x0) * 3
            buf[i0:i0 + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
        else:
            blend_span(y, x0, x1, color, alpha)


def grad_ellipse(cx, cy, rx, ry, top, bottom, alpha=1.0):
    """Ellipse filled with a smooth vertical gradient (row-span fills)."""
    ay = max(0, int((cy - ry) * S))
    by = min(CH, int((cy + ry) * S))
    for y in range(ay, by):
        fy = (y / S - cy) / ry
        if abs(fy) >= 1:
            continue
        half = rx * math.sqrt(1 - fy * fy)
        x0 = max(0, int((cx - half) * S))
        x1 = min(CW - 1, int((cx + half) * S))
        t = (fy + 1) / 2
        c = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        if alpha >= 1.0:
            i0 = (y * CW + x0) * 3
            buf[i0:i0 + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)
        else:
            blend_span(y, x0, x1, c, alpha)


def soft(cx, cy, rx, ry, color, alpha=0.10, layers=18, rot=0.0, shrink=0.94):
    """Painterly soft blob; alpha = total opacity at the centre."""
    a = 1 - (1 - min(alpha, 0.97)) ** (1.0 / layers)
    for i in range(layers):
        f = shrink ** i
        ellipse(cx, cy, rx * f, ry * f, color, a, rot)


def glow(cx, cy, r, color, strength=0.35):
    soft(cx, cy, r, r, color, strength, layers=16, shrink=0.90)


def polygon(points, color, alpha=1.0):
    ys = [p[1] for p in points]
    ay = max(0, int(min(ys) * S))
    by = min(CH, int(max(ys) * S))
    n = len(points)
    for y in range(ay, by):
        fy = y / S
        nodes = []
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= fy < y2) or (y2 <= fy < y1):
                nodes.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for j in range(0, len(nodes) - 1, 2):
            sx = max(0, int(nodes[j] * S))
            ex = min(CW, int(nodes[j + 1] * S))
            if alpha >= 1.0 and ex > sx:
                i0 = (y * CW + sx) * 3
                buf[i0:i0 + (ex - sx) * 3] = bytes(color) * (ex - sx)
            elif ex > sx:
                blend_span(y, sx, ex - 1, color, alpha)


def line(x1, y1, x2, y2, width, color, alpha=1.0):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * S * 0.8))
    r = width / 2
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r, color, alpha)


def curve(points, width, color, alpha=1.0):
    for i in range(len(points) - 1):
        line(points[i][0], points[i][1], points[i + 1][0],
             points[i + 1][1], width, color, alpha)


def bez(p0, p1, p2, p3, n=48):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def ring(cx, cy, rx, ry, width, color, alpha=1.0, a0=0.0, a1=2 * math.pi):
    steps = max(48, int(max(rx, ry) * 3))
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a),
                width / 2, width / 2, color, alpha)


def sparkle(cx, cy, r, color=(255, 220, 130), alpha=1.0):
    glow(cx, cy, r * 1.6, color, 0.10)
    polygon([(cx, cy - r), (cx + r * 0.20, cy - r * 0.20), (cx + r, cy),
             (cx + r * 0.20, cy + r * 0.20), (cx, cy + r),
             (cx - r * 0.20, cy + r * 0.20), (cx - r, cy),
             (cx - r * 0.20, cy - r * 0.20)], color, alpha)
    ellipse(cx, cy, r * 0.18, r * 0.18, (255, 255, 245), alpha)


def heart(cx, cy, s, color=(255, 105, 150), alpha=1.0):
    glow(cx, cy, s * 1.7, color, 0.10)
    ellipse(cx - s * 0.42, cy - s * 0.25, s * 0.50, s * 0.50, color, alpha)
    ellipse(cx + s * 0.42, cy - s * 0.25, s * 0.50, s * 0.50, color, alpha)
    polygon([(cx - s * 0.88, cy - s * 0.05), (cx + s * 0.88, cy - s * 0.05),
             (cx, cy + s * 1.1)], color, alpha)
    ellipse(cx - s * 0.45, cy - s * 0.42, s * 0.20, s * 0.13,
            (255, 205, 225), 0.85 * alpha, rot=-0.5)


# palette v3: cinematic deep space vs molten-warm corgi/ramen
NAVY = (7, 10, 42); NAVY2 = (22, 26, 86); VIOLET = (74, 36, 130)
MAGENTA = (150, 48, 120); TEAL = (36, 200, 215); CYAN = (140, 230, 255)
EARTH = (34, 116, 225); EARTH_D = (16, 58, 150); LAND = (64, 196, 116)
CREAM = (255, 241, 216); CREAM_D = (242, 205, 160); WHITE = (252, 252, 255)
FUR = (238, 146, 64); FUR_D = (192, 92, 34); FUR_DD = (150, 64, 26)
FUR_L = (255, 190, 108); FUR_XL = (255, 216, 150); PINK = (252, 158, 168)
RED = (238, 48, 62); RED_D = (168, 24, 44); RED_XD = (110, 14, 34)
ORANGE = (255, 122, 40); GOLD = (255, 198, 66); AMBER = (255, 160, 40)
NOODLE = (255, 218, 118); NOODLE_D = (238, 172, 64); NOODLE_L = (255, 240, 180)
BROWN = (122, 74, 36); BROWN_D = (84, 48, 24); INK = (34, 22, 30)
SUIT_SH = (178, 192, 222); SUIT_D = (120, 138, 180)
GREEN = (66, 204, 112); YOLK = (255, 172, 28)


def background():
    # diagonal cinematic gradient, painted in soft horizontal bands
    for i in range(128):
        t = i / 127
        c = tuple(int(NAVY[k] + (NAVY2[k] - NAVY[k]) * t) for k in range(3))
        ay = i * 16
        buf[ay * CW * 3:(ay + 16) * CW * 3] = bytes(c) * (CW * 16)
    # nebula: many overlapping painterly clouds
    for (x, y, rx, ry, col, a, rot) in [
            (170, 140, 340, 170, VIOLET, 0.38, -0.4),
            (250, 90, 220, 110, MAGENTA, 0.26, -0.3),
            (880, 110, 300, 150, (28, 70, 160), 0.38, 0.3),
            (940, 300, 200, 240, VIOLET, 0.10, 0.2),
            (90, 520, 180, 260, (20, 50, 130), 0.12, 0.1),
            (512, 1010, 620, 240, VIOLET, 0.12, 0.0),
            (700, 60, 260, 100, TEAL, 0.07, 0.2)]:
        soft(x, y, rx, ry, col, a, layers=22, rot=rot, shrink=0.95)
    # stars: three depth layers
    for i in range(420):
        x, y = rnd() * 1024, rnd() * 1024
        r = 0.8 + rnd() * 2.2
        ellipse(x, y, r, r, (255, 255, 240), 0.35 + rnd() * 0.6)
    for (x, y, r) in [(88, 84, 22), (946, 196, 26), (858, 52, 16),
                      (112, 340, 15), (968, 520, 17), (54, 640, 14),
                      (760, 120, 13), (300, 60, 12)]:
        sparkle(x, y, r)
    # Earth: huge planet rising bottom-right behind the window glass,
    # atmosphere glow, painterly continents and cloud swirls
    glow(880, 920, 430, (80, 170, 255), 0.13)
    grad_ellipse(880, 920, 370, 370, (86, 178, 255), EARTH_D)
    soft(760, 800, 170, 100, LAND, 0.20, layers=16, rot=-0.5)
    soft(970, 970, 190, 110, LAND, 0.18, layers=16, rot=0.4)
    soft(700, 960, 100, 60, (120, 225, 150), 0.18, layers=14, rot=0.3)
    soft(990, 760, 90, 50, LAND, 0.16, layers=14, rot=-0.3)
    for (x, y, rx, ry, rot) in [(800, 855, 190, 34, -0.25),
                                 (930, 1025, 210, 38, 0.2),
                                 (720, 900, 120, 24, 0.15),
                                 (960, 845, 130, 26, -0.1)]:
        soft(x, y, rx, ry, WHITE, 0.16, layers=14, rot=rot)
    soft(1030, 920, 260, 370, (6, 12, 52), 0.13, layers=18)   # night side
    soft(936, 648, 104, 62, LAND, 0.5, layers=14, rot=-0.35)
    soft(880, 716, 130, 30, WHITE, 0.4, layers=12, rot=-0.15)
    soft(972, 586, 76, 24, WHITE, 0.35, layers=12, rot=0.1)
    ring(880, 920, 370, 370, 10, CYAN, 0.55, math.radians(95),
         math.radians(270))
    ring(880, 920, 378, 378, 5, (190, 240, 255), 0.35, math.radians(110),
         math.radians(255))
    # spaceship porthole arch framing the whole scene
    ring(512, 500, 585, 585, 34, (105, 122, 162), 1.0,
         math.radians(168), math.radians(372))
    ring(512, 500, 585, 585, 12, (205, 220, 245), 1.0,
         math.radians(180), math.radians(360))
    ring(512, 500, 566, 566, 6, CYAN, 0.5, math.radians(185),
         math.radians(355))
    for a in range(182, 359, 22):
        x = 512 + 585 * math.cos(math.radians(a))
        y = 500 + 585 * math.sin(math.radians(a))
        ellipse(x, y, 9, 9, (70, 86, 124))
        ellipse(x - 3, y - 3, 3.5, 3.5, WHITE)


def fur_strokes(cx, cy, rx, ry, count, shades, alpha=0.5, length=26,
                avoid=None):
    """Individual short fur strokes clipped inside an ellipse."""
    for _ in range(count):
        a = rnd() * 2 * math.pi
        rr = math.sqrt(rnd()) * 0.96
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        if avoid and ((x - avoid[0]) / avoid[2]) ** 2 + \
                ((y - avoid[1]) / avoid[3]) ** 2 < 1:
            continue
        # strokes sweep downward-outward like real cheek fur
        dx = (x - cx) / rx * 0.7
        ln = length * (0.6 + rnd() * 0.8)
        col = shades[int(rnd() * len(shades)) % len(shades)]
        curve(bez((x, y), (x + dx * ln * 0.4, y + ln * 0.45),
                  (x + dx * ln * 0.8, y + ln * 0.8),
                  (x + dx * ln, y + ln), n=8),
              5.6, col, alpha * (0.6 + rnd() * 0.7))


def ear(side):
    """Big rounded corgi ear, gradient + soft inner ear."""
    s = side  # -1 left, +1 right
    bx = 452 + s * 238
    outer = [(bx - s * 128, 344), (bx - s * 116, 240), (bx - s * 58, 140),
             (bx + s * 30, 88), (bx + s * 96, 128), (bx + s * 128, 232),
             (bx + s * 138, 318)]
    polygon(outer, FUR_D)
    inner = [(bx - s * 100, 330), (bx - s * 88, 238), (bx - s * 40, 152),
             (bx + s * 28, 112), (bx + s * 78, 146), (bx + s * 102, 238),
             (bx + s * 108, 306)]
    polygon(inner, FUR)
    soft(bx + s * 16, 220, 78, 112, FUR_L, 0.4, layers=14, rot=s * 0.3)
    pink = [(bx - s * 58, 312), (bx - s * 48, 240), (bx - s * 12, 176),
            (bx + s * 30, 150), (bx + s * 58, 190), (bx + s * 66, 262),
            (bx + s * 62, 300)]
    polygon(pink, PINK)
    soft(bx + s * 10, 240, 36, 62, (255, 202, 212), 0.45, layers=12,
         rot=s * 0.25)
    soft(bx + s * 18, 288, 40, 34, (226, 120, 140), 0.35, layers=10)
    fur_strokes(bx, 230, 92, 118, 46, [FUR_D, FUR_L], alpha=0.22,
                length=13, avoid=(bx + s * 8, 248, 52, 78))


def eye(ex, ey, look_x, look_y):
    """Huge glossy amber eye with painted iris."""
    soft(ex, ey - 6, 62, 74, FUR_DD, 0.18, layers=12)      # socket shade
    grad_ellipse(ex, ey, 54, 66, WHITE, (214, 224, 248))    # sclera
    ix, iy = ex + look_x, ey + look_y
    grad_ellipse(ix, iy, 40, 50, (255, 190, 84), (120, 52, 18))  # iris
    for _ in range(46):                                      # iris fibres
        a = rnd() * 2 * math.pi
        r0 = 14 + rnd() * 10
        line(ix + r0 * math.cos(a) * 0.8, iy + r0 * math.sin(a),
             ix + 37 * math.cos(a) * 0.8, iy + 47 * math.sin(a),
             2.4, (255, 214, 120) if rnd() > 0.5 else (146, 70, 24), 0.55)
    ellipse(ix, iy, 21, 27, (16, 10, 14))                    # pupil
    ellipse(ix - 15, iy - 24, 14, 14, WHITE)                 # catchlights
    ellipse(ix + 13, iy + 18, 7, 7, (200, 235, 255), 0.95)
    ellipse(ix + 4, iy - 34, 5, 5, WHITE, 0.9)
    soft(ix, iy + 40, 30, 14, AMBER, 0.20, layers=8)         # lower bounce
    # thick upper lash line + flicks
    curve(bez((ex - 56, ey - 26), (ex - 30, ey - 66), (ex + 30, ey - 68),
              (ex + 57, ey - 24)), 15, INK)
    for (dx, dy) in [(-58, -30), (-52, -44), (58, -28), (52, -42)]:
        line(ex + dx, ey + dy, ex + dx * 1.22, ey + dy - 13, 7, INK)
    curve(bez((ex - 44, ey + 52), (ex, ey + 68), (ex + 40, ey + 54),
              (ex + 50, ey + 38)), 6, FUR_D, 0.7)


def corgi():
    # ---- suit body: chubby, painterly shaded, mostly behind bowl ----
    grad_ellipse(500, 940, 330, 260, WHITE, SUIT_SH)
    soft(660, 960, 230, 220, SUIT_D, 0.16, layers=18)
    soft(370, 880, 210, 180, WHITE, 0.20, layers=16)
    soft(500, 1030, 300, 130, (150, 168, 205), 0.16, layers=14)
    # kicked-up boots (zero-g joy), bottom corners
    for (x, y, rot) in [(238, 1006, 0.5), (806, 996, -0.45)]:
        grad_ellipse(x, y, 112, 64, WHITE, SUIT_SH)
        ellipse(x - 30 if rot > 0 else x + 30, y + 34, 82, 46, ORANGE,
                rot=rot)
        ellipse(x - 30 if rot > 0 else x + 30, y + 18, 82, 20,
                (255, 176, 96), rot=rot)
    # left arm waving high
    curve(bez((300, 830), (128, 790), (66, 656), (92, 522)), 96, SUIT_SH)
    curve(bez((306, 824), (144, 778), (88, 656), (106, 530)), 82, WHITE)
    soft(150, 680, 44, 120, SUIT_SH, 0.18, layers=12, rot=0.25)
    # waving paw with toe beans
    grad_ellipse(104, 484, 60, 64, (255, 156, 76), ORANGE)
    for dx in (-38, -13, 13, 38):
        ellipse(104 + dx, 426 - abs(dx) * 0.25, 17, 25, ORANGE)
        ellipse(104 + dx, 422 - abs(dx) * 0.25, 9, 13, PINK)
    ellipse(104, 498, 30, 24, PINK, 0.9)
    ellipse(84, 460, 20, 13, (255, 196, 130), 0.9, rot=-0.4)
    # wagging tail right
    soft(828, 852, 74, 46, CREAM, 0.25, layers=12, rot=-0.6)
    ellipse(828, 852, 64, 40, CREAM, rot=-0.6)
    ellipse(858, 832, 36, 25, FUR, rot=-0.6)

    ear(-1)
    ear(1)

    # ---- HEAD: huge close-up, layered painterly gradient ----
    grad_ellipse(452, 448, 322, 292, FUR_L, FUR_D)
    soft(640, 500, 210, 250, FUR_DD, 0.42, layers=20)       # shadow side
    soft(300, 330, 200, 170, FUR_XL, 0.45, layers=20)       # key light
    soft(452, 700, 260, 110, AMBER, 0.32, layers=16)        # ramen bounce
    # fur texture everywhere except muzzle centre
    fur_strokes(452, 448, 318, 288, 380, [FUR_D, FUR, FUR_L],
                alpha=0.16, length=14, avoid=(452, 590, 200, 140))
    fur_strokes(452, 330, 250, 150, 130, [FUR_L, FUR_XL, FUR],
                alpha=0.18, length=12, avoid=(452, 400, 210, 190))
    # cream blaze + giant muzzle
    soft(452, 380, 92, 190, CREAM, 0.5, layers=18)
    ellipse(452, 372, 74, 168, CREAM)
    grad_ellipse(452, 586, 202, 140, CREAM, CREAM_D)
    soft(580, 620, 120, 100, (236, 196, 152), 0.4, layers=14)
    soft(340, 560, 110, 90, WHITE, 0.35, layers=14)
    # cheek fluff spikes
    for s in (-1, 1):
        for i in range(9):
            y = 500 + i * 26
            x = 452 + s * (300 - abs(i - 3) * 14)
            line(x, y, x + s * (16 + rnd() * 14), y + 16 + rnd() * 12,
                 10, FUR if i % 2 else FUR_L, 0.6)
    # blush: soft layered pink
    soft(268, 566, 72, 44, (255, 120, 140), 0.55, layers=16, rot=-0.2)
    soft(640, 566, 72, 44, (255, 120, 140), 0.55, layers=16, rot=0.2)
    for s in (-1, 1):  # blush hatch marks
        for i in range(4):
            x = 452 + s * 168 + i * s * 22
            line(x, 548, x + s * 12, 580, 6, (255, 110, 135), 0.55)
    # brows raised in noodle ecstasy
    curve(bez((262, 372), (306, 338), (366, 338), (396, 368)), 15, FUR_DD)
    curve(bez((514, 368), (546, 336), (608, 338), (646, 372)), 15, FUR_DD)
    # eyes locked onto the noodle waterfall (down-right)
    eye(330, 466, 13, 15)
    eye(578, 466, 13, 15)
    # nose: glossy, wet highlight
    grad_ellipse(452, 556, 52, 38, (74, 56, 70), (18, 12, 20))
    ellipse(434, 542, 18, 11, (190, 180, 205), 0.95, rot=-0.35)
    ellipse(470, 548, 7, 5, WHITE, 0.9)
    curve(bez((452, 592), (452, 606), (440, 614), (424, 612)), 7, INK)
    # open slurp mouth, noodles will pour into it
    grad_ellipse(500, 656, 62, 54, (150, 44, 58), (84, 20, 36))
    ellipse(500, 682, 42, 28, (255, 122, 152))              # tongue
    soft(500, 672, 34, 18, (255, 168, 190), 0.25, layers=10)
    curve(bez((440, 632), (472, 606), (532, 606), (562, 634)), 11, INK)
    ellipse(478, 620, 16, 10, WHITE)                        # fang glint
    # whisker dots + chin fluff
    for (x, y) in [(392, 600), (410, 622), (566, 600), (552, 624)]:
        ellipse(x, y, 4, 4, FUR_D, 0.8)

    # ---- helmet glass bubble over the head ----
    ring(452, 452, 362, 336, 16, (170, 222, 255), 0.85)
    ring(452, 452, 362, 336, 6, WHITE, 0.9, math.radians(150),
         math.radians(305))
    ring(452, 452, 352, 326, 10, CYAN, 0.35, math.radians(-55),
         math.radians(55))                                  # cyan rim R
    ring(452, 452, 352, 326, 8, GOLD, 0.30, math.radians(95),
         math.radians(160))                                 # warm rim low-L
    soft(258, 262, 150, 52, WHITE, 0.17, layers=20, rot=-0.55, shrink=0.965)  # glass shine
    soft(660, 300, 62, 26, WHITE, 0.14, layers=14, rot=0.6, shrink=0.965)
    curve(bez((196, 380), (176, 500), (210, 620), (286, 706)), 7,
          WHITE, 0.35)
    # collar + chest panel + mission patch
    grad_ellipse(500, 796, 238, 44, (232, 240, 252), SUIT_D)
    ellipse(500, 788, 196, 30, SUIT_SH)
    polygon([(420, 848), (586, 848), (586, 962), (420, 962)], (26, 38, 78))
    polygon([(420, 848), (586, 848), (586, 872), (420, 872)], (52, 74, 130))
    for (x, y, c) in [(458, 896, RED), (512, 896, TEAL), (458, 934, GOLD)]:
        glow(x, y, 26, c, 0.18)
        ellipse(x, y, 16, 16, c)
        ellipse(x - 5, y - 5, 5, 5, WHITE)
    polygon([(496, 920), (566, 920), (566, 948), (496, 948)], (140, 220, 255))
    glow(706, 872, 62, GOLD, 0.14)
    ellipse(706, 872, 50, 50, GOLD)
    grad_ellipse(706, 872, 42, 42, (44, 84, 170), (18, 36, 96))
    sparkle(706, 860, 18, WHITE)
    ellipse(706, 896, 22, 10, ORANGE)
    curve(bez((286, 982), (460, 1040), (650, 1040), (772, 966)), 22, ORANGE)


def ramen():
    # right arm raised high, paw gripping chopsticks top-right
    curve(bez((742, 880), (872, 800), (920, 620), (872, 430)), 98, SUIT_SH)
    curve(bez((736, 872), (858, 792), (902, 624), (856, 444)), 84, WHITE)
    soft(876, 660, 46, 130, SUIT_SH, 0.18, layers=12, rot=-0.2)
    curve(bez((812, 520), (846, 492), (884, 478), (912, 486)), 18, ORANGE)
    # warm glow where the noodle waterfall will fall
    glow(680, 540, 320, AMBER, 0.28)
    glow(340, 830, 300, ORANGE, 0.26)

    # ---- noodle waterfall: bundle high right, falls BESIDE the face,
    #      slurp strands arc into the mouth, rest cascade to the bowl ----
    bx, by = 772, 340                     # bundle pinch point
    for i in range(30):
        t = i / 29
        sx = bx - 40 + t * 80
        sy = by - 12 + abs(t - 0.5) * 26
        col = [NOODLE, NOODLE_D, NOODLE_L][i % 3]
        sway = (rnd() - 0.5) * 34
        if i % 4 == 0:                    # strands slurped into the mouth
            curve(bez((sx, sy), (sx - 60 + sway, sy + 170),
                      (640 + sway, 590), (505 + (t - 0.5) * 96, 640)),
                  8.5, col)
        else:                             # cascade right of face -> bowl
            ex = 250 + t * 260
            curve(bez((sx, sy), (sx + 26 + sway, sy + 240),
                      (700 + sway, 742), (ex, 816)), 10, col)
    # hanging loops + loose curls for zero-g chaos (clear of the eyes)
    for (x, y, r) in [(742, 500, 38), (700, 620, 30), (786, 420, 26),
                      (560, 742, 32), (470, 776, 24)]:
        ring(x, y, r, r * 1.3, 8, NOODLE, 1.0, 0, math.pi)
        ring(x, y, r * 0.62, r * 0.85, 7, NOODLE_L, 1.0, 0, math.pi)
    # glossy highlights riding a few strands
    for i in range(8):
        t = i / 7
        sx = bx - 34 + t * 68
        curve(bez((sx, by - 8), (sx + 20, by + 230), (690, 736),
                  (280 + t * 220, 810)), 3.5, NOODLE_L, 0.85)
    # broth droplets flying off the waterfall
    for (x, y, r) in [(700, 440, 12), (756, 560, 10), (648, 660, 9),
                      (806, 470, 8), (590, 720, 11), (716, 680, 8),
                      (668, 372, 8), (470, 800, 9)]:
        glow(x, y, r * 2.6, GOLD, 0.35)
        grad_ellipse(x, y, r, r * 1.35, GOLD, ORANGE)
        ellipse(x - r * 0.32, y - r * 0.45, r * 0.34, r * 0.34, WHITE)

    # chopsticks over the bundle, tips pinching it
    line(962, 240, 756, 352, 15, BROWN_D)
    line(962, 240, 756, 352, 9, BROWN)
    line(938, 306, 746, 388, 15, BROWN_D)
    line(938, 306, 746, 388, 9, (150, 96, 48))
    ellipse(962, 240, 12, 12, GOLD)
    ellipse(938, 306, 12, 12, GOLD)
    # gripping paw wrapped around the sticks
    grad_ellipse(872, 392, 64, 60, (255, 156, 76), ORANGE)
    for (x, y) in [(832, 356), (866, 340), (902, 348)]:
        ellipse(x, y, 20, 26, ORANGE, rot=0.4)
        ellipse(x - 4, y - 8, 9, 12, PINK, rot=0.4)
    ellipse(850, 376, 22, 14, (255, 198, 132), 0.9, rot=-0.4)
    fur_strokes(872, 392, 60, 56, 40, [FUR_D, FUR_L], alpha=0.4, length=16)

    # steam: glowing curls rising off bowl and waterfall
    for (sx, sy, hgt) in [(215, 800, 120), (330, 786, 150), (445, 800, 110)]:
        for wdt, a in [(17, 0.09), (9, 0.15), (5, 0.24)]:
            curve(bez((sx, sy), (sx - 44, sy - hgt * 0.35),
                      (sx + 48, sy - hgt * 0.68), (sx - 8, sy - hgt)),
                  wdt, WHITE, a)

    # ---- giant ramen bowl, foreground bottom-left ----
    polygon([(86, 822), (574, 822), (522, 1024), (140, 1024)], RED_D)
    polygon([(86, 822), (330, 822), (322, 1024), (140, 1024)], RED)
    soft(190, 930, 90, 130, (255, 120, 110), 0.16, layers=14, rot=0.12)
    soft(500, 940, 80, 120, RED_XD, 0.20, layers=14, rot=-0.1)
    polygon([(104, 896), (556, 896), (548, 934), (112, 934)], WHITE)
    polygon([(104, 896), (330, 896), (328, 934), (112, 934)], CREAM)
    # paw-print logo with soft shadow
    ellipse(334, 994, 38, 28, RED_XD, 0.55)
    ellipse(330, 990, 38, 28, WHITE)
    for dx, dy in [(-48, -24), (-17, -34), (17, -34), (48, -24)]:
        ellipse(330 + dx, 990 + dy, 14, 17, WHITE)
    ellipse(168, 880, 26, 74, WHITE, 0.30, rot=0.14)   # bowl shine
    # broth surface: molten gradient + noodle nests + toppings
    grad_ellipse(330, 822, 246, 64, (255, 232, 168), (246, 178, 84))
    soft(330, 812, 200, 44, (255, 244, 200), 0.20, layers=14)
    for (x, y) in [(205, 812), (330, 798), (455, 814), (268, 838),
                   (398, 840)]:
        ring(x, y, 40, 17, 9, NOODLE_D)
        ring(x, y, 24, 10, 8, NOODLE)
    grad_ellipse(212, 816, 46, 28, WHITE, CREAM_D)     # egg half
    grad_ellipse(212, 816, 22, 15, (255, 196, 70), ORANGE)
    ellipse(204, 810, 7, 5, WHITE)
    ellipse(462, 820, 34, 34, WHITE)                   # narutomaki
    ring(462, 820, 19, 19, 10, (255, 130, 170))
    ellipse(462, 820, 6, 6, (255, 130, 170))
    for (x, y) in [(330, 806), (368, 826), (296, 830), (420, 800)]:
        ellipse(x, y, 13, 8, GREEN, rot=0.4)
        ellipse(x, y, 6, 4, (190, 255, 200), rot=0.4)
    ring(330, 822, 246, 64, 7, (255, 240, 205), 0.8, 0, math.pi)
    # left paw clutching the bowl rim
    grad_ellipse(112, 936, 56, 68, (255, 156, 76), ORANGE)
    for dy in (-40, 0, 40):
        ellipse(74, 936 + dy, 22, 18, ORANGE)
        ellipse(70, 932 + dy, 10, 8, PINK)
    ellipse(96, 902, 20, 14, (255, 198, 132), 0.9, rot=-0.4)
    fur_strokes(112, 936, 52, 64, 36, [FUR_D, FUR_L], alpha=0.4, length=15)


def foreground():
    # big soft floating toppings = zero-g depth (foreground layer)
    glow(118, 238, 96, GOLD, 0.12)
    grad_ellipse(118, 238, 62, 48, WHITE, CREAM_D)
    grad_ellipse(118, 238, 30, 24, (255, 200, 76), ORANGE)
    ellipse(106, 228, 10, 7, WHITE)
    glow(924, 640, 84, (255, 140, 180), 0.12)
    grad_ellipse(924, 640, 54, 54, WHITE, (226, 214, 230))
    ring(924, 640, 30, 30, 14, (255, 130, 170))
    ring(924, 640, 13, 13, 9, (255, 170, 200))
    ellipse(924, 640, 6, 6, (255, 110, 155))
    # shrimp arcing top-right with painted stripes
    curve(bez((806, 128), (856, 78), (926, 96), (950, 156)), 40,
          (255, 150, 96))
    curve(bez((806, 128), (856, 78), (926, 96), (950, 156)), 20,
          (255, 196, 150))
    for t in (0.22, 0.42, 0.62, 0.82):
        p = bez((806, 128), (856, 78), (926, 96), (950, 156), n=40)[int(t * 40)]
        line(p[0] - 12, p[1] - 14, p[0] + 10, p[1] + 16, 7,
             (238, 96, 70), 0.8)
    polygon([(950, 156), (996, 132), (984, 188)], (255, 128, 88))
    ellipse(818, 118, 7, 7, INK)
    # chili + scallions drifting
    curve(bez((96, 700), (58, 648), (104, 604), (150, 630)), 20, RED)
    curve(bez((96, 700), (58, 648), (104, 604), (150, 630)), 9,
          (255, 110, 110))
    curve(bez((150, 630), (168, 612), (188, 614), (196, 596)), 10, GREEN)
    for (x, y) in [(196, 420), (884, 820), (70, 540), (956, 420),
                   (640, 150)]:
        ellipse(x, y, 20, 13, GREEN, rot=0.5)
        ellipse(x, y, 10, 6, (190, 255, 200), rot=0.5)
    heart(228, 128, 30)
    heart(664, 84, 22, (255, 150, 180))
    heart(92, 812, 20, (255, 150, 180), 0.95)
    sparkle(724, 196, 20)
    sparkle(150, 968, 16)
    sparkle(958, 748, 15)
    # cinematic vignette + warm centre glow + painterly grain
    glow(480, 520, 560, AMBER, 0.16)
    for (x, y) in [(0, 0), (1024, 0), (0, 1024), (1024, 1024)]:
        soft(x, y, 520, 520, (4, 6, 30), 0.42, layers=18)
    for _ in range(1300):
        x, y = rnd() * 1024, rnd() * 1024
        ellipse(x, y, 1.6, 1.6, WHITE if rnd() > 0.5 else (10, 10, 40),
                0.05 + rnd() * 0.05)


def downsample():
    out = bytearray(W * H * 3)
    row = CW * 3
    for y in range(H):
        a = buf[(2 * y) * row:(2 * y + 1) * row]
        b = buf[(2 * y + 1) * row:(2 * y + 2) * row]
        o = y * W * 3
        out[o:o + W * 3] = bytes(
            (a[j] + a[j + 3] + b[j] + b[j + 3]) >> 2
            for x in range(W) for j in (x * 6, x * 6 + 1, x * 6 + 2))
    return bytes(out)


def write_png(path, rgb):
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3]
                   for y in range(H))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    corgi()
    ramen()
    foreground()
    rgb = downsample()
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    size = write_png(out, rgb)
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
