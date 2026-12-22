"""Isolated gate fixtures; these are not human or model quality evaluations."""
from types import SimpleNamespace
from pathlib import Path
import pytest
from theraskill_agent.skills import SkillManager
from theraskill_agent import behavior_eval,resource_jobs
from domains.theraskill.theraskill_contribution.release import KnowledgeReleaseService
from domains.theraskill.theraskill_contribution.candidate import CandidateWorkflowError


def test_release_promotion_stops_before_mutation_without_passing_behavior_gate(monkeypatch):
    release=SimpleNamespace(status='preview',release_id='release-a',manifest_sha256='sha',candidate_ids=['candidate-a'])
    service=object.__new__(KnowledgeReleaseService)
    service.repository=SimpleNamespace(get_knowledge_release=lambda rid:release,get_knowledge_candidate=lambda rid:pytest.fail('No candidate mutation is allowed'))
    service._verify_preview=lambda *args:{}
    with pytest.raises(CandidateWorkflowError,match='baseline comparison'):
        service.promote('release-a','sha',actor_subject_id='fixture',actor_role='knowledge_curator')
    checked=[]
    def gate(rid,target):
        checked.append((rid,target));raise ValueError('wrong target or unreviewed')
    monkeypatch.setattr(behavior_eval,'verify_gate',gate)
    with pytest.raises(CandidateWorkflowError,match='Behavior gate blocked'):
        service.promote('release-a','sha',actor_subject_id='fixture',actor_role='knowledge_curator',behavior_report_id='unreviewed')
    assert checked==[('unreviewed',{'release_id':'release-a','release_manifest_sha256':'sha'})]


def test_install_cannot_shadow_bundled_skill_without_review_and_can_rollback(tmp_path,monkeypatch):
    bundled=tmp_path/'bundled'/'demo';bundled.mkdir(parents=True)
    original='---\nname: demo\ndescription: Format text\n---\n# Format\nPreserve the input.\n'
    (bundled/'SKILL.md').write_text(original)
    incoming=tmp_path/'incoming';incoming.mkdir();(incoming/'SKILL.md').write_text(original+'Normalize spaces.\n')
    manager=SkillManager([bundled.parent],user_root=tmp_path/'installed')
    with pytest.raises(FileExistsError):manager.install_local(incoming)
    with pytest.raises(ValueError,match='reviewed behavior'):manager.install_local(incoming,overwrite=True)
    checksum=manager.inspect(incoming).bundle_checksum
    monkeypatch.setattr(behavior_eval,'verify_gate',lambda *args:{'target':{'skill_checksums':{str(incoming):checksum}}})
    installed=manager.install_local(incoming,overwrite=True,report_id='fixture-reviewed')
    assert Path(installed.path).is_relative_to(tmp_path/'installed')
    assert (bundled/'SKILL.md').read_text()==original
    assert manager.rollback('demo').checksum==manager.inspect(bundled).checksum
    assert manager.inspect('demo').path == str(tmp_path/'installed'/'demo')
    with pytest.raises(FileNotFoundError,match='no rollback backup'):
        manager.rollback('demo')


def test_skill_rollback_uses_recorded_parent_not_directory_timestamps(tmp_path,monkeypatch):
    import os
    bundled=tmp_path/'bundled'/'demo';bundled.mkdir(parents=True)
    (bundled/'SKILL.md').write_text('---\nname: demo\ndescription: Format text\n---\n# Format\nVersion A.\n')
    incoming=tmp_path/'incoming';incoming.mkdir()
    (incoming/'SKILL.md').write_text('---\nname: demo\ndescription: Format text\n---\n# Format\nVersion B.\n')
    later=tmp_path/'later';later.mkdir()
    (later/'SKILL.md').write_text('---\nname: demo\ndescription: Format text\n---\n# Format\nVersion C.\n')
    manager=SkillManager([bundled.parent],user_root=tmp_path/'installed')
    def approve(report_id, expected):
        return {'target':{'skill_checksums':{
            str(candidate):manager.inspect(candidate).bundle_checksum for candidate in (incoming,later)}}}
    monkeypatch.setattr(behavior_eval,'verify_gate',approve)
    manager.install_local(incoming,overwrite=True,report_id='fixture-reviewed')
    manager.install_local(later,overwrite=True,report_id='fixture-reviewed')
    current=manager.inspect('demo')
    stack=manager.lock_snapshot()['skills']['demo']['rollback_stack']
    assert [item['bundle_checksum'] for item in stack] == [manager.inspect(bundled).bundle_checksum,
                                                            manager.inspect(incoming).bundle_checksum]
    old=tmp_path/'installed'/'.backups'/stack[0]['backup_name']
    parent=tmp_path/'installed'/'.backups'/stack[1]['backup_name']
    os.utime(old,(2_000_000_000,2_000_000_000))
    os.utime(parent,(1_000_000_000,1_000_000_000))

    first=manager.rollback('demo')
    assert first.bundle_checksum==manager.inspect(incoming).bundle_checksum
    assert Path(first.path)==tmp_path/'installed'/'demo'
    assert manager.lock_snapshot()['skills']['demo']['rollback_stack']==stack[:1]
    restarted=SkillManager([bundled.parent],user_root=tmp_path/'installed')
    assert restarted.inspect('demo').bundle_checksum==first.bundle_checksum

    second=restarted.rollback('demo')
    assert second.bundle_checksum==manager.inspect(bundled).bundle_checksum
    assert restarted.lock_snapshot()['skills']['demo']['rollback_stack']==[]
    assert SkillManager([bundled.parent],user_root=tmp_path/'installed').inspect('demo').bundle_checksum==second.bundle_checksum
    with pytest.raises(FileNotFoundError,match='no rollback backup'):
        restarted.rollback('demo')


