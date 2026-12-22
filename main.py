#!/usr/bin/env python3
"""Render a flat-cartoon scene: an innocent cat beside a toppled coffee mug.

Pure standard library, offline, deterministic. Draws at 2x supersampling
and box-downsamples to a 1024x1024 PNG for clean antialiased edges.
Usage: python3 main.py [output_path]   (default /output/entry.png)
"""

import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2
W = SIZE * SS
H = SIZE * SS

# Palette
INK = (74, 44, 32)
WALL = (250, 233, 199)
WALL_LOW = (244, 219, 176)
FLOOR = (196, 141, 92)
FLOOR_DARK = (172, 118, 72)
WINDOW = (196, 228, 232)
WINDOW_FRAME = (255, 250, 238)
RUG = (126, 168, 152)
RUG_EDGE = (102, 143, 128)
CAT = (244, 150, 58)
CAT_DARK = (214, 110, 38)
CAT_STRIPE = (188, 88, 30)
CREAM = (255, 238, 205)
PINK = (244, 150, 150)
NOSE = (214, 92, 104)
EYE_WHITE = (255, 255, 252)
IRIS = (64, 140, 92)
PUPIL = (38, 28, 26)
MUG = (24, 138, 148)
MUG_DARK = (16, 104, 116)
MUG_RIM = (255, 246, 226)
COFFEE = (96, 52, 28)
COFFEE_LIGHT = (140, 84, 44)
COFFEE_GLOSS = (196, 138, 92)
SHADOW = (176, 128, 84)
STEAM = (238, 232, 220)
BUBBLE = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(H)]

    def span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        row = self.rows[y]
        row[x0 * 3:(x1 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        x0, x1 = round(x * SS), round((x + w) * SS) - 1
        for yy in range(round(y * SS), round((y + h) * SS)):
            self.span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(y, round(cx - dx), round(cx + dx), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color):
        sp = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in sp]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(sp)
            for i in range(n):
                x1, y1 = sp[i]
                x2, y2 = sp[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, round(nodes[i]), round(nodes[i + 1]), color)

    def line(self, p1, p2, width, color):
        dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(2, int(dist * SS / max(1.0, width * SS * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p1[0] + (p2[0] - p1[0]) * t,
                        p1[1] + (p2[1] - p1[1]) * t, width / 2, color)

    def polyline(self, pts, width, color):
        for a, b in zip(pts, pts[1:]):
            self.line(a, b, width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) * SS / 4))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.line(prev, p, width, color)
            prev = p

    def rot_ellipse(self, cx, cy, rx, ry, angle, color):
        pts = []
        ca, sa = math.cos(angle), math.sin(angle)
        for i in range(48):
            a = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.polygon(pts, color)

    def blob(self, cx, cy, rx, ry, wobbles, color):
        pts = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            f = 1.0
            for freq, amp, phase in wobbles:
                f += amp * math.sin(freq * a + phase)
            pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
        self.polygon(pts, color)

    def rounded_rect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def outlined_ellipse(self, cx, cy, rx, ry, fill, ow=5):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK)
        self.ellipse(cx, cy, rx, ry, fill)

    def outlined_polygon(self, pts, fill, ow=9):
        self.polygon(pts, fill)
        ring = pts + [pts[0]]
        self.polyline(ring, ow, INK)
        self.polygon(pts, fill)


