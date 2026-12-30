"""Local resource delivery stays independent from application installation."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


def test_resource_delivery_is_exactly_two_directly_installable_zips(tmp_path, monkeypatch):
    from theraskill_agent import resources

    root = Path(__file__).resolve().parents[1]
    source = tmp_path / "source"
    knowledge = source / "knowledge/phase6_reviewed_knowledge_units.jsonl"
    knowledge.parent.mkdir(parents=True)
    shutil.copyfile(root / "examples/knowledge/demo.jsonl", knowledge)
    registry = source / "simulation/scenarios/scenario_registry.jsonl"
    registry.parent.mkdir(parents=True)
    registry.write_text('{"scenario_id":"fixture-1"}\n', encoding="utf-8")
    (source / "manifest.json").write_text(
        json.dumps({"release_id": "fixture", "counts": {"knowledge_release_rows": 6}}),
        encoding="utf-8",
    )

    output = tmp_path / "delivery"
    subprocess.run(
        [sys.executable, str(root / "scripts/TheraSkill/package_user_resources.py"),
         "--source", str(source), "--output", str(output), "--version", "fixture-v1"],
        check=True, capture_output=True, text=True,
    )
    assert {path.name for path in output.iterdir()} == {
        "knowledge-fixture-v1.zip", "simulation-fixture-v1.zip",
    }

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path / "project"))
    for kind in ("knowledge", "simulation"):
        archive = output / f"{kind}-fixture-v1.zip"
        with zipfile.ZipFile(archive) as bundle:
            manifest = json.loads(bundle.read("package.json"))
            assert manifest["kind"] == kind
            assert manifest["provenance"]["original_release_id"] == "fixture"
            assert manifest["files"]
        installed = resources.install_package(archive, expected_kind=kind)
        assert installed["kind"] == kind


def test_demo_simulation_package_lists_and_opens_a_patient_dossier(tmp_path):
    from fastapi.testclient import TestClient
    from domains.theraskill.services.simulation_api.app import SimulationAPISettings, create_app

    root = Path(__file__).resolve().parents[1]
    registry = root / "examples/simulation/demo/scenarios/scenario_registry.jsonl"
    app = create_app(SimulationAPISettings(
        database_path=tmp_path / "sessions.sqlite",
        scenario_registry_path=registry,
        generated_scenario_registry_path=tmp_path / "generated.jsonl",
        initialize_llm_engine=False,
    ))
    client = TestClient(app)
    headers = {"X-Simulation-Role": "researcher"}
    listed = client.get("/scenarios", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    scenario = listed.json()["scenarios"][0]
    patient = client.get(f"/scenarios/{scenario['scenario_id']}/patient", headers=headers)
    assert patient.status_code == 200
    assert patient.json()["patient"]["presenting_concern"]
    assert patient.json()["scenario"]["case_id"] == "demo_case_001"


def test_installed_demo_keeps_language_and_dossier_in_sync(tmp_path, monkeypatch):
    import hashlib
    import re
    from fastapi.testclient import TestClient
    from domains.theraskill.services.simulation_api.app import SimulationAPISettings, create_app
    from theraskill_agent import resources

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path / "project"))
    archive = tmp_path / "demo.zip"
    source = Path(__file__).resolve().parents[1] / "examples/simulation/demo"
    resources.pack_resource(source, archive, package_id="tsa-simulation-demo-v2",
                            kind="simulation", license_id="CC0-1.0")
    package = Path(resources.install_package(archive, expected_kind="simulation")["path"])
    registry = package / "scenarios/scenario_registry.jsonl"
    client = TestClient(create_app(SimulationAPISettings(
        database_path=tmp_path / "sessions.sqlite",
        scenario_registry_path=registry,
        generated_scenario_registry_path=tmp_path / "generated.jsonl",
        generated_scenario_root=tmp_path / "generated",
        initialize_llm_engine=False,
    )))
    teacher = {"X-Simulation-Role": "instructor"}
    learner = {"X-Simulation-Role": "human_therapist"}
    for lang, split, name, path in (
        ("zh", "formal_split=test", "小林", "cases/demo_case_001.json"),
        ("en", "pilot_split=pilot_train", "Lin", "cases/demo_case_001_en.json"),
    ):
        key, val = split.split("=")
        listing = client.get("/scenarios", params={"language": lang, "split_key": key, "split_value": val},
                             headers=learner).json()
        assert listing["count"] == 1
        row = listing["scenarios"][0]
        assert row["language"] == lang
        assert row["learner_role_card"]["display_name"] == name
        sid = row["scenario_id"]
        query = f"/scenarios/{sid}/patient?language={lang}"
        assert client.get(query, headers=learner).status_code == 403
        detail = client.get(query, headers=teacher).json()
        assert detail["patient"]["display_name"] == name
        assert detail["bundle_sha256"] == hashlib.sha256((package / path).read_bytes()).hexdigest()
        assert detail["patient"]["hidden_concerns"][0]["content"] not in json.dumps(listing, ensure_ascii=False)
        if lang == "en":
            assert not re.search("[一-鿿]", (package / path).read_text())
        created = client.post(f"/scenarios/{sid}/fork?language={lang}", headers=teacher, json={})
        assert created.status_code == 201, created.text
        fork = created.json()["scenario"]
        assert fork["language"] == lang and fork["scenario_id"] != sid and fork["review_status"] == "draft"
        copied = client.get(f"/scenarios/{fork['scenario_id']}/patient?language={lang}", headers=teacher).json()
        assert copied["patient"]["presenting_concern"] == detail["patient"]["presenting_concern"]


def test_first_simulation_install_is_visible_without_restarting(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from domains.theraskill.services.simulation_api.app import SimulationAPISettings, create_app
    from theraskill_agent import resources

    monkeypatch.setenv('THERASKILL_AGENT_ROOT', str(tmp_path / 'project'))
    archive = Path(__file__).resolve().parents[1] / 'resources/tsa-simulation-demo-v2.zip'
    settings = SimulationAPISettings(initialize_llm_engine=False)
    zh = {'language': 'zh'}
    en = {'language': 'en', 'split_key': 'pilot_split', 'split_value': 'pilot_train'}
    with TestClient(create_app(settings), headers={'X-Simulation-Role': 'human_therapist'}) as client:
        for params in [zh, en]:
            assert not client.get('/scenarios', params=params).json()['scenarios']
        resources.install_package(archive, expected_kind='simulation')
        for params, name in [(zh, '小林'), (en, 'Lin')]:
            rows = client.get('/scenarios', params=params).json()['scenarios']
            assert len(rows) == 1
            assert rows[0]['learner_role_card']['display_name'] == name
