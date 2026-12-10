"""Run the Retell CLI on every case, score each run against expected.json, write results.

    python harness/run_eval.py --suite baseline                 # a planned run from harness/suites.json
    python harness/run_eval.py --label <name> [--cases c01,c04] [--repeats 3]
        [--set FLAG=value ...] [--retranscribe] [--expect-tag baseline-v1.1]
    python harness/run_eval.py --label <name> --rescore        # re-score saved results, no API calls
    python harness/run_eval.py --check-labels [--cases ...]     # validate expected.json files only

Layout (relative to retell-eval/):
    cases/<case_id>/expected.json, audio.<ext>
    articles/<article_id>/article.txt, key_points.json
    results/<label>/<case_id>/run<N>.json (+ run<N>.log: CLI stdout/stderr)
    results/<label>/scores.json, summary.csv, run_meta.json
    manual/<label>.csv  (created once, never overwritten)

The app is never modified: it's only run through its CLI, with its own venv Python,
with the app folder as the working directory.
"""

import argparse
import csv
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scoring  # noqa: E402

EVAL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_APP = EVAL_ROOT.parent / "Retell"
SUITES_FILE = Path(__file__).resolve().parent / "suites.json"
AUDIO_EXTS = [".m4a", ".mp4", ".mp3", ".wav", ".webm", ".ogg", ".flac", ".aac"]

SUMMARY_FIELDS = [
    "label", "case_id", "type", "repeat", "run_id", "status", "expected_status", "status_match",
    "kp_agreement", "kp_agreement_lenient", "kp_disagreements", "false_wrong_flags", "missed_wrong_claims",
    "filler_count", "filler_error", "pause_count", "pause_error", "wpm", "wpm_error_pct", "pace_flag",
    "credited_points", "kp_verdicts_changed_across_repeats", "status_changed_across_repeats",
    "auto_pass", "failed_checks", "transcription_cache_used", "deepgram_model", "git_commit", "flags",
]
MANUAL_FIELDS = ["label", "case_id", "repeat", "run_id", "auto_pass",
                 "feedback_quality_1to3", "pass_fail_manual", "notes"]


# ---------------------------------------------------------------- files

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def find_audio(case_dir):
    found = [p for p in sorted(case_dir.glob("audio.*")) if p.suffix.lower() in AUDIO_EXTS]
    return found[0] if len(found) == 1 else (None if not found else "ambiguous")


def list_cases(cases_dir, only):
    all_ids = sorted(p.name for p in cases_dir.iterdir() if p.is_dir() and not p.name.startswith("_"))
    if not only:
        return all_ids
    wanted = [c.strip() for c in only.split(",") if c.strip()]
    unknown = [c for c in wanted if c not in all_ids]
    if unknown:
        sys.exit(f"error: unknown case ids {unknown} (have {all_ids})")
    return wanted


def check_article(art_dir):
    """Problems with one article folder: unreadable files, bad or duplicate ids, and any key point
    quote that doesn't appear verbatim (exact characters) in article.txt."""
    problems = []
    article, kp_file = art_dir / "article.txt", art_dir / "key_points.json"
    try:
        text = article.read_text(encoding="utf-8")
    except OSError as err:
        return [f"can't read article.txt: {err}"]
    try:
        kp = read_json(kp_file)
        kp = kp["key_points"] if isinstance(kp, dict) else kp
    except (OSError, ValueError, KeyError) as err:
        return [f"can't read key_points.json: {err}"]
    ids = [p.get("id") or f"kp{i + 1}" for i, p in enumerate(kp)]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        problems.append(f"duplicate key point ids {dupes}")
    for kid, p in zip(ids, kp):
        quote = p.get("quote") or ""
        if not quote.strip():
            problems.append(f"{kid}: empty quote")
        elif quote not in text:
            hint = ""
            if norm(quote) in norm(text):
                hint = " (it does match once whitespace, quote marks and dashes are normalized)"
            problems.append(f"{kid}: quote not found verbatim in article.txt{hint}: {quote[:70]!r}...")
    return problems


