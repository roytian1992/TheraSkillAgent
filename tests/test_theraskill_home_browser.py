"""Home workbench regression: the Assistant is the primary entry point."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

import pytest


def _check_public_navigation(page, locale):
    """Check the entry names people see, including punctuation in English."""
    root = Path(__file__).parents[1]
    titles = page.locator(".tool-grid .tool-copy strong").all_inner_texts()
    assert len(set(titles)) == 8
    readme = root / ("README.zh.md" if locale == "zh" else "README.md")
    for document in (readme, root / f"docs/user_guide.{locale}.md", root / f"docs/workflows.{locale}.md"):
        content = document.read_text(encoding="utf-8")
        assert not [title for title in titles if title not in content], document
    intro = readme.read_text(encoding="utf-8")
    for skill in (root / "plugins/theraskill/skills").glob("*/SKILL.md"):
        assert f"`{skill.parent.name}`" in intro, (readme, skill)


def test_home_makes_assistant_the_primary_entry_point(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    assets = Path(__file__).parents[1] / "views/theraskill/workbench/dist"
    if not (assets / "index.html").is_file():
        pytest.skip("Build the workbench before running its browser regression")

    def handle(route):
        path = route.request.url.split("/api")[-1].split("?")[0]
        if path == "/resources/providers":
            data = {"llm": {"model": "local-llm", "base_url": "http://127.0.0.1/v1"}, "embedding": {"model": "local-embedding", "base_url": "http://127.0.0.1/v1"}, "files": []}
        elif path == "/resources/readiness":
            data = {"llm": {"model": "local-llm", "status": "configured"}, "embedding": {"model": "local-embedding", "status": "configured"}, "index": {"ready": False}, "simulation": {"ready": False}, "skills": [], "text_policy": {"max_chars": 1000, "overlap": 100}}
        elif path == "/task-history":
            data = {"total": 0, "items": [], "counts": {"active": 0}, "errors": []}
        elif path == "/evaluations":
            data = {"reports": []}
        elif path == "/evaluations/suite":
            data = {"cases": []}
        elif path == "/workflow-options":
            data = {"resources": {"indexes": []}, "releases": [], "skill_drafts": []}
        elif path == "/resources/providers/config":
            data = {"llm": {"model": "demo-llm", "base_url": "http://127.0.0.1:1/v1", "timeout_seconds": 600,
                            "assistant_timeout_seconds": 250},
                    "embedding": {"model": "bge-m3", "base_url": "http://127.0.0.1:2/v1"},
                    "files": ["repository/settings/" + "demo" * 75]}
        elif path == "/resources/providers/test":
            body = route.request.post_data_json
            assert body["kind"] == "embedding" and "llm" not in body
            assert body["embedding"]["endpoint"] == "http://localhost:18298/v1/embeddings"
            data = {"status": "ok", "results": {"embedding": {"status": "ok", "vector_dimensions": 1024,
                                                              "elapsed_ms": 160}}}
        else:
            data = {"status": "ok"}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(data))

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(assets)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with playwright.sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except playwright.Error as exc:
                pytest.skip(f"Playwright Chromium is unavailable: {exc}")
            page = browser.new_page(viewport={"width": 1360, "height": 1000})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.route("**/api/**", handle)
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            assistant_nav = page.locator("a.assistant-nav-link")
            assistant_card = page.locator("section.assistant-launch")
            assistant_nav.wait_for()
            assert assistant_card.count() == 1
            assert assistant_nav.get_attribute("href") == "/theraskill/support/"
            assert assistant_card.locator("a.assistant-launch-action").get_attribute("href") == "/theraskill/support/"
            assert page.get_by_role("button", name="开始一次任务", exact=True).is_visible()
            assert page.get_by_text("课程与学习进展", exact=True).is_visible()
            assert page.get_by_role("link", name="打开助手", exact=True).count() == 1
            assert page.locator(".tool-grid > *").count() == 8
            _check_public_navigation(page, "zh")
            playwright.expect(page.locator(".setup-checklist article")).to_have_count(6)
            assert page.get_by_role("link", name="查看技能与依赖").get_attribute("href") == "/?workspace=workflow#skills"
            page.screenshot(path=str(tmp_path / "home-assistant-first.png"), full_page=True)
            page.get_by_role("button", name="发布前效果检查", exact=True).click()
            page.wait_for_url("**/?workspace=evaluation")
            page.go_back()
            page.locator(".tool-grid").wait_for()
            page.locator(".language").click()
            assert page.locator("html").get_attribute("lang") == "en"
            _check_public_navigation(page, "en")
            for width in (1024, 900, 768, 390, 320):
                page.set_viewport_size({"width": width, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                assert page.locator(".main-nav > *").evaluate_all(
                    "(items) => items.length === 4 && items.every(button => "
                    "button.getBoundingClientRect().right <= innerWidth && button.getBoundingClientRect().left >= 0)"
                )
            page.get_by_role("button", name="Models & connections").click()
            playwright.expect(page.get_by_label("Assistant request timeout (seconds)", exact=True)).to_have_value("250")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.reload()
            page.locator(".provider-grid").wait_for()
            assert page.locator("html").get_attribute("lang") == "en"
            card = page.locator(".provider-card").last
            address = card.get_by_label("Base URL")
            address.fill("http://localhost:18298/v1")
            endpoint = card.get_by_label("Embedding endpoint (optional)")
            playwright.expect(endpoint).to_have_value("http://localhost:18298/v1/embeddings")
            card.get_by_role("button", name="Test BGE-M3").click()
            playwright.expect(card.get_by_role("status")).to_contain_text("1024 dimensions")
            playwright.expect(card.get_by_role("status")).to_contain_text("0.16 s")
            endpoint.fill("http://localhost:18298/v1/custom")
            playwright.expect(card.get_by_role("status")).to_have_count(0)
            address.fill("http://localhost:18299/v1")
            playwright.expect(endpoint).to_have_value("http://localhost:18298/v1/custom")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
