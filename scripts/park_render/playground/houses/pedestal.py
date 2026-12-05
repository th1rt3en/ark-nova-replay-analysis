# ------------------------------------------------------------------------------------------------ the bush cabin in the fork
WOOD_SLAB, WOOD_DECK, IRON = hexc('#8C765A'), hexc('#A08060'), hexc('#A8483A')
deck_y = 84
boxf(-46, deck_y - 3, -66, 82, 3, 50, lambda u, v: planks_tex(u, v, WOOD_DECK * .8, 4, 'u', 3, False),
     tex_top=lambda u, v: planks_tex(u, v, WOOD_DECK, 3.6, 'u', 5, True))
for (x, z) in ((-44, -64), (34, -64)):
    beam((x, 0, z), (x, deck_y - 3, z), 2.0, '#7A6248', 950 + x)
    beam((x, 22, z), (x * .4 + 6, deck_y - 4, z + 22), 1.2, '#7A6248', 960 + x)
# cabin: timber slabs, a door, a window with a shutter, a gable of corrugated iron
cx0, cx1, cz0, cz1, ch = -40, 6, -58, -26, 30
def wall_front(u, v):
    c = planks_tex(u, v, WOOD_SLAB, 3.4, 'v', 7)
    door = (np.abs(u - 12) < 5.2) & (v < 21); win = (np.abs(u - 33) < 5) & (np.abs(v - 18) < 4.6)
    dp = planks_tex(u, v, hexc('#4A7A68'), 2.6, 'v', 17, False)
    zb = ((np.abs(v - 4) < .8) | (np.abs(v - 17) < .8) | (np.abs((v - 4) - (u - 7) * 13 / 10) < 1.0) & (v > 4) & (v < 17)) & door
    dp = np.where(zb[..., None], dp * 1.18, dp)
    knob = (np.hypot(u - 15.3, v - 10) < .7)
    c = np.where(door[..., None], dp, c); c = np.where(knob[..., None], hexc('#D8B048')[None, None], c)
    c = np.where(win[..., None], hexc('#30413E')[None, None] + .12 * (np.abs(u - 33) + np.abs(v - 18) < 2.2)[..., None], c)
    fr = ((np.abs(np.abs(u - 33) - 5) < .7) & (np.abs(v - 18) < 5.3)) | ((np.abs(np.abs(v - 18) - 4.6) < .7) & (np.abs(u - 33) < 5.7)) | (np.abs(u - 33) < .35) & (np.abs(v - 18) < 4.6)
    fr = fr | (((np.abs(u - 6.8) < .8) | (np.abs(u - 17.2) < .8)) & (v < 21.6)) | ((np.abs(v - 21.3) < .7) & (np.abs(u - 12) < 6))
    return np.where(fr[..., None], hexc('#E4DAC4')[None, None] * (.95 + .08 * nse(u, v, 3)[..., None]), c)
