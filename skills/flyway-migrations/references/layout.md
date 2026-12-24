# 目录组织与三类数据

## 1. 三个目录，各装什么

| 数据种类 | 目录 | 前缀 | 怎么被执行 | 进不进生产 jar |
|---|---|---|---|---|
| **结构与初始化数据**（真迁移） | `src/main/resources/db/migration/<vendor>/` | `V<版本>__` | 应用启动，按版本顺序，每版一次 | 进，且**就它该进** |
| **开发数据**（联调/演示用的量大假数据） | `src/main/resources/db/dev/<vendor>/` | `R__` | 只在 dev profile 挂载时执行，每次启动重跑 | 进 jar，但生产 profile 不挂它 |
| **测试 seed**（集成测试共享输入） | `src/test/resources/db/test/<vendor>/` | `R__` | 只在测试 profile 挂载 | **不进**，测试源不打进产物 |

```
src/main/resources/db/
├── migration/
│   ├── mysql/
│   │   ├── V2.3.0__init_schema.sql
│   │   ├── V2.3.1__add_wo_workorder.sql
│   │   └── full_schema.sql            # 全量快照，不由 Flyway 执行，见 scripting.md §5
│   ├── postgresql/
│   └── h2/
└── dev/
    └── mysql/
        └── R__dev_data.sql
src/test/resources/db/
└── test/
    └── mysql/
        └── R__test_seed.sql
```

- **不直接在 `db/` 下放方言目录**（`db/mysql/` ✗），必须过一层 `migration` / `dev` / `test`
- `full_schema.sql` 这类**不带 Flyway 前缀的文件放在 migration 目录里是安全的**：不匹配 `V` / `R` / `U` / `B` 前缀的文件默认被忽略（`validateMigrationNaming` 默认 `false`）。但**别依赖"被忽略"来放别的东西**——想让 Flyway 执行的就必须按前缀命名
- 目录名一律**小写方言名**，且必须等于 §3 的 vendor 展开值

## 2. 三类数据的红线

- **开发/测试数据绝不进 `db/migration/`**：那里每一条 `V__` 都会在生产首次部署时执行一遍，演示账号、假订单、造出来的字典会直接写真库，而且**删都删不干净**（版本号已被占用，删文件还要 `repair`）
- **测试 seed 只放测试源**：放进 `src/main/resources` 就会进生产 jar，被误挂载的概率极高
- **外部表不入仓**：上游服务、数据中心、第三方系统建的表，不在本项目 `db/` 下写它的建表与插数脚本——结构不由本服务决定，放一份就必然与上游漂移，还会在别的环境把别人的表建歪。要说明依赖了哪些外部表，写进 `docs/`
- **开发数据要么全项目共享、要么完全不入仓**，见 §4 的两种方式，别混着用

## 3. `<vendor>` 到底填什么

`{vendor}` 由 **Spring Boot** 替换（Flyway 自己的文档里没有这个占位符，`flyway-maven-plugin` / Flyway CLI 不认），取值是 `DatabaseDriver.name().toLowerCase()`，识别依据是 `DatabaseMetaData.getURL()` 返回的 JDBC URL：

| 连的库 | `{vendor}` 展开 | 建目录时 |
|---|---|---|
| MySQL | `mysql` | |
| MariaDB | **`mariadb`** | 只建 `mysql/` 的话，换 MariaDB 驱动就连夜没脚本 |
| PostgreSQL | `postgresql` | |
| Oracle | `oracle` | |
| SQL Server | `sqlserver` | |
| IBM DB2 | `db2` | |
| H2 | `h2` | **`MODE=MySQL` 也仍是 `h2`**，不会变成 `mysql` |
| HSQLDB / Derby / SQLite | `hsqldb` / `derby` / `sqlite` | |
| ClickHouse / TiDB / 国产库 / 代理网关 | **不替换**，原样留 `{vendor}` | 见下 |

