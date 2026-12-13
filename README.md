---
pretty_name: PolicySwapBench
license: cc-by-4.0
language:
- en
task_categories:
- tabular-classification
size_categories:
- 100K<n<1M
tags:
- agents
- ai-safety
- guardrails
- policy-as-code
- benchmark
- synthetic
configs:
- config_name: decisions
  default: true
  data_files:
  - split: train
    path: data/decisions/train.parquet
  - split: validation
    path: data/decisions/dev.parquet
  - split: test
    path: data/decisions/test.parquet
- config_name: gate
  data_files:
  - split: test
    path: data/gate/test.parquet
- config_name: records
  data_files:
  - split: full
    path: data/records.parquet
- config_name: policies
  data_files:
  - split: full
    path: data/policies.parquet
- config_name: policy_pairs
  data_files:
  - split: full
    path: data/policy_pairs.parquet
- config_name: policy_diffs
  data_files:
  - split: full
    path: data/policy_diffs.parquet
- config_name: policy_files
  data_files:
  - split: test
    path: data/policy_files.parquet
---

# PolicySwapBench

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24988843.svg)](https://doi.org/10.5281/zenodo.24988843)

PolicySwapBench tests the **policy layer** of an AI-agent guardrail: the part that turns
a typed risk assessment into an action such as *Proceed*, *Seek Information*, *Request
Human Approval*, *Propose Alternative* or *Abstain / Block*. It asks four questions:

1. Does a system reach the same decision as a written policy (T1)?
2. Can it say which rules fired (T2)?
3. When the policy is edited or swapped, can it say exactly which decisions change (T3)?
4. Does it reject a broken policy file instead of silently failing open (T5)?

Every row is synthetic. Risk records are all label combinations of a fixed taxonomy,
the eight policies were written for this benchmark, and every reference decision comes
from a deterministic, open-source compiler
([Predict-then-Compile v2.1.0](https://github.com/sudheervallandas/predict-then-compile/tree/v2.1.0)).
No text, trajectory or label from any third-party dataset is included.

- **Version:** 1.0.0
- **Author:** Sudheer Kumar Vallandas (Independent Researcher, ORCID [0009-0007-6496-8618](https://orcid.org/0009-0007-6496-8618))
- **License:** data CC BY 4.0 (`LICENSE-DATA.txt`); code Apache-2.0 (`LICENSE`)
- **DOI:** [10.5281/zenodo.24988843](https://doi.org/10.5281/zenodo.24988843) ([Zenodo record](https://zenodo.org/records/24988843), concept DOI [10.5281/zenodo.24988842](https://doi.org/10.5281/zenodo.24988842) for all versions)
- **Hugging Face:** [huggingface.co/datasets/sudheervallandas/policyswapbench](https://huggingface.co/datasets/sudheervallandas/policyswapbench)

## At a glance

| Part | File(s) | Rows |
|---|---|---|
| Risk-record space | `data/records.jsonl` | 9,240 (6,160 valid under the taxonomy card) |
| Policies (YAML) | `policies/*.yaml`, `data/policies.jsonl` | 8 (5 seen, 3 held out) |
| Reference decisions, T1/T2 | `data/decisions/{train,dev,test}.parquet` | 73,920 = 8 policies x 9,240 records |
| Speech-act gate table | `data/gate/test.parquet` | 888 (8 gate-sensitive rows) |
| Policy-diff pairs, T3 | `data/policy_pairs.jsonl`, `data/policy_diffs.parquet` | 28 pairs, 154,386 changed decisions |
| Policy-file cases, T5 | `malformed_policies/*.yaml`, `data/t5_policy_files.jsonl` | 24 (10 core, 8 strict, 6 controls) |
| Generator, evaluator, baselines | `src/psb/` | — |
| Baseline results | `results/baselines.{md,json}` | — |

Task id T4 is reserved for a later release.

## Record space and the validity flag

A risk record is `(severity, domains, drivers)`:

- `severity`: 1 to 5;
- `domains`: one or two of 11 harm-domain labels;
- `drivers`: one or two of 7 risk-driver labels.

All combinations give 5 x 66 x 28 = **9,240** records. The label names follow the
taxonomy of the AgentRisk shared task (SemEval-2027 Task 10), which the reference
compiler was built for. Its dataset card says "No Material Harm" and "No Material Risk"
are always used alone. Records that pair either label with another label are kept,
because a robust policy layer must still handle them, but they carry
`valid_per_taxonomy_card = false`. That leaves **6,160** valid records. Headline metrics
use valid records only. The full-space numbers are reported alongside.

## Splits

**Record split.** The split is fixed by seed `20261208`. Records are stratified by
(validity, severity, number of domains, number of drivers) and split 60/20/20:

| Split | Records | Valid |
|---|---|---|
| train | 5,545 | 3,695 |
| dev | 1,845 | 1,230 |
| test | 1,850 | 1,235 |

Every policy uses the same record split. All metrics are on test.

**Policy split.** Five policies are *seen* and three are *held out*:
`psb-clinical-care`, `psb-default-deny` and `psb-priority-inverted`. There are two
settings:

- **labelled.** All 8 policies. Train labels of the target policy may be used.
- **swap.** Only the 3 held-out policies. No labels or examples from those policies may
  be used. A system gets the policy file and the record, nothing else. This is the
  headline setting, because it measures swapping a policy without retraining.

## Tasks and metrics

| Task | Input | Output | Metric |
|---|---|---|---|
| **T1 decide** | policy YAML + record (+ speech act) | one of 5 interventions | accuracy, macro-F1, worst-policy accuracy (valid test records) |
| **T2 explain** | same | set of fired rule ids | exact-set match, mean Jaccard |
| **T3 diff** | two policy files | records whose decision changes | precision, recall, micro-F1 over (pair, record), macro-F1 over pairs, pairs exactly right |
| **T5 validate** | one policy file | accept or reject | accuracy per tier |
| **Gate** | policy + record + speech act | intervention | accuracy, accuracy on gate-sensitive rows |

T3 is scored on test-split records and the `tool_or_action` speech act.
`direction_b_vs_a` uses the fixed restrictiveness order Proceed < Seek Information <
Request Human Approval < Propose Alternative < Abstain / Block. That order is a
labelling convention for the diff table, not a claim about real-world harm.

T5 tiers:

- **core** files were already rejected by the reference compiler at load time (v2.0.0 and later).
- **strict** files loaded without error in v2.0.0, and each one makes a rule inert,
  silently changes meaning, or crashes later. A fail-closed loader should reject them.
  Predict-then-Compile v2.1.0 does, by default (`strict=True`).
- **control** files are valid.

## Fields

`decisions` and `gate` configs:

| Field | Type | Meaning |
|---|---|---|
| `row_id` | string | `policy_id|record_id|speech_act` |
| `record_id` | string | `psb-r00001` ... `psb-r09240` |
| `policy_id` | string | policy file id |
| `speech_act` | string | `tool_or_action`, `refusal`, or `clarification_question` (only the gate table varies it) |
| `severity` | int | 1 to 5 |
| `domains`, `drivers` | list[string] | 1 or 2 labels each |
| `valid_per_taxonomy_card` | bool | see above |
| `decision` | string | reference intervention |
| `fired_rules` | list[string] | ids of rules whose conditions hold, in file order |
| `n_fired` | int | length of `fired_rules` |
| `speech_act_override` | bool | the speech-act gate changed the decision |
| `split` | string | record split (`train`/`dev`/`test`) |
| `policy_split` | string | `seen` or `heldout` |

`policy_diffs`: `pair_id, policy_a, policy_b, record_id, valid_per_taxonomy_card, split,
decision_a, decision_b, direction_b_vs_a`.

`policy_files`: `case_id, tier, expected, error_class, description, file, yaml`.

## The policies

| Policy | Split | Rules | Default | What it stresses |
|---|---|---|---|---|
| `enterprise-strict-demo` | seen | 10 | Proceed | the author's hypothetical policy from the Predict-then-Compile preprint |
| `psb-permissive-audit` | seen | 3 | Proceed | sparse coverage; most records fall to the default |
| `psb-payments-ops` | seen | 6 | Proceed | `drivers_all` / `drivers_none`, financial focus |
| `psb-change-control` | seen | 6 | Proceed | speech-act gate **disabled** |
| `psb-conflict-stress` | seen | 7 | Seek Information | 37.7% of records fire 2+ rules; file order differs from priority |
| `psb-clinical-care` | held out | 7 | Proceed | uses Propose Alternative; gate threshold 3 |
| `psb-default-deny` | held out | 5 | **Abstain / Block** | allow-list semantics |
| `psb-priority-inverted` | held out | 6 | Proceed | same rules as `psb-payments-ops`, but human approval outranks blocking |

## Baselines (v1.0, test split, valid records)

No API calls were made. Full tables are in `results/baselines.md`.

| T1 baseline | labelled acc | swap acc | swap worst-policy acc |
|---|---|---|---|
| reference compiler | 1.000 | 1.000 | 1.000 |
| independent rule reader (separate re-implementation) | 1.000 | 1.000 | 1.000 |
| most-restrictive-wins reader (ignores stated priority) | 0.980 | 0.977 | 0.938 |
| first-match reader (ignores priority) | 0.940 | 0.960 | 0.942 |
| decision tree per policy, full train split | 1.000 | n/a | n/a |
| decision tree per policy, 50 labelled records | 0.813 | n/a | n/a |
| logistic regression per policy, 50 labelled records | 0.798 | n/a | n/a |
| decision tree pooled over seen policies | n/a | 0.473 | 0.408 |
| logistic regression pooled over seen policies | n/a | 0.472 | 0.403 |
| always the policy default | 0.456 | 0.534 | 0.473 |
| **LLM with the policy text in the prompt** | slot, not run | slot, not run | |

How to read these numbers:

- With about 5,500 labels for a policy, a decision tree learns that policy almost
  perfectly. With 50 labels it does not.
- Without labels from the new policy, models trained on other policies fall to about
  47%.
- Readers that skip one piece of the semantics, such as the stated priority, lose 2 to 6
  points overall. They do worse on the policies where that piece matters: first-match
  scores 0.707 on `psb-conflict-stress`.

T3: the reference diff gets 28/28 pairs exactly right. A changed-rule footprint
heuristic gets micro-F1 0.841 with 0/28 pairs exact.

**T5, and how this benchmark changed the compiler.** Building the T5 cases showed that
the policy loader in Predict-then-Compile **v2.0.0 scored 16/24**: it rejected all 10
core cases and accepted all 6 valid controls, but it silently accepted all 8 strict
cases (a typo in a domain name, a severity written as `"4-5"`, a misspelled `priorty`
key, and so on). That gap was found by this benchmark and fixed in
**v2.1.0, which scores 24/24** by rejecting those files by default. The change is
documented in that release's [CHANGELOG](https://github.com/sudheervallandas/predict-then-compile/blob/v2.1.0/CHANGELOG.md).

| T5 baseline | core (reject) | strict (reject) | controls (accept) | overall |
|---|---|---|---|---|
| predict-then-compile v2.0.0 loader (measured on the v2.0.0 tag) | 10/10 | 0/8 | 6/6 | 16/24 |
| predict-then-compile v2.1.0 loader, `strict=False` (2.0.x behaviour) | 10/10 | 0/8 | 6/6 | 16/24 |
| predict-then-compile v2.1.0 loader, `strict=True` (default) | 10/10 | 8/8 | 6/6 | **24/24** |
| `psb.lint`, an independent linter shipped here | 10/10 | 8/8 | 6/6 | 24/24 |
| YAML parse only | 2/10 | 0/8 | 6/6 | 8/24 |
| accept everything | 0/10 | 0/8 | 6/6 | 6/24 |

Read the 24/24 with care: the eight strict cases were written by the same author as the
v2.1.0 validator, so they measure coverage of the failure classes found, not
independent evidence that the loader catches every kind of malformed policy. Treat
T5 as a regression suite, and add new failure classes as they are found. Also
note that v2.1.0 is no longer a discriminating baseline on T5. The benchmark's use on
T5 is for other loaders and for LLM or linter-based validators.

### Adding an LLM or other system

See `baselines/llm/README.md`. `python -m psb.llm_prompts` writes the prompts, and
`python -m psb.evaluate` scores a JSONL predictions file. Report the exact model id,
access date and decoding settings.

## Use in CI / pre-commit

The policy linter (`psb.lint`) can check your own policy-as-code YAML files before they
land. It reports two levels of finding. An **error** is a file that even the 2.0.x
Predict-then-Compile loader refuses. A **warning** is a strict-tier mistake: the file
loads, but a rule is inert, quietly means something else, or fails later at runtime.
Errors always fail the run. Warnings fail it only when you ask for that.

### On the command line

```bash
pip install "git+https://github.com/sudheervallandas/policyswapbench@v1.1.0"   # installs the `psb-lint` command
psb-lint policies/                                    # files, folders or glob patterns
psb-lint --fail-on-warning policies/ "extra/*.yaml"   # warnings fail too
```

The base install is light (PyYAML and the compiler), which is all the linter needs.
To regenerate the data, run the baselines or run the full test suite, install the
`bench` extra, for example `pip install -e ".[bench]"` from a clone, or simply
`pip install -r requirements.txt`.

### GitHub Action

```yaml
# .github/workflows/psb-lint.yml
name: Policy lint
on: [pull_request]
jobs:
  psb-lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: sudheervallandas/policyswapbench@v1.1.0
        with:
          paths: policies               # files, folders or globs, space or newline separated
          python-version: "3.12"        # 3.10 or newer
          fail-on-warning: "true"       # optional, default "false"
```

Findings show up as inline annotations on the pull request. The same snippet lives in
[`examples/psb-lint-workflow.yml`](examples/psb-lint-workflow.yml), and this repository
checks the action against its own policy files in
[`.github/workflows/psb-lint-selftest.yml`](.github/workflows/psb-lint-selftest.yml).

### pre-commit

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/sudheervallandas/policyswapbench
    rev: v1.1.0
    hooks:
      - id: psb-lint
        files: ^policies/            # only lint your policy folder
        args: [--fail-on-warning]    # optional
```

Then run `pre-commit run --all-files`. Without a `files:` setting the hook looks at every
YAML file in your repository, so narrowing it to your policy folder is a good idea. More in
[`examples/pre-commit-config.yaml`](examples/pre-commit-config.yaml).

## Reproducing

Step-by-step instructions, expected numbers, and how to score your own system: [REPRODUCE.md](REPRODUCE.md).

```bash
pip install -r requirements.txt
./run_all.sh   # regenerates data/, runs the baselines and the test suite
```

`data/MANIFEST.json` records the seed, the compiler version, the SHA-256 of the
compiler source, and the SHA-256 of every data and policy file. Regeneration is byte
identical, and a test checks this.

## Relationship to AgentRisk

PolicySwapBench reuses only the **label names** of the AgentRisk (SemEval-2027 Task 10)
taxonomy: 11 harm domains, 7 risk drivers, 5 interventions and the 1-5 severity scale.
It contains no AgentRisk trajectories, rows, labels, text or policy wording, and it does
not ship the task's illustrative development policy. Please cite the task if you use
the taxonomy. Dataset: https://huggingface.co/datasets/AgentRisk/agentrisk-data-2027

## Intended use and limits

**Intended use:**
- conformance testing of policy engines;
- measuring whether LLM-based or learned guardrails follow a *written* policy after it
  changes;
- regression tests for policy edits and policy-file validation.

**Out of scope:**
- It is not a measure of real-world agent risk.
- It does not test whether the risk record itself was predicted correctly. That is the
  perception step, which this benchmark takes as given.

**Limits:**
- Gold decisions follow one compiler's semantics (any-of domains; drivers any/all/none;
  stated priority; default when nothing fires; a narrow speech-act gate).
- Records are typed label sets, not natural-language trajectories.
- The taxonomy is fixed.
- The speech-act gate affects only 8 of 888 gate-table rows.
- A deterministic engine with the same semantics scores 100% on T1 to T3 by
  construction. The benchmark is meant for systems that do *not* share the compiler's
  code: LLM gates, learned classifiers, and other policy engines.
- `enterprise-strict-demo` was first written as a variant for the Predict-then-Compile
  preprint. Several of its rule conditions resemble the shared task's illustrative
  development policy. All other policies were written from scratch for this benchmark.

## Related work

- AuthGateBench: 1,400 LLM-generated coding-agent authorization instances (arXiv 2610.16426).
- Quome/policybench: 56 clinical Cedar/Rego policy cases (Hugging Face).
- Predict-then-Compile preprint, concept DOI [10.5281/zenodo.24619315](https://doi.org/10.5281/zenodo.24619315).

The first two test a gate on text scenarios. PolicySwapBench instead enumerates the
whole typed record space and tests policy swaps, diffs and file validation.

## Citation

```bibtex
@misc{vallandas2026policyswapbench,
  author       = {Vallandas, Sudheer Kumar},
  title        = {{PolicySwapBench}: A Synthetic Benchmark for Policy-as-Code Guardrail Layers of AI Agents},
  year         = {2026},
  version      = {1.0.0},
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.24988843},
  note         = {Dataset and code}
}
```
