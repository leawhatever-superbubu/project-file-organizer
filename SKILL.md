---
name: project-file-organizer
description: This skill should be used when organizing messy local files by work project instead of file type, especially when the assistant must scan one or more local roots, read representative files, inspect media context, generate a review report first, and only move files after user confirmation.
---

## Overview

将本地混乱目录按**项目 / 主题 / 归档目的**归类，而不是按扩展名归类。优先识别项目根、版本关系、部署产物、素材文件和零散脚本，先生成可审阅报告，再在用户确认后执行移动或归档。

Skill 支持：

- 单根扫描
- 多根扫描与联合审阅
- 在**用户明确声明过的根目录集合内**进行跨根移动
- 利用根目录用途提示做归类，例如：
  - `Documents` / `文稿` → `personal`
  - `Desktop` / `桌面` → `work`
  - `Downloads` / `下载` → `temporary`

## When To Use

在以下场景触发本 Skill：

- 目录里混有多个工作项目、多个版本、交付产物和临时脚本
- 家庭 / 私人资料、工作资料、下载临时文件混在多个根目录中，需要统一整理
- 仅靠文件名或扩展名无法判断归属，需要读取内容辅助判断
- 需要先生成整理报告，再决定是否真正移动文件
- 需要把截图、设计图、视频、文档等素材归到对应项目
- 需要把压缩包单独列出来做“保留 / 删除 / 解压后再看”的决策

## Quick Workflow

### 1. 确认整理边界

先确认以下信息：

- 目标根目录（一个或多个）
- 每个根目录的用途（如 `personal` / `work` / `temporary`）
- 当前目标是“仅出报告”还是“确认后执行”
- 是否允许处理压缩包和删除候选

默认约束如下：

- 仅在用户声明的根目录集合内操作
- 未确认前只生成报告，不移动文件
- 对低置信度文件放入“待确认”
- 对压缩包不直接删除

### 2. 扫描并采样目录

单根示例：

```bash
python3 scripts/scan_and_sample.py \
  --root /path/to/target \
  --output ./output/scan_manifest.json
```

多根示例：

```bash
python3 scripts/scan_and_sample.py \
  --root ~/Documents::personal \
  --root ~/Desktop::work \
  --root ~/Downloads::temporary \
  --output ./output/scan_manifest.json
```

执行目标：

- 扫描目录树
- 忽略常见构建产物和缓存目录
- 读取优先级高的文本文件（如 `README.md`、`package.json`、`pyproject.toml`、`Dockerfile`）
- 为每个目录生成项目线索：技术栈、关键词、代表性文件、简短摘录
- 列出图片、视频、压缩包、文档等媒体/二进制候选
- 为每个条目标注所属 `root_id`、根目录路径和用途

### 3. 补充内容判断

当以下文件对归类至关重要时，补充深度判断：

- 对 `pdf` 文件：加载 `pdf` Skill 提取文本或结构信息
- 对 `docx` 文件：加载 `docx` Skill 提取标题、目录和正文摘要
- 对 `pptx` 文件：加载 `pptx` Skill 提取封面标题、目录和页内主题
- 对图片文件：优先查看文件名、相邻目录和同目录 README；仍不明确时直接读取代表性图片
- 对视频文件：优先依据文件名、相邻目录和导出脚本判断；必要时先抽关键帧再判断

仅在**关键归类决策需要**时做上述补充，避免对所有媒体逐个深读。

### 4. 调用云端模型生成分组方案（可选）

当目录规模较大、需要批量生成结构化归类结果时，执行：

```bash
python3 scripts/classify_with_openai_compatible.py \
  --manifest ./output/scan_manifest.json \
  --output ./output/classification_plan.json
```

默认通过环境变量读取模型配置：

- `PROJECT_FILE_ORGANIZER_API_BASE`
- `PROJECT_FILE_ORGANIZER_API_KEY`
- `PROJECT_FILE_ORGANIZER_TEXT_MODEL`
- `PROJECT_FILE_ORGANIZER_TEXT_TEMPERATURE`（可选）

模型选择原则：

- 若公司内部有统一网关或腾讯内部分配 quota，优先接入**同一套 OpenAI-compatible 网关**，便于权限、审计和成本管理
- 若同一网关提供文本模型与视觉模型，优先选择企业内最稳定、长上下文能力足够的组合
- 若网关支持第三方模型路由，文本优先选择**长上下文中文能力强**的模型，视觉优先选择**中文多模态稳定**的模型
- 所有输出必须要求为**严格 JSON**，禁止只返回自然语言段落

若不配置额外云端模型，也可直接读取 `scan_manifest.json` 后由 Claude 自行整理并手工产出计划 JSON。

### 5. 生成审阅报告

执行：

```bash
python3 scripts/render_report.py \
  --manifest ./output/scan_manifest.json \
  --plan ./output/classification_plan.json \
  --output ./output/organize_report.md
```

报告中应明确呈现：

