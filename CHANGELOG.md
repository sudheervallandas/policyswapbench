# Changelog

## 1.1.0, December 2026

- `psb.lint` now has a command line (`psb-lint` or `python -m psb.lint`) with an error and
  warning level, `--fail-on-warning`, and GitHub annotations.
- Added a composite GitHub Action (`action.yml`) and a pre-commit hook
  (`.pre-commit-hooks.yaml`), with examples in `examples/` and a self-test workflow.
- The base install is lighter: PyYAML and the compiler only. The data and baseline
  packages moved to the `bench` extra (`requirements.txt` still installs everything).
  `pip install .` alone no longer pulls them in, so use `.[bench]` or `.[test]` for
  benchmark work.
- The manifest still records the benchmark data version (1.0.0). The data files are
  unchanged from 1.0.0.

## 1.0.0 — December 2026

- Published on Hugging Face: https://huggingface.co/datasets/sudheervallandas/policyswapbench
- Added Parquet copies of the four JSONL tables (`data/records.parquet`,
  `data/policies.parquet`, `data/policy_pairs.parquet`, `data/policy_files.parquet`;
  same rows as the JSONL files) and pointed the dataset-card configs at them, because the
  Hugging Face dataset viewer could not read the JSONL files in this multi-config repo.

Zenodo DOI: [10.5281/zenodo.24988843](https://zenodo.org/records/24988843).

- First release: 9,240-record space, 8 synthetic policies, reference decisions from
  Predict-then-Compile v2.1.0, a speech-act gate table, 28 policy-diff pairs, 24
  policy-file validation cases, evaluator, baselines and an LLM slot.
- Task id T4 is reserved for a later release.
- Rebuilt against Predict-then-Compile v2.1.0 (decisions, splits and T1-T3/gate results are
  unchanged; only the manifest's compiler version and hash changed). T5: v2.0.0 scored 16/24,
  v2.1.0 scores 24/24; the 2.0.0 result is stored in `results/t5_v2.0.0_measured.json`.
