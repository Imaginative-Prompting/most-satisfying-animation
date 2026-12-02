#!/usr/bin/env python3
"""The image textures of worlds 3 and 4 (loop5-worlds-b), drawn here from nothing (no downloads: CC0 by construction).

Every fine pattern of the two worlds lives in an IMAGE, so EEVEE samples it through its mip chain: at the film's
distance a stripe narrower than a pixel averages out instead of flickering under the moving camera (his note on the
Boardwalk's roof, 29 Nov).  Run:  python3 tools/worlds_b_textures.py [temple|sanctuary|all]
Writes assets/worlds-b/<world>/*.png.  Deterministic (seeded).
"""
import os, sys, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.spatial import cKDTree
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "worlds-b")


def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def periodic_noise(n, sigma, rng):
    """a smooth periodic random field (0 mean, unit std) on an n x n torus: white noise blurred in Fourier space"""
    w = rng.standard_normal((n, n))
    fy = np.fft.fftfreq(n)[:, None]
    fx = np.fft.fftfreq(n)[None, :]
    g = np.exp(-2 * (math.pi * sigma) ** 2 * (fx ** 2 + fy ** 2))
    f = np.real(np.fft.ifft2(np.fft.fft2(w) * g))
    return (f - f.mean()) / (f.std() + 1e-9)


def voronoi_ids(n, nseeds, rng, jitter_field=None):
    """the nearest seed of every texel on an n x n torus (periodic, so the tile repeats without a seam)"""
    seeds = rng.random((nseeds, 2))
    tree = cKDTree(seeds, boxsize=1.0)
    yy, xx = np.mgrid[0:n, 0:n]
    pts = np.stack([(xx + 0.5) / n, (yy + 0.5) / n], -1).reshape(-1, 2)
    if jitter_field is not None:                                  # wavy crystal borders
        pts = (pts + jitter_field.reshape(-1, 2)) % 1.0
    _, idx = tree.query(pts, workers=-1)
    return idx.reshape(n, n)