**驱动认不出（`DatabaseDriver.UNKNOWN`）时 Boot 直接返回原字符串**，于是 Flyway 去找字面量目录 `db/migration/{vendor}`，找不到 → Boot 4 的 `fail-on-missing-locations` 默认 `false`，**不报错、静默扫 0 个脚本**。这条是接入后最难查的一类失败，见 references/troubleshooting.md §1。

**自查展开值**（按成本从低到高）：
1. 启动日志第一行 `Database: jdbc:mysql://... (MySQL 8.4)` —— URL 前缀基本就决定了 vendor
2. 把 `org.springframework.boot.flyway` 调到 DEBUG，看解析后的 locations
3. 不确定就**别用 `{vendor}`**，改用 §4 的显式变量，让取值由你自己写死

## 4. 切方言：一个默认值 + 两个逃生口

**默认用 `{vendor}`**，让应用自己按连上来的库选目录：

```yaml
spring:
  flyway:
    locations: classpath:db/migration/{vendor}
```

适用条件：目标库在 §3 的表里（Spring Boot 认得它的 JDBC URL）。

**逃生口 A——显式变量**（库不在表里、URL 走代理网关、想让取值由部署方控制）：

```yaml
spring:
  flyway:
    locations: classpath:db/migration/${DB_VENDOR:mysql}
```

部署时用环境变量 / `-D` 覆盖，值就是目录名，与 JDBC URL 解耦。

**逃生口 B——profile 文件**：`application-mysql.yml` / `application-dm.yml` 各写死一条 `locations`，靠 `spring.profiles.active` 切。适合方言与部署环境强绑定（每套环境就一个库）的情形。

**开发数据的挂载方式**（两种，选一种，别混）：

```yaml
# 方式一：数据集全项目共享，入仓，只在 dev profile 追加
# application-dev.yml
spring:
  flyway:
    locations: classpath:db/migration/${DB_VENDOR:mysql},classpath:db/dev/${DB_VENDOR:mysql}
```

```yaml
# 方式二：个人本地数据，不入仓（.gitignore 掉本地目录），各人自备
spring:
  flyway:
    locations: classpath:db/migration/${DB_VENDOR:mysql},optional:file:./db-dev-local
```

`optional:` 前缀让目录不存在时不报错。方式二的好处是生产 jar 里根本没有假数据；代价是新同事起来少一批数据，要在 `docs/` 写明去哪取。

**H2 / 测试库要复用 MySQL 脚本**时，用显式变量指过去，而不是把同一批文件复制到两个目录：

```yaml
# src/test/resources/application-test.yml
spring:
  flyway:
    locations: classpath:db/migration/mysql      # H2 以 MODE=MySQL 跑，直接吃 mysql 那套
```

复制成 `h2/` 一份 + `mysql/` 一份会立刻分叉，改一处忘一处。

## 5. 方言目录之间不复用、并保持成对

- **不把一份脚本复制到多个方言目录当"共用"**：即使语法恰好相同，也放进各自的目录（复制的下一站就是只改一边）。真要共用，用 §4 的 locations 指向同一个目录，而不是复制文件
- **项目里其它按方言切的资源目录，与 `db/migration/` 的方言集合保持一致**：典型是 MyBatis 的 `src/main/resources/mapper/<vendor>/`。`db/migration/` 里有 `kingbase/` 而 `mapper/` 里没有（或反之）是错的——补另一侧，或删掉多余那侧。测试与开发的 seed 目录**不参与**这条成对约束，按需建
- **加一种方言**：在 `db/migration/`（以及 `mapper/` 等成对目录）**同时**建同名目录，再从最接近的方言复制、按目标库语法改写，不要假设任何已有目录可以直接用

## 6. 从别的结构搬过来

只改目录、**不改文件名**——文件名（含版本号）就是脚本身份，Flyway 按它比对历史表。两件事一起改，出错时分不清是搬目录还是改名造成的。搬完同步所有引用它的配置：`spring.flyway.locations`、以及仍在用的 `spring.sql.init.schema-locations` / `data-locations`。

已经在跑的库**不需要**因为搬目录而 `repair`：历史表里存的是版本号、描述与 checksum，与文件在 jar 里的路径无关（checksum 只跟内容有关）。
