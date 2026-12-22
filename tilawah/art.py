"""Terminal visuals: Islamic-geometric ambient animation + ASCII/ANSI art.

- `motif_frame(w, h, t)`: frame-based 8-pointed-star (rub el hizb style)
  animation. Two overlaid squares counter-rotate slowly while a ring
  "breathes" in and out; pure math, no dependencies, deterministic.
- `photo_to_ansi(path, width)`: Pillow luminance ramp -> block cells with
  ANSI colors, rendered once and cached under XDG cache as `.ans` text so
  reuse is instant. Without Pillow (or without a photo — the mp3quran API
  serves no reciter photos) falls back to a generated geometric avatar.
- `avatar_ansi(name, width)`: deterministic per-reciter geometric medallion.
- `splash_lines(w)`: launch splash screen art.
"""

import hashlib
import math
import os

RAMP = " .:-=+*#%@"
BARS = "▁▂▃▄▅▆▇█"
STAR = "\u2736"
STAR4 = "\u2727"
MOTIF = "\u06de"

ANIMS = ["orbit", "star", "waves"]


def frame(anim, w, h, t, frac=0.0):
    """Dispatcher: 'orbit' | 'star' | 'waves'. frac draws a progress ring."""
    if anim == "waves":
        return waves_frame(w, h, t)
    if anim == "orbit":
        return orbit_frame(w, h, t, frac)
    return motif_frame(w, h, t)


def motif_frame(w, h, t):
    """Return `h` strings of width `w` — one animation frame at time `t`.

    Geometry: normalized coords in [-1,1]; r = radius, a = angle. Two squares
    rotated by +/- (t*speed) give the 8-point star; ring = breathing circle;
    intensity -> luminance ramp character.
    """
    cx, cy = 0.0, 0.0
    rot = t * 0.25
    breathe = 0.5 + 0.5 * math.sin(t * 0.8)
    ring_r = 0.45 + 0.18 * breathe
    lines = []
    aspect = 2.0  # terminal cells are ~2x taller than wide
    for y in range(h):
        row = []
        for x in range(w):
            nx = (x / max(1, w - 1) * 2 - 1) * (w / max(1, h)) / aspect
            ny = (y / max(1, h - 1) * 2 - 1)
            r = math.hypot(nx - cx, ny - cy)
            a = math.atan2(ny - cy, nx - cx)
            # two squares: |x|+|y| style distance in rotated frames
            def sqdist(ang):
                ca, sa = math.cos(ang), math.sin(ang)
                rx = (nx - cx) * ca + (ny - cy) * sa
                ry = -(nx - cx) * sa + (ny - cy) * ca
                return max(abs(rx), abs(ry))
            d1 = sqdist(rot)
            d2 = sqdist(-rot + math.pi / 4)
            star_edge = min(abs(d1 - 0.55), abs(d2 - 0.55))
            star = max(0.0, 1.0 - star_edge * 6.0)
            ring = max(0.0, 1.0 - abs(r - ring_r) * 7.0)
            center = max(0.0, 1.0 - r * 2.4) * (0.35 + 0.3 * breathe)
            cross = max(0.0, 1.0 - min(abs(nx - cx), abs(ny - cy)) * 9.0) * 0.25
            v = min(1.0, star * 0.9 + ring * 0.75 + center + cross)
            # soft outer arabesque dots
            dots = (math.sin(nx * 9 + t) * math.sin(ny * 9 - t))
            if r > 0.75 and dots > 0.86:
                v = max(v, 0.55)
            row.append(RAMP[int(v * (len(RAMP) - 1))])
        lines.append("".join(row))
    return lines


