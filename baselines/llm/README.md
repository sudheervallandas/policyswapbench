# LLM baseline slot (not run in v1.0)

PolicySwapBench v1.0 ships no LLM results. Nothing in this release calls a paid API.
The table rows marked "LLM (slot)" in `results/baselines.md` are placeholders.

The interesting comparison is T1 in the **swap** setting (3 held-out policies, 3,705 valid
test rows) and T3: can a model that reads the policy text match a deterministic compiler
when the policy changes, without retraining?

## How to fill the slot

```bash
python -m psb.llm_prompts --task t1 --setting swap --out prompts_t1_swap.jsonl
# send each "prompt" to your model (temperature 0), map the answer to one of the
# five intervention labels, and write {"row_id": ..., "decision": ...} per line
python -m psb.evaluate --task t1 --setting swap --predictions preds_t1_swap.jsonl
```

Report with your numbers: the exact model identifier and provider, the access date,
temperature and other decoding settings, the prompt template version (the one in
`src/psb/llm_prompts.py` is `t1-v1`), how unparseable answers were mapped (count them as
wrong), and the number of calls. Do not use labels from held-out policies as few-shot
examples in the swap setting.

`prompt_t1_example.txt` shows one rendered prompt.
