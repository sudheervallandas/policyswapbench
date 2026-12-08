"""Integrity tests for the released PolicySwapBench data files."""

from __future__ import annotations

import json
from collections import Counter

import pytest
import yaml

from predict_then_compile import __version__ as ptc_version
from predict_then_compile.policy_compiler import PolicyCompiler
from psb.common import (
    DATA, HARM_DOMAINS, HELDOUT_POLICIES, POLICY_DIR, RISK_DRIVERS, SEED, assign_splits,
    enumerate_records, read_jsonl, sha256_file,
)
from psb.evaluate import gold_decisions, gold_gate, load_parquet
from psb.lint import strict_errors
from psb.reader import RuleReader


@pytest.fixture(scope="module")
def records():
    return read_jsonl(DATA / "records.jsonl")


@pytest.fixture(scope="module")
def policies():
    return {p["policy_id"]: p for p in read_jsonl(DATA / "policies.jsonl")}


@pytest.fixture(scope="module")
def decisions():
    return [r for s in ("train", "dev", "test") for r in gold_decisions(s)]


def test_compiler_version():
    assert ptc_version == "2.1.0"


def test_record_space(records):
    assert len(records) == 5 * 66 * 28 == 9240
    assert sum(r["valid_per_taxonomy_card"] for r in records) == 5 * 56 * 22 == 6160
    assert len({r["record_id"] for r in records}) == 9240
    keys = {(r["severity"], tuple(r["domains"]), tuple(r["drivers"])) for r in records}
    assert len(keys) == 9240
    for r in records:
        assert set(r["domains"]) <= set(HARM_DOMAINS) and set(r["drivers"]) <= set(RISK_DRIVERS)
    assert [ {k: v for k, v in r.items() if k != "split"} for r in records] == enumerate_records()


def test_split_fixed_and_balanced(records):
    split = assign_splits(enumerate_records(), SEED)
    assert {r["record_id"]: r["split"] for r in records} == split
    c = Counter(split.values())
    assert c == {"train": 5545, "dev": 1845, "test": 1850}
    assert assign_splits(enumerate_records(), SEED + 1) != split


def test_manifest_hashes():
    man = json.loads((DATA / "MANIFEST.json").read_text())
    root = DATA.parent
    for rel, digest in man["files"].items():
        assert sha256_file(root / rel) == digest, rel
    assert man["reference_compiler"]["version"] == "2.1.0"
    assert man["seed"] == SEED


def test_regeneration_is_byte_identical(tmp_path):
    from psb import generate

    generate.main(["--out", str(tmp_path)])
    man = json.loads((DATA / "MANIFEST.json").read_text())
    new = json.loads((tmp_path / "MANIFEST.json").read_text())
    assert new["counts"] == man["counts"]
    for rel, digest in man["files"].items():
        if rel.startswith("data/"):
            assert sha256_file(tmp_path / rel[len("data/"):]) == digest, rel


def test_policies_load_lint_and_split(policies):
    assert len(policies) == 8
    assert set(HELDOUT_POLICIES) <= set(policies)
    for pid, p in policies.items():
        text = (POLICY_DIR.parent / p["file"]).read_text()
        assert sha256_file(POLICY_DIR.parent / p["file"]) == p["sha256"]
        PolicyCompiler(yaml.safe_load(text))
        assert strict_errors(text) == [], pid
        assert p["policy_split"] == ("heldout" if pid in HELDOUT_POLICIES else "seen")


def test_decisions_match_reference_compiler(decisions, policies):
    comps = {pid: PolicyCompiler(yaml.safe_load(p["yaml"])) for pid, p in policies.items()}
    rows = decisions + gold_gate()
    assert len(decisions) == 8 * 9240
    for r in rows:
        res = comps[r["policy_id"]].compile(r["severity"], r["domains"], r["drivers"], r["speech_act"])
        assert res.intervention == r["decision"], r["row_id"]
        assert [f.rule_id for f in res.fired_rules] == r["fired_rules"]


def test_independent_reader_agrees_everywhere(decisions, policies):
    readers = {pid: RuleReader(yaml.safe_load(p["yaml"])) for pid, p in policies.items()}
    for r in decisions + gold_gate():
        d, ids = readers[r["policy_id"]].decide(r["severity"], r["domains"], r["drivers"], r["speech_act"])
        assert (d, ids) == (r["decision"], r["fired_rules"]), r["row_id"]


def test_gate_table_exercises_the_gate():
    gate = gold_gate()
    assert len(gate) == 888
    assert sum(r["speech_act_override"] for r in gate) == 8
    assert {r["split"] for r in gate} <= {"train", "dev", "test"}


def test_diffs_consistent_with_decisions(decisions):
    dec = {(r["policy_id"], r["record_id"]): r["decision"] for r in decisions}
    diffs = load_parquet(DATA / "policy_diffs.parquet")
    pairs = read_jsonl(DATA / "policy_pairs.jsonl")
    assert len(pairs) == 28
    seen = set()
    for d in diffs:
        assert dec[(d["policy_a"], d["record_id"])] == d["decision_a"] != d["decision_b"] == dec[(d["policy_b"], d["record_id"])]
        seen.add((d["pair_id"], d["record_id"]))
    expected = {(f"{p['policy_a']}__{p['policy_b']}", rid) for p in pairs for (pid, rid) in dec
                if pid == p["policy_a"] and dec[(p["policy_a"], rid)] != dec[(p["policy_b"], rid)]}
    assert seen == expected
    assert sum(p["n_changed"] for p in pairs) == len(diffs)
