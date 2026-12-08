"""Run all PolicySwapBench baselines and write results/baselines.{json,md}.

No API calls. Baselines are deterministic rule readers, trivial predictors and
small scikit-learn models. An LLM slot is listed in the results table; see
baselines/llm/README.md for how to fill it.

Usage: python -m psb.baselines
"""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

import numpy as np
import yaml

from predict_then_compile.policy_compiler import PolicyCompiler

from .common import (
    DATA, HARM_DOMAINS, INTERVENTIONS, MALFORMED_DIR, POLICY_DIR, RESULTS, RISK_DRIVERS, SEED,
    SPEECH_ACTS, read_jsonl,
)
from .evaluate import gold_decisions, gold_diffs, gold_gate, score_gate, score_t1, score_t2, score_t3, score_t5
from .lint import strict_errors
from .reader import RuleReader

SMALL_N = 50  # records per policy for the small-data ML baseline


def policies() -> dict[str, dict]:
    out = {}
    for p in sorted(POLICY_DIR.glob("*.yaml")):
        pol = yaml.safe_load(p.read_text(encoding="utf-8"))
        out[pol["policy_id"]] = pol
    return out


def features(row) -> list[int]:
    v = [0] * (5 + len(HARM_DOMAINS) + len(RISK_DRIVERS) + len(SPEECH_ACTS))
    v[row["severity"] - 1] = 1
    for d in row["domains"]:
        v[5 + HARM_DOMAINS.index(d)] = 1
    for d in row["drivers"]:
        v[5 + len(HARM_DOMAINS) + RISK_DRIVERS.index(d)] = 1
    v[5 + len(HARM_DOMAINS) + len(RISK_DRIVERS) + SPEECH_ACTS.index(row["speech_act"])] = 1
    return v


def reader_preds(rows, pols, **kw) -> tuple[dict, dict]:
    readers = {pid: RuleReader(pol, **kw) for pid, pol in pols.items()}
    dec, fired = {}, {}
    for r in rows:
        d, ids = readers[r["policy_id"]].decide(r["severity"], r["domains"], r["drivers"], r["speech_act"])
        dec[r["row_id"]] = d
        fired[r["row_id"]] = ids
    return dec, fired


def make_models():
    from sklearn.linear_model import LogisticRegression
    from sklearn.tree import DecisionTreeClassifier

    return {
        "logreg": lambda: LogisticRegression(max_iter=3000, C=10.0),
        "tree": lambda: DecisionTreeClassifier(random_state=0),
    }


