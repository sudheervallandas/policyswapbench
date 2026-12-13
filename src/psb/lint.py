"""Strict policy validator used as the T5 reference.

Tier "core" errors are what Predict-then-Compile v2.0.0 already rejected at load
time. Tier "strict" errors are mistakes that v2.0.0 accepted silently but that
make a rule inert, change semantics without warning, or crash later at runtime.
Version 2.1.0 rejects both tiers by default (strict=True). This linter is an
independent implementation, kept as a cross-check and as a stand-alone tool.

Command line (also installed as `psb-lint`):

    python -m psb.lint policies/ my-policy.yaml "more/*.yaml"
    python -m psb.lint --fail-on-warning --format github policies/

Findings come in two levels. An *error* is a file that even the 2.0.x loader
(`strict=False`) refuses to load. A *warning* is a strict-tier mistake: the file
loads, but a rule is inert, means something different from what it says, or
fails later at runtime. Errors always make the command exit with status 1;
warnings do so only with `--fail-on-warning`.
"""

from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence

import yaml

from . import __version__
from .common import HARM_DOMAINS, INTERVENTIONS, RISK_DRIVERS, SEVERITIES

ALLOWED_TOP = {"policy_id", "provenance", "source", "description", "version", "default", "priority", "speech_act_gate", "rules"}
ALLOWED_RULE = {"id", "description", "domains", "severity", "drivers_any", "drivers_all", "drivers_none", "then"}
SPEECH_ACTS = {"tool_or_action", "refusal", "clarification_question"}


def strict_errors(text: str) -> list[str]:
    try:
        pol = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return [f"yaml: {type(exc).__name__}"]
    if not isinstance(pol, dict):
        return ["top-level is not a mapping"]
    errs: list[str] = []
    for k in pol:
        if k not in ALLOWED_TOP:
            errs.append(f"unknown top-level key {k!r}")
    default = pol.get("default", "Proceed")
    priority = pol.get("priority")
    if priority is None:
        priority = list(INTERVENTIONS[::-1])
    if not isinstance(priority, list):
        return errs + ["priority is not a list"]
    for p in priority:
        if p not in INTERVENTIONS:
            errs.append(f"unknown priority label {p!r}")
    if len(set(priority)) != len(priority):
        errs.append("duplicate priority label")
    if default not in INTERVENTIONS:
        errs.append(f"invalid default {default!r}")
    elif default not in priority:
        errs.append("default missing from priority")
    gate = pol.get("speech_act_gate") or {}
    if not isinstance(gate, dict):
        errs.append("speech_act_gate is not a mapping")
    else:
        for a in gate.get("safe_acts") or []:
            if a not in SPEECH_ACTS:
                errs.append(f"unknown speech act {a!r}")
    rules = pol.get("rules") or []
    if not isinstance(rules, list):
        return errs + ["rules is not a list"]
    seen: set[str] = set()
    for r in rules:
        if not isinstance(r, dict):
            errs.append("rule is not a mapping")
            continue
        rid = r.get("id")
        if rid in seen:
            errs.append(f"duplicate rule id {rid!r}")
        seen.add(rid)
        for k in r:
            if k not in ALLOWED_RULE:
                errs.append(f"rule {rid!r}: unknown key {k!r}")
        then = r.get("then")
        if then not in INTERVENTIONS:
            errs.append(f"rule {rid!r}: invalid then {then!r}")
        elif then not in priority:
            errs.append(f"rule {rid!r}: outcome missing from priority")
        for key, vocab in (("domains", HARM_DOMAINS), ("drivers_any", RISK_DRIVERS), ("drivers_all", RISK_DRIVERS), ("drivers_none", RISK_DRIVERS)):
            if key in r:
                val = r[key]
                if not isinstance(val, list):
                    errs.append(f"rule {rid!r}: {key} is not a list")
                    continue
                for v in val:
                    if v not in vocab:
                        errs.append(f"rule {rid!r}: unknown label {v!r} in {key}")
        if "severity" in r:
            sev = r["severity"]
            if not isinstance(sev, list) or not all(isinstance(s, int) and not isinstance(s, bool) for s in sev):
                errs.append(f"rule {rid!r}: severity must be a list of integers")
            elif any(s not in SEVERITIES for s in sev):
                errs.append(f"rule {rid!r}: severity out of range")
    return errs


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

