"""One image: rain starts the second the laundry goes out.

Pure-stdlib deterministic renderer. Draws at 2x and box-downsamples to a
1024x1024 PNG at /output/entry.png. No text, no faces: the owner is seen
from behind, arms raised, under a storm cloud that sits only over the
laundry while the sun still shines on the other half of the yard.
"""

import math
import os
import struct
import sys
import zlib

S = 2            # supersample factor
W = H = 1024
SW, SH = W * S, H * S
buf = bytearray(SW * SH * 3)


def px(x, y, c):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        buf[i:i + 3] = bytes(c)


def span(y, x0, x1, c):
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, c):
    for y in range(int(y0 * S), int(y1 * S) + 1):
        span(y, int(x0 * S), int(x1 * S), c)


def ellipse(cx, cy, rx, ry, c):
    for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
        t = (yy / S - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, int((cx - dx) * S), int((cx + dx) * S), c)


def poly(points, c):
    ys = [p[1] for p in points]
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        y = yy / S
        nodes = []
        n = len(points)
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(yy, int(nodes[i] * S), int(nodes[i + 1] * S), c)


def line(x1, y1, x2, y2, w, c):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * S))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, w / 2, c)


def outline_poly(points, w, c):
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        line(x1, y1, x2, y2, w, c)


# Palette: sunny half vs storm half, laundry colours that pop on both.
SKY = (126, 214, 255)
SKY_DARK = (58, 74, 110)
SUN = (255, 201, 40)
CLOUD = (43, 54, 84)
CLOUD_LT = (74, 90, 128)
GRASS = (92, 184, 92)
GRASS_DK = (52, 128, 74)
INK = (30, 34, 52)
WHITE = (255, 252, 245)
WET = (70, 110, 170)
DROP = (170, 225, 255)
SKIN = (198, 138, 96)
HAIR = (46, 32, 26)


def shirt(x, y, w, h, c, stripe=None):
    """A shirt on the line: body, sleeves, collar notch."""
    pts = [(x + w * 0.30, y), (x + w * 0.70, y),
           (x + w * 0.98, y + h * 0.30), (x + w * 0.80, y + h * 0.44),
           (x + w * 0.82, y + h), (x + w * 0.18, y + h),
           (x + w * 0.20, y + h * 0.44), (x + w * 0.02, y + h * 0.30)]
    poly(pts, c)
    outline_poly(pts, 7, INK)
    # collar
    for i in range(13):
        a = math.pi * i / 12
        ellipse(x + w / 2 + w * 0.17 * math.cos(a),
                y + 4 + h * 0.055 * math.sin(a), 5, 5, INK)
    if stripe:
        rect(x + w * 0.18, y + h * 0.62, x + w * 0.82, y + h * 0.74, stripe)
        rect(x + w * 0.18, y + h * 0.80, x + w * 0.82, y + h * 0.88, stripe)


def towel(x, y, w, h, c, stripe):
    pts = [(x, y), (x + w, y), (x + w - 14, y + h), (x + 18, y + h + 12)]
    poly(pts, c)
    outline_poly(pts, 7, INK)
    for i, t in enumerate((0.30, 0.52, 0.74)):
        yy = y + h * t
        line(x + 8, yy, x + w - 10, yy - 6, 16 if i == 1 else 10, stripe)


def pin(x, y, c=(255, 170, 30)):
    rect(x - 9, y - 26, x + 9, y + 22, c)
    outline_poly([(x - 9, y - 26), (x + 9, y - 26), (x + 9, y + 22),
                  (x - 9, y + 22)], 4, INK)


def drop(cx, cy, r):
    """One fat first raindrop: teardrop with a white glint."""
    poly([(cx, cy - r * 2.1), (cx - r * 0.95, cy + r * 0.35),
          (cx + r * 0.95, cy + r * 0.35)], DROP)
    ellipse(cx, cy + r * 0.35, r, r * 0.92, DROP)
    ellipse(cx - r * 0.34, cy + r * 0.30, r * 0.30, r * 0.42, WHITE)
    outline_poly([(cx, cy - r * 2.1), (cx - r * 0.95, cy + r * 0.35)], 5, INK)
    outline_poly([(cx, cy - r * 2.1), (cx + r * 0.95, cy + r * 0.35)], 5, INK)


def splash(cx, cy, r):
    """Splash crown where a drop has just landed."""
    for a in (-70, -40, -12, 18, 48, 78):
        rad = math.radians(a - 90)
        line(cx, cy, cx + r * math.cos(rad), cy + r * math.sin(rad), 9, DROP)
        ellipse(cx + r * 1.12 * math.cos(rad), cy + r * 1.12 * math.sin(rad),
                11, 11, DROP)
    ellipse(cx, cy, r * 0.55, r * 0.20, DROP)


