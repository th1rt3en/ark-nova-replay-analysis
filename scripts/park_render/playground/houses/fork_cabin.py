# The Fork Cabin (the shipped tree house since 26 November 2026): a slab cabin wedged in the main fork (its floor on the collar, the limbs rising round it and behind
#    it), weathered iron gable roof with teal barge boards and a stove pipe, shutters, a window box, a side window; a small
#    landing on knee braces bolted into the trunk; a haul bucket on a pulley from the right limb; a rope ladder; bunting to
#    the left limb; a pennant
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'houses', '_common.py')).read())
HOUSE_SHIFT = -70
fy = 97; cx0, cx1, cz0, cz1, ch = -14, 22, -16, 4, 20
dx0, dx1, dz0, dz1 = -22, 34, -30, 6
deck(dx0, dx1, dz0, dz1, fy, th=3)
beam((dx0, fy - 3.4, dz0 - .2), (dx1, fy - 3.4, dz0 - .2), 1.4, '#6E5840', 1499)                   # the front bearer
for (x, z) in ((-19, -28), (31, -28)):                                           # knee braces into the trunk, bolted
    p, q = np.array([x, fy - 3, z], float), np.array([x * .35 + 3, fy - 28, -19], float)
    beam(p, q, 1.5, '#7A6248', 1500 + x); dot(q + [0, 1.5, -1.2], .8, '#4A4844')
FW = ((cx0 + cx1) / 2, fy + ch / 2, cz0)
face([(cx0, fy, cz0), (cx1, fy, cz0), (cx1, fy + ch, cz0), (cx0, fy + ch, cz0)],
     wall_tex(WOOD_SLAB, 7, doors=[(8, 9.5, 16, TEAL)], wins=[(27, 11.5, 9, 7.5)]), ao_low=.3)
face([(cx1, fy, cz0), (cx1, fy, cz1), (cx1, fy + ch, cz1), (cx1, fy + ch, cz0)], wall_tex(WOOD_SLAB * .93, 9, wins=[(10, 12, 6, 6)]), ao_low=.3)
shutters(cx0 + 27 - 4.5, cx0 + 27 + 4.5, fy + 11.5, 7.5, cz0, wc=FW)
flowerbox(cx0 + 21.5, cx0 + 32.5, fy + 7.2, cz0, wc=FW)
lantern((cx0 + 15, fy + 18, cz0 - 2.5), wc=FW)
gable_roof(cx0, cx1, cz0, cz1, fy + ch, 10, 3.5)
beam((cx0 - 3.5, fy + ch - 2, cz0 - 3.8), (cx1 + 3.5, fy + ch - 2, cz0 - 3.8), .7, '#E6DCC6', 1530)         # fascia
ry = fy + ch + 10; mz = (cz0 + cz1) / 2
beam((cx1 + 3.8, ry, mz), (cx1 + 3.8, ry + 5, mz), .5, TEAL, 1531); dot((cx1 + 3.8, ry + 5.6, mz), .9, '#D8B048')
py_ = fy + ch - 1.5 + 10 * (-9 - (cz0 - 3.5)) / (mz - (cz0 - 3.5))
beam((cx0 + 8, py_ - 1, -9), (cx0 + 8, py_ + 10, -9), 1.2, '#6E6A64', 1532)
face([(cx0 + 5.5, py_ + 10, -11.5), (cx0 + 10.5, py_ + 10, -11.5), (cx0 + 10.5, py_ + 12, -9), (cx0 + 5.5, py_ + 12, -9)], solid('#5A5650'))
# rails: the front with a gap for the ladder, the right side
rail_line((dx0, fy, dz0), (3, fy, dz0), 6, 8, .45, 1600); rail_line((15, fy, dz0), (dx1, fy, dz0), 5, 8, .45, 1650)
rail_line((dx1, fy, dz0), (dx1, fy, dz1), 8, 8, .45, 1620)
for x in (3, 15): beam((x, fy, dz0), (x, fy + 10, dz0), .8, '#7A6248', 1660 + x)
rope_ladder(6, 12, dz0 - .5, fy - 1, 0, sway=-1.5)
# bunting from the cabin's left eave out to the left limb, a pennant at the right front corner
bunting((cx0 - 3.5, fy + ch - 2.5, cz0 - 3.8), (-34, 121, 2), 3.5, 14)
beam((dx1 - 2, fy, dz0 + 2), (dx1 - 2, fy + 34, dz0 + 2), .45, '#5E5A54', 975)
face([(dx1 - 2, fy + 34, dz0 + 2), (dx1 + 9, fy + 31, dz0 + 2), (dx1 - 2, fy + 28, dz0 + 2)], solid('#E9662A'), tri_=True, edge=.3)
# a haul bucket on a pulley from the right limb, its rope down to a peg on the lawn
pul = np.array([77.0, 105, -12])
dot(pul, 1.6, '#5E5A54'); beam(pul + [0, 1.6, 0], pul + [-1, 5, 3], .5, '#5E5A54', 1670)
rope(pul + [1.4, 0, 0], (78.4, 46, -12), .3); rope(pul + [-1.4, 0, 0], (75.6, 0, -12), .3)
face([(75.4, 38, -13), (81.4, 38, -13), (82.2, 45.5, -13), (74.6, 45.5, -13)], lambda u, v: hexc('#9AA0A6')[None, None] * (.8 + .3 * (u / 6)[..., None]) * (1 - .3 * (np.abs(v - 5.5) < .4))[..., None])
beam((74.6, 45.5, -13), (82.2, 45.5, -13), .35, '#6A7076', 1671)
def HOUSE_SHADOW(d, G):
    deckp = [np.array(p, float) for p in ((dx0, fy, dz0), (dx1, fy, dz0), (dx1, fy, dz1), (dx0, fy, dz1))]
    d.polygon([tuple(scr(p - G * p[1])) for p in deckp], fill=95)
    cab = [np.array(p, float) for p in ((cx0 - 3, fy + ch + 10, cz0 - 3), (cx1 + 3, fy + ch + 10, cz0 - 3), (cx1 + 3, fy + ch + 10, cz1 + 3), (cx0 - 3, fy + ch + 10, cz1 + 3))]
    d.polygon([tuple(scr(p - G * p[1])) for p in cab], fill=70)
