"""Side-by-side Markdown table of two or three labels (baseline, exp 1, exp 2).

    python harness/compare.py <label1> <label2> [<label3>] [--out notes/comparison.md]
    python harness/compare.py baseline+baseline-m0 exp1-noverify exp2-fillerclf --out notes/comparison.md

A column can join labels with '+' (their cases must not overlap).

Reads results/<label>/scores.json (written by run_eval.py; run `run_eval.py --label X --rescore`
first if the scoring rules changed). A case "passes" a label only if every repeat passed;
"mixed k/n" means some repeats passed. A regression is a case that passed (all repeats) in the
first label and doesn't pass in a later one.
"""

import argparse
import json
import sys
from pathlib import Path

EVAL_ROOT = Path(__file__).resolve().parent.parent
COLUMN_NAMES = ["Baseline", "After exp 1", "After exp 2"]


def load(spec):
    """A column: one label, or several joined with '+' (e.g. baseline+baseline-m0) whose cases don't overlap."""
    merged = {}
    for label in spec.split("+"):
        p = EVAL_ROOT / "results" / label / "scores.json"
        if not p.is_file():
            sys.exit(f"error: {p} not found (run run_eval.py for {label} first)")
        cases = json.loads(p.read_text(encoding="utf-8"))["cases"]
        overlap = set(cases) & set(merged)
        if overlap:
            sys.exit(f"error: {spec}: cases {sorted(overlap)} appear in more than one label")
        merged.update(cases)
    return merged


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def key_metric(case):
    """The metric(s) that the case's pass rule is about, averaged over repeats."""
    rule = {k: v for k, v in (case.get("pass_rule") or {}).items() if v is not None}
    runs = case["runs"]
    parts = []
    if "min_key_point_agreement" in rule or "min_key_point_agreement_lenient" in rule or not rule:
        m = mean([r["kp_agreement"] for r in runs])
        if m is not None:
            parts.append(f"kp {m * 100:.0f}%")
    if "must_flag_wrong_claims" in rule:
        parts.append(f"missed wrong {sum(r['missed_wrong_claims'] for r in runs)}")
    if "max_false_wrong_flags" in rule:
        parts.append(f"false wrong {sum(r['false_wrong_flags'] for r in runs)}")
    if "filler_tolerance" in rule:
        parts.append("filler err " + "/".join(str(r["filler_error"]) for r in runs))
    if "pause_tolerance" in rule:
        parts.append("pause err " + "/".join(str(r["pause_error"]) for r in runs))
    if "wpm_tolerance_pct" in rule:
        parts.append("wpm err " + "/".join(f"{r['wpm_error_pct']:+.0f}%" if r["wpm_error_pct"] is not None else "-"
                                           for r in runs))
    if "pace_flag" in rule:
        parts.append("pace " + "/".join(str(r["pace_flag"]) for r in runs))
    if "max_credited_points" in rule:
        parts.append("credited " + "/".join(str(r["credited_points"]) for r in runs))
    if rule.get("status_must_match") or rule.get("must_have_no_verdicts"):
        sts = sorted({r["status"] for r in runs})
        parts.append("status " + "/".join(sts))
    return ", ".join(parts)


def cell(case):
    if case is None:
        return "not retested", None
    res, n, k = case["case_result"], case["repeats"], case["passes"]
    word = {"pass": f"PASS {k}/{n}", "fail": f"FAIL {k}/{n}", "mixed": f"MIXED {k}/{n}",
            "manual": "manual", "not run": "not run"}[res]
    m = key_metric(case)
    return (f"{word}: {m}" if m else word), res


def overall(cases):
    runs = [r for c in cases.values() for r in c["runs"]]
    if not runs:
        return {}
    errs = [abs(r["filler_error"]) for r in runs if r["filler_error"] is not None]
    wpm = [abs(r["wpm_error_pct"]) for r in runs if r["wpm_error_pct"] is not None]
    pauses = [abs(r["pause_error"]) for r in runs if r["pause_error"] is not None]
    kp = mean([r["kp_agreement"] for r in runs])
    kpl = mean([r["kp_agreement_lenient"] for r in runs])
    changed = [c["consistency"]["kp_verdicts_changed"] for c in cases.values()
               if c["consistency"]["kp_verdicts_changed"] is not None]
    auto = [c for c in cases.values() if c["case_result"] != "manual"]
    return {
        "Cases run": str(len(cases)),
        "Cases passing all repeats": f"{sum(c['case_result'] == 'pass' for c in auto)}/{len(auto)} (auto-scored)",
        "Runs passing": f"{sum(r['auto_pass'] == 'pass' for r in runs)}/{sum(r['auto_pass'] != 'manual' for r in runs)}",
        "Key point agreement (exact)": f"{kp * 100:.1f}%" if kp is not None else "-",
        "Key point agreement (partial = covered)": f"{kpl * 100:.1f}%" if kpl is not None else "-",
        "False wrong flags (total)": str(sum(r["false_wrong_flags"] for r in runs)),
        "Missed wrong claims (total)": str(sum(r["missed_wrong_claims"] for r in runs)),
        "Mean abs. filler error": f"{mean(errs):.2f}" if errs else "-",
        "Mean abs. pause error": f"{mean(pauses):.2f}" if pauses else "-",
        "Mean abs. WPM error": f"{mean(wpm):.1f}%" if wpm else "-",
        "Status match": f"{sum(r['status_match'] for r in runs)}/{len(runs)}",
        "Key point verdicts changed across repeats (sum)": str(sum(changed)) if changed else "-",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("labels", nargs="+")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if not 2 <= len(a.labels) <= 3:
        ap.error("give 2 or 3 labels")
    data = [load(l) for l in a.labels]
    names = [f"{COLUMN_NAMES[i]} (`{l}`)" for i, l in enumerate(a.labels)]
    case_ids = sorted(set().union(*(d.keys() for d in data)))

    lines = [f"| Case | Type | Expected behavior | {' | '.join(names)} |",
             "|------|------|-------------------|" + "|".join("---" for _ in names) + "|"]
    regressions = []
    for cid in case_ids:
        ref = next(d[cid] for d in data if cid in d)
        cells, base_res = [], None
        for i, d in enumerate(data):
            text, res = cell(d.get(cid))
            if i == 0:
                base_res = res
            elif base_res == "pass" and res in ("fail", "mixed"):
                text = f"**⚠ REGRESSION: {text}**"
                regressions.append(f"{cid} ({a.labels[i]})")
            cells.append(text)
        behavior = (ref.get("acceptable_behavior") or "").replace("|", "\\|")
        lines.append(f"| {cid} | {ref.get('type') or ''} | {behavior} | {' | '.join(cells)} |")

    lines += ["", "**Overall**", "", f"| Metric | {' | '.join(names)} |", "|---|" + "|".join("---" for _ in names) + "|"]
    ov = [overall(d) for d in data]
    for metric in ov[0]:
        lines.append(f"| {metric} | {' | '.join(o.get(metric, '-') for o in ov)} |")
    lines += ["", f"Regressions (passed on every repeat in `{a.labels[0]}`, not in a later label): "
              + (", ".join(regressions) if regressions else "none")]
    lines += ["", "Cell = auto pass/fail over repeats (PASS = every repeat passed) and the metric(s) the case's "
              "pass rule checks; per-repeat values are separated by `/`. \"not retested\" = the case wasn't run "
              "for that label. Overall metrics cover only the cases run for each label, so compare them with care "
              "when the case sets differ."]
    md = "\n".join(lines) + "\n"
    print(md)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(md, encoding="utf-8")
        print(f"(written to {a.out})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
