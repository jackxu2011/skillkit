# 排查：症状 → 原因 → 修复

每条先按「怎么确认」定因，再动配置。**别在没定因之前先改 locations 或加 flag。**

## 1. 脚本加了，却没执行（`Successfully applied 0 migrations`）

按可能性从高到低过：

| 怎么确认 | 原因 | 修复 |
|---|---|---|
| 看启动日志里 `Database: jdbc:...` 的 URL 前缀，比对目录名 | `{vendor}` 展开值与目录名不一致（MariaDB → `mariadb`、H2 → `h2`），或驱动认不出、`{vendor}` 原样留着 | 按 references/layout.md §3 对齐目录名；驱动不在表里就改用显式变量 `${DB_VENDOR:...}` |
| 检查文件名前缀与分隔符 | 写成 `V2.3.1_add.sql`（单下划线）、`2.3.1__add.sql`（没前缀）、`v2.3.1__add.sql`（**前缀小写不被识别**） | 改成 `V2.3.1__add.sql`。不匹配命名的文件默认被**静默忽略**，Flyway 不会提醒你 |
| `jar tf target/*.jar \| grep db/migration` | 脚本没进产物（`<resources>` 排除了、或放在了 `src/main/java` 下没配 resource） | 修构建配置，别改成 `filesystem:` 绕过 |
| 当前 profile | `spring.flyway.enabled: false` 留在了 `application.yml` 里，或 dev profile 没激活 | 删掉多余的 `enabled`，或用 profile 文件承载 |

**Boot 4 让这类失败更安静**：`fail-on-missing-locations` 默认 `false`，目录不存在不报错（老属性 `check-location` 默认 `true` 会直接启动失败，且 Boot 4 已删该属性、残留键**静默无效**）。接入或升级后**先跑一次空库确认 N > 0**，再谈别的。临时打开这道闸定位问题：`spring.flyway.fail-on-missing-locations: true`。

## 2. `Found more than one migration with version 2.3.1`

**原因**：`locations` 指到了方言目录的**父级**（`classpath:db/migration`）。Flyway 递归扫描，把 `mysql/` 与 `postgresql/` 里同号的脚本收进同一份列表——它们本该是同一变更的不同方言实现。

**修复**：指到单个方言目录（`classpath:db/migration/{vendor}` 或 `${DB_VENDOR:mysql}`），见 references/layout.md §4。**不要用通配符**（`db/migration/*/`）"扫所有方言"，那是反向操作；也不要给各方言错开版本号来绕——同号是跨方言对齐的唯一标记。

同一条错误也可能来自**同目录里两份同号脚本**（两人各取了 `V2.3.5`）：还没在任何环境执行过的一方改号；已执行过的不能动，后来者让号（references/scripting.md §3）。

## 3. `Unsupported Database: ...` / `No database found to handle jdbc:...`

**原因**：Flyway 10+ 的方言模块没引（`flyway-mysql`、`flyway-database-postgresql` …），`flyway-core` 里没有该库的实现。

**修复**：按 references/setup.md §3 补对应模块。**注意 MySQL 与 PostgreSQL 的 artifactId 命名不一致**，别照抄一个模式。

库本身不在 Flyway 官方支持列表（部分国产库、新型 OLAP）时：先查有没有社区/厂商提供的 Flyway 扩展模块；没有就不要硬接——保持"脚本按 Flyway 命名约定组织，但由部署流程手工执行"，接不接入 Flyway 不影响目录与命名口径。

## 4. `Validate failed: Migration checksum mismatch for version 2.3.4`

**原因**：**已应用**的 `V2.3.4` 脚本被改过（内容变了，历史表里存的 checksum 对不上）。

**修复**：撤销对老脚本的改动，把要修的逻辑写成新的 `V2.3.5`。只有在确认这份脚本**从未在任何共享环境执行过**（比如只是本地跑过一次）时，才可以改老脚本 + `flyway repair` 刷新 checksum——`repair` 会顺手把 `success = 0` 的记录与本地脚本重新对齐，等于放弃这道保护，**必须人工确认后再跑**，不要顺手加进 CI。

## 5. `Detected applied migration not resolved locally: 2.3.2`

**原因**：历史表里有 `2.3.2`，classpath 上找不到对应脚本——脚本被删了、重命名了、或当前环境的 `locations` 指错了目录。

