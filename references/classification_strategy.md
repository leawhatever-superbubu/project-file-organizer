## 模型与分类策略

### 目标

将混乱目录按**项目 / 主题 / 归档意图**组织，而不是按**文件类型**组织。模型需要回答的核心问题不是“这是什么文件”，而是“这个条目属于哪个项目或主题、应该去哪个已声明根目录、应该落到哪里、置信度如何”。

## 根目录用途策略

当用户提供多个根目录时，先把根目录当作**顶层归档边界**，再在根内做项目组织：

- `purpose=personal`：家庭 / 私人文件优先进入这里，通常对应 `Documents`
- `purpose=work`：工作项目、交付物、研发资料优先进入这里，通常对应 `Desktop`
- `purpose=temporary`：下载、待分拣、临时缓存优先进入这里，通常对应 `Downloads`
- `purpose=general`：用途不明或用户未指定时的保守兜底

### 关键约束

- **只能在用户明确声明过的根目录集合内移动**
- 不得生成未声明的新根目录
- `source` 和 `target` 必须始终是**各自根目录内的相对路径**
- 若多个根目录都可能合理，优先保守处理，进入 `uncertain_items`

## 推荐模型策略

### 1. 若优先考虑接入便利和公司资源

优先使用腾讯内部可访问的统一模型网关，原因：

- 权限与 quota 更容易管理
- 接口审计和成本归因更清晰
- 长期维护成本更低

### 2. 若优先考虑效果

采用“文本长上下文 + 多模态补充”的组合：

- **文本模型**：选择长上下文、中文和代码理解稳定的模型
- **视觉模型**：选择图片理解稳定、JSON 输出稳定的模型

### 3. 工程实现建议

脚本层不要把模型商写死，统一走 OpenAI-compatible 协议，并使用环境变量注入：

- `PROJECT_FILE_ORGANIZER_API_BASE`
- `PROJECT_FILE_ORGANIZER_API_KEY`
- `PROJECT_FILE_ORGANIZER_TEXT_MODEL`
- `PROJECT_FILE_ORGANIZER_VISION_MODEL`（未来扩展）

这样可在不改脚本的前提下切换公司内部模型、腾讯模型网关或其他国内模型网关。

## 建议提示词结构

### System Prompt 核心要求

- 仅按“项目 / 主题归属”做分组，不按文件类型分组
- 先识别项目根，再吸附相关素材、部署产物、文档和脚本
- 利用 `roots[].purpose` 作为根目录归类约束
- 家庭 / 私人资料优先放到 `personal` 根目录
- 工作资料优先放到 `work` 根目录
- 下载与待分拣文件优先放到 `temporary` 根目录
- 低置信度项进入 `uncertain_items`
- 压缩包进入 `archive_review`
- 输出必须是严格 JSON
- 目标路径必须是相对路径，不得越出任一已声明根目录
- 对于小量主题（经验阈值：`<= 5` 个强相关文件），优先直接平铺到主题根目录，不再拆子目录

### User Prompt 应包含

- 已声明根目录列表（`root_id`、绝对路径、`purpose`）
- 每个根目录的顶层目录结构
- 每个目录的技术栈提示
- 代表性文件与摘要
- 各根目录下散落文件列表
- 压缩包列表
- 特别说明：视频和图文素材需要归到项目，而不是素材类型目录
- 特别说明：当主题文件量很少时，不要拆出 `规划`、`总览`、`配置建议` 等子目录

## 计划 JSON 约定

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
    },
    {
      "root_id": "downloads",
      "path": "/Users/name/Downloads",
      "purpose": "temporary"
    }
  ],
  "projects": [
    {
      "project_name": "家庭财务",
      "summary": "家庭资产与现金流资料",
      "target_root": "documents",
      "target_dir": "家庭财务",
      "items": [
        {
          "source_root": "downloads",
          "source": "预算草稿/家庭现金流.csv",
          "action": "move",
          "target_root": "documents",
          "target": "家庭财务/家庭现金流.csv",
          "confidence": "high",
          "reason": "私人财务资料应归入 Documents；文件量少，直接平铺即可"
        }
      ]
    }
  ],
  "standalone_items": [
    {
      "source_root": "desktop",
      "source": "proxy-server.py",
      "action": "keep",
      "target": null,
      "confidence": "medium",
      "reason": "通用工具脚本，暂不归入特定项目"
    }
  ],
  "uncertain_items": [
    {
      "source_root": "downloads",
      "source": "some-file.png",
      "possible_projects": ["项目A", "项目B"],
      "reason": "文件名与目录上下文不足",
      "next_step": "查看图片内容或同目录说明文件"
    }
  ],
  "archive_review": [
    {
      "source_root": "downloads",
      "source": "old-build.zip",
      "suggested_action": "inspect",
      "reason": "可能是部署包，也可能可删除"
    }
  ],
  "notes": []
}
```

## 小项目 / 小主题平铺策略

以下场景优先平铺，不再拆二级子目录：

- 同一主题最终只有少量强相关文件（经验阈值：`<= 5`）
- 文件名本身已经足够表达含义，无需再依赖“规划 / 总览 / 配置建议”等目录标签
- 继续拆分只会增加检索成本，而不会提升理解效率

### 平铺示例

推荐：

- `家庭财务/家庭资产总览.csv`
- `家庭财务/12年现金流模拟.csv`
- `家庭财务/资产配置建议.csv`

不推荐：

- `家庭财务/总览/家庭资产总览.csv`
- `家庭财务/规划/12年现金流模拟.csv`
- `家庭财务/配置建议/资产配置建议.csv`

## 图像 / 视频 / 文档补充策略

### 图像

判断顺序：

1. 文件名
2. 父目录与兄弟文件名
3. 同目录 README / 文档 / 导出脚本
4. 仍不清楚时，再读取代表性图片内容

### 视频

判断顺序：

1. 文件名与导出命名规律
2. 所在目录与相邻图文
3. 同目录项目脚本、文案、README
4. 仍不清楚时，抽关键帧后再做视觉判断

### 文档

对 PDF / DOCX / PPTX，只在归类有明显分歧时深度提取正文或页标题，避免全量深读。

## 风险控制

- 不直接永久删除文件
- 所有 `delete` 均先进入备份区 `deleted/`
- 计划文件中未出现的文件不处理
- 若目标路径已存在冲突项，暂停执行并人工确认
- 若计划出现未声明根目录、缺失 `source_root` / `target_root` 或越界路径，直接视为非法计划
