"""Scoring of one Retell result.json against one case's expected.json.

Pure functions, no I/O. Used by run_eval.py (score + rescore) and compare.py.
Scoring rules here are the single definition used for baseline and every experiment
(CLAUDE.md rule 5). If you change one, rescore every label with `run_eval.py --rescore`.
"""

import re

VERDICTS = {"covered", "partial", "missed"}
STATUSES = {"feedback", "cant_assess", "mismatch"}
TYPES = {"normal", "edge", "failure_probe"}

PASS_RULE_KEYS = {
    "status_must_match", "min_key_point_agreement", "min_key_point_agreement_lenient",
    "max_false_wrong_flags", "must_flag_wrong_claims", "filler_tolerance", "pause_tolerance",
    "wpm_tolerance_pct", "pace_flag", "max_credited_points", "must_have_no_verdicts",
}

STOPWORDS = set("""a an the and or but of to in on at for by with from is are was were be been being it its this
that these those as so than then there their they he she i you we our your his her them which who what
when where how not no yes do does did have has had will would can could should about into over also just
like um uh""".split())


# ---------------------------------------------------------------- label validation

def validate_expected(exp, key_point_ids, require_verdicts=True):
    """Returns a list of problems with an expected.json (empty list = usable for scoring).
    With require_verdicts, key_point_verdicts must use exactly the ids in key_points.json;
    without it (extra cases scored on delivery only), an empty key_point_verdicts is allowed."""
    problems = []
    if exp.get("type") not in TYPES:
        problems.append(f"type must be one of {sorted(TYPES)}")
    if exp.get("expected_status") not in STATUSES:
        problems.append(f"expected_status must be one of {sorted(STATUSES)}")
    kpv = exp.get("key_point_verdicts") or {}
    bad = {k: v for k, v in kpv.items() if v not in VERDICTS}
    if bad:
        problems.append(f"invalid verdict values: {bad}")
    if not kpv and require_verdicts:
        problems.append(f"key_point_verdicts is empty; it must use exactly the ids {key_point_ids}")
    if kpv:
        missing = sorted(set(key_point_ids) - set(kpv))
        extra = sorted(set(kpv) - set(key_point_ids))
        if missing:
            problems.append(f"no expected verdict for key points {missing}")
        if extra:
            problems.append(f"expected verdicts for unknown key point ids {extra}")
    for i, wc in enumerate(exp.get("expected_wrong_claims") or []):
        if not (wc.get("said") or "").strip() and not wc.get("match_terms"):
            problems.append(f"expected_wrong_claims[{i}] has neither 'said' nor 'match_terms'")
    rule = exp.get("pass_rule") or {}
    unknown = set(rule) - PASS_RULE_KEYS
    if unknown:
        problems.append(f"unknown pass_rule keys {sorted(unknown)}")
    needs = {"filler_tolerance": "filler_count", "pause_tolerance": "pause_count", "wpm_tolerance_pct": "wpm"}
    for rk, ek in needs.items():
        if rule.get(rk) is not None and exp.get(ek) is None:
            problems.append(f"pass_rule.{rk} is set but {ek} is null")
    if (rule.get("min_key_point_agreement") is not None
            or rule.get("min_key_point_agreement_lenient") is not None) and not kpv:
        problems.append("a key point agreement rule is set but key_point_verdicts is empty")
    if rule.get("must_flag_wrong_claims") and not exp.get("expected_wrong_claims"):
        problems.append("must_flag_wrong_claims is set but expected_wrong_claims is empty")
    if rule.get("pace_flag") not in (None, "fast", "slow"):
        problems.append("pace_flag must be 'fast', 'slow' or null")
    return problems


# ---------------------------------------------------------------- helpers

def _words(text):
    return [w for w in re.findall(r"[a-z0-9']+", (text or "").lower()) if w not in STOPWORDS]


