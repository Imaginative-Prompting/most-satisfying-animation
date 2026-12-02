"""
Shared scene specification for "First Impression" (Vintage Cast-Iron Platen Letterpress).
Owned by loop4-agy-lead. Read-only contract for loop4-agy-b, loop4-agy-c, loop4-agy-d.
All spatial units in meters (Blender Z-up, right-handed). All timings in seconds.
"""

# ---------------------------------------------------------------------------
# TIMING & LOOP CONTRACT
# ---------------------------------------------------------------------------
LOOP_DURATION_S = 14.0
BASE_FPS = 30          # Animation evaluated cleanly in seconds; supports 30 or 60 fps
# Exact keyframe beat timestamps (seconds in [0.0, 14.0))
BEATS = {
    "roller_down_start":   0.00,   # Rollers already descending smoothly from ink disc
    "roller_plate_enter":  0.45,   # Rollers contact upper edge of copper relief plate
    "roller_bottom_turn":  2.20,   # Soft spring turnaround at bottom of plate
    "roller_plate_exit":   3.35,   # Rollers clear top edge of copper plate
    "ink_disc_ratchet":    3.30,   # Brass pawl clicks, ink disc advances 30 deg (3.30 -> 3.85)
    "ink_disc_stop":       3.85,
    "platen_close_start":  4.05,   # Heavy platen begins swinging up toward type bed
    "impression_impact":   5.75,   # SINGLE-FRAME CLIMAX: toggle lock THUMP & full tonnage!
    "impression_hold_end": 6.15,   # End of 0.40s held dwell
    "peel_release":        6.20,   # Crisp sticky ink-paper release as platen cracks open
    "platen_open_rest":    7.45,   # Platen reaches full open rest in golden raking light
    "payoff_hold_peak":    7.80,   # Hero Look Frame & camera breathing peak!
    "payoff_hold_end":     8.65,   # End of calm admiration hold
    "deliv_grip_close":    9.05,   # Brass delivery gripper closes on printed card (*tck*)
    "deliv_lift_peak":     9.90,   # Card arcs through golden sunbeam (light grazes 3D deboss)
    "deliv_stack_seat":   10.70,   # Printed card settles dead flush on right delivery stack
    "feed_grip_lift":     11.25,   # Brass feed gripper lifts blank card from left tray
    "feed_drop_platen":   12.45,   # Blank card placed 12mm above pins on open platen
    "gauge_pin_seat":     12.95,   # SINGLE-FRAME FIT: blank card kisses brass gauge pins (*tck*)
    "feed_grip_park":     13.45,   # Feed gripper smoothly parked
    "roller_wrap_start":  13.50,   # Rollers begin smooth descent into wrap -> 0.00s
}

# ---------------------------------------------------------------------------
# SPATIAL LAYOUT CONTRACT (meters, Z=0 is top surface of oak workbench)
# ---------------------------------------------------------------------------
BENCH = {
    "top_z": 0.000,
    "width_x": 2.20,     # X in [-1.10, +1.10]
    "depth_y": 1.10,     # Y in [-0.55, +0.55]
    "thickness_z": 0.068,
    "floor_z": -0.82,
}

# Hero press strictly occupies X in [-0.28, +0.28], Y in [-0.26, +0.24], Z in [0.00, 0.56]
# Environment props MUST stay outside this hero clearance envelope!
HERO_CLEARANCE = {
    "x_min": -0.30, "x_max": 0.30,
    "y_min": -0.28, "y_max": 0.26,
    "z_min":  0.00, "z_max": 0.60,
}

PRESS = {
    "origin": (0.0, 0.0, 0.0),
    "bed_center": (0.0, 0.025, 0.255),        # Copper relief plate center (reclined 12 deg back)
    "bed_tilt_deg": 12.0,
    "ink_disc_center": (0.0, 0.075, 0.455),   # Circular cast-iron ink disc (radius 0.135m)
    "ink_disc_radius": 0.135,
    "ink_disc_tilt_deg": 34.0,
    "platen_hinge": (0.0, -0.045, 0.095),
    "platen_open_center": (0.0, -0.145, 0.215),  # Hero card center when platen is open (CAMERA FOCUS TARGET!)
    "flywheel_center": (0.225, 0.035, 0.220),
    "flywheel_radius": 0.175,
    "card_w": 0.140,       # 140 mm wide (X)
    "card_h": 0.100,       # 100 mm tall
    "card_t": 0.00075,     # 0.75 mm thick 600gsm cotton rag cardstock
    "feed_tray_center": (-0.235, -0.145, 0.000),   # Left blank input spring box
    "deliv_tray_center": (0.235, -0.145, 0.000),   # Right finished delivery spring box
    "stack_top_z": 0.072,                          # Constant height of top card in both trays!
}

# Room bounds for environment module (loop4-agy-c)
ROOM = {
    "window_wall_x": -1.55,    # Tall sunlit multipane window on -X wall!
    "back_wall_y":    1.25,    # Aged plaster & brick + oak California job-case cabinet
    "right_wall_x":   2.20,
    "ceiling_z":      2.65,
}

# ---------------------------------------------------------------------------
# DELIBERATE COLOR PALETTE (linear-ready sRGB hex reference)
# ---------------------------------------------------------------------------
PALETTE = {
    "cast_iron_dark":   (0.118, 0.129, 0.149),  # #1E2126
    "cast_iron_edge":   (0.245, 0.265, 0.295),  # rubbed pewter wear
    "oiled_oak":        (0.361, 0.231, 0.133),  # #5C3B22
    "cotton_ivory":     (0.949, 0.918, 0.878),  # #F2EAE0
    "slate_shadow":     (0.173, 0.231, 0.302),  # #2C3B4D
    "antique_brass":    (0.773, 0.573, 0.286),  # #C59249
    "etched_copper":    (0.710, 0.404, 0.247),  # #B5673F
    "vermilion_wet":    (0.741, 0.169, 0.118),  # #BD2B1E (highest saturation hero accent!)
    "vermilion_matte":  (0.612, 0.129, 0.090),  # #9C2117
    "enamel_green":     (0.085, 0.195, 0.135),  # vintage workshop lamp shade
}
