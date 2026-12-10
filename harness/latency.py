"""Mean run and per-stage latency (seconds) from the app's traces, per label.

    python harness/latency.py <label> [<label> ...] [--cases c01,c02]

Reads results/<label>/summary.csv for the run ids, then <app>/traces/<run_id>.json
(`duration_sec` per stage and for the whole run). Only runs whose trace exists are counted;
the count is printed. A skipped stage (e.g. verify with VERIFICATION_ENABLED=false) counts as 0 s.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

EVAL_ROOT = Path(__file__).resolve().parent.parent
APP = EVAL_ROOT.parent / "Retell"
STAGES = ["transcribe", "guard_checks", "guard_topic", "classify_fillers", "delivery_metrics",
          "content_check", "verify", "structure_feedback", "compose_feedback", "schedule_next"]


def label_latency(label, cases):
    rows = list(csv.DictReader(open(EVAL_ROOT / "results" / label / "summary.csv", encoding="utf-8")))
    totals, stages, n, missing = [], {s: [] for s in STAGES}, 0, []
    for r in rows:
        if cases and r["case_id"] not in cases:
            continue
        p = APP / "traces" / f"{r['run_id']}.json"
        if not p.is_file():
            missing.append(r["run_id"])
            continue
        t = json.loads(p.read_text(encoding="utf-8"))
        n += 1
        totals.append(t.get("duration_sec") or 0.0)
        got = {s["stage"]: (s.get("duration_sec") or 0.0) for s in t["stages"]}
        for s in STAGES:
            stages[s].append(got.get(s, 0.0))
    mean = lambda xs: sum(xs) / len(xs) if xs else None
    return n, missing, mean(totals), {s: mean(v) for s, v in stages.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("labels", nargs="+")
    ap.add_argument("--cases")
    a = ap.parse_args()
    cases = set(a.cases.split(",")) if a.cases else None
    res = {l: label_latency(l, cases) for l in a.labels}
    print(f"| Stage (mean s) | " + " | ".join(f"`{l}`" for l in a.labels) + " |")
    print("|---|" + "---|" * len(a.labels))
    print("| Runs counted | " + " | ".join(str(res[l][0]) for l in a.labels) + " |")
    print("| **Total run** | " + " | ".join(f"**{res[l][2]:.2f}**" for l in a.labels) + " |")
    for s in STAGES:
        print(f"| {s} | " + " | ".join(f"{res[l][3][s]:.2f}" for l in a.labels) + " |")
    for l in a.labels:
        if res[l][1]:
            print(f"\n{l}: no trace for {res[l][1]}", file=sys.stderr)


if __name__ == "__main__":
    main()
