# openspec CLI 命令详解

按用途分组。参数以 `openspec <cmd> --help` 为准——**本文只列高频项**，版本迭代会加 flag。通用的每条命令都吃的选项见文末[通用选项](#通用选项)。

## 命令总览

| 命令 | 干什么 | 什么时候用 |
|---|---|---|
| `openspec init` | 初始化，生成 `openspec/` 与工具技能 | 项目第一次接入 |
| `openspec update` | 刷新工具生成的技能文件 | 升级 CLI 后 / 找不到工作流入口 |
| `openspec install` | 装独立二进制（免 Node） | 机器没 Node，或要脱离 npm |
| `openspec version` | 版本与是否有新版 | 排查"我这是什么版本" |
| `openspec new change` | 只建变更目录 | 自己手写文档，不要 AI 一步生成 |
| `openspec status` | 看 artifact 完成度 + 下一步命令 | **每一步动手前** |
| `openspec instructions` | 取某 artifact 的官方写作指引 | **写任何文档前** |
| `openspec templates` | 取模板文件绝对路径 | 想直接抄模板 |
| `openspec schemas` | 列可用 workflow schema | 换 schema / 看有哪些 |
| `openspec validate` | 校验变更与规范 | 写完 / 改完必跑 |
| `openspec show` | 显示变更或规范内容 | 看解析结果 / 查主规范 |
| `openspec list` | 列变更、规范 | 看有哪些 |
| `openspec view` | 交互式面板 | 人在终端前浏览 |
| `openspec archive` | 归档变更、合并 Delta | 实现完、tasks 全勾 |
| `openspec context` | 打印 OpenSpec root 与工作上下文 | 确认自己在对的目录 |
| `openspec doctor` | 检查 root 关系健康 | 目录结构可疑时 |
| `openspec store` | 跨仓库 store 的注册与管理 | 多仓库统一规范 |
| `openspec workset` | 本地工作视图（跨目录） | 一次要开多个相关目录 |
| `openspec config` | 全局配置 | 改 profile / 看配置 |
| `openspec completion` | shell 补全（手动开启） | 想要命令补全 |
| `openspec feedback` | 给上游提反馈 | 遇到 bug |

## init 初始化项目

```bash
openspec init --tools claude --scope project
```

会做三件事：建 `openspec/`（`config.yaml` + `changes/` + `specs/`）、按选中的工具生成工作流技能、可选写入项目上下文。

| 参数 | 取值 | 说明 |
|---|---|---|
| `--tools` | `none` / `all` / `claude,cursor,...` | 装哪些工具的技能；完整标识符表看 `openspec init --help` |
| `--scope` | `project` / `global` | 装到项目 `.agents/skills/` 还是 `~/.agents/skills/` |
| `--language` | 语言名 | artifact 默认写作语言 |
| `--profile` | `core` / `custom` | 工作流命令集取舍 |
| `--force` | — | 自动清理旧版遗留文件，不逐个问 |

**默认是交互式的**，会问装哪些工具、装到哪里；脚本里用 `--tools` + `--scope` 直接给值，并设 `OPEN_SPEC_INTERACTIVE=0`。

> 装完提示的入口名以 **init 实际输出**为准（`openspec-propose` 这类技能名），别去找 `.claude/commands/opsx/`——没有斜杠命令。

## update 刷新工具生成文件

```bash
openspec update --dry-run   # 只看会改什么
openspec update --force     # 真的写
```

| 参数 | 说明 |
|---|---|
| `--dry-run` | 只打印变更计划，不动磁盘；配 `--json` 出机器可读清单 |
| `--force` | 即使"已是最新"也强制刷新 |

**升级必走 dry-run**：**`--force` 会覆盖你改过的技能文件**（2.3.0 实测：本地改动丢失，dry-run 只列会动的文件、不标注哪些被你改过）——改过的文件先备份或提交，再看清单决定。Windows 未开符号链接权限时，clone 下来 `.claude/skills/` 可能不可用，CI 上用 `--scope project` + 真身目录规避。

## install 与 version

```bash
openspec install            # 装独立二进制，免 Node
openspec version --check    # 看版本、查是否有新版
```

- **先探再装**：`which openspec` + `openspec version` 探到 2.x 就直接用，本节命令是给缺失或需要升级时**由用户自己执行**的，不是技能代跑的步骤
- npm 安装：`npm install -g @fission-ai/openspec@2`（钉在 2.x，**不写 `@latest`**），**Node ≥ 22.20.0**
- 独立二进制（`openspec install`）无 Node 要求，适合受限环境

## new change 只建变更目录

```bash
openspec new change add-user-auth --description "用户名密码登录"
```

- **只创建 `openspec/changes/<name>/.openspec.yaml`，不生成任何文档**——文档由工作流技能一步生成，或自己按 `openspec instructions` 写
- `--goal <text>` 存目标元数据；`--schema <name>` 换 schema（默认 `spec-driven`）
- 命名 **kebab-case**：`add-user-auth` ✓ / `addUserAuth` ✗ / `feature1` ✗

## status 看进度

```bash
openspec status --change add-user-auth
openspec status --all        # 所有活跃变更
```

输出长这样：

```text
Change: fmt-test
Schema: spec-driven
Progress: 2/4 artifacts complete

[x] proposal
[x] specs
[ ] design
[-] tasks (blocked by: design)

Next: openspec instructions design --change "fmt-test" --json
```

- `[x]` 已完成 / `[ ]` 未做 / `[-]` 被依赖阻塞
- **`Next:` 那行直接照抄**——这是工具给的下一步，不要自己推
- 没有任何变更时优雅退出（提示无变更），不再报致命错误

## instructions 取官方写作指引

```bash
openspec instructions design --change add-user-auth
openspec instructions apply  --change add-user-auth
openspec instructions archive --change add-user-auth
```

- `<artifact>` ∈ `proposal` / `specs` / `design` / `tasks`，另外 `apply` / `archive` 是操作指引
- 输出含：要写到哪个文件、依赖哪些已有文件（会要求重读磁盘）、写什么章节、什么时候该跳过
- **这是写文档的唯一口径**——不要照记忆或旧手册写格式

## templates 与 schemas

```bash
openspec templates            # 各 artifact 模板的绝对路径
openspec templates --json
openspec schemas              # 可用 workflow schema
```

默认 schema 是 `spec-driven`（`proposal → specs → design → tasks`）。想直接抄模板就 `cat` 这些路径。

## validate 校验变更与规范

```bash
openspec validate add-user-auth          # 校验单个变更
openspec validate --all                  # 变更 + 规范全量
openspec validate --specs --strict       # 主规范 + 严格模式
openspec validate --archived             # 稽核 archive/ 里已归档变更的 tasks 完成度（CI / pre-commit 用）
openspec validate --json --report findings
```

| 参数 | 说明 |
|---|---|
| `--all` / `--changes` / `--specs` | 校验范围 |
| `--archived` | 稽核 archive/ 里**已归档**变更的 tasks 完成度（官方定位 pre-commit lint），**不是归档前门禁** |
| `--strict` | 严格模式，多报 best-practice 级问题 |
| `--type change\|spec` | 名字歧义时指定类型 |
| `--report full\|findings` | 配 `--json` 控制报告详略 |
| `--concurrency <n>` | 并发度，默认 6（或 `OPENSPEC_CONCURRENCY`） |

**结果怎么读**：

| 标记 | 含义 | 怎么办 |
|---|---|---|
| `✓ / is valid` | 通过 | 继续 |
| `✗ [ERROR]` | 必须修 | 不许进 apply |
| `⚠ [WARNING]` | 建议修 | 逐条判断，确认可留才继续 |
| `ℹ [INFO]` | 提示 | 读一下，通常是 archive 阶段的限制 |

**高频报错处置**（症状 → 动作）：

| 报错关键词 | 原因 | 动作 |
|---|---|---|
| `Change must have at least one delta. No deltas found` | `specs/` 下没有有效的 delta | 先 `openspec show <name> --json --deltas-only` 看解析到什么；确认结构在 `specs/<capability>/spec.md` |
| `Delta spec found at specs/spec.md` | 规范文件放在了 `specs/` 根目录 | 挪进能力目录 `specs/<capability>/spec.md` |
| `No delta sections found` | 缺 delta 段落头 | 跑 `openspec instructions specs --change <name>` 取正确段落头 |
| `Delta sections ... were found, but no requirement entries parsed` | 需求条目没被识别 | 同上取指引——**条目标题写法以指引为准**，自定义编号式标题会被解析器忽略 |
| `must include at least one scenario` | 需求缺场景块 | 同上取指引 |
| `target spec does not exist; only ADDED requirements are allowed for new specs` | 在**还不存在的能力**上写了修改类 delta | 新能力只能声明新增；要改已有规范才写修改类，写法取 `instructions specs` |
| `missing a WHEN/GIVEN step and a THEN step` | 场景步骤没被识别 | 取 `openspec instructions specs` 指引——**步骤写法以指引为准**，旧手册那套已被忽略 |

> 上表只给「症状 → 动作」。**具体格式一律以 `openspec instructions` 输出为准**，本技能不复述语法。

## show 查看变更或规范

```bash
openspec show add-user-auth                     # 人读
openspec show add-user-auth --json --deltas-only   # 只看解析出的 delta
openspec show add-user-auth --diff                 # 逐需求 diff
openspec spec show <spec-id>                      # 看主规范
```

| 参数 | 说明 |
|---|---|
| `--json` | 机器可读 |
| `--deltas-only` | 只出 delta（仅 change），**排查解析问题的首选** |
| `--diff` | delta 逐需求对照 |
| `--requirements` / `--no-scenarios` / `-r <id>` | JSON 下裁剪内容 |
| `--type change\|spec` | 名字歧义时指定 |

> `openspec change show <name> --json --deltas-only` 是等价写法；`openspec change list` 已废弃，用 `openspec list`。

## list 与 view

```bash
openspec list                # 活跃变更（默认）
openspec list --specs        # 主规范
openspec list --all          # 活跃 + 归档
openspec list --archived     # 只看归档
openspec list --sort name    # 按名字排（默认 recent）
openspec view                # 交互式面板
```

## archive 归档

```bash
openspec archive add-user-auth
openspec archive add-user-auth -y --json
```

| 参数 | 说明 |
|---|---|
| `-y, --yes` | 跳过确认 |
| `--skip-specs` | 跳过主规范合并（基建 / 工具 / 纯文档变更用） |
| `--no-validate` | 跳过校验（**不推荐**，需确认） |

归档会把变更里的 Delta 合并进 `openspec/specs/`，并把变更目录移进 `openspec/changes/archive/`。**归档前 `openspec validate <name>` 无 ERROR、tasks 全勾**（archive 默认也校验，`--no-validate` 不推荐）。

## context 与 doctor

```bash
openspec context           # 打印 OpenSpec root 与工作上下文
openspec context --json    # agent brief，供工具消费
openspec doctor            # 检查 root 关系健康
```

- `context` 是**确认自己在对的目录**的最快方式；没解析出 root = 项目没 init
- `doctor` 查 root 与 references 关系；目录被挪过、符号链接断了先跑它

## store 与 workset

```bash
openspec store list                    # 已注册的 store
openspec store register <path>         # 注册一个本地 store
openspec store setup <id>              # 新建并注册
openspec workset create <name>         # 组一个本地工作视图
openspec workset open <name>
```

- **store**：独立的 OpenSpec 仓库，跨多个代码仓统一管理规范（微服务场景），命令加 `--store <id>` 即可以它为 root
- **workset**：纯本地的工作视图，一次打开多个相关目录，不动文件

## config 全局配置

```bash
openspec config list
openspec config get <key>
openspec config set <key> <value>
openspec config profile core        # 工作流 profile
openspec config path
```

`profile` 决定可用工作流入口的集合；交互式 `openspec config profile` 会出选择器。

## 通用选项

| 选项 | 适用 | 说明 |
|---|---|---|
| `--json` | 多数查询类命令 | 机器可读；**是各命令自己的选项，不是全局选项** |
| `--store <id>` | 多数命令 | 以指定 store 为 OpenSpec root |
| `--no-interactive` | validate / show 等 | 禁交互提示 |
| `--no-color` | 全局 | 禁彩色输出 |
| `-V, --version` / `-h, --help` | 全局 | 版本 / 帮助 |

```bash
openspec --help            # 总览
openspec <cmd> --help      # 单条命令
```
