# 📂 Project File Organizer — CodeBuddy Skill

> Organize messy local files **by project**, not by file type.

A CodeBuddy Skill that scans your local directories (Downloads, Desktop, Documents…), identifies project relationships, and reorganizes scattered files into meaningful project folders — with a human-review step before anything moves.

## ✨ Features

- **Project-aware classification** — Groups files by project/topic, not just extension
- **Multi-root scanning** — Scan multiple directories and cross-reference them
- **AI-powered analysis** — Reads file content, inspects images, understands context
- **Safe workflow** — Generates a review report first; files only move after your confirmation
- **Configurable** — Customize scan depth, AI provider, classification strategy

## 🚀 Quick Start

### Install as a CodeBuddy Skill

**Option A: Clone into your project**

```bash
# In your project root
mkdir -p .codebuddy/skills
cd .codebuddy/skills
git clone https://github.com/leawhatever-superbubu/project-file-organizer.git
```

**Option B: Install as a user-level Skill (available in all projects)**

```bash
mkdir -p ~/.codebuddy/skills
cd ~/.codebuddy/skills
git clone https://github.com/leawhatever-superbubu/project-file-organizer.git
```

**Option C: Import via CodeBuddy IDE**

Go to **Settings → Skills → Import Skill** and paste the GitHub URL.

### Configure (Optional)

```bash
cd project-file-organizer
cp config.example.json config.json
# Edit config.json with your preferred AI provider settings
```

### Use It

Open CodeBuddy and say something like:

- *"帮我整理一下 ~/Downloads 目录"*
- *"扫描 ~/Desktop 和 ~/Documents，按项目归类"*
- *"Organize my Downloads folder by project"*

The Skill will:
1. **Scan** — Walk through your directories and sample file contents
2. **Classify** — Use AI to identify projects and group related files
3. **Report** — Generate a review report for you to check
4. **Execute** — Move files only after you approve the plan

## 📁 Structure

```
project-file-organizer/
├── SKILL.md                 # Skill definition (required by CodeBuddy)
├── config.example.json      # Configuration template
├── scripts/
│   ├── scan_and_sample.py               # Directory scanner
│   ├── classify_with_openai_compatible.py # AI classification
│   ├── render_report.py                 # Report generator
│   └── apply_plan.py                    # File mover (with confirmation)
├── references/
│   └── classification_strategy.md       # Classification rules & heuristics
├── assets/                  # (reserved for future use)
└── output/                  # (gitignored, runtime scan results)
```

## ⚙️ Configuration

Copy `config.example.json` to `config.json` and customize:

| Field | Description |
|-------|-------------|
| `ai_provider` | AI provider for classification (OpenAI-compatible API) |
| `scan_depth` | How deep to scan directories |
| `file_sample_limit` | Max files to sample per directory |
| `excluded_patterns` | Glob patterns to skip |

## 🔒 Privacy

- All processing happens **locally** — your files never leave your machine
- AI classification sends only **file names and sampled text** to your configured AI provider
- Scan results are stored in `output/` which is gitignored
- No telemetry or tracking

## 📄 License

[MIT](LICENSE) — use it however you like.