face([(cx0, deck_y, cz0), (cx1, deck_y, cz0), (cx1, deck_y + ch, cz0), (cx0, deck_y + ch, cz0)], wall_front, ao_low=.25)
face([(cx1, deck_y, cz0), (cx1, deck_y, cz1), (cx1, deck_y + ch, cz1), (cx1, deck_y + ch, cz0)], lambda u, v: planks_tex(u, v, WOOD_SLAB, 3.4, 'v', 9), ao_low=.25)
face([(cx1, deck_y + ch, cz0), (cx1, deck_y + ch, cz1), (cx1, deck_y + ch + 14, (cz0 + cz1) / 2)], lambda u, v: planks_tex(u, v, WOOD_SLAB * .95, 3.4, 'v', 11), tri_=True)
ov = 4
face([(cx0 - ov, deck_y + ch - 2, cz0 - ov), (cx1 + ov, deck_y + ch - 2, cz0 - ov), (cx1 + ov, deck_y + ch + 14, (cz0 + cz1) / 2), (cx0 - ov, deck_y + ch + 14, (cz0 + cz1) / 2)], lambda u, v: iron_tex(u, v, IRON))
face([(cx0 - ov, deck_y + ch + 14, (cz0 + cz1) / 2), (cx1 + ov, deck_y + ch + 14, (cz0 + cz1) / 2), (cx1 + ov, deck_y + ch - 2, cz1 + ov), (cx0 - ov, deck_y + ch - 2, cz1 + ov)], lambda u, v: iron_tex(u, v, IRON * .9))
beam((cx0 - ov, deck_y + ch + 14.6, (cz0 + cz1) / 2), (cx1 + ov, deck_y + ch + 14.6, (cz0 + cz1) / 2), .9, '#6E6A64', 970)
beam((33, deck_y - 1, -52), (33, deck_y + 34, -52), .5, '#5E5A54', 975)                                         # a flag pole and its pennant
face([(33, deck_y + 34, -52), (44, deck_y + 31, -52), (33, deck_y + 28, -52)], lambda u, v: hexc('#E9662A')[None, None] * (.9 + .1 * nse(u, v, 2))[..., None] * np.ones(u.shape + (3,)), tri_=True, edge=.3)
# veranda rail on the front and right
GAP = (-35, -21)                                                                  # the opening in the rail above the ladder
for x in [x for x in np.linspace(-44, 34, 14) if not GAP[0] + .5 < x < GAP[1] - .5] + list(GAP):
    beam((x, deck_y, -65), (x, deck_y + 10, -65), .55 if x not in GAP else .8, '#7A6248', 980 + int(x))
beam((-44, deck_y + 10, -65), (GAP[0], deck_y + 10, -65), .85, '#7A6248', 990)
beam((GAP[1], deck_y + 10, -65), (34, deck_y + 10, -65), .85, '#7A6248', 991)
for z in np.linspace(-64, -18, 8): beam((35, deck_y, z), (35, deck_y + 10, z), .55, '#7A6248', 1000 + int(z))
beam((35, deck_y + 10, -65), (35, deck_y + 10, -18), .85, '#7A6248', 1010)
wy = deck_y + 18
for x0_ in (-7 - 5 - 4.6, -7 + 5):                                               # shutters, folded back
    face([(x0_, wy - 5, cz0 - .4), (x0_ + 4.6, wy - 5, cz0 - .4), (x0_ + 4.6, wy + 5, cz0 - .4), (x0_, wy - 5 + 10, cz0 - .4)],
         lambda u, v: planks_tex(u, v, hexc(TEAL), 1.5, 'v', 23, False) * (1 - .25 * (np.abs(v - 5) < .5))[..., None])
boxf(-13.5, wy - 7.6, cz0 - 3.4, 13, 2.6, 3.2, lambda u, v: planks_tex(u, v, hexc(TEAL) * .9, 1.3, 'u', 25, False))   # the window box
for i in range(16):
    x_ = -13 + 12 * rng.random(); z_ = cz0 - 3 + 2.6 * rng.random()
    dot((x_, wy - 4.6 + rng.random() * 1.4, z_), rng.uniform(.6, .95), ['#C8402E', '#E9A23A', '#F2EDE0', '#D45A7A'][i % 4])
