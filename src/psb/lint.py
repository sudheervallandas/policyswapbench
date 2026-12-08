"""Strict policy validator used as the T5 reference.

Tier "core" errors are what Predict-then-Compile v2.0.0 already rejected at load
time. Tier "strict" errors are mistakes that v2.0.0 accepted silently but that
make a rule inert, change semantics without warning, or crash later at runtime.
Version 2.1.0 rejects both tiers by default (strict=True). This linter is an
independent implementation, kept as a cross-check and as a stand-alone tool.
"""

from __future__ import annotations

from typing import Any

import yaml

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
