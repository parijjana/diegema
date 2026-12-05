"""Procedural campfire icon for Diegema: teepee logs, fire on top, Perlin-noise
flame, inverse-square glow, drifting embers, night sky. Renders 2x supersampled.

python render_campfire.py [out_dir]  ->  campfire_1024.png (rounded, transparent
corners) and campfire_1024_fullbleed.png (square, for iOS / Android adaptive).
"""
import sys
import numpy as np
from PIL import Image

SS = 2
N = 1024 * SS
rng = np.random.default_rng(7)

# ---------- noise ----------
_perm = rng.permutation(256)
_perm = np.concatenate([_perm, _perm])
_ang = rng.uniform(0, 2 * np.pi, 256)
_gx, _gy = np.cos(_ang), np.sin(_ang)


def perlin(x, y):
    xi = np.floor(x).astype(np.int64)
    yi = np.floor(y).astype(np.int64)
    xf, yf = x - xi, y - yi
    xi &= 255
    yi &= 255

    def grad(ix, iy, dx, dy):
        h = _perm[_perm[ix] + iy]
        return _gx[h] * dx + _gy[h] * dy

    n00 = grad(xi, yi, xf, yf)
    n10 = grad(xi + 1, yi, xf - 1, yf)
    n01 = grad(xi, yi + 1, xf, yf - 1)
    n11 = grad(xi + 1, yi + 1, xf - 1, yf - 1)
    u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
    v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)
    a = n00 + u * (n10 - n00)
    b = n01 + u * (n11 - n01)
    return a + v * (b - a)


def fbm(x, y, octaves=5, lac=2.0, gain=0.5):
    s, amp, f, norm = 0.0, 1.0, 1.0, 0.0
    for o in range(octaves):
        s = s + amp * perlin(x * f + o * 17.3, y * f - o * 9.1)
        norm += amp
        amp *= gain
        f *= lac
    return s / norm  # ~[-0.6, 0.6]


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float) / 255


# ---------- grid (1024-unit coordinates) ----------
ys, xs = np.mgrid[0:N, 0:N].astype(np.float64)
X = (xs + 0.5) / SS
Y = (ys + 0.5) / SS

# ---------- sky ----------
t = Y / 1024
top, midc, bot = rgb('#060F13'), rgb('#0E2127'), rgb('#173540')
sky = np.where((t < 0.6)[..., None],
               top + (midc - top) * (t / 0.6)[..., None],
               midc + (bot - midc) * ((t - 0.6) / 0.4)[..., None])
sky = sky + 0.012 * fbm(X / 220, Y / 220, 3)[..., None]  # faint haze
img = sky.copy()

# fire geometry
FX, FY = 512.0, 560.0           # glow centre (flame body)
APEX_Y = 618.0                  # where the logs meet

# ---------- stars ----------
stars = []
while len(stars) < 70:
    sx, sy = rng.uniform(60, 964), rng.uniform(50, 600)
    if np.hypot(sx - FX, sy - 420) < 300:
        continue
    stars.append((sx, sy, rng.uniform(0.5, 1.5), rng.uniform(0.25, 0.9)))
for sx, sy, sr, sb in stars:
    x0, x1 = int((sx - 8) * SS), int((sx + 8) * SS)
    y0, y1 = int((sy - 8) * SS), int((sy + 8) * SS)
    d2 = (X[y0:y1, x0:x1] - sx) ** 2 + (Y[y0:y1, x0:x1] - sy) ** 2
    g = sb * np.exp(-d2 / (2 * sr * sr))
    img[y0:y1, x0:x1] += g[..., None] * rgb('#F2F0EA')

# ---------- inverse-square glow (sky) ----------
d = np.hypot(X - FX, (Y - FY) * 1.08)
glow = 1.0 / (1.0 + (d / 95.0) ** 2)
img += (0.62 * glow)[..., None] * rgb('#F28A30') + (0.18 * glow ** 2)[..., None] * rgb('#FFD58A')

# ---------- ground ----------
ground_y = 905 + 18 * np.cos((X - 512) / 1024 * np.pi * 1.2)
gmask = smoothstep(-1.5, 1.5, Y - ground_y)
gcol = rgb('#081316')[None, None, :] * (0.8 + 0.2 * fbm(X / 40, Y / 12, 3)[..., None])
glit = 1.0 / (1.0 + (np.hypot(X - FX, (Y - 880) * 2.2) / 140.0) ** 2)
gcol = gcol + glit[..., None] * rgb('#C25A22') * 0.55
img = img * (1 - gmask[..., None]) + gcol * gmask[..., None]