def norm(t):
    for a, b in (("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"'), ("–", "-"), ("—", "-")):
        t = t.replace(a, b)
    return " ".join(t.split())


def load_case(case_id, cases_dir, articles_dir, allow_unfinal, require_verdicts=True):
    """Returns (case dict, problems). A case with problems isn't run."""
    case_dir = cases_dir / case_id
    problems = []
    try:
        exp = read_json(case_dir / "expected.json")
    except (OSError, ValueError) as err:
        return None, [f"can't read expected.json: {err}"]
    if exp.get("case_id") != case_id:
        problems.append(f"expected.json case_id is {exp.get('case_id')!r}, folder is {case_id!r}")
    if not exp.get("labels_final") and not allow_unfinal:
        problems.append("labels_final is not true")
    audio = find_audio(case_dir)
    if audio is None:
        problems.append("no audio.<ext> file")
    elif audio == "ambiguous":
        problems.append("more than one audio.* file")
    art_dir = articles_dir / (exp.get("article_id") or "?")
    article, kp_file = art_dir / "article.txt", art_dir / "key_points.json"
    kp_ids = []
    if not exp.get("article_id"):
        problems.append("article_id is empty")
    else:
        if not article.is_file():
            problems.append(f"missing {article.relative_to(EVAL_ROOT)}")
        if not kp_file.is_file():
            problems.append(f"missing {kp_file.relative_to(EVAL_ROOT)}")
        else:
            try:
                kp = read_json(kp_file)
                kp = kp["key_points"] if isinstance(kp, dict) else kp
                kp_ids = [p.get("id") or f"kp{i + 1}" for i, p in enumerate(kp)]
            except (OSError, ValueError, KeyError, TypeError) as err:
                problems.append(f"bad key_points.json: {err}")
    problems += scoring.validate_expected(exp, kp_ids, require_verdicts)
    return {"case_id": case_id, "expected": exp, "audio": audio, "article": article,
            "key_points": kp_file, "kp_ids": kp_ids}, problems


# ---------------------------------------------------------------- app / git

def git(app, *args):
    out = subprocess.run(["git", *args], cwd=app, capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


def app_state(app, expect_tag):
    head = git(app, "rev-parse", "HEAD")
    state = {"head": head, "describe": git(app, "describe", "--tags", "--always"),
             "branch": git(app, "branch", "--show-current"),
             "dirty": bool(git(app, "status", "--porcelain", "--untracked-files=no"))}
    if expect_tag:
        tag_commit = git(app, "rev-parse", f"{expect_tag}^{{commit}}")
        state["expect_tag"] = expect_tag
        state["tag_commit"] = tag_commit
        state["head_is_tag"] = bool(tag_commit) and tag_commit == head
        state["tree_matches_tag"] = (bool(tag_commit)
                                     and git(app, "rev-parse", "HEAD^{tree}") == git(app, "rev-parse", f"{expect_tag}^{{tree}}"))
    return state


def trace_info(app, result):
    """git commit, cache use and Deepgram model from the run's trace."""
    traces_dir = (result.get("config") or {}).get("TRACES_DIR", "traces")
    path = Path(traces_dir) if Path(traces_dir).is_absolute() else app / traces_dir
    path = path / f"{result.get('run_id')}.json"
    info = {"trace_found": path.is_file(), "git_commit": result.get("git_commit"),
            "deepgram_model": None, "transcription_cache_used": result.get("transcription_cache_used")}
    if info["trace_found"]:
        t = read_json(path)
        info["git_commit"] = t.get("git_commit", info["git_commit"])
        tr = next((s for s in t.get("stages", []) if s.get("stage") == "transcribe"), None)
        if tr:
            info["transcription_cache_used"] = tr.get("cache_used", info["transcription_cache_used"])
            dm = tr.get("deepgram_model")
            info["deepgram_model"] = (f"{dm.get('name')} {dm.get('version')}" if isinstance(dm, dict) else dm)
    return info


def run_cli(app, python, case, tag, sets, retranscribe, out_path):
    cmd = [str(python), "-m", "retell.run", "--article", str(case["article"]), "--audio", str(case["audio"]),
           "--key-points", str(case["key_points"]), "--tag", tag, "--out", str(out_path)]
    for s in sets:
        cmd += ["--set", s]
    if retranscribe:
        cmd.append("--retranscribe")
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=app, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900)
    log = (f"$ {' '.join(cmd)}\nexit {proc.returncode}  ({time.time() - t0:.1f} s)\n"
           f"--- stdout\n{proc.stdout}\n--- stderr\n{proc.stderr}\n")
    out_path.with_suffix(".log").write_text(log, encoding="utf-8")
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


# ---------------------------------------------------------------- scoring all saved results

def rescore(label, cases_dir, articles_dir, app):
    """(Re)build scores.json and summary.csv from every result file saved under results/<label>/."""
    label_dir = EVAL_ROOT / "results" / label
    meta = read_json(label_dir / "run_meta.json") if (label_dir / "run_meta.json").is_file() else []
    flags = {}
    for m in meta:
        for cid in m.get("cases", []):
            flags[cid] = " ".join(m.get("set", []))
    scores, rows = {}, []
    for case_dir in sorted(p for p in label_dir.iterdir() if p.is_dir()):
        cid = case_dir.name
        exp_path = cases_dir / cid / "expected.json"
        if not exp_path.is_file():
            print(f"  ! {cid}: no expected.json, not scored")
            continue
        exp = read_json(exp_path)
        runs = []
        for rp in sorted(case_dir.glob("run*.json"), key=lambda p: int(p.stem[3:])):
            result = read_json(rp)
            s = scoring.score_run(exp, result)
            s.update(repeat=int(rp.stem[3:]), run_id=result.get("run_id"), result_file=str(rp.relative_to(EVAL_ROOT)),
                     **trace_info(app, result))
            runs.append(s)
        cons = scoring.consistency(runs)
        n_pass = sum(r["auto_pass"] == "pass" for r in runs)
        scores[cid] = {"type": exp.get("type"), "acceptable_behavior": exp.get("acceptable_behavior"),
                       "pass_rule": exp.get("pass_rule"), "runs": runs, "consistency": cons,
                       "repeats": len(runs), "passes": n_pass,
                       "case_result": case_result(runs)}
        for r in runs:
            rows.append({
                "label": label, "case_id": cid, "type": exp.get("type"), "repeat": r["repeat"],
                "run_id": r["run_id"], "status": r["status"], "expected_status": r["expected_status"],
                "status_match": r["status_match"], "kp_agreement": r["kp_agreement"],
                "kp_agreement_lenient": r["kp_agreement_lenient"],
                "kp_disagreements": "; ".join(f"{k}:{v['expected']}->{v['system']}" for k, v in r["kp_disagreements"].items()),
                "false_wrong_flags": r["false_wrong_flags"], "missed_wrong_claims": r["missed_wrong_claims"],
                "filler_count": r["filler_count"], "filler_error": r["filler_error"],
                "pause_count": r["pause_count"], "pause_error": r["pause_error"], "wpm": r["wpm"],
                "wpm_error_pct": r["wpm_error_pct"], "pace_flag": r["pace_flag"],
                "credited_points": r["credited_points"],
                "kp_verdicts_changed_across_repeats": cons["kp_verdicts_changed"],
                "status_changed_across_repeats": cons["status_changed"],
                "auto_pass": r["auto_pass"],
                "failed_checks": ",".join(k for k, ok in r["checks"].items() if not ok),
                "transcription_cache_used": r["transcription_cache_used"], "deepgram_model": r["deepgram_model"],
                "git_commit": r["git_commit"], "flags": flags.get(cid, ""),
            })
    write_json(label_dir / "scores.json", {"label": label, "scored_at": now(), "cases": scores})
    with open(label_dir / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return scores, rows


def case_result(runs):
    if not runs:
        return "not run"
    kinds = {r["auto_pass"] for r in runs}
    if kinds == {"manual"}:
        return "manual"
    n = sum(r["auto_pass"] == "pass" for r in runs)
    return "pass" if n == len(runs) else ("fail" if n == 0 else "mixed")


def write_manual(label, rows, extra_columns=()):
    path = EVAL_ROOT / "manual" / f"{label}.csv"
    if path.exists():
        print(f"\nmanual/{label}.csv already exists: left untouched.")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANUAL_FIELDS + list(extra_columns))
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in ["label", "case_id", "repeat", "run_id", "auto_pass"]})
    print(f"\nCreated manual/{label}.csv for your hand scores.")


