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

# palette v2: deep space vs warm corgi/ramen (complementary contrast)
NAVY=(10,14,52); NAVY2=(24,28,92); PURPLE=(58,32,110); TEAL=(20,180,200)
EARTH=(38,120,220); EARTH2=(70,190,120); CREAM=(255,240,214); WHITE=(250,250,252)
FUR=(232,140,62); FUR_D=(196,98,40); FUR_L=(250,178,96); PINK=(250,160,170)
RED=(232,52,64); RED_D=(178,30,48); ORANGE=(255,122,40); GOLD=(255,196,64)
NOODLE=(255,214,110); NOODLE_D=(240,178,70); BROWN=(120,72,36); INK=(38,26,34)
SUIT_SH=(196,206,228); GREEN=(64,200,110); YOLK=(255,170,30)

def sparkle(cx,cy,r,color=GOLD):
    polygon([(cx,cy-r),(cx+r*0.22,cy-r*0.22),(cx+r,cy),(cx+r*0.22,cy+r*0.22),
             (cx,cy+r),(cx-r*0.22,cy+r*0.22),(cx-r,cy),(cx-r*0.22,cy-r*0.22)],color)

def heart(cx,cy,s,color=(255,110,150),alpha=1.0):
    ellipse(cx-s*0.42,cy-s*0.25,s*0.48,s*0.48,color,alpha)
    ellipse(cx+s*0.42,cy-s*0.25,s*0.48,s*0.48,color,alpha)
    polygon([(cx-s*0.85,cy),(cx+s*0.85,cy),(cx,cy+s*1.05)],color,alpha)

def background():
    for i in range(64):
        t=i/63
        c=tuple(int(NAVY[k]+(NAVY2[k]-NAVY[k])*t) for k in range(3))
        fill_rect(0,i*16,1024,(i+1)*16,c)
    # nebula glows
    ellipse(180,150,300,150,PURPLE,0.35,rot=-0.4)
    ellipse(880,120,260,130,(30,60,140),0.4,rot=0.3)
    ellipse(512,980,560,220,PURPLE,0.28)
    # stars deterministic
    seed=7
    for i in range(240):
        seed=(seed*1103515245+12345)%(2**31)
        x=seed%1024; seed=(seed*1103515245+12345)%(2**31); y=seed%1024
        r=1.2+(seed%3)
        ellipse(x,y,r,r,(255,255,240),0.55+ (seed%40)/100)
    for (x,y,r) in [(90,90,20),(930,210,24),(860,60,15),(120,330,14),(960,520,16),(60,620,13)]:
        sparkle(x,y,r)
    # big Earth lower right, glowing rim
    ellipse(860,900,360,360,(90,180,255),0.35)
    ellipse(860,900,330,330,EARTH)
    ellipse(760,800,150,90,EARTH2,rot=-0.5); ellipse(950,960,170,100,EARTH2,rot=0.4)
    ellipse(700,950,90,55,EARTH2,rot=0.3); ellipse(980,760,80,45,(120,220,150),rot=-0.3)
    ellipse(800,860,180,34,WHITE,0.75,rot=-0.25); ellipse(930,1020,200,36,WHITE,0.7,rot=0.2)
    ellipse(1010,900,240,330,(8,16,60),0.38)  # night side shade
    ring(860,900,330,330,7,(170,225,255),0.9,math.radians(95),math.radians(265))
    # spaceship window arch top
    ring(512,470,560,560,26,(150,165,200),1.0,math.radians(180),math.radians(360))
    ring(512,470,560,560,8,(225,235,250),1.0,math.radians(195),math.radians(345))
    for a in range(195,346,25):
        x=512+560*math.cos(math.radians(a)); y=470+560*math.sin(math.radians(a))
        ellipse(x,y,7,7,(90,105,140)); ellipse(x-2,y-2,2.5,2.5,WHITE)

