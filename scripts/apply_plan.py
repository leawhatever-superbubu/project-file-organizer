#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_BACKUP_DIR_NAME = ".project-file-organizer-backup"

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
    parser = argparse.ArgumentParser(description="Apply a project file organization plan.")
    parser.add_argument(
        "--root",
        action="append",
        help="Allowed root directory, repeatable. Format: /path or /path::purpose. If omitted, use roots declared in the plan.",
    )
    parser.add_argument("--plan", required=True, help="Classification plan JSON path.")
    parser.add_argument("--execute", action="store_true", help="Apply changes. Omit for dry-run.")
    parser.add_argument("--no-backup", action="store_true", help="Disable backup for move operations.")
    parser.add_argument("--backup-dir-name", default=DEFAULT_BACKUP_DIR_NAME, help="Backup directory name under each source root.")
    return parser.parse_args()



def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)



def slugify(value: str) -> str:
    normalized = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", value.strip().lower(), flags=re.UNICODE)
    normalized = normalized.strip("-_")
    return normalized or "root"



def split_root_spec(raw_spec: str) -> tuple[str, str | None]:
    path_text, separator, purpose_text = raw_spec.partition("::")
    purpose = purpose_text.strip() if separator else ""
    return path_text.strip(), purpose or None



def infer_root_purpose(root: Path) -> str:
    return ROOT_PURPOSE_HINTS.get(root.name.strip().lower(), "general")



def build_root_records_from_specs(raw_specs: list[str]) -> list[dict[str, str]]:
    seen_ids: Counter[str] = Counter()
    records: list[dict[str, str]] = []
    for index, raw_spec in enumerate(raw_specs, start=1):
        path_text, explicit_purpose = split_root_spec(raw_spec)
        if not path_text:
            raise SystemExit(f"Invalid --root value at position {index}: {raw_spec!r}")
        root = Path(path_text).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            raise SystemExit(f"Root directory does not exist or is not a directory: {root}")
        base_id = slugify(root.name)
        duplicate_count = seen_ids[base_id]
        seen_ids[base_id] += 1
        root_id = base_id if duplicate_count == 0 else f"{base_id}-{duplicate_count + 1}"
        records.append(
            {
                "root_id": root_id,
                "path": str(root),
                "purpose": explicit_purpose or infer_root_purpose(root),
            }
        )
    return records



def build_root_records_from_plan(plan: dict[str, Any]) -> list[dict[str, str]]:
    roots = plan.get("roots")
    if isinstance(roots, list) and roots:
        records: list[dict[str, str]] = []
        seen_root_ids: set[str] = set()
        for index, root in enumerate(roots, start=1):
            if not isinstance(root, dict):
                continue
            path_text = str(root.get("path") or "").strip()
            if not path_text:
                continue
            root_path = Path(path_text).expanduser().resolve()
            root_id = str(root.get("root_id") or slugify(root_path.name) or f"root-{index}")
            if root_id in seen_root_ids:
                raise SystemExit(f"Duplicate root_id in plan roots: {root_id}")
            seen_root_ids.add(root_id)
            records.append(
                {
                    "root_id": root_id,
                    "path": str(root_path),
                    "purpose": str(root.get("purpose") or infer_root_purpose(root_path)),
                }
            )
        if records:
            return records

    legacy_root = plan.get("root")
    if isinstance(legacy_root, str) and legacy_root.strip():
        root_path = Path(legacy_root).expanduser().resolve()
        return [
            {
                "root_id": slugify(root_path.name),
                "path": str(root_path),
                "purpose": infer_root_purpose(root_path),
            }
        ]
    return []



def resolve_roots(plan: dict[str, Any], raw_specs: list[str] | None) -> list[dict[str, Any]]:
    roots = build_root_records_from_specs(raw_specs) if raw_specs else build_root_records_from_plan(plan)
    if not roots:
        raise SystemExit("No roots available. Provide --root or include roots/root in the plan.")

    resolved_records: list[dict[str, Any]] = []
    for root in roots:
        path_obj = Path(root["path"]).expanduser().resolve()
        if not path_obj.exists() or not path_obj.is_dir():
            raise SystemExit(f"Root directory does not exist or is not a directory: {path_obj}")
        resolved_records.append({**root, "path_obj": path_obj})
    return resolved_records



