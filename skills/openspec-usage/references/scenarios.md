# 使用场景 → 该跑什么

按「你现在的处境」查，不按命令查。每条给**判断条件 → 动作 → 卡住怎么办**。命令细节见 [commands.md](commands.md)。

## 新功能从 0 到归档

**判断**：项目已 `openspec init`，要做一个有需求变更的功能。

1. **不确定方案就先探索**：用工作流技能的 explore 入口把问题、约束、代码现状想清楚，别一上来就提案
2. **一步生成全套规划**：用 propose 入口给一句描述（`"实现用户登录"`），它会推 kebab-case 变更名并生成 proposal / specs / design / tasks
3. **`openspec status --change <name>`**，照 `Next:` 补齐没生成的 artifact
4. **`openspec validate <name>`** 必须无 ERROR
5. **apply 入口**按 `tasks.md` 逐条实现，`- [x]` 勾进度
6. **`openspec validate <name>` 无 ERROR、tasks 全勾** → **`openspec archive <name>`**

**卡住**：validate 报解析类错误 → [validate 报错排查](#validate-报错排查)；apply 报 `Missing artifacts` → 回第 3 步看 status。

## 继续一个做到一半的变更

**判断**：`openspec list` 里有活跃变更，但不记得进展。

```bash
openspec list                     # 有哪些
openspec status --change <name>   # 进展 + Next
```

然后照 `Next:` 走。要接着补下一个文档用 continue 入口，要一口气补齐所有规划文档用 ff 入口。

## 只要空目录，文档自己写

**判断**：不想让 AI 一步生成，或要按自己的结构写。

```bash
openspec new change add-user-auth
openspec instructions proposal --change add-user-auth
```

`new change` **只建 `.openspec.yaml`**。每个 artifact 都先 `openspec instructions <artifact> --change <name>`，写完 `openspec validate <name>`。

## 不改需求的纯重构与文档变更

**判断**：代码结构变了、依赖升了、文档改了，但**外部可观察行为没变**，主规范一个字都不用改。

1. 照常建变更、写 proposal（说清为什么）
2. 在 `openspec/changes/<name>/.openspec.yaml` 加一行：

   ```yaml
   skip_specs: true
   ```

3. **不写 specs/**，直接 design / tasks → 实现 → 归档时加 `--skip-specs`

**为什么必须加**：不加的话 `openspec validate` 直接 `✗ Change must have at least one delta`。**不许为过校验虚构一个需求**——那会污染主规范。判断口径：影响下游数据结构或业务规则 = 需求变更，必须进 spec；只是换算法不改结果 = 纯重构，`skip_specs`。

## 要改已有主规范

**判断**：`openspec/specs/` 里已有能力，这次要改它的需求。

- 变更里 `specs/<capability>/spec.md` 用 **MODIFIED / REMOVED / RENAMED** 段落
- **新能力只用 ADDED**——在还没存在的能力上写 MODIFIED 会报 `target spec does not exist`
- 具体段落写法跑 `openspec instructions specs --change <name>` 取

归档时 Delta 会合并进 `openspec/specs/`，所以**改需求先改 spec 再改代码**，顺序反了就对不上。

## 多个变更并行

**判断**：`openspec list` 里同时有几个活跃变更。

- 每个变更一个独立目录，**互不干扰**，可以并行
- 但**降低合并冲突**：变更之间尽量别有业务/代码依赖；能小步快跑（做完归档一个再开下一个）就别摊大饼
- 每个变更的 status / validate 都带 `--change <name>`，别跑串
- 归档顺序注意依赖：被别的变更引用的能力先归档

## 存量项目（Brownfield）引入

**判断**：项目已有历史代码，想开始用 OpenSpec。

1. 项目根 `openspec init`（工具按你用的选，scope 见 [workflow.md](workflow.md#init-装哪些工具与装到哪里)）
2. **从一个小的、相对独立的功能开始第一个变更**，不要一次性给所有旧代码补规范
3. `config.yaml` 的 `context:` 只写**agent 从代码里读不出来的约束**（多平台、语言要求、兼容性红线），别把项目介绍塞进去
4. 后续逐步覆盖核心功能，规范随变更归档自然累积进 `openspec/specs/`

## 全新项目（Greenfield）

**判断**：从零开始。

- 从第一天就 `openspec init`，规范体系随变更自然长出来
- `context:` 里先把技术栈、测试要求、兼容性承诺写死，后续每个 artifact 都会吃到
- 第一个变更可以是领域模型 / 核心实体，比直接上业务功能更稳

## 接进 CI / 脚本

**判断**：要在流水线里跑 OpenSpec。

```bash
export OPEN_SPEC_INTERACTIVE=0
openspec validate --all --json --report findings
openspec validate --archived
```

- **必须设 `OPEN_SPEC_INTERACTIVE=0`**，否则 `update` 的 scope 提问等交互会卡死流水线
- `--json` 给机器判定，`--report findings` 只留问题清单
- `openspec validate --archived` 稽核归档目录里已归档变更的 tasks 完成度（pre-commit lint）；归档门禁是 `openspec validate <name>` 无 ERROR + tasks 全勾
- 并发调 `--concurrency <n>` 或 `OPENSPEC_CONCURRENCY`

## AI 不遵循规范怎么办

**判断**：文档写好了，但 AI 实现时跑偏。

1. `openspec update` 刷新技能文件，然后**重启 IDE** 让入口生效
2. 在 `openspec/config.yaml` 的 `rules:` 里加**具体的强制约束**（不是"尽量保持一致"这种）
3. 用 apply 入口从 `tasks.md` 逐条做，**别丢一句宽泛的"帮我写代码"**
4. 实现前把当前对话上下文清空，保证指令注入干净
5. 还是跑偏 → 用 verify 入口对照规范核对实现

`config.yaml` 的三段配置怎么写见 [workflow.md](workflow.md#configyaml-三段配置)。

## validate 报错排查

**判断**：`openspec validate <name>` 有 `✗ [ERROR]`。

**统一套路**（不要肉眼猜解析器怎么读）：

```bash
openspec status --change <name>                    # 进度对不对
openspec show <name> --json --deltas-only          # 解析器实际读到了什么
openspec instructions specs --change <name>        # 官方格式指引
```

1. 先看 `--deltas-only` 的 JSON：**解析器读到的**和**你以为写了的**差在哪，就是问题所在
2. 按 [commands.md 的报错处置表](commands.md#validate-校验变更与规范) 定位类别
3. 改完重跑 `openspec validate <name>`，**WARNING 也要逐条过**
4. 改的是文档结构 → 取 `instructions`；改的是内容 → 回 proposal 对齐

**常见根因排序**（按命中频率）：文件放错目录 → 段落头不对 → 需求条目标题不合规 → 缺场景块 → 场景步骤没被识别。

## 升级 OpenSpec

**判断**：`openspec version --check` 提示有新版，或工作流入口找不到了。**版本还是 1.x 的必须先升 2.x**——本技能不支持 1.x 用法，先 `npm install -g @fission-ai/openspec@2`（钉在 2.x，不用 `@latest`）再走下面的刷新。

```bash
openspec update --dry-run     # 先看会改哪些文件
openspec update --force       # 确认后应用
```

**`--force` 会覆盖你改过的技能文件**（2.x 实测）——先备份或提交，再看 dry-run 清单确认。npm 安装要求 Node ≥ 22.20.0，不满足改用 `openspec install` 装独立二进制。

**两个坑**：

- **Windows**：没开符号链接权限时 `.claude/skills/` 可能不可用 → CI 用 `--scope project` + 真身目录
- **非交互环境**：`OPEN_SPEC_INTERACTIVE=0` 时 `update` **不会问 scope**，技能就地刷新留在项目内；要切全局得在交互模式下选，或 `openspec init --scope global`

## 跨仓库统一规范（多服务 / 微服务）

**判断**：规范要跨多个代码仓统一管。

```bash
openspec store setup <id>          # 建一个规范仓库
openspec store register <path>     # 或注册已有的
openspec list --store <id>         # 以它为 root 操作
```

配合工作流技能的 sync 入口，把各仓变更里的 Delta 同步到统一主规范。`workset` 则是纯本地的多目录工作视图，一次打开一组相关仓库。

## 关掉遥测

```bash
export OPENSPEC_TELEMETRY=0
# 或
export DO_NOT_TRACK=1
```

写进 `~/.zshrc` 永久生效。