# ---------- logs ----------
LIGHT = 1.0 / (1.0 + (np.hypot(X - FX, Y - (APEX_Y - 40)) / 170.0) ** 2)
bark, bark_dk = rgb('#7A4A2A'), rgb('#3E2414')
char = rgb('#1C1410')
end_lt, end_dk = rgb('#D8A468'), rgb('#9C6A3A')


def draw_log(ax, ay, bx, by, r, front=True, seed=0.0):
    """Log from base (ax, ay) to top (bx, by), radius r."""
    global img
    vx, vy = bx - ax, by - ay
    L = np.hypot(vx, vy)
    ux, uy = vx / L, vy / L
    px, py = X - ax, Y - ay
    along = px * ux + py * uy               # 0 at base, L at top
    perp = -px * uy + py * ux               # signed distance across
    tcl = np.clip(along, 0, L)
    dist = np.hypot(px - tcl * ux, py - tcl * uy)
    m = smoothstep(r + 0.8, r - 0.8, dist)
    if not m.any():
        return
    s = np.clip(perp / r, -1, 1)
    tt = along / L
    # cylinder shading, lit from the fire above
    cyl = 0.45 + 0.55 * np.sqrt(np.clip(1 - s * s, 0, 1))
    grain = fbm(along / 7.0 + seed, s * 2.2 + seed, 4)
    knots = smoothstep(0.38, 0.5, fbm(along / 30 + seed * 3, s * 1.2, 2))
    col = bark[None, None] + (bark_dk - bark)[None, None] * (0.5 + 1.4 * grain)[..., None]
    col = col * (1 - 0.35 * knots[..., None])
    # bark edge outline
    col = col * (0.55 + 0.45 * smoothstep(1.0, 0.82, np.abs(s)))[..., None]
    # char toward the fire, with glowing cracks
    ch = smoothstep(0.48, 0.92, tt) * (0.85 + 0.3 * fbm(along / 15, s * 3 + seed, 3))
    ch = np.clip(ch, 0, 1)
    col = col * (1 - ch[..., None]) + char * ch[..., None]
    crack = smoothstep(0.16, 0.24, fbm(along / 9 + seed * 5, s * 4 - seed, 4)) * smoothstep(0.6, 0.95, tt)
    lit = (0.32 + 1.55 * LIGHT) * cyl
    col = col * lit[..., None] + crack[..., None] * rgb('#FF7A26') * 1.1
    # end grain on the cut base (front logs only)
    if front:
        de = np.hypot(X - ax, Y - ay)
        em = smoothstep(r * 0.92 + 0.8, r * 0.92 - 0.8, de) * (along < 0)
        rings = 0.5 + 0.5 * np.sin(de * 0.55 + 2.5 * fbm(X / 18 + seed, Y / 18, 3))
        ecol = end_dk[None, None] + (end_lt - end_dk)[None, None] * rings[..., None]
        ecol = ecol * (0.55 + 0.6 * smoothstep(r, 0, de))[..., None] * (0.55 + 0.9 * LIGHT)[..., None]
        col = col * (1 - em[..., None]) + ecol * em[..., None]
    img = img * (1 - m[..., None]) + col * m[..., None]


# back logs (darker, behind), then front logs
draw_log(452, 868, 548, 596, 25, front=False, seed=1.3)
draw_log(578, 872, 474, 594, 25, front=False, seed=2.7)
draw_log(512, 884, 512, 586, 27, front=False, seed=4.1)
draw_log(318, 858, 556, 606, 31, front=True, seed=5.9)
draw_log(706, 858, 468, 606, 31, front=True, seed=7.7)

# coals glow on the log tops
cg = 1.0 / (1.0 + (np.hypot(X - 512, (Y - APEX_Y) * 2.4) / 46.0) ** 2)
img += (0.55 * cg)[..., None] * rgb('#FF8A30')

# ---------- flame (on top of the logs) ----------
BASE_Y, TIP_Y = 652.0, 205.0
H = BASE_Y - TIP_Y


def flame_field(cx, base_y, tip_y, half_w, seed, sway):
    h = base_y - tip_y
    v = (base_y - Y) / h                    # 0 at base, 1 at tip
    vv = np.clip(v, 0, 1)
    rise = Y / 70.0 + seed
    dx = fbm(X / 85.0 + seed, rise, 4) * (18 + 150 * vv ** 1.3)
    dx += sway * np.sin(vv * 3.1 + seed) * vv ** 1.5
    xd = X + dx - cx
    hw = half_w * (1 - vv) ** 0.85 * smoothstep(-0.2, 0.1, v) * (1 + 0.25 * np.sin(vv * np.pi))
    hw = np.maximum(hw, 1e-3)
    core = np.clip(1 - np.abs(xd) / hw, 0, 1)
    I = core ** 0.6 * smoothstep(-0.2, 0.08, v) * (1 - vv) ** 0.35
    detail = fbm(X / 48.0 + seed * 2, Y / 34.0 + seed, 5)
    I = I * (0.75 + 0.9 * detail)
    # licks: break the upper flame up with rising noise
    breakup = fbm(X / 60.0 - seed, Y / 40.0 + seed * 3, 4) + 0.5
    I = I - smoothstep(0.25, 1.0, vv) * 0.55 * breakup
    return np.clip(I, 0, 1.4)


