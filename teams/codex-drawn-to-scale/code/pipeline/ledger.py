"""Summarize this entry's actual queue holds, including failures and retries."""
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import os
from pathlib import Path
import time


ROOT = Path(__file__).resolve().parents[1]
GPU = Path("gpu.py")
STATE = Path(os.environ.get("GPU_STATE") or GPU.parents[3] / "scratch" / "gpu")
WHO = "os2-r4-codex"


def clock_line(label):
    for line in (ROOT/"START.txt").read_text().splitlines():
        if line.startswith(label+":"):
            local=line.split(":",1)[1].split("(",1)[0].strip().replace(" EST","").replace(" EDT","")
            return datetime.strptime(local,"%a %d %b %Y %H:%M:%S").replace(tzinfo=ZoneInfo("America/New_York")).timestamp()
    raise ValueError(f"No {label} entry in START.txt")


def entry_start():
    return clock_line("Started")


def render_allowance(post_contest=False):
    """Seconds available for this ticket, keeping replay separate from judging."""
    now=time.time()
    deadline=clock_line("Deadline")
    if post_contest:
        if now<=deadline:
            raise RuntimeError("Post-contest reproduction becomes available after the deadline in START.txt")
        return 690
    if now>=deadline:
        raise RuntimeError("The contest deadline has passed; use --reproduce for a new replay job")
    return min(4800-ledger()["seconds"]["loop"]-3,deadline-now-2)


def category(label):
    return "timelapse" if label.lower().startswith("timelapse") else "loop"


def ledger():
    start = entry_start()
    completed = []
    totals = {"loop": 0, "timelapse": 0}
    pending = {}
    path = STATE / "log.jsonl"
    if path.is_file():
        with path.open() as rows:
            for line in rows:
                if WHO not in line:
                    continue
                event = json.loads(line)
                if event.get("who") != WHO or event.get("t", 0) < start:
                    continue
                label = event.get("label", "")
                if label.startswith("reproduce "):
                    continue
                if event["event"] == "start":
                    pending[label] = event
                if event["event"] == "end":
                    begin = pending.pop(label, {})
                    duration = event["took_s"]
                    totals[category(label)] += duration
                    completed.append({"label": label, "kind": event.get("kind"), "at": event["at"], "wait_seconds": begin.get("waited_s"), "held_seconds": duration, "rc": event["rc"]})
    holder_file = STATE / "holder.json"
    if holder_file.exists():
        try:
            h = json.loads(holder_file.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            h = {}
        if h.get("who") == WHO and not h.get("label","").startswith("reproduce "):
            totals[category(h["label"])] += max(0, time.time() - h["since"])
    return {"seconds": totals, "completed": completed}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true")
    args = p.parse_args()
    data = ledger()
    if args.full:
        print(json.dumps(data, indent=2))
    else:
        for key, value in data["seconds"].items():
            print(f"{key}: {value / 60:.2f} minutes held ({value:.0f}s)")
