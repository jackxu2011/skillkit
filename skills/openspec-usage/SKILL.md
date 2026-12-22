---
name: openspec-usage
description: OpenSpec（规范驱动开发工具）的命令用法与使用场景：init/update 初始化与升级、new change 建变更、status/instructions 查进度与取官方写作指引、validate 校验、show/list 查看、archive 归档，以及各类场景该跑哪条命令、哪个工作流入口。Use when 要在项目里用 OpenSpec、问 openspec 某条命令怎么用或参数什么意思、不知道当前变更下一步该跑什么、validate 报错不知道怎么处置、想把 OpenSpec 引入存量/新建项目或接进 CI、升级 OpenSpec、OpenSpec 相关目录结构或生命周期不清楚；即使用户不提 OpenSpec，只说「规范写完了下一步做什么」「这套变更文件怎么归档」也算。不讲 proposal/spec 文档的写作语法与模板细则（用 openspec templates / openspec instructions 让工具自己给），不代跑 propose/apply/archive 的实现工作（那归 OpenSpec 自带的工作流技能），不写代码也不评审需求内容本身；不支持 1.x（检测到 1.x 建议先升级 2.x）。
compatibility: Requires the openspec CLI (2.x); npm 安装路径需 Node >= 22.20.0，独立二进制无 Node 要求
metadata:
  version: "1.0.0"
allowed-tools: Bash(openspec *) Bash(which openspec*) Bash(node --version*) AskUserQuestion
---

# OpenSpec 命令与使用场景

OpenSpec 是规范驱动开发（SDD）工具：先写 `proposal` / `specs` / `design` / `tasks` 四类 artifact，验证通过后按 `tasks` 实现，最后把 Delta 合并回主规范归档。**本技能管「命令怎么用、什么场景跑哪条」**；文档「怎么写」由 OpenSpec 自己给，不在本技能展开。

**口径以当前 CLI 实测为准（2.x）**：工作流入口是 `openspec init` 生成的那套技能；旧手册写的文档格式会被解析器**静默忽略**。一律以工具输出为准，不要照记忆或旧文档写。

SKILL.md 只放**硬约束 + Quick Start + 自检清单 + 索引**，细则按主题拆在 `references/` 下。**只读当前任务需要的那一个文件。**

## 硬约束（最容易被静默违反，先记住再动手）

- **只支持 2.x，先探已装的 CLI**：`which openspec` + `openspec version` 探到 2.x 就**直接用** —— 本技能是使用说明，不负责装 / 升级 CLI，别为「顺手升级」跑 `npm install -g`；探不到才把安装命令交给用户执行，显示 1.x 才建议升 2.x（`npm install -g @fission-ai/openspec@2`，范围写 `@2` 不写 `@latest`）。**不提供 1.x 的用法指导**
- **先确认 OpenSpec root 再跑命令**：`openspec context` 能打出 root 才算就位；`openspec/` 不存在就 `openspec init`，**不许手建目录**（`mkdir openspec` ✗）——root 解析错会在错误的目录下读写变更
- **没有 `/opsx:*` 斜杠命令**：工作流入口 = `openspec init` 生成的技能（propose / apply / archive 等）或自然语言；找不到入口先 `openspec update` 刷新，**不要去找 `.claude/commands/opsx/`**（`/opsx:propose` ✗）
- **不许凭记忆写 artifact 骨架**：动笔前跑 `openspec instructions <artifact> --change <name>` 取官方指引，模板路径用 `openspec templates`；照旧手册手搓的骨架会被解析器**静默忽略**，validate 才炸出来
- **每一步先看进度再动手**：`openspec status --change <name>` 读缺哪个 artifact、下一步跑什么，**它给的 `Next:` 命令直接照抄**，不要凭猜推进
- **写完 / 改完必 `openspec validate <name>`**：有 ERROR 不许进 apply；只清 warning 不算过，warning 逐条看过、确认可留才继续
- **不改需求的变更**（纯重构 / 工具 / 文档）必须在 `openspec/changes/<name>/.openspec.yaml` 设 `skip_specs: true`（豁免 validate 的 delta 要求），归档时加 `--skip-specs`（跳过主规范合并），**不许为过校验虚构 delta**
- **解析类报错不靠肉眼猜**：`no deltas found` / `no requirement entries parsed` 一律先 `openspec show <name> --json --deltas-only` 看解析器读到了什么，再改文件
- **升级先 dry-run 再 force**：`openspec update --dry-run` → 看 add/delete 清单 → `openspec update --force`；**`--force` 会覆盖你改过的技能文件**（2.3.0 实测本地改动丢失，dry-run 不标注哪些被你改过），改过的文件先备份或提交
- **脚本 / CI 里设 `OPEN_SPEC_INTERACTIVE=0`**，否则 scope 询问等交互提示会卡住流水线
- **归档门禁是 `openspec validate <name>` 无 ERROR + tasks 全勾**（`openspec archive` 默认也校验）；`validate --archived` 稽核的是 archive/ 里**已归档**的变更，给 CI / pre-commit 用，不是归档前门禁

