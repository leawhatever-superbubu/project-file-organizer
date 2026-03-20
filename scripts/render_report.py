#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_PURPOSE_HINTS = {
    "documents": "personal",
    "document": "personal",
    "desktop": "work",
    "downloads": "temporary",
    "download": "temporary",
    "文稿": "personal",
    "桌面": "work",
    "下载": "temporary",
}



def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render a markdown report for a project file organization plan.")
    parser.add_argument("--manifest", required=True, help="Input manifest JSON path.")
    parser.add_argument("--output", required=True, help="Output markdown report path.")
    parser.add_argument("--plan", help="Optional classification plan JSON path.")
    return parser.parse_args()



def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)



def format_size(size: int | None) -> str:
    if size is None:
        return "-"
    value = float(size)
    units = ["B", "KB", "MB", "GB", "TB"]
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    if index == 0:
        return f"{int(value)} {units[index]}"
    return f"{value:.1f} {units[index]}"



def slugify(value: str) -> str:
    normalized = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", value.strip().lower(), flags=re.UNICODE)
    normalized = normalized.strip("-_")
    return normalized or "root"



def infer_root_purpose(path_text: str) -> str:
    return ROOT_PURPOSE_HINTS.get(Path(path_text).name.strip().lower(), "general")



def normalize_manifest_roots(manifest: dict[str, Any]) -> list[dict[str, str]]:
    roots = manifest.get("roots")
    if isinstance(roots, list) and roots:
        normalized = []
        for root in roots:
            if not isinstance(root, dict):
                continue
            path_text = str(root.get("path") or "").strip()
            if not path_text:
                continue
            normalized.append(
                {
                    "root_id": str(root.get("root_id") or slugify(Path(path_text).name)),
                    "path": path_text,
                    "purpose": str(root.get("purpose") or infer_root_purpose(path_text)),
                }
            )
        if normalized:
            return normalized

    legacy_root = manifest.get("root")
    if isinstance(legacy_root, str) and legacy_root.strip():
        return [
            {
                "root_id": slugify(Path(legacy_root).name),
                "path": legacy_root,
                "purpose": infer_root_purpose(legacy_root),
            }
        ]
    return []



def default_root_id(roots: list[dict[str, str]]) -> str | None:
    return roots[0]["root_id"] if len(roots) == 1 else None



def make_item_key(root_id: str, relative_path: str) -> str:
    return f"{root_id}:{relative_path}"



def build_manifest_index(manifest: dict[str, Any], fallback_root_id: str | None) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for item in manifest.get("loose_root_files", []):
        root_id = item.get("root_id") or fallback_root_id or "root"
        index[make_item_key(root_id, item["path"])] = item
    for directory in manifest.get("directories", []):
        directory_root_id = directory.get("root_id") or fallback_root_id or "root"
        for item in directory.get("media_items", []):
            root_id = item.get("root_id") or directory_root_id
            index[make_item_key(root_id, item["path"])] = item
        for sample in directory.get("sampled_files", []):
            root_id = sample.get("root_id") or directory_root_id
            index.setdefault(make_item_key(root_id, sample["path"]), {"path": sample["path"], "size": sample.get("size")})
    return index



def render_table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        safe_row = [cell.replace("\n", " ") for cell in row]
        lines.append("| " + " | ".join(safe_row) + " |")
    return lines



def format_root_cell(root_id: str | None) -> str:
    return f"`{root_id}`" if root_id else "-"



def render_project_section(project: dict[str, Any], fallback_root_id: str | None) -> list[str]:
    lines = [f"## 项目：{project.get('project_name', '未命名项目')}", ""]
    if project.get("summary"):
        lines.append(f"- **说明**：{project['summary']}")
    if project.get("target_root") or fallback_root_id:
        lines.append(f"- **目标根目录**：{format_root_cell(project.get('target_root') or fallback_root_id)}")
    if project.get("target_dir"):
        lines.append(f"- **目标目录**：`{project['target_dir']}`")
    items = project.get("items", [])
    lines.append(f"- **条目数**：{len(items)}")
    lines.append("")
    if items:
        rows = []
        project_target_root = project.get("target_root") or fallback_root_id
        for item in items:
            action = item.get("action", "-")
            source_root = item.get("source_root") or fallback_root_id
            target_root = item.get("target_root") or (project_target_root if action == "move" else None)
            rows.append([
                format_root_cell(source_root),
                f"`{item.get('source', '-')}`",
                action,
                format_root_cell(target_root) if action == "move" else "-",
                f"`{item.get('target')}`" if item.get("target") else "-",
                item.get("confidence", "-"),
                item.get("reason", "-"),
            ])
        lines.extend(render_table(["来源根", "来源", "动作", "目标根", "目标", "置信度", "原因"], rows))
        lines.append("")
    return lines