# ---------------------------------------------------------------- world 3: polished red granite (Aswan type)
def red_granite(n=2048, seed=3):
    """one 0.8-unit tile (2 m at the one scale): pink-red feldspar crystals 8-25 mm, gray quartz, black biotite in
    small clusters, a soft cloudy drift.  Graded dark (mean L* about 36) so the sand stands out, and the light
    minerals stay gray, never tan: a light speck must not read as a grain of sand."""
    rng = np.random.default_rng(seed)
    jit = np.stack([periodic_noise(n, 6, rng), periodic_noise(n, 6, rng)], -1) * (2.5 / n)
    feld = voronoi_ids(n, 2600, rng, jit)
    quartz = voronoi_ids(n, 9000, rng, jit)
    bio = voronoi_ids(n, 26000, rng, jit * 0.5)
    img = np.zeros((n, n, 3))
    # feldspar: each crystal its own pink-red, a few paler (the "flesh" crystals), a few deeper
    fcol = np.stack([hexc("#7E4741"), hexc("#8C564D"), hexc("#6C3B37"), hexc("#94625A")])   # (v2: redder)
    pick = rng.choice(4, size=2600, p=[0.42, 0.22, 0.28, 0.08])
    tone = 1.0 + 0.07 * rng.standard_normal(2600)
    img[:] = (fcol[pick] * tone[:, None])[feld]
    # quartz: smoky gray, a little translucent-dark
    q_on = rng.random(9000) < 0.24
    qcol = hexc("#5C5657") * (1.0 + 0.08 * rng.standard_normal(9000))[:, None]
    m = q_on[quartz]
    img[m] = qcol[quartz][m]
    # biotite / hornblende: black, clustered by a low-frequency mask
    clus = periodic_noise(n, 40, rng)
    b_on = rng.random(26000) < 0.20
    m = b_on[bio] & (clus > -0.35)
    img[m] = hexc("#2A2524") * (1.0 + 0.10 * rng.standard_normal(m.sum()))[:, None]
    # plagioclase: rare pale gray-pink (L* about 58), still darker than the sand and not tan
    p_on = rng.random(9000) < 0.035
    m = p_on[quartz] & ~m
    img[m] = hexc("#857B79")
    # the cloudy drift of a real slab (a few percent of lightness) and soft crystal edges
    drift = periodic_noise(n, 90, rng)
    img *= (1.0 + 0.045 * drift)[..., None]
    img = ndimage.gaussian_filter(img, sigma=(0.7, 0.7, 0), mode="wrap")
    return np.clip(img, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- world 3: the lotus frieze (pattern, no writing)
def lotus_frieze(rep_px=512, h_px=300, ss=4):
    """ONE repeat of the frieze: an open lotus (a fan of petals on a calyx) and a closed bud, joined by arching stems,
    between two border bands.  Drawn at ss x and filtered down.  At the film's distance the repeat is about 58 px
    wide (0.12 units) and the band 34 px tall (0.07): the narrowest painted part is about 5 px."""
    W, H = rep_px * ss, h_px * ss
    ground = (150, 143, 132)                 # limestone ground (lit, it stays under the sand)
    ochre, gold, lapis, green, dark = (126, 74, 60), (150, 124, 82), (44, 62, 102), (84, 102, 72), (52, 44, 40)
    im = Image.new("RGB", (W, H), ground)
    d = ImageDraw.Draw(im)
    b = int(H * 0.11)
    # border bands: top ochre / dark line / ... ; bottom the same mirrored
    d.rectangle([0, 0, W, b], fill=ochre)
    d.rectangle([0, b, W, b + int(H * 0.035)], fill=dark)
    d.rectangle([0, H - b, W, H], fill=ochre)
    d.rectangle([0, H - b - int(H * 0.035), W, H - b], fill=dark)
    top, bot = b + int(H * 0.06), H - b - int(H * 0.05)
    cx_f, cx_b = W * 0.25, W * 0.75
    # stems: arcs between the motifs' feet (a garland), green
    sw = int(W * 0.018)
    foot = bot - int(H * 0.02)
    for x0 in (-W * 0.25, W * 0.25, W * 0.75):
        d.arc([x0, foot - H * 0.22, x0 + W * 0.5, foot + H * 0.22], 0, 180, fill=green, width=sw)
    # the open lotus: calyx (two ochre sepals), fan of petals: outer two lapis, middle three alternating green / lapis
    fh = (bot - top) * 0.80
    base_y = foot - H * 0.02
    for k, (ang, col) in enumerate([(-58, lapis), (-30, green), (0, lapis), (30, green), (58, lapis)]):
        a = math.radians(ang)
        L = fh * (0.95 if k in (1, 2, 3) else 0.78)
        wpx = W * 0.055
        tip = (cx_f + L * math.sin(a), base_y - L * math.cos(a))
        nx, ny = math.cos(a), math.sin(a)
        pts = [(cx_f - wpx * nx * 0.35, base_y - wpx * ny * 0.35),
               (cx_f + 0.55 * L * math.sin(a) - wpx * nx, base_y - 0.55 * L * math.cos(a) - wpx * ny),
               tip,
               (cx_f + 0.55 * L * math.sin(a) + wpx * nx, base_y - 0.55 * L * math.cos(a) + wpx * ny),
               (cx_f + wpx * nx * 0.35, base_y + wpx * ny * 0.35)]
        d.polygon(pts, fill=col)
    for s in (-1, 1):                                            # the calyx
        d.polygon([(cx_f, base_y + H * 0.02), (cx_f + s * W * 0.10, base_y - fh * 0.42),
                   (cx_f + s * W * 0.02, base_y - fh * 0.30)], fill=ochre)
    d.ellipse([cx_f - W * 0.035, base_y - H * 0.03, cx_f + W * 0.035, base_y + H * 0.03], fill=gold)
    # the bud: a gold teardrop in an ochre calyx
    bh = fh * 0.62
    d.polygon([(cx_b, base_y - bh), (cx_b + W * 0.07, base_y - bh * 0.40), (cx_b + W * 0.04, base_y),
               (cx_b - W * 0.04, base_y), (cx_b - W * 0.07, base_y - bh * 0.40)], fill=gold)
    for s in (-1, 1):
        d.polygon([(cx_b, base_y + H * 0.02), (cx_b + s * W * 0.085, base_y - bh * 0.55),
                   (cx_b + s * W * 0.02, base_y - bh * 0.25)], fill=ochre)
    im = im.filter(ImageFilter.GaussianBlur(ss * 0.6)).resize((rep_px, h_px), Image.LANCZOS)
    return im


def cornice_leaves(rep_px=384, h_px=256, ss=4):
    """the cavetto cornice's upright leaves, three to a repeat (lapis, ochre red, olive green) with gold gaps, the
    rounded tops at the top edge; the repeat is 0.075 units (about 36 px at the film's distance)"""
    W, H = rep_px * ss, h_px * ss
    gold, cols = (150, 124, 82), [(44, 62, 102), (126, 74, 60), (84, 102, 72)]
    im = Image.new("RGB", (W, H), gold)
    d = ImageDraw.Draw(im)
    lw = W / 3
    for i, c in enumerate(cols):
        x0, x1 = i * lw + lw * 0.10, (i + 1) * lw - lw * 0.10
        d.rectangle([x0, H * 0.10 + (x1 - x0) / 2, x1, H * 0.94], fill=c)
        d.ellipse([x0, H * 0.10, x1, H * 0.10 + (x1 - x0)], fill=c)
    d.rectangle([0, H * 0.94, W, H], fill=(52, 44, 40))
    return im.filter(ImageFilter.GaussianBlur(ss * 0.5)).resize((rep_px, h_px), Image.LANCZOS)


def column_paint(w=512, h=1024, ss=2, lobes=8, zs=None):
    """a papyrus-bundle column, unrolled: u round the shaft (lobes 8), v up its height (0 foot .. 1 abacus).
    zs = the heights (as v) of: foot top, neck bands bottom / top, capital top.  Limestone shaft, the foot's eight
    triangular leaf sheaths (lapis and green, ochre outline), five neck bands (ochre, gold, lapis, gold, ochre), the
    capital gold-ochre with eight sepals at its base."""
    vf, vb0, vb1, vc = zs
    W, H = w * ss, h * ss
    lime, ochre, gold, lapis, green, dark = (148, 144, 136), (126, 74, 60), (150, 124, 82), (44, 62, 102), \
        (84, 102, 72), (52, 44, 40)
    im = Image.new("RGB", (W, H), lime)
    d = ImageDraw.Draw(im)
    Y = lambda v: H * (1.0 - v)                                 # image row of height v
    lw = W / lobes
    # foot sheaths
    for i in range(lobes):
        c = lapis if i % 2 == 0 else green
        x0, x1 = i * lw, (i + 1) * lw
        d.polygon([(x0 + lw * 0.06, Y(0.0)), (x1 - lw * 0.06, Y(0.0)), ((x0 + x1) / 2, Y(vf))], fill=ochre)
        d.polygon([(x0 + lw * 0.18, Y(0.0)), (x1 - lw * 0.18, Y(0.0)), ((x0 + x1) / 2, Y(vf * 0.82))], fill=c)
    # neck bands
    cols = [ochre, gold, lapis, gold, ochre]
    for k, c in enumerate(cols):
        a, b = vb0 + (vb1 - vb0) * k / 5, vb0 + (vb1 - vb0) * (k + 1) / 5
        d.rectangle([0, Y(b), W, Y(a)], fill=c)
        d.rectangle([0, Y(a) - H * 0.002, W, Y(a)], fill=dark)
    # the capital: gold-ochre, eight sepals at its base (lapis / green, ochre rim), between them thin ochre ribs
    d.rectangle([0, Y(vc), W, Y(vb1)], fill=gold)
    sh = (vc - vb1) * 0.48
    for i in range(lobes):
        c = lapis if i % 2 == 0 else green
        x0, x1 = i * lw, (i + 1) * lw
        d.polygon([(x0 + lw * 0.04, Y(vb1)), (x1 - lw * 0.04, Y(vb1)), ((x0 + x1) / 2, Y(vb1 + sh))], fill=ochre)
        d.polygon([(x0 + lw * 0.16, Y(vb1)), (x1 - lw * 0.16, Y(vb1)), ((x0 + x1) / 2, Y(vb1 + sh * 0.80))], fill=c)
    d.rectangle([0, Y(1.0), W, Y(vc)], fill=dark)               # the abacus' shadowy underside band
    return im.filter(ImageFilter.GaussianBlur(ss * 0.5)).resize((w, h), Image.LANCZOS)


def winged_disk(w=2048, h=256, ss=2):
    """the winged sun disk for the gate's lintel band (flat paint on the landing wall; a symbol, no writing): an ochre
    disk, two long wings of three feather rows (lapis, olive, gold), drawn on transparent-free limestone ground.  It is
    1.30 x 0.16 units: a feather is about 0.02 wide (10 px at the film's distance)."""
    W, H = w * ss, h * ss
    ground = (150, 143, 132)
    ochre, gold, lapis, green, dark = (126, 74, 60), (150, 124, 82), (44, 62, 102), (84, 102, 72), (52, 44, 40)
    im = Image.new("RGB", (W, H), ground)
    d = ImageDraw.Draw(im)
    cx, cy, r = W / 2, H * 0.50, H * 0.36
    rows = [(0.16, 0.40, lapis), (0.40, 0.62, green), (0.62, 0.84, gold)]
    for s in (-1, 1):
        x_in = cx + s * r * 1.05
        x_out = cx + s * W * 0.49
        for (a, b, c) in rows:
            # each feather row a band that tapers and lifts toward the tip; feathers split by narrow dark gaps
            span = abs(x_out - x_in)
            nfe = 22
            for k in range(nfe):
                u0, u1 = k / nfe, (k + 0.86) / nfe
                lift = lambda u: -H * 0.10 * u * u
                taper = lambda u: 1.0 - 0.45 * u
                x0, x1 = x_in + s * span * u0, x_in + s * span * u1
                ya0 = cy - H * 0.30 + (a * H * 0.6) * taper(u0) + lift(u0)
                yb0 = cy - H * 0.30 + (b * H * 0.6) * taper(u0) + lift(u0)
                ya1 = cy - H * 0.30 + (a * H * 0.6) * taper(u1) + lift(u1)
                yb1 = cy - H * 0.30 + (b * H * 0.6) * taper(u1) + lift(u1)
                d.polygon([(x0, ya0), (x1, ya1), (x1, yb1), (x0, yb0)], fill=c)
            d.line([(x_in, cy - H * 0.30), (x_out, cy - H * 0.30 - H * 0.10)], fill=ochre, width=int(H * 0.05))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ochre)
    d.ellipse([cx - r * 0.82, cy - r * 0.82, cx + r * 0.82, cy + r * 0.82], fill=(138, 82, 66))
    return im.filter(ImageFilter.GaussianBlur(ss * 0.5)).resize((w, h), Image.LANCZOS)


