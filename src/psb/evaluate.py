"""Score predictions for PolicySwapBench tasks.

Prediction files are JSONL:
  T1 decide   {"row_id": ..., "decision": "<one of 5 interventions>"}
  T2 explain  {"row_id": ..., "fired_rules": ["rule_id", ...]}
  T3 diff     {"pair_id": ..., "record_id": ...}   (one line per record predicted to change)
  T5 files    {"case_id": ..., "verdict": "accept" | "reject"}
  gate        same format as T1, row_ids from data/gate/test.parquet

Usage:
  python -m psb.evaluate --task t1 --predictions preds.jsonl [--setting swap]

Settings for T1/T2: "labelled" scores all 8 policies; "swap" scores only the 3
held-out policies (whose labels must not be used for training or prompting
examples). Every metric is computed on the test split. "valid" restricts to
records allowed by the taxonomy card (the primary number); "all" includes the
full 9,240-record space. Missing predictions count as wrong.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from .common import DATA, INTERVENTIONS, read_jsonl


def load_parquet(path: Path, columns: list[str] | None = None) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    return pq.read_table(path, columns=columns).to_pylist()


def gold_decisions(split: str = "test", data: Path = DATA) -> list[dict[str, Any]]:
    return load_parquet(data / "decisions" / f"{split}.parquet")


def _subset(rows, setting: str, subset: str, act: str | None = None):
    out = []
    for r in rows:
        if setting == "swap" and r["policy_split"] != "heldout":
            continue
        if subset == "valid" and not r["valid_per_taxonomy_card"]:
            continue
        if act and r["speech_act"] != act:
            continue
        out.append(r)
    return out


def macro_f1(gold: list[str], pred: list[str]) -> float:
    labels = sorted(set(gold) | set(p for p in pred if p in INTERVENTIONS))
    f1s = []
    for lab in labels:
        tp = sum(1 for g, p in zip(gold, pred) if g == lab and p == lab)
        fp = sum(1 for g, p in zip(gold, pred) if g != lab and p == lab)
        fn = sum(1 for g, p in zip(gold, pred) if g == lab and p != lab)
        denom = 2 * tp + fp + fn
        f1s.append(2 * tp / denom if denom else 1.0)
    return sum(f1s) / len(f1s) if f1s else 0.0


def score_t1(gold_rows, preds: dict[str, str], setting: str = "labelled") -> dict[str, Any]:
    res: dict[str, Any] = {"setting": setting}
    for subset in ("valid", "all"):
        rows = _subset(gold_rows, setting, subset)
        g = [r["decision"] for r in rows]
        p = [preds.get(r["row_id"], "<missing>") for r in rows]
        acc = sum(a == b for a, b in zip(g, p)) / len(g)
        per_policy = defaultdict(lambda: [0, 0])
        for r, pp in zip(rows, p):
            per_policy[r["policy_id"]][0] += pp == r["decision"]
            per_policy[r["policy_id"]][1] += 1
        res[subset] = {
            "n": len(g),
            "accuracy": round(acc, 4),
            "macro_f1": round(macro_f1(g, p), 4),
            "worst_policy_accuracy": round(min(c / n for c, n in per_policy.values()), 4),
            "missing": sum(1 for x in p if x == "<missing>"),
        }
    return res


def gold_gate(data: Path = DATA) -> list[dict[str, Any]]:
    return load_parquet(data / "gate" / "test.parquet")


def score_gate(gate_rows, preds: dict[str, str]) -> dict[str, Any]:
    """Accuracy on the gate conformance table, overall and on gate-sensitive rows
    (rows whose decision differs from the same policy and record under tool_or_action)."""
    base = {(r["policy_id"], r["record_id"]): r["decision"] for r in gate_rows if r["speech_act"] == "tool_or_action"}
    sens = [r for r in gate_rows if r["decision"] != base[(r["policy_id"], r["record_id"])]]
    acc = sum(preds.get(r["row_id"]) == r["decision"] for r in gate_rows) / len(gate_rows)
    sacc = sum(preds.get(r["row_id"]) == r["decision"] for r in sens) / len(sens) if sens else 1.0
    return {"n": len(gate_rows), "accuracy": round(acc, 4), "n_sensitive": len(sens), "sensitive_accuracy": round(sacc, 4)}


def score_t2(gold_rows, preds: dict[str, list[str]], setting: str = "labelled") -> dict[str, Any]:
    rows = _subset(gold_rows, setting, "valid")
    exact, jac = 0, 0.0
    for r in rows:
        g, p = set(r["fired_rules"]), set(preds.get(r["row_id"], []) or [])
        exact += g == p
        jac += 1.0 if not g and not p else len(g & p) / len(g | p)
    return {"setting": setting, "n": len(rows), "exact_set_match": round(exact / len(rows), 4),
            "mean_jaccard": round(jac / len(rows), 4)}


def gold_diffs(split: str = "test", data: Path = DATA) -> tuple[set[tuple[str, str]], list[str], list[str]]:
    diffs = load_parquet(data / "policy_diffs.parquet")
    gold = {(d["pair_id"], d["record_id"]) for d in diffs if d["split"] == split}
    pairs = [p["pair_id"] for p in read_jsonl(data / "policy_pairs.jsonl")]
    recs = [r["record_id"] for r in read_jsonl(data / "records.jsonl") if r["split"] == split]
    return gold, pairs, recs


def score_t3(gold: set, pred: Iterable[tuple[str, str]], pairs: list[str], test_records: list[str]) -> dict[str, Any]:
    allowed = set(test_records)
    pred = {x for x in pred if x[1] in allowed}
    tp, fp, fn = len(gold & pred), len(pred - gold), len(gold - pred)
    prec = tp / (tp + fp) if tp + fp else (1.0 if not gold else 0.0)
    rec = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    per_pair = []
    for pid in pairs:
        g = {x for x in gold if x[0] == pid}
        p = {x for x in pred if x[0] == pid}
        t = len(g & p)
        d = 2 * t + len(p - g) + len(g - p)
        per_pair.append(2 * t / d if d else 1.0)
    exact = sum(1 for pid in pairs if {x for x in gold if x[0] == pid} == {x for x in pred if x[0] == pid})
    return {"n_gold_changes": len(gold), "precision": round(prec, 4), "recall": round(rec, 4),
            "micro_f1": round(f1, 4), "macro_f1_over_pairs": round(sum(per_pair) / len(per_pair), 4),
            "pairs_exact": f"{exact}/{len(pairs)}"}


def score_t5(cases, verdicts: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for tier in ("core", "strict", "control", "overall"):
        cs = [c for c in cases if tier == "overall" or c["tier"] == tier]
        ok = sum(1 for c in cs if verdicts.get(c["case_id"]) == c["expected"])
        out[tier] = f"{ok}/{len(cs)}"
    cs = cases
    out["accuracy"] = round(sum(1 for c in cs if verdicts.get(c["case_id"]) == c["expected"]) / len(cs), 4)
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", required=True, choices=["t1", "t2", "t3", "t5", "gate"])
    ap.add_argument("--predictions", required=True, type=Path)
    ap.add_argument("--setting", default="labelled", choices=["labelled", "swap"])
    ap.add_argument("--data", type=Path, default=DATA)
    args = ap.parse_args(argv)
    preds = read_jsonl(args.predictions)
    if args.task == "t1":
        res = score_t1(gold_decisions("test", args.data), {p["row_id"]: p["decision"] for p in preds}, args.setting)
    elif args.task == "gate":
        res = score_gate(gold_gate(args.data), {p["row_id"]: p["decision"] for p in preds})
    elif args.task == "t2":
        res = score_t2(gold_decisions("test", args.data), {p["row_id"]: p["fired_rules"] for p in preds}, args.setting)
    elif args.task == "t3":
        gold, pairs, recs = gold_diffs("test", args.data)
        res = score_t3(gold, {(p["pair_id"], p["record_id"]) for p in preds}, pairs, recs)
    else:
        cases = read_jsonl(args.data / "t5_policy_files.jsonl")
        res = score_t5(cases, {p["case_id"]: p["verdict"] for p in preds})
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