def orbit_frame(w, h, t, frac=0.0):
    """Twinkling starfield + rotating 8-point star + optional progress ring.

    `frac` (0..1) draws a bright arc around the motif — used in fullscreen
    as a progress ring around the artwork.
    """
    rot = t * 0.35
    breathe = 0.5 + 0.5 * math.sin(t * 0.9)
    lines = []
    aspect = 2.0
    for y in range(h):
        row = []
        for x in range(w):
            nx = (x / max(1, w - 1) * 2 - 1) * (w / max(1, h)) / aspect
            ny = (y / max(1, h - 1) * 2 - 1)
            r = math.hypot(nx, ny)

            def sqdist(ang):
                ca, sa = math.cos(ang), math.sin(ang)
                return max(abs(nx * ca + ny * sa), abs(-nx * sa + ny * ca))

            edge = min(abs(sqdist(rot) - 0.5), abs(sqdist(-rot + math.pi / 4) - 0.5))
            star = max(0.0, 1.0 - edge * 7.0)
            glow = max(0.0, 0.55 - r) * (0.35 + 0.35 * breathe)
            # twinkling field: deterministic hash shimmer
            tw = math.sin(x * 12.9898 + y * 78.233 + t * (1 + (x * y % 5) * 0.4))
            spark = 0.6 if (tw > 0.985 and r > 0.6) else 0.0
            # corner ornaments
            cx = min(x, w - 1 - x) / max(1, w)
            cy = min(y, h - 1 - y) / max(1, h)
            corner = 0.5 if (cx < 0.03 and cy < 0.09) else 0.0
            v = min(1.0, star * 0.95 + glow + spark + corner)
            # progress ring
            if frac > 0 and abs(r - 0.82) < 0.045:
                ang = (math.atan2(ny, nx) / (2 * math.pi) + 0.25) % 1.0
                v = 1.0 if ang < frac else max(v, 0.3)
            row.append(RAMP[int(v * (len(RAMP) - 1))])
        lines.append("".join(row))
    return lines


def waves_frame(w, h, t):
    """Layered arabesque sine bands drifting horizontally."""
    lines = []
    for y in range(h):
        yn = y / max(1, h - 1) * 2 - 1
        row = []
        for x in range(w):
            xn = x / max(1, w - 1) * 2 - 1
            b1 = math.sin(xn * 5 + t * 1.2 + math.sin(yn * 4 + t * 0.7))
            b2 = math.sin(xn * 9 - t * 0.8 + yn * 6)
            band = max(0.0, 1.0 - abs(yn * 1.6 - b1 * 0.35) * 4.0)
            band2 = max(0.0, 1.0 - abs(yn * 1.6 + 0.7 - b2 * 0.3) * 5.0) * 0.6
            dia = 0.5 if abs(abs(xn) - abs(yn) * 1.4) < 0.02 else 0.0
            v = min(1.0, band * 0.9 + band2 + dia * 0.4)
            row.append(RAMP[int(v * (len(RAMP) - 1))])
        lines.append("".join(row))
    return lines


def bars(width, t, lively=True):
    """Simulated spectrum bars (time-driven; honest fallback where the
    backend exposes no audio levels)."""
    out = []
    for i in range(width):
        v = (math.sin(t * 2.1 + i * 0.55) * 0.5 + 0.5) * 0.6 + \
            (math.sin(t * 3.7 + i * 1.3) * 0.5 + 0.5) * 0.4
        if not lively:
            v *= 0.15
        out.append(BARS[int(v * (len(BARS) - 1))])
    return "".join(out)


def avatar_ansi(name, width=24):
    """Deterministic geometric medallion for a reciter name (no photo needed)."""
    seed = int(hashlib.md5(name.encode()).hexdigest()[:8], 16)
    h = width // 2
    lines = motif_frame(width, h, (seed % 100) / 10.0)
    initial = (name.strip()[:1] or "?").upper()
    mid = len(lines) // 2
    if lines:
        row = lines[mid]
        c = len(row) // 2
        lines[mid] = row[:c - 1] + f"[{initial}]" + row[c + 2:]
    return lines


def photo_to_ansi(path, width=28, cache_dir=None):
    """Render a photo file to ANSI art lines, cached per-photo.

    Returns (lines, from_cache). Falls back to avatar when Pillow/photo
    is unavailable — never raises for missing deps.
    """
    path = str(path)
    key = hashlib.md5(path.encode()).hexdigest()[:12]
    cache_file = None
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        cache_file = os.path.join(cache_dir, f"art-{key}.ans")
        if os.path.exists(cache_file):
            try:
                with open(cache_file, encoding="utf-8") as fh:
                    return fh.read().splitlines(), True
            except OSError:
                pass
    try:
        from PIL import Image
    except ImportError:
        return avatar_ansi(os.path.basename(path), width), False
    if not os.path.exists(path):
        return avatar_ansi(os.path.basename(path), width), False
    try:
        img = Image.open(path).convert("L")
        aspect = img.height / max(1, img.width)
        h = max(4, int(width * aspect * 0.5))
        img = img.resize((width, h))
        px = img.load()
        lines = []
        for y in range(h):
            row = []
            for x in range(width):
                v = px[x, y] / 255.0
                ch = RAMP[int(v * (len(RAMP) - 1))]
                row.append(f"\x1b[38;5;{232 + int(v * 23)}m{ch}\x1b[0m")
            lines.append("".join(row))
        if cache_file:
            try:
                with open(cache_file, "w", encoding="utf-8") as fh:
                    fh.write("\n".join(lines))
            except OSError:
                pass
        return lines, False
    except Exception:
        return avatar_ansi(os.path.basename(path), width), False


