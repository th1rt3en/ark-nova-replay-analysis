"""Park Nova, Adventure Playground: the roundabout split into a turning deck and quarter-turn rails (replaces the
roundabout part of paint_equipment.py's output; run after it, the ground picture stays the painter's).
python split_roundabout.py [PROCS]  -> web/assets/playground/roundabout-frames.webp (rails, hub, rim; 24 frames over a
quarter turn, with the rails' shadows and contours on the deck as a dark layer) and roundabout-deck.webp (the coloured deck
seen from above, lit like the painter lights it; landing.js turns it with deckMatrix).
The deck's four colours are not four-fold symmetric, so a quarter-turn loop of the whole roundabout made them jump.
How: every frame is painted twice with the deck in two flat greys; where the two differ the deck shows through, and the
difference gives how much of the deck is seen there and how dark (shadow, contour); the rest is the rails layer."""
import sys, os, math, json, time, numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paint_equipment as pe
from equiplib import Canvas
from multiprocessing import Pool
OUT = pe.OUT
PX = 6; KS = pe.SCALE['roundabout']; BOX = pe.BOX['roundabout']; N = 24; HD = 15; R = 48
G1, G2 = .55, .25
u0, v0, u1, v1 = BOX
orig_deck = pe.deck_top


def frame(job):
    i, grey = job
    pe.deck_top = (lambda R_: (lambda u, v, P: np.broadcast_to(np.array([grey] * 3, np.float32), P.shape).copy())) if grey is not None else orig_deck
    cv = Canvas(BOX, PX); cv.k = KS; g = math.radians(90.0 * i / N); c, s = math.cos(g), math.sin(g)
    cv.R = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]], np.float32)
    pe.roundabout(cv)
    return np.asarray(cv.render(3)).astype(np.float32) / 255


def main(procs):
    jobs = [(i, g) for i in range(N) for g in (G1, G2)]
    with Pool(procs) as p: F = np.stack(p.map(frame, jobs))
    H, W = F.shape[1:3]
    # deck coverage at output resolution (a circle: the same at every turn), 4x4 supersampled
    ss = 4; yy, xx = np.mgrid[0:H * ss, 0:W * ss].astype(np.float64)
    u = (xx + .5) / (3 * ss) + u0; v = (yy + .5) / (3 * ss) + v0
    z = -(v + HD * KS) / .30; x = u - .46 * z
    Da = ((x * x + z * z) < (R * KS) ** 2).reshape(H, ss, W, ss).mean((1, 3))

    def pm(a): return a[..., :3] * a[..., 3:]
    tops, f0s = [], []
    for i in range(N):
        P1, P2 = pm(F[2 * i]), pm(F[2 * i + 1])
        w = np.clip((P1 - P2) / (G1 - G2), 0, None)
        src = np.clip(P1 - G1 * w, 0, None)
        tops.append((w, src, F[2 * i][..., 3]))
        inner = Da > .999
        wm = w[inner].mean(-1); f0s.append(np.median(w[inner][wm > np.percentile(wm, 60)], 0))
    f0 = np.median(np.stack(f0s), 0); print('f0', f0)

    out = []
    for w, src, al in tops:
        keep = np.clip(w.mean(-1) / f0.mean() / np.maximum(Da, 1e-3), 0, 1)
        a = np.where(Da > .02, 1 - keep, al)
        a = np.where(Da > .02, np.maximum(a, al - Da), a)
        rgb = np.where(a[..., None] > 1e-3, src / np.maximum(a[..., None], 1e-3), 0)
        sh = (Da > .999) & (keep > .45)                                    # deck seen through: only the shadows of rails / hub stay
        a = np.where(sh, np.round(np.where(a < .05, 0, a) * 40) / 40, a)
        rgb = np.where(sh[..., None], np.array([.10, .09, .10]), rgb)
        rgb = np.where(a[..., None] > 0, rgb, 0)
        out.append(np.dstack([np.clip(rgb, 0, 1), np.clip(a, 0, 1)]))

    # crop to the union, pack as a grid like pe.sheet
    arrs = [(o * 255 + .5).astype(np.uint8) for o in out]
    info = pe.sheet(arrs, os.path.join(OUT, 'roundabout-frames.webp'), q=86)

    # the deck: a top-down picture (x right, z down), lit with f0
    T = 400; Rt = R + .6
    g = (np.arange(T) + .5) / T * 2 - 1
    X, Z = np.meshgrid(g * Rt, g * Rt)
    P = np.stack([X, np.full_like(X, HD), Z], -1)
    col = pe.deck_top(R)(None, None, P) * f0
    r = np.hypot(X, Z)
    alpha = np.clip((R - r) / (2 * Rt / T) + .5, 0, 1)
    deck = np.dstack([np.clip(col, 0, 1), alpha])
    Image.fromarray((deck * 255 + .5).astype(np.uint8), 'RGBA').save(os.path.join(OUT, 'roundabout-deck.webp'), quality=88, method=6)
    info.update(T=T, Rt=Rt, k=KS, hd=HD, u0=u0, v0=v0)
    print('landing.js PLAYGROUND_EQUIP.roundabout (frames) + .deck:', json.dumps(info))


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