def draw():
    # Split sky: sun on the left, storm only over the laundry on the right.
    rect(0, 0, W, H, SKY)
    poly([(560, 0), (W, 0), (W, 860), (430, 860)], SKY_DARK)
    # Sun, top-left, still shining.
    for a in range(0, 360, 30):
        rad = math.radians(a)
        line(150 + 92 * math.cos(rad), 140 + 92 * math.sin(rad),
             150 + 138 * math.cos(rad), 140 + 138 * math.sin(rad), 17, SUN)
    ellipse(150, 140, 88, 88, SUN)
    ellipse(150, 140, 88, 88, SUN)
    outline_poly([(150 + 88 * math.cos(math.radians(a)),
                   140 + 88 * math.sin(math.radians(a)))
                  for a in range(0, 360, 12)], 7, (232, 150, 20))
    # Small fair-weather cloud on the sunny side.
    for cx, cy, r in ((330, 120, 52), (390, 105, 66), (455, 125, 48)):
        ellipse(cx, cy, r, r * 0.62, WHITE)
    rect(300, 112, 490, 152, WHITE)
    # The storm cloud: huge, dark, parked exactly over the line's right half.
    for cx, cy, r in ((600, 150, 120), (730, 105, 150), (880, 130, 145),
                      (990, 175, 110), (660, 205, 105), (830, 205, 120)):
        ellipse(cx, cy, r, r * 0.66, CLOUD)
    rect(520, 120, W, 245, CLOUD)
    for cx, cy, r in ((655, 95, 62), (905, 82, 48), (790, 150, 55)):
        ellipse(cx, cy, r, r * 0.42, CLOUD_LT)
    # Ground: dry grass left, dark wet grass right.
    rect(0, 845, W, H, GRASS)
    poly([(445, 845), (W, 845), (W, H), (390, H)], GRASS_DK)
    line(0, 845, W, 845, 8, INK)
    # Puddle already forming under the laundry, with splash rings.
    ellipse(800, 955, 185, 42, (110, 170, 220))
    ellipse(800, 955, 185, 42, (110, 170, 220))
    for cx, cy, r in ((720, 950, 42), (845, 968, 55), (920, 945, 30)):
        outline_poly([(cx + r * math.cos(math.radians(a)),
                       cy + r * 0.30 * math.sin(math.radians(a)))
                      for a in range(0, 360, 15)], 6, WHITE)
    # Dry-side flowers.
    for cx, cy, c in ((90, 920, (255, 105, 160)), (180, 965, (255, 220, 80)),
                      (285, 925, (255, 105, 160)), (350, 975, (255, 140, 60))):
        line(cx, cy + 34, cx, cy + 6, 6, (40, 130, 60))
        for a in range(0, 360, 72):
            ellipse(cx + 15 * math.cos(math.radians(a)),
                    cy + 15 * math.sin(math.radians(a)), 13, 13, c)
        ellipse(cx, cy, 10, 10, SUN)

    # Clothesline poles and sagging line.
    for x in (64, 958):
        rect(x - 13, 285, x + 13, 860, (120, 82, 52))
        outline_poly([(x - 13, 285), (x + 13, 285), (x + 13, 860),
                      (x - 13, 860)], 6, INK)
        ellipse(x, 278, 24, 24, (150, 104, 64))
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((64 + (958 - 64) * t, 300 + 58 * math.sin(math.pi * t)))
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 7, INK)

    # Laundry, big and close: orange towel, teal shirt, the white shirt
    # taking the first hits, red shirt, one sock already drooping wet.
    towel(105, 322, 185, 300, (255, 138, 42), (255, 240, 210))
    pin(140, 322)
    pin(255, 330)
    shirt(305, 338, 215, 300, (0, 178, 190), stripe=(255, 240, 210))
    pin(345, 340)
    pin(480, 348)
    # Focal white shirt.
    shirt(525, 348, 245, 345, WHITE)
    pin(568, 350, (240, 70, 90))
    pin(728, 352, (240, 70, 90))
    # Giant wet spots: the evidence, readable at thumbnail size.
    for cx, cy, rx, ry in ((632, 498, 52, 64), (596, 466, 34, 42),
                           (680, 542, 38, 46), (578, 618, 30, 38),
                           (714, 610, 27, 34)):
        ellipse(cx, cy, rx, ry, (122, 162, 208))
    for cx, cy, rx, ry in ((634, 504, 30, 40), (682, 546, 21, 27)):
        ellipse(cx, cy, rx, ry, (82, 122, 178))
    for x, y0, y1 in ((612, 552, 652), (660, 578, 672), (700, 570, 640)):
        line(x, y0, x - 5, y1, 11, (122, 162, 208))
    splash(610, 430, 42)
    # Drip falling off the white shirt's hem.
    drop(648, 735, 17)
    shirt(782, 340, 175, 275, (232, 62, 80), stripe=(255, 220, 90))
    pin(815, 340)
    pin(925, 332)
    # One lone sock pinned between the shirts, already drooping wet.
    poly([(488, 362), (518, 362), (518, 428), (548, 452), (536, 484),
          (488, 464)], (150, 120, 220))
    outline_poly([(488, 362), (518, 362), (518, 428), (548, 452),
                  (536, 484), (488, 464)], 6, INK)
    pin(503, 362, (240, 70, 90))

    # First fat drops: only a handful, all on the laundry side.
    drop(585, 300, 21)
    drop(700, 272, 25)
    drop(825, 305, 20)
    drop(915, 268, 23)
    drop(648, 345, 15)
    # A few thin streaks behind them, still sparse: it has just started.
    for x, y in ((545, 270), (640, 255), (765, 285), (870, 250), (960, 300)):
        line(x, y, x - 14, y + 62, 7, DROP)

    # Owner from behind, foreground right: back of head, purple hoodie,
    # both arms thrown up at the sky. No face is visible.
    # Arms first (behind torso edges), sleeves then hands.
    line(700, 800, 585, 625, 62, (122, 74, 190))
    line(845, 800, 955, 620, 62, (122, 74, 190))
    ellipse(578, 612, 30, 34, SKIN)
    ellipse(962, 607, 30, 34, SKIN)
    for hx, hy, sgn in ((578, 612, -1), (962, 607, 1)):
        for da in (-38, -14, 10, 34):
            rad = math.radians(-90 + da)
            line(hx, hy - 18, hx + 42 * math.cos(rad),
                 hy - 18 + 42 * math.sin(rad), 13, SKIN)
    # Torso (hoodie back) and hood bump.
    poly([(655, 1024), (672, 790), (725, 735), (820, 735), (875, 790),
          (892, 1024)], (122, 74, 190))
    outline_poly([(655, 1024), (672, 790), (725, 735), (820, 735),
                  (875, 790), (892, 1024)], 8, INK)
    ellipse(772, 765, 82, 52, (98, 56, 160))
    outline_poly([(772 + 82 * math.cos(math.radians(a)),
                   765 + 52 * math.sin(math.radians(a)))
                  for a in range(0, 360, 12)], 6, INK)
    # Back of the head: hair only.
    ellipse(772, 668, 74, 82, HAIR)
    outline_poly([(772 + 74 * math.cos(math.radians(a)),
                   668 + 82 * math.sin(math.radians(a)))
                  for a in range(0, 360, 10)], 7, INK)
    for dx in (-42, -14, 16, 44):
        line(772 + dx, 605, 772 + dx * 1.15, 715, 7, (84, 60, 44))
    # The last clothespin, still clipped to the sleeve: just finished.
    pin(618, 690, (255, 210, 40))

    # Empty laundry basket tipped over at the owner's feet.
    poly([(360, 905), (585, 875), (560, 985), (395, 1000)], (245, 190, 70))
    outline_poly([(360, 905), (585, 875), (560, 985), (395, 1000)], 8, INK)
    ellipse(472, 890, 118, 30, (255, 220, 130))
    ellipse(472, 892, 92, 20, (214, 160, 74))
    outline_poly([(472 + 118 * math.cos(math.radians(a)),
                   890 + 30 * math.sin(math.radians(a)))
                  for a in range(0, 360, 12)], 7, INK)
    for t in (0.25, 0.5, 0.75):
        line(360 + 225 * t, 905 - 30 * t, 395 + 165 * t, 1000 - 15 * t,
             8, (196, 140, 40))
    line(372, 945, 572, 918, 8, (196, 140, 40))


def write_png(path):
    # Box-downsample 2x -> 1024x1024.
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        r0 = (2 * y) * SW * 3
        r1 = (2 * y + 1) * SW * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            raw.append((buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) // 4)
            raw.append((buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                        + buf[i1 + 4]) // 4)
            raw.append((buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                        + buf[i1 + 5]) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw()
    path = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    size = write_png(path)
    assert size <= 1048576, size


if __name__ == "__main__":
    main()
