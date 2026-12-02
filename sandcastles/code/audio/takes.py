"""Source-time edits in seconds. All passages play at their recorded speed."""

# Each layer starts just ahead of the first pressure transient. contact identifies the
# microphone onset precisely, so pre-contact room sound can extend across frame zero.
PACKED = ('481107', 7.114, 7.1295, 7.290)
FLOORS = {
    'marble':  ('805572',     .258, .2686, .416, -4.3),
    'slate':   ('801969',     0.000, 0.000, .119, -3.5),
    'oak':     ('525102',     0.000, 0.002, 0.198, -3.4),
    'ceramic': ('128618',     0.633, 0.648, 0.789, -3.3),
    'terrazzo':('concrete1108',0.154, 0.169, 0.205, -3.8),
}
# Ten separate hand-to-plastic contacts, paired by the size and weight of the pat.
PATS = [
    [('801822', .1038), ('210260', 1.1599)],
    [('210260', 4.1859), ('801822', 2.2816)],
    [('210260', 5.3799), ('210260', 2.3329)],
    [('801822', 6.3694), ('210260', 4.7769)],
    [('210260', .5409), ('801822', 4.0150)],
]
# Ten wood-on-plastic attacks from a wooden spoon in a plastic bowl. Each cut
# ends before the utensil starts its next motion. v7 introduces the brush-back taps.
WOOD_PATS = [
    [(8.589,.085), (.133,.071)],
    [(11.934,.082), (18.310,.068)],
    [(12.559,.081), (22.751,.070)],
    [(20.479,.084), (23.324,.069)],
    [(15.080,.080), (7.141,.070)],
]
# A real bucket being touched and picked up. Short quiet handling details for lift / turn.
HANDLING = [2.015, 5.100, 7.915, 9.010, 12.947, 15.015, 23.715, 29.463, 32.912, 36.260]
# Positions within five different sand-to-plastic pours.
POURS = [5.34, 8.42, 11.62, 20.42, 32.83]
# The pressure at the rim as each load spills. Five quiet, separate passages of
# real debris swept into a dustpan follow the falling sand's measured flow.
RIM_SWEEPS = [(1.105,1.395), (2.93,3.32), (3.625,3.98), (4.58,4.785), (4.945,5.155)]
# Five separate returns of the same small hand brush and dustpan, across the
# filled plastic rim after the last grains have landed.
STRIKE_SWEEPS = [(5.19,5.60), (4.18,4.44), (2.54,2.89), (3.33,3.62), (4.01,4.175)]

# Five stations x two arcs, push, flick, strike-off. Long concrete takes carry a
# continuous bristle rasp; fast passes use the actual short strokes from the mic.
STROKE_NAMES = ('sweep1', 'sweep2', 'push', 'flick', 'level')
BRUSH = [
    [('broom0024',.32,1.09), ('broom0024',1.68,2.43), ('138067',7.74,8.34), ('379278',2.25,2.52), ('brushconcrete1107',3.65,3.85)],
    [('broom0024',2.95,3.73), ('379278',1.50,2.15), ('broom0024',4.43,5.12), ('brushconcrete1107',6.35,6.75), ('379278',4.18,4.44)],
    [('802724',2.48,3.32), ('241351',7.69,8.31), ('802724',9.69,10.58), ('brushwood1106',1.54,1.845), ('brushwood1106',7.275,7.53)],
    [('138067',20.38,21.14), ('138067',9.57,10.23), ('138067',6.61,7.22), ('138067',2.495,2.79), ('138067',11.21,11.50)],
    [('broom0024',5.57,6.31), ('broom0024',6.84,7.38), ('108276',25.71,26.58), ('brushconcrete1107',8.50,8.88), ('brushconcrete1107',10.65,11.05)],
]
# Each action gets a different recorded sweep of dirt or sidewalk dust and stones.
# The local floor brush gives the stroke its full length as the camera crosses the floor.
DEBRIS = [
    [('831439',.22,.56),('379164',1.50,1.98),('831439',1.74,2.10),('379164',.08,.38),('831439',5.07,5.30)],
    [('379164',3.16,3.55),('831439',2.64,2.96),('831439',4.24,4.65),('831439',5.68,5.95),('379164',2.40,2.72)],
    [('831439',.99,1.32),('831439',3.47,3.80),('379164',5.68,6.08),('379164',6.48,6.80),('831439',8.81,9.00)],
    [('831439',6.40,6.74),('379164',3.98,4.33),('831439',10.29,10.76),('831439',7.26,7.53),('379164',8.13,8.44)],
    [('831439',9.32,9.65),('379164',7.27,7.64),('831439',11.34,11.83),('379164',.83,1.12),('831439',8.13,8.37)],
]
# Distinct strokes of real sand sliding on a hard surface, beneath the bristle recording.
SAND_MOVES = [
    [3.42, 11.44, 18.15, 6.22, 30.60], [19.13,21.02,27.95,8.18,35.41],
    [45.2,46.9,48.2,31.45,43.9], [50.1,51.65,53.3,37.22,44.02],
    [54.55,56.1,57.93,58.97,62.2],
]
GRAINS = {
    'slate': ('199325',[.118,.285,.494,.658,1.11,1.558,2.296,2.612,4.47,4.81,5.230,5.936]),
    'oak': ('199334',[.221,.407,.58,.745,.852,.980,1.11,1.214,2.10,2.24,2.39,3.116]),
    'hard': ('364999',[.097,.207,.388,2.00,2.57,3.44,4.32,5.44,6.23,7.00,7.87,8.36,
                       8.69,8.97,9.15,10.97,13.20,15.3,16.67,17.07]),
}

# Revision. Positions are the audible portions of separate recorded movements.
# The plastic rim and wet sand contribute different friction during each turn.
TWIST_SHELL = [(1.06,1.72),(3.64,6.31),(8.11,8.95),(11.72,14.08),(14.59,16.36)]
TWIST_SAND = [(.30,.49),(.69,.96),(1.31,1.49),(1.79,1.98),(2.16,2.50)]
WET_RELEASES = [
    (1.26,2.47,3.12,4.14,5.97,6.77,7.97,9.68),
    (10.37,11.56,12.43,14.35,15.12,16.01,17.83,19.96),
    (23.15,24.82,27.20,28.47,30.69,32.66,34.29,35.41),
    (36.73,37.65,40.98,41.86,43.0,43.92,46.01,48.54),
    (49.59,50.67,53.79,55.93,58.51,59.74,60.68,61.94),
]
SAND_ON_SAND = [11.25,16.80,23.35,28.35,46.0]
CHIP_GRAINS = {
    **GRAINS,
    'marble': ('199331',[.58,1.23,1.72,2.65,3.194,3.582,3.904,4.217,4.446,5.523,6.019,7.663]),
    'ceramic': ('199355',[.129,.999,1.761,2.533,6.300,8.065,15.001,15.229,15.453,18.651,20.018]),
}