## Quick Start：跑通一个变更的 7 步

1. **确认 root** → `openspec context`；没 root 就 `openspec init`（工具与 scope 取值见 [workflow.md](references/workflow.md#init-装哪些工具与装到哪里)）
2. **建变更** → 一步生成全套文档用工作流技能的 propose 入口；**只要空目录**用 `openspec new change <name>`（kebab-case：`add-user-auth` ✓ / `addUserAuth` ✗ / `feature1` ✗）
3. **看进度** → `openspec status --change <name>`，记住它输出的 `Next:` 行
4. **写当前缺的那个 artifact** → `openspec instructions <artifact> --change <name>`（`<artifact>` ∈ `proposal` / `specs` / `design` / `tasks`），按依赖顺序逐个补：`proposal` → `specs` → `design` → `tasks`
5. **校验** → `openspec validate <name>`；报错按 [commands.md](references/commands.md#validate-校验变更与规范) 的处置走
6. **实现** → apply 入口按 `tasks.md` 勾；发现规划有问题**直接改对应文档再继续**，无阶段锁定
7. **归档** → `openspec validate <name>` 无 ERROR、tasks 全勾后 `openspec archive <name>`（`skip_specs` 变更加 `--skip-specs`），Delta 合并进 `openspec/specs/`，变更目录移入 `openspec/changes/archive/`

## 产出前自检清单

- [ ] `openspec context` 能解析出 OpenSpec root，不是在错误目录下跑命令
- [ ] 变更名是 kebab-case，目录落在 `openspec/changes/<name>/`（不是 `openspec/specs/`）
- [ ] 本次写的每个 artifact 都先 `openspec instructions` 取过指引，**没有照旧版手册格式手写骨架**
- [ ] `openspec status --change <name>` 显示的进度与磁盘上的文件一致，`Next:` 命令已跟到下一步
- [ ] `openspec validate <name>` 无 ERROR；warning 逐条看过并确认可留
- [ ] 不改需求的变更已设 `skip_specs: true`，没有为过校验虚构 delta
- [ ] 归档前 `openspec validate <name>` 无 ERROR、tasks 全勾（`--archived` 是归档目录稽核，不是这道门禁）
- [ ] 用的是已装的 openspec（`which openspec` / `openspec version` 探到 2.x 就直接跑），没代用户装或升级；确需安装 / 升级只把命令交给用户（写 `@2`，不写 `@latest`）
- [ ] 升级走的是 `openspec update --dry-run` → 确认 → `--force`，改过的技能文件已先备份或提交（`--force` 会覆盖）

## 索引

| 需要 | 加载文件 |
|------|----------|
| 每条 CLI 命令的用途、常用参数、输出怎么读、报错怎么处置（含 validate 的错误码级排查） | [references/commands.md](references/commands.md) |
| 具体场景怎么做：新功能从 0 到归档 / 继续做到一半的变更 / 纯重构不改需求 / 存量项目引入 / 多变更并行 / CI 集成 / AI 不遵循规范 / validate 报错排查 / 升级刷新 | [references/scenarios.md](references/scenarios.md) |
| 调用方式（技能，不是斜杠命令）、四类 artifact 与依赖顺序、init 的 tools 与 scope、config.yaml 三段配置、全局与项目技能取舍 | [references/workflow.md](references/workflow.md) |

## 与其它 skill 的边界

| 这个 skill | 留给别的 skill |
|---|---|
| openspec 命令怎么用、什么场景跑哪条命令 | proposal / specs 文档**内容**怎么写好（需求措辞、场景质量）→ 需求与规范写作类 skill |
| OpenSpec 工作流的阶段划分、artifact 依赖、目录结构 | propose / apply / archive 的**实际执行**（写文档、改代码）→ OpenSpec 自带的工作流技能（`openspec init` 生成那套） |
