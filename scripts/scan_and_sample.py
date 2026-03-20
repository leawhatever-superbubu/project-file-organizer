#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "scan": {
        "max_depth": 6,
        "max_files": 5000,
        "max_sample_lines": 30,
        "max_excerpt_chars": 1200,
        "max_sampled_text_files_per_directory": 5,
        "ignore_directories": [
            ".git",
            "node_modules",
            "dist",
            "build",
            ".next",
            ".nuxt",
            "coverage",
            "__pycache__",
            ".pytest_cache",
            ".idea",
            ".vscode",
            ".DS_Store",
            "target",
            "bin",
            "obj",
        ],
        "ignore_file_suffixes": [".pyc", ".pyo", ".map", ".lock", ".tmp", ".swp"],
    }
}

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".vue", ".html", ".css", ".scss", ".less",
    ".json", ".yaml", ".yml", ".md", ".txt", ".toml", ".ini", ".cfg", ".conf", ".env",
    ".sh", ".zsh", ".bash", ".sql", ".csv", ".tsv", ".xml", ".java", ".kt", ".go", ".rs",
    ".c", ".cc", ".cpp", ".h", ".hpp", ".swift", ".rb", ".php",
}

PRIORITY_FILENAMES = [
    "readme.md",
    "readme.txt",
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "makefile",
    "go.mod",
    "cargo.toml",
    "pom.xml",
    "vite.config.ts",
    "vite.config.js",
    "tsconfig.json",
    "app.py",
    "main.py",
    "server.py",
    "index.ts",
    "index.js",
    "app.vue",
    "app.tsx",
    "app.jsx",
]

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".heic", ".tiff"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac"}
DOCUMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".pages", ".key"}
ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".tgz"}

TECH_PATTERNS = {
    "vue": ["vue", "pinia", "vite.config", "app.vue"],
    "react": ["react", "next", "tsx", "jsx"],
    "fastapi": ["fastapi", "uvicorn", "pydantic"],
    "flask": ["flask", "jinja"],
    "django": ["django", "manage.py"],
    "node": ["package.json", "node_modules", "express", "koa", "nest"],
    "python": ["pyproject.toml", "requirements.txt", "python", "pip"],
    "docker": ["dockerfile", "docker-compose", "container"],
    "postgresql": ["postgres", "postgresql", "sqlalchemy"],
    "mysql": ["mysql", "pymysql"],
    "wechat": ["miniprogram", "weapp", "wx."],
    "storybook": ["storybook"],
}

STOP_WORDS = {
    "the", "and", "for", "with", "from", "this", "that", "into", "your", "http", "https",
    "readme", "package", "const", "true", "false", "null", "none", "import", "export", "default",
    "project", "script", "build", "dist", "index", "main", "file", "files", "root", "path",
    "一个", "一些", "用于", "以及", "项目", "目录", "文件", "内容", "功能", "说明", "默认",
}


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