COLUMN_ZS = (0.10, 0.66, 0.74, 0.97)      # world_temple.py builds the column to these heights (as fractions)


def temple():
    o = os.path.join(OUT, "temple")
    os.makedirs(o, exist_ok=True)
    Image.fromarray(red_granite()).save(os.path.join(o, "red_granite.png"))
    lotus_frieze().save(os.path.join(o, "lotus_frieze.png"))
    cornice_leaves().save(os.path.join(o, "cornice_leaves.png"))
    column_paint(zs=COLUMN_ZS).save(os.path.join(o, "column_paint.png"))
    winged_disk().save(os.path.join(o, "winged_disk.png"))
    print("[tex] temple ->", o, sorted(os.listdir(o)))


# ---------------------------------------------------------------- world 4: white marble and the Greek key
def white_marble(n=2048, seed=4):
    """one 1.2-unit tile (3 m) of white marble: a cool white ground with soft cloudy drift and a few long gray veins
    (soft-edged, about 2-6 mm: in the image, so the mip chain averages them at a distance).  Albedo kept light gray,
    never paper white: in the sun it must stay darker than the lit sand."""
    rng = np.random.default_rng(seed)
    cloud = periodic_noise(n, 60, rng) * 0.6 + periodic_noise(n, 18, rng) * 0.4
    img = np.empty((n, n, 3))
    base = hexc("#B6B5B2")
    img[:] = base
    img *= (1.0 + 0.025 * cloud)[..., None]
    # veins: level sets of a warped periodic field, thin where |f| is small
    for k, (sig, width, dark) in enumerate(((120, 0.020, 0.17), (60, 0.012, 0.12), (35, 0.008, 0.08))):
        f = periodic_noise(n, sig, rng)
        warp = periodic_noise(n, sig * 0.5, rng)
        g = np.abs(np.sin(2.2 * f + 1.3 * warp))
        v = np.clip(1.0 - g / width, 0.0, 1.0) ** 1.5
        img *= (1.0 - dark * v)[..., None]
    gray_tint = np.array([0.98, 0.99, 1.02])
    img *= gray_tint
    img = ndimage.gaussian_filter(img, sigma=(1.0, 1.0, 0), mode="wrap")
    return np.clip(img, 0, 255).astype(np.uint8)