F = flame_field(512, BASE_Y, TIP_Y, 150, 0.0, 40)
F = np.maximum(F, 0.85 * flame_field(462, BASE_Y - 10, 330, 92, 3.3, -30))
F = np.maximum(F, 0.85 * flame_field(566, BASE_Y - 6, 300, 96, 6.1, 36))
F = np.maximum(F, 0.6 * flame_field(528, BASE_Y - 30, 150, 60, 9.4, 50))

# colour ramp: deep red -> orange -> amber -> pale core
stops = [0.0, 0.12, 0.3, 0.55, 0.8, 1.05]
cols = np.array([rgb(c) for c in ('#2A0800', '#8E2A0C', '#D2531A', '#F59A2E', '#FFD27A', '#FFF6DE')])
Fc = np.clip(F, 0, 1.05)
fcol = np.stack([np.interp(Fc, stops, cols[:, k]) for k in range(3)], -1)
alpha = smoothstep(0.03, 0.3, F)[..., None]
# screen blend so the logs show through the flame's thin edges
img = 1 - (1 - np.clip(img, 0, 1)) * (1 - fcol * alpha)
img += (0.25 * smoothstep(0.7, 1.2, F))[..., None] * rgb('#FFF2CC')  # hot bloom

# ---------- embers ----------
embers = []
for i in range(46):
    a = rng.uniform(0, 1) ** 0.8               # height fraction along the path
    x0 = rng.normal(520, 38)
    y0 = rng.uniform(300, 460)
    ex = x0 + 150 * a + 38 * np.sin(a * 7 + rng.uniform(0, 6.28))
    ey = y0 - a * (y0 - 40)
    size = (1 - a) * rng.uniform(2.2, 4.8) + 0.9
    bright = (1 - a) ** 1.4 * rng.uniform(0.6, 1.0) + 0.08
    embers.append((ex, ey, size, bright))
for ex, ey, sz, br in embers:
    R = sz * 8
    x0, x1 = max(0, int((ex - R) * SS)), min(N, int((ex + R) * SS))
    y0, y1 = max(0, int((ey - R * 1.6) * SS)), min(N, int((ey + R * 1.6) * SS))
    if x1 <= x0 or y1 <= y0:
        continue
    dxp = X[y0:y1, x0:x1] - ex
    dyp = Y[y0:y1, x0:x1] - ey
    # slight streak: stretched along the upward-right drift
    dd2 = (dxp * 0.94 + dyp * 0.34) ** 2 + ((-dxp * 0.34 + dyp * 0.94) / 1.8) ** 2
    halo = br * 0.45 * np.exp(-dd2 / (2 * (sz * 2.8) ** 2))
    core = br * np.exp(-dd2 / (2 * (sz * 0.55) ** 2))
    img[y0:y1, x0:x1] += halo[..., None] * rgb('#F2782A') + core[..., None] * rgb('#FFD48A')

# ---------- finish ----------
vig = 1 - 0.28 * smoothstep(0.55, 1.05, np.hypot(X - 512, Y - 560) / 620)
img *= vig[..., None]
img = np.clip(img, 0, 1)
# gentle filmic shoulder so highlights don't clip flat
img = 1 - np.exp(-img * 1.6)
img = img / (1 - np.exp(-1.6))

out = sys.argv[1] if len(sys.argv) > 1 else '.'
rgb8 = (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
full = Image.fromarray(rgb8, 'RGB').resize((1024, 1024), Image.LANCZOS)
full.save(f'{out}/campfire_1024_fullbleed.png')

# rounded-square mask (rx 224 of 1024), antialiased
rx = 224 * SS
qx = np.maximum(np.abs(xs + 0.5 - N / 2) - (N / 2 - rx), 0)
qy = np.maximum(np.abs(ys + 0.5 - N / 2) - (N / 2 - rx), 0)
md = np.hypot(qx, qy) - rx
mask = (smoothstep(1.0, -1.0, md) * 255 + 0.5).astype(np.uint8)
rgba = np.dstack([rgb8, mask])
Image.fromarray(rgba, 'RGBA').resize((1024, 1024), Image.LANCZOS).save(f'{out}/campfire_1024.png')
print('ok')