def wrong_claim_matches(expected_claim, system_claim):
    """True if a system wrong claim corresponds to an expected one (rule documented in cases/_template/README.md)."""
    excerpt = (system_claim.get("transcript_excerpt") or "").lower()
    terms = expected_claim.get("match_terms") or []
    if terms:
        return any(t.lower() in excerpt for t in terms)
    said = _words(expected_claim.get("said"))
    if not said:
        return False
    excerpt_words = set(_words(excerpt))
    return sum(w in excerpt_words for w in said) / len(said) >= 0.5


def system_verdicts(result, key_point_ids):
    """{kp_id: verdict}. A run that isn't `feedback` and returned no verdicts credits nothing:
    every key point counts as 'missed'. In a feedback run, a key point with no verdict is 'absent'."""
    got = {v.get("key_point_id"): v.get("verdict") for v in (result.get("key_point_verdicts") or [])}
    if not got and result.get("status") != "feedback":
        return {k: "missed" for k in key_point_ids}
    return {k: got.get(k, "absent") for k in key_point_ids}


def _lenient(v):
    return "covered" if v == "partial" else v


# ---------------------------------------------------------------- scoring

def score_run(exp, result):
    """Score one result against one expected.json. Returns a flat-ish dict (see SUMMARY_FIELDS)."""
    exp_kpv = exp.get("key_point_verdicts") or {}
    kp_ids = list(exp_kpv)
    sys_kpv = system_verdicts(result, kp_ids) if kp_ids else {}
    raw_sys_verdicts = {v.get("key_point_id"): v.get("verdict") for v in (result.get("key_point_verdicts") or [])}

    s = {"status": result.get("status"), "expected_status": exp.get("expected_status")}
    s["status_match"] = s["status"] == s["expected_status"]

    # key points
    if kp_ids:
        exact = sum(sys_kpv[k] == exp_kpv[k] for k in kp_ids)
        lenient = sum(_lenient(sys_kpv[k]) == _lenient(exp_kpv[k]) for k in kp_ids)
        s["kp_agreement"] = round(exact / len(kp_ids), 4)
        s["kp_agreement_lenient"] = round(lenient / len(kp_ids), 4)
        s["kp_disagreements"] = {k: {"expected": exp_kpv[k], "system": sys_kpv[k]}
                                 for k in kp_ids if sys_kpv[k] != exp_kpv[k]}
    else:
        s["kp_agreement"] = s["kp_agreement_lenient"] = None
        s["kp_disagreements"] = {}
    s["system_verdicts"] = raw_sys_verdicts
    s["unlabeled_system_kp_ids"] = sorted(k for k in raw_sys_verdicts if k not in exp_kpv) if kp_ids else []
    s["credited_points"] = sum(v in ("covered", "partial") for v in raw_sys_verdicts.values())

    # wrong claims
    exp_wc = exp.get("expected_wrong_claims") or []
    sys_wc = result.get("wrong_claims") or []
    matched_sys, matches = set(), []
    for i, e in enumerate(exp_wc):
        hit = next((j for j, c in enumerate(sys_wc) if j not in matched_sys and wrong_claim_matches(e, c)), None)
        if hit is not None:
            matched_sys.add(hit)
            matches.append({"expected_index": i, "system_index": hit,
                            "system_excerpt": sys_wc[hit].get("transcript_excerpt"),
                            "system_article_passage": sys_wc[hit].get("article_passage")})
    s["wrong_claims_system"] = len(sys_wc)
    s["false_wrong_flags"] = len(sys_wc) - len(matched_sys)
    s["missed_wrong_claims"] = len(exp_wc) - len(matches)
    s["wrong_claim_matches"] = matches
    s["false_wrong_flag_excerpts"] = [c.get("transcript_excerpt") for j, c in enumerate(sys_wc) if j not in matched_sys]

    # delivery
    dm = result.get("delivery_metrics") or {}
    s["filler_count"] = dm.get("filler_count")
    s["pause_count"] = len(dm["long_pauses"]) if dm.get("long_pauses") is not None else None
    s["wpm"] = dm.get("wpm")
    s["filler_error"] = (s["filler_count"] - exp["filler_count"]
                         if exp.get("filler_count") is not None and s["filler_count"] is not None else None)
    s["pause_error"] = (s["pause_count"] - exp["pause_count"]
                        if exp.get("pause_count") is not None and s["pause_count"] is not None else None)
    s["wpm_error_pct"] = (round((s["wpm"] - exp["wpm"]) / exp["wpm"] * 100, 2)
                          if exp.get("wpm") and s["wpm"] is not None else None)

    # pace flag as the app reports it (schedule target)
    pace_check = next((c for c in ((result.get("schedule") or {}).get("targets") or {}).get("checks", [])
                       if c.get("name") == "pace"), None)
    cfg = result.get("config") or {}
    if pace_check is None or s["wpm"] is None:
        s["pace_flag"] = None
    elif pace_check.get("met"):
        s["pace_flag"] = "ok"
    elif s["wpm"] > cfg.get("TARGET_MAX_WPM", float("inf")):
        s["pace_flag"] = "fast"
    elif s["wpm"] < cfg.get("TARGET_MIN_WPM", float("-inf")):
        s["pace_flag"] = "slow"
    else:
        s["pace_flag"] = "not_met"

    s["checks"] = apply_pass_rule(exp.get("pass_rule") or {}, s, result)
    applied = [c for c in s["checks"].values()]
    s["auto_pass"] = "manual" if not applied else ("pass" if all(applied) else "fail")
    return s


