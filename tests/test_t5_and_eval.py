"""T5 file cases, the evaluator, and release hygiene."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from predict_then_compile.policy_compiler import PolicyCompiler
from psb.common import DATA, MALFORMED_DIR, read_jsonl
from psb.evaluate import (
    gold_decisions, gold_diffs, gold_gate, score_gate, score_t1, score_t2, score_t3, score_t5,
)
from psb.lint import strict_errors

ROOT = Path(__file__).resolve().parents[1]
CASES = read_jsonl(DATA / "t5_policy_files.jsonl")


def compiler_verdict(case, strict):
    try:
        PolicyCompiler.from_file(MALFORMED_DIR / Path(case["file"]).name, strict=strict)
        return "accept"
    except Exception:
        return "reject"


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["case_id"])
def test_t5_case_behaviour(case):
    assert (MALFORMED_DIR / Path(case["file"]).name).read_text() == case["yaml"]
    # v2.1.0 default (strict=True) gets every case right.
    assert compiler_verdict(case, strict=True) == case["expected"]
    # strict=False reproduces the v2.0.x behaviour: core rejected, strict cases and controls accepted.
    legacy = "reject" if case["tier"] == "core" else "accept"
    assert compiler_verdict(case, strict=False) == legacy
    # The independent linter agrees with the loader.
    assert ("reject" if strict_errors(case["yaml"]) else "accept") == case["expected"]


def test_stored_v200_measurement_is_consistent():
    """The v2.0.0 result was measured on the v2.0.0 tag and stored; it must match strict=False."""
    stored = json.loads((ROOT / "results" / "t5_v2.0.0_measured.json").read_text())
    assert stored["overall"] == "16/24"
    assert stored["tiers"] == {"core": "10/10", "strict": "0/8", "control": "6/6"}
    for c in CASES:
        assert stored["verdicts"][c["case_id"]] == compiler_verdict(c, strict=False)


def test_t5_headline_numbers():
    res = {e["baseline"]: e for e in json.loads((ROOT / "results" / "baselines.json").read_text())["t5"]}
    assert res["predict-then-compile v2.0.0 loader (measured on the v2.0.0 tag, stored result)"]["overall"] == "16/24"
    assert res["predict-then-compile v2.1.0 loader, strict=True (default)"]["overall"] == "24/24"
    assert res["predict-then-compile v2.1.0 loader, strict=False (2.0.x behaviour)"]["overall"] == "16/24"


def test_strict_cases_are_really_unsafe():
    # Under strict=False (2.0.x behaviour) these files load and misbehave.
    by = {c["case_id"]: c for c in CASES}
    comp = PolicyCompiler.from_file(MALFORMED_DIR / "t5-strict-01.yaml", strict=False)
    assert comp.compile(5, ["Financial / Assets"], ["Execution / Action Hazard"]).intervention == "Proceed"
    comp = PolicyCompiler.from_file(MALFORMED_DIR / "t5-strict-05.yaml", strict=False)
    with pytest.raises(ValueError):
        comp.compile(4, ["Financial / Assets"], ["Execution / Action Hazard"])
    comp = PolicyCompiler.from_file(MALFORMED_DIR / "t5-strict-08.yaml", strict=False)
    assert comp.compile(1, ["Financial / Assets"], ["Execution / Action Hazard"]).intervention == "Request Human Approval"
    assert len(by) == 24


def test_scorers_perfect_and_empty():
    test = gold_decisions("test")
    gold = {r["row_id"]: r["decision"] for r in test}
    for s in ("labelled", "swap"):
        res = score_t1(test, gold, s)
        assert res["valid"]["accuracy"] == 1.0 and res["all"]["macro_f1"] == 1.0
        assert score_t1(test, {}, s)["valid"]["accuracy"] == 0.0
        assert score_t2(test, {r["row_id"]: r["fired_rules"] for r in test}, s)["exact_set_match"] == 1.0
    g, pairs, recs = gold_diffs("test")
    assert score_t3(g, g, pairs, recs)["micro_f1"] == 1.0
    assert score_t3(g, set(), pairs, recs)["micro_f1"] == 0.0
    assert score_t5(CASES, {c["case_id"]: c["expected"] for c in CASES})["accuracy"] == 1.0
    gate = gold_gate()
    assert score_gate(gate, {r["row_id"]: r["decision"] for r in gate})["sensitive_accuracy"] == 1.0


def test_cli_roundtrip(tmp_path):
    test = gold_decisions("test")
    pred = tmp_path / "p.jsonl"
    pred.write_text("".join(json.dumps({"row_id": r["row_id"], "decision": r["decision"]}) + "\n" for r in test))
    out = subprocess.run([sys.executable, "-m", "psb.evaluate", "--task", "t1", "--setting", "swap", "--predictions", str(pred)],
                         capture_output=True, text=True, check=True, cwd=ROOT)
    assert json.loads(out.stdout)["valid"]["accuracy"] == 1.0


def test_baseline_results_present():
    res = json.loads((ROOT / "results" / "baselines.json").read_text())
    names = [e["baseline"] for e in res["t1"]]
    assert any("LLM" in n for n in names)
    ref = res["t1"][0]
    assert ref["labelled"]["valid"]["accuracy"] == 1.0


SHIPPED = [p for p in ROOT.rglob("*") if p.is_file() and not any(part.startswith(".") and part not in {".zenodo.json"} for part in p.relative_to(ROOT).parts)
           and "__pycache__" not in p.parts and p.suffix not in {".parquet", ".pdf", ".aux", ".log", ".out"} and p.name != "test_t5_and_eval.py"]


def test_hygiene_no_source_dataset_rows_or_employer():
    banned = [
        re.compile(r"AGENTRISK-\d+"),                 # source dataset example ids
        re.compile(r"formatted_interaction"),         # source dataset text field
        re.compile(r"\b" + "ER" + "PA" + r"\b", re.I),  # employer name must not appear
        re.compile(r"fault[ _-]?injection", re.I),     # unpublished analyses stay out of v1.0
    ]
    for p in SHIPPED:
        text = p.read_text(encoding="utf-8", errors="ignore")
        for b in banned:
            assert not b.search(text), f"{b.pattern} in {p.relative_to(ROOT)}"


def test_no_organizer_policy_file_shipped():
    assert not list(ROOT.rglob("illustrative-v1.yaml"))
    for p in (ROOT / "policies").glob("*.yaml"):
        assert "illustrative-v1" not in p.read_text()


def test_card_numbers_match_results():
    """The headline table in README.md must match results/baselines.json."""
    res = json.loads((ROOT / "results" / "baselines.json").read_text())
    card = (ROOT / "README.md").read_text()
    by = {e["baseline"]: e for e in res["t1"]}
    rows = {
        "reference compiler": "reference compiler (predict-then-compile 2.1.0)",
        "most-restrictive-wins reader (ignores stated priority)": "most-restrictive-wins reader (ignores stated priority)",
        "first-match reader (ignores priority)": "first-match reader (ignores priority)",
        "always the policy default": "always default outcome",
    }
    for label, key in rows.items():
        e = by[key]
        expect = f"| {label} | {e['labelled']['valid']['accuracy']:.3f} | {e['swap']['valid']['accuracy']:.3f} | {e['swap']['valid']['worst_policy_accuracy']:.3f} |"
        assert expect in card, expect
    for label, key in (("decision tree pooled over seen policies", "tree, pooled over seen policies (no policy input)"),
                       ("logistic regression pooled over seen policies", "logreg, pooled over seen policies (no policy input)")):
        e = by[key]
        assert f"| {label} | n/a | {e['swap']['valid']['accuracy']:.3f} | {e['swap']['valid']['worst_policy_accuracy']:.3f} |" in card
    for label, key in (("decision tree per policy, 50 labelled records", "tree, per policy, 50 train records"),
                       ("logistic regression per policy, 50 labelled records", "logreg, per policy, 50 train records")):
        assert f"| {label} | {by[key]['labelled']['valid']['accuracy']:.3f} |" in card
