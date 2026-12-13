"""Generate every PolicySwapBench data file from the policies and a seed.

Usage:
    python -m psb.generate [--seed 20261208] [--out data]

Everything except the record split is a deterministic function of the policy
files and the reference compiler; the seed only fixes the split. Re-running with
the same seed, policies and compiler version reproduces byte-identical files
(checked against data/MANIFEST.json by the tests).
"""

from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import yaml

import predict_then_compile
from predict_then_compile.policy_compiler import PolicyCompiler

from .common import BENCH_VERSION
from .common import (
    HELDOUT_POLICIES,
    MALFORMED_DIR,
    POLICY_DIR,
    REQUIRED_COMPILER_VERSION,
    RESTRICTIVENESS,
    ROOT,
    SEED,
    SPEECH_ACTS,
    SPLITS,
    DATA,
    assign_splits,
    enumerate_records,
    is_gate_probe,
    sha256_file,
    write_jsonl,
)
from .malformed import CASES

def load_policies() -> dict[str, tuple[Path, dict]]:
    out = {}
    for path in sorted(POLICY_DIR.glob("*.yaml")):
        pol = yaml.safe_load(path.read_text(encoding="utf-8"))
        out[pol["policy_id"]] = (path, pol)
    return out


def _schemas():
    import pyarrow as pa

    decision = pa.schema([
        ("row_id", pa.string()), ("record_id", pa.string()), ("policy_id", pa.string()),
        ("speech_act", pa.string()), ("severity", pa.int8()), ("domains", pa.list_(pa.string())),
        ("drivers", pa.list_(pa.string())), ("valid_per_taxonomy_card", pa.bool_()),
        ("decision", pa.string()), ("fired_rules", pa.list_(pa.string())), ("n_fired", pa.int16()),
        ("speech_act_override", pa.bool_()), ("split", pa.string()), ("policy_split", pa.string()),
    ])
    diff = pa.schema([
        ("pair_id", pa.string()), ("policy_a", pa.string()), ("policy_b", pa.string()),
        ("record_id", pa.string()), ("valid_per_taxonomy_card", pa.bool_()), ("split", pa.string()),
        ("decision_a", pa.string()), ("decision_b", pa.string()), ("direction_b_vs_a", pa.string()),
    ])
    return decision, diff


DECISION_SCHEMA, DIFF_SCHEMA = _schemas()


def write_parquet(path: Path, rows: list[dict], schema) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.Table.from_pylist(rows, schema=schema)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Fixed writer settings so the file is reproducible byte for byte.
    pq.write_table(table, path, compression="zstd", use_dictionary=True, write_statistics=False)