def main() -> int:
    args = parse_args()
    manifest = load_json(Path(args.manifest).expanduser().resolve())
    plan = load_json(Path(args.plan).expanduser().resolve()) if args.plan else None
    output_path = Path(args.output).expanduser().resolve()

    roots = normalize_manifest_roots(manifest)
    fallback_root_id = default_root_id(roots)
    summary = manifest.get("summary", {})
    manifest_index = build_manifest_index(manifest, fallback_root_id)

    lines: list[str] = []
    lines.append("# 文件整理报告")
    lines.append("")
    if roots:
        lines.append("> 已声明根目录：")
        for root in roots:
            lines.append(f"> - [{root['root_id']}] `{root['path']}` ({root['purpose']})")
    scanned_at = manifest.get("scanned_at")
    if scanned_at:
        try:
            scanned_at_value = datetime.fromisoformat(scanned_at.replace("Z", "+00:00"))
            lines.append(f"> 扫描时间：{scanned_at_value.isoformat(sep=' ', timespec='seconds')}")
        except ValueError:
            lines.append(f"> 扫描时间：{scanned_at}")
    lines.append(
        "> 文件总数：{file_count} | 目录总数：{directory_count} | 图片：{image_count} | 视频：{video_count} | 文档：{document_count} | 压缩包：{archive_count}".format(
            file_count=summary.get("file_count", 0),
            directory_count=summary.get("directory_count", 0),
            image_count=summary.get("image_count", 0),
            video_count=summary.get("video_count", 0),
            document_count=summary.get("document_count", 0),
            archive_count=summary.get("archive_count", 0),
        )
    )
    if summary.get("truncated"):
        lines.append("> 注意：扫描已触发 max_files 限制，结果可能不完整。")
    lines.append("")

    root_summaries = manifest.get("root_summaries", [])
    if root_summaries:
        lines.append("## 根目录概览")
        lines.append("")
        root_rows = []
        for entry in root_summaries:
            entry_summary = entry.get("summary", {})
            root_rows.append([
                format_root_cell(entry.get("root_id")),
                entry.get("purpose", "-"),
                f"`{entry.get('path', '-')}`",
                str(entry_summary.get("file_count", 0)),
                str(entry_summary.get("directory_count", 0)),
                str(entry_summary.get("document_count", 0)),
                str(entry_summary.get("archive_count", 0)),
            ])
        lines.extend(render_table(["根ID", "用途", "路径", "文件数", "目录数", "文档", "压缩包"], root_rows))
        lines.append("")

    lines.append("## 顶层概览")
    lines.append("")
    top_rows = []
    for entry in manifest.get("top_level_entries", []):
        top_rows.append([
            format_root_cell(entry.get("root_id") or fallback_root_id),
            entry.get("root_purpose", "-"),
            f"`{entry.get('path', '-')}`",
            entry.get("kind", "-"),
        ])
    if top_rows:
        lines.extend(render_table(["根", "用途", "条目", "类型"], top_rows))
    else:
        lines.append("- 无可见顶层条目")
    lines.append("")

    if plan:
        for project in plan.get("projects", []):
            lines.extend(render_project_section(project, fallback_root_id))

        standalone = plan.get("standalone_items", [])
        lines.append("## 独立条目")
        lines.append("")
        if standalone:
            rows = []
            for item in standalone:
                action = item.get("action", "-")
                source_root = item.get("source_root") or fallback_root_id
                target_root = item.get("target_root") or (source_root if action == "move" else None)
                rows.append([
                    format_root_cell(source_root),
                    f"`{item.get('source', '-')}`",
                    action,
                    format_root_cell(target_root) if action == "move" else "-",
                    f"`{item.get('target')}`" if item.get("target") else "-",
                    item.get("confidence", "-"),
                    item.get("reason", "-"),
                ])
            lines.extend(render_table(["来源根", "来源", "动作", "目标根", "目标", "置信度", "原因"], rows))
        else:
            lines.append("- 无")
        lines.append("")

        uncertain = plan.get("uncertain_items", [])
        lines.append("## 待确认条目")
        lines.append("")
        if uncertain:
            rows = []
            for item in uncertain:
                rows.append([
                    format_root_cell(item.get("source_root") or fallback_root_id),
                    f"`{item.get('source', '-')}`",
                    ", ".join(item.get("possible_projects", [])) or "-",
                    item.get("reason", "-"),
                    item.get("next_step", "-"),
                ])
            lines.extend(render_table(["来源根", "来源", "可能项目", "原因", "建议下一步"], rows))
        else:
            lines.append("- 无")
        lines.append("")

        archive_review = plan.get("archive_review", [])
        lines.append("## 压缩包审阅")
        lines.append("")
        if archive_review:
            rows = []
            for item in archive_review:
                source_root = item.get("source_root") or fallback_root_id or "root"
                meta = manifest_index.get(make_item_key(source_root, item.get("source", "")), {})
                rows.append([
                    format_root_cell(source_root),
                    f"`{item.get('source', '-')}`",
                    format_size(meta.get("size")),
                    item.get("suggested_action", "inspect"),
                    item.get("reason", "-"),
                ])
            lines.extend(render_table(["来源根", "来源", "大小", "建议动作", "原因"], rows))
        else:
            lines.append("- 无")
        lines.append("")

        notes = plan.get("notes", [])
        if notes:
            lines.append("## 备注")
            lines.append("")
            for note in notes:
                lines.append(f"- {note}")
            lines.append("")
    else:
        lines.append("## 目录采样摘要")
        lines.append("")
        for directory in manifest.get("directories", []):
            rel = directory.get("relative_path", ".")
            root_id = directory.get("root_id") or fallback_root_id
            lines.append(f"### [{root_id}] `{rel}`")
            signals = directory.get("signals", {})
            titles = ", ".join(signals.get("titles", [])) or "-"
            technologies = ", ".join(signals.get("technologies", [])) or "-"
            keywords = ", ".join(signals.get("keywords", [])) or "-"
            lines.append(f"- **用途**：{directory.get('root_purpose', '-')}")
            lines.append(f"- **标题线索**：{titles}")
            lines.append(f"- **技术栈线索**：{technologies}")
            lines.append(f"- **关键词**：{keywords}")
            lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    print(f"Report written to {output_path}")
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