for i in range(10): dot((-13 + 12 * rng.random(), wy - 5.2, cz0 - 3 + 2.6 * rng.random()), .7, '#3E6A34')
# barge boards and fascia, a ridge finial
mid_z = (cz0 + cz1) / 2; ry = deck_y + ch + 14
beam((cx0 - ov, deck_y + ch - 2.6, cz0 - ov - .3), (cx1 + ov, deck_y + ch - 2.6, cz0 - ov - .3), .75, '#E6DCC6', 1101)
beam((cx1 + ov + .3, deck_y + ch - 2.2, cz0 - ov), (cx1 + ov + .3, ry + .6, mid_z), .8, TEAL, 1102)
beam((cx1 + ov + .3, ry + .6, mid_z), (cx1 + ov + .3, deck_y + ch - 2.2, cz1 + ov), .8, TEAL, 1103)
beam((cx1 + ov + .3, ry, mid_z), (cx1 + ov + .3, ry + 5, mid_z), .55, TEAL, 1104); dot((cx1 + ov + .3, ry + 5.6, mid_z), .9, '#D8B048')
# a stove pipe through the roof with its cap and a wisp of smoke
py_ = deck_y + ch - 2 + (-50 - (cz0 - ov)) / (mid_z - (cz0 - ov)) * 16
beam((cx0 + 9, py_ - 1, -50), (cx0 + 9, py_ + 11, -50), 1.2, '#6E6A64', 1105)
face([(cx0 + 6.4, py_ + 11, -52.6), (cx0 + 11.6, py_ + 11, -52.6), (cx0 + 11.6, py_ + 13, -50), (cx0 + 6.4, py_ + 13, -50)], lambda u, v: hexc('#5A5650')[None, None] * np.ones(u.shape + (3,)))
# a lantern by the door
rope((-22, deck_y + 27, cz0 - 3), (-22, deck_y + 24.5, cz0 - 3), .25)
boxf(-23.4, deck_y + 20.5, cz0 - 4.4, 2.8, 4, 2.8, lambda u, v: hexc('#F4CC66')[None, None] * (1.05 + .15 * nse(u, v, 3)[..., None]) * np.ones(u.shape + (3,)))
beam((-25, deck_y + 27, cz0 - .2), (-22, deck_y + 27, cz0 - 3), .3, '#3A3632', 1106)
# bunting along the veranda rail
bt = catenary((GAP[1], deck_y + 13, -65.4), (34, deck_y + 13, -65.4), 3.5, 22) + catenary((-44, deck_y + 13, -65.4), (GAP[0], deck_y + 13, -65.4), 1.2, 8)
for seg in (bt[:22], bt[22:]):
    for a_, b_ in zip(seg[:-1], seg[1:]): rope(a_, b_, .22)
for i in [i for i in range(1, 30, 2) if i not in (21, 22)]:
    p_ = bt[i]; col_ = ['#E9662A', '#F6CF3C', '#3E9A55', '#6FB3C9', '#C8402E'][(i // 2) % 5]
    face([p_ + [-1.6, 0, 0], p_ + [1.6, 0, 0], p_ + [0, -3.6, 0]], lambda u, v, c=col_: hexc(c)[None, None] * (.92 + .1 * nse(u, v, 3)[..., None]) * np.ones(u.shape + (3,)), tri_=True, edge=.25)
# a bucket on a rope over a pulley arm at the front right corner
beam((34, deck_y + 9, -64), (46, deck_y + 20, -72), .9, '#7A6248', 1107)
dot((46, deck_y + 20, -72), 1.4, '#5E5A54')
rope((46, deck_y + 19, -72), (46, 38, -72), .3)
face([(43.2, 30, -73), (48.8, 30, -73), (49.6, 37, -73), (42.4, 37, -73)], lambda u, v: hexc('#9AA0A6')[None, None] * (.8 + .3 * (u / 6)[..., None]) * (1 - .3 * (np.abs(v - 5) < .4))[..., None])
beam((42.4, 37, -73), (49.6, 37, -73), .35, '#6A7076', 1108)
# the ladder up from the lawn (through a gap in the rail at the left)
for x in (-33, -23): beam((x, 0, -84), (x, deck_y + 9, -66 + 1.9), .9, '#8A6E50', 1020 + x)           # the stiles reach up past the deck as hand holds
for k in range(1, 12):
    t = k / 12; beam((-33, deck_y * t, -84 + 18 * t), (-23, deck_y * t, -84 + 18 * t), .6, '#8A6E50', 1030 + k)


def HOUSE_SHADOW(d, G):
    for (x, z) in ((-44, -64), (34, -64)):
        for yy in np.linspace(0, deck_y, 12):
            g = np.array([x, yy, z]) - G * yy; X, Y = scr(g); d.ellipse((X - 2 * K, Y - K, X + 2 * K, Y + K), fill=110)
    deck = [np.array(p, float) for p in ((-46, deck_y, -66), (36, deck_y, -66), (36, deck_y, -16), (-46, deck_y, -16))]
    d.polygon([tuple(scr(p - G * p[1])) for p in deck], fill=120)
