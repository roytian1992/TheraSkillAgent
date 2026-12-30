"""Browser acceptance with generated fixtures and no network or model dependency."""

import json
import mimetypes
from pathlib import Path
import shutil
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from domains.theraskill.services.simulation_api.app import SimulationAPISettings, create_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def browser_page(tmp_path, monkeypatch):
    pw = pytest.importorskip("playwright.sync_api")
    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    with pw.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except pw.Error as exc:
            pytest.skip(f"Install Playwright Chromium to run the browser checks: {exc}")
        errors = []
        page = browser.new_page(viewport={"width": 1366, "height": 880}, reduced_motion="reduce")
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(6500)
        yield page, pw.expect
        browser.close()
        assert not errors


def _mount(page, name, path, api, *, query=""):
    assets = ROOT / "views/theraskill" / name / "dist"
    if not (assets / "index.html").is_file():
        pytest.skip("Build the TheraSkillAgent UI first")

    def forward(route):
        url = urlsplit(route.request.url)
        if url.path.startswith("/api/"):
            return api(route, url)
        if url.path.startswith(path):
            target = assets / (url.path.removeprefix(path) or "index.html")
            if target.is_file() and target.resolve().is_relative_to(assets):
                return route.fulfill(path=target, content_type=mimetypes.guess_type(target)[0])
        return route.fulfill(status=404)

    page.route("**/*", forward)
    page.goto("http://localhost" + path + query)