def ensure_within_root(root: Path, candidate: Path) -> Path:
    resolved = candidate.resolve()
    resolved.relative_to(root)
    return resolved



def safe_root_join(root: Path, relative_path: str) -> Path:
    candidate = (root / relative_path).resolve()
    candidate.relative_to(root)
    return candidate



def copy_item(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        if destination.exists():
            raise FileExistsError(f"Backup destination already exists: {destination}")
        shutil.copytree(source, destination)
    else:
        shutil.copy2(source, destination)



def move_item(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"Target already exists: {destination}")
    shutil.move(str(source), str(destination))



def default_root_id(roots: list[dict[str, Any]]) -> str | None:
    return roots[0]["root_id"] if len(roots) == 1 else None



def collect_actions(plan: dict[str, Any], fallback_root_id: str | None) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    for project in plan.get("projects", []):
        project_name = project.get("project_name", "project")
        project_target_root = project.get("target_root") or fallback_root_id
        for item in project.get("items", []):
            entry = {"bucket": project_name, **item}
            if not entry.get("source_root") and fallback_root_id:
                entry["source_root"] = fallback_root_id
            if entry.get("action") == "move" and not entry.get("target_root") and project_target_root:
                entry["target_root"] = project_target_root
            actions.append(entry)
    for item in plan.get("standalone_items", []):
        entry = {"bucket": "standalone", **item}
        if not entry.get("source_root") and fallback_root_id:
            entry["source_root"] = fallback_root_id
        if entry.get("action") == "move" and not entry.get("target_root"):
            entry["target_root"] = entry.get("source_root")
        actions.append(entry)
    return actions



def detect_overlaps(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    normalized = sorted((root_id, path.strip("/")) for root_id, path in items)
    overlaps: list[tuple[str, str]] = []
    for index, (root_id, path) in enumerate(normalized):
        prefix = f"{path}/"
        for other_root_id, other_path in normalized[index + 1 :]:
            if other_root_id != root_id:
                continue
            if other_path.startswith(prefix):
                overlaps.append((f"[{root_id}] {path}", f"[{other_root_id}] {other_path}"))
    return overlaps



def describe_item(root_id: str, relative_path: str) -> str:
    return f"[{root_id}] {relative_path}"



def build_backup_layout(roots: list[dict[str, Any]], backup_dir_name: str, timestamp: str) -> dict[str, dict[str, Path]]:
    layout: dict[str, dict[str, Path]] = {}
    for root in roots:
        backup_root = root["path_obj"] / backup_dir_name / timestamp
        layout[root["root_id"]] = {
            "backup_root": backup_root,
            "deleted_root": backup_root / "deleted",
            "snapshot_root": backup_root / "before_move",
        }
    return layout



def main() -> int:
    args = parse_args()
    plan = load_json(Path(args.plan).expanduser().resolve())
    roots = resolve_roots(plan, args.root)
    roots_by_id = {root["root_id"]: root for root in roots}
    fallback_root_id = default_root_id(roots)

    actions = collect_actions(plan, fallback_root_id)
    actionable_sources: list[tuple[str, str]] = []
    for item in actions:
        if item.get("action") in {"move", "delete"}:
            source_root = item.get("source_root") or fallback_root_id
            if not source_root:
                raise SystemExit(f"Action requires source_root when multiple roots are declared: {item}")
            actionable_sources.append((source_root, str(item.get("source", ""))))
    overlaps = detect_overlaps(actionable_sources)
    if overlaps:
        formatted = ", ".join(f"{left} -> {right}" for left, right in overlaps)
        raise SystemExit(f"Plan contains overlapping source paths, please simplify the plan first: {formatted}")

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_layout = build_backup_layout(roots, args.backup_dir_name, timestamp)

    print(f"Mode: {'EXECUTE' if args.execute else 'DRY-RUN'}")
    print(f"Declared roots: {len(roots)}")
    for root in roots:
        print(f"  - [{root['root_id']}] {root['path_obj']} ({root['purpose']})")
    print(f"Plan actions: {len(actions)}")

    touched_root_ids: set[str] = set()

    for item in actions:
        source_rel = item.get("source")
        action = item.get("action", "keep")
        if not source_rel:
            raise SystemExit("Found action without source path.")

        source_root_id = item.get("source_root") or fallback_root_id
        if not source_root_id:
            raise SystemExit(f"Missing source_root for action: {item}")
        if source_root_id not in roots_by_id:
            raise SystemExit(f"Unknown source_root {source_root_id!r} for source {source_rel}")

        source_root = roots_by_id[source_root_id]
        try:
            source_path = safe_root_join(source_root["path_obj"], source_rel)
        except Exception as error:  # noqa: BLE001
            raise SystemExit(f"Invalid source path {describe_item(source_root_id, source_rel)!r}: {error}") from error

        if not source_path.exists():
            raise SystemExit(f"Source does not exist: {describe_item(source_root_id, source_rel)}")

        if action == "keep":
            print(f"KEEP    {describe_item(source_root_id, source_rel)}")
            continue

        if action == "move":
            target_rel = item.get("target")
            if not target_rel:
                raise SystemExit(f"Move action missing target: {describe_item(source_root_id, source_rel)}")
            target_root_id = item.get("target_root") or source_root_id
            if target_root_id not in roots_by_id:
                raise SystemExit(f"Unknown target_root {target_root_id!r} for source {source_rel}")
            target_root = roots_by_id[target_root_id]
            try:
                target_path = safe_root_join(target_root["path_obj"], target_rel)
            except Exception as error:  # noqa: BLE001
                raise SystemExit(f"Invalid target path {describe_item(target_root_id, target_rel)!r}: {error}") from error

            if target_path == source_path:
                print(f"KEEP    {describe_item(source_root_id, source_rel)} (target unchanged)")
                continue

            if source_path.is_dir() and source_root_id == target_root_id:
                try:
                    target_path.relative_to(source_path)
                    raise SystemExit(
                        f"Invalid move: cannot move directory into itself: {describe_item(source_root_id, source_rel)} -> {describe_item(target_root_id, target_rel)}"
                    )
                except ValueError:
                    pass

            print(f"MOVE    {describe_item(source_root_id, source_rel)} -> {describe_item(target_root_id, target_rel)}")
            if args.execute:
                touched_root_ids.add(source_root_id)
                touched_root_ids.add(target_root_id)
                if not args.no_backup:
                    copy_item(source_path, backup_layout[source_root_id]["snapshot_root"] / source_rel)
                move_item(source_path, target_path)
            continue

        if action == "delete":
            destination = backup_layout[source_root_id]["deleted_root"] / source_rel
            print(
                f"DELETE  {describe_item(source_root_id, source_rel)} -> "
                f"{source_root['path_obj'] / args.backup_dir_name / timestamp / 'deleted' / source_rel}"
            )
            if args.execute:
                touched_root_ids.add(source_root_id)
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.exists():
                    raise SystemExit(f"Soft-delete destination already exists: {destination}")
                shutil.move(str(source_path), str(destination))
            continue

        raise SystemExit(f"Unsupported action {action!r} for source {describe_item(source_root_id, source_rel)}")

    if args.execute:
        print("Execution completed successfully.")
        if not args.no_backup:
            for root_id in sorted(touched_root_ids):
                print(f"Backup snapshot stored in {backup_layout[root_id]['snapshot_root']}")
        for root_id in sorted(touched_root_ids):
            print(f"Soft-deleted items stored in {backup_layout[root_id]['deleted_root']}")
    else:
        print("Dry-run completed. Re-run with --execute to apply changes.")

    return 0



if __name__ == "__main__":
    raise SystemExit(main())