def fmt(v, pct=False):
    if v is None or v == "":
        return "-"
    if pct:
        return f"{v * 100:.0f}%"
    return str(v)


def print_summary(scores, rows):
    print("\nPer run:")
    hdr = f"{'case':5} {'rep':>3} {'run_id':24} {'status':12} {'st=':4} {'kp':>5} {'kp~':>5} {'fWr':>3} {'mWr':>3} " \
          f"{'fill+-':>6} {'paus+-':>6} {'wpm':>6} {'wpm%':>6} {'auto':7} failed"
    print(hdr)
    for r in rows:
        print(f"{r['case_id']:5} {r['repeat']:>3} {r['run_id'] or '-':24} {r['status'] or '-':12} "
              f"{'y' if r['status_match'] else 'n':4} {fmt(r['kp_agreement'], True):>5} "
              f"{fmt(r['kp_agreement_lenient'], True):>5} {r['false_wrong_flags']:>3} {r['missed_wrong_claims']:>3} "
              f"{fmt(r['filler_error']):>6} {fmt(r['pause_error']):>6} {fmt(r['wpm']):>6} {fmt(r['wpm_error_pct']):>6} "
              f"{r['auto_pass']:7} {r['failed_checks']}")
    print("\nPer case:")
    for cid, c in scores.items():
        cons = c["consistency"]
        ch = "-" if cons["kp_verdicts_changed"] is None else f"{cons['kp_verdicts_changed']} {cons['changed_kp_ids']}"
        print(f"  {cid:5} {c['type'] or '?':13} {c['case_result']:7} {c['passes']}/{c['repeats']} pass   "
              f"verdicts changed across repeats: {ch}   status changed: {fmt(cons['status_changed'])}")
    commits = sorted({r["git_commit"] for r in rows if r["git_commit"]})
    models = sorted({str(r["deepgram_model"]) for r in rows})
    print(f"\nApp commits in these runs: {commits}")
    print(f"Deepgram models in these runs: {models}")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", help="a planned run from harness/suites.json (sets label, cases, repeats, flags, tag)")
    ap.add_argument("--label", help="results/<label>/; also the --tag prefix")
    ap.add_argument("--cases", help="comma-separated case ids (default: all)")
    ap.add_argument("--repeats", type=int)
    ap.add_argument("--set", action="append", default=[], metavar="FLAG=value", help="passed to the app CLI")
    ap.add_argument("--retranscribe", action="store_true", help="passed to the app CLI (first repeat only)")
    ap.add_argument("--app", type=Path, default=DEFAULT_APP, help="the Retell app folder")
    ap.add_argument("--expect-tag", help="check the app's HEAD against this tag (e.g. baseline-v1.1)")
    ap.add_argument("--overwrite", action="store_true", help="replace this label's saved runs for the selected cases")
    ap.add_argument("--delay", type=float, default=0.0, help="seconds to wait between runs (rate limits)")
    ap.add_argument("--rescore", action="store_true", help="only re-score saved results (no runs)")
    ap.add_argument("--check-labels", action="store_true", help="only validate expected.json files")
    ap.add_argument("--cases-dir", type=Path, default=EVAL_ROOT / "cases")
    ap.add_argument("--articles-dir", type=Path, default=EVAL_ROOT / "articles")
    ap.add_argument("--allow-unfinal", action="store_true",
                    help="run cases whose labels_final is not true (smoke tests only)")
    a = ap.parse_args(argv)
    cases_dir, articles_dir, app = a.cases_dir.resolve(), a.articles_dir.resolve(), a.app.resolve()
    suites = read_json(SUITES_FILE) if SUITES_FILE.is_file() else {"extra_cases": [], "suites": {}}
    extra = set(suites.get("extra_cases", []))
    if a.suite:
        if a.suite not in suites["suites"]:
            ap.error(f"unknown suite {a.suite!r} (have {sorted(suites['suites'])})")
        if a.label or a.cases or a.repeats or a.set or a.expect_tag:
            ap.error("--suite sets label, cases, repeats, flags and tag itself; don't combine it with those")
        su = suites["suites"][a.suite]
        a.label, a.cases, a.repeats = su["label"], ",".join(su["cases"]), su["repeats"]
        a.set, a.expect_tag = list(su.get("set", [])), su.get("expect_tag")
        a.manual_columns = list(su.get("manual_columns", []))
        print(f"Suite {a.suite}: label {a.label}, cases {a.cases}, repeats {a.repeats}, "
              f"set {a.set or 'none'}, expect tag {a.expect_tag}")
    if not hasattr(a, "manual_columns"):
        a.manual_columns = []
    if a.repeats is None:
        a.repeats = 3

    if a.check_labels:
        bad = 0
        selected = list_cases(cases_dir, a.cases)
        print("Articles (key point quotes must appear verbatim in article.txt):")
        for art in sorted(p for p in articles_dir.iterdir() if p.is_dir()):
            problems = check_article(art)
            print(f"  {art.name}: {'OK' if not problems else ''}")
            for pr in problems:
                print(f"      - {pr}")
            bad += bool(problems)
        print("Cases:")
        for cid in selected:
            _, problems = load_case(cid, cases_dir, articles_dir, a.allow_unfinal, cid not in extra)
            note = "  (extra case: key_point_verdicts may be empty)" if cid in extra else ""
            print(f"  {cid}: {'OK' if not problems else ''}{note}")
            for pr in problems:
                print(f"      - {pr}")
            bad += bool(problems)
        return 1 if bad else 0

    if not a.label:
        ap.error("--label is required")
    label_dir = EVAL_ROOT / "results" / a.label

    if a.rescore:
        if not label_dir.is_dir():
            sys.exit(f"error: no results/{a.label}/")
        scores, rows = rescore(a.label, cases_dir, articles_dir, app)
        print_summary(scores, rows)
        return 0

    python = app / ".venv" / "Scripts" / "python.exe"
    if not python.is_file():
        python = app / ".venv" / "bin" / "python"
    if not python.is_file():
        sys.exit(f"error: no venv Python under {app / '.venv'}")

    state = app_state(app, a.expect_tag)
    print(f"App: {app}\n  HEAD {state['head']}  ({state['describe']}, branch {state['branch']})"
          f"{'  DIRTY' if state['dirty'] else ''}")
    if a.expect_tag:
        # strict: the traces must record exactly the tagged commit, with no local changes
        if not state["tag_commit"]:
            sys.exit(f"error: the app has no tag {a.expect_tag!r}. Stopping.")
        if not state["head_is_tag"]:
            same = " (its files are identical, but traces would record the wrong commit)" if state["tree_matches_tag"] else ""
            sys.exit(f"error: the app's HEAD is {state['head'][:7]}, not {a.expect_tag} ({state['tag_commit'][:7]}){same}. "
                     f"Check out {a.expect_tag} in the app first. Stopping.")
        if state["dirty"]:
            sys.exit(f"error: the app is at {a.expect_tag} but has uncommitted changes to tracked files. Stopping.")
        print(f"  HEAD is {a.expect_tag}, clean.")
    elif state["dirty"]:
        print("  WARNING: the app has uncommitted changes to tracked files.")

    # validate every selected case before running anything
    selected = list_cases(cases_dir, a.cases)
    cases, skipped = [], {}
    for cid in selected:
        case, problems = load_case(cid, cases_dir, articles_dir, a.allow_unfinal, cid not in extra)
        if problems:
            skipped[cid] = problems
            continue
        existing = list((label_dir / cid).glob("run*.json"))
        if existing and not a.overwrite:
            skipped[cid] = [f"results/{a.label}/{cid}/ already has {len(existing)} run(s); use --overwrite"]
            continue
        cases.append(case)
    for cid, problems in skipped.items():
        print(f"  SKIP {cid}: " + "; ".join(problems))
    if not cases:
        sys.exit("error: no runnable cases.")

    meta_path = label_dir / "run_meta.json"
    meta = read_json(meta_path) if meta_path.is_file() else []
    meta.append({"started_at": now(), "cases": [c["case_id"] for c in cases], "skipped": skipped,
                 "repeats": a.repeats, "set": a.set, "retranscribe": a.retranscribe, "app": state,
                 "argv": sys.argv[1:]})
    write_json(meta_path, meta)

    for case in cases:
        cid = case["case_id"]
        cdir = label_dir / cid
        if a.overwrite and cdir.is_dir():
            for f in list(cdir.glob("run*.json")) + list(cdir.glob("run*.log")):
                f.unlink()
        cdir.mkdir(parents=True, exist_ok=True)
        for rep in range(1, a.repeats + 1):
            out = cdir / f"run{rep}.json"
            # --retranscribe only on the first repeat; later repeats reuse that fresh transcript
            code, stdout, stderr = run_cli(app, python, case, f"{a.label}/{cid}", a.set,
                                           a.retranscribe and rep == 1, out)
            print(f"  {cid} run {rep}/{a.repeats}: exit {code}  {stdout or stderr}")
            if code != 0:
                # no result.json = no score; recorded so the gap is never silent
                meta[-1].setdefault("cli_failures", []).append(
                    {"case_id": cid, "repeat": rep, "exit": code, "stderr": stderr[-2000:]})
                if out.exists():
                    out.unlink()
            if a.delay and not (case is cases[-1] and rep == a.repeats):
                time.sleep(a.delay)

    meta[-1]["finished_at"] = now()
    write_json(meta_path, meta)
    scores, rows = rescore(a.label, cases_dir, articles_dir, app)
    print_summary(scores, rows)
    if a.expect_tag:
        bad = sorted({r["git_commit"] for r in rows if r["git_commit"] != state.get("tag_commit")})
        if bad:
            print(f"NOTE: trace commits {bad} are not the {a.expect_tag} commit.")
    write_manual(a.label, rows, a.manual_columns)
    return 0


if __name__ == "__main__":
    sys.exit(main())