**修复**：先确认是哪种。**误删/搬目录**就把文件放回原位（放回路径而非改名，见 references/layout.md §6）；**确实要作废**这次变更，也不能删文件，保留脚本内容并追加一个把它改回去的 `V`。`repair` 会把缺失的记录标为 deleted，属于最后手段。

## 6. 库里已经有表，接 Flyway 就报 `Found non-empty schema(s) ... but no schema history table`

**原因**：Flyway 拒绝在一个"有结构但没历史表"的库上直接迁移，怕把已有对象当自己的成果覆盖。

**修复**：

```yaml
spring:
  flyway:
    baseline-on-migrate: true
    baseline-version: 0            # 必须低于首个脚本的版本号
```

`baseline-version` 设得**等于或高于**首个脚本（默认值 `1`），那个结构脚本会被直接跳过、表永远建不出来。首个脚本是 `V2.3.0__init_schema.sql` 就设 `0`（或 `2.2.99`，但 `0` 更好读）。

基线之前的历史结构不由 Flyway 管，`full_schema.sql` 快照仍要维护，让新环境能一步到位。

## 7. 同一个库里跑多个服务

**症状**：A 服务启动后，B 服务认为某些版本"已经执行过"而跳过自己的脚本；或两边互相报 checksum mismatch。

**原因**：共用一张 `flyway_schema_history`，版本序列被两个服务混写。

**修复**：给每个服务单独一张历史表 `spring.flyway.table: flyway_history_<服务名>`（必要时再分 `spring.flyway.schemas`）。历史表名属于服务身份的一部分，改名等于丢掉全部迁移历史——定下来就别动。

## 8. 迁移执行到一半失败

**症状**：日志 `Message : ... ; nested exception is ...`，库里对象建了一半，历史表多出一行 `success = 0`。

**原因**：MySQL / MariaDB 的 **DDL 不支持事务回滚**，脚本中途崩了前半截已经落库。

**修复顺序**：
1. 看历史表那行 `success = 0` 的版本与报错信息，确定执行到哪条语句
2. 手工把库恢复到"这个版本完全没执行"的状态（删掉建了一半的表/列），或直接把剩余语句手工执行完
3. 修脚本 → 若脚本内容变了且第 2 步选了"完全没执行"，直接重启重跑；若已执行完才失败，需 `repair` 清掉失败记录（人工确认）
4. 预防：一份 `V` 只做一件事，DDL 写 `IF NOT EXISTS` 之类的幂等保护（references/scripting.md §4）

## 9. `R__` 脚本改了却没重跑

**原因**：可重复迁移只在 **checksum 变化**时重执行——只改了注释外的空白、或改的是另一个方言目录下的同名文件。

**修复**：确认改的是当前 `locations` 命中的那份。`R` 在**所有 `V` 之后**按描述字母序执行，跨 `R` 的先后靠**描述名字母序**控制（`R__a_base.sql` 先于 `R__b_demo.sql`），不要指望文件修改时间。

## 10. 与 JPA / Hibernate 撞车

**症状**：实体类改动后 `Schema-validation: missing column`；或表被建了两遍。

**原因**：`spring.jpa.hibernate.ddl-auto: update` 与 Flyway 同时在动结构，两边谁先跑取决于装配顺序。

**修复**：**接了 Flyway 就把 `ddl-auto` 设成 `none` 或 `validate`**，结构只由脚本决定。Boot 会自动让 JPA 的 `EntityManagerFactory` 依赖 Flyway 初始化器，但你自建了 `DataSource` / `EntityManagerFactory`（多数据源常见）就可能绕过这条依赖链，此时显式加 `@DependsOn("flywayInitializer")`。

同理：**接了 Flyway 就别再用 `spring.sql.init.schema-locations` / `data-locations` 装载同一批对象**——Boot 官方明确不建议与迁移工具同用（后续版本会取消对这种组合的支持），两套初始化并存必然出现"谁盖谁"的顺序问题。数据装载统一走 Flyway locations（references/layout.md §4）。

## 11. 验证接入是否成功

按顺序确认，任一步不满足都算没接上：

1. 启动日志有 `Database: jdbc:... (<库名 版本>)`
2. 有 `Successfully applied N migrations, now at version X`，**N > 0**
3. 库里存在 `flyway_schema_history`，行数等于累计版本数，`checksum` 列非空，`success` 全为 1
4. 空库重启一次：日志变成 `Schema ... is up to date. No migration necessary.`（而不是重跑一遍）
5. 改一个已应用的脚本再启动：**必须**报 checksum mismatch（报不出来说明 `validate-on-migrate` 被关了，保护形同虚设）
