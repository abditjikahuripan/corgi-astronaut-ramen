#!/usr/bin/env python3
"""Corgi Astronaut Slurping Ramen in Zero Gravity.

Pure-stdlib rasterizer: draws one original 1024x1024 picture and writes it
to /output/entry.png (falling back to ./entry.png when /output is absent).
"""
import math
import os
import struct
import zlib

S = 2            # supersample factor
W = H = 1024
CW, CH = W * S, H * S
buf = bytearray(CW * CH * 3)


def blend(x, y, color, alpha=1.0):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        if alpha >= 1.0:
            buf[i:i + 3] = bytes(color)
        else:
            for k in range(3):
                buf[i + k] = int(buf[i + k] * (1 - alpha) + color[k] * alpha)


def px(x, y):
    return int(x * S), int(y * S)


def fill_rect(x0, y0, x1, y1, color, alpha=1.0):
    ax, ay = px(x0, y0)
    bx, by = px(x1, y1)
    for y in range(max(0, ay), min(CH, by)):
        for x in range(max(0, ax), min(CW, bx)):
            blend(x, y, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    cr, sr = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + 2
    ax, ay = px(cx - ext, cy - ext)
    bx, by = px(cx + ext, cy + ext)
    for y in range(max(0, ay), min(CH, by)):
        fy = y / S - cy
        # solve span in x for rotated ellipse row
        # u=(dx*cr+fy*sr)/rx, v=(-dx*sr+fy*cr)/ry, u^2+v^2<=1
        A = (cr / rx) ** 2 + (sr / ry) ** 2
        B = 2 * fy * (cr * sr / rx ** 2 - sr * cr / ry ** 2)
        C = (fy * sr / rx) ** 2 + (fy * cr / ry) ** 2 - 1
        disc = B * B - 4 * A * C
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        x0 = int(((-B - sq) / (2 * A) + cx) * S)
        x1 = int(((-B + sq) / (2 * A) + cx) * S)
        x0 = max(0, x0); x1 = min(CW - 1, x1)
        if alpha >= 1.0:
            i0 = (y * CW + x0) * 3
            buf[i0:i0 + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
        else:
            for x in range(x0, x1 + 1):
                blend(x, y, color, alpha)


def ring(cx, cy, rx, ry, width, color, alpha=1.0, a0=0.0, a1=2 * math.pi):
    steps = max(64, int(max(rx, ry) * 4))
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a),
                width / 2, width / 2, color, alpha)


def polygon(points, color, alpha=1.0):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    ax, ay = px(min(xs), min(ys))
    bx, by = px(max(xs), max(ys))
    n = len(points)
    for y in range(max(0, ay), min(CH, by)):
        fy = y / S
        nodes = []
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= fy < y2) or (y2 <= fy < y1):
                nodes.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for j in range(0, len(nodes) - 1, 2):
            sx, _ = px(nodes[j], 0)
            ex, _ = px(nodes[j + 1], 0)
            for x in range(max(0, sx), min(CW, ex)):
                blend(x, y, color, alpha)


def line(x1, y1, x2, y2, width, color, alpha=1.0):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * S))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                width / 2, width / 2, color, alpha)


def curve(points, width, color, alpha=1.0):
    for i in range(len(points) - 1):
        line(points[i][0], points[i][1], points[i + 1][0],
             points[i + 1][1], width, color, alpha)


def bez(p0, p1, p2, p3, n=60):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


# palette
SPACE1 = (10, 14, 48)
SPACE2 = (38, 30, 96)
WALL = (196, 205, 224)
WALL_D = (140, 152, 184)
SUIT = (244, 246, 252)
SUIT_SH = (198, 208, 232)
ACCENT = (255, 122, 61)
TEAL = (38, 198, 196)
CORGI = (232, 150, 74)
CORGI_D = (196, 108, 44)
CREAM = (255, 240, 216)
PINK = (255, 158, 170)
INK = (42, 34, 52)
NOODLE = (255, 205, 96)
BROTH = (255, 166, 66)
EARTH = (64, 140, 240)
LAND = (86, 204, 140)


def background():
    for y in range(CH):
        t = y / CH
        c = tuple(int(SPACE1[k] * (1 - t) + SPACE2[k] * t) for k in range(3))
        row = bytes(c) * CW
        buf[y * CW * 3:(y + 1) * CW * 3] = row
    # stars (deterministic pseudo-random)
    seed = 1234567
    for _ in range(420):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % W
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % H
        r = 1 + (seed % 3)
        a = 0.35 + (seed % 60) / 100
        ellipse(x, y, r, r, (255, 255, 240), a)
    # nebula glows
    ellipse(180, 170, 260, 150, (110, 70, 200), 0.20)
    ellipse(880, 820, 300, 180, (40, 140, 220), 0.16)
    ellipse(850, 150, 200, 120, (255, 110, 170), 0.12)


