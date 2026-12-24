---
name: flyway-migrations
description: Flyway 数据库版本管理的使用说明：接入依赖与方言模块拆分、按数据库切目录（db/migration/{vendor}）、V__ 与 R__ 脚本语义、变更脚本版本号取号、已有库的 baseline 与历史表隔离、迁移脚本 / 开发数据 / 测试 seed 的摆放与可重入写法。Use when 接入或排查 Flyway（迁移脚本没执行、Unsupported Database、Found more than one migration with version、启动即 validate 失败）、给数据库变更写脚本并定版本号、决定多方言项目的 SQL 目录怎么摆、给已有非空结构的历史库首次接 Flyway、多个服务共用一个库、准备开发或测试用的库数据。即使用户没提「Flyway」，只问「这个 SQL 文件该放哪个目录」「为什么我加的建表脚本没跑」「库里已经有表了还要不要写 V1」「本地那份假数据能放进迁移目录吗」，也算。不用于表与字段的命名和 SQL 写法格式（数据库设计规范类技能）、业务字段的类型选择与数据建模、MyBatis mapper XML 的方言目录（项目目录结构类技能）、发布流程与脚本指纹清单。
metadata:
  version: "1.0.0"
---

# Flyway 数据库迁移

**作用范围**：管 Flyway 怎么接、脚本放哪、叫什么、版本号取哪一位，以及迁移数据 / 开发数据 / 测试数据各自落在哪个目录；**不管**表与字段怎么命名、SQL 大小写与缩进（数据库设计规范类技能）、MyBatis mapper 的方言目录（项目目录结构类技能）、发版与脚本指纹（发布流程类技能）。

## 硬约束

- **一个运行环境只喂一个方言目录**：`locations` 是**递归**扫描的，指到 `db/migration` 会把 `mysql/`、`postgresql/`、`h2/` 等全部子目录收进**同一份**迁移列表，而同一处变更各方言本该同号 → 直接 `Found more than one migration with version 2.3.1`。写 `classpath:db/migration/{vendor}` ✓，指到父目录 `classpath:db/migration` ✗
- **`{vendor}` 由 Spring Boot 替换，取值 = JDBC 驱动枚举名的小写**：`mysql` / `mariadb` / `postgresql` / `oracle` / `sqlserver` / `db2` / `h2` / `derby` / `sqlite`，目录名必须**逐字对上**。两个必踩的偏差：连 **MariaDB** 展开成 `mariadb`（不是 `mysql`），**H2 开了 `MODE=MySQL` 仍是 `h2`**（不会变成 `mysql`）。取值来自 `DatabaseMetaData.getURL()`，驱动认不出时（国产库、代理网关、非标 URL）**原样保留 `{vendor}` 不替换** → 换 `${DB_VENDOR:mysql}` 这类显式变量或 profile，见 [references/layout.md](references/layout.md)
- **Flyway 10+ 只引 `flyway-core` 连不上真库**：方言实现被拆成独立模块，MySQL 要 `org.flywaydb:flyway-mysql`、PostgreSQL 要 `org.flywaydb:flyway-database-postgresql`，缺了报 `No database found to handle jdbc:...` / `Unsupported Database`；Spring Boot 4 还要引 `spring-boot-starter-flyway`（Boot 3 见到 `flyway-core` 就装配），它只覆盖内存与文件库 → [references/setup.md](references/setup.md)
- **已应用的 `V__` 脚本是历史，不是草稿**：`validate-on-migrate` 默认开，改动老脚本下次启动直接 `Validate failed: Migration checksum mismatch`。要修数据或补结构一律**新增一个更高版本号的 `V__`**；`repair` 等于主动放弃这道保护，必须人工确认后才能跑
- **回滚只用正向脚本**：不写 `U__`（undo 属付费版，社区版会报 `Unrecognised migration name format`）、不删已应用脚本、不改历史脚本来"回滚" → [references/scripting.md](references/scripting.md)
- **变更脚本版本号跟随主应用**：`V<主>.<次>.<修订>__<描述>.sql` 的主.次与主应用当前版本一致，新脚本只递增第三位（主应用 2.3.x：`V2.3.1` → `V2.3.2` ✓，`V2.4.1` ✗）
- **三类数据各在各位，只有结构变更与系统初始化数据进 `db/migration/`**：开发用的量大的联调数据进 `db/dev/<vendor>/` 且只由 dev profile 挂载，测试 seed 进**测试源** `db/test/<vendor>/`；两者塞进 `db/migration/` 会在生产首次部署时把演示数据写真库 → [references/layout.md](references/layout.md)
- **重复执行的脚本必须可重入**：`R__` 每次启动都重跑，脚本自己先按依赖逆序清掉管的行再插基准行；不留 `DELETE` 段的 seed 每跑一次累积一份脏数据
- **接了 Flyway 就别再叠 `schema.sql` / `data.sql`**：Spring Boot 官方明确不建议与迁移工具同用（后续版本会取消支持），测试与开发的初始化数据同样走 Flyway 的 locations → [references/troubleshooting.md](references/troubleshooting.md)
- **上游/别人的表不入仓**：由其它服务或数据中心建的表，不在本项目 `db/` 下写它的建表与插数脚本（依赖说明写 `docs/`），否则必然与上游漂移，还会在别的环境把别人的表建歪

