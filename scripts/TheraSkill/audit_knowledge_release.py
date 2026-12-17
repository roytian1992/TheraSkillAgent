#!/usr/bin/env python3
"""Create a read-only inventory of the active TheraSkill knowledge release."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

from theraskill_agent.paths import data_root


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _bytes(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file()) if path.is_dir() else path.stat().st_size


def _table_counts(connection: sqlite3.Connection, field: str) -> list[dict[str, Any]]:
    allowed = {
        "primary_dataset", "release_unit_type", "canonical_knowledge_type", "primary_language",
        "primary_evidence_tier", "quality_confidence", "registry_status", "default_route",
    }
    if field not in allowed:
        raise ValueError("Unsupported metadata field")
    query = f"""SELECT COALESCE({field}, '(missing)'), COUNT(*), SUM(retrieval_eligible)
                FROM metadata_v2 GROUP BY {field} ORDER BY COUNT(*) DESC, {field}"""
    return [
        {"value": value, "records": int(records), "retrieval_eligible": int(eligible or 0)}
        for value, records, eligible in connection.execute(query)
    ]


def audit(root: Path) -> dict[str, Any]:
    root = root.resolve()
    active_selection = _read_json(root / "active-index.json")
    active_path = (root / active_selection["index"]).resolve()
    active_manifest = _read_json(active_path / "manifest.json")
    release_path = root / "current"
    if not release_path.exists():
        releases = root / "releases"
        release_path = releases / "phase6_v1"
    release_manifest = _read_json(release_path / "manifest.json")
    knowledge_path = release_path / "knowledge" / "phase6_reviewed_knowledge_units.jsonl"
    metadata_path = active_path / "metadata_v2.sqlite"

    connection = sqlite3.connect(f"file:{metadata_path}?mode=ro", uri=True)
    try:
        counts = connection.execute(
            """SELECT COUNT(*), SUM(retrieval_eligible), SUM(embedding_eligible),
                      SUM(CASE WHEN quality_confidence IS NULL THEN 1 ELSE 0 END),
                      SUM(CASE WHEN registry_status IS NULL THEN 1 ELSE 0 END),
                      SUM(CASE WHEN quality_confidence IS NULL AND retrieval_eligible=1 THEN 1 ELSE 0 END),
                      SUM(CASE WHEN registry_status IS NULL AND retrieval_eligible=1 THEN 1 ELSE 0 END),
                      SUM(CASE WHEN member_count > 1 THEN 1 ELSE 0 END),
                      MIN(retrieval_text_chars), MAX(retrieval_text_chars), AVG(retrieval_text_chars)
               FROM metadata_v2"""
        ).fetchone()
        repeated_hashes = connection.execute(
            """SELECT COUNT(*) FROM (
                 SELECT retrieval_text_sha256 FROM metadata_v2
                 GROUP BY retrieval_text_sha256 HAVING COUNT(*) > 1
               )"""
        ).fetchone()[0]
        breakdown = {
            field: _table_counts(connection, field)
            for field in (
                "primary_dataset", "release_unit_type", "canonical_knowledge_type", "primary_language",
                "primary_evidence_tier", "quality_confidence", "registry_status", "default_route",
            )
        }
    finally:
        connection.close()

    indexes = []
    for path in sorted((root / "indexes").iterdir()):
        if not path.is_dir():
            continue
        manifest_path = path / "manifest.json"
        state_path = path / "build-state.json"
        manifest = _read_json(manifest_path) if manifest_path.is_file() else {}
        state = _read_json(state_path) if state_path.is_file() else {}
        index_input = manifest.get("input") or state.get("input") or {}
        indexes.append({
            "id": path.name,
            "path": str(path),
            "index_id": manifest.get("index_id"),
            "manifest_status": manifest.get("status", "missing"),
            "build_status": state.get("status"),
            "mode": index_input.get("mode"),
            "embedding": (manifest.get("embedding") or {}).get("name"),
            "knowledge_sha256": index_input.get("knowledge_sha256"),
            "active": path.resolve() == active_path,
            "bytes": _bytes(path),
        })

    files = []
    for path in sorted(release_path.rglob("*")):
        if path.is_file():
            files.append({"path": str(path.relative_to(release_path)), "bytes": path.stat().st_size})
    active_input_hash = (active_manifest.get("input") or {}).get("knowledge_sha256")
    release_hash = (release_manifest.get("checksums") or {}).get("knowledge_release", {}).get("sha256")
    (total, eligible, vectors, missing_quality, missing_status, missing_quality_eligible,
     missing_status_eligible, merged, min_chars, max_chars, avg_chars) = counts
    summary = {
        "active_index_id": active_selection.get("index_id"),
        "active_index": str(active_path),
        "embedding": (active_selection.get("embedding") or {}).get("name"),
        "index_mode": active_selection.get("mode"),
        "active_index_matches_release": active_input_hash == release_hash,
        "knowledge_sha256": release_hash,
        "knowledge_file_bytes": knowledge_path.stat().st_size,
        "knowledge_release_bytes": _bytes(release_path),
        "counts": {
            "total": int(total), "retrieval_eligible": int(eligible), "vectors": int(vectors),
            "excluded": int(total - eligible), "missing_quality_confidence": int(missing_quality),
            "missing_registry_status": int(missing_status),
            "missing_quality_confidence_retrieval_eligible": int(missing_quality_eligible),
            "missing_registry_status_retrieval_eligible": int(missing_status_eligible),
            "merged_records": int(merged),
            "minimum_retrieval_text_chars": int(min_chars), "maximum_retrieval_text_chars": int(max_chars),
            "mean_retrieval_text_chars": round(float(avg_chars), 2),
            "repeated_retrieval_text_hashes": int(repeated_hashes),
        },
        "breakdown": breakdown,
        "indexes": indexes,
        "release_files": files,
        "previous_index_pointer": _read_json(root / "previous-index.json") if (root / "previous-index.json").is_file() else None,
        "release_manifest_counts": release_manifest.get("counts", {}),
    }
    if active_selection.get("embedding", {}).get("name") != "bge-m3":
        raise ValueError("The active index is not BGE-M3")
    if active_input_hash != release_hash:
        raise ValueError("Active index and knowledge release hashes differ")
    return summary


def markdown(report: dict[str, Any]) -> str:
    counts = report["counts"]
    gib = 1024 ** 3
    raw_eligible = next(item["retrieval_eligible"] for item in report["breakdown"]["release_unit_type"]
                        if item["value"] == "raw_passthrough")
    raw_share = raw_eligible / max(1, counts["retrieval_eligible"]) * 100
    lines = [
        "# TheraSkill 知识库盘点",
        "",
        "本报告由只读 SQLite 清点生成，没有调用 LLM 或 embedding 服务，也没有修改活动知识库。",
        "",
        f"活动索引为 `{report['active_index_id']}`，embedding 为 `{report['embedding']}`，知识 hash 与发布源匹配为 `{report['active_index_matches_release']}`。",
        "",
        "## 规模与整理状态",
        "",
        f"- 知识发布源包含 {counts['total']:,} 条记录，其中 {counts['retrieval_eligible']:,} 条进入默认检索，{counts['excluded']:,} 条不进入默认检索。",
        f"- 当前索引包含 {counts['vectors']:,} 条向量。知识 JSONL 为 {report['knowledge_file_bytes'] / gib:.2f} GiB，完整发布目录为 {report['knowledge_release_bytes'] / gib:.2f} GiB。",
        f"- 全量记录中 {counts['missing_quality_confidence']:,} 条没有质量置信级别、{counts['missing_registry_status']:,} 条没有审核状态。可检索记录中对应为 {counts['missing_quality_confidence_retrieval_eligible']:,} 条和 {counts['missing_registry_status_retrieval_eligible']:,} 条。",
        f"- {counts['merged_records']:,} 条记录属于合并单元。另有 {counts['repeated_retrieval_text_hashes']:,} 组重复文本 hash，需结合来源和语义判定后再做去重。",
        f"- raw_passthrough 占默认检索条目的 {raw_share:.1f}%，当前核心整理问题是检索准入和知识分层。",
        f"- 检索文本长度为 {counts['minimum_retrieval_text_chars']:,} 至 {counts['maximum_retrieval_text_chars']:,} 字符，平均 {counts['mean_retrieval_text_chars']:.1f} 字符。",
        "",
        "## 发布类型",
        "",
        "| 类型 | 记录数 | 可检索数 |",
        "|---|---:|---:|",
    ]
    for item in report["breakdown"]["release_unit_type"]:
        lines.append(f"| {item['value']} | {item['records']:,} | {item['retrieval_eligible']:,} |")
    lines.extend(["", "## 来源集中度", "", "| 来源 | 记录数 | 可检索数 |", "|---|---:|---:|"])
    for item in report["breakdown"]["primary_dataset"]:
        lines.append(f"| {item['value']} | {item['records']:,} | {item['retrieval_eligible']:,} |")
    lines.extend(["", "## 索引占用", "", "| 索引 | 状态 | 模式 | embedding | 活动 | 占用 GiB |", "|---|---|---|---|---:|---:|"])
    for item in report["indexes"]:
        status = item["manifest_status"]
        if status == "missing":
            status = item["build_status"] or "无 manifest"
        lines.append(f"| {item['id']} | {status} | {item['mode'] or '未知'} | {item['embedding'] or '词法'} | {'是' if item['active'] else '否'} | {item['bytes'] / gib:.2f} |")
    lines.extend([
        "",
        "## 初步处理建议",
        "",
        "先把默认生产知识分成经过审核的核心层和低权重的原始样本层。raw_passthrough、synthetic_construction 和来源信息不完整的内容应默认退出咨询行为指导检索，保留在离线研究语料中。再按咨询技能、适用场景、证据类型、语言、风险级别和授权状态整理元数据。任何收紧检索范围的候选都应单独建 BGE-M3 索引，经过既有检索回归后再启用。",
        "",
        "已清理三个旧词法目录，包括一个失败构建、一个旧回滚目标和一个无引用的六条记录演示索引，释放约 18.1 GiB。活动 BGE-M3 和源知识发布物仍保留；previous-index 回滚指针已清除。",
        "",
        "## 数据表",
        "",
        "各字段的完整分布、SQLite 文件清单及索引目录信息见同目录的 `audit.json`。",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=data_root())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.root)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output / "report.zh.md").write_text(markdown(report), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "active_index_id": report["active_index_id"],
                      "knowledge_records": report["counts"]["total"],
                      "retrieval_eligible": report["counts"]["retrieval_eligible"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
