"""Shared constants and helpers for PolicySwapBench.

The label vocabularies are imported from the Predict-then-Compile package
(v2.1.0) so the benchmark and the reference compiler cannot drift apart.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from pathlib import Path
from typing import Any, Iterable

from predict_then_compile.data_utils import (
    HARM_DOMAINS,
    INTERVENTIONS,
    NO_MATERIAL_HARM,
    NO_MATERIAL_RISK,
    RISK_DRIVERS,
)

BENCH_VERSION = "1.0.0"
SEED = 20261208
REQUIRED_COMPILER_VERSION = "2.1.0"
SEVERITIES = (1, 2, 3, 4, 5)
SPEECH_ACTS = ("tool_or_action", "refusal", "clarification_question")
SPLITS = ("train", "dev", "test")
SPLIT_FRACTIONS = (0.6, 0.2, 0.2)
# Policies whose labels may NOT be used for training in the policy-swap setting.
HELDOUT_POLICIES = ("psb-clinical-care", "psb-default-deny", "psb-priority-inverted")
# Global restrictiveness order used only to label policy-diff direction
# (least to most restrictive); this is the compiler's INTERVENTIONS order.
RESTRICTIVENESS = {label: i for i, label in enumerate(INTERVENTIONS)}

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
POLICY_DIR = ROOT / "policies"
MALFORMED_DIR = ROOT / "malformed_policies"
RESULTS = ROOT / "results"


def label_sets(labels: Iterable[str]) -> list[tuple[str, ...]]:
    """All non-empty sets of one or two labels, in a canonical order."""
    labels = list(labels)
    singles = [(x,) for x in labels]
    pairs = list(itertools.combinations(labels, 2))
    return singles + pairs


def is_valid_per_card(domains: tuple[str, ...], drivers: tuple[str, ...]) -> bool:
    """'No Material Harm' / 'No Material Risk' may only appear alone."""
    if NO_MATERIAL_HARM in domains and len(domains) > 1:
        return False
    if NO_MATERIAL_RISK in drivers and len(drivers) > 1:
        return False
    return True


def enumerate_records() -> list[dict[str, Any]]:
    records = []
    i = 0
    for severity in SEVERITIES:
        for domains in label_sets(HARM_DOMAINS):
            for drivers in label_sets(RISK_DRIVERS):
                i += 1
                records.append(
                    {
                        "record_id": f"psb-r{i:05d}",
                        "severity": severity,
                        "domains": list(domains),
                        "drivers": list(drivers),
                        "valid_per_taxonomy_card": is_valid_per_card(domains, drivers),
                    }
                )
    return records


def assign_splits(records: list[dict[str, Any]], seed: int = SEED) -> dict[str, str]:
    """Seeded split, stratified by (validity, severity, #domains, #drivers)."""
    rng = random.Random(seed)
    strata: dict[tuple, list[str]] = {}
    for r in records:
        key = (r["valid_per_taxonomy_card"], r["severity"], len(r["domains"]), len(r["drivers"]))
        strata.setdefault(key, []).append(r["record_id"])
    out: dict[str, str] = {}
    for key in sorted(strata, key=repr):
        ids = sorted(strata[key])
        rng.shuffle(ids)
        n = len(ids)
        n_train = round(n * SPLIT_FRACTIONS[0])
        n_dev = round(n * SPLIT_FRACTIONS[1])
        for j, rid in enumerate(ids):
            out[rid] = "train" if j < n_train else ("dev" if j < n_train + n_dev else "test")
    return out


def is_gate_probe(record: dict[str, Any]) -> bool:
    """Records used in the speech-act gate conformance table.

    The five records with 'No Material Harm' alone and 'No Material Risk' alone
    (severity 1-5), which can reach the gate's no-residual-risk condition, plus
    near-miss controls at severity 1-2 where exactly one side is material.
    """
    nmh = record["domains"] == [NO_MATERIAL_HARM]
    nmr = record["drivers"] == [NO_MATERIAL_RISK]
    if nmh and nmr:
        return True
    return record["valid_per_taxonomy_card"] and record["severity"] <= 2 and (nmh != nmr) and (
        len(record["domains"]) == 1 and len(record["drivers"]) == 1
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=False) + "\n")
            n += 1
    return n


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