def greek_key(rep_px=512, ss=4):
    """ONE repeat of the running meander (square key), square (the band is as tall as one repeat is long): dark key on
    white marble between two dark border lines.  At the film's distance the band (0.14 units) is about 67 px tall,
    a key line about 6 px."""
    W = rep_px * ss
    white, dark = (182, 181, 178), (58, 56, 54)
    im = Image.new("RGB", (W, W), white)
    d = ImageDraw.Draw(im)
    u = W / 10.0                                   # the grid: a 10 x 10 cell repeat
    d.rectangle([0, 0, W, u * 0.8], fill=dark)     # border lines top and bottom
    d.rectangle([0, W - u * 0.8, W, W], fill=dark)
    # the meander path in grid cells (x, y), y down; one repeat of a simple running key, line one cell wide
    path = [(0, 7), (6, 7), (6, 2), (2, 2), (2, 5), (4, 5), (4, 4), (3, 4), (3, 3), (5, 3), (5, 6), (1, 6), (1, 7)]
    path = [(0.0, 7.5), (6.5, 7.5), (6.5, 2.5), (2.5, 2.5), (2.5, 5.5), (4.5, 5.5), (4.5, 4.0)]
    lw = u * 1.0
    for (x0, y0), (x1, y1) in zip(path[:-1], path[1:]):
        xa, xb = sorted((x0, x1)); ya, yb = sorted((y0, y1))
        d.rectangle([xa * u - lw / 2, ya * u - lw / 2, xb * u + lw / 2, yb * u + lw / 2], fill=dark)
    # continue into the next repeat: the base line runs on to the right edge
    d.rectangle([6.5 * u, 7.5 * u - lw / 2, W, 7.5 * u + lw / 2], fill=dark)
    return im.filter(ImageFilter.GaussianBlur(ss * 0.5)).resize((rep_px, rep_px), Image.LANCZOS)


