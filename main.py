#!/usr/bin/env python3
"""A tiny sleepy owl barista pours its first, hilariously crooked latte heart.

Pure-stdlib procedural renderer: analytic scanline shapes (ellipses,
polygons, capsule strokes) into an RGB buffer, PNG-encoded with
zlib/struct. No assets, no third-party code. A fixed-seed LCG supplies
feather speckle and paper grain, so every run is byte-identical.
"""
import math
import os
import struct
import zlib

SIZE = 1024


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Img:
    def __init__(self):
        self.buf = bytearray(SIZE * SIZE * 3)

    def row(self, y, x0, x1, col, alpha=255):
        if not 0 <= y < SIZE:
            return
        x0, x1 = max(0, int(x0)), min(SIZE - 1, int(x1))
        if x1 < x0:
            return
        i = (y * SIZE + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.buf[i:i + n * 3] = bytes(col) * n
        else:
            inv = 255 - alpha
            for j in range(i, i + n * 3, 3):
                self.buf[j] = (col[0] * alpha + self.buf[j] * inv) // 255
                self.buf[j + 1] = (col[1] * alpha + self.buf[j + 1] * inv) // 255
                self.buf[j + 2] = (col[2] * alpha + self.buf[j + 2] * inv) // 255

    def box(self, x0, y0, x1, y1, col, alpha=255):
        for y in range(int(y0), int(y1) + 1):
            self.row(y, x0, x1, col, alpha)

    def grad(self, y0, y1, top, bottom, x0=0, x1=SIZE - 1):
        for y in range(int(y0), int(y1) + 1):
            self.row(y, x0, x1, mix(top, bottom, (y - y0) / max(1, y1 - y0)))

    def ell(self, cx, cy, rx, ry, col, alpha=255):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) <= 1:
                dx = rx * math.sqrt(1 - t * t)
                self.row(y, cx - dx, cx + dx, col, alpha)

    def disc(self, cx, cy, r, col, alpha=255):
        self.ell(cx, cy, r, r, col, alpha)

    def rbox(self, x0, y0, x1, y1, r, col, alpha=255):
        self.box(x0 + r, y0, x1 - r, y1, col, alpha)
        self.box(x0, y0 + r, x1, y1 - r, col, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.disc(cx, cy, r, col, alpha)

    def poly(self, pts, col, alpha=255):
        lo = int(min(p[1] for p in pts)); hi = int(max(p[1] for p in pts))
        for y in range(lo, hi + 1):
            xs = []
            for i in range(len(pts)):
                ax, ay = pts[i]; bx, by = pts[(i + 1) % len(pts)]
                if ay != by and min(ay, by) <= y < max(ay, by):
                    xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.row(y, xs[i], xs[i + 1], col, alpha)

    def stroke(self, x0, y0, x1, y1, r, col, alpha=255):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / max(2.0, r * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            self.disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, col, alpha)

    def spline(self, pts, r, col, alpha=255):
        p = [pts[0]] + list(pts) + [pts[-1]]
        for i in range(len(p) - 3):
            for s in range(24):
                t = s / 24.0
                xy = []
                for k in (0, 1):
                    xy.append(0.5 * (2 * p[i + 1][k]
                                     + (-p[i][k] + p[i + 2][k]) * t
                                     + (2 * p[i][k] - 5 * p[i + 1][k]
                                        + 4 * p[i + 2][k] - p[i + 3][k]) * t * t
                                     + (-p[i][k] + 3 * p[i + 1][k]
                                        - 3 * p[i + 2][k] + p[i + 3][k]) * t ** 3))
                self.disc(xy[0], xy[1], r, col, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, r, col, alpha=255):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / max(2.0, r * 0.5)))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.disc(cx + rx * math.cos(a), cy + ry * math.sin(a), r, col, alpha)

    def blob(self, cx, cy, rx, ry, wobbles, phase, col, alpha=255):
        pts = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            k = 1.0 + sum(w * math.sin(n * a + phase + j)
                          for j, (n, w) in enumerate(wobbles))
            pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
        self.poly(pts, col, alpha)


