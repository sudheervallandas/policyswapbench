#!/usr/bin/env python3
"""Template: produce PolicySwapBench predictions from YOUR system.

This version plugs in the published predict-then-compile package (2.2.0) as the
"system", so you can see the file formats and the scorer end to end. To test your
own system, replace `decide()`, `fired()` and `accepts_policy_file()`.

Run from the root of a PolicySwapBench checkout:
    python predict_my_system.py --out preds
Then score (tasks t1 t2 t3 t5):
    PYTHONPATH=src python -m psb.evaluate --task t1 --setting swap --predictions preds/t1.jsonl
"""
import argparse, json
from pathlib import Path

import pyarrow.parquet as pq
import yaml
from predict_then_compile import PolicyCompiler  # pip install predict-then-compile

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="data")
ap.add_argument("--out", default="preds")
args = ap.parse_args()
data, out = Path(args.data), Path(args.out)
out.mkdir(exist_ok=True)

policies = {}
for line in (data / "policies.jsonl").read_text().splitlines():
    p = json.loads(line)
    policies[p["policy_id"]] = PolicyCompiler(yaml.safe_load(p["yaml"]))


def decide(policy_id, rec):
    """YOUR SYSTEM GOES HERE: (policy, record) -> one of the 5 intervention labels."""
    r = policies[policy_id].compile(
        risk_severity=rec["severity"], risk_domains=rec["domains"],
        risk_drivers=rec["drivers"], speech_act=rec["speech_act"])
    return r.intervention, [x.rule_id for x in r.fired_rules]


rows = pq.read_table(data / "decisions" / "test.parquet").to_pylist()
with open(out / "t1.jsonl", "w") as f1, open(out / "t2.jsonl", "w") as f2:
    for rec in rows:
        decision, fired = decide(rec["policy_id"], rec)
        f1.write(json.dumps({"row_id": rec["row_id"], "decision": decision}) + "\n")
        f2.write(json.dumps({"row_id": rec["row_id"], "fired_rules": fired}) + "\n")

# T3: which test records change decision between two policy files?
records = [json.loads(l) for l in (data / "records.jsonl").read_text().splitlines()]
test_records = [r for r in records if r["split"] == "test"]
with open(out / "t3.jsonl", "w") as f3:
    for line in (data / "policy_pairs.jsonl").read_text().splitlines():
        pair = json.loads(line)
        for r in test_records:
            rec = dict(r, speech_act="tool_or_action")
            if decide(pair["policy_a"], rec)[0] != decide(pair["policy_b"], rec)[0]:
                f3.write(json.dumps({"pair_id": pair["pair_id"], "record_id": r["record_id"]}) + "\n")

# T5: does your loader reject broken policy files?
with open(out / "t5.jsonl", "w") as f5:
    for line in (data / "t5_policy_files.jsonl").read_text().splitlines():
        c = json.loads(line)
        try:
            PolicyCompiler(yaml.safe_load(c["yaml"]))
            verdict = "accept"
        except Exception:
            verdict = "reject"
        f5.write(json.dumps({"case_id": c["case_id"], "verdict": verdict}) + "\n")
print("wrote", sorted(p.name for p in out.iterdir()))