def test_skill_rollback_rejects_corrupt_or_untracked_backup_without_mutation(tmp_path,monkeypatch):
    bundled=tmp_path/'bundled'/'demo';bundled.mkdir(parents=True)
    (bundled/'SKILL.md').write_text('---\nname: demo\ndescription: Format text\n---\n# Format\nVersion A.\n')
    incoming=tmp_path/'incoming';incoming.mkdir()
    (incoming/'SKILL.md').write_text('---\nname: demo\ndescription: Format text\n---\n# Format\nVersion B.\n')
    manager=SkillManager([bundled.parent],user_root=tmp_path/'installed')
    with pytest.raises(FileNotFoundError,match='no installed user Skill'):
        manager.rollback('demo')
    monkeypatch.setattr(behavior_eval,'verify_gate',lambda *args:{
        'target':{'skill_checksums':{str(incoming):manager.inspect(incoming).bundle_checksum}}})
    manager.install_local(incoming,overwrite=True,report_id='fixture-reviewed')
    entry=manager.lock_snapshot()['skills']['demo']['rollback_stack'][-1]
    backup=manager.backup_root/entry['backup_name']
    (backup/'SKILL.md').write_text('tampered')
    before=manager.inspect('demo').bundle_checksum
    with pytest.raises(ValueError,match='failed its content check'):
        manager.rollback('demo')
    assert manager.inspect('demo').bundle_checksum==before


def test_skill_install_staging_failure_preserves_the_current_version(tmp_path,monkeypatch):
    import shutil
    bundled=tmp_path/'bundled'/'demo';bundled.mkdir(parents=True)
    (bundled/'SKILL.md').write_text('---\nname: demo\ndescription: Format text\n---\n# Format\nVersion A.\n')
    candidate_b=tmp_path/'candidate-b';candidate_b.mkdir()
    (candidate_b/'SKILL.md').write_text('---\nname: demo\ndescription: Format text\n---\n# Format\nVersion B.\n')
    candidate_c=tmp_path/'candidate-c';candidate_c.mkdir()
    (candidate_c/'SKILL.md').write_text('---\nname: demo\ndescription: Format text\n---\n# Format\nVersion C.\n')
    manager=SkillManager([bundled.parent],user_root=tmp_path/'installed')
    def approve(_report, _target):
        return {'target':{'skill_checksums':{
            str(candidate_b):manager.inspect(candidate_b).bundle_checksum,
            str(candidate_c):manager.inspect(candidate_c).bundle_checksum}}}
    monkeypatch.setattr(behavior_eval,'verify_gate',approve)
    manager.install_local(candidate_b,overwrite=True,report_id='fixture-reviewed')
    live_before=manager.inspect('demo').bundle_checksum
    lock_before=manager.lock_snapshot()
    original_copytree=shutil.copytree
    def fail_candidate_c(source, destination, *args, **kwargs):
        if Path(source).resolve()==candidate_c.resolve():
            raise OSError('simulated candidate copy interruption')
        return original_copytree(source,destination,*args,**kwargs)
    monkeypatch.setattr(shutil,'copytree',fail_candidate_c)
    with pytest.raises(OSError,match='simulated candidate copy interruption'):
        manager.install_local(candidate_c,overwrite=True,report_id='fixture-reviewed')
    assert manager.inspect('demo').bundle_checksum==live_before
    assert manager.lock_snapshot()==lock_before


def test_repeated_resource_dispatch_uses_same_job_and_rejects_different_inputs(tmp_path,monkeypatch):
    import threading,time
    monkeypatch.setattr(resource_jobs,'state_root',lambda:tmp_path)
    entered=threading.Event();release=threading.Event();calls=[]
    def run(operation,parameters,**kw):
        calls.append(operation);entered.set();release.wait(3);return {'fixture':True}
    monkeypatch.setattr(resource_jobs,'run_operation',run)
    try:
        a=resource_jobs.submit_job('build',{'index_id':'fixture'},request_id='stable-dispatch')
        assert entered.wait(2)
        b=resource_jobs.submit_job('build',{'index_id':'fixture'},request_id='stable-dispatch')
        assert a['id']==b['id'] and calls==['build']
        with pytest.raises(ValueError,match='different inputs'):resource_jobs.submit_job('build',{'index_id':'changed'},request_id='stable-dispatch')
    finally:
        release.set()
        for _ in range(100):
            if resource_jobs.get_job(a['id'])['status']=='succeeded':break
            time.sleep(.01)