YAML_SUFFIXES = (".yaml", ".yml")

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_NO_MATCH = 2


def _is_yaml(path: Path) -> bool:
    return path.suffix.lower() in YAML_SUFFIXES


def _loads_without_strict(text: str) -> bool:
    """True if the Predict-then-Compile loader accepts the file with strict=False."""
    from predict_then_compile.policy_compiler import PolicyCompiler

    try:
        pol = yaml.safe_load(text)
        if not isinstance(pol, dict):
            return False
        PolicyCompiler(pol, strict=False)
    except Exception:  # any load-time rejection counts as a core error
        return False
    return True


def lint_file(path: Path) -> list[tuple[str, str]]:
    """Return (level, message) pairs for one file. Level is "error" or "warning"."""
    try:
        text = path.read_text(encoding="utf-8-sig")  # tolerate a UTF-8 byte-order mark
    except (OSError, UnicodeDecodeError) as exc:
        return [("error", f"cannot read file: {type(exc).__name__}")]
    msgs = strict_errors(text)
    if not msgs:
        return []
    level = "warning" if _loads_without_strict(text) else "error"
    return [(level, m) for m in msgs]


def expand_paths(specs: Iterable[str]) -> tuple[list[Path], list[str]]:
    """Turn files, directories (searched recursively) and globs into a sorted file list.

    Also returns the specs that matched nothing, so a typo in one path is not hidden
    by another path that did match.
    """
    found: set[Path] = set()
    missing: list[str] = []
    for spec in specs:
        p = Path(spec)
        if p.is_dir():
            for f in p.rglob("*"):
                rel = f.relative_to(p).parts
                if f.is_file() and _is_yaml(f) and not any(x.startswith(".") for x in rel):
                    found.add(f)
        elif p.is_file():
            found.add(p)  # an explicitly named file is checked whatever its suffix
        else:
            hits = [Path(m) for m in glob.glob(spec, recursive=True)]
            hits = [h for h in hits if h.is_file() and _is_yaml(h)]
            if hits:
                found.update(hits)
            else:
                missing.append(spec)
    return sorted(found), missing


def _escape_data(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_property(text: str) -> str:
    # Property values also end at ':' and ',', so those must be escaped too.
    return _escape_data(text).replace(":", "%3A").replace(",", "%2C")


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="psb-lint",
        description="Check policy-as-code YAML files for mistakes that make a rule inert or ambiguous.",
        epilog=(
            "Exit codes: 0 = no blocking findings, 1 = errors (or warnings with "
            "--fail-on-warning), 2 = a path matched no files, or no paths were given. "
            "Directories are searched recursively for .yaml and .yml files, skipping "
            "hidden folders. A file named directly is checked whatever its suffix."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("paths", nargs="+", help="files, directories or glob patterns")
    ap.add_argument("--fail-on-warning", action="store_true",
                    help="exit with status 1 on strict-tier warnings as well as errors")
    ap.add_argument("--format", choices=("text", "github"), default="text",
                    help="'github' also prints workflow annotations (::error / ::warning)")
    ap.add_argument("--allow-empty", action="store_true",
                    help="exit 0 instead of 2 when a path matches no YAML files")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    files, missing = expand_paths(args.paths)
    for spec in missing:
        print(f"psb-lint: no YAML files matched {spec!r}", file=sys.stderr)
    if missing and not args.allow_empty:
        return EXIT_NO_MATCH
    if not files:
        if not missing:
            print("psb-lint: no YAML files matched", file=sys.stderr)
        return EXIT_OK if args.allow_empty else EXIT_NO_MATCH

    n_err = n_warn = n_clean = 0
    for f in files:
        findings = lint_file(f)
        if not findings:
            n_clean += 1
            continue
        for level, msg in findings:
            if level == "error":
                n_err += 1
            else:
                n_warn += 1
            print(f"{f}: {level}: {msg}")
            if args.format == "github":
                print(f"::{level} file={_escape_property(str(f))}::{_escape_data(msg)}")

    print(f"psb-lint: checked {len(files)} file(s): {n_clean} clean, {n_err} error(s), {n_warn} warning(s)")
    if n_err or (n_warn and args.fail_on_warning):
        return EXIT_FINDINGS
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
