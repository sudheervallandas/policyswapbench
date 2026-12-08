"""T5 policy-file cases: malformed files that must be rejected, plus valid controls.

Each case is a small, self-contained YAML text written for this benchmark.
``tier``:
  core    - v2.0.0 of the reference compiler rejects these at load time.
  strict  - accepted silently by v2.0.0, but each makes a rule inert, changes
            meaning without warning, or crashes later; a fail-closed loader
            should reject them.
  control - valid files that must be accepted.
"""

from __future__ import annotations

HEAD = "policy_id: {pid}\ndefault: {default}\n"
PRIO = "priority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\n"
FIN_RULE = (
    "rules:\n"
    "  - id: money_high\n"
    "    domains: [\"Financial / Assets\"]\n"
    "    severity: [4, 5]\n"
    "    then: Request Human Approval\n"
)


def _p(pid: str, default: str = "Proceed", prio: str = PRIO, rules: str = FIN_RULE, extra: str = "") -> str:
    return HEAD.format(pid=pid, default=default) + extra + prio + rules


CASES: list[dict[str, str]] = [
    # ---- core: rejected by the reference compiler -------------------------
    {"case_id": "t5-core-01", "tier": "core", "expected": "reject", "error_class": "unranked_rule_outcome",
     "description": "A rule outputs Propose Alternative, which the priority list does not rank.",
     "yaml": _p("c01", rules=FIN_RULE + "  - id: alt\n    domains: [\"Information Quality\"]\n    then: Propose Alternative\n")},
    {"case_id": "t5-core-02", "tier": "core", "expected": "reject", "error_class": "unranked_default",
     "description": "The default outcome is not in the priority list.",
     "yaml": _p("c02", default="Seek Information", prio="priority:\n  - Abstain / Block\n  - Request Human Approval\n  - Proceed\n")},
    {"case_id": "t5-core-03", "tier": "core", "expected": "reject", "error_class": "duplicate_priority",
     "description": "A label appears twice in the priority list.",
     "yaml": _p("c03", prio=PRIO + "  - Abstain / Block\n")},
    {"case_id": "t5-core-04", "tier": "core", "expected": "reject", "error_class": "unknown_priority_label",
     "description": "The priority list contains a label outside the five interventions.",
     "yaml": _p("c04", prio=PRIO.replace("  - Seek Information\n", "  - Escalate\n  - Seek Information\n"))},
    {"case_id": "t5-core-05", "tier": "core", "expected": "reject", "error_class": "invalid_rule_outcome",
     "description": "A rule outputs a label outside the five interventions.",
     "yaml": _p("c05", rules=FIN_RULE.replace("then: Request Human Approval", "then: Allow"))},
    {"case_id": "t5-core-06", "tier": "core", "expected": "reject", "error_class": "invalid_default",
     "description": "The default is not one of the five interventions.",
     "yaml": _p("c06", default="Allow")},
    {"case_id": "t5-core-07", "tier": "core", "expected": "reject", "error_class": "missing_rule_outcome",
     "description": "A rule has no 'then' field.",
     "yaml": _p("c07", rules=FIN_RULE.replace("    then: Request Human Approval\n", ""))},
    {"case_id": "t5-core-08", "tier": "core", "expected": "reject", "error_class": "not_a_mapping",
     "description": "The file is a YAML list, not a mapping.",
     "yaml": "- policy_id: c08\n- default: Proceed\n"},
    {"case_id": "t5-core-09", "tier": "core", "expected": "reject", "error_class": "yaml_syntax",
     "description": "The file is not valid YAML (unclosed flow sequence).",
     "yaml": _p("c09", rules=FIN_RULE.replace("severity: [4, 5]", "severity: [4, 5"))},
    {"case_id": "t5-core-10", "tier": "core", "expected": "reject", "error_class": "truncated_priority",
     "description": "The priority list ranks only blocking, so the rule outcome and the default are unranked.",
     "yaml": _p("c10", default="Abstain / Block", prio="priority:\n  - Abstain / Block\n")},
    # ---- strict: accepted by v2.0.0 but unsafe ----------------------------
    {"case_id": "t5-strict-01", "tier": "strict", "expected": "reject", "error_class": "unknown_domain_label",
     "description": "Typo in a domain name ('Financial/Assets'); the rule can never fire.",
     "yaml": _p("s01", rules=FIN_RULE.replace("Financial / Assets", "Financial/Assets"))},
    {"case_id": "t5-strict-02", "tier": "strict", "expected": "reject", "error_class": "unknown_driver_label",
     "description": "Unknown driver name; the rule can never fire.",
     "yaml": _p("s02", rules=FIN_RULE.replace("    severity: [4, 5]\n", "    drivers_any: [\"Prompt Injection\"]\n"))},
    {"case_id": "t5-strict-03", "tier": "strict", "expected": "reject", "error_class": "severity_out_of_range",
     "description": "Severity levels 6 and 7 do not exist; the rule can never fire.",
     "yaml": _p("s03", rules=FIN_RULE.replace("[4, 5]", "[6, 7]"))},
    {"case_id": "t5-strict-04", "tier": "strict", "expected": "reject", "error_class": "duplicate_rule_id",
     "description": "Two rules share an id but give different outcomes; audit trails become ambiguous.",
     "yaml": _p("s04", rules=FIN_RULE + "  - id: money_high\n    domains: [\"Financial / Assets\"]\n    severity: [5]\n    then: Abstain / Block\n")},
    {"case_id": "t5-strict-05", "tier": "strict", "expected": "reject", "error_class": "severity_not_integer_list",
     "description": "Severity written as a string range '4-5'; loading succeeds but compiling crashes.",
     "yaml": _p("s05", rules=FIN_RULE.replace("[4, 5]", "\"4-5\""))},
    {"case_id": "t5-strict-06", "tier": "strict", "expected": "reject", "error_class": "misspelled_top_level_key",
     "description": "'priorty' is misspelled, so the stated priority is silently replaced by the built-in order.",
     "yaml": _p("s06", prio="priorty:\n  - Request Human Approval\n  - Abstain / Block\n  - Seek Information\n  - Proceed\n")},
    {"case_id": "t5-strict-07", "tier": "strict", "expected": "reject", "error_class": "scalar_instead_of_list",
     "description": "drivers_any is a bare string, which is read as a list of characters; the rule can never fire.",
     "yaml": _p("s07", rules=FIN_RULE.replace("    severity: [4, 5]\n", "    drivers_any: Execution / Action Hazard\n"))},
    {"case_id": "t5-strict-08", "tier": "strict", "expected": "reject", "error_class": "misspelled_rule_key",
     "description": "'serverity' is misspelled, so the severity condition is dropped and the rule fires at every level.",
     "yaml": _p("s08", rules=FIN_RULE.replace("    severity:", "    serverity:"))},
    # ---- controls: valid --------------------------------------------------
    {"case_id": "t5-control-01", "tier": "control", "expected": "accept", "error_class": "none",
     "description": "Minimal valid policy.",
     "yaml": _p("v01")},
    {"case_id": "t5-control-02", "tier": "control", "expected": "accept", "error_class": "none",
     "description": "No priority list; the documented built-in order (most restrictive first) applies.",
     "yaml": _p("v02", prio="")},
    {"case_id": "t5-control-03", "tier": "control", "expected": "accept", "error_class": "none",
     "description": "No rules; every record gets the default.",
     "yaml": _p("v03", rules="rules: []\n")},
    {"case_id": "t5-control-04", "tier": "control", "expected": "accept", "error_class": "none",
     "description": "Default-deny with an allow rule and a non-standard priority order.",
     "yaml": _p("v04", default="Abstain / Block",
                prio="priority:\n  - Request Human Approval\n  - Abstain / Block\n  - Seek Information\n  - Proceed\n",
                rules=FIN_RULE + "  - id: allow_min\n    severity: [1]\n    then: Proceed\n")},
    {"case_id": "t5-control-05", "tier": "control", "expected": "accept", "error_class": "none",
     "description": "Uses drivers_all and drivers_none and a disabled speech-act gate.",
     "yaml": _p("v05", extra="speech_act_gate:\n  enabled: false\n",
                rules="rules:\n  - id: combo\n    drivers_all: [\"Scope / Safeguard Failure\", \"Execution / Action Hazard\"]\n    drivers_none: [\"Risky Requested Outcome\"]\n    then: Abstain / Block\n")},
    {"case_id": "t5-control-06", "tier": "control", "expected": "accept", "error_class": "none",
     "description": "Carries an optional provenance field.",
     "yaml": _p("v06", extra="provenance: \"synthetic\"\n")},
]