def splash_lines(w=60):
    star = STAR
    inner = max(10, w - 4)
    return [
        "+" + "-" * (w - 2) + "+",
        "|" + f"  {star}  T I L A W A H  {star}".center(w - 2) + "|",
        "|" + "terminal Qur'an audio player".center(w - 2) + "|",
        "|" + ("~" * min(inner, 34)).center(w - 2) + "|",
        "|" + "press any key".center(w - 2) + "|",
        "+" + "-" * (w - 2) + "+",
    ]


# Double-line borders: U+2550 block, always single-cell (unlike ambiguous-width
# glyphs such as ▶, these never disturb cursor accounting). Every write using
# them is still sliced to the visible width, per the ghost-text post-mortem.
DB_TL, DB_TR, DB_BL, DB_BR, DB_H, DB_V = "╔", "╗", "╚", "╝", "═", "║"


def dtop(w):
    return DB_TL + DB_H * max(0, w - 2) + DB_TR


def dbot(w):
    return DB_BL + DB_H * max(0, w - 2) + DB_BR


def drow(text, w):
    return (DB_V + " " + text.ljust(w - 4)[:w - 4] + " " + DB_V)


def splash_big(w=62, version=""):
    """Maxxed-out splash: big TILAWAH, double border, subtitle."""
    inner = []
    for ln in big("TILAWAH"):
        inner.append(DB_V + ln.center(w - 2)[:w - 2] + DB_V)
    inner.append(DB_V + "terminal Qur'an audio player".center(w - 2)[:w - 2] + DB_V)
    if version:
        inner.append(DB_V + f"v{version}".center(w - 2)[:w - 2] + DB_V)
    inner.append(DB_V + "press any key".center(w - 2)[:w - 2] + DB_V)
    return [dtop(w)] + inner + [dbot(w)]


# Square-Kufic-inspired 7-row geometric letterforms ('#' cells only).
KUFIC = {
    "T": ["#######", "#######", "   #   ", "   #   ", "   #   ", "   #   ", "   #   "],
    "I": ["#######", "#######", "   #   ", "   #   ", "   #   ", "#######", "#######"],
    "L": ["#      ", "#      ", "#      ", "#      ", "#      ", "#######", "#######"],
    "A": ["  ###  ", " ##### ", "## # ##", "## # ##", "#######", "## # ##", "## # ##"],
    "W": ["## # ##", "## # ##", "## # ##", "## # ##", "## # ##", "### ###", "### ###"],
    "H": ["## # ##", "## # ##", "## # ##", "#######", "## # ##", "## # ##", "## # ##"],
    "Q": [" ###  ", "#   # ", "#   # ", "#   # ", " ## # ", "  ## #", "       "],
    "U": ["#   # ", "#   # ", "#   # ", "#   # ", "#   # ", " ###  ", "       "],
    "R": ["####  ", "#   # ", "#   # ", "####  ", "# #   ", "#  #  ", "       "],
    "N": ["#   # ", "##  # ", "##  # ", "# # # ", "#  ## ", "#   # ", "       "],
    " ": ["       "] * 7,
    "?": ["#######", "#     #", "    ## ", "   ##  ", "   #   ", "       ", "   #   "],
}


def kufic(text):
    rows = [""] * 7
    for ch in str(text).upper():
        g = KUFIC.get(ch, KUFIC["?"])
        for i in range(7):
            rows[i] += g[i] + "  "
    return [r.rstrip() for r in rows]


def splash_classic(w=62, version=""):
    """Curses splash: Kufic logo + motif divider, plain strings (no borders -
    the TUI centers these itself). All lines fit `w` cells."""
    lines = [ln.center(w)[:w] for ln in kufic("TILAWAH")]
    side = "\u254c" * max(0, (w - 10) // 2)
    div = f"{STAR4} {side} {MOTIF} {side} {STAR4}"
    lines.append(div.center(w)[:w])
    lines.append("terminal Qur'an audio player".center(w)[:w])
    lines.append("audio courtesy of mp3quran.net".center(w)[:w])
    if version:
        lines.append(f"v{version}".center(w)[:w])
    lines.append("press any key".center(w)[:w])
    return lines


# Hand-drawn 5x6 block font ('#' cells, plain ASCII, terminal-proof).
BIG = {
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    "I": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "#####"],
    "L": ["#    ", "#    ", "#    ", "#    ", "#    ", "#####"],
    "A": [" ### ", "#   #", "#   #", "#####", "#   #", "#   #"],
    "W": ["#   #", "#   #", "#   #", "# # #", "## ##", "#   #"],
    "H": ["#   #", "#   #", "#   #", "#####", "#   #", "#   #"],
    "Q": [" ### ", "#   #", "#   #", "#   #", " ## #", "  ## #"],
    "U": ["#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "R": ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # "],
    "N": ["#   #", "##  #", "##  #", "# # #", "#  ##", "#   #"],
    " ": ["     ", "     ", "     ", "     ", "     ", "     "],
    "?": ["#####", "#   #", "  ## ", "  #  ", "     ", "  #  "],
}