def _fits(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_scenario_risk_filters_role_and_resume(browser_page, tmp_path):
    page, expect = browser_page
    demo = tmp_path / "demo"
    shutil.copytree(ROOT / "examples/simulation/demo", demo)
    registry = demo / "scenarios/scenario_registry.jsonl"
    labels = {
        "low": ("低风险", "Low risk"),
        "elevated": ("需关注", "Needs attention"),
        "high": ("高风险", "High risk"),
        "unrated": ("unrated", "unrated"),
    }
    for filename in [registry, demo / "locales/en/scenarios.pilot.jsonl"]:
        original = json.loads(filename.read_text(encoding="utf-8"))
        rows = [dict(original, scenario_id=f"test::{band}", risk_band=band,
                     scenario_brief=f"Software fixture {band}") for band in labels]
        filename.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    app = create_app(SimulationAPISettings(
        database_path=tmp_path / "sessions.sqlite",
        scenario_registry_path=registry,
        generated_scenario_registry_path=tmp_path / "generated.jsonl",
        generated_scenario_root=tmp_path / "generated",
        initialize_llm_engine=False,
    ))
    calls = []
    failed = []
    with TestClient(app) as client:
        def forward(route, url):
            path = url.path.removeprefix("/api/plugins/theraskill-simulation")
            req = route.request
            response = client.request(req.method, path, params=url.query, headers=req.headers, content=req.post_data)
            if response.status_code >= 400:
                failed.append((path, response.status_code))
            if req.method == "POST":
                calls.append(path)
            route.fulfill(status=response.status_code, body=response.content, content_type="application/json")

        _mount(page, "simulation_console", "/theraskill/simulation/", forward)
        for idx, lang in enumerate(["zh-CN", "en"]):
            if idx:
                page.locator(".language-toggle").click()
            expect(page.locator("html")).to_have_attribute("lang", lang)
            expect(page.locator(".scenario-row")).to_have_count(4)
            for risk, text in labels.items():
                row = page.locator(f'.scenario-row:has([data-risk="{risk}"])')
                expect(row.locator("[data-risk]")).to_have_text(text[idx])
                row.click()
                expect(page.locator(".fact-strip [data-risk]")).to_have_text(text[idx])

        page.set_viewport_size({"width": 390, "height": 844})
        expect(page.locator(".sidebar")).to_be_hidden()
        page.locator(".brand-block .mobile-only").click()
        page.locator(".filter-panel input").fill("no-such-scenario")
        expect(page.locator(".scenario-row")).to_have_count(0)
        expect(page.locator(".training-actions")).to_have_count(0)
        page.locator(".list-caption button").click()
        page.locator('.scenario-row:has([data-risk="high"])').click()
        expect(page.locator(".sidebar")).to_be_hidden()
        _fits(page)
        page.locator(".opening-control").nth(1).locator("button").nth(1).click()
        page.locator(".training-actions button.primary-button").click()
        editor = page.locator(".composer textarea")
        expect(editor).to_be_enabled()
        page.wait_for_url("**/*session_id=*")
        page.reload()
        expect(editor).to_be_enabled()
        expect(page.locator(".session-inspector [data-risk]")).to_have_text("High risk")
        page.locator(".jump-to-progress").click()
        expect(page.locator(".session-inspector")).to_be_in_viewport()
        page.locator(".jump-back").click()
        expect(editor).to_be_in_viewport()
        editor.fill("Draft")
        editor.dispatch_event("keydown", {"key": "Enter", "isComposing": True})
        expect(editor).to_have_value("Draft")
        page.locator(".session-controls button.icon-button").first.click()
        expect(editor).to_have_count(0)
        page.locator(".session-controls button.icon-button").first.click()
        expect(editor).to_have_value("Draft")
        page.locator(".session-header > button").first.click()
        page.wait_for_function("!new URL(location.href).searchParams.has('session_id')")
        page.locator(".segmented button").nth(1).click()
        expect(page.locator(".patient-design-band")).to_be_visible()
        expect(page.locator(".training-actions")).to_have_count(0)
        page.locator(".segmented button").first.click()
        expect(page.locator(".patient-design-band")).to_have_count(0)
        expect(page.locator(".training-actions")).to_be_visible()
        assert not any(path.endswith("/turns") for path in calls)
        assert not failed


def test_independent_review_counts_source_turns_and_keeps_anchors_without_findings(browser_page):
    page, expect = browser_page
    transcript = [
        {"turn_id": f"t{n}", "turn_index": n, "role": "therapist" if n % 2 else "patient",
         "text": f"Training sentence {n}."}
        for n in range(1, 7)
    ]
    view = {
        "session_id": "review-copy", "mode": "review_only", "status": "completed",
        "language": "zh", "current_turn_index": 6,
        "scenario": {"scenario_family": "supportive_exploration", "scenario_brief": "Practice",
                     "difficulty_band": "low", "risk_band": "low", "scenario_id": "test"},
        "transcript": transcript,
        "progress": {"recommended_turn_budget": 3, "review_only": 1},
        "review": {"status": "complete", "gate_status": "pass", "findings": [],
                   "summary": {"key_turning_points": ["Tentative interpretation"],
                               "source_evidence": [{"turn_id": "t6", "quote": "Training sentence 6."},
                                                   {"turn_id": "t4", "quote": "Training sentence 4."}]}}
    }

    def forward(route, url):
        if url.path.endswith("/sessions/review-copy"):
            return route.fulfill(json={"public_view": view})
        return route.fulfill(json={"status": "ok", "scenarios": [], "sessions": [],
                                   "annotations": [], "contributions": [], "comparisons": []})

    _mount(page, "simulation_console", "/theraskill/simulation/", forward, query="?session_id=review-copy")
    for width, language, text, client in [(1366, "zh-CN", "6 条发言", "来访者 3"), (390, "en", "6 utterances", "Client 3")]:
        page.set_viewport_size({"width": width, "height": 844})
        if language == "en":
            page.locator(".language-toggle").click()
        expect(page.locator("html")).to_have_attribute("lang", language)
        expect(page.locator(".progress-row")).to_contain_text(text)
        expect(page.locator(".progress-row")).to_contain_text(client)
        expect(page.locator(".turn-flag")).to_have_count(0)
        expect(page.locator(".progress-track")).to_have_count(0)
        expect(page.locator(".review-draft li")).to_be_hidden()
        quote = page.locator(".review-anchors blockquote button").first
        quote.click()
        expect(page.locator("#utterance-3")).to_be_focused()
        page.locator(".back-to-citation").click()
        expect(quote).to_be_focused()
        page.locator(".review-draft summary").click()
        expect(page.locator(".review-draft li")).to_have_text("Tentative interpretation")
        page.locator(".review-draft summary").click()
        _fits(page)


def test_expert_draft_separation_and_profile_status(browser_page):
    page, expect = browser_page
    profile_status = 200

    def forward(route, url):
        if url.path.endswith("/reviews/profile"):
            assert url.query == "optional=true"
            body = None if profile_status == 200 else {"detail": "Fixture unavailable"}
            return route.fulfill(status=profile_status, content_type="application/json", body=json.dumps(body))
        return route.fulfill(json={"status": "ok", "support": "ok", "jobs": [], "cases": []})

    _mount(page, "expert_studio", "/theraskill/expert/", forward)
    expect(page.locator(".profile-setup summary")).to_contain_text("未配置")
    editor = page.locator(".editor textarea")
    editor.fill("虚构的会谈片段")
    page.get_by_role("button", name="内容实验室").click()
    expect(editor).to_have_value("")
    editor.fill("设计一次教学练习")
    page.reload()
    expect(editor).to_have_value("设计一次教学练习")
    page.get_by_role("button", name="回应审核").click()
    expect(editor).to_have_value("虚构的会谈片段")
    page.locator(".language-toggle").click()
    for width in (768, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        _fits(page)
        assert page.locator("nav").evaluate("e => e.scrollWidth <= e.clientWidth")
    profile_status = 503
    page.reload()
    expect(page.get_by_role("alert")).to_contain_text("Fixture unavailable")
    expect(page.locator(".profile-setup summary")).to_contain_text("Unavailable")


def test_expert_progress_edit_and_saved_revision(browser_page):
    page, expect = browser_page
    job = {
        "job_id": "exercise", "workflow": "response_review", "status": "pending",
        "progress": {"stage": "dimensions_1", "completed": 1}, "versions": [],
        "input": {"transcript_or_response": "Client: A fictional example."},
    }

    def forward(route, url):
        if url.path.endswith("/reviews/profile"):
            return route.fulfill(body="null", content_type="application/json")
        if url.path.endswith("/jobs/exercise"):
            return route.fulfill(json=job)
        if url.path.endswith("/versions"):
            payload = route.request.post_data_json
            assert payload["content"] == {"text": "修改后保留原文。", "source_message_id": "sample-message"}
            row = dict(payload, version_index=1)
            job["versions"].append(row)
            return route.fulfill(status=201, json=row)
        return route.fulfill(json={"jobs": [job], "cases": [], "status": "ok", "support": "ok"})

    _mount(page, "expert_studio", "/theraskill/expert/", forward)
    page.goto("http://localhost/theraskill/expert/?job_id=exercise")
    expect(page.locator(".pending")).to_contain_text("逐项评阅六个维度")
    job.update(status="idle", result={
        "message_id": "sample-message", "text": "原始草稿（evidence_2）",
        "evidence_summary": [{"label": "同伴压力", "source_id": "sample", "excerpt": "候选说明"}],
        "structured_content": {"review_segments": [{
            "response_text": "原始草稿（evidence_2）",
            "observations": [{"quote": "A fictional example.", "observation": "引用", "evidence_id": 1},
                             {"quote": "A second line.", "observation": "引用", "evidence_id": "evidence_2"}],
            "dimensions": [{"dimension": "strategy", "judgement": "supported", "reason": "说明",
                            "evidence_ids": ["1"]}],
        }]},
    })
    expect(page.locator(".review-segment")).to_contain_text("回应策略")
    page.locator(".review-candidates summary").click()
    expect(page.locator(".review-candidates")).to_contain_text("候选说明")
    page.get_by_role("button", name="原话 1", exact=True).click()
    expect(page.locator(".review-segment blockquote").first).to_be_focused()
    page.locator(".review-segment summary").click()
    page.locator(".result > .response").get_by_role("button", name="原话 2").click()
    expect(page.locator(".review-segment blockquote").last).to_be_focused()
    editor = page.locator(".output-editor")
    expect(editor).to_have_value("原始草稿（evidence_2）")
    editor.fill("修改后保留原文。")
    page.locator(".revision button").click()
    expect(page.locator(".revision [role=status]")).to_contain_text("已保存版本")
    page.reload()
    expect(editor).to_have_value("修改后保留原文。")
    expect(page.locator(".result > .response")).to_contain_text("原始草稿")
    page.set_viewport_size({"width": 320, "height": 680})
    _fits(page)


def test_mobile_task_start_moves_focus_to_progress_and_updates_history(browser_page):
    page, expect = browser_page
    page.set_viewport_size({"width": 390, "height": 844})
    task = {"id": "practice", "kind": "skill", "goal": "整理会谈", "status": "running",
            "stage": "start", "inputs": {"skill": "transcript-normalizer"}, "revision": 1,
            "updated_at": "2026-01-01T12:00:00Z", "events": [],
            "checkpoints": {"skill_history": [{"tool": "theraskill_transcript", "result": {}}]}}

    def forward(route, url):
        if url.path.endswith("/tasks/practice") or (url.path.endswith("/tasks") and route.request.method == "POST"):
            return route.fulfill(json=task)
        return route.fulfill(json={
            "tasks": [task], "reports": [], "resources": {"indexes": [], "knowledge": []},
            "skills": [{"name": "transcript-normalizer", "source": "bundled", "checksum": "a" * 64,
                        "version": "1.0", "readiness": {"ready": True}, "description": "test"}],
        })

    _mount(page, "workbench", "/", forward, query="?workspace=workflow#skills")
    page.locator(".studio-editor textarea").first.fill("整理会谈")
    page.locator(".studio-editor select").last.select_option("transcript-normalizer")
    page.locator(".studio-editor .primary").click()
    panel = page.locator(".studio-result")
    expect(panel).to_be_focused()
    expect(panel.locator(".workflow-phase")).to_be_in_viewport()
    expect(panel.locator(".workflow-phase")).to_contain_text("工具已执行")
    assert "task_id=practice" in page.url and not urlsplit(page.url).fragment
    table = (
        "完成示例\n| 序号 | 说话人 | 原话 |\n|---|---|---|\n"
        r"| 1 | 来访者 | 甲 \| 乙 |" "\n| 2 | 咨询师 | <b>原文</b> |"
    )
    task.update(status="completed", revision=2, checkpoints={"result": {"answer": table}})
    expect(panel.locator(".readable-output p")).to_have_text("完成示例")
    expect(panel.locator("tbody tr")).to_have_count(2)
    expect(panel.locator("tbody tr").first.locator("td").last).to_have_text("甲 | 乙")
    expect(panel.locator("tbody tr").last.locator("td").last).to_have_text("<b>原文</b>")
    expect(panel.locator("table b")).to_have_count(0)
    expect(page.locator(".job-history")).to_contain_text("已完成")
    page.reload()
    expect(panel).to_be_focused()
    expect(panel.locator(".readable-output")).to_be_in_viewport()
    _fits(page)


def test_transcript_preserves_recognized_roles_and_raw_text_in_both_languages(browser_page):
    page, expect = browser_page
    sentences = [
        ("来访者", "client"), ("咨询师", "therapist"), ("Patient", "patient"),
        ("Counsellor", "counselor"), ("Clinician", "clinician"), ("系统", "system"), ("A", "unknown"),
    ]
    sent = []

    def forward(route, url):
        if url.path.endswith("/inspect"):
            overrides = route.request.post_data_json["speaker_role_overrides"]
            sent.append(overrides)
            return route.fulfill(json={"operation": "inspect", "document": {"turns": [
                {"turn_id": f"t{i}", "speaker_label": label, "speaker_role": overrides.get(label, role),
                 "raw_text": "原话，保留标点。", "normalized_text": "原话,保留标点。"}
                for i, (label, role) in enumerate(sentences)]}})
        return route.fulfill(json={"jobs": [], "tasks": [], "skills": [], "resources": {}})

    page.set_viewport_size({"width": 390, "height": 844})
    _mount(page, "workbench", "/", forward, query="?workspace=transcript")
    page.locator(".input-sources button").click()
    page.locator(".operation-tabs button").first.click()
    page.locator(".large-action").click()
    output = page.locator(".studio-result")
    expect(output).to_be_focused()
    expect(output.locator(".result-heading")).to_be_in_viewport()
    roles = output.locator("select")
    expect(roles).to_have_count(len(sentences))
    for i, (_, name) in enumerate(sentences):
        expect(roles.nth(i)).to_have_value(name)
    expect(output.locator("blockquote").first).to_have_text("原话，保留标点。")
    expect(output.locator(".normalized-text p").first).to_be_hidden()
    page.locator(".language").click()
    expect(roles.first).to_have_value("client")
    roles.last.select_option("counselor")
    page.locator(".large-action").click()
    expect(roles.last).to_have_value("counselor")
    page.wait_for_function("document.activeElement.classList.contains('studio-result')")
    assert sent == [{}, {"A": "counselor"}]
    _fits(page)


def test_narrow_knowledge_actions_fit_in_both_languages(browser_page):
    page, expect = browser_page

    def forward(route, url):
        return route.fulfill(json={"indexes": [], "knowledge": [], "simulation": [], "jobs": [], "reports": []})

    page.set_viewport_size({"width": 320, "height": 680})
    _mount(page, "workbench", "/", forward, query="?workspace=knowledge")
    buttons = page.locator(".knowledge-tabs button")
    for labels in (["查找知识", "添加知识", "管理版本"],
                   ["Find knowledge", "Add knowledge", "Manage versions"]):
        expect(buttons).to_have_text(labels)
        for label in labels:
            current = page.locator(".knowledge-tabs").get_by_role("button", name=label)
            current.click()
            expect(current).to_have_attribute("aria-current", "page")
            assert buttons.evaluate_all(
                "(buttons) => buttons.every(b => b.scrollWidth <= b.clientWidth && b.clientHeight >= 44)"
            )
            _fits(page)
        page.locator(".language").click()


def test_practice_failure_keeps_instructor_review_and_exposes_only_valid_actions(browser_page):
    page, expect = browser_page
    page.set_viewport_size({"width": 320, "height": 680})
    page.add_init_script("""
      sessionStorage.setItem('theraskill-learning-role','human_therapist')
      sessionStorage.setItem('theraskill-learning-label','demo')
    """)
    exercise = {"practice_id": "m", "title": "Example", "prompt": "Respond", "target_behavior": "Reflect"}
    row = {"assignment": {"assignment_id": "a", "assignee": "demo", "title": "Course", "scenario_ids": []},
           "course": {"learning_units": {"micro_practices": [exercise]}}, "attempts": [],
           "completion": {"completed": 0, "required": 0}, "completed_scenarios": []}
    job = {"job_id": "review-" + "a" * 80, "status": "failed", "source_current": True, "retry_allowed": True,
           "error": "LearningJudgeError: Learning judge could not verify complete feedback for objective demo."}
    submission = {"submission_id": "s", "practice_id": "m", "response_text": "Preserved response",
                  "latest_judge_job": job, "created_at": "2026-01-01T01:00:00Z",
                  "human_reviews": [{"decision": "approved", "reviewer": "demo", "comment": "Saved note"}]}
    requests = []

    def forward(route, url):
        if url.path.endswith("/learning/report"):
            return route.fulfill(json={"assignments": [row], "trends": []})
        if url.path.endswith("/micro-practices"):
            return route.fulfill(json={"exercises": [exercise], "submissions": [submission]})
        if route.request.method == "POST":
            requests.append(url.path)
            return route.fulfill(json={**job, "status": "queued", "error": None, "retry_allowed": False})
        return route.fulfill(json={"scenarios": [], "courses": []})

    _mount(page, "workbench", "/", forward, query="?workspace=learning")
    card = page.locator(".learning-submission")
    expect(card.locator('[role="alert"]')).to_contain_text("未生成评分")
    expect(card).to_contain_text("Saved note")
    expect(card).not_to_contain_text("LearningJudgeError")
    expect(card.get_by_role("button", name="获取练习反馈")).to_have_count(0)
    card.get_by_text("查看反馈任务编号").click()
    expect(card.locator("code")).to_have_text(job["job_id"])
    _fits(page)
    page.locator(".language").click()
    expect(card.get_by_role("alert")).to_contain_text("No score was issued")
    card.get_by_role("button", name="Retry feedback").click()
    expect(card).to_contain_text("You can leave")
    expect(card).to_contain_text("Preserved response")
    expect(card.get_by_role("button", name="Retry feedback")).to_have_count(0)
    assert requests == ["/api/simulation/learning/judge-jobs/" + job["job_id"] + "/retry"]
    job["retry_allowed"] = False
    page.reload()
    expect(card).to_contain_text("retry limit")
    expect(card.get_by_role("button")).to_have_count(0)
    job["source_current"] = False
    page.reload()
    expect(card.get_by_role("button", name="Review current version")).to_be_visible()
    expect(card).not_to_contain_text("retry limit")
    expect(card).to_contain_text("Saved note")
    next_job = {**job, "job_id": "review-new", "source_current": True, "retry_allowed": True,
                "created_at": "2026-01-01T02:00:00Z", "guidance_version": "shared-guidance-hash",
                "error": job["error"] + " Invalid observation status."}
    submission.update(judge_jobs=[job, next_job], latest_judge_job=next_job)
    page.reload()
    versions = card.get_by_label("Assessment version")
    expect(versions).to_have_value("review-new")
    expect(card.get_by_role("alert")).to_contain_text("target behaviour")
    assert versions.locator("option").last.inner_text().startswith("V2 · ")
    assert "shared-guidance-hash" not in versions.inner_text()
    versions.select_option(job["job_id"])
    expect(card).to_contain_text("previous record")
    expect(card.get_by_role("button", name="Retry feedback")).to_have_count(0)
    versions.select_option("review-new")
    expect(card.get_by_role("button", name="Retry feedback")).to_be_visible()
    expect(card).to_contain_text("Saved note")
    _fits(page)


def test_cited_practice_feedback_fits_small_screens_and_preserves_original_ids(browser_page):
    page, expect = browser_page
    page.set_viewport_size({"width": 320, "height": 680})
    exercise = {"practice_id": "m", "title": "Example", "prompt": "Respond", "target_behavior": "Reflect"}
    row = {"assignment": {"assignment_id": "a", "assignee": "demo", "title": "Practice", "scenario_ids": []},
           "course": {"learning_units": {"micro_practices": [exercise]}}, "attempts": [],
           "completion": {"completed": 0, "required": 0}, "completed_scenarios": []}
    stem = "submission_" + "b" * 40
    turn_id = "submission:" + stem
    unit_id = "principle_" + "c" * 42
    sources = [{"unit_id": unit_id, "canonical_label": "核实感受", "source_index_id": "idx_" + "d" * 32,
                "text": "反映当下的感受。"}]
    turns = [{"turn_id": "stimulus:" + stem, "role": "exercise_context", "text": "有些担心。"},
             {"turn_id": turn_id, "role": "trainee", "text": "听起来有些担心，对吗？"}]
    goal = {"objective_id": "reflect", "observation": "observed", "rating": 3,
            "rationale": "用试探句核实", "next_practice": ["留下停顿"],
            "knowledge_evidence": [{"unit_id": unit_id, "quote": "当下的感受"}],
            "transcript_evidence": [{"turn_id": turn_id, "quote": "有些担心，对吗？"}]}
    job = {"job_id": "fixture", "status": "completed", "source_current": True,
           "result": {"objectives": [goal], "references": sources, "evidence_mode": "knowledge_grounded",
                      "next_practice": ["留下停顿", "稍后再核对"]}}
    submission = {"submission_id": stem, "practice_id": "m", "response_text": turns[1]["text"],
                  "latest_judge_job": job, "created_at": "2026-01-01T01:00:00Z"}

    def forward(route, url):
        if url.path.endswith("/learning/report"):
            return route.fulfill(json={"assignments": [row], "trends": []})
        if url.path.endswith("/micro-practices"):
            return route.fulfill(json={"exercises": [exercise], "submissions": [submission]})
        if url.path.endswith("/context"):
            return route.fulfill(json={"transcript": turns, "references": sources, "actions": []})
        return route.fulfill(json={"scenarios": [], "courses": []})

    _mount(page, "workbench", "/", forward, query="?workspace=learning")
    page.get_by_role("button", name="学习与练习", exact=True).click()
    panel = page.locator(".learning-feedback")
    reveal = panel.get_by_role("button", name="查看 AI 原评并记录已阅")
    expect(reveal).to_be_visible()
    expect(panel.locator(".learning-finding")).to_have_count(0)
    reveal.click()
    expect(panel.locator(".practice-tips li")).to_have_text(["留下停顿", "稍后再核对"])
    page.reload()
    expect(page.locator(".learning-tabs button[aria-current=page]")).to_have_text("学习与练习")
    panel.get_by_role("button", name="对话依据 · 学员回应").click()
    expect(panel.locator("mark")).to_have_text("有些担心，对吗？")
    assert stem not in panel.inner_text()
    panel.get_by_text("查看来源编号").click()
    expect(panel.locator(".evidence-ids code")).to_have_text(["stimulus:" + stem, turn_id])
    _fits(page)
    panel.get_by_role("button", name="知识依据 · 核实感受").click()
    expect(panel.locator("mark")).to_have_text("当下的感受")
    expect(panel.locator(".evidence-ids code").first).not_to_be_visible()
    panel.get_by_text("查看来源编号").click()
    expect(panel.locator(".evidence-ids code").first).to_have_text(unit_id)
    _fits(page)
    page.locator(".language").click()
    expect(page.locator(".learning-tabs button[aria-current=page]")).to_have_text("Learn & practise")
    panel.get_by_role("button", name="Dialogue evidence · Trainee response").click()
    expect(panel.locator("mark")).to_have_text("有些担心，对吗？")
    _fits(page)


def test_mobile_skill_structure_report_stays_in_selected_card(browser_page):
    page, expect = browser_page
    name = "therapy-response-reviewer"

    def forward(route, url):
        if url.path.endswith("/quality"):
            return route.fulfill(json={"name": name, "score": 92,
                                       "issues": [{"code": "missing_safety", "message": "fixture"}]})
        return route.fulfill(json={
            "tasks": [], "reports": [], "resources": {"indexes": [], "knowledge": []},
            "skills": [{"name": name if i == 0 else f"skill-{i}", "source": "bundled",
                        "checksum": "a" * 64, "version": "1.0",
                        "readiness": {"ready": True}, "description": "test"} for i in range(14)],
        })

    _mount(page, "workbench", "/", forward, query="?workspace=workflow#skills")
    page.wait_for_function("() => document.querySelectorAll('#skills article').length === 14 && "
                           "document.querySelector('#skills h2').getBoundingClientRect().top < 220")
    page.set_viewport_size({"width": 320, "height": 680})
    row = page.locator(".skill-registry article").first
    row.get_by_role("button", name="结构检查").click()
    expect(row.locator(".structure-check")).to_contain_text("安全边界")
    expect(row.locator(".structure-check")).to_contain_text("92/100")
    _fits(page)
    page.locator(".language").click()
    expect(row.locator(".structure-check")).to_contain_text("safety")
    _fits(page)