CLIP = None


def window():
    # big round porthole behind the corgi, Earth inside
    cx, cy, r = 512, 470, 400
    ellipse(cx, cy, r + 34, r + 34, WALL_D)
    ellipse(cx, cy, r + 20, r + 20, WALL)
    # space inside
    ellipse(cx, cy, r, r, (16, 22, 70))
    seed = 987654
    for _ in range(160):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        a = (seed % 628) / 100
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        d = (seed % 380)
        ellipse(cx + d * math.cos(a), cy + d * math.sin(a), 2, 2,
                (255, 255, 235), 0.8)
    # Earth, lower-left of the window
    ex, ey, er = 330, 700, 300
    # clip to window by drawing Earth then re-masking outside with wall ring
    ellipse(ex, ey, er, er, EARTH)
    ellipse(ex - 90, ey - 120, 120, 70, LAND, 0.95, rot=-0.5)
    ellipse(ex + 60, ey - 40, 90, 55, LAND, 0.95, rot=0.4)
    ellipse(ex - 20, ey + 90, 130, 65, LAND, 0.9, rot=0.2)
    ellipse(ex + 150, ey + 120, 70, 45, LAND, 0.9, rot=-0.3)
    for (x, y, rx, ry) in [(250, 560, 110, 26), (420, 640, 130, 30),
                           (300, 760, 150, 34), (500, 540, 80, 20)]:
        ellipse(x, y, rx, ry, (255, 255, 255), 0.75)
    ellipse(ex, ey, er, er, (120, 200, 255), 0.18)
    # re-mask: paint wall colour outside window circle but inside frame,
    # then redraw inner space edge cleanly
    for y in range(CH):
        fy = y / S
        dy = fy - cy
        if abs(dy) > r + 20:
            continue
        half = math.sqrt(max(0.0, (r + 20) ** 2 - dy * dy))
        inner = math.sqrt(max(0.0, r * r - dy * dy)) if abs(dy) <= r else 0
        for x in range(CW):
            fx = x / S
            d = abs(fx - cx)
            if inner < d <= half:
                blend(x, y, WALL)
    ring(cx, cy, r + 8, r + 8, 10, (235, 240, 252))
    ring(cx, cy, r - 4, r - 4, 6, (90, 110, 170), 0.8)
    # rivets
    for i in range(12):
        a = i * math.pi / 6
        ellipse(cx + (r + 24) * math.cos(a), cy + (r + 24) * math.sin(a),
                7, 7, (110, 124, 160))
        ellipse(cx + (r + 22) * math.cos(a), cy + (r + 22) * math.sin(a),
                3, 3, (230, 238, 252))
    # glass shine
    ellipse(330, 250, 190, 60, (255, 255, 255), 0.10, rot=-0.6)
    # repaint anything that spilled outside the porthole frame
    for y in range(CH):
        fy = y / S
        t = fy / H
        c = tuple(int(SPACE1[k] * (1 - t) + SPACE2[k] * t) for k in range(3))
        dy = fy - cy
        if abs(dy) >= r + 34:
            buf[y * CW * 3:(y + 1) * CW * 3] = bytes(c) * CW
            continue
        half = int(math.sqrt((r + 34) ** 2 - dy * dy) * S)
        cxp = int(cx * S)
        left = max(0, cxp - half)
        right = min(CW, cxp + half)
        if left > 0:
            buf[y * CW * 3:y * CW * 3 + left * 3] = bytes(c) * left
        if right < CW:
            i = (y * CW + right) * 3
            buf[i:(y + 1) * CW * 3] = bytes(c) * (CW - right)
    # restore a few stars outside the frame
    seed = 555111
    for _ in range(260):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % W
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % H
        if math.hypot(x - cx, y - cy) > r + 44:
            ellipse(x, y, 2, 2, (255, 255, 240), 0.75)


