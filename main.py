#!/usr/bin/env python3
"""Corgi Astronaut Slurping Ramen in Zero Gravity — code-drawn picture.

A cheerful corgi in a tiny spacesuit floats beside a round station window
over Earth, slurping instant ramen with chopsticks. A narutomaki fish cake
has landed on its nose, its eyes cross at it, and the rest of lunch — a
looping noodle, broth spheres, a runaway half-egg — drifts away weightless.

Standard library only: a supersampled shape rasterizer (ellipses, polygons,
thick polylines, gradients, circular clipping) plus a from-scratch PNG
encoder. No Pillow, no network. Writes one 1024x1024 PNG to
$MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).
"""

import math
import os
import struct
import zlib

S = 1024
SS = 2
W = S * SS


def hx(text):
    text = text.lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


# Palette: warm corgi and food against a cool navy cabin and Earth.
NAVY = hx("16204a")
NAVY_DEEP = hx("0c1330")
STEEL = hx("415983")
STEEL_DARK = hx("2b3d66")
SPACE = hx("0a1230")
SILVER = hx("9ebed6")
SILVER_DARK = hx("6f93b3")
SUIT = hx("fffdf4")
SUIT_SHADE = hx("c9dcf2")
SUIT_BLUE = hx("85afd8")
ORANGE = hx("ff6746")
FUR = hx("f68a32")
FUR_LIGHT = hx("ffc05c")
FUR_DARK = hx("d35629")
CREAM = hx("fff2d8")
PEACH = hx("ff9682")
PINK = hx("ff8fab")
PLUM = hx("291d31")
BROWN = hx("5a3a2a")
EARTH = hx("147bd4")
EARTH_DEEP = hx("0d5aa8")
LAND = hx("5cd4b1")
LAND_DARK = hx("35b58c")
ICE = hx("99f6ff")
CLOUD = hx("eef8ff")
CUP = hx("ff4644")
CUP_DARK = hx("d92f35")
BROTH = hx("ffb347")
NOODLE = hx("ffbd35")
NOODLE_LIGHT = hx("ffed85")
NOODLE_EDGE = hx("8a5a1e")
CAKE_PINK = hx("ff527f")
GREEN = hx("86dc66")
GREEN_DARK = hx("3f9e4d")
YOLK = hx("ff9f1c")
WHITE = (255, 255, 255)


