#!/usr/bin/env python3
"""Validate the pre-confirmatory paper design without running an experiment."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


REQUIRED_LOCKS = {
    "case_manifest_sha256", "gold_label_manifest_sha256", "model_and_prompt_digest",
    "knowledge_release_id", "bge_m3_index_sha256", "randomization_seed",
    "rater_blinding_protocol", "adjudication_protocol", "statistical_analysis_plan",
}


def validate(plan: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if plan.get("schema_version") != "theraskill_paper_experiment_plan_v1":
        errors.append("unexpected schema_version")
    if plan.get("status") != "pre_confirmatory_locked_design":
        errors.append("plan must remain pre_confirmatory_locked_design")
    if plan.get("formal_confirmation_started") is not False:
        errors.append("formal confirmation must remain disabled")
    budget = plan.get("human_budget") or {}
    if budget.get("reviewers_target", 0) < 3 or budget.get("reviewers_max", 0) > 5:
        errors.append("reviewer budget must target at least 3 and cap at 5")
    if budget.get("hours_per_person_per_day_max") != 2:
        errors.append("daily reviewer cap must be two hours")
    if budget.get("total_hours_max", 0) > budget.get("capacity_hours", 0):
        errors.append("human workload exceeds stated capacity")
    experiments = plan.get("experiments")
    if not isinstance(experiments, list) or len(experiments) != 3:
        errors.append("exactly three primary experiments are required")
    else:
        ids = [item.get("id") for item in experiments]
        if len(set(ids)) != len(ids):
            errors.append("experiment IDs must be unique")
        if any(item.get("formal_confirmation") is not False for item in experiments):
            errors.append("formal confirmation must be disabled in every experiment entry")
        response = next((item for item in experiments if item.get("id") == "support_response_quality"), {})
        if response.get("responses") != 240:
            errors.append("support response quality design must contain 240 planned responses")
    if set(plan.get("lock_requirements") or []) != REQUIRED_LOCKS:
        errors.append("lock requirements are incomplete or changed")
    if len(plan.get("primary_outcomes") or []) != 4:
        errors.append("four primary outcomes are required")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default="configs/paper_experiment_plan_v1.json")
    args = parser.parse_args()
    path = Path(args.path).resolve()
    plan = json.loads(path.read_text(encoding="utf-8"))
    errors = validate(plan)
    result = {"status": "valid" if not errors else "invalid", "path": str(path), "errors": errors}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