## Quick Start：新项目接入的 5 步

- [ ] **1. 装依赖**：`spring-boot-starter-flyway`（Boot 4）或 `flyway-core`（Boot 3）+ **目标库的方言模块**；Boot 3.3 / Flyway 10 以上别忘了 MySQL 与 PostgreSQL 都要单独引 → `references/setup.md`
- [ ] **2. 建目录**：`src/main/resources/db/migration/<vendor>/`，目录名取上面那条的展开值，一个方言一个目录
- [ ] **3. 指 locations**：`spring.flyway.locations: classpath:db/migration/${DB_VENDOR:mysql}` 或 `.../{vendor}`（后者只认 Spring Boot 认识的驱动）
- [ ] **4. 写首个脚本**：全量表结构 + 系统初始化数据合成一份 `V<主>.<次>.0__init_schema.sql`（主应用 2.3.0 首发即 `V2.3.0__init_schema.sql`），DDL 按目标库写、不跨库照抄
- [ ] **5. 冷启动验证**：连一个空库启动，日志出现 `Successfully applied N migrations`（**不是 0**），库里多出 `flyway_schema_history` 且每行带 `checksum`；已有非空库改走 baseline → `references/troubleshooting.md`

## 产出前自检

- [ ] `locations` 指向**单个**方言目录（`{vendor}` 或环境变量），不是方言目录的父级
- [ ] 目录名逐字等于展开后的 vendor（`mariadb` / `h2` 这类偏差已核对；驱动认不出的库改用显式变量）
- [ ] 目标库的方言模块已引（MySQL / PostgreSQL / Oracle / SQL Server 都得单独引，`flyway-core` 不带）
- [ ] 新增脚本的版本号主.次与主应用当前版本一致，只递增第三位；同一处变更各方言**同号**
- [ ] 没有任何**已应用**的 `V__` 被改动、重命名或删除（要修正数据就加新版本）
- [ ] 新脚本可重入或天然只执行一次，`R__` 带自己的清理段，DDL 带 `IF NOT EXISTS` 之类的幂等保护
- [ ] `db/migration/` 里没有开发/测试数据，测试 seed 在测试源、开发数据由 dev profile 显式挂载
- [ ] 没有为接了 Flyway 的库再配 `spring.sql.init.schema-locations` / `data-locations`
- [ ] 多服务共库时历史表已按服务分开（`spring.flyway.table`）
- [ ] 冷启动跑过且日志显示应用的迁移条数 > 0

## 索引

| 需要 | 加载文件 |
|---|---|
| 装依赖、选 starter、`Unsupported Database` / `No database found`、命令行执行迁移、Flyway 版本与 Boot 版本搭配 | [references/setup.md](references/setup.md) |
| 目录怎么摆（`db/migration` / `db/dev` / `db/test`）、`{vendor}` 取值全表与自查方法、profile 与环境变量切方言、多方言之间能不能复用 | [references/layout.md](references/layout.md) |
| `V` / `R` / `B` / 回调脚本各是什么怎么执行、版本号写法与比较规则、撞号处理、可重入与幂等写法、`full_schema` 快照 | [references/scripting.md](references/scripting.md) |
| 已有非空库接入（baseline）、多服务共库、脚本报 validate / checksum mismatch / not found、迁移没执行怎么查、`repair` 什么时候能用 | [references/troubleshooting.md](references/troubleshooting.md) |

## 与其它 skill 的边界

| 这件事 | 归谁 |
|---|---|
| 表/字段/索引命名、保留字撞名排查、SQL 关键字大小写与缩进、字段类型落物理库 | 数据库设计规范类 skill（本仓库 `database-design-standards`） |
| 迁移脚本放在项目哪个模块、`src/main` 与 `src/test` 的目录归属、MyBatis mapper 的方言目录 | 项目目录与包结构类 skill |
| 接 Flyway 后要不要再维护一份 MD5 脚本清单、发布时的指纹固定 | 发布流程类 skill |
| 测试用例怎么写、断言粒度、H2 与 Testcontainers 选型 | 测试规范类 skill |
| 依赖与配置的装配顺序、启动期不生效的排查思路 | 运行时排查类 skill（本仓库 `java-runtime-pitfalls`） |
