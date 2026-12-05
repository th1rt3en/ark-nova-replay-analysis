"""Render one park prop. python scene_props.py NAME YAW_DEG OUT [PPU]
Benches: long axis along local x, seat facing local -z (toward the viewer at yaw 0)."""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz
import mats as M
import props as Pp
from props import Frame

NAME = sys.argv[1]
YAW = np.radians(float(sys.argv[2])) if len(sys.argv) > 2 else 0.0
OUT = sys.argv[3] if len(sys.argv) > 3 else NAME
PPU = int(sys.argv[4]) if len(sys.argv) > 4 else 16
EXT = {'bench': (-38, 62, -42, 24), 'picnic': (-52, 72, -40, 36), 'bed': (-42, 62, -46, 32)}
S = Scene(*EXT[NAME.split('_')[0]], ppu=PPU)
S.ground(-90, 90, -60, 90)
F = Frame(YAW)
rng = np.random.default_rng(7)

L, SH, D = 44.0, 10.5, 11.0      # bench length, seat height, seat depth


def bench_iron():
    """city park bench: cast-iron ends (legs, arm, back standard) carrying oiled timber slats"""
    ir, wood = Pp.iron(), Pp.hardwood('#7C5A3E', seed=21, silver=.18, cracks=.25)
    for x in (-L / 2 + 3.2, L / 2 - 3.2):
        F.tube(S, (x, 0, -D / 2 + .6), (x, SH, -D / 2 + 1.4), .75, ir)                  # front leg
        F.tube(S, (x, 0, D / 2 - .2), (x, SH, D / 2 - 1.2), .75, ir)                    # back leg
        F.tube(S, (x, SH - .4, -D / 2 + 1.4), (x, SH - .4, D / 2 - 1.2), .7, ir)        # seat rail
        F.tube(S, (x, SH, D / 2 - 1.2), (x, SH + 12, D / 2 + 1.6), .7, ir)              # back standard
        F.tube(S, (x, SH + 5.5, -D / 2 + .9), (x, SH + 5.8, D / 2 - .6), .6, ir)        # arm
        F.tube(S, (x, SH, -D / 2 + 1.4), (x, SH + 5.5, -D / 2 + .9), .6, ir)            # arm post
        Pp.sphere(S, F.p((x, SH + 5.6, -D / 2 + .7)), .95, ir)                         # scroll end of the arm
        F.tube(S, (x, 1.6, -D / 2 + .8), (x, 1.6, D / 2 - .4), .45, ir)                 # stretcher
    for i in range(4):                                                                 # seat slats
        z = -D / 2 + 1.0 + i * 2.75
        F.obox(S, (0, SH + .55, z), (L / 2, .55, 1.1), {'*': wood, 'right': Pp.endgrain('#8E5E3A', 3), 'left': Pp.endgrain('#8E5E3A', 3)})
    for k, h in enumerate((SH + 4.2, SH + 7.0, SH + 9.8)):                             # back slats on the standards
        t = (h - SH) / 12
        z = D / 2 - 1.2 + 2.8 * t + .8
        F.obox(S, (0, h, z), (L / 2 - .6, 1.05, .5), wood, ax=((1, 0, 0), (0, np.cos(.23), np.sin(.23)), (0, -np.sin(.23), np.cos(.23))))


def bench_log():
    """a split log laid flat side up on two short stumps"""
    R = 5.6
    for x in (-L / 2 + 7, L / 2 - 7):
        c = F.p((x, 0, 0))
        S.cylinder(c[0], c[2], 4.2, 0, SH - R * .55, Pp.bark('#5C4C3C', seed=31 + int(x)))
        S.disk(c[0], SH - R * .55, c[2], 4.2, Pp.endgrain('#B88D62', 32))
    yc = SH - R * .55 + R                         # the log's axis, the flat face just above
    lg = Pp.bark('#665443', seed=35)
    def half(u, v):                              # u = along the log, v = angle (the round half below)
        x = -L / 2 + u; a = v
        r = R * (1 + .03 * np.sin(u * .4))
        return np.stack([x, yc - .3 * R - r * np.sin(a) * .9, r * np.cos(a)], -1)
    F.param(S, half, (0, L), (0, np.pi), lambda u, v: lg(v * R, u))
    top = Pp.hardwood('#B48C64', seed=36, silver=.3, cracks=1.0)
    F.obox(S, (0, yc - .3 * R + .2, 0), (L / 2, .2, R * .98), {'top': top, '*': top})
    for sx in (-1, 1):                           # end grain of the half log
        e = Pp.endgrain('#B88D62', 37)
        def endp(u, v, sx=sx):
            a = v; r = u
            return np.stack([np.full_like(u, sx * L / 2), yc - .3 * R - r * np.sin(a) * .9, r * np.cos(a)], -1)
        F.param(S, endp, (0, R), (0, np.pi), lambda u, v: e(u, v * u))


def bench_slab():
    """national-park style: one thick weathered hardwood slab on two chunky splayed leg frames, no back"""
    wood = Pp.hardwood('#8C7A64', seed=41, silver=.55, cracks=1.0)
    end = Pp.endgrain('#9C8468', 42)
    F.obox(S, (0, SH - 1.4, 0), (L / 2, 1.4, D / 2 + .3), {'*': wood, 'right': end, 'left': end})
    for x in (-L / 2 + 6, L / 2 - 6):
        for z in (-D / 2 + 1.6, D / 2 - 1.6):
            sp = np.sign(z) * .12
            F.obox(S, (x, (SH - 2.8) / 2, z + sp * 4), (1.4, (SH - 2.8) / 2 + .02, 1.4), {'*': Pp.hardwood('#7E6C58', seed=43 + int(z), silver=.5), 'top': end},
                   ax=((1, 0, 0), (0, np.cos(sp), -np.sin(sp)), (0, np.sin(sp), np.cos(sp))))
        F.obox(S, (x, 3.2, 0), (1.0, .9, D / 2 - .4), wood)                                # cross rail
        for z in (-D / 2 + 1.6, D / 2 - 1.6):                                             # coach bolts
            Pp.sphere(S, F.p((x - 1.45, 3.2, z * .85)), .35, Pp.iron('#3A3836'), scale=(.4, 1, 1))


def bench_stone():
    """two rough sandstone blocks carrying a thick timber seat"""
    for x, sd in ((-L / 2 + 6, 51), (L / 2 - 6, 52)):
        st = Pp.sandstone('#BFA27C', seed=sd)
        F.obox(S, (x, (SH - 2.2) / 2, 0), (4.6, (SH - 2.2) / 2, D / 2 + .8), st)
    wood = Pp.hardwood('#94704C', seed=53, silver=.3, cracks=.8)
    end = Pp.endgrain('#A9805A', 54)
    F.obox(S, (0, SH - 1.1, 0), (L / 2 + 1, 1.1, D / 2), {'*': wood, 'right': end, 'left': end})


BUILD = {'bench_iron': bench_iron, 'bench_log': bench_log, 'bench_slab': bench_slab, 'bench_stone': bench_stone}
try:
    import props_more
    BUILD.update(props_more.builders(S, F, Pp))
except ImportError:
    pass
BUILD[NAME]()
img = S.render(out_ppu=PPU // 2, edge=.26)
img.save(OUT + '.png')
json.dump({'anchor': S.anchor(PPU // 2), 'ppu': PPU // 2, 'size': img.size}, open(OUT + '.json', 'w'))
print(OUT, img.size)