def deep_update(base: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    for key, value in incoming.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_update(base[key], value)
        else:
            base[key] = value
    return base



def load_config(path: Path | None) -> dict[str, Any]:
    config = deepcopy(DEFAULT_CONFIG)
    if path and path.exists():
        with path.open("r", encoding="utf-8") as fh:
            loaded = json.load(fh)
        deep_update(config, loaded)
    return config



def relative_posix(path: Path, root: Path) -> str:
    rel = path.relative_to(root)
    return "." if str(rel) == "." else rel.as_posix()



def make_locator(root_id: str, relative_path: str) -> str:
    return f"{root_id}:{relative_path}"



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



def build_root_records(raw_specs: list[str]) -> list[dict[str, str]]:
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



def classify_suffix(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in VIDEO_EXTENSIONS:
        return "video"
    if suffix in AUDIO_EXTENSIONS:
        return "audio"
    if suffix in DOCUMENT_EXTENSIONS:
        return "document"
    if suffix in ARCHIVE_EXTENSIONS:
        return "archive"
    if suffix in TEXT_EXTENSIONS or path.name.lower() in {"dockerfile", "makefile"}:
        return "text"
    return "binary"



def read_text_excerpt(path: Path, max_lines: int, max_chars: int) -> str:
    encodings = ["utf-8", "utf-8-sig", "gb18030", "latin-1"]
    for encoding in encodings:
        try:
            with path.open("r", encoding=encoding, errors="strict") as fh:
                lines: list[str] = []
                for index, line in enumerate(fh):
                    if index >= max_lines:
                        break
                    stripped = line.rstrip()
                    if stripped:
                        lines.append(stripped)
                excerpt = "\n".join(lines).strip()
                return excerpt[:max_chars]
        except (UnicodeDecodeError, OSError):
            continue
    return ""



def extract_title(path: Path, excerpt: str) -> str | None:
    lower_name = path.name.lower()
    if lower_name == "package.json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            name = data.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
        except Exception:
            return None
    if lower_name == "pyproject.toml":
        match = re.search(r'^name\s*=\s*["\']([^"\']+)["\']', excerpt, flags=re.MULTILINE)
        if match:
            return match.group(1).strip()
    for line in excerpt.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("# ").strip() or None
    return None



def extract_keywords(text: str, limit: int = 12) -> list[str]:
    candidates: list[str] = []
    for token in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}|[\u4e00-\u9fff]{2,8}", text):
        token_norm = token.strip("_- ").lower()
        if not token_norm or token_norm in STOP_WORDS:
            continue
        candidates.append(token_norm)
    seen: set[str] = set()
    result: list[str] = []
    for item in candidates:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
        if len(result) >= limit:
            break
    return result



def detect_technologies(path: Path, excerpt: str) -> list[str]:
    haystack = f"{path.name.lower()}\n{excerpt.lower()}"
    detected = [tech for tech, patterns in TECH_PATTERNS.items() if any(pattern in haystack for pattern in patterns)]
    return sorted(set(detected))



def choose_sample_files(file_paths: list[Path], limit: int) -> list[Path]:
    def score(path: Path) -> tuple[int, str]:
        lower_name = path.name.lower()
        if lower_name in PRIORITY_FILENAMES:
            return (0, lower_name)
        if path.suffix.lower() in {".md", ".json", ".toml", ".py", ".ts", ".js", ".vue"}:
            return (1, lower_name)
        return (2, lower_name)

    unique_sorted = sorted(file_paths, key=score)
    return unique_sorted[:limit]



def collect_directory_record(
    current_dir: Path,
    root_info: dict[str, str],
    visible_dirs: list[str],
    visible_files: list[Path],
    config: dict[str, Any],
) -> dict[str, Any]:
    root = Path(root_info["path"])
    root_id = root_info["root_id"]
    root_purpose = root_info["purpose"]
    scan_config = config["scan"]
    text_files = [item for item in visible_files if classify_suffix(item) == "text"]
    sampled_files = choose_sample_files(text_files, scan_config["max_sampled_text_files_per_directory"])

    sample_records: list[dict[str, Any]] = []
    all_titles: list[str] = []
    tech_counter: Counter[str] = Counter()
    keyword_counter: Counter[str] = Counter()

    for sample in sampled_files:
        excerpt = read_text_excerpt(sample, scan_config["max_sample_lines"], scan_config["max_excerpt_chars"])
        title = extract_title(sample, excerpt)
        technologies = detect_technologies(sample, excerpt)
        keywords = extract_keywords(f"{sample.name}\n{excerpt}")
        if title:
            all_titles.append(title)
        tech_counter.update(technologies)
        keyword_counter.update(keywords)
        relative_path = relative_posix(sample, root)
        sample_records.append(
            {
                "root_id": root_id,
                "root_path": str(root),
                "root_purpose": root_purpose,
                "locator": make_locator(root_id, relative_path),
                "path": relative_path,
                "name": sample.name,
                "title": title,
                "technologies": technologies,
                "keywords": keywords,
                "excerpt": excerpt,
                "size": sample.stat().st_size,
            }
        )

    media_items: list[dict[str, Any]] = []
    media_counts: Counter[str] = Counter()
    for item in sorted(visible_files, key=lambda entry: entry.name.lower()):
        kind = classify_suffix(item)
        media_counts[kind] += 1
        if kind in {"image", "video", "audio", "document", "archive"}:
            relative_path = relative_posix(item, root)
            media_items.append(
                {
                    "root_id": root_id,
                    "root_path": str(root),
                    "root_purpose": root_purpose,
                    "locator": make_locator(root_id, relative_path),
                    "path": relative_path,
                    "name": item.name,
                    "kind": kind,
                    "size": item.stat().st_size,
                }
            )

    titles = []
    seen_titles: set[str] = set()
    for title in all_titles:
        normalized = title.strip().lower()
        if normalized and normalized not in seen_titles:
            seen_titles.add(normalized)
            titles.append(title.strip())

    relative_path = relative_posix(current_dir, root)
    record = {
        "root_id": root_id,
        "root_path": str(root),
        "root_purpose": root_purpose,
        "locator": make_locator(root_id, relative_path),
        "relative_path": relative_path,
        "depth": len(current_dir.relative_to(root).parts),
        "subdirectories": sorted(visible_dirs),
        "file_count": len(visible_files),
        "priority_files": [sample["name"] for sample in sample_records if sample["name"].lower() in PRIORITY_FILENAMES],
        "signals": {
            "titles": titles[:5],
            "technologies": [item for item, _ in tech_counter.most_common(8)],
            "keywords": [item for item, _ in keyword_counter.most_common(12)],
        },
        "sampled_files": sample_records,
        "media_counts": dict(media_counts),
        "media_items": media_items[:20],
    }
    return record



def scan_single_root(root_info: dict[str, str], config: dict[str, Any]) -> dict[str, Any]:
    root = Path(root_info["path"])
    scan_config = config["scan"]
    ignore_dirs = set(scan_config["ignore_directories"])
    ignore_suffixes = tuple(scan_config["ignore_file_suffixes"])

    directory_records: list[dict[str, Any]] = []
    counters: Counter[str] = Counter()
    total_files = 0
    total_directories = 0
    truncated = False

    for current, dirnames, filenames in os.walk(root, topdown=True):
        current_dir = Path(current)
        depth = len(current_dir.relative_to(root).parts)
        if depth > scan_config["max_depth"]:
            dirnames[:] = []
            continue

        dirnames[:] = [name for name in dirnames if name not in ignore_dirs and not name.startswith(".")]
        visible_files: list[Path] = []
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            if name.lower().endswith(ignore_suffixes):
                continue
            visible_files.append(current_dir / name)

        total_directories += 1
        total_files += len(visible_files)
        if total_files > scan_config["max_files"]:
            truncated = True
            break

        for file_path in visible_files:
            counters[classify_suffix(file_path)] += 1

        directory_records.append(collect_directory_record(current_dir, root_info, dirnames, visible_files, config))

    top_level_entries: list[dict[str, Any]] = []
    for child in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if child.name.startswith("."):
            continue
        if child.is_dir() and child.name in ignore_dirs:
            continue
        if child.is_file() and child.name.lower().endswith(ignore_suffixes):
            continue
        relative_path = relative_posix(child, root)
        top_level_entries.append(
            {
                "root_id": root_info["root_id"],
                "root_path": str(root),
                "root_purpose": root_info["purpose"],
                "locator": make_locator(root_info["root_id"], relative_path),
                "name": child.name,
                "path": relative_path,
                "kind": "directory" if child.is_dir() else classify_suffix(child),
            }
        )

    archives = []
    loose_root_files = []
    for entry in top_level_entries:
        item_path = root / entry["path"]
        if item_path.is_file():
            item = {
                "root_id": entry["root_id"],
                "root_path": entry["root_path"],
                "root_purpose": entry["root_purpose"],
                "locator": entry["locator"],
                "path": entry["path"],
                "name": item_path.name,
                "kind": classify_suffix(item_path),
                "size": item_path.stat().st_size,
            }
            loose_root_files.append(item)
            if item["kind"] == "archive":
                archives.append(item)

    summary = {
        "directory_count": total_directories,
        "file_count": total_files,
        "text_count": counters["text"],
        "image_count": counters["image"],
        "video_count": counters["video"],
        "audio_count": counters["audio"],
        "document_count": counters["document"],
        "archive_count": counters["archive"],
        "binary_count": counters["binary"],
        "truncated": truncated,
    }

    return {
        "root_id": root_info["root_id"],
        "path": str(root),
        "purpose": root_info["purpose"],
        "summary": summary,
        "top_level_entries": top_level_entries,
        "loose_root_files": loose_root_files,
        "archives": archives,
        "directories": sorted(directory_records, key=lambda item: (item["depth"], item["relative_path"])),
    }



def build_manifest(roots: list[dict[str, str]], config: dict[str, Any]) -> dict[str, Any]:
    root_manifests = [scan_single_root(root_info, config) for root_info in roots]

    aggregate_summary: Counter[str] = Counter()
    top_level_entries: list[dict[str, Any]] = []
    loose_root_files: list[dict[str, Any]] = []
    archives: list[dict[str, Any]] = []
    directories: list[dict[str, Any]] = []
    root_summaries: list[dict[str, Any]] = []

    for root_manifest in root_manifests:
        summary = root_manifest["summary"]
        for key, value in summary.items():
            if key == "truncated":
                continue
            aggregate_summary[key] += int(value)
        top_level_entries.extend(root_manifest["top_level_entries"])
        loose_root_files.extend(root_manifest["loose_root_files"])
        archives.extend(root_manifest["archives"])
        directories.extend(root_manifest["directories"])
        root_summaries.append(
            {
                "root_id": root_manifest["root_id"],
                "path": root_manifest["path"],
                "purpose": root_manifest["purpose"],
                "summary": summary,
            }
        )

    manifest: dict[str, Any] = {
        "version": 2,
        "roots": [{"root_id": root["root_id"], "path": root["path"], "purpose": root["purpose"]} for root in roots],
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            **{key: aggregate_summary.get(key, 0) for key in [
                "directory_count",
                "file_count",
                "text_count",
                "image_count",
                "video_count",
                "audio_count",
                "document_count",
                "archive_count",
                "binary_count",
            ]},
            "truncated": any(item["summary"].get("truncated") for item in root_summaries),
        },
        "root_summaries": root_summaries,
        "top_level_entries": sorted(top_level_entries, key=lambda item: (item["root_id"], item["path"])),
        "loose_root_files": sorted(loose_root_files, key=lambda item: (item["root_id"], item["path"])),
        "archives": sorted(archives, key=lambda item: (item["root_id"], item["path"])),
        "directories": sorted(directories, key=lambda item: (item["root_id"], item["depth"], item["relative_path"])),
    }
    if len(roots) == 1:
        manifest["root"] = roots[0]["path"]
    return manifest



def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scan target directories and generate a project-oriented manifest.")
    parser.add_argument(
        "--root",
        action="append",
        required=True,
        help="Absolute root directory, repeatable. Format: /path or /path::purpose",
    )
    parser.add_argument("--output", required=True, help="Output JSON file path.")
    parser.add_argument("--config", help="Optional JSON config file.")
    return parser.parse_args()



def main() -> int:
    args = parse_args()
    output = Path(args.output).expanduser().resolve()
    config_path = Path(args.config).expanduser().resolve() if args.config else None

    roots = build_root_records(args.root)
    config = load_config(config_path)
    manifest = build_manifest(roots, config)

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"Manifest written to {output}")
    print(json.dumps(manifest["summary"], ensure_ascii=False, indent=2))
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