def corgi():
    # floating body, tilted playfully
    # tail stub
    ellipse(700, 800, 46, 34, CREAM, rot=0.6)
    ellipse(688, 788, 40, 30, CORGI, rot=0.6)
    # legs in suit boots, kicked out
    ellipse(430, 880, 90, 46, SUIT, rot=0.5)
    ellipse(640, 895, 92, 46, SUIT, rot=-0.45)
    ellipse(378, 918, 52, 34, ACCENT, rot=0.5)
    ellipse(700, 925, 52, 34, ACCENT, rot=-0.45)
    # body suit
    ellipse(535, 745, 185, 165, SUIT_SH)
    ellipse(530, 735, 180, 160, SUIT)
    ellipse(530, 780, 120, 105, (255, 255, 255))
    # chest control panel
    fill_rect(478, 688, 582, 758, (52, 62, 96))
    fill_rect(486, 696, 574, 750, (74, 88, 130))
    ellipse(508, 716, 13, 13, (255, 92, 92))
    ellipse(545, 716, 13, 13, TEAL)
    ellipse(508, 740, 10, 10, (255, 210, 80))
    fill_rect(530, 733, 566, 746, (160, 230, 255))
    # mission patch: tiny planet
    ellipse(640, 690, 34, 34, (255, 210, 80))
    ellipse(640, 690, 27, 27, (64, 140, 240))
    ellipse(632, 682, 12, 8, LAND)
    ring(640, 690, 38, 13, 6, ACCENT)
    # belt + stripes
    ring(530, 735, 178, 158, 12, ACCENT, a0=0.25, a1=math.pi - 0.25)
    # left arm reaching for the cup
    curve(bez((390, 720), (300, 700), (250, 640), (238, 580)), 74, SUIT_SH)
    curve(bez((390, 715), (305, 695), (258, 638), (246, 582)), 66, SUIT)
    # right arm up holding chopsticks
    curve(bez((670, 710), (775, 640), (818, 545), (828, 452)), 74, SUIT_SH)
    curve(bez((668, 705), (768, 635), (810, 542), (820, 456)), 66, SUIT)
    # paws (gloves)
    ellipse(240, 572, 42, 38, ACCENT)
    ellipse(240, 566, 34, 30, (255, 150, 92))
    ellipse(826, 444, 42, 38, ACCENT)
    ellipse(826, 438, 34, 30, (255, 150, 92))
    # head
    ellipse(520, 470, 168, 150, CORGI_D)
    ellipse(515, 462, 164, 146, CORGI)
    # ears poking up inside helmet
    polygon([(392, 392), (360, 268), (468, 330)], CORGI_D)
    polygon([(398, 378), (378, 292), (452, 336)], CORGI)
    polygon([(402, 362), (392, 306), (436, 338)], PINK)
    polygon([(628, 330), (706, 252), (668, 392)], CORGI_D)
    polygon([(632, 336), (690, 278), (656, 378)], CORGI)
    polygon([(640, 340), (676, 298), (652, 364)], PINK)
    # cream face blaze + muzzle
    ellipse(518, 520, 108, 92, CREAM)
    ellipse(518, 430, 46, 78, CREAM, 0.95)
    ellipse(420, 520, 44, 30, PINK, 0.55)
    ellipse(616, 520, 44, 30, PINK, 0.55)
    # happy closed eyes (arcs)
    ring(452, 478, 30, 24, 11, INK, a0=math.pi * 1.08, a1=math.pi * 1.92)
    ring(584, 478, 30, 24, 11, INK, a0=math.pi * 1.08, a1=math.pi * 1.92)
    # brows raised in noodle bliss
    ring(452, 446, 32, 20, 8, CORGI_D, a0=math.pi * 1.15, a1=math.pi * 1.85)
    ring(584, 446, 32, 20, 8, CORGI_D, a0=math.pi * 1.15, a1=math.pi * 1.85)
    # nose
    ellipse(518, 528, 30, 21, INK)
    ellipse(508, 520, 10, 6, (255, 255, 255), 0.85)
    # open slurping mouth
    ellipse(518, 578, 34, 30, (120, 44, 52))
    ellipse(518, 592, 24, 15, (255, 130, 150))
    ring(518, 566, 40, 34, 8, INK, a0=0.15, a1=math.pi - 0.15)
    # helmet bubble over head
    ring(518, 448, 212, 198, 14, (210, 232, 255), 0.9)
    ellipse(518, 448, 212, 198, (190, 225, 255), 0.10)
    ellipse(392, 330, 95, 42, (255, 255, 255), 0.35, rot=-0.7)
    ellipse(650, 560, 60, 26, (255, 255, 255), 0.18, rot=-0.7)
    # helmet base ring
    ring(518, 618, 150, 42, 20, WALL_D)
    ring(518, 612, 150, 42, 12, WALL)