def sima(rep_px=512, h_px=154, ss=4):
    """the terracotta sima along the cornice: a black palmette and lotus chain on terracotta between black bands (the
    black-figure manner, ornament only).  One repeat 0.10 units (about 48 px at the film's distance), 0.03 tall."""
    W, H = rep_px * ss, h_px * ss
    terra, black = (140, 94, 74), (34, 30, 28)
    im = Image.new("RGB", (W, H), terra)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, H * 0.12], fill=black)
    d.rectangle([0, H * 0.88, W, H], fill=black)
    cy = H * 0.52
    for cx, kind in ((W * 0.25, "palm"), (W * 0.75, "lotus")):
        if kind == "palm":                                   # a palmette: a fan of five rounded leaves on a heart
            for a in (-60, -30, 0, 30, 60):
                r = math.radians(a)
                L, w = H * 0.30, W * 0.035
                x1, y1 = cx + L * math.sin(r), cy - L * math.cos(r) + H * 0.12
                d.line([(cx, cy + H * 0.12), (x1, y1)], fill=black, width=int(w))
                d.ellipse([x1 - w * 0.8, y1 - w * 0.8, x1 + w * 0.8, y1 + w * 0.8], fill=black)
            d.ellipse([cx - W * 0.04, cy + H * 0.06, cx + W * 0.04, cy + H * 0.22], fill=black)
        else:                                                # a lotus: a calyx and two curling petals, pointing down
            d.polygon([(cx, cy + H * 0.30), (cx - W * 0.07, cy - H * 0.22), (cx, cy - H * 0.05),
                       (cx + W * 0.07, cy - H * 0.22)], fill=black)
    # the chain: arcs joining the motifs at the foot
    for x0 in (-W * 0.25, W * 0.25, W * 0.75):
        d.arc([x0, cy + H * 0.05, x0 + W * 0.5, cy + H * 0.45], 180, 360, fill=black, width=int(W * 0.018))
    return im.filter(ImageFilter.GaussianBlur(ss * 0.5)).resize((rep_px, h_px), Image.LANCZOS)


