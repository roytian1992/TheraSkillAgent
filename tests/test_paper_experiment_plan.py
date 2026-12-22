import json
from pathlib import Path

from scripts.Simulation.validate_paper_experiment_plan import validate


def test_paper_plan_is_preconfirmatory_and_within_human_capacity() -> None:
    path = Path(__file__).parents[1] / "configs/paper_experiment_plan_v1.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    assert validate(plan) == []


def test_paper_plan_rejects_confirmation_enablement() -> None:
    path = Path(__file__).parents[1] / "configs/paper_experiment_plan_v1.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    plan["formal_confirmation_started"] = True
    assert "formal confirmation must remain disabled" in validate(plan)