def corgi():
    # suit body (behind head), chubby bean
    ellipse(520,880,300,240,WHITE)
    ellipse(640,900,210,210,SUIT_SH,0.55)          # shade right
    ellipse(430,830,190,170,WHITE,0.9)             # light left
    # legs/boots floating, kicked apart (zero-g joy)
    ellipse(300,1010,105,62,WHITE,rot=0.5); ellipse(255,1050,78,48,ORANGE,rot=0.5)
    ellipse(255,1036,78,20,(255,170,90),rot=0.5)
    ellipse(760,1000,105,62,WHITE,rot=-0.45); ellipse(815,1035,78,48,ORANGE,rot=-0.45)
    ellipse(815,1021,78,20,(255,170,90),rot=-0.45)
    # left arm waving up
    curve(bez((300,800),(170,760),(120,640),(150,520)),86,WHITE)
    curve(bez((300,800),(170,760),(120,640),(150,520)),86,SUIT_SH,0.0)
    ellipse(150,500,58,58,ORANGE); ellipse(132,482,20,14,(255,180,110))
    for dx in (-30,0,30): ellipse(150+dx,452,17,24,ORANGE)
    # tail wag right
    ellipse(815,830,62,40,CREAM,rot=-0.6); ellipse(845,812,34,24,FUR,rot=-0.6)
    # ears big pointed, tilted out
    polygon([(300,330),(215,95),(430,215)],FUR_D)
    polygon([(310,300),(255,150),(400,225)],PINK)
    polygon([(730,330),(825,95),(605,215)],FUR_D)
    polygon([(720,300),(785,150),(635,225)],PINK)
    # head huge
    ellipse(515,430,285,245,FUR)
    ellipse(660,455,190,215,FUR_D,0.45)            # shadow side
    ellipse(405,360,170,140,FUR_L,0.65)            # light
    # cream blaze + muzzle
    ellipse(515,385,78,150,CREAM)
    ellipse(515,545,175,118,CREAM)
    ellipse(615,565,110,92,(240,214,178),0.7)
    # cheeks blush
    ellipse(345,540,58,36,(255,140,150),0.75,rot=-0.2)
    ellipse(690,540,58,36,(255,140,150),0.75,rot=0.2)
    # eyes big shiny looking down-left at noodles
    for ex in (415,620):
        ellipse(ex,455,46,58,WHITE)
        ellipse(ex-8,468,34,44,(70,40,26))
        ellipse(ex-10,472,20,28,INK)
        ellipse(ex-20,448,13,13,WHITE); ellipse(ex+8,488,7,7,WHITE)
        curve(bez((ex-48,425),(ex-20,398),(ex+25,398),(ex+48,428)),13,INK)
    # brows raised happy
    curve(bez((368,378),(405,356),(448,356),(468,380)),12,FUR_D)
    curve(bez((572,380),(595,354),(642,356),(668,380)),12,FUR_D)
    # nose + slurp mouth O with tongue
    ellipse(515,525,42,30,INK); ellipse(500,514,14,9,(120,110,130))
    ellipse(515,612,52,44,(120,40,50))
    ellipse(515,632,36,24,(255,120,150))
    curve(bez((462,600),(490,578),(545,578),(568,600)),10,INK)
    # helmet bubble over head: rim + glass highlights
    ring(515,435,330,300,13,(190,225,255),0.95)
    ring(515,435,330,300,5,WHITE,0.9,math.radians(160),math.radians(300))
    ellipse(330,265,120,42,WHITE,0.28,rot=-0.55)
    ellipse(715,300,52,20,WHITE,0.22,rot=0.6)
    # collar ring
    ellipse(515,742,205,34,(170,185,215))
    ellipse(515,734,205,30,(225,235,250))
    ellipse(515,740,168,22,SUIT_SH)
    # chest panel + mission patch + stripes
    polygon([(445,800),(590,800),(590,905),(445,905)],(30,42,80))
    ellipse(480,835,17,17,RED); ellipse(530,835,17,17,TEAL); ellipse(480,875,13,13,GOLD)
    fill_rect(512,862,572,888,(140,220,255))
    ellipse(685,815,46,46,GOLD); ellipse(685,815,38,38,(30,60,140))
    sparkle(685,805,17,WHITE); ellipse(685,838,20,9,ORANGE)
    curve(bez((300,930),(450,985),(620,985),(745,920)),20,ORANGE)
    # right arm reaching to chopsticks (front)
    curve(bez((740,820),(860,760),(905,650),(880,545)),84,WHITE)
    ellipse(880,530,56,56,ORANGE); ellipse(862,512,19,13,(255,180,110))