def roof_tiles(px=512, ss=2):
    """a 0.12 x 0.12 unit patch of a Greek tiled roof seen from above: flat pan tiles in rows (overlapping courses
    down the slope, v) with round cover tiles over their joints (u), soft shading; terracotta."""
    W = px * ss
    terra = np.array([140, 96, 76], float)
    u = (np.arange(W) + 0.5) / W
    U, V = np.meshgrid(u, u)
    # two cover tiles per patch (every 0.06 units, about 29 px): a raised round ridge, lit on one side
    cu = (U * 2.0) % 1.0
    ridge = np.clip(1.0 - np.abs(cu - 0.5) / 0.11, 0.0, 1.0)
    shade = 1.0 - 0.28 * (1.0 - np.sqrt(np.clip(1.0 - ((cu - 0.5) / 0.11) ** 2, 0, 1))) * (ridge > 0)
    shade -= 0.18 * np.clip(1.0 - np.abs(cu - 0.64) / 0.05, 0, 1)          # its shadow on the pan
    # courses: three per patch, each pan's lower edge a soft dark line (the overlap)
    cv = (V * 3.0) % 1.0
    shade *= 1.0 - 0.22 * np.clip(1.0 - cv / 0.08, 0, 1)
    img = terra[None, None, :] * shade[..., None]
    img = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    return img.filter(ImageFilter.GaussianBlur(ss * 0.6)).resize((px, px), Image.LANCZOS)


def sanctuary():
    o = os.path.join(OUT, "sanctuary")
    os.makedirs(o, exist_ok=True)
    Image.fromarray(white_marble()).save(os.path.join(o, "white_marble.png"))
    greek_key().save(os.path.join(o, "greek_key.png"))
    sima().save(os.path.join(o, "sima.png"))
    roof_tiles().save(os.path.join(o, "roof_tiles.png"))
    print("[tex] sanctuary ->", o, sorted(os.listdir(o)))


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("temple", "all"):
        temple()
    if which in ("sanctuary", "all"):
        sanctuary()