def apply_pass_rule(rule, s, result):
    """{check_name: bool} for every applied (non-null) check."""
    r = {k: v for k, v in rule.items() if v is not None}
    c = {}
    if r.get("status_must_match"):
        c["status_must_match"] = s["status_match"]
    if "min_key_point_agreement" in r:
        c["min_key_point_agreement"] = s["kp_agreement"] is not None and s["kp_agreement"] >= r["min_key_point_agreement"]
    if "min_key_point_agreement_lenient" in r:
        c["min_key_point_agreement_lenient"] = (s["kp_agreement_lenient"] is not None
                                                and s["kp_agreement_lenient"] >= r["min_key_point_agreement_lenient"])
    if "max_false_wrong_flags" in r:
        c["max_false_wrong_flags"] = s["false_wrong_flags"] <= r["max_false_wrong_flags"]
    if r.get("must_flag_wrong_claims"):
        c["must_flag_wrong_claims"] = s["missed_wrong_claims"] == 0
    if "filler_tolerance" in r:
        c["filler_tolerance"] = s["filler_error"] is not None and abs(s["filler_error"]) <= r["filler_tolerance"]
    if "pause_tolerance" in r:
        c["pause_tolerance"] = s["pause_error"] is not None and abs(s["pause_error"]) <= r["pause_tolerance"]
    if "wpm_tolerance_pct" in r:
        c["wpm_tolerance_pct"] = s["wpm_error_pct"] is not None and abs(s["wpm_error_pct"]) <= r["wpm_tolerance_pct"]
    if "pace_flag" in r:
        c["pace_flag"] = s["pace_flag"] == r["pace_flag"]
    if "max_credited_points" in r:
        c["max_credited_points"] = s["credited_points"] <= r["max_credited_points"]
    if r.get("must_have_no_verdicts"):
        c["must_have_no_verdicts"] = not (result.get("key_point_verdicts") or result.get("wrong_claims"))
    return c


def consistency(runs):
    """Across repeats of one case: how many key point verdicts weren't identical in every repeat,
    and whether the status changed. `runs` = list of score dicts."""
    if len(runs) < 2:
        return {"kp_verdicts_changed": None, "changed_kp_ids": [], "status_changed": None}
    ids = set().union(*(r["system_verdicts"].keys() for r in runs))
    changed = sorted(k for k in ids if len({r["system_verdicts"].get(k, "absent") for r in runs}) > 1)
    return {"kp_verdicts_changed": len(changed), "changed_kp_ids": changed,
            "status_changed": len({r["status"] for r in runs}) > 1}