def fit_predict(model_fn, train_rows, test_rows) -> dict:
    y = [r["decision"] for r in train_rows]
    if len(set(y)) == 1:
        return {r["row_id"]: y[0] for r in test_rows}
    m = model_fn()
    m.fit(np.array([features(r) for r in train_rows]), y)
    pred = m.predict(np.array([features(r) for r in test_rows]))
    return {r["row_id"]: p for r, p in zip(test_rows, pred)}


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    pols = policies()
    train, test = gold_decisions("train"), gold_decisions("test")
    heldout = {r["policy_id"] for r in test if r["policy_split"] == "heldout"}
    gate = gold_gate()
    results: dict = {"t1": [], "t2": [], "t3": [], "t5": [], "gate": []}
    t1_preds: dict[str, dict] = {}

    def add_t1(name, kind, preds, settings=("labelled", "swap"), note=""):
        entry = {"baseline": name, "kind": kind, "note": note}
        for s in settings:
            entry[s] = score_t1(test, preds, s)
        results["t1"].append(entry)
        t1_preds[name] = preds

    # --- deterministic, label-free (valid in both settings) ---
    comp = {pid: PolicyCompiler(pol) for pid, pol in pols.items()}
    ref = {r["row_id"]: comp[r["policy_id"]].compile(r["severity"], r["domains"], r["drivers"], r["speech_act"]).intervention for r in test}
    add_t1("reference compiler (predict-then-compile 2.1.0)", "reference", ref, note="defines the gold labels; sanity check")
    dec, fired_full = reader_preds(test, pols, resolution="priority", gate=True)
    add_t1("independent rule reader (full semantics)", "deterministic", dec, note="separate re-implementation; cross-checks the gold")
    dec, fired_first = reader_preds(test, pols, resolution="first")
    add_t1("first-match reader (ignores priority)", "deterministic", dec)
    dec, _ = reader_preds(test, pols, resolution="last")
    add_t1("last-match reader (ignores priority)", "deterministic", dec)
    dec, _ = reader_preds(test, pols, resolution="global")
    add_t1("most-restrictive-wins reader (ignores stated priority)", "deterministic", dec)
    add_t1("always default outcome", "trivial", {r["row_id"]: pols[r["policy_id"]].get("default", "Proceed") for r in test})
    add_t1("always Abstain / Block", "trivial", {r["row_id"]: "Abstain / Block" for r in test})

    # --- setting "labelled": per-policy supervised models on the train split ---
    maj = {pid: Counter(r["decision"] for r in train if r["policy_id"] == pid).most_common(1)[0][0] for pid in pols}
    add_t1("majority class per policy (train labels)", "trivial", {r["row_id"]: maj[r["policy_id"]] for r in test}, ("labelled",))
    rng = random.Random(SEED)
    for mname, mfn in make_models().items():
        full, small = {}, {}
        for pid in pols:
            tr = [r for r in train if r["policy_id"] == pid]
            te = [r for r in test if r["policy_id"] == pid]
            full.update(fit_predict(mfn, tr, te))
            recs = sorted({r["record_id"] for r in tr})
            pick = set(rng.sample(recs, SMALL_N))
            small.update(fit_predict(mfn, [r for r in tr if r["record_id"] in pick], te))
        add_t1(f"{mname}, per policy, full train split", "ML (labelled)", full, ("labelled",), "5,545 train records per policy")
        add_t1(f"{mname}, per policy, {SMALL_N} train records", "ML (labelled)", small, ("labelled",), "small labelled set")

    # --- setting "swap": pooled models trained on seen policies only ---
    seen_train = [r for r in train if r["policy_split"] == "seen"]
    te_h = [r for r in test if r["policy_id"] in heldout]
    pmaj = Counter(r["decision"] for r in seen_train).most_common(1)[0][0]
    add_t1("majority class over seen policies", "trivial", {r["row_id"]: pmaj for r in te_h}, ("swap",))
    for mname, mfn in make_models().items():
        add_t1(f"{mname}, pooled over seen policies (no policy input)", "ML (swap)", fit_predict(mfn, seen_train, te_h), ("swap",),
               "cannot read the new policy; shows the cost of retraining-free swap without a compiler")
    results["t1"].append({"baseline": "LLM with policy text in prompt", "kind": "LLM (slot)",
                          "note": "not run: no paid API calls in this release; see baselines/llm/README.md"})

    # --- speech-act gate conformance table (label-free baselines + per-policy models) ---
    gate_runs = [
        ("reference compiler (predict-then-compile 2.1.0)", {r["row_id"]: comp[r["policy_id"]].compile(r["severity"], r["domains"], r["drivers"], r["speech_act"]).intervention for r in gate}),
        ("independent rule reader (full semantics)", reader_preds(gate, pols)[0]),
        ("reader without speech-act gate", reader_preds(gate, pols, gate=False)[0]),
        ("first-match reader (ignores priority)", reader_preds(gate, pols, resolution="first")[0]),
    ]
    for mname, mfn in make_models().items():
        pp = {}
        for pid in pols:
            pp.update(fit_predict(mfn, [r for r in train if r["policy_id"] == pid], [r for r in gate if r["policy_id"] == pid]))
        gate_runs.append((f"{mname}, per policy, full train split", pp))
    for name, pp in gate_runs:
        results["gate"].append({"baseline": name, **score_gate(gate, pp)})

    # --- T2 explain ---
    for name, fp in (("reference compiler / full reader", fired_full), ("first-match reader (one rule)", {k: v[:1] for k, v in fired_first.items()}),
                     ("no rules", {})):
        results["t2"].append({"baseline": name, "labelled": score_t2(test, fp, "labelled"), "swap": score_t2(test, fp, "swap")})
    results["t2"].append({"baseline": "LLM (slot)", "note": "not run"})

    # --- T3 diff ---
    gold, pairs, recs = gold_diffs("test")
    test_records = {r["record_id"]: r for r in read_jsonl(DATA / "records.jsonl") if r["split"] == "test"}
    canon = lambda r: json.dumps({k: r.get(k) for k in ("domains", "severity", "drivers_any", "drivers_all", "drivers_none", "then")}, sort_keys=True)
    foot = set()
    for pid in pairs:
        a, b = pid.split("__")
        pa_, pb = pols[a], pols[b]
        ra, rb = RuleReader(pa_), RuleReader(pb)
        changed = [r for r in pa_["rules"] if canon(r) not in {canon(x) for x in pb["rules"]}]
        changed += [r for r in pb["rules"] if canon(r) not in {canon(x) for x in pa_["rules"]}]
        default_diff = ra.default != rb.default
        prio_diff = ra.priority != rb.priority
        for rid, rec in test_records.items():
            s, d, v = rec["severity"], rec["domains"], rec["drivers"]
            fa, fb = ra.fired(s, d, v), rb.fired(s, d, v)
            hit = any(RuleReader.matches(r, s, d, v) for r in changed)
            if default_diff and (not fa or not fb):
                hit = True
            if prio_diff and (len({r["then"] for r in fa}) > 1 or len({r["then"] for r in fb}) > 1):
                hit = True
            if hit:
                foot.add((pid, rid))
    allp = {(p, r) for p in pairs for r in recs}
    t3 = [("changed-rule footprint heuristic", foot), ("predict every record changes", allp), ("predict no changes", set())]
    for mname in ("tree", "logreg"):
        p1 = t1_preds[f"{mname}, per policy, full train split"]
        dd = set()
        for pid in pairs:
            a, b = pid.split("__")
            for rid in recs:
                if p1[f"{a}|{rid}|tool_or_action"] != p1[f"{b}|{rid}|tool_or_action"]:
                    dd.add((pid, rid))
        t3.append((f"diff of {mname} per-policy T1 predictions", dd))
    ref_d = set()
    for pid in pairs:
        a, b = pid.split("__")
        for rid in recs:
            if ref[f"{a}|{rid}|tool_or_action"] != ref[f"{b}|{rid}|tool_or_action"]:
                ref_d.add((pid, rid))
    t3.insert(0, ("diff of reference compiler decisions", ref_d))
    for name, pred in t3:
        results["t3"].append({"baseline": name, **score_t3(gold, pred, pairs, recs)})
    results["t3"].append({"baseline": "LLM reading both policy files (slot)", "note": "not run"})

    # --- T5 policy files ---
    cases = read_jsonl(DATA / "t5_policy_files.jsonl")

    def verdict_compiler(strict):
        def fn(c):
            try:
                PolicyCompiler.from_file(MALFORMED_DIR / Path(c["file"]).name, strict=strict)
                return "accept"
            except Exception:
                return "reject"
        return fn

    def verdict_yaml(c):
        try:
            return "accept" if isinstance(yaml.safe_load(c["yaml"]), dict) else "reject"
        except yaml.YAMLError:
            return "reject"

    legacy = json.loads((RESULTS / "t5_v2.0.0_measured.json").read_text(encoding="utf-8"))
    results["t5"].append({"baseline": "predict-then-compile v2.0.0 loader (measured on the v2.0.0 tag, stored result)",
                          **score_t5(cases, legacy["verdicts"])})
    for name, fn in (("predict-then-compile v2.1.0 loader, strict=False (2.0.x behaviour)", verdict_compiler(False)),
                     ("predict-then-compile v2.1.0 loader, strict=True (default)", verdict_compiler(True)),
                     ("YAML parse only", verdict_yaml),
                     ("accept everything", lambda c: "accept"),
                     ("PolicySwapBench strict linter (psb.lint)", lambda c: "reject" if strict_errors(c["yaml"]) else "accept")):
        v = {c["case_id"]: fn(c) for c in cases}
        results["t5"].append({"baseline": name, **score_t5(cases, v)})

    (RESULTS / "baselines.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    (RESULTS / "baselines.md").write_text(render_md(results), encoding="utf-8")
    print(render_md(results))


def _fmt(e, setting, subset="valid", key="accuracy"):
    return f"{e[setting][subset][key]:.3f}" if setting in e else "n/a"


def render_md(res) -> str:
    L = ["# PolicySwapBench v1.0 baseline results", "",
         "Test split only. `valid` = records allowed by the taxonomy card (primary); `all` = full 9,240-record space.",
         "`labelled` = all 8 policies, train labels of the target policy may be used. "
         "`swap` = the 3 held-out policies, no labels from them may be used.", "",
         "## T1 decide", "",
         "| Baseline | Kind | labelled acc (valid) | labelled macro-F1 (valid) | labelled acc (all) | swap acc (valid) | swap macro-F1 (valid) | swap worst-policy acc |",
         "|---|---|---|---|---|---|---|---|"]
    for e in res["t1"]:
        if "labelled" not in e and "swap" not in e:
            L.append(f"| {e['baseline']} | {e['kind']} | — | — | — | — | — | — |")
            continue
        L.append(f"| {e['baseline']} | {e['kind']} | {_fmt(e,'labelled')} | {_fmt(e,'labelled',key='macro_f1')} | "
                 f"{_fmt(e,'labelled','all')} | {_fmt(e,'swap')} | {_fmt(e,'swap',key='macro_f1')} | {_fmt(e,'swap',key='worst_policy_accuracy')} |")
    L += ["", "## Speech-act gate conformance table (888 rows, all policies)", "",
          "Sensitive rows are those whose decision differs from the same policy and record under tool_or_action.", "",
          "| Baseline | accuracy | sensitive rows | sensitive-row accuracy |", "|---|---|---|---|"]
    for e in res["gate"]:
        L.append(f"| {e['baseline']} | {e['accuracy']:.3f} | {e['n_sensitive']} | {e['sensitive_accuracy']:.3f} |")
    L += ["", "## T2 explain (valid records)", "", "| Baseline | labelled exact-set | labelled mean Jaccard | swap exact-set |", "|---|---|---|---|"]
    for e in res["t2"]:
        if "labelled" in e:
            L.append(f"| {e['baseline']} | {e['labelled']['exact_set_match']:.3f} | {e['labelled']['mean_jaccard']:.3f} | {e['swap']['exact_set_match']:.3f} |")
        else:
            L.append(f"| {e['baseline']} | — | — | — |")
    L += ["", "## T3 diff (28 policy pairs, test records)", "", "| Baseline | precision | recall | micro-F1 | macro-F1 over pairs | pairs exact |", "|---|---|---|---|---|---|"]
    for e in res["t3"]:
        if "precision" in e:
            L.append(f"| {e['baseline']} | {e['precision']:.3f} | {e['recall']:.3f} | {e['micro_f1']:.3f} | {e['macro_f1_over_pairs']:.3f} | {e['pairs_exact']} |")
        else:
            L.append(f"| {e['baseline']} | — | — | — | — | — |")
    L += ["", "## T5 policy-file validation (24 files)", "", "| Baseline | core (must reject) | strict (should reject) | controls (accept) | overall acc |", "|---|---|---|---|---|"]
    for e in res["t5"]:
        L.append(f"| {e['baseline']} | {e['core']} | {e['strict']} | {e['control']} | {e['accuracy']:.3f} |")
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    main()
