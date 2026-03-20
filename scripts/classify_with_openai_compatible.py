#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_MODEL_ENV = "PROJECT_FILE_ORGANIZER_TEXT_MODEL"
DEFAULT_API_BASE_ENV = "PROJECT_FILE_ORGANIZER_API_BASE"
DEFAULT_API_KEY_ENV = "PROJECT_FILE_ORGANIZER_API_KEY"
DEFAULT_TEMPERATURE = 0.1

SYSTEM_PROMPT = """你是一个本地文件整理规划助手。\n优先按项目归属、业务主题、生活主题做归类，不按文件类型归类。\n扫描结果可能包含多个已声明根目录，每个根目录都带有 root_id、path 和 purpose。你只能在这些已声明根目录之间规划移动，禁止生成任何未声明根目录。\n个人/家庭文件优先放到 purpose=personal 的根目录；工作文件优先放到 purpose=work 的根目录；临时、下载、待分拣文件优先放到 purpose=temporary 的根目录。\n先识别项目根，再吸附部署目录、素材目录、导出目录、文档和零散脚本。\n当一个项目或主题最终只有少量强相关文件（例如 5 个及以下）时，优先直接平铺到项目根目录，不要再拆出“规划 / 总览 / 配置建议 / 素材”等子文件夹。\n低置信度条目必须进入 uncertain_items。\n压缩包必须进入 archive_review，不得直接归为可删除。\n输出必须是严格 JSON，对象顶层字段只能包含：roots, projects, standalone_items, uncertain_items, archive_review, notes。\n若存在多个根目录，则每个条目都应显式包含 source_root；所有 move 条目都应显式包含 target_root；每个 project 也应提供 target_root。\n所有 source 与 target 都必须是各自根目录内的相对路径，禁止越出任何已声明根目录。\n若无法确定，请保守处理，倾向 keep 或 uncertain，而不是强行 move。"""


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
    parser = argparse.ArgumentParser(description="Classify a project file manifest using an OpenAI-compatible API.")
    parser.add_argument("--manifest", required=True, help="Input manifest JSON path.")
    parser.add_argument("--output", required=True, help="Output classification plan JSON path.")
    parser.add_argument("--model", help="Override the text model name.")
    parser.add_argument("--api-base", help="Override API base URL.")
    parser.add_argument("--api-key", help="Override API key.")
    parser.add_argument("--temperature", type=float, default=DEFAULT_TEMPERATURE, help="Sampling temperature.")
    return parser.parse_args()



def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)



def slugify(value: str) -> str:
    normalized = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", value.strip().lower(), flags=re.UNICODE)
    normalized = normalized.strip("-_")
    return normalized or "root"



def infer_root_purpose(path_text: str) -> str:
    return ROOT_PURPOSE_HINTS.get(Path(path_text).name.strip().lower(), "general")



