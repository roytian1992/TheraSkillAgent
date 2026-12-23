"""Offline regression checks for the Git resources and the public guide set."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tarfile
from urllib.parse import unquote, urlsplit

import pytest

from domains.theraskill.support_v8 import FILES, Library, resource_dir
from scripts.release_source import SECRET, SUPPORT_ARCHIVE, SUPPORT_ARCHIVE_SHA256, inventory
from scripts.TheraSkill.build_offline_bundle import copy_public_guides

ROOT = Path(__file__).resolve().parents[1]


def test_git_archive_is_the_complete_rc3_snapshot(tmp_path, monkeypatch):
    archive = ROOT / SUPPORT_ARCHIVE
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert checksum == SUPPORT_ARCHIVE_SHA256
    assert Path(str(archive) + ".sha256").read_text() == f"{checksum}  {archive.name}\n"

    target = tmp_path / "data" / "theraskill" / "support-v8"
    target.mkdir(parents=True)
    expected = {*FILES, "manifest.json", "README.md"}
    with tarfile.open(archive, "r:gz") as source:
        members = source.getmembers()
        assert len(members) == len(expected)
        assert {entry.name for entry in members} == {"support-v8/" + name for name in expected}
        for entry in members:
            assert entry.isfile() and entry.size < 16 * 1024 * 1024
            data = source.extractfile(entry).read()
            if not entry.name.endswith(".npy"):
                if SECRET.search(data.decode("utf-8")):
                    pytest.fail(f"unexpected credential in {entry.name}")
            (target / Path(entry.name).name).write_bytes(data)
    assert (target / "README.md").read_bytes() == (archive.parent / "README.md").read_bytes()
    monkeypatch.delenv("THERASKILL_V8_DIR", raising=False)
    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    assert resource_dir() == target
    library = Library(resource_dir())
    assert library.identity == "v8-b9931b6e1360388e"
    assert library.matrix.shape == (3261, 1024)
    assert len(library.docs) == 3199 and len(library.cards) == 62
    assert Counter(r["dataset"] for r in library.docs) == {
        "PsyQA": 543, "SoulChatCorpus": 611, "CPsyCounD": 2045,
    }
    assert Counter(r["review"] for r in library.docs) == {
        "deepseek-v4.1-flash": 2508, "Codex_manual_revision": 56, "Codex_rewrite": 635,
    }
    assert sum(bool(r["scene"]) for r in library.docs) == 2366
    assert sum(bool(r["move"]) for r in library.docs) == 2966
    links = [ids for card in library.cards for ids in card["links"]]
    assert len(links) == 166 and sum(map(bool, links)) == 155
    assert len({key for ids in links for key in ids}) == 169


def test_public_docs_and_offline_guides_resolve_local_links(tmp_path):
    config = json.loads((ROOT / "releases/source-allowlist.json").read_text())
    public = [Path(name) for name in config["include"] if name.startswith("docs/") and name.endswith(".md")]
    assert len(public) == 17
    assert all("*" not in str(path) for path in public)
    copy_public_guides(tmp_path)
    for root in (ROOT, tmp_path):
        docs = [root / path for path in public]
        index = (root / "docs/README.md").read_text(encoding="utf-8")
        assert all(doc.name == "README.md" or f"]({doc.name})" in index for doc in docs)
        if root == ROOT:
            docs += [ROOT / name for name in ("README.md", "README.zh.md", "CHANGELOG.md",
                                               "THIRD_PARTY_NOTICES.md", "resources/README.md")]
        for doc in docs:
            for href in re.findall(r"\]\(([^\s)]+)\)", doc.read_text(encoding="utf-8")):
                target = urlsplit(href)
                if target.scheme or not target.path:
                    continue
                assert (doc.parent / unquote(target.path)).is_file(), (doc, href)


def test_inventory_rejects_changed_archive_and_unrelated_large_files(tmp_path):
    (tmp_path / "releases").mkdir()
    config = tmp_path / "releases/source-allowlist.json"
    config.write_text(json.dumps({"include": ["resources/*"], "exclude": []}))
    archive = tmp_path / SUPPORT_ARCHIVE
    archive.parent.mkdir()
    archive.write_bytes(b"unexpected revision")
    with pytest.raises(ValueError, match="unexpected Support V8 archive"):
        inventory(tmp_path)
    archive.unlink()
    (archive.parent / "other.bin").write_bytes(b"x" * (5 * 1024 * 1024 + 1))
    with pytest.raises(ValueError, match="large file"):
        inventory(tmp_path)
