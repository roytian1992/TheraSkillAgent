"""Freeze, replay and inspect source-grouped therapeutic training experiments."""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from domains.theraskill.theraskill_simulation.learning_judge import LearningJudge, load_guidance
from domains.theraskill.theraskill_simulation.mechanism_audit import digest
from domains.theraskill.theraskill_simulation.mechanism_dataset import (
    check_partitions, export_blind, freeze_groups, import_blind, read_jsonl, redact_excerpt,
)

DEFAULT = ROOT / "examples/learning_mechanisms"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def corpus(directory):
    records = read_jsonl(directory / "prefixes.jsonl")
    rubric = read(directory / "rubric.json")
    protocol = read(directory / "protocol.json")
    return records, rubric, protocol


def replay(args):
    records, rubric, protocol = corpus(args.data)
    manifest = read(args.data / "split.json")
    if manifest != freeze_groups(records, protocol, rubric):
        raise ValueError("The frozen dataset, protocol or rubric changed")
    check_partitions(manifest, records)
    case = next(r for r in records if r["source_group"] == args.group)
    guide = load_guidance(args.guidance.read_text(encoding="utf-8") if args.guidance else None)
    if args.submission:
        job = read(args.submission)
        options = job["request"]["snapshot"]
        if digest(options) != job["request"]["source_sha256"]:
            raise ValueError("Submission snapshot integrity check failed")
        if not args.guidance:
            guide = job["request"]["guidance"]
    else:
        options = {"transcript": [{"turn_id":"p1", "role":"patient", "text":case["cue"]},
                                  {"turn_id":"t1", "role":"trainee", "text":case["actions"][args.action]}],
                   "objectives":rubric, "language":"zh", "context":{"source_kind":"full_session"}}
    if args.references:
        docs = read_jsonl(args.references)
        check_partitions(manifest, records, retrieval_documents=docs)
        options["references"] = docs
    # The research condition freezes its index. No mutable live retrieval is
    # mixed with the pinned passages or retrospectively injected into a replay.
    fixed = options.get("references") or []
    judge = LearningJudge(ROOT, args.model, args.extraction,
                          retrieve=lambda *a, **kw: {"index_id":digest(fixed), "matches":fixed})
    def capture(record, prompt, payload, controls):
        write(args.output / "requests" / (record["call_id"] + ".json"),
              {"audit":record, "system_prompt":prompt, "user_payload":payload, "controls":controls})
    code = {p.name:digest(p.read_text()) for p in [Path(__file__), ROOT /
            "domains/theraskill/theraskill_simulation/learning_judge.py", ROOT / "domains/theraskill/theraskill_llm.py"]}
    binding = {"schema":1, "source_group":case["source_group"] if not args.submission else None,
               "source":"synthetic_design" if not args.submission else "saved_submission", "guide":guide,
               "split":manifest, "code":code, "input_sha256":digest(options), "references_sha256":digest(fixed),
               "model":judge.client.model, "model_controls_sha256":digest({k:getattr(judge.client,k,None) for k in
                 ("model","temperature","max_output_tokens","base_url","thinking","reasoning_effort","seed","enable_thinking")}),
               "python":sys.executable, "python_version":platform.python_version()}
    path = args.output / "manifest.json"
    if path.exists():
        if read(path) != binding:
            raise ValueError("Use another output directory for a changed execution binding")
    else:
        write(path,binding)
    if (args.output / "result.json").exists():
        return
    start = time.monotonic()
    try:
        result = judge.evaluate(**options, guidance=guide, call_recorder=capture,
                                checkpoint_dir=args.output / "stages", checkpoint_scope=digest(binding))
    except Exception as exc:
        write(args.output / ("failure-" + str(time.time_ns()) + ".json"),
              {"status":"failed","error_type":type(exc).__name__,"elapsed_seconds":time.monotonic()-start})
        raise
    write(args.output / "result.json",result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    frozen = sub.add_parser("freeze")
    frozen.add_argument("--data", type=Path, default=DEFAULT)
    run = sub.add_parser("replay")
    run.add_argument("--data", type=Path, default=DEFAULT)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--group", default="misunderstanding")
    run.add_argument("--action", choices=["original","paraphrase","changed"], default="original")
    run.add_argument("--model", type=Path, default=ROOT / "configs/theraskill/retrieval.yaml")
    run.add_argument("--extraction", type=Path, default=ROOT / "configs/extraction_config.yaml")
    for name in ["guidance","submission","references"]:
        run.add_argument("--"+name,type=Path)
    fit = sub.add_parser("fit-transition")
    for name in ("training","selection","output"):
        fit.add_argument(name,type=Path)
    export = sub.add_parser("export-corrections")
    for name in ("database", "jobs", "permissions", "output"):
        export.add_argument(name, type=Path)
    export.add_argument("--identities",type=Path)
    packet = sub.add_parser("blind-export")
    packet.add_argument("rows",type=Path)
    packet.add_argument("output",type=Path)
    packet.add_argument("--identities",type=Path)
    labels = sub.add_parser("blind-import")
    for key in ["rows","private_map","output"]:
        labels.add_argument(key,type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        records, rubric, protocol = corpus(args.data)
        write(args.data / "split.json",freeze_groups(records, protocol, rubric))
    elif args.command == "replay":
        replay(args)
    elif args.command == "fit-transition":
        from domains.theraskill.theraskill_simulation.transition_policy import select_transition_complexity
        write(args.output,select_transition_complexity(read_jsonl(args.training),read_jsonl(args.selection)))
    elif args.command == "export-corrections":
        import sqlite3
        from domains.theraskill.theraskill_simulation.correction_export import export_corrections
        jobs = [read(p) for p in args.jobs.glob("*/job.json")]
        with sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro",uri=True) as db:
            actions = [json.loads(r[0]) for r in db.execute("SELECT payload FROM learning_feedback_actions ORDER BY rowid")]
        rows = export_corrections(jobs,actions,read(args.permissions),os.environ["THERASKILL_BLIND_KEY"].encode(),
                                  identities=read(args.identities) if args.identities else [])
        args.output.mkdir(parents=True, exist_ok=False)
        with (args.output/"corrections.jsonl").open("x",encoding="utf-8") as stream:
            for item,_ in rows:
                stream.write(json.dumps(item,ensure_ascii=False)+"\n")
        write(args.output/"private-map.json",{item["id"]:lookup for item,lookup in rows})
        with (args.output/"blind-input.jsonl").open("x",encoding="utf-8") as stream:
            for item,lookup in rows:
                row = {"id":item["id"],"export_authorized":True,"objective":item["objective_id"],
                       "excerpt":item["excerpt"],"judgment":item["original_judgment"],"source_group":item["source_group"],
                       "condition":item["guidance_version"],"turn_id":lookup["turn_ids"],"source":item["source"]}
                stream.write(json.dumps(row,ensure_ascii=False)+"\n")
    elif args.command == "blind-export":
        identities = read(args.identities) if args.identities else []
        items, private = export_blind(read_jsonl(args.rows),os.environ["THERASKILL_BLIND_KEY"].encode(),seed=1208,
                                      redact=lambda s:redact_excerpt(s,identities))
        write(args.output / "reviewer-packet.json",items)
        write(args.output / "private-key.json",private)
    else:
        write(args.output,import_blind(read_jsonl(args.rows),read(args.private_map)))


if __name__ == "__main__":
    main()
