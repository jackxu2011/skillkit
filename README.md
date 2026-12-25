# skillkit

自己用的 **Agent Skills** 仓库：产出给编码智能体用的 skill（Markdown 指令包），不是可运行代码。

- 规范基线：[Agent Skills 规范](https://agentskills.io/specification)
- 编写约定的权威：[AGENTS.md](AGENTS.md)；Claude Code 专属补充：[CLAUDE.md](CLAUDE.md)

## 现有 skill

| skill | 管什么 | 明确不管 |
|---|---|---|
| [database-design-standards](skills/database-design-standards/SKILL.md) | 库 / 表 / 字段 / 索引 / 约束命名、跨库保留字与撞名排查、SQL 脚本格式、统一字段、字符集、数仓分层、变更脚本版本号 | 业务字段的类型选择（VARCHAR / BIGINT 等）、数据建模（范式 / 分库分表） |
| [flyway-migrations](skills/flyway-migrations/SKILL.md) | Flyway 数据库版本管理的使用说明：接入依赖（含 Spring Boot 4 的 starter 与方言模块拆分、属性改名）、`{vendor}` 切目录、`V__` / `R__` 语义与版本号取号、已有非空库的 baseline 与历史表隔离、迁移 / 开发 / 测试数据的目录摆放与可重入写法、按「症状 → 原因 → 修复」排查 | 表与字段命名与 SQL 格式（`database-design-standards`）、业务字段的类型选择、MyBatis mapper 的方言目录、发布流程与脚本指纹清单 |
| [ui-feature-spec](skills/ui-feature-spec/SKILL.md) | 从 UI 效果图 / 截图 / 原型提取页面功能结构，产出可交付开发的功能规格 Markdown（多张图合并成一份） | API 契约、表结构、代码，视觉 / 配色 / 组件选型评审 |
| [subagent-dispatch](skills/subagent-dispatch/SKILL.md) | 子代理的派发与巡查：派前 git 与并行形态、`model` 传法、brief 写成自包含、卡住的四形态定性、交付后复核 | 编码 / 测试规范本身（留给子代理自带的规范类 skill）、Workflow 编排脚本的编写 |
| [git-commit](skills/git-commit/SKILL.md) | 按 Conventional Commits 建 commit（同一请求含推送意图时追加 `git push`），从「要提交什么」的意图 + diff 组织 message | 单独的 push 不触发；参数是意图说明，不原样当 message 用 |
| [openspec-usage](skills/openspec-usage/SKILL.md) | OpenSpec 2.x 的命令用法与场景选型（init / update、new change、status / instructions、validate、show / list、archive） | proposal / spec 文档的写作语法与模板（由 `openspec instructions` 给）、代跑实现工作；不支持 1.x |
| [java-runtime-pitfalls](skills/java-runtime-pitfalls/SKILL.md) | Java / Spring / JVM / MySQL / MyBatis-Plus 的运行时行为陷阱（注解不生效、事务不回滚、注入 null、并发与集合误用、OOM / GC、索引失效与锁、序列化精度与时区、自动配置装配），按「症状 → 原因 → 修复」组织 | 代码该怎么写的规约（编码规范类 skill）、框架 API 签名事实、前端 / 移动端 |
| [java-style](skills/java-style/SKILL.md) | Java 风格约定（Google Java Style 口径）：取名与 POJO 后缀、注释该不该写、长文本用文本块、日志级别与禁记内容、异常与 try-with-resources、集合、`Optional` 与 null 注解、`record` / Lombok 取舍、测试数据基准 | 代码排版（交给项目的格式化插件）、类归属哪个包与模块拆分、运行时行为排查 |
| [java-layering](skills/java-layering/SKILL.md) | Java 分层与包结构：入口 / 编排 / 出站三种角色、出站按失败模型分 `dal`（存储）与 `remote`（非存储）、框架 SPI 的归包判据、什么时候才该加领域层（信号计数）、每加一种对象要指得出边界差异、横向按业务域拆模块与契约独立发布、用 enforcer / ArchUnit 把分层卡住、搬包的重构流程 | 类名与注释写法、HTTP 接口契约、表与字段设计 |
| [rest-api-standards](skills/rest-api-standards/SKILL.md) | REST API 契约：成功响应不做统一包体、错误体走 RFC 7807 + 稳定 `code`、校验失败回 `errors` 数组、跟踪走 `X-Request-Id` 头、分页只 `total` + `items`、更新一律 `PUT`（无 `PATCH`）、单一值变更走子资源 `PUT`、协议管辖端点照协议 | 包结构与代码写法、表与字段命名、「契约定了但返回不对」的运行时排查 |
| [osv-scanner](skills/osv-scanner/SKILL.md) | 用 osv-scanner 做依赖漏洞（SCA）扫描的完整链路：安装与 v1/v2 命令差异、按项目栈识别可扫的锁文件、monorepo 递归、Maven 传递解析与私有仓、Go 调用分析、容器镜像扫描、`osv-scanner.toml` 误报忽略、`fix` 修复边界、退出码与 JSON 结构、分级报告与 CI 门禁（附 `scripts/osv-triage.py`） | 源码级 SAST 与代码审计、操作系统 / 基础镜像的补丁排期、密钥与凭证泄露检测、CVE 的业务处置优先级 |

## 目录结构

```text
skills/<skill-name>/SKILL.md          # 入口，必有：硬约束 + Quick Start + 产出前自检 + 索引表
skills/<skill-name>/references/*.md   # 按主题拆的细则，按需加载
skills/<skill-name>/scripts/*         # 巡查 / 取证脚本，只在被调用时执行
skills/<skill-name>/assets/*          # 静态资源：模板 / 图片 / 数据文件
.agents/skills/<name>/                # 本项目自用技能：不进上面的表、不进 skills.sh.json、不随安装分发
AGENTS.md                             # 编写约定（跨文件才能看出来的那部分）
CLAUDE.md                             # 仅 Claude Code 独有的 frontmatter 字段（提交流程见 AGENTS.md）
skills.sh.json                        # skills.sh 的分组清单，新增 / 改名 skill 时同步
```

skill 名 = 目录名，全小写连字符，并与 frontmatter 的 `name` 一致。

## 两级结构与渐进式披露

`SKILL.md` 常驻上下文，`references/` 只在命中当前主题时被读——所以 SKILL.md 只放**索引**（硬约束 + Quick Start + 自检清单 + 「哪条细则在哪个文件的哪个锚点」），细则一律拆出去，不回填。这也是每个 skill 里写「只读当前任务需要的那一个文件」的原因。

自检清单是硬约束的可勾选版本，**改硬约束时两边同步**。

## 安装到智能体

```bash
# 本仓库 11 个产品技能一次装齐（用户级）
# --exclude 别省：CLI 也会扫 .agents/skills/，只写 -s '*' 会把本项目自用技能
# （skill-authoring）一并装到全局；新增自用技能时同步追加到 --exclude
pnx skills@latest add jackxu2011/skillkit -g -s '*' --exclude skill-authoring -a claude-code universal

# 只装其中一个
pnx skills@latest add jackxu2011/skillkit -g -s git-commit -a claude-code
```

手动放也行——按 Agent Skills 的目录约定拷过去，仓库本身不参与运行时：

```bash
cp -R skills/git-commit ~/.claude/skills/                    # 个人级，对所有项目生效
cp -R skills/ui-feature-spec <your-project>/.claude/skills/   # 项目级，可随仓库提交给协作者
```

- 触发靠 frontmatter 的 `description`（同时承担「是什么 / Use when… / 负面边界」三段），智能体自行判断要不要加载
- 也可以直接点名调用：`/git-commit 提交这次的索引改名`——支持参数的 skill 在 frontmatter 里写了 `argument-hint`
- 需要跑命令的 skill（`git-commit`、`openspec-usage`）已在 `allowed-tools` 里列白名单，否则执行时会反复弹权限确认

## 新增 / 修改一个 skill

1. 建目录 `skills/<name>`，写 `SKILL.md`，frontmatter 至少含 `name` / `description` / `metadata.version`
2. `description` 三段齐全才算写完——它决定 skill 会不会在该触发的时候触发
3. 细则拆进 `references/`，按主题一文件；SKILL.md 里给「文件 + 锚点」
4. 与其它 skill 有**真实**职责重叠或易混淆边界时，在 SKILL.md 末尾补「与其它 skill 的边界」两列表；没有重叠不写
5. `metadata.version` 随内容改动按 SemVer bump（`fix` → patch、`feat` → minor、破坏性变更 → major），不改内容不 bump；2026-12-25 之前的 `1.0.0` 不追溯补
6. 提交流程见下节，提交前按 [AGENTS.md 的校验点](AGENTS.md#修改-skill-时的校验点)逐条过

## 没有构建 / 测试

本仓库没有 build / lint / test 工具链，也没有 CI 校验脚本——skill 的正确性靠 SKILL.md 自带的「产出前自检」清单加人工评审，**不要给这个仓库发明构建命令**。IDE 配置（`.idea/`、`.vscode/`、`.DS_Store`）已被 gitignore。

## 提交

遵循 Conventional Commits，**不加任何形式的 AI 署名 trailer**（`Co-Authored-By` / `Generated with ...` / session 链接都不写），也不改动 message 里已有的 trailer。

日常提交直接用仓库自己的 `git-commit` skill：`/git-commit <这次要提交什么>`。