def write_viewer_parquet(path: Path, rows: list[dict]) -> None:
    """Write a Parquet copy of a JSONL table for the Hugging Face dataset viewer.

    These copies were first added by hand (commit 6c81622). The schema is inferred
    from the rows, then adjusted to match those published files byte for byte:
    list children are named ``item`` and ``severity`` is stored as int8.
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.Table.from_pylist(rows)
    fields = []
    for f in table.schema:
        if pa.types.is_list(f.type):
            f = pa.field(f.name, pa.list_(pa.field("item", f.type.value_type, nullable=f.type.value_field.nullable)),
                         nullable=f.nullable)
        if f.name == "severity":
            f = pa.field("severity", pa.int8(), nullable=f.nullable)
        fields.append(f)
    table = table.cast(pa.schema(fields))
    pq.write_table(table, path, compression="zstd", use_dictionary=True, write_statistics=False)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", type=Path, default=DATA)
    ap.add_argument("--jsonl-export", type=Path, default=None,
                    help="also write the large tables as JSONL into this folder (not part of the release)")
    args = ap.parse_args(argv)
    if predict_then_compile.__version__ != REQUIRED_COMPILER_VERSION:
        raise SystemExit(
            f"Reference compiler must be predict-then-compile {REQUIRED_COMPILER_VERSION}, "
            f"found {predict_then_compile.__version__}"
        )
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    # A. record space and split
    records = enumerate_records()
    split_of = assign_splits(records, args.seed)
    for r in records:
        r["split"] = split_of[r["record_id"]]
    write_jsonl(out / "records.jsonl", records)
    write_viewer_parquet(out / "records.parquet", records)

    # B. policies
    policies = load_policies()
    pol_rows = []
    compilers = {}
    for pid, (path, pol) in policies.items():
        compilers[pid] = PolicyCompiler(pol)
        pol_rows.append({
            "policy_id": pid,
            "file": f"policies/{path.name}",
            "sha256": sha256_file(path),
            "policy_split": "heldout" if pid in HELDOUT_POLICIES else "seen",
            "default": compilers[pid].default,
            "priority": compilers[pid].priority,
            "speech_act_gate": compilers[pid].speech_act_gate,
            "n_rules": len(compilers[pid].rules),
            "yaml": path.read_text(encoding="utf-8"),
        })
    missing = set(HELDOUT_POLICIES) - set(policies)
    if missing:
        raise SystemExit(f"held-out policies missing: {missing}")
    write_jsonl(out / "policies.jsonl", pol_rows)
    write_viewer_parquet(out / "policies.parquet", pol_rows)

    # C. reference decisions (T1 decide, T2 explain).
    # Main table: every policy x record for the tool_or_action speech act.
    # Gate table: every policy x gate-probe record x all three speech acts
    # (a small conformance set, published as a single test split).
    tables: dict[str, dict[str, list[dict]]] = {"decisions": {s: [] for s in SPLITS}, "gate": {"test": []}}
    decision_of: dict[tuple[str, str], str] = {}
    for pid in policies:
        comp = compilers[pid]
        psplit = "heldout" if pid in HELDOUT_POLICIES else "seen"
        for r in records:
            jobs = [("decisions", "tool_or_action")]
            if is_gate_probe(r):
                jobs += [("gate", act) for act in SPEECH_ACTS]
            for table, act in jobs:
                res = comp.compile(r["severity"], r["domains"], r["drivers"], act)
                row = {
                    "row_id": f"{pid}|{r['record_id']}|{act}",
                    "record_id": r["record_id"],
                    "policy_id": pid,
                    "speech_act": act,
                    "severity": r["severity"],
                    "domains": r["domains"],
                    "drivers": r["drivers"],
                    "valid_per_taxonomy_card": r["valid_per_taxonomy_card"],
                    "decision": res.intervention,
                    "fired_rules": [f.rule_id for f in res.fired_rules],
                    "n_fired": len(res.fired_rules),
                    "speech_act_override": res.speech_act_override,
                    "split": r["split"],
                    "policy_split": psplit,
                }
                # The gate table is a conformance probe set: all rows are test rows.
                tables[table][r["split"] if table == "decisions" else "test"].append(row)
                if table == "decisions":
                    decision_of[(pid, r["record_id"])] = res.intervention
    for table, by_split in tables.items():
        for s, rows in by_split.items():
            rows.sort(key=lambda x: x["row_id"])
            write_parquet(out / table / f"{s}.parquet", rows, DECISION_SCHEMA)
            if args.jsonl_export:
                write_jsonl(args.jsonl_export / table / f"{s}.jsonl", rows)

    # D. policy diffs (T3), on the tool_or_action speech act
    pair_rows, diff_rows = [], []
    for a, b in itertools.combinations(sorted(policies), 2):
        pair_id = f"{a}__{b}"
        n = {"looser": 0, "stricter": 0}
        for r in records:
            da = decision_of[(a, r["record_id"])]
            db = decision_of[(b, r["record_id"])]
            if da == db:
                continue
            ra, rb = RESTRICTIVENESS[da], RESTRICTIVENESS[db]
            direction = "stricter" if rb > ra else "looser"
            n[direction] += 1
            diff_rows.append({
                "pair_id": pair_id, "policy_a": a, "policy_b": b, "record_id": r["record_id"],
                "valid_per_taxonomy_card": r["valid_per_taxonomy_card"], "split": r["split"],
                "decision_a": da, "decision_b": db, "direction_b_vs_a": direction,
            })
        pair_rows.append({
            "pair_id": pair_id, "policy_a": a, "policy_b": b,
            "n_changed": n["looser"] + n["stricter"], "n_stricter": n["stricter"], "n_looser": n["looser"],
        })
    write_jsonl(out / "policy_pairs.jsonl", pair_rows)
    write_viewer_parquet(out / "policy_pairs.parquet", pair_rows)
    write_parquet(out / "policy_diffs.parquet", diff_rows, DIFF_SCHEMA)
    if args.jsonl_export:
        write_jsonl(args.jsonl_export / "policy_diffs.jsonl", diff_rows)

    # F. malformed-policy cases (T5)
    MALFORMED_DIR.mkdir(parents=True, exist_ok=True)
    t5_rows = []
    for c in CASES:
        fname = f"{c['case_id']}.yaml"
        (MALFORMED_DIR / fname).write_text(c["yaml"], encoding="utf-8")
        t5_rows.append({k: c[k] for k in ("case_id", "tier", "expected", "error_class", "description")}
                       | {"file": f"malformed_policies/{fname}", "yaml": c["yaml"]})
    write_jsonl(out / "t5_policy_files.jsonl", t5_rows)
    write_viewer_parquet(out / "policy_files.parquet", t5_rows)

    # Manifest
    data_files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "MANIFEST.json")
    file_hashes = {f"data/{p.relative_to(out).as_posix()}": sha256_file(p) for p in data_files}
    for p in sorted(POLICY_DIR.glob("*.yaml")) + sorted(MALFORMED_DIR.glob("*.yaml")):
        file_hashes[p.relative_to(ROOT).as_posix()] = sha256_file(p)
    manifest = {
        "benchmark": "PolicySwapBench",
        "version": BENCH_VERSION,
        "seed": args.seed,
        "reference_compiler": {
            "package": "predict-then-compile",
            "version": predict_then_compile.__version__,
            "policy_compiler_sha256": sha256_file(Path(predict_then_compile.policy_compiler.__file__)),
            "source": "https://github.com/sudheervallandas/predict-then-compile/tree/v2.1.0",
        },
        "counts": {
            "records": len(records),
            "records_valid_per_card": sum(r["valid_per_taxonomy_card"] for r in records),
            "policies": len(policies),
            "decision_rows": sum(len(v) for v in tables["decisions"].values()),
            "decision_rows_by_split": {s: len(v) for s, v in tables["decisions"].items()},
            "gate_rows": sum(len(v) for v in tables["gate"].values()),
            "gate_rows_with_override": sum(r["speech_act_override"] for v in tables["gate"].values() for r in v),
            "policy_pairs": len(pair_rows),
            "policy_diff_rows": len(diff_rows),
            "t5_cases": len(t5_rows),
        },
        "files": file_hashes,
    }
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], indent=2))


if __name__ == "__main__":
    main()
