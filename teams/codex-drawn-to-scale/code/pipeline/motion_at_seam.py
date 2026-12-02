"""Track visible picture features across the actual decoded movie's cyclic join."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np

from encode import media_info


def gray_frames(movie, indexes, width, height):
    expression = "+".join(f"eq(n\\,{n-1})" for n in sorted(indexes))
    command = ["ffmpeg", "-v", "error", "-i", str(movie), "-map", "0:v:0", "-vf",
               f"select={expression},format=gray", "-fps_mode", "vfr", "-f", "rawvideo", "-"]
    data = np.frombuffer(subprocess.check_output(command), np.uint8).reshape(-1, height, width)
    if len(data) != len(indexes):
        raise ValueError(f"Requested {len(indexes)} seam frames but decoded {len(data)}")
    return dict(zip(sorted(indexes), data))


def track(frames, clock_order):
    first = frames[clock_order[0]]
    corners = cv2.goodFeaturesToTrack(first, maxCorners=3000, qualityLevel=.006, minDistance=8)
    if corners is None:
        raise ValueError("No image features found")
    positions = [corners]
    valid = np.ones(len(corners), dtype=bool)
    params = dict(winSize=(25, 25), maxLevel=3,
                  criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 35, .005))
    for previous, current in zip(clock_order, clock_order[1:]):
        a, b = frames[previous], frames[current]
        here, status, _ = cv2.calcOpticalFlowPyrLK(a, b, positions[-1], None, **params)
        back, reverse_status, _ = cv2.calcOpticalFlowPyrLK(b, a, here, None, **params)
        return_error = np.linalg.norm(positions[-1]-back, axis=2).ravel()
        valid &= status.ravel().astype(bool) & reverse_status.ravel().astype(bool) & (return_error < .3)
        positions.append(here)
    xy = np.stack(positions)[:, valid, 0, :]
    velocities = np.diff(xy, axis=0)
    # Select corners which genuinely move, using only neighboring transitions
    # so a hypothetical discontinuity at the file seam cannot nominate itself.
    speeds = np.linalg.norm(velocities, axis=2)
    neighbors = np.r_[0:2, 3:5]
    active = np.median(speeds[neighbors], axis=0) >= .35
    velocities = velocities[:, active]
    if velocities.shape[1] < 8:
        raise ValueError(f"Only {velocities.shape[1]} reliably moving points near the seam")
    return velocities, int(valid.sum())


def summary(values):
    return {name:round(float(np.percentile(values,p)),4) for name,p in [("median",50),("p90",90),("p99",99)]}


def audit(movie):
    video = next(s for s in media_info(movie)["streams"] if s["codec_type"] == "video")
    n = int(video["nb_frames"])
    order = [n-2,n-1,n,1,2,3]
    frames = gray_frames(movie,order,video["width"],video["height"])
    velocity, all_tracks = track(frames,order)
    speed = np.linalg.norm(velocity, axis=2)
    # Compare the seam's displacement vector with the midpoint of its two
    # immediate neighbors. This checks both the distance and the direction.
    residual = np.linalg.norm(velocity[2]-(velocity[1]+velocity[3])/2, axis=1)
    return {"movie":str(movie), "fps":str(Fraction(video["avg_frame_rate"])),
            "source_resolution":[video["width"],video["height"]], "tracked_through_all_frames":all_tracks,
            "moving_tracks":int(velocity.shape[1]), "motion_selection_px_per_frame":.35,
            "speed_px_per_frame":[{"from":a,"to":b,**summary(v)} for a,b,v in zip(order,order[1:],speed)],
            "seam_velocity_vector_deviation_from_neighbors_px_per_frame":summary(residual)}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=audit(args.movie)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