def normalize_manifest_roots(manifest: dict[str, Any]) -> list[dict[str, str]]:
    roots = manifest.get("roots")
    if isinstance(roots, list) and roots:
        normalized: list[dict[str, str]] = []
        for index, root in enumerate(roots, start=1):
            if not isinstance(root, dict):
                continue
            path_text = str(root.get("path") or "").strip()
            if not path_text:
                continue
            root_id = str(root.get("root_id") or slugify(Path(path_text).name) or f"root-{index}")
            normalized.append(
                {
                    "root_id": root_id,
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



def compact_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    roots = normalize_manifest_roots(manifest)
    directory_briefs = []
    for directory in manifest.get("directories", []):
        sampled_files = []
        for sample in directory.get("sampled_files", [])[:4]:
            sampled_files.append(
                {
                    "root_id": sample.get("root_id") or directory.get("root_id"),
                    "path": sample.get("path"),
                    "title": sample.get("title"),
                    "technologies": sample.get("technologies", []),
                    "keywords": sample.get("keywords", [])[:8],
                    "excerpt": sample.get("excerpt", "")[:700],
                }
            )
        directory_briefs.append(
            {
                "root_id": directory.get("root_id") or (roots[0]["root_id"] if len(roots) == 1 else None),
                "root_purpose": directory.get("root_purpose"),
                "relative_path": directory.get("relative_path"),
                "depth": directory.get("depth"),
                "subdirectories": directory.get("subdirectories", [])[:15],
                "file_count": directory.get("file_count", 0),
                "signals": directory.get("signals", {}),
                "priority_files": directory.get("priority_files", [])[:8],
                "sampled_files": sampled_files,
                "media_counts": directory.get("media_counts", {}),
                "media_items": [
                    {
                        "root_id": item.get("root_id") or directory.get("root_id"),
                        "path": item.get("path"),
                        "name": item.get("name"),
                        "kind": item.get("kind"),
                        "size": item.get("size"),
                    }
                    for item in directory.get("media_items", [])[:8]
                ],
            }
        )
    return {
        "roots": roots,
        "root_summaries": manifest.get("root_summaries", []),
        "summary": manifest.get("summary", {}),
        "top_level_entries": manifest.get("top_level_entries", []),
        "loose_root_files": manifest.get("loose_root_files", []),
        "archives": manifest.get("archives", []),
        "directories": directory_briefs,
    }



def build_root_preferences(roots: list[dict[str, str]]) -> dict[str, list[str]]:
    preferences = {"personal": [], "work": [], "temporary": [], "general": []}
    for root in roots:
        purpose = root.get("purpose", "general")
        preferences.setdefault(purpose, []).append(root["root_id"])
    return preferences



def build_user_prompt(manifest: dict[str, Any]) -> str:
    compact = compact_manifest(manifest)
    roots = compact["roots"]
    preferences = build_root_preferences(roots)
    schema_hint = {
        "roots": roots,
        "projects": [
            {
                "project_name": "家庭财务",
                "summary": "家庭资产与现金流资料",
                "target_root": "documents",
                "target_dir": "家庭财务",
                "items": [
                    {
                        "source_root": "downloads",
                        "source": "家庭账单/2025预算.xlsx",
                        "action": "move",
                        "target_root": "documents",
                        "target": "家庭财务/2025预算.xlsx",
                        "confidence": "high",
                        "reason": "家庭私人财务文件应归到 personal 根目录；该主题文件较少，直接平铺在项目根目录即可。",
                    }
                ],
            }
        ],
        "standalone_items": [
            {
                "source_root": "desktop",
                "source": "proxy-server.py",
                "action": "keep",
                "target_root": None,
                "target": None,
                "confidence": "medium",
                "reason": "通用工具脚本，暂时保持原位。",
            }
        ],
        "uncertain_items": [
            {
                "source_root": "downloads",
                "source": "unknown.png",
                "possible_projects": ["项目A", "项目B"],
                "reason": "上下文不足",
                "next_step": "查看图片内容",
            }
        ],
        "archive_review": [
            {
                "source_root": "downloads",
                "source": "old.zip",
                "suggested_action": "inspect",
                "reason": "压缩包需要确认是否保留",
            }
        ],
        "notes": ["任何额外判断"]
    }
    return (
        "请根据下面的目录扫描结果，生成一份项目归类计划。\n"
        "重要要求：\n"
        "1. 视频、图片、文档素材要尽量归到项目，而不是单独按素材类型分组。\n"
        "2. 同一项目的多个版本可以用同一个 target_dir，下挂不同子目录。\n"
        "3. 对明显属于工具脚本或公共脚本的文件，可以放到 standalone_items。\n"
        "4. 家庭 / 私人文件优先归到 personal 根目录；工作文件优先归到 work 根目录；临时待处理文件优先归到 temporary 根目录。\n"
        f"5. 当前根目录用途提示：personal={preferences.get('personal', [])}，work={preferences.get('work', [])}，temporary={preferences.get('temporary', [])}，general={preferences.get('general', [])}。\n"
        "6. 若某个项目或主题最终文件量很少（例如 5 个及以下），直接平铺在项目根目录，不再额外拆子文件夹。\n"
        "7. 若存在多个根目录，每个条目都要带 source_root；move 条目要带 target_root。\n"
        "8. 若证据不足，放 uncertain_items。\n"
        "9. 所有输出都必须是 JSON。\n\n"
        f"期望 JSON 结构示例：\n{json.dumps(schema_hint, ensure_ascii=False, indent=2)}\n\n"
        f"扫描结果：\n{json.dumps(compact, ensure_ascii=False, indent=2)}"
    )



def normalize_api_base(api_base: str) -> str:
    cleaned = api_base.rstrip("/")
    if cleaned.endswith("/chat/completions"):
        return cleaned
    return f"{cleaned}/chat/completions"



def extract_text_content(message_content: Any) -> str:
    if isinstance(message_content, str):
        return message_content
    if isinstance(message_content, list):
        parts = []
        for item in message_content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
        return "\n".join(parts)
    return ""



def extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))



def request_chat_completion(api_base: str, api_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        normalize_api_base(api_base),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))



def create_payload(model: str, user_prompt: str, temperature: float, include_response_format: bool) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    if include_response_format:
        payload["response_format"] = {"type": "json_object"}
    return payload



def main() -> int:
    args = parse_args()
    manifest_path = Path(args.manifest).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()

    manifest = load_json(manifest_path)
    api_base = args.api_base or os.getenv(DEFAULT_API_BASE_ENV)
    api_key = args.api_key or os.getenv(DEFAULT_API_KEY_ENV)
    model = args.model or os.getenv(DEFAULT_MODEL_ENV)

    if not api_base:
        raise SystemExit(f"Missing API base. Set --api-base or env {DEFAULT_API_BASE_ENV}.")
    if not api_key:
        raise SystemExit(f"Missing API key. Set --api-key or env {DEFAULT_API_KEY_ENV}.")
    if not model:
        raise SystemExit(f"Missing model. Set --model or env {DEFAULT_MODEL_ENV}.")

    user_prompt = build_user_prompt(manifest)

    response_data: dict[str, Any] | None = None
    last_error: Exception | None = None
    for include_response_format in (True, False):
        payload = create_payload(model, user_prompt, args.temperature, include_response_format)
        try:
            response_data = request_chat_completion(api_base, api_key, payload)
            break
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="ignore")
            last_error = RuntimeError(f"HTTP {error.code}: {body}")
            if include_response_format:
                continue
            raise SystemExit(str(last_error))
        except Exception as error:  # noqa: BLE001
            last_error = error
            if include_response_format:
                continue
            raise SystemExit(str(last_error))

    if response_data is None:
        raise SystemExit(str(last_error) if last_error else "Unknown API error")

    try:
        content = extract_text_content(response_data["choices"][0]["message"]["content"])
    except Exception as error:  # noqa: BLE001
        raise SystemExit(f"Unexpected API response shape: {error}") from error

    plan = extract_json_object(content)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"Classification plan written to {output_path}")
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