def ramen():
    # chopsticks from right paw to noodle lift point, above face line
    line(895,505,430,640,13,BROWN); line(880,560,445,675,13,(150,96,48))
    ellipse(895,505,10,10,GOLD)
    # noodle strands: from cup up to sticks then arc into mouth
    for i,off in enumerate(range(-58,62,12)):
        c=NOODLE if i%2==0 else NOODLE_D
        curve(bez((300+off,760),(330+off,660),(400+off//2,640),(438,645)),11,c)
        curve(bez((438,652),(470+off//3,640),(492,622),(508,606)),11,c)
    # hanging loops for chaos
    for (x,y,r) in [(360,700,34),(405,725,26),(320,730,24)]:
        ring(x,y,r,r*1.25,7,NOODLE,1.0,0,math.pi)
    # steam curls
    for sx in (215,300,385):
        curve(bez((sx,720),(sx-28,665),(sx+30,620),(sx-5,565)),8,WHITE,0.35)
    # cup foreground bottom-left, big
    polygon([(120,770),(480,770),(445,1010),(160,1010)],RED)
    polygon([(380,770),(480,770),(445,1010),(385,1010)],RED_D,0.75)
    ellipse(300,770,182,52,(255,226,160))
    ellipse(300,766,160,42,(255,196,110))
    for (x,y) in [(210,758),(300,748),(390,760),(255,778),(350,780)]:
        ring(x,y,30,13,7,NOODLE_D)
    ellipse(205,762,34,20,WHITE); ellipse(205,762,15,10,YOLK)   # egg in cup
    for (x,y) in [(330,752),(365,768),(290,770)]: ellipse(x,y,11,7,GREEN)
    fill_rect(138,845,462,882,WHITE)
    # paw print logo on cup
    ellipse(300,945,34,27,WHITE)
    for dx,dy in [(-42,-28),(-15,-40),(15,-40),(42,-28)]:
        ellipse(300+dx,945+dy,13,17,WHITE)
    ellipse(185,800,26,60,WHITE,0.35,rot=0.15)  # cup highlight
    # left paw holding cup
    ellipse(150,905,52,62,ORANGE); ellipse(132,878,18,13,(255,180,110))
    for dy in (-34,0,34): ellipse(112,905+dy,20,16,ORANGE)

def foreground():
    # floating toppings orbit = zero-g chaos
    ellipse(120,250,52,40,WHITE,rot=-0.4); ellipse(120,250,24,19,YOLK,rot=-0.4)  # egg
    ellipse(905,330,46,46,WHITE); ring(905,330,24,24,11,(255,130,170))            # narutomaki
    ellipse(905,330,7,7,(255,130,170))
    curve(bez((845,150),(885,110),(935,130),(950,175)),30,(255,150,90))          # shrimp
    curve(bez((845,150),(885,110),(935,130),(950,175)),12,(255,205,160))
    polygon([(950,175),(995,150),(985,205)],(255,120,80))
    for (x,y) in [(180,430),(855,700),(95,540),(940,620)]:
        ellipse(x,y,17,11,GREEN,rot=0.5); ellipse(x,y,8,5,(180,255,190),rot=0.5)
    curve(bez((120,700),(90,655),(130,620),(165,640)),15,RED)                    # chili
    curve(bez((165,640),(180,625),(195,628),(200,612)),8,GREEN)
    # broth droplets + hearts + motion arcs
    for (x,y,r) in [(470,560,11),(560,545,8),(625,585,13),(395,590,8),(680,640,9)]:
        ellipse(x,y,r,r*1.3,GOLD); ellipse(x-r*0.3,y-r*0.4,r*0.35,r*0.35,WHITE)
    heart(215,150,26); heart(800,95,20,(255,150,180)); heart(105,800,18,(255,150,180),0.9)
    ring(515,470,395,350,6,(140,220,255),0.5,math.radians(200),math.radians(255))
    ring(515,470,425,378,5,GOLD,0.45,math.radians(285),math.radians(335))
    sparkle(720,180,18); sparkle(150,950,15); sparkle(955,450,14)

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

    corgi()
    ramen()
    foreground()
    rgb = downsample()
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    size = write_png(out, rgb)
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
