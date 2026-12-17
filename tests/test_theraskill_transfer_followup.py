"""Evidence integrity and repeatability for branch reviews and independent posttests."""
import sqlite3
from types import SimpleNamespace

import pytest

from domains.theraskill.theraskill_simulation import branch_debrief


def test_reflection_persists_only_a_matching_quote_and_keeps_original_intent(tmp_path, monkeypatch):
    dbfile=tmp_path/"reviews.db"
    repo=SimpleNamespace(_connect=lambda:sqlite3.connect(dbfile))
    practice=SimpleNamespace(repo=repo)
    with repo._connect() as db:
        db.execute("CREATE TABLE learning_branch_debrief (job_id,rewrite_id,stage,payload,PRIMARY KEY(job_id,rewrite_id,stage))")
    monkeypatch.setattr(branch_debrief,"load",lambda *_:({},{}))
    quote={"turn_id":"t1","text":"我想再听听。"}
    form=branch_debrief.Debrief(arm="rewrite",role="trainee",quote="再听听",supported="是邀请",alternative="仍有其他理解")
    with pytest.raises(ValueError,match="both continuations"):
        branch_debrief.reflect(practice,"j","r",form)
    branch_debrief.saved(practice,"j","r","comparison",{"rewrite":{"trainee":quote}})
    record=branch_debrief.reflect(practice,"j","r",form)
    saved=record["value"]
    assert quote["text"][saved["start"]:saved["end"]]==saved["quote"]
    assert branch_debrief.reflect(practice,"j","r",form)==record
    with pytest.raises(ValueError,match="quotation"):
        branch_debrief.reflect(practice,"j","r",form.model_copy(update={"quote":"未说过的话"}))
    with pytest.raises(ValueError,match="already"):
        branch_debrief.reflect(practice,"j","r",form.model_copy(update={"alternative":"另一份解释"}))


def test_paired_evidence_and_blinded_posttest_analysis(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    from learning_transfer_study import allocate,analyze,sensitivity
    assert sensitivity()["all_pass"]
    config={"source":"synthetic_dry_run","judge_version":"j","patient_version":"p","rubric_version":"r",
            "dose_minutes":10,"cases_per_learner":2,"seed":1208}
    participants=[{"learner":str(i),"pretest":.5,"pretest_stratum":"middle"} for i in range(4)]
    allocation=allocate(config,participants)
    outcome={**config,"learner":"0","assessment":"immediate","score":.7,"blind":True,"unassisted":True,
             "observed":True,"source_group":"novel","seen_groups":["old"]}
    report=analyze(allocation,[outcome,{**outcome,"assessment":"delayed"}])
    assert report["outcomes"]["immediate"]["missing_records"]==3
    assert report["deviations"][0]["issues"]==["repeated_posttest_group"]
    with pytest.raises(ValueError,match="duplicate"):
        analyze(allocation,[outcome,outcome])
