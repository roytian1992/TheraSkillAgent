"""Offline regression checks for the Git resources and the public guide set."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tomllib
import zipfile
from urllib.parse import unquote, urlsplit

import pytest

from scripts.release_source import SECRET, SUPERVISION_PACKAGES, inventory
from scripts.TheraSkill.build_offline_bundle import copy_public_guides, copy_retrieval_files

ROOT = Path(__file__).resolve().parents[1]


def test_git_resources_are_paired_and_self_contained(tmp_path, monkeypatch):
    from theraskill_agent import resources
    from theraskill_agent.indexing.supervision.search import open_corpus
    from domains.theraskill.supervision_support import configured_release

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    for path, checksum in SUPERVISION_PACKAGES.items():
        archive = ROOT / path
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == checksum
        assert Path(str(archive) + ".sha256").read_text() == f"{checksum}  {archive.name}\n"
        with zipfile.ZipFile(archive) as z:
            assert z.namelist()[0] == 'package.json'
            for name in z.namelist():
                assert not any(s in name for s in ('examples.jsonl', 'restricted', 'providers', 'api_key'))
                if name.endswith(('.json', '.jsonl')):
                    assert not SECRET.search(z.read(name).decode('utf-8'))
        resources.install_package(archive, expected_sha256=checksum, expected_id=archive.stem)

    selected = resources.activate_index('tsa-supervision-bge-m3', knowledge='tsa-supervision-zh-en')
    assert selected['index_id'] == configured_release() == 'idx_77cd0068762c4be64bc5ee22'
    path, manifest = resources.active_index()
    assert selected['knowledge_sha256'] == manifest['input']['knowledge_sha256']
    corpus = open_corpus(path, manifest)
    assert corpus.matrix.shape == (2690, 1024)
    assert len(corpus.units) == 362 and len(corpus.cards) == 62
    assert sum(len(m['situations']) for _, m in corpus.units) == 1842
    assert len(corpus.lexicon.names) == 647
    assert len(corpus.links) == 82
    assert sum(bool(m['skill_links']) for _, m in corpus.units) == 208
    assert not {'O3', 'Q17'} & {m['code'] for _, m in corpus.units}
    assert all(m['tags_zh'] and len(m['tags_zh']) == len(m['tags_en']) for _, m in corpus.units)
    assert all(not scene['evidence'] for _, m in corpus.units for scene in m['situations'])
    assert all('links' not in c and c['lane'] == 'candidate' for c in corpus.cards)
    assert all(not l['automatic_activation'] for _, m in corpus.units for l in m['skill_links'])
    assert not (ROOT / 'resources' / 'support-v8-rc3.tar.gz').exists()
    from benchmarks.retrieval.run import fingerprint, data_audit
    lock = json.loads((ROOT / 'benchmarks/frozen/frozen-v1.json').read_text())
    assert fingerprint(corpus) == lock['fingerprint']
    assert data_audit(corpus) == lock['audit']
    from benchmarks.intent_contrast.run import lock as contrast_lock
    assert contrast_lock(corpus) == json.loads((ROOT / 'benchmarks/frozen/intent-v1.lock.json').read_text())


def test_offline_bundle_supplies_both_packages_and_local_launchers(tmp_path):
    copy_retrieval_files(tmp_path)
    for filename, checksum in SUPERVISION_PACKAGES.items():
        archive = tmp_path / filename
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == checksum
        assert archive.with_suffix(".zip.sha256").read_text() == f"{checksum}  {archive.name}\n"
    for script in ("serve_local_bge.py", "serve_m3_reranker.py"):
        path = Path("scripts/TheraSkill") / script
        assert (tmp_path / path).read_bytes() == (ROOT / path).read_bytes()


def test_offline_bundle_writes_the_outer_checksum_used_by_install_guide(tmp_path, monkeypatch):
    from scripts.TheraSkill import build_offline_bundle as builder

    def fake_run(command, **kwargs):
        if "--wheel" in command:
            out = Path(command[command.index("--outdir") + 1])
            (out / "theraskill_agent-test.whl").write_bytes(b"test")

    monkeypatch.setattr(builder, "run", fake_run)
    monkeypatch.setattr(builder, "copy_retrieval_files", lambda _: None)
    runtime = tmp_path / "runtime.tar.gz"
    runtime.write_bytes(b"runtime")
    bundle = builder.build_bundle(tmp_path / "demo.zip", runtime, "test")
    checksum = tmp_path / "demo.zip.sha256"
    assert checksum.read_text() == f"{hashlib.sha256(bundle.read_bytes()).hexdigest()}  demo.zip\n"
    with zipfile.ZipFile(bundle) as z:
        intro = z.read("README.md").decode()
        _check_portable_guide("offline README", intro)
        for lang in ("en", "zh"):
            guide = f"docs/deployment_offline.{lang}.md"
            assert f"]({guide})" in intro and guide in z.namelist()
        assert all(href in z.namelist() for href in re.findall(r"\]\(([^)]+)\)", intro))
    bundle.unlink()
    with pytest.raises(ValueError, match="demo.zip.sha256"):
        builder.build_bundle(bundle, runtime, "test")
    assert not bundle.exists()


def _check_portable_guide(doc, text):
    # Reject machine-specific paths, placeholder paths and versioned checkout names.
    forbidden = r"""(?ix)
        (?:^|[\s'"`=(])(?:~/|\$HOME/|\$\{HOME\}/|/[a-z]:/|[a-z]:\\|
            /(?:tmp|home|root|Users|mnt|path|absolute|project_[^/ ]+)/)
        |(?:TheraSkill(?:Agent)?[-_](?:bilingual|offline-dev|knowledge_extraction_\d))
        |(?:github\.com/roytian1992/TheraSkillAgent/(?:tree|blob)/|(?:^|[\s`])release/[\w-]+)
    """
    assert not (match := re.search(forbidden, text, re.M)), (doc, match.group())
    for command in re.findall(r"(?:```|~~~)bash\n(.*?)\n(?:```|~~~)", text, re.S):
        result = subprocess.run(["bash", "-n"], input=command, text=True, capture_output=True)
        assert result.returncode == 0, (doc, result.stderr)


def _check_local_links(doc, root):
    text = doc.read_text(encoding="utf-8")
    _check_portable_guide(doc, text)
    for href in re.findall(r"\]\(([^\s)]+)\)", text):
        target = urlsplit(href)
        if target.scheme:
            assert target.scheme in ("https", "http", "mailto"), (doc, href)
            continue
        path = (doc.parent / unquote(target.path)).resolve() if target.path else doc
        assert path.is_relative_to(root) and path.is_file(), (doc, href)
        if target.fragment:
            headings = re.findall(r"^#+\s+(.+)$", path.read_text(encoding="utf-8"), re.M)
            anchors = {re.sub(r"[^\w -]", "", title).lower().replace(" ", "-") for title in headings}
            assert unquote(target.fragment) in anchors, (doc, href)


def test_public_docs_and_offline_guides_resolve_local_links(tmp_path):
    config = json.loads((ROOT / "releases/source-allowlist.json").read_text())
    public = {Path(name) for name in config["include"] if name.startswith("docs/") and name.endswith(".md")}
    topics = {"deployment", "deployment_offline", "resource_installation", "knowledge_and_indexes",
              "learning", "simulated_patients", "user_guide", "workflows"}
    expected = {Path(f"docs/{topic}.{lang}.md") for topic in topics for lang in ("en", "zh")}
    assert public == expected | {Path("docs/README.md")}
    copy_public_guides(tmp_path)
    for root in (ROOT, tmp_path):
        index = (root / "docs/README.md").read_text(encoding="utf-8")
        assert all(f"]({doc.name})" in index for doc in expected)
        for doc in public:
            _check_local_links(root / doc, root)
    for name in ("README.md", "README.zh.md", "CHANGELOG.md", "THIRD_PARTY_NOTICES.md",
                 "resources/README.md", "benchmarks/README.md", "views/theraskill/README.md",
                 "examples/knowledge/README.md", "examples/simulation/README.md", "extraction/README.zh.md"):
        _check_local_links(ROOT / name, ROOT)
    for doc in (ROOT / "extraction/docs").glob("*.md"):
        _check_local_links(doc, ROOT)


@pytest.mark.parametrize("lang", ["en", "zh"])
def test_portable_checkout_and_workspace_examples(tmp_path, lang):
    readme = (ROOT / ("README.md" if lang == "en" else "README.zh.md")).read_text()
    source = (ROOT / f"docs/deployment.{lang}.md").read_text()
    offline = (ROOT / f"docs/deployment_offline.{lang}.md").read_text()
    for guide in (source, readme):
        assert re.findall("^git clone .+$", guide, re.M) == [
            "git clone https://github.com/roytian1992/TheraSkillAgent.git ."]
    assert re.findall("^git pull .+$", source, re.M) == ["git pull --ff-only"]
    assert "git switch main" in source
    checkout = tmp_path / "自选目录 with spaces"
    checkout.mkdir()
    custom = tmp_path / "another workspace"
    for guide in (source, readme, offline):
        assignments = re.findall("^export THERASKILL_AGENT_ROOT=.+$", guide, re.M)
        assert assignments
        for command in set(assignments):
            for env, expected in (({}, str(checkout) + "-workspace"),
                                  ({"THERASKILL_AGENT_ROOT": str(custom)}, str(custom))):
                result = subprocess.run(["bash", "-ec", command + '\nprintf "%s" "$THERASKILL_AGENT_ROOT"'],
                                        env=env, cwd=checkout, check=True, capture_output=True, text=True)
                assert result.stdout == expected


def test_deployment_examples_match_release():
    import yaml
    from theraskill_agent import __version__

    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["version"] == __version__
    config = yaml.safe_load((ROOT / "configs/theraskill/providers.yaml").read_text())
    local = yaml.safe_load((ROOT / "configs/theraskill/providers.local.example.yaml").read_text())
    embedding = config["embedding"]
    for key in ("base_url", "endpoint", "revision", "model"):
        assert local["embedding"][key] == embedding[key]
    port = urlsplit(embedding["endpoint"]).port
    for lang in ("zh", "en"):
        source = (ROOT / f"docs/deployment.{lang}.md").read_text()
        offline = (ROOT / f"docs/deployment_offline.{lang}.md").read_text()
        resource = (ROOT / f"docs/resource_installation.{lang}.md").read_text()
        assert "theraskill_agent-*-py3-none-any.whl" in source
        assert "TheraSkillAgent-*-ubuntu22.04-x86_64.zip" in offline
        assert all(__version__ not in guide for guide in (source, offline, resource))
        assert embedding["revision"] in resource and embedding["endpoint"] in source
        assert f"](resource_installation.{lang}.md)" in source
        for guide in (source, offline):
            assert f"--port {port}" in guide and "BGE_MODEL_DIR" in guide
        for guide in (resource, offline):
            for archive in SUPERVISION_PACKAGES:
                assert f"knowledge install --archive {archive}" in guide
            assert "knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en" in guide
            assert "simulation install --archive resources/tsa-simulation-demo-v2.zip" in guide


def test_inventory_rejects_changed_archive_and_unrelated_large_files(tmp_path):
    (tmp_path / "releases").mkdir()
    config = tmp_path / "releases/source-allowlist.json"
    config.write_text(json.dumps({"include": ["resources/*"], "exclude": []}))
    archive = tmp_path / next(iter(SUPERVISION_PACKAGES))
    archive.parent.mkdir()
    archive.write_bytes(b"unexpected revision")
    with pytest.raises(ValueError, match="unexpected supervision archive"):
        inventory(tmp_path)
    archive.unlink()
    (archive.parent / "other.bin").write_bytes(b"x" * (5 * 1024 * 1024 + 1))
    with pytest.raises(ValueError, match="large file"):
        inventory(tmp_path)


def test_upload_index_is_typed_and_never_activates(tmp_path, monkeypatch):
    from time import monotonic, sleep

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from theraskill_agent.resource_api import router

    monkeypatch.setenv('THERASKILL_AGENT_ROOT', str(tmp_path))
    app = FastAPI()
    app.include_router(router)

    def install(client, kind, slug):
        raw = (ROOT / 'resources' / (slug + '.zip')).read_bytes()
        res = client.post(f'/api/resources/upload-{kind}-package', content=raw)
        assert res.status_code == 202
        identifier = res.json()['id']
        deadline = monotonic() + 30
        while monotonic() < deadline:
            job = client.get(f'/api/resources/jobs/{identifier}').json()
            if job['status'] not in ('queued', 'running'):
                assert job['parameters']['expected_kind'] == kind
                return job
            sleep(.02)
        pytest.fail('Local resource installation did not terminate')

    with TestClient(app) as http:
        wrong = install(http, 'index', 'tsa-supervision-zh-en')
        assert wrong['status'] == 'failed' and 'received knowledge' in wrong['error']
        catalog = http.get('/api/resources').json()
        assert not any(catalog[key] for key in ('knowledge', 'indexes', 'active'))
        good = install(http, 'index', 'tsa-supervision-bge-m3')
        assert good['status'] == 'succeeded' and good['result']['kind'] == 'index'
        facets = http.get('/api/resources/indexes/tsa-supervision-bge-m3/facets').json()
        assert len(facets['tags']) == 647 and len(facets['areas']) == 19
        assert sum(len(s['steps']) for s in facets['skills']) == 82
        pressure, = [item for item in facets['tags'] if item['en'] == 'peer pressure']
        assert pressure['zh'] == '同伴压力' and 'pressure to fit in' in pressure['aliases']
        wrong = install(http, 'knowledge', 'tsa-supervision-bge-m3')
        assert wrong['status'] == 'failed' and 'received index' in wrong['error']
        state = http.get('/api/resources').json()
        assert len(state['indexes']) == 1 and not state['knowledge'] and not state['active']


def test_task_context_is_opt_in_versioned_and_skips_exact_lookups(monkeypatch):
    from types import SimpleNamespace
    import numpy as np
    from theraskill_agent.indexing import supervision_context as context
    from theraskill_agent.indexing import supervision_intent as policy

    spec = json.loads((ROOT / 'configs/theraskill/supervision_core_context.json').read_text())
    vector = context.axis(spec['revision'])
    assert not vector.flags.writeable and vector.shape == (1024,)
    with pytest.raises(ValueError, match='matching BGE-M3 revision'):
        context.axis('different-weights')
    group = SimpleNamespace(manifest={'embedding': {'revision': spec['revision']}})
    signals = SimpleNamespace(exact=False, matched=[])
    monkeypatch.delenv('THERASKILL_SUPERVISION_CONTEXT', raising=False)
    assert context.inspect(group, -vector, signals) == {'enabled': False}
    monkeypatch.setenv('THERASKILL_SUPERVISION_CONTEXT', '1')
    assert context.inspect(group, -vector, signals)['keep'] is False
    assert context.inspect(group, vector, signals)['keep'] is True
    with pytest.raises(ValueError, match='Non-finite'):
        policy.decision(vector, np.full(1024, float('nan')), signals)
    signals.matched = [{'exact': True}]
    assert policy.decision(vector, -vector, signals) == (True, None)
    monkeypatch.setenv('THERASKILL_SUPERVISION_CONTEXT', 'unrecognized')
    with pytest.raises(ValueError, match='0 or 1'):
        context.enabled()


def test_packaged_demo_exactly_matches_bilingual_source(tmp_path):
    from scripts.release_source import DEMO_PACKAGE
    copy_retrieval_files(tmp_path)
    example = ROOT / 'examples/simulation/demo'
    for name, sha in DEMO_PACKAGE.items():
        archive = tmp_path / name
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == sha
        assert archive.with_suffix('.zip.sha256').read_text() == f"{sha}  {archive.name}\n"
        with zipfile.ZipFile(archive) as z:
            expected = {p.relative_to(example).as_posix() for p in example.rglob('*') if p.is_file()}
            assert set(z.namelist()) == expected | {'package.json'}
            for relative in expected:
                assert z.read(relative) == (example / relative).read_bytes()
            for registry in ['scenarios/scenario_registry.jsonl', 'locales/en/scenarios.pilot.jsonl']:
                row = json.loads(z.read(registry))
                assert hashlib.sha256(z.read(row['case_bundle_path'])).hexdigest() == row['bundle_sha256']