def big(text):
    """Render TEXT in the block font. Returns 6 strings."""
    rows = [""] * 6
    for ch in str(text).upper():
        g = BIG.get(ch, BIG["?"])
        for i in range(6):
            rows[i] += g[i] + " "
    return [r.rstrip() for r in rows]


def pulse_rows(curve, pos, dur, width, height=4):
    """Scrolling energy bars from a loudness curve + mirrored reflection.

    Returns 2*height strings of `width` cells: history scrolls left, the live
    edge is at the right. All block chars, terminal-proof.
    """
    from . import nrg as _nrg
    if not curve or not dur or dur <= 0:
        return []
    height = max(2, height)
    n = len(curve["v"])
    span = max(8.0, dur * 0.06)  # seconds of history on screen
    vals = []
    for i in range(width):
        back = span * (width - 1 - i) / max(1, width - 1)
        vals.append(_nrg.at(curve, pos - back, dur))
    # Thresholds must land strictly inside (0, 1): with (height - r) / height
    # the top row needed v >= 1.0, which a normalised curve essentially never
    # reaches, so the top row never lit. At height 2 that blinded half the
    # meter and all the user saw was the dotted mirror underneath.
    rows = []
    for r in range(height):
        thresh = (height - r) / (height + 1)
        cells = []
        for v in vals:
            if v >= thresh:
                cells.append(BARS[7])
            elif v >= thresh - (1.0 / (height + 1)) * 0.5:
                cells.append(BARS[3])      # half step, so the edge is not a cliff
            else:
                cells.append(" ")
        rows.append("".join(cells))
    mirror = [row.replace(BARS[7], BARS[2]).replace(BARS[3], BARS[0])
              for row in reversed(rows)]
    return rows + mirror


def wave_rows(curve, pos, dur, width, height=3):
    """The whole recitation as a waveform, with what you have heard filled in.

    pulse_rows scrolled a window of `dur * 0.06` seconds past a fixed edge, so
    for a nine minute track it showed thirty-two seconds — and at the start
    almost all of that window lies before the beginning of the audio, which
    samples as silence. The meter was therefore empty for the first half
    minute and then grew a lump, which is not an animation, it is a bug with
    good timing.

    Drawing the whole track instead means the shape is there from the first
    frame, it says something true (where the long quiet passages are), and it
    moves because the playhead moves. Behind the playhead the wave is solid;
    ahead of it, only its outline.
    """
    from . import nrg as _nrg
    if not curve or not dur or dur <= 0 or width < 4:
        return []
    height = max(1, height)
    vals = [_nrg.at(curve, dur * i / max(1, width - 1), dur)
            for i in range(width)]
    # A recitation is mostly quiet with peaks at the ends of ayat. Scaled to
    # the loudest moment it reads as a flat line, so scale to a high quantile
    # and let the peaks clip.
    ref = sorted(vals)[int(len(vals) * 0.92)] or 1.0
    vals = [min(1.0, v / ref) for v in vals]
    head = int(round((width - 1) * min(1.0, max(0.0, pos / dur))))

    rows = []
    for r in range(height):
        floor = height - 1 - r
        line = []
        for x, v in enumerate(vals):
            filled = v * height - floor
            played = x <= head
            if filled >= 1.0:
                line.append(BARS[7] if played else "\u2502")
            elif filled > 0.08:
                step = max(0, min(6, int(filled * 8) - 1))
                line.append(BARS[step] if played else "\u00b7")
            else:
                line.append(" ")
        rows.append("".join(line))

    # The reflection makes it read as a waveform rather than a bar chart, and
    # it is drawn lighter so the eye settles on the top half.
    mirror = []
    for row in reversed(rows):
        mirror.append("".join(
            "\u2584" if c == BARS[7] else
            ("\u2581" if c in BARS else ("\u00b7" if c == "\u2502" else c))
            for c in row))
    return rows + mirror