def ramen():
    # floating cup at left paw
    cx, cy = 215, 470
    # cup body (trapezoid)
    polygon([(cx - 88, cy - 60), (cx + 88, cy - 60),
             (cx + 64, cy + 92), (cx - 64, cy + 92)], (255, 92, 92))
    polygon([(cx - 88, cy - 60), (cx - 20, cy - 60),
             (cx - 30, cy + 92), (cx - 64, cy + 92)], (255, 120, 110))
    fill_rect(cx - 76, cy + 6, cx + 76, cy + 30, (255, 255, 255), 0.9)
    # label swirl
    ring(cx, cy + 58, 26, 26, 8, (255, 255, 255), a0=0, a1=math.pi * 1.6)
    ellipse(cx, cy + 58, 8, 8, (255, 255, 255))
    # broth surface
    ellipse(cx, cy - 60, 88, 26, BROTH)
    ellipse(cx, cy - 63, 78, 20, (255, 190, 92))
    # toppings: egg, narutomaki, greens
    ellipse(cx - 42, cy - 66, 24, 13, (255, 250, 235))
    ellipse(cx - 42, cy - 66, 11, 7, (255, 176, 40))
    ellipse(cx + 44, cy - 62, 20, 11, (255, 250, 245))
    ring(cx + 44, cy - 62, 10, 6, 5, PINK)
    for (x, y) in [(cx + 2, cy - 74), (cx + 18, cy - 66), (cx - 8, cy - 62)]:
        ellipse(x, y, 9, 5, (70, 190, 110))
    # noodle mound in cup
    for i in range(5):
        ring(cx - 40 + i * 20, cy - 72 - (i % 2) * 8, 17, 10, 7, NOODLE,
             a0=math.pi, a1=2 * math.pi)
    # chopsticks from right paw to cup, lifting noodles
    line(830, 432, 302, 388, 11, (146, 92, 48))
    line(812, 462, 294, 420, 11, (170, 110, 58))
    ellipse(830, 432, 9, 9, (120, 72, 36))
    # lifted noodle bundle: wavy strands from chopsticks to mouth
    for k in range(7):
        off = (k - 3) * 13
        pts = []
        for i in range(41):
            t = i / 40
            x = 305 + (505 - 305) * t + off * (1 - t * 0.7)
            y = 405 + (565 - 405) * t + math.sin(t * 9 + k) * 16 * (1 - t)
            pts.append((x, y))
        curve(pts, 8, NOODLE)
        curve([(x, y - 2) for x, y in pts], 3, (255, 232, 160))
    # dangling strands from chopsticks back to cup
    for k in range(5):
        off = (k - 2) * 16
        pts = []
        for i in range(31):
            t = i / 30
            x = 300 + off - 60 * t
            y = 400 + 55 * t + math.sin(t * 7 + k * 2) * 10
            pts.append((x, y))
        curve(pts, 7, NOODLE)
    # escaping droplets + a runaway egg in zero gravity
    for (x, y, r) in [(350, 330, 12), (420, 300, 9), (610, 330, 11),
                      (700, 420, 8), (300, 560, 9), (760, 640, 10)]:
        ellipse(x, y, r, r * 1.25, BROTH, 0.9)
        ellipse(x - r * 0.3, y - r * 0.4, r * 0.35, r * 0.35,
                (255, 255, 255), 0.9)
    ellipse(858, 300, 34, 26, (255, 250, 235), rot=0.5)
    ellipse(858, 300, 16, 12, (255, 176, 40), rot=0.5)
    # steam hearts
    for (x, y, s) in [(180, 330, 16), (250, 300, 12)]:
        ellipse(x - s * 0.5, y, s * 0.62, s * 0.62, PINK, 0.9)
        ellipse(x + s * 0.5, y, s * 0.62, s * 0.62, PINK, 0.9)
        polygon([(x - s, y + s * 0.2), (x + s, y + s * 0.2),
                 (x, y + s * 1.5)], PINK, 0.9)


def foreground():
    # floating snack packets + stars sparkles
    polygon([(120, 800), (205, 770), (225, 845), (140, 878)], TEAL)
    polygon([(120, 800), (205, 770), (212, 800), (128, 830)],
            (120, 230, 226))
    ellipse(168, 822, 20, 14, (255, 255, 255), 0.9, rot=-0.35)
    polygon([(838, 760), (918, 792), (898, 868), (818, 838)], (255, 210, 80))
    ellipse(868, 815, 20, 14, ACCENT, 0.9, rot=0.4)
    for (x, y, s) in [(140, 180, 18), (900, 200, 22), (880, 520, 15),
                      (110, 620, 14), (760, 120, 13)]:
        polygon([(x, y - s), (x + s * 0.28, y - s * 0.28), (x + s, y),
                 (x + s * 0.28, y + s * 0.28), (x, y + s),
                 (x - s * 0.28, y + s * 0.28), (x - s, y),
                 (x - s * 0.28, y - s * 0.28)], (255, 240, 170), 0.95)
    # vignette
    for i in range(26):
        ring(512, 512, 720 - i * 4, 720 - i * 4, 5, (4, 6, 24), 0.05)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            acc = [0, 0, 0]
            for dy in range(S):
                base = ((y * S + dy) * CW + x * S) * 3
                for dx in range(S):
                    i = base + dx * 3
                    acc[0] += buf[i]
                    acc[1] += buf[i + 1]
                    acc[2] += buf[i + 2]
            o = (y * W + x) * 3
            n = S * S
            out[o] = acc[0] // n
            out[o + 1] = acc[1] // n
            out[o + 2] = acc[2] // n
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
    window()
    corgi()
    ramen()
    foreground()
    rgb = downsample()
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    size = write_png(out, rgb)
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
