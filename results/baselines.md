# PolicySwapBench v1.0 baseline results

Test split only. `valid` = records allowed by the taxonomy card (primary); `all` = full 9,240-record space.
`labelled` = all 8 policies, train labels of the target policy may be used. `swap` = the 3 held-out policies, no labels from them may be used.

## T1 decide

| Baseline | Kind | labelled acc (valid) | labelled macro-F1 (valid) | labelled acc (all) | swap acc (valid) | swap macro-F1 (valid) | swap worst-policy acc |
|---|---|---|---|---|---|---|---|
| reference compiler (predict-then-compile 2.1.0) | reference | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| independent rule reader (full semantics) | deterministic | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| first-match reader (ignores priority) | deterministic | 0.940 | 0.880 | 0.948 | 0.960 | 0.933 | 0.942 |
| last-match reader (ignores priority) | deterministic | 0.930 | 0.883 | 0.938 | 0.939 | 0.910 | 0.905 |
| most-restrictive-wins reader (ignores stated priority) | deterministic | 0.980 | 0.948 | 0.982 | 0.977 | 0.966 | 0.938 |
| always default outcome | trivial | 0.456 | 0.219 | 0.468 | 0.534 | 0.259 | 0.473 |
| always Abstain / Block | trivial | 0.257 | 0.082 | 0.247 | 0.293 | 0.090 | 0.077 |
| majority class per policy (train labels) | trivial | 0.504 | 0.276 | 0.517 | n/a | n/a | n/a |
| logreg, per policy, full train split | ML (labelled) | 0.985 | 0.984 | 0.986 | n/a | n/a | n/a |
| logreg, per policy, 50 train records | ML (labelled) | 0.798 | 0.735 | 0.804 | n/a | n/a | n/a |
| tree, per policy, full train split | ML (labelled) | 1.000 | 1.000 | 1.000 | n/a | n/a | n/a |
| tree, per policy, 50 train records | ML (labelled) | 0.813 | 0.747 | 0.820 | n/a | n/a | n/a |
| majority class over seen policies | trivial | n/a | n/a | n/a | 0.390 | 0.112 | 0.223 |
| logreg, pooled over seen policies (no policy input) | ML (swap) | n/a | n/a | n/a | 0.472 | 0.302 | 0.403 |
| tree, pooled over seen policies (no policy input) | ML (swap) | n/a | n/a | n/a | 0.473 | 0.287 | 0.408 |
| LLM with policy text in prompt | LLM (slot) | — | — | — | — | — | — |

## Speech-act gate conformance table (888 rows, all policies)

Sensitive rows are those whose decision differs from the same policy and record under tool_or_action.

| Baseline | accuracy | sensitive rows | sensitive-row accuracy |
|---|---|---|---|
| reference compiler (predict-then-compile 2.1.0) | 1.000 | 8 | 1.000 |
| independent rule reader (full semantics) | 1.000 | 8 | 1.000 |
| reader without speech-act gate | 0.991 | 8 | 0.000 |
| first-match reader (ignores priority) | 0.987 | 8 | 1.000 |
| logreg, per policy, full train split | 0.923 | 8 | 0.000 |
| tree, per policy, full train split | 0.991 | 8 | 0.000 |

## T2 explain (valid records)

| Baseline | labelled exact-set | labelled mean Jaccard | swap exact-set |
|---|---|---|---|
| reference compiler / full reader | 1.000 | 1.000 | 1.000 |
| first-match reader (one rule) | 0.842 | 0.918 | 0.879 |
| no rules | 0.456 | 0.456 | 0.534 |
| LLM (slot) | — | — | — |

## T3 diff (28 policy pairs, test records)

| Baseline | precision | recall | micro-F1 | macro-F1 over pairs | pairs exact |
|---|---|---|---|---|---|
| diff of reference compiler decisions | 1.000 | 1.000 | 1.000 | 1.000 | 28/28 |
| changed-rule footprint heuristic | 0.726 | 1.000 | 0.841 | 0.839 | 0/28 |
| predict every record changes | 0.596 | 1.000 | 0.747 | 0.735 | 0/28 |
| predict no changes | 0.000 | 0.000 | 0.000 | 0.000 | 0/28 |
| diff of tree per-policy T1 predictions | 1.000 | 1.000 | 1.000 | 1.000 | 28/28 |
| diff of logreg per-policy T1 predictions | 0.985 | 0.983 | 0.984 | 0.985 | 5/28 |
| LLM reading both policy files (slot) | — | — | — | — | — |

## T5 policy-file validation (24 files)

| Baseline | core (must reject) | strict (should reject) | controls (accept) | overall acc |
|---|---|---|---|---|
| predict-then-compile v2.0.0 loader (measured on the v2.0.0 tag, stored result) | 10/10 | 0/8 | 6/6 | 0.667 |
| predict-then-compile v2.1.0 loader, strict=False (2.0.x behaviour) | 10/10 | 0/8 | 6/6 | 0.667 |
| predict-then-compile v2.1.0 loader, strict=True (default) | 10/10 | 8/8 | 6/6 | 1.000 |
| YAML parse only | 2/10 | 0/8 | 6/6 | 0.333 |
| accept everything | 0/10 | 0/8 | 6/6 | 0.250 |
| PolicySwapBench strict linter (psb.lint) | 10/10 | 8/8 | 6/6 | 1.000 |