class Dice:
    def __init__(self, seed):
        self.s = seed & 0x7FFFFFFF

    def f(self):
        self.s = (1103515245 * self.s + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF

    def span(self, lo, hi):
        return lo + (hi - lo) * self.f()


INK = (52, 40, 36)
CREAM = (252, 242, 220)
WHITE = (255, 253, 246)
BROWN, BROWN_D, BROWN_L = (150, 104, 72), (112, 74, 50), (188, 142, 102)
BELLY = (246, 230, 198)
MINT, MINT_D = (128, 196, 170), (92, 156, 134)
CORAL = (240, 122, 96)
COFFEE, COFFEE_D, FOAM = (150, 96, 58), (104, 62, 38), (252, 240, 216)
WOOD, WOOD_D = (160, 106, 70), (122, 78, 48)
TEAL_BG_T, TEAL_BG_B = (196, 228, 214), (150, 200, 186)

# tiny 5x7 glyphs for the floating sleepy Z's
Z_GLYPH = ("11111", "00010", "00100", "01000", "10000", "10000", "11111")


def draw_z(im, x, y, scale, col, alpha=255):
    # a sleepy Z as three rounded strokes with a soft halo, not pixel blocks
    w, h = 5 * scale, 7 * scale
    for r, c, a in ((scale * 0.62, WHITE, 130), (scale * 0.34, col, alpha)):
        im.stroke(x, y, x + w, y, r, c, a)
        im.stroke(x + w, y, x, y + h, r, c, a)
        im.stroke(x, y + h, x + w, y + h, r, c, a)


def scene(im):
    rng = Dice(20261217)
    # --- morning cafe backdrop -------------------------------------------
    im.grad(0, 780, TEAL_BG_T, TEAL_BG_B)
    for r, a in ((360, 24), (270, 32), (190, 42)):       # dawn glow
        im.disc(880, 130, r, (255, 242, 190), a)
    # arched window, right, with a sleepy sunrise
    im.rbox(712, 92, 968, 470, 90, WOOD_D)
    im.rbox(730, 110, 950, 452, 78, (250, 224, 170))
    im.grad(110, 452, (252, 232, 180), (246, 196, 150), 760, 920)
    im.disc(840, 330, 66, (250, 176, 92))
    im.ell(790, 210, 62, 22, WHITE, 210)
    im.ell(892, 262, 48, 18, WHITE, 190)
    im.box(832, 110, 848, 452, WOOD_D)
    im.box(730, 276, 950, 290, WOOD_D)
    # menu board, left: chalk cup doodle, no lettering to garble
    im.rbox(40, 96, 264, 356, 16, WOOD_D)
    im.rbox(56, 112, 248, 340, 12, (62, 84, 80))
    im.arc(138, 196, 40, 32, 0.15, math.pi - 0.15, 6, CREAM, 220)   # chalk mug
    im.stroke(98, 196, 178, 196, 6, CREAM, 220)
    im.arc(190, 206, 18, 22, -1.2, 1.2, 6, CREAM, 220)
    im.spline([(126, 156), (116, 132), (130, 112)], 5, CREAM, 200)
    im.spline([(156, 156), (146, 132), (160, 112)], 5, CREAM, 200)
    for i, wlen in enumerate((130, 96, 146, 80)):                   # chalk lines
        im.stroke(78, 262 + i * 24, 78 + wlen, 262 + i * 24, 5, CREAM, 150)
    im.disc(218, 148, 15, (250, 206, 110), 230)                     # chalk sun
    # hanging lamps
    for lx in (420, 596):
        im.stroke(lx, 0, lx, 96, 4, INK)
        im.poly([(lx - 52, 150), (lx + 52, 150), (lx + 26, 94), (lx - 26, 94)],
                (246, 176, 92))
        im.disc(lx, 158, 17, (255, 236, 170))
        im.disc(lx, 196, 66, (255, 240, 190), 46)
    # bunting
    im.spline([(330, 58), (512, 104), (700, 54)], 4, WOOD_D)
    for i, bx in enumerate((398, 466, 536, 606)):
        by = 82 - abs(i - 1.5) * 8
        im.poly([(bx - 23, by), (bx + 23, by - 4), (bx + 2, by + 44)],
                (CORAL, (244, 196, 92), MINT, (150, 180, 220))[i])
    # shelf of mugs, far left under the board
    im.box(48, 470, 300, 488, WOOD); im.box(48, 488, 300, 496, WOOD_D)
    for mx, mc in ((92, CORAL), (156, (244, 196, 92)), (220, MINT), (272, (150, 180, 220))):
        im.rbox(mx - 22, 424, mx + 22, 470, 8, mc)
        im.arc(mx + 28, 446, 12, 14, -1.2, 1.2, 6, mc)

    im.box(0, 0, SIZE - 1, 756, (224, 240, 228), 52)     # soften the backdrop
    # --- counter ----------------------------------------------------------
    im.grad(756, 824, (206, 152, 104), (180, 122, 78))
    im.box(0, 756, SIZE - 1, 766, (228, 180, 128))
    for gx in range(30, SIZE, 150):
        im.spline([(gx, 786), (gx + 70, 798), (gx + 138, 788)], 3, WOOD_D, 90)
    im.grad(824, SIZE - 1, (142, 96, 66), (112, 72, 50))
    for px in range(64, SIZE, 170):                      # counter front panels
        im.rbox(px, 852, px + 118, 986, 14, (128, 84, 58))
        im.rbox(px + 10, 862, px + 108, 976, 10, (150, 102, 72))

    # croissant on a plate, left foreground
    im.ell(168, 742, 118, 26, INK, 55)
    im.ell(168, 730, 116, 28, WHITE)
    im.ell(168, 728, 92, 20, (238, 232, 218))
    for cx, cy, cr in ((104, 716, 30), (140, 700, 38), (182, 696, 40),
                       (224, 706, 34), (248, 720, 24)):
        im.disc(cx, cy, cr, (216, 150, 78))
        im.disc(cx - 6, cy - 8, cr * 0.55, (236, 182, 104))
    for sx in (128, 168, 208):
        im.arc(sx, 706, 16, 22, 0.4, 2.6, 5, (176, 112, 54), 170)
    # sugar cubes + spoon near the mug
    for sx, sy in ((560, 764), (596, 776), (578, 744)):
        im.rbox(sx, sy, sx + 30, sy + 26, 6, WHITE)
        im.rbox(sx, sy, sx + 30, sy + 9, 5, (238, 234, 224))
    im.stroke(508, 792, 596, 768, 7, (180, 184, 190))
    im.ell(502, 794, 20, 12, (196, 200, 206))

    # --- the owl ----------------------------------------------------------
    im.ell(392, 768, 210, 34, INK, 60)                   # contact shadow
    # feet peeking under the apron, one turned out sleepily
    im.ell(318, 762, 42, 15, (240, 170, 84))
    im.ell(470, 762, 42, 15, (240, 170, 84))
    for fx in (300, 322, 452, 476):
        im.stroke(fx, 756, fx - 4, 770, 6, (214, 142, 64))
    # tail feathers flicking out left
    for k, ang in enumerate((-0.5, -0.15, 0.25)):
        tx, ty = 196 + 30 * math.sin(ang), 668 + 46 * k
        im.poly([(252, 640 + 30 * k), (tx, ty), (258, 700 + 24 * k)], BROWN_D)
    # body: one round sleepy pear
    im.ell(392, 540, 196, 238, BROWN_D)
    im.ell(392, 528, 196, 238, BROWN)
    im.ell(320, 380, 84, 110, BROWN_L, 130)
    # ear tufts, ruffled: three spikes each side, one flopped over
    for sgn, flop in ((-1, 0), (1, 1)):
        bx = 392 + sgn * 128
        for k in range(3):
            tip_x = bx + sgn * (44 - k * 16) + (26 if flop and k == 2 else 0)
            tip_y = 252 + k * 34 + (44 if flop and k == 2 else 0)
            im.poly([(bx - sgn * 34, 330 + k * 26), (tip_x, tip_y),
                     (bx + sgn * 40, 356 + k * 26)], BROWN_D if k % 2 else BROWN)
    # belly with scalloped feather rows
    im.ell(392, 612, 128, 150, BELLY)
    for r_i in range(5):
        for c_i in range(4):
            sx = 316 + c_i * 52 + (26 if r_i % 2 else 0)
            sy = 540 + r_i * 44
            if (sx - 392) ** 2 / 128 ** 2 + (sy - 612) ** 2 / 150 ** 2 < 0.82:
                im.arc(sx, sy, 24, 17, 0.25, math.pi - 0.25, 5, (222, 196, 158))
    # apron over the belly: bib, straps, pocket with a coffee bean
    im.poly([(316, 512), (468, 512), (492, 748), (292, 748)], MINT)
    im.poly([(316, 512), (468, 512), (476, 566), (308, 566)], MINT_D)
    im.stroke(336, 512, 356, 446, 13, MINT)
    im.stroke(448, 512, 428, 446, 13, MINT)
    im.rbox(348, 648, 436, 722, 12, MINT_D)
    im.ell(392, 685, 17, 23, (122, 78, 48))
    im.spline([(392, 664), (382, 685), (392, 706)], 4, (84, 52, 32))
    for sx in (322, 462):                                # apron stitching
        for sy in range(584, 736, 26):
            im.stroke(sx, sy, sx + (6 if sx < 392 else -6), sy + 12, 3, CREAM, 200)
    # left wing resting on the counter, droopy
    im.blob(226, 606, 62, 128, [(2, 0.10), (3, 0.06)], 0.8, BROWN_D)
    im.blob(232, 600, 54, 118, [(2, 0.10), (3, 0.06)], 0.8, BROWN)
    for k in range(4):                                   # wing feather lines
        im.arc(232, 560 + k * 44, 34, 26, 0.5, 2.4, 5, BROWN_D, 160)
    # face: heart-shaped facial discs
    im.ell(326, 402, 86, 92, BELLY)
    im.ell(458, 402, 86, 92, BELLY)
    im.ell(392, 452, 78, 66, BELLY)
    im.arc(326, 402, 86, 92, 0, 6.29, 6, BROWN_L, 120)
    im.arc(458, 402, 86, 92, 0, 6.29, 6, BROWN_L, 120)
    # right eye (viewer right): wide, concentrating on the pour
    im.disc(458, 404, 40, WHITE)
    im.disc(466, 412, 25, INK)
    im.disc(458, 400, 9, WHITE)
    im.disc(476, 422, 5, WHITE, 230)
    im.arc(458, 398, 42, 42, math.pi * 1.05, math.pi * 1.95, 8, INK)
    # left eye: half-shut -- heavy lid over the top, sleepy crescent below
    im.disc(326, 404, 40, WHITE)
    im.disc(336, 426, 14, INK)
    im.disc(331, 420, 5, WHITE)
    im.ell(326, 380, 46, 34, BROWN_L)                    # drooping lid
    im.ell(326, 374, 46, 28, BROWN)
    im.arc(326, 402, 42, 32, math.pi * 0.12, math.pi * 0.88, 7, INK)  # lid edge
    # raised brow over the awake eye, flat brow over the sleepy one
    im.spline([(420, 348), (458, 334), (498, 348)], 8, BROWN_D)
    im.spline([(286, 356), (326, 350), (366, 358)], 8, BROWN_D)
    # tiny beak, slightly open in concentration, tongue tip out
    im.poly([(368, 448), (416, 448), (392, 482)], (246, 176, 84))
    im.poly([(376, 450), (408, 450), (392, 472)], (222, 142, 62))
    im.ell(404, 478, 11, 7, (244, 150, 150))
    # blush + ruffled cheek feathers
    im.ell(272, 466, 28, 16, (250, 158, 140), 190)
    im.ell(512, 466, 28, 16, (250, 158, 140), 190)
    for k, fx in enumerate((348, 392, 436)):             # stray head feathers
        im.spline([(fx, 302), (fx - 8 + k * 8, 280), (fx - 12 + k * 12, 266)],
                  9, BROWN)
    # feather speckle texture over the body
    for _ in range(300):
        a, rr = rng.span(0, 6.283), math.sqrt(rng.f())
        fx, fy = 392 + 188 * rr * math.cos(a), 528 + 230 * rr * math.sin(a)
        if fy > 500 and abs(fx - 392) < 120:
            continue                                     # keep the apron clean
        if fy < 530 and abs(fx - 392) < 158:
            continue                                     # keep the face clean
        im.disc(fx, fy, rng.span(1.5, 4), BROWN_D if rng.f() < 0.6 else BROWN_L, 130)
    # a few ruffled feather tufts sticking out at the cheeks (just woke up)
    for sgn in (-1, 1):
        for k in range(3):
            bx = 392 + sgn * 176
            by = 470 + k * 46
            im.poly([(bx, by), (bx + sgn * 26, by + 12), (bx - sgn * 4, by + 30)],
                    BROWN)
    # floating Z's drifting up from the sleepy side of the head
    draw_z(im, 288, 276, 5, (70, 116, 128), 200)
    draw_z(im, 280, 206, 7, (70, 116, 128), 175)
    draw_z(im, 296, 122, 9, (70, 116, 128), 145)

    # --- the mug (foreground, big) with the crooked heart -----------------
    im.ell(748, 800, 196, 30, INK, 60)
    im.ell(748, 786, 190, 30, WHITE)                     # saucer
    im.ell(748, 782, 150, 21, (238, 232, 218))
    # mug body: coral, tapered, with a cream band
    im.poly([(586, 612), (910, 612), (876, 788), (620, 788)], CORAL)
    im.poly([(586, 612), (910, 612), (902, 668), (594, 668)], (250, 150, 126))
    im.poly([(602, 700), (894, 700), (888, 736), (608, 736)], CREAM)
    im.ell(748, 788, 128, 16, (214, 96, 78))
    im.arc(918, 692, 52, 66, -1.25, 1.25, 26, CORAL)     # handle
    im.arc(918, 692, 52, 66, -1.25, 1.25, 12, (250, 150, 126))
    # coffee surface
    im.ell(748, 612, 162, 46, (255, 240, 222))
    im.ell(748, 612, 148, 40, COFFEE)
    im.ell(700, 600, 74, 20, (176, 122, 80), 160)
    # THE crooked heart: one fat lobe, one shrivelled lobe, tip dragged
    # sideways with a drip tail -- drawn as a warped parametric heart.
    heart = []
    for i in range(90):
        t = 2 * math.pi * i / 90
        hx = 16 * math.sin(t) ** 3
        hy = (13 * math.cos(t) - 5 * math.cos(2 * t)
              - 2 * math.cos(3 * t) - math.cos(4 * t))
        warp = 1.0 + 0.42 * max(0.0, -hx) / 16.0        # fatten the left lobe
        squish = 1.0 - 0.40 * max(0.0, hx) / 16.0       # shrivel the right
        px = 732 + hx * 5.7 * warp * squish + (32 if hy < -6 else 0) * (-hy - 6) / 11
        py = 606 - hy * 3.55 + (13 if hx > 4 else 0)     # right side sags
        heart.append((px, py))
    im.poly(heart, FOAM)
    for i in range(len(heart)):                          # coffee edge defines it
        ax, ay = heart[i]; bx, by = heart[(i + 1) % len(heart)]
        im.stroke(ax, ay, bx, by, 2.5, COFFEE_D, 110)
    im.spline([(796, 648), (826, 656), (850, 648)], 6, FOAM)   # drip tail
    im.disc(858, 646, 7, FOAM)
    im.disc(700, 596, 7, FOAM, 220)                      # stray foam dots
    im.disc(820, 590, 5, FOAM, 220)
    im.disc(664, 626, 5, FOAM, 200)
    # one faint steam curl off the coffee, clear of the milk stream
    pts = [(648 + 14 * math.sin(0.4 + t * 2.8), 566 - t * 80)
           for t in (i / 8 for i in range(9))]
    im.spline(pts, 5, WHITE, 80)

    # --- pouring wing + milk pitcher (over the mug) -----------------------
    im.blob(540, 514, 68, 40, [(2, 0.12)], 0.5, BROWN_D)  # reaching wing
    im.blob(546, 507, 60, 34, [(2, 0.12)], 0.5, BROWN)
    for k in range(3):
        im.arc(528 + k * 32, 514, 22, 15, 0.4, 2.6, 5, BROWN_D, 160)
    # steel pitcher, tipped toward the mug, spout at lower right
    im.poly([(612, 392), (736, 428), (706, 548), (604, 520)], (196, 202, 208))
    im.poly([(612, 392), (736, 428), (728, 462), (608, 430)], (224, 230, 236))
    im.ell(674, 410, 66, 20, (170, 178, 186))            # pitcher mouth
    im.ell(674, 408, 54, 15, FOAM)                       # milk surface
    im.poly([(718, 414), (788, 462), (726, 478)], (210, 216, 222))  # spout
    im.stroke(726, 478, 788, 462, 5, (150, 158, 166))
    im.arc(612, 452, 34, 44, 1.9, 4.4, 13, (170, 178, 186))          # handle
    im.stroke(640, 446, 632, 512, 10, WHITE, 150)        # steel highlight
    # wingtip feathers curled around the handle's left edge
    for k in range(3):
        im.ell(566, 424 + k * 28, 17, 12, BROWN_D)
        im.ell(562, 422 + k * 28, 13, 9, BROWN)
    # the milk stream: a wobbly white ribbon from spout tip to heart
    stream = [(782, 466), (764, 502), (770, 542), (752, 580), (744, 604)]
    im.spline(stream, 8, FOAM)
    im.spline(stream, 4, WHITE)
    for dx, dy, dr in ((726, 520, 6), (786, 548, 5), (720, 574, 5)):
        im.disc(dx, dy, dr, FOAM, 230)                   # splashes
    # a milk droplet on the owl's beak + one on the apron (first-day mess)
    im.disc(392, 486, 7, FOAM)
    im.blob(452, 606, 13, 8, [(2, 0.2)], 1.0, FOAM, 170)
    # vignette
    for vx, vy in ((0, 0), (SIZE, 0), (0, SIZE), (SIZE, SIZE)):
        for r in range(340, 60, -40):
            im.disc(vx, vy, r, (70, 60, 40), 9)
    return im


def grain(im):
    rng = Dice(424243)
    buf = im.buf
    for i in range(0, len(buf), 3):
        n = int(rng.f() * 7) - 3
        buf[i] = min(255, max(0, buf[i] + n))
        buf[i + 1] = min(255, max(0, buf[i + 1] + n))
        buf[i + 2] = min(255, max(0, buf[i + 2] + n))


def save_png(im, path):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += im.buf[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    data = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(data)
    return len(data)


def main():
    out = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out, exist_ok=True)
    im = scene(Img())
    grain(im)
    size = save_png(im, os.path.join(out, "entry.png"))
    print(f"entry.png {SIZE}x{SIZE} {size} bytes -> {out}")


if __name__ == "__main__":
    main()
