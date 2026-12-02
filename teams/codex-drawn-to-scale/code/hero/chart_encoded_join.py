"""Draw the before-and-after join measurements for the process record."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "progress/encoded-join"
before = json.loads((FOLDER / "before.json").read_text())
after = json.loads((FOLDER / "after.json").read_text())
pairs = ["717->718", "718->719", "719->720", "720->1", "1->2", "2->3", "3->4"]
colors = {"Native Blender pixels": "#81929b", "8:42 p.m. master": "#e6a46d", "Delivered MP4": "#7de5c9"}

plot = ['<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="640" viewBox="0 0 1440 640">',
        '<rect width="1440" height="640" fill="#19242b"/>',
        '<g font-family="Helvetica Neue,Arial,sans-serif" fill="#f3f0e6">']


def label(x, y, value, size=19, anchor="start", weight=400, color="#f3f0e6"):
    plot.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
                f'font-weight="{weight}" fill="{color}">{value}</text>')


def line(x1, y1, x2, y2, color, width=1):
    plot.append(f'<path d="M{x1} {y1} L{x2} {y2}" fill="none" stroke="{color}" stroke-width="{width}"/>')


label(60, 68, "Brightness change across the loop point", 40, weight=650)
label(62, 106, "Mean absolute difference between consecutive pictures, measured at full resolution on a 0–255 scale.", 23)
for idx, (name, color) in enumerate(colors.items()):
    x = [62, 400, 630][idx]
    line(x, 147, x+34, 147, color, 4)
    label(x+45, 154, name, 21)

for number, (shape, title) in enumerate([("landscape", "Landscape"), ("portrait", "Portrait")]):
    chart_x = 105 + number * 686
    width, top, bottom, ceiling = 552, 239, 535, 1.3
    label(chart_x, 211, title, 26, weight=650)
    def yy(value):
        return bottom - (bottom - top) * value / ceiling
    xs = [chart_x + i * width / 6 for i in range(7)]
    for value in (0, .3, .6, .9, 1.2):
        y = yy(value)
        line(chart_x, y, chart_x+width, y, "#3d4e56")
        label(chart_x-14, y+6, f"{value:.1f}", 18, anchor="end", color="#b7c0c1")
    line(xs[3], top, xs[3], bottom, "#739189", 2)
    series = [after[shape]["source_png_gray"], before[shape]["decoded_ffmpeg_gray"],
              after[shape]["decoded_ffmpeg_gray"]]
    for color, measurements in zip(colors.values(), series):
        ys = [yy(measurements["steps"][step]) for step in pairs]
        points = " ".join(f"{x:.2f},{y:.2f}" for x,y in zip(xs, ys))
        plot.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="3.5"/>')
        for x,y in zip(xs, ys):
            plot.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{color}"/>')
    for i, (x, step) in enumerate(zip(xs, pairs)):
        label(x, 563, step.replace("->", "→"), 16, anchor="middle",
              weight=700 if i == 3 else 400, color="#e5eee8" if i == 3 else "#b7c0c1")
    old = series[1]["join_over_immediate_neighbor_mean"]
    new = series[2]["join_over_immediate_neighbor_mean"]
    label(chart_x, 611, f"Join relative to its neighbors   {old:.2f}× → {new:.3f}×", 21)
plot.append("</g></svg>")
subprocess.run(["rsvg-convert", "-o", str(FOLDER/"decoded-join.png")],
               input="".join(plot).encode(), check=True)