- 已声明的根目录及其用途
- 识别出的项目列表
- 每个项目拟接收的文件/目录
- 建议目标路径及目标根目录
- 低置信度条目
- 压缩包审阅清单
- 保持不动的条目
- 所有跨根移动条目

### 6. 审阅并修改计划

在执行任何移动前，先审阅 `classification_plan.json` 与 `organize_report.md`。

审阅重点：

- 是否把同一项目的源码、素材、部署目录归到一起
- 是否把家庭 / 私人文件、工作文件、临时下载件送到正确根目录
- 是否把不同版本识别为同一项目下的不同子目录
- 是否把公共脚本误归为某个项目
- 是否有需要手动重命名的目标目录
- 文件量很小的主题是否已经平铺在项目根目录，而没有过度拆子目录

必要时直接编辑 `classification_plan.json`，再重新生成报告。

### 7. 执行移动或软删除

优先直接使用计划中声明的根目录：

```bash
python3 scripts/apply_plan.py --plan ./output/classification_plan.json
```

如需显式覆盖允许操作的根目录，可重复传入：

```bash
python3 scripts/apply_plan.py \
  --root ~/Documents::personal \
  --root ~/Desktop::work \
  --root ~/Downloads::temporary \
  --plan ./output/classification_plan.json
```

确认无误后再执行：

```bash
python3 scripts/apply_plan.py --plan ./output/classification_plan.json --execute
```

执行规则：

- 默认先做 dry-run
- 默认创建备份目录
- `delete` 动作默认实现为**移入备份区的 deleted 区域**，不是永久删除
- 仅处理计划文件中明确列出的动作
- 仅允许在**已声明根目录集合内**移动，禁止越界

## Classification Rules

执行归类时遵循以下规则：

1. 优先按**项目目标 / 业务主题 / 生活主题 / 交付上下文**归类，而不是按扩展名归类
2. 优先识别**项目根目录**，再吸附部署目录、素材目录、导出目录和零散脚本
3. 将明显属于同一项目的多个版本组织为同一项目下的不同子目录，而不是拆成完全无关项目
4. 对截图、设计稿、视频、海报等素材，优先依据相邻目录和命名上下文判断归属
5. 家庭 / 私人资料优先进入 `personal` 根目录；工作资料优先进入 `work` 根目录；下载和待分拣文件优先进入 `temporary` 根目录
6. 对压缩包单独列清单，不直接归入“可删除”，除非已有充分上下文
7. 任何低置信度判断都进入 `uncertain_items`
8. 当一个条目可能属于多个项目时，优先保持原位并标记人工复核
9. 当一个主题最终文件量较少（经验阈值：`<= 5`）时，优先直接平铺在项目根目录，不再拆 `规划 / 总览 / 配置 / 素材` 等子目录
10. 仅允许在用户声明过的根目录集合内做跨根移动

## Recommended Plan Shape

`classification_plan.json` 建议使用如下结构：

```json
{
  "roots": [
    {
      "root_id": "documents",
      "path": "/Users/name/Documents",
      "purpose": "personal"
    },
    {
      "root_id": "desktop",
      "path": "/Users/name/Desktop",
      "purpose": "work"
    }
  ],
  "projects": [
    {
      "project_name": "MoneyBu",
      "summary": "个人财务管理工具",
      "target_root": "desktop",
      "target_dir": "MoneyBu",
      "items": [
        {
          "source_root": "desktop",
          "source": "deploy-moneybu",
          "action": "move",
          "target_root": "desktop",
          "target": "MoneyBu/deploy",
          "confidence": "high",
          "reason": "部署目录，和源码项目强相关"
        }
      ]
    }
  ],
  "standalone_items": [],
  "uncertain_items": [],
  "archive_review": [],
  "notes": []
}
```

## Resources

### `scripts/scan_and_sample.py`

扫描一个或多个根目录、过滤常见噪音目录、抽样文本文件、识别媒体与压缩包，并生成 `scan_manifest.json`。

### `scripts/classify_with_openai_compatible.py`

将扫描结果压缩成适合长上下文模型处理的提示词，请求 OpenAI-compatible 接口，并输出结构化 `classification_plan.json`。

### `scripts/render_report.py`

将扫描结果与分类计划渲染成可审阅 Markdown 报告，并突出展示跨根移动。

### `scripts/apply_plan.py`

根据已审阅计划做 dry-run 或实际执行。支持多根路径边界校验、备份、软删除和跨根移动。

### `references/classification_strategy.md`

提供 JSON 结构、提示词建议、模型选择原则和多媒体归类补充策略。

### `config.example.json`

提供忽略模式、采样深度、文本扩展名和模型环境变量的样例配置。

## Output Expectations

最终结果应满足以下约束：

- 优先形成按项目或主题组织的目录结构
- 报告先行、执行后置
- 低置信度项与压缩包单独列出
- 不跨出用户声明的根目录集合操作
- 删除动作为可回滚的软删除
- 小量文件主题避免过度拆分子目录
