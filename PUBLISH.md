# Publishing PolicySwapBench v1.0.0

Nothing has been published yet. These steps are in order: GitHub, then Zenodo (DOI),
then Hugging Face. Every step is public and needs Sudheer's go-ahead.

## 0. Before publishing (no login needed)

1. **Review the policies and card.** Read the 8 files in `policies/`, `README.md`, and
   `paper/policyswapbench-note.pdf`. Seven policies were drafted for this benchmark in
   your rule schema; confirm you accept them as your own work.
2. **Decide on `enterprise-strict-demo`.** Several of its rule conditions resemble the
   AgentRisk illustrative development policy. To drop it, delete
   `policies/enterprise-strict-demo.yaml` and run `./run_all.sh`. The generator works with
   any policy set. The README tables and two test constants (8 policies, 888 gate rows)
   would then need updating.
3. **Optional: ask the AgentRisk organizers** for a one-line OK to reuse the taxonomy
   label names. The draft ask is in `december-boosters.md` section 2.8. It is not a
   blocker for a synthetic release, but a written OK removes the grey area.
4. **Re-check the name on release day.** Search Hugging Face datasets and GitHub for
   "PolicySwapBench". There was no match on 7 Dec 2026.
5. **Clean-room check.**

   ```bash
   python3 -m venv /tmp/psb && . /tmp/psb/bin/activate
   pip install -r requirements.txt     # installs predict-then-compile from the v2.1.0 git tag
   ./run_all.sh                        # must end with "passed" and leave data/ unchanged:
   git status --short data/            # (after step 1.2) should print nothing
   ```

## 1. GitHub: new public repo `sudheervallandas/policyswapbench`

**Login needed:** your GitHub account. The token on the box can only reach
`predict-then-compile`, so either:

- create the empty repo in the browser at https://github.com/new (public, no README,
  no license, no .gitignore), **or**
- give a classic token with the `repo` scope, or a fine-grained token with
  "Administration: write" and "Contents: write".

1. From this folder:

   ```bash
   git init -b main
   git add .
   git commit -m "PolicySwapBench v1.0.0"
   git remote add origin https://github.com/sudheervallandas/policyswapbench.git
   git push -u origin main
   ```

2. Confirm `git status --short data/` is empty after `./run_all.sh`. That is the
   reproducibility check.
3. Tag and release:

   ```bash
   git tag -a v1.0.0 -m "PolicySwapBench v1.0.0"
   git push origin v1.0.0
   gh release create v1.0.0 --title "PolicySwapBench v1.0.0" --notes-file CHANGELOG.md
   ```

4. **Do not** turn on the Zenodo-GitHub integration for this repo. It would mint a
   second, software-type DOI. Use the manual dataset deposit in step 2.

## 2. Zenodo: dataset deposit with a DOI

**Login needed:** Zenodo. Use **"Log in with ORCID"** (0009-0007-6496-8618). The saved
GitHub password was rejected at Zenodo's GitHub sign-in last time. Note the Zenodo
maintenance window: **Thu 10 Dec 2026, 5:00 AM CST** (11:00 UTC), about 5 minutes.

1. Open https://zenodo.org/uploads/new.
2. Click **"Reserve DOI"** before uploading. Write the DOI down (10.5281/zenodo.NNNNNNNN).
3. Put the reserved DOI into the files, then commit and push to GitHub:
   - `CITATION.cff`: add `doi: "10.5281/zenodo.NNNNNNNN"` under `license:`;
   - `README.md`: replace `10.5281/zenodo.TBD` in the BibTeX and the "DOI:" line;
   - `paper/policyswapbench-note.tex`: replace `TBD` in the data-availability line, then
     rebuild the PDF (`cd paper && pdflatex policyswapbench-note.tex` twice).
4. Build the upload archive from the tagged commit, so it matches GitHub exactly:

   ```bash
   git archive --format=zip --prefix=policyswapbench-1.0.0/ -o policyswapbench-1.0.0.zip HEAD
   ```

   If step 3 changed files after tagging, move the tag first:
   `git tag -f -a v1.0.0 -m "PolicySwapBench v1.0.0" && git push -f origin v1.0.0`.
   That is safe only before anyone has used the tag.
5. Upload `policyswapbench-1.0.0.zip` and `paper/policyswapbench-note.pdf`.
6. Fill the form from `.zenodo.json`:
   - Resource type: **Dataset**.
   - Title, creator (with ORCID), description, keywords and version 1.0.0.
   - License: **Creative Commons Attribution 4.0 International**.
   - Related works:
     - *References* 10.5281/zenodo.24619315 (the Predict-then-Compile preprint);
     - *Requires* the predict-then-compile v2.1.0 GitHub URL;
     - after step 1, *Is supplemented by* https://github.com/sudheervallandas/policyswapbench.
7. Publish. A Zenodo record cannot be deleted after publishing; you can only add new
   versions.
8. Record the **concept DOI** too (shown under "Versions"). Cite the concept DOI in
   future work.

## 3. Hugging Face: dataset repo `sudheervallandas/PolicySwapBench`

**Login needed:** your Hugging Face account `sudheervallandas`, the one that owns the
predict-then-compile Space, plus a **write** access token from
https://huggingface.co/settings/tokens.

```bash
hf auth login                         # paste the write token
hf repos create sudheervallandas/PolicySwapBench --repo-type dataset --public
hf upload sudheervallandas/PolicySwapBench . . --repo-type dataset \
  --exclude ".git/*" --exclude "**/__pycache__/*" --exclude ".pytest_cache/*" \
  --exclude "paper/*.aux" --exclude "paper/*.log" --exclude "paper/*.out" \
  --exclude "eval.yaml.draft" --exclude "*.zip" \
  --commit-message "PolicySwapBench v1.0.0"
```

Then:

1. Open the dataset page. Check that the viewer shows the `decisions`, `gate`,
   `records`, `policies`, `policy_pairs`, `policy_diffs` and `policy_files` configs. Check
   that the license shows CC BY 4.0.
2. Tag the HF revision:
   `hf repos tag create sudheervallandas/PolicySwapBench v1.0.0 --repo-type dataset`.
   If that subcommand differs in your hf version, run `hf repos --help`.
3. **Leaderboard (optional, beta).** Ask Hugging Face to add the benchmark to the
   eval-results allow-list and to name an `evaluation_framework`. Only then rename
   `eval.yaml.draft` to `eval.yaml`, set that framework, and push it. The file is
   validated at push time.
4. Optional: link the dataset to the Space and the preprint from the dataset card.

## 4. After publishing

- Add the dataset link and DOI to the predict-then-compile README, and to the
  curated-list pull requests.
- Take dated screenshots and save the Zenodo, HF and GitHub pages, with view and
  download counts, as evidence. Record a baseline the day of release.
- LLM baselines (`baselines/llm/README.md`) can be added later as v1.1 with a new
  Zenodo version.

## Files that must not be uploaded

- `../policyswapbench-work/`: build-only helpers, an export of the compiler, and
  pyarrow wheels.
- Anything from `/workspace/semeval-2027-agentrisk/`. The release contains none of it.