FONT = {
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "w": ["00000", "00000", "10001", "10001", "10101", "10101", "01010"],
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "s": ["00000", "00000", "01111", "10000", "01110", "00001", "11110"],
    "n": ["00000", "00000", "10110", "11001", "10001", "10001", "10001"],
    "o": ["00000", "00000", "01110", "10001", "10001", "10001", "01110"],
    "h": ["10000", "10000", "10110", "11001", "10001", "10001", "10001"],
    "e": ["00000", "00000", "01110", "10001", "11111", "10000", "01110"],
    "r": ["00000", "00000", "10110", "11001", "10000", "10000", "10000"],
    "t": ["00100", "00100", "01110", "00100", "00100", "00101", "00010"],
    "i": ["00100", "00000", "01100", "00100", "00100", "00100", "01110"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    " ": ["00000"] * 7,
}


def text_width(text, scale):
    return len(text) * 6 * scale - scale


def draw_text(cv, text, x, y, scale, color):
    cx = x
    for ch in text:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    cv.rect(cx + gx * scale, y + gy * scale, scale, scale, color)
        cx += 6 * scale


def draw_background(cv):
    cv.rect(0, 0, SIZE, 690, WALL)
    cv.rect(0, 560, SIZE, 130, WALL_LOW)
    cv.rect(0, 690, SIZE, SIZE - 690, FLOOR)
    cv.rect(0, 678, SIZE, 14, WINDOW_FRAME)
    # floor boards
    for y in (752, 824, 908):
        cv.rect(0, y, SIZE, 5, FLOOR_DARK)
    for x, y in ((180, 692), (520, 692), (860, 692), (60, 757),
                 (400, 757), (740, 757), (240, 829), (620, 829),
                 (120, 913), (480, 913), (840, 913)):
        cv.rect(x, y, 5, 62, FLOOR_DARK)
    # simple morning window, top right, kept pale so it stays quiet
    cv.rounded_rect(742, 58, 232, 262, 14, WINDOW_FRAME)
    cv.rounded_rect(758, 74, 200, 230, 8, WINDOW)
    cv.circle(902, 128, 34, (255, 224, 130))
    cv.rect(852, 74, 10, 230, WINDOW_FRAME)
    cv.rect(758, 182, 200, 10, WINDOW_FRAME)
    cv.ellipse(806, 258, 44, 13, (228, 243, 241))
    cv.ellipse(838, 248, 30, 10, (228, 243, 241))
    cv.ellipse(916, 252, 36, 11, (228, 243, 241))
    # soft light patch on the floor
    cv.polygon([(700, 692), (1024, 692), (1024, 800), (820, 800)],
               (208, 156, 104))
    # rug under the cat
    cv.ellipse(348, 902, 318, 82, RUG_EDGE)
    cv.ellipse(348, 896, 300, 74, RUG)
    cv.ellipse(348, 896, 238, 54, (140, 182, 166))


def draw_puddle(cv):
    # big glossy spill spreading toward the viewer
    cv.blob(742, 912, 292, 80,
            [(3, 0.05, 0.6), (5, 0.035, 2.1), (2, 0.04, 4.0)], COFFEE)
    cv.blob(726, 906, 238, 56,
            [(3, 0.04, 1.2), (4, 0.03, 3.0)], (116, 66, 36))
    cv.blob(706, 900, 178, 42, [(3, 0.05, 0.2)], COFFEE)
    # gloss streaks
    cv.rot_ellipse(640, 886, 72, 8, -0.10, COFFEE_GLOSS)
    cv.rot_ellipse(846, 936, 92, 9, 0.06, COFFEE_GLOSS)
    cv.rot_ellipse(752, 958, 48, 6, 0.03, (222, 172, 120))
    cv.circle(560, 928, 9, COFFEE_GLOSS)
    # splash droplets around the spill
    for x, y, r in ((468, 856, 8), (512, 828, 6), (982, 838, 9),
                    (1010, 892, 7), (640, 806, 6), (906, 812, 7),
                    (448, 902, 6), (586, 966, 7)):
        cv.circle(x, y, r, COFFEE)
    # stream still pouring from the mug mouth into the puddle
    cv.polygon([(640, 792), (700, 806), (724, 884), (646, 884)], COFFEE)
    cv.polygon([(662, 800), (688, 808), (700, 876), (668, 876)],
               COFFEE_LIGHT)


def paw_print(cv, cx, cy, scale, angle, color=COFFEE):
    ca, sa = math.cos(angle), math.sin(angle)

    def place(dx, dy):
        return (cx + (dx * ca - dy * sa) * scale,
                cy + (dx * sa + dy * ca) * scale)

    px, py = place(0, 6)
    cv.rot_ellipse(px, py, 13 * scale, 10 * scale, angle, color)
    for dx, dy in ((-15, -6), (-5, -13), (6, -13), (15, -6)):
        tx, ty = place(dx, dy)
        cv.rot_ellipse(tx, ty, 5.5 * scale, 7.5 * scale, angle, color)


def draw_cat(cv):
    # ground shadow
    cv.ellipse(352, 918, 238, 46, (112, 148, 134))
    # tail curled neatly around the front
    cv.arc(352, 800, 252, 118, math.radians(8), math.radians(168),
           58, INK)
    cv.arc(352, 800, 252, 118, math.radians(8), math.radians(168),
           46, CAT)
    for deg in (34, 62, 90, 118, 146):
        a = math.radians(deg)
        x1 = 352 + 232 * math.cos(a)
        y1 = 800 + 100 * math.sin(a)
        x2 = 352 + 272 * math.cos(a)
        y2 = 800 + 136 * math.sin(a)
        cv.line((x1, y1), (x2, y2), 13, CAT_STRIPE)
    cv.circle(600, 822, 30, CREAM)  # tail tip

    # sitting body, facing the viewer
    cv.outlined_ellipse(352, 656, 206, 248, CAT, 6)
    # haunches
    cv.outlined_ellipse(196, 806, 92, 108, CAT, 5)
    cv.outlined_ellipse(508, 806, 92, 108, CAT, 5)
    for x in (150, 196, 242):
        cv.line((x, 748), (x - 8, 800), 12, CAT_STRIPE)
    for x in (462, 508, 554):
        cv.line((x, 748), (x + 8, 800), 12, CAT_STRIPE)
    # cream belly
    cv.ellipse(352, 712, 124, 176, CREAM)
    # hind feet
    cv.outlined_ellipse(238, 902, 74, 34, CAT, 5)
    cv.outlined_ellipse(466, 902, 74, 34, CAT, 5)
    for x in (214, 240, 266, 442, 468, 494):
        cv.line((x, 884), (x, 906), 5, INK)
    # tail wrapped neatly around the front of the feet
    cv.arc(330, 812, 248, 114, math.radians(42), math.radians(162),
           54, INK)
    cv.arc(330, 812, 248, 114, math.radians(42), math.radians(162),
           42, CAT)
    for deg in (58, 84, 110, 136):
        a = math.radians(deg)
        cv.line((330 + 228 * math.cos(a), 812 + 96 * math.sin(a)),
                (330 + 268 * math.cos(a), 812 + 132 * math.sin(a)),
                12, CAT_STRIPE)
    tip_a = math.radians(162)
    cv.circle(330 + 248 * math.cos(tip_a), 812 + 114 * math.sin(tip_a),
              22, CREAM)

    # raised front paw: "stop, not me", palm to the viewer
    cv.line((196, 612), (128, 492), 74, INK)
    cv.line((196, 612), (128, 492), 60, CAT)
    for t in (0.35, 0.6):
        x = 196 + (128 - 196) * t
        y = 612 + (492 - 612) * t
        cv.line((x - 26, y + 8), (x + 22, y - 14), 11, CAT_STRIPE)
    cv.outlined_ellipse(118, 438, 56, 68, CAT, 6)
    cv.ellipse(118, 456, 34, 38, CREAM)
    cv.ellipse(118, 468, 19, 15, PINK)          # main pad
    for dx, dy in ((-30, 424), (-11, 408), (11, 408), (30, 424)):
        cv.ellipse(118 + dx, dy, 10, 13, PINK)  # toe beans

    # other front leg planted on the floor, dripping coffee
    cv.line((486, 640), (522, 838), 76, INK)
    cv.line((486, 640), (522, 838), 62, CAT)
    for t in (0.3, 0.55, 0.8):
        x = 486 + (522 - 486) * t
        y = 640 + (838 - 640) * t
        cv.line((x - 28, y), (x + 28, y - 6), 11, CAT_STRIPE)
    cv.outlined_ellipse(528, 866, 66, 38, CAT, 6)
    for x in (500, 528, 556):
        cv.line((x, 848), (x, 874), 5, INK)
    # coffee coating the planted paw and dripping off it
    cv.blob(528, 886, 58, 20, [(4, 0.10, 0.5)], COFFEE)
    cv.line((492, 892), (492, 922), 10, COFFEE)
    cv.circle(492, 932, 8, COFFEE)
    cv.line((552, 894), (552, 916), 9, COFFEE)
    cv.circle(552, 926, 7, COFFEE)

    # ears, upright and relaxed
    cv.outlined_polygon([(206, 330), (196, 168), (322, 252)], CAT, 10)
    cv.outlined_polygon([(498, 330), (508, 168), (382, 252)], CAT, 10)
    cv.polygon([(228, 306), (222, 206), (298, 256)], PINK)
    cv.polygon([(476, 306), (482, 206), (406, 256)], PINK)

    # head
    cv.outlined_ellipse(352, 398, 188, 168, CAT, 6)
    # forehead and cheek tabby stripes
    for x, tilt in ((300, -8), (352, 0), (404, 8)):
        cv.line((x, 252), (x + tilt, 306), 14, CAT_STRIPE)
    for side in (-1, 1):
        for dy in (0, 34):
            x0 = 352 + side * 168
            cv.line((x0, 420 + dy), (x0 - side * 52, 432 + dy), 11,
                    CAT_STRIPE)
    # cream muzzle
    cv.ellipse(352, 486, 102, 70, CREAM)
    cv.ellipse(300, 470, 48, 38, CREAM)
    cv.ellipse(404, 470, 48, 38, CREAM)

    # huge watery innocent eyes, gaze up and away from the mug (to the left)
    for cx in (272, 432):
        cv.outlined_ellipse(cx, 392, 54, 64, EYE_WHITE, 5)
        cv.circle(cx - 20, 366, 27, IRIS)
        cv.circle(cx - 21, 365, 16, PUPIL)
        cv.circle(cx - 30, 352, 8, EYE_WHITE)
        cv.circle(cx - 10, 378, 4, EYE_WHITE)
        # watery lower rim
        cv.arc(cx, 392, 46, 56, math.radians(25), math.radians(155),
               7, (168, 206, 222))
    # pleading brows: inner ends lifted high, the classic not-me face
    cv.polyline([(218, 322), (258, 302), (300, 292), (330, 294)], 9, INK)
    cv.polyline([(486, 322), (446, 302), (404, 292), (374, 294)], 9, INK)
    # watery four-point sparkles at the outer corners of the eyes
    for sx, sy in ((204, 350), (500, 350)):
        cv.polygon([(sx, sy - 15), (sx + 4, sy - 4), (sx + 15, sy),
                    (sx + 4, sy + 4), (sx, sy + 15), (sx - 4, sy + 4),
                    (sx - 15, sy), (sx - 4, sy - 4)], (255, 255, 255))

    # tiny nose and small flat not-guilty mouth
    cv.polygon([(336, 462), (368, 462), (352, 480)], NOSE)
    cv.line((352, 480), (352, 494), 5, INK)
    # small, flat, blameless mouth
    cv.line((334, 504), (370, 504), 6, INK)
    cv.line((334, 504), (328, 508), 6, INK)
    cv.line((370, 504), (376, 508), 6, INK)
    # whiskers
    for side in (-1, 1):
        for dy, tilt in ((-16, -14), (2, 0), (20, 14)):
            x0 = 352 + side * 78
            cv.line((x0, 478 + dy), (x0 + side * 104, 478 + dy + tilt),
                    4, (150, 110, 84))


def draw_mug(cv):
    # thin ground shadow tucked under the mug, clear of the spill
    cv.ellipse(820, 848, 128, 18, SHADOW)
    # handle loop on the upper side of the fallen mug
    cv.arc(846, 628, 78, 58, math.radians(180), math.radians(395),
           34, INK)
    cv.arc(846, 628, 78, 58, math.radians(180), math.radians(395),
           22, MUG)
    # body lying on its side, mouth toward the viewer
    body = [(688, 584), (884, 600), (918, 648), (918, 776),
            (884, 826), (688, 838)]
    cv.outlined_polygon(body, MUG, 10)
    cv.ellipse(904, 713, 26, 112, MUG_DARK)
    cv.ellipse(898, 713, 18, 100, MUG)
    # shading band along the lower body
    cv.polygon([(700, 790), (896, 778), (884, 826), (688, 838)],
               MUG_DARK)
    # label sits fully on the visible body, right of the open mouth
    scale = 2.7
    label = "COFFEE"
    tx = 848 - text_width(label, scale) / 2
    draw_text(cv, label, tx, 692, scale, MUG_RIM)
    cv.line((796, 672), (900, 672), 5, MUG_RIM)
    cv.line((796, 736), (900, 736), 5, MUG_RIM)
    # open mouth facing the viewer: rim, then dark coffee inside
    cv.outlined_ellipse(688, 711, 96, 128, MUG_RIM, 6)
    cv.ellipse(688, 711, 78, 110, COFFEE)
    cv.ellipse(672, 688, 52, 76, COFFEE_LIGHT)
    cv.ellipse(664, 672, 34, 50, COFFEE)
    cv.arc(688, 711, 64, 94, math.radians(120), math.radians(230),
           9, COFFEE_GLOSS)
    # a drip running down the rim
    cv.line((640, 800), (636, 846), 11, COFFEE)
    cv.circle(636, 856, 8, COFFEE)


def draw_steam(cv):
    # wisps rise from the spill's near edge and the mug mouth, kept off
    # the mug body so they read as steam rather than decoration
    for x, y, h in ((598, 756, 92), (724, 888, 72), (944, 884, 76)):
        pts = []
        for i in range(21):
            t = i / 20
            pts.append((x + 9 * math.sin(t * math.pi * 2.0),
                        y - h * t))
        cv.polyline(pts, 6, STEAM)


def draw_bubble(cv):
    text = "I was nowhere near it."
    scale = 3.6
    tw = text_width(text, scale)
    bw, bh = tw + 64, 92
    x, y = 52, 42
    # tail pointing down toward the cat's head
    cv.polygon([(300, y + bh - 6), (392, y + bh - 6), (330, y + bh + 62)],
               INK)
    cv.polygon([(308, y + bh - 10), (382, y + bh - 10),
                (332, y + bh + 48)], BUBBLE)
    cv.rounded_rect(x - 5, y - 5, bw + 10, bh + 10, 40, INK)
    cv.rounded_rect(x, y, bw, bh, 36, BUBBLE)
    draw_text(cv, text, x + 32, y + (bh - 7 * scale) / 2, scale, INK)


def render():
    cv = Canvas()
    draw_background(cv)
    draw_puddle(cv)
    draw_cat(cv)
    # incriminating coffee paw prints from the puddle straight to the
    # cat's dripping paw; glossy where they cross the dark spill so
    # the trail stays readable
    paw_print(cv, 652, 934, 1.2, -0.35, COFFEE_GLOSS)
    paw_print(cv, 592, 956, 1.15, -0.15, COFFEE_GLOSS)
    paw_print(cv, 530, 950, 1.1, -0.3)
    draw_mug(cv)
    draw_steam(cv)
    draw_bubble(cv)
    return cv


def downsample(cv):
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        r0 = cv.rows[2 * y]
        r1 = cv.rows[2 * y + 1]
        base = y * SIZE * 3
        for x in range(SIZE):
            i = x * 6
            o = base + x * 3
            out[o] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3] + 2) >> 2
            out[o + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1] + r1[i + 4]
                          + 2) >> 2
            out[o + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2] + r1[i + 5]
                          + 2) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2,
                                        0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main(argv):
    out = argv[1] if len(argv) > 1 else "/output/entry.png"
    size = write_png(out, downsample(render()))
    print(f"wrote {out} ({SIZE}x{SIZE}, {size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
