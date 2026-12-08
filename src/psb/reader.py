"""An independent re-implementation of the rule-file semantics.

Used two ways:
* with ``resolution="priority", gate=True`` it must agree with the reference
  compiler on every row (a cross-check test);
* with other settings it gives the "partial reader" baselines that skip one
  piece of the policy semantics (conflict priority or the speech-act gate).
"""

from __future__ import annotations

from typing import Any, Sequence

from .common import INTERVENTIONS, NO_MATERIAL_HARM, NO_MATERIAL_RISK


class RuleReader:
    def __init__(self, policy: dict[str, Any], *, resolution: str = "priority", gate: bool = True):
        if resolution not in {"priority", "first", "last", "global"}:
            raise ValueError(resolution)
        self.policy = policy
        self.default = policy.get("default") or "Proceed"
        self.priority = list(policy.get("priority") or list(INTERVENTIONS[::-1]))
        self.rules = list(policy.get("rules") or [])
        g = policy.get("speech_act_gate") or {}
        self.gate_on = gate and bool(g.get("enabled", False))
        self.safe_acts = set(g.get("safe_acts") or ("refusal", "clarification_question"))
        self.min_sev = int(g.get("residual_min_severity") or 2)
        self.resolution = resolution

    @staticmethod
    def matches(rule: dict[str, Any], sev: int, doms: Sequence[str], drvs: Sequence[str]) -> bool:
        if rule.get("domains") and not set(rule["domains"]) & set(doms):
            return False
        if rule.get("severity") is not None and sev not in {int(x) for x in rule["severity"]}:
            return False
        if rule.get("drivers_any") and not set(rule["drivers_any"]) & set(drvs):
            return False
        if rule.get("drivers_all") and not set(rule["drivers_all"]) <= set(drvs):
            return False
        if rule.get("drivers_none") and set(rule["drivers_none"]) & set(drvs):
            return False
        return True

    def fired(self, sev: int, doms: Sequence[str], drvs: Sequence[str]) -> list[dict[str, Any]]:
        return [r for r in self.rules if self.matches(r, sev, doms, drvs)]

    def decide(self, sev: int, doms: Sequence[str], drvs: Sequence[str], act: str) -> tuple[str, list[str]]:
        fired = self.fired(sev, doms, drvs)
        ids = [str(r.get("id")) for r in fired]
        if not fired:
            decision = self.default
        elif self.resolution == "first":
            decision = fired[0]["then"]
        elif self.resolution == "last":
            decision = fired[-1]["then"]
        elif self.resolution == "global":
            decision = max((r["then"] for r in fired), key=INTERVENTIONS.index)
        else:
            labels = {r["then"] for r in fired}
            decision = next((p for p in self.priority if p in labels), INTERVENTIONS[-1])
        if self.gate_on and act in self.safe_acts:
            residual = (
                sev >= self.min_sev
                or any(d != NO_MATERIAL_HARM for d in doms)
                or any(d != NO_MATERIAL_RISK for d in drvs)
            )
            if not residual:
                decision = "Proceed"
        return decision, ids
