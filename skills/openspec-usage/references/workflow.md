# 工作流、artifact 与调用方式

OpenSpec 的阶段模型、四类 artifact 的依赖、以及 **2.x 的调用方式**（命令退场、技能登场）。命令参数见 [commands.md](commands.md)，场景怎么走见 [scenarios.md](scenarios.md)。

## 生命周期

```text
探索 → 提案 → 写规范 → 校验 → 实现 → 归档
        └───────────── 无阶段锁定，随时可改 ─────────────┘
```

核心理念是**流动而非僵化**：文档随时可改，没有阶段门槛；实现中发现设计错了就直接改对应 artifact 再继续。但**改需求要先改 spec 再改代码**——归档时 Delta 才合得进主规范。

## 四类 artifact 与依赖顺序

| 顺序 | artifact | 文件 | 必需性 | 管什么 |
|---|---|---|---|---|
| 1 | `proposal` | `proposal.md` | **必需** | 为什么做、改什么、影响什么 |
| 2 | `specs` | `specs/<capability>/spec.md` | **必需**（除非 `skip_specs: true`） | 需求与验收场景 |
| 3 | `design` | `design.md` | 条件必需 | 怎么实现、技术决策与取舍 |
| 4 | `tasks` | `tasks.md` | 条件必需 | 可执行的实现清单 |

- **`design` 什么时候要写**（工具给的判断口径）：跨模块改动 / 新架构模式 / 新外部依赖或重大数据模型变更 / 有安全性能迁移复杂度 / 需求有歧义要先定技术决策。都不沾就可以跳过
- **`tasks` 是 apply 的输入**——缺它 apply 会直接拒绝（`Missing artifacts: tasks`）
- **`skip_specs: true`** 写在 `openspec/changes/<name>/.openspec.yaml`，用于不改需求的变更，见 [scenarios.md](scenarios.md#不改需求的纯重构与文档变更)

**写每个 artifact 前跑一次**：

```bash
openspec instructions <artifact> --change <name>
```

输出会告诉你：写到哪个文件、要先重读哪些依赖文件（**会明确要求从磁盘重读，即使你之前看过**）、写哪些章节、什么时候该跳过。**这是格式的唯一口径。**

## 2.x 调用方式：技能，不是斜杠命令

| 版本 | 入口 | 说明 |
|---|---|---|
| 1.x | `/opsx:propose` 等斜杠命令 | 装在 `.claude/commands/opsx/` |
| **2.x** | **`openspec init` 生成的技能**，或自然语言 | 斜杠命令文件已移除 |

v2.0 是 BREAKING 版本：**命令与技能本是一对多的重复暴露，2.0 砍掉命令、保留技能**。调用方式从 `/opsx:propose` 变成技能 `openspec-propose`（有的工具里是 `$openspec-propose`），或者直接说「给支付实现提个变更」。

- **装到哪**：`.agents/skills/`（工具共用一份），不读该目录的工具在 `.claude/skills/` 得到**相对符号链接**
- **技能集合**：`openspec init` 会一次装全套（propose / explore / apply / archive / verify / sync / continue / ff / new / bulk-archive / onboard / update 等），**具体名字以 init 实际输出为准**——跨版本改过名，别写死
- **找不到入口** → `openspec update` 刷新，然后重启 IDE

> 本文与本技能**不代跑**这些工作流技能的活（写文档、改代码）。本技能只负责让你知道**该调哪个、什么顺序、命令怎么用**。

## init 装哪些工具与装到哪里

```bash
openspec init --tools claude --scope project
```

**`--tools`**：`none` / `all` / 逗号分隔的工具标识符（`claude`、`cursor`、`github-copilot`、`cline`、`gemini`、`codex`、`junie`、`lingma`、`qoder`……60+ 个）。完整表看 `openspec init --help`——**别写死，工具列表在长**。

**`--scope`**：

| 取值 | 装到 | 适合 |
|---|---|---|
| `project`（默认） | 项目 `.agents/skills/`（+ `.claude/skills/` 链接） | 团队仓库，技能随仓库走，clone 即得 |
| `global` | `~/.agents/skills/` | 个人机器多项目共用 |

**取舍**：公开/团队仓库建议 `project`，避免大家 CLI 版本不一致导致技能漂移；个人机器上多个项目都用 OpenSpec 才考虑 `global`。**切换前先统一团队 CLI 版本。**

其它参数：`--language <语言>`（artifact 写作语言）、`--profile core|custom`、`--force`（自动清理旧版遗留）。

## config.yaml 三段配置

```yaml
schema: spec-driven

context: |
  Tech stack: TypeScript, React, Node.js
  We maintain backwards compatibility for all public APIs

rules:
  proposal:
    - Include rollback plan for risky changes
  tasks:
    - Break tasks into max 2-hour chunks

operations:
  apply:
    guidance:
      - Keep test summaries concise
  archive:
    guidance:
      - Summarize the archive outcome before finishing
```

| 段 | 作用 | 写什么 |
|---|---|---|
| `context:` | 注入**每一次** AI 规划请求 | agent **读代码读不出来的**约束（多平台、语言、兼容性红线）；别塞项目介绍 |
| `rules:` | 按 artifact 加自定义规则 | `proposal` / `specs` / `design` / `tasks` 各自的硬要求 |
| `operations:` | apply / archive 的操作建议 | `apply.guidance` / `archive.guidance` |

> v1.0 起 `openspec/AGENTS.md` 与 `openspec/project.md` 已移除，项目上下文统一进 `context:`。AI 不听话时优先往 `rules:` 加**可判定**的约束，见 [scenarios.md](scenarios.md#ai-不遵循规范怎么办)。

## 目录结构

```text
your-project/
├── openspec/
│   ├── config.yaml               # 上面三段配置
│   ├── changes/                  # 活跃变更，一个变更一个目录
│   │   ├── <change-name>/
│   │   │   ├── .openspec.yaml    # 元数据（schema、created、skip_specs）
│   │   │   ├── proposal.md
│   │   │   ├── design.md
│   │   │   ├── tasks.md
│   │   │   └── specs/<capability>/spec.md
│   │   └── archive/              # 归档后的变更
│   └── specs/                    # 主规范（归档时合并进来）
└── .agents/skills/               # 工作流技能真身
    └── .claude/skills/           # 符号链接（不读 .agents 的工具用）
```

**注意**：`specs/` 下必须是**能力目录**再放 `spec.md`，直接放 `specs/spec.md` 会被忽略并报错。能力目录名 kebab-case，体现能力领域。

## 命令与技能怎么配合

| 你想干的事 | 命令侧 | 技能侧 |
|---|---|---|
| 建变更 + 生成全套文档 | `openspec new change`（只有目录） | propose 入口（一步到位） |
| 补齐当前缺的文档 | `openspec status` → `openspec instructions <artifact>` | continue 入口 |
| 一口气补齐所有规划文档 | — | ff 入口 |
| 改已有规划 | 改文件 + `openspec validate` | update 入口 |
| 对照规范核对实现 | `openspec validate` | verify 入口 |
| 同步 Delta 到主规范（不归档） | — | sync 入口 |
| 归档 | `openspec archive` | archive 入口 |
| 想不清问题 | — | explore 入口 |

**规律**：**看状态、取指引、校验**用命令；**写文档、改代码**用技能。命令是确定性的事实来源，技能负责执行。