class Canvas:
    """RGB buffer at SS times output size; all coords in 1024-space."""

    def __init__(self):
        self.buf = bytearray(W * W * 3)
        self.clip = None  # (cx, cy, r) circular clip in 1024-space

    def set_clip(self, cx, cy, r):
        self.clip = (cx, cy, r)

    def clear_clip(self):
        self.clip = None

    def _span(self, x0, x1, y, rgb, alpha=255):
        """Fill one supersampled scanline span, honouring the clip circle."""
        if y < 0 or y >= W:
            return
        if self.clip is not None:
            cx, cy, r = (v * SS for v in self.clip)
            dy = y - cy
            if abs(dy) >= r:
                return
            half = math.sqrt(r * r - dy * dy)
            x0 = max(x0, int(cx - half))
            x1 = min(x1, int(cx + half))
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        o = (y * W + x0) * 3
        n = x1 - x0
        if alpha >= 255:
            self.buf[o:o + n * 3] = bytes(rgb) * n
        else:
            b = self.buf
            ia = 255 - alpha
            r0, g0, b0 = rgb
            for i in range(o, o + n * 3, 3):
                b[i] = (r0 * alpha + b[i] * ia) // 255
                b[i + 1] = (g0 * alpha + b[i + 1] * ia) // 255
                b[i + 2] = (b0 * alpha + b[i + 2] * ia) // 255

    def fill_rect(self, x0, y0, x1, y1, rgb, alpha=255):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(int(x0 * SS), int(x1 * SS), y, rgb, alpha)

    def vgrad(self, top, bottom, y0=0, y1=S):
        steps = 64
        for i in range(steps):
            t = (i + 0.5) / steps
            rgb = tuple(int(top[k] + (bottom[k] - top[k]) * t)
                        for k in range(3))
            ya = y0 + (y1 - y0) * i / steps
            yb = y0 + (y1 - y0) * (i + 1) / steps
            self.fill_rect(0, ya, S, yb + 1, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb, alpha=255):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y_lo = max(0, int(cy - ry))
        y_hi = min(W - 1, int(cy + ry) + 1)
        for y in range(y_lo, y_hi):
            dy = (y - cy) / ry
            d = 1.0 - dy * dy
            if d <= 0:
                continue
            dx = rx * math.sqrt(d)
            self._span(int(cx - dx), int(cx + dx) + 1, y, rgb, alpha)

    def circle(self, cx, cy, r, rgb, alpha=255):
        self.ellipse(cx, cy, r, r, rgb, alpha)

    def polygon(self, points, rgb, alpha=255):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        y_lo = max(0, int(min(ys)))
        y_hi = min(W - 1, int(max(ys)) + 1)
        n = len(pts)
        for y in range(y_lo, y_hi):
            nodes = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(int(nodes[i]), int(nodes[i + 1]) + 1, y, rgb, alpha)

    def thick_line(self, p1, p2, width, rgb, alpha=255):
        x1, y1 = p1
        x2, y2 = p2
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / 2.5))
        r = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, rgb, alpha)

    def polyline(self, points, width, rgb, alpha=255):
        for a, b in zip(points, points[1:]):
            self.thick_line(a, b, width, rgb, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, rgb, alpha=255):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 6))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, rgb, alpha)

    def bezier(self, p0, p1, p2, p3, width, rgb, alpha=255):
        pts = []
        for i in range(61):
            t = i / 60
            u = 1 - t
            x = (u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                 + 3 * u * t * t * p2[0] + t ** 3 * p3[0])
            y = (u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                 + 3 * u * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        self.polyline(pts, width, rgb, alpha)

    def rounded_rect(self, x0, y0, x1, y1, r, rgb, alpha=255):
        self.fill_rect(x0 + r, y0, x1 - r, y1, rgb, alpha)
        self.fill_rect(x0, y0 + r, x1, y1 - r, rgb, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, rgb, alpha)

    def outline_ellipse(self, cx, cy, rx, ry, width, rgb, alpha=255):
        self.arc(cx, cy, rx, ry, 0, math.tau, width, rgb, alpha)

    def to_png(self):
        """Box-downsample SSx and encode a PNG from scratch."""
        raw = bytearray()
        b = self.buf
        for y in range(S):
            raw.append(0)
            r0 = (2 * y) * W * 3
            r1 = (2 * y + 1) * W * 3
            for x in range(S):
                o = x * 6
                for k in range(3):
                    raw.append((b[r0 + o + k] + b[r0 + o + 3 + k]
                                + b[r1 + o + k] + b[r1 + o + 3 + k]) // 4)

        def chunk(tag, data):
            out = struct.pack(">I", len(data)) + tag + data
            out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            return out

        ihdr = struct.pack(">IIBBBBB", S, S, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + chunk(b"IEND", b""))


def draw_cabin(c):
    c.vgrad(NAVY, NAVY_DEEP)
    # Wall panels: quiet steel shapes at the edges, never fighting the joke.
    c.polygon([(0, 0), (300, 0), (210, 1024), (0, 1024)], STEEL_DARK)
    c.polygon([(1024, 0), (1024, 1024), (930, 1024), (985, 0)], STEEL_DARK)
    c.fill_rect(0, 940, 1024, 1024, STEEL_DARK)
    for x in (60, 130, 200):
        c.thick_line((x, 30), (x - 55, 930), 5, NAVY)
    for y in (180, 420, 660):
        c.thick_line((8, y), (225 - y // 12, y), 5, NAVY)
    # Rivets and two sleepy cabin lights.
    for x, y in ((42, 60), (42, 880), (975, 70), (968, 900), (90, 965),
                 (930, 968)):
        c.circle(x, y, 9, SILVER_DARK)
        c.circle(x - 3, y - 3, 3, SILVER)
    c.circle(88, 120, 16, hx("ffd166"))
    c.circle(88, 120, 26, hx("ffd166"), alpha=70)
    c.circle(962, 300, 10, GREEN)
    c.circle(962, 345, 10, ORANGE)
    c.circle(962, 390, 10, SILVER_DARK)


def draw_window_and_earth(c):
    wx, wy, wr = 640, 420, 372
    # Frame: dark seat, silver ring, inner shadow.
    c.circle(wx, wy, wr + 22, STEEL_DARK)
    c.circle(wx, wy, wr, SILVER)
    c.circle(wx, wy, wr - 26, SILVER_DARK)
    c.set_clip(wx, wy, wr - 38)
    c.fill_rect(wx - wr, wy - wr, wx + wr, wy + wr, SPACE)
    # Stars, deterministic so every render is identical.
    seed = 1234567
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sx = wx - wr + seed % (2 * wr)
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sy = wy - wr + seed % (2 * wr)
        r = 2 + seed % 3
        c.circle(sx, sy, r, CLOUD, alpha=200)
    # A small moon, top right of the glass.
    c.circle(858, 188, 38, hx("f4ead2"))
    c.circle(844, 176, 9, hx("d9c9a8"))
    c.circle(870, 204, 7, hx("d9c9a8"))
    c.circle(858, 188, 38, SPACE, alpha=0)
    # Earth: big blue limb rising from the lower right of the window.
    ex, ey, er = 870, 690, 330
    c.circle(ex, ey, er, EARTH)
    c.ellipse(ex - 90, ey + 130, 300, 210, EARTH_DEEP)
    c.circle(ex, ey, er - 60, EARTH)
    # Continents as soft blobs.
    for cx, cy, rx, ry, col in (
            (720, 520, 150, 78, LAND), (800, 585, 105, 62, LAND_DARK),
            (945, 655, 175, 105, LAND), (700, 700, 95, 58, LAND_DARK),
            (880, 800, 150, 80, LAND), (1010, 520, 90, 120, LAND_DARK)):
        c.ellipse(cx, cy, rx, ry, col)
    # Cloud swirls.
    for cx, cy, rx, ry in ((735, 475, 120, 26), (905, 575, 150, 30),
                           (790, 665, 105, 22), (960, 745, 130, 26),
                           (690, 610, 80, 18), (1015, 650, 95, 22)):
        c.ellipse(cx, cy, rx, ry, CLOUD, alpha=185)
        c.ellipse(cx + rx // 3, cy - ry // 2, rx // 2, ry, CLOUD, alpha=185)
    # Atmosphere rim along Earth's upper-left limb.
    c.arc(ex, ey, er - 4, er - 4, math.radians(150), math.radians(265),
          16, ICE, alpha=200)
    c.arc(ex, ey, er + 8, er + 8, math.radians(165), math.radians(250),
          8, ICE, alpha=110)
    c.clear_clip()
    # Frame bolts and a cool glass sheen.
    for i in range(12):
        a = i * math.tau / 12 + 0.26
        bx, by = wx + (wr - 13) * math.cos(a), wy + (wr - 13) * math.sin(a)
        c.circle(bx, by, 10, STEEL_DARK)
        c.circle(bx - 3, by - 3, 3, SILVER)
    c.arc(wx, wy, wr - 70, wr - 70, math.radians(195), math.radians(250),
          20, WHITE, alpha=55)


def draw_suit(c):
    # Backpack with two tanks, peeking out on the left.
    c.rounded_rect(128, 505, 272, 775, 46, STEEL)
    c.rounded_rect(128, 505, 272, 775, 46, STEEL_DARK, alpha=0)
    c.rounded_rect(152, 535, 205, 745, 24, SILVER)
    c.rounded_rect(212, 535, 258, 745, 22, SUIT_BLUE)
    c.circle(178, 575, 12, ORANGE)
    c.thick_line((200, 540), (300, 585), 16, STEEL_DARK)
    # Kicking short legs and big boots, soles toward the viewer.
    c.thick_line((285, 790), (185, 845), 92, SUIT_SHADE)
    c.thick_line((285, 790), (185, 845), 76, SUIT)
    c.ellipse(168, 824, 72, 40, SUIT_SHADE)
    c.ellipse(150, 862, 88, 62, ORANGE)
    c.ellipse(150, 862, 66, 44, hx("e04e33"))
    c.ellipse(150, 862, 40, 26, hx("b93a26"))
    c.thick_line((450, 810), (430, 905), 92, SUIT_SHADE)
    c.thick_line((450, 810), (430, 905), 76, SUIT)
    c.ellipse(428, 900, 74, 38, SUIT_SHADE)
    c.ellipse(428, 932, 90, 58, ORANGE)
    c.ellipse(428, 932, 68, 42, hx("e04e33"))
    c.ellipse(428, 932, 42, 25, hx("b93a26"))
    # Free arm splayed wide for balance that does not exist.
    c.thick_line((255, 645), (135, 560), 96, SUIT_SHADE)
    c.thick_line((255, 645), (135, 560), 80, SUIT)
    c.arc(255, 645, 52, 52, math.radians(120), math.radians(300), 16, ORANGE)
    # Splayed paw: cream glove, pink pads, toes spread.
    c.circle(112, 538, 58, CREAM)
    for tx, ty in ((66, 500), (88, 478), (122, 472), (152, 492)):
        c.circle(tx, ty, 24, CREAM)
        c.circle(tx, ty, 12, PINK)
    c.ellipse(112, 545, 30, 24, PINK)
    # Torso: round white suit, powder-blue shadow on the Earth side.
    c.ellipse(372, 698, 198, 182, SUIT_SHADE)
    c.ellipse(358, 688, 198, 182, SUIT)
    c.arc(372, 698, 198, 182, math.radians(-55), math.radians(75),
          22, ICE, alpha=120)
    # Belt and suit seams.
    c.arc(362, 712, 190, 168, math.radians(25), math.radians(155),
          26, ORANGE)
    c.arc(362, 640, 178, 150, math.radians(35), math.radians(145),
          7, SUIT_BLUE)
    # Chest pack with chunky buttons.
    c.rounded_rect(292, 628, 478, 768, 30, hx("dfeaf6"))
    c.rounded_rect(292, 628, 478, 668, 18, SUIT_BLUE)
    for bx, col in ((330, CUP), (385, YOLK), (440, GREEN)):
        c.circle(bx, 705, 20, col)
        c.circle(bx - 6, 698, 6, WHITE, alpha=200)
    c.rounded_rect(322, 735, 448, 752, 8, STEEL)
    # Mission patch: a fried egg wearing a noodle Saturn ring.
    c.circle(252, 722, 46, NAVY)
    c.outline_ellipse(252, 722, 46, 46, 7, YOLK)
    c.ellipse(252, 724, 31, 24, WHITE)
    c.ellipse(238, 714, 18, 14, WHITE)
    c.circle(258, 720, 14, YOLK)
    c.circle(253, 715, 5, WHITE, alpha=220)
    c.arc(252, 724, 40, 14, math.radians(8), math.radians(172), 7, NOODLE)
    c.arc(252, 724, 40, 14, math.radians(188), math.radians(352), 7, NOODLE)
    # Collar ring where helmet meets suit, tucked under the chin.
    c.ellipse(392, 606, 158, 40, ORANGE)
    c.ellipse(392, 598, 158, 36, hx("ff8a5c"))
    c.ellipse(392, 592, 124, 26, SUIT_SHADE)
    # Gripping arm reaching toward the chopsticks.
    c.thick_line((505, 665), (600, 725), 96, SUIT_SHADE)
    c.thick_line((505, 665), (600, 725), 80, SUIT)
    c.arc(505, 665, 52, 52, math.radians(-70), math.radians(80), 16, ORANGE)


def ear(c, points, inner):
    c.polygon(points, FUR_DARK)
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    shrunk = [(cx + (x - cx) * 0.93, cy + (y - cy) * 0.93) for x, y in points]
    c.polygon(shrunk, FUR)
    c.polygon(inner, PEACH)
    icx = sum(p[0] for p in inner) / len(inner)
    icy = sum(p[1] for p in inner) / len(inner)
    c.polygon([(icx + (x - icx) * 0.55, icy + (y - icy) * 0.55)
               for x, y in inner], PINK)


def draw_head(c):
    # Open-faced helmet ring behind the head; ears poke past its silhouette.
    c.arc(392, 362, 252, 252, 0, math.tau, 40, SILVER_DARK)
    c.arc(392, 362, 252, 252, 0, math.tau, 28, SILVER)
    c.arc(392, 362, 252, 252, math.radians(185), math.radians(255),
          14, WHITE, alpha=170)
    c.arc(392, 362, 252, 252, math.radians(-40), math.radians(35),
          12, ICE, alpha=150)
    # Enormous upright corgi ears, deliberately uneven.
    ear(c, [(205, 330), (215, 205), (262, 92), (300, 78), (345, 150),
            (368, 265), (330, 345), (255, 360)],
        [(248, 305), (262, 205), (292, 140), (322, 215), (325, 300)])
    ear(c, [(445, 275), (505, 120), (548, 82), (585, 120), (600, 260),
            (575, 355), (495, 350)],
        [(492, 285), (525, 165), (552, 140), (565, 275), (530, 320)])
    # Head: toasted orange, honey light on top, cream cheeks.
    c.ellipse(395, 382, 222, 202, FUR_DARK)
    c.ellipse(392, 374, 222, 202, FUR)
    c.ellipse(392, 262, 168, 92, FUR_LIGHT)
    c.ellipse(392, 300, 190, 120, FUR)
    # White blaze from forehead to muzzle, slightly crooked.
    c.polygon([(372, 218), (398, 198), (424, 214), (448, 330), (452, 470),
               (405, 520), (345, 505), (338, 360), (350, 262)], CREAM)
    c.ellipse(292, 462, 112, 84, CREAM)
    c.ellipse(500, 455, 104, 80, CREAM)
    c.ellipse(396, 492, 118, 72, CREAM)
    # Raised, uneven eyebrows: astonished happiness.
    c.arc(302, 292, 58, 34, math.radians(195), math.radians(335), 15, BROWN)
    c.arc(488, 278, 54, 32, math.radians(205), math.radians(345), 15, BROWN)
    # Big glossy eyes, pupils pulled inward toward the fish cake.
    for ex, ey, rx, ry, px in ((302, 358, 46, 56, 336), (488, 342, 43, 53, 456)):
        c.ellipse(ex, ey, rx + 7, ry + 7, WHITE)
        c.ellipse(ex, ey, rx, ry, hx("6b3a2a"))
        # Pupil dragged inward and down, staring at the fish cake.
        c.ellipse(px, ey + 16, rx - 18, ry - 20, PLUM)
        c.circle(px + 7, ey - 2, 13, WHITE)
        c.circle(px - 11, ey + 26, 6, WHITE, alpha=220)
    # Blush with little strokes.
    for bx, by in ((228, 452), (562, 438)):
        c.ellipse(bx, by, 44, 24, PEACH, alpha=190)
        for i in range(3):
            c.thick_line((bx - 24 + i * 20, by + 8),
                         (bx - 12 + i * 20, by - 8), 6, CAKE_PINK, alpha=170)
    # Whisker freckles.
    for fx, fy in ((320, 470), (345, 485), (318, 492),
                   (472, 462), (448, 478), (476, 486)):
        c.circle(fx, fy, 4, BROWN)
    # Nose: rounded upside-down triangle, still readable under the cake.
    c.ellipse(396, 452, 54, 38, PLUM)
    c.polygon([(352, 438), (440, 438), (396, 498)], PLUM)
    c.ellipse(378, 440, 18, 10, WHITE, alpha=190)
    # Open slurping smile with a curled tongue.
    c.ellipse(402, 528, 78, 52, hx("6e2434"))
    c.ellipse(402, 512, 82, 42, CREAM)
    c.ellipse(408, 538, 72, 44, hx("6e2434"))
    c.ellipse(424, 556, 46, 30, PINK)
    c.thick_line((424, 536), (424, 570), 6, CAKE_PINK)
    c.arc(402, 528, 78, 52, math.radians(15), math.radians(165), 10, BROWN)
    # (Collar ring is drawn with the suit, under the chin.)


def draw_cup(c):
    # Instant-ramen cup drifting, tilted, broth surface exposed.
    body = [(648, 738), (938, 710), (888, 912), (702, 932)]
    c.polygon([(x, y + 14) for x, y in body], CUP_DARK)
    c.polygon(body, CUP)
    c.polygon([(672, 812), (918, 788), (902, 862), (690, 884)], CREAM)
    c.circle(795, 838, 34, CUP)
    c.arc(795, 838, 22, 15, math.radians(10), math.radians(350), 8, NOODLE)
    c.thick_line((706, 900), (880, 880), 10, CUP_DARK)
    # Rim and broth.
    c.ellipse(793, 724, 152, 46, CUP_DARK)
    c.ellipse(793, 718, 152, 46, hx("ff6b5e"))
    c.ellipse(793, 720, 132, 36, BROTH)
    # Noodle swirls still in the cup.
    for cx, cy, rx in ((735, 716, 44), (820, 728, 52), (782, 706, 34)):
        c.arc(cx, cy, rx, 15, math.radians(5), math.radians(345), 9, NOODLE)
        c.arc(cx, cy, rx - 16, 9, math.radians(180), math.radians(520),
              7, NOODLE_LIGHT)
    # Scallions and a second fish cake bobbing in the broth.
    for sx, sy in ((705, 730), (872, 714), (845, 738)):
        c.circle(sx, sy, 13, GREEN_DARK)
        c.circle(sx, sy, 8, GREEN)
        c.circle(sx, sy, 4, BROTH)
    c.circle(760, 738, 20, WHITE)
    c.arc(760, 738, 12, 12, 0, math.radians(420), 7, CAKE_PINK)


def noodle_path(c, width, rgb, dx=0, dy=0):
    # One hero strand: mouth, a ridiculous weightless loop, down to the cup.
    c.bezier((468 + dx, 522 + dy), (628 + dx, 438 + dy),
             (560 + dx, 652 + dy), (718 + dx, 604 + dy), width, rgb)
    c.bezier((718 + dx, 604 + dy), (812 + dx, 578 + dy),
             (738 + dx, 702 + dy), (798 + dx, 722 + dy), width, rgb)


def draw_food_and_props(c):
    draw_cup(c)
    # Chopsticks from the gripping glove to the lifted noodle.
    for tip in ((748, 562), (786, 606)):
        c.thick_line((598, 752), tip, 24, BROWN)
        c.thick_line((598, 752), tip, 15, hx("a9743f"))
        c.thick_line((632, 716), tip, 6, hx("c98f52"))
    # Gripping glove clenched around the sticks.
    c.circle(612, 736, 56, CREAM)
    for tx, ty in ((578, 700), (612, 688), (646, 700)):
        c.circle(tx, ty, 25, CREAM)
        c.circle(tx, ty, 12, PINK)
    c.ellipse(612, 748, 32, 25, PINK)
    # Hero noodle over the sticks, with edge and highlight for volume.
    noodle_path(c, 27, NOODLE_EDGE)
    noodle_path(c, 18, NOODLE)
    noodle_path(c, 7, NOODLE_LIGHT, dx=-2, dy=-4)
    # A short redraw at the crossing so the strand passes in front.
    c.bezier((668, 632), (700, 606), (730, 600), (758, 612), 18, NOODLE)
    c.bezier((668, 628), (700, 602), (730, 596), (758, 608), 7, NOODLE_LIGHT)
    # Escaping half-egg, top right, already lost.
    c.ellipse(888, 428, 50, 64, WHITE)
    c.circle(888, 434, 26, YOLK)
    c.circle(878, 424, 8, WHITE, alpha=210)
    c.arc(888, 428, 50, 64, math.radians(200), math.radians(330), 7, ICE)
    # Scallion rings, a pea and perfect broth spheres.
    for sx, sy, r in ((668, 468, 24), (948, 612, 20), (588, 828, 18)):
        c.outline_ellipse(sx, sy, r, r - 6, 13, GREEN_DARK)
        c.outline_ellipse(sx, sy, r - 2, r - 8, 8, GREEN)
    c.circle(636, 296, 17, GREEN)
    c.circle(630, 290, 6, WHITE, alpha=220)
    for bx, by, r in ((618, 392, 16), (958, 392, 12), (560, 908, 14),
                      (700, 300, 10)):
        c.circle(bx, by, r, BROTH)
        c.circle(bx - r // 3, by - r // 3, max(3, r // 3), WHITE, alpha=230)
    # One loose noodle loop drifting away below the cup.
    c.arc(905, 955, 52, 26, math.radians(0), math.radians(330), 11, NOODLE)
    c.arc(905, 950, 52, 26, math.radians(20), math.radians(300),
          5, NOODLE_LIGHT)


def draw_fish_cake(c):
    # The narutomaki that landed on his nose — the whole joke in one disc.
    cx, cy, r = 438, 408, 42
    c.circle(cx, cy + 5, r, hx("e8b7c4"))
    c.circle(cx, cy, r, WHITE)
    pts = []
    for i in range(49):
        t = i / 48
        a = t * math.tau * 2.2
        rr = 4 + t * (r - 13)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    c.polyline(pts, 10, CAKE_PINK)
    c.circle(cx - 16, cy - 20, 8, WHITE, alpha=220)


def draw_sparkles(c):
    for sx, sy, r in ((150, 300, 16), (640, 170, 13), (975, 835, 15),
                      (255, 955, 12)):
        c.polygon([(sx, sy - r), (sx + r // 3, sy - r // 3), (sx + r, sy),
                   (sx + r // 3, sy + r // 3), (sx, sy + r),
                   (sx - r // 3, sy + r // 3), (sx - r, sy),
                   (sx - r // 3, sy - r // 3)], hx("ffe9a3"))


def main():
    c = Canvas()
    draw_cabin(c)
    draw_window_and_earth(c)
    draw_suit(c)
    draw_head(c)
    draw_food_and_props(c)
    draw_fish_cake(c)
    draw_sparkles(c)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(c.to_png())
    os.chmod(path, 0o644)
    print("wrote", path)


if __name__ == "__main__":
    main()
