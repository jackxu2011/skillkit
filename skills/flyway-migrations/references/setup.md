# 接入与依赖

## 1. 自动配置到底有没有生效

Spring Boot 的 Flyway 自动配置（`FlywayAutoConfiguration`）装配条件，四条全满足才会有 `Flyway` Bean 并执行迁移：

| 条件 | 源码判据 | 不满足时的表现 |
|---|---|---|
| 类路径上有 Flyway | `@ConditionalOnClass(Flyway.class)` | 静默不装配，一句日志都没有 |
| 开关没关 | `@ConditionalOnBooleanProperty("spring.flyway.enabled", matchIfMissing = true)` | `spring.flyway.enabled=false` 时整段退场 |
| 有可用数据源 | `@ConditionalOnBean(DataSource)` **或** `@ConditionalOnBean(JdbcConnectionDetails)` **或** `@ConditionalOnProperty("spring.flyway.url")` | 多数据源没标对、或纯 WebFlux 无 DataSource → 不装配 |
| 排在数据源之后 | `@AutoConfiguration(after = DataSourceAutoConfiguration.class)` | 自己造的 DataSource 没进自动配置链时，考虑 `FlywayMigrationInitializer` 的依赖顺序 |

**判定顺序照这个走**：先确认日志里有没有 `Flyway` 相关行（`Database: jdbc:...`）。整段缺席 = 前三条之一没满足；有 `Database:` 行但 `Successfully applied 0 migrations` = 装配成功但脚本没被扫到，查 references/layout.md 的 locations。

## 2. 引什么依赖

**版本一律交给 Spring Boot BOM 管理，POM 里不写 `<version>`**；要确认落到了哪版：`mvn dependency:tree -Dincludes=org.flywaydb`。

### Spring Boot 4.x

Boot 4 把自动配置按技术拆成独立模块，**光引 `flyway-core` 不会装配**，必须引 starter：

```xml
<dependency>
  <groupId>org.springframework.boot</groupId>
  <artifactId>spring-boot-starter-flyway</artifactId>
</dependency>
<!-- 目标库的方言模块，按部署目标引，可同引多个 -->
<dependency>
  <groupId>org.flywaydb</groupId>
  <artifactId>flyway-mysql</artifactId>
</dependency>
```

starter 只带 `flyway-core` 与 Spring 侧装配，覆盖内存库与文件库；真库的方言模块**必须自己补**（见 §3）。

### Spring Boot 3.x

Boot 3 没有 flyway starter，自动配置类挂在 `spring-boot-autoconfigure` 里，**见到 `flyway-core` 就装配**：

```xml
<dependency>
  <groupId>org.flywaydb</groupId>
  <artifactId>flyway-core</artifactId>
</dependency>
```

### 两版的包名差异（写代码 import 时）

Boot 4.0 起自动配置的包从 `org.springframework.boot.autoconfigure.flyway` 迁到 **`org.springframework.boot.flyway.autoconfigure`**。`FlywayMigrationStrategy`、`FlywayMigrationInitializer`、`FlywayConfigurationCustomizer`、`FlywayDataSource`、`FlywayConnectionDetails` 全在新包下。升 Boot 4 时这类 `ClassNotFoundException` / import 全红就是它。

## 3. Flyway 10+ 的方言模块（最容易漏的一条）

Flyway 10.0.0 起把除内存/文件库（H2、SQLite、HSQLDB、Derby）之外的所有数据库实现从 `flyway-core` 拆成独立 artifact。**只引 core 连真库**会报：

```
No database found to handle jdbc:mysql://...
```

| 目标库 | artifactId | 注意 |
|---|---|---|
| MySQL / MariaDB | `org.flywaydb:flyway-mysql` | 名字**不带** `database-` 段 |
| PostgreSQL | `org.flywaydb:flyway-database-postgresql` | 带 `database-` 段 |
| SQL Server | `org.flywaydb:flyway-sqlserver` | |
| Oracle | `org.flywaydb:flyway-oracle` | |
| H2 / HSQLDB / Derby / SQLite | 不需要，core 自带 | |

**命名不统一是事实**，别按一个模式推其它库——以中央仓库里 `org.flywaydb` 下的实际 artifactId 为准。同一进程可以并存多个方言模块，Flyway 按连上来的实际库选实现。

Boot 4 的自动配置对部分库的扩展参数做了 `@ConditionalOnClass` 保护（`flyway-sqlserver` / `flyway-oracle` / `flyway-database-postgresql` 的 ConfigurationExtension），**没引对应模块不会启动失败**，只是 `spring.flyway.postgresql.*` / `oracle.*` / `sqlserver.*` 那些属性不生效。

## 4. 常用属性与默认值

```yaml
spring:
  flyway:
    enabled: true                                    # 默认 true
    locations: classpath:db/migration/${DB_VENDOR:mysql}   # 默认 classpath:db/migration
    fail-on-missing-locations: false                 # 默认 false：目录不存在不报错
    validate-on-migrate: true                        # 默认 true
    baseline-on-migrate: false                       # 默认 false
    clean-disabled: true                             # 默认 true，别关
    out-of-order: false                              # 默认 false
    encoding: UTF-8
    table: flyway_schema_history                     # 历史表名，默认值
```

**Boot 3 升 Boot 4 必查的一条**：老属性 `spring.flyway.check-location`（默认 `true`）已在 Boot 4 删除，替代品是 `spring.flyway.fail-on-missing-locations`，**默认值还是反的（`false`）**。Spring Boot 对未知属性不报错，所以残留的 `check-location` 会**静默失效**——原来"目录写错就启动失败"的保护没了，改成悄悄扫不到脚本。迁移配置时把这条单独过一遍。

## 5. 多数据源

默认装配主数据源（`@Primary`）。要给 Flyway 单独指一个：

- 在自己的 `DataSource` Bean 上加 **`@FlywayDataSource`**；需要保留自动配置的主数据源时，该 Bean 的 `@Bean(defaultCandidate = false)` 要设上，否则按类型注入会撞两个候选
- 或者只设 `spring.flyway.url`（配合 `user` / `password`）让 Flyway 自建连接——**只设 `url` 或只设 `user` 一项就足以让它改用自建数据源**，未设的那项回落 `spring.datasource` 对应值
- 测试里用 Testcontainers 起的库走 `FlywayConnectionDetails` Bean，不是 `DataSource`

一个服务要迁多个库 → 配多个 `Flyway` Bean（各带自己的 `locations` 与 `table`），自动配置那份只留一个，另一个用 `FlywayMigrationStrategy` 或自建 `Flyway` 实例接管。

## 6. 改默认行为的扩展点

| 要做什么 | 用什么 |
|---|---|
| 迁移前先做点事 / 换执行方式（如只 `info` 不 `migrate`） | `FlywayMigrationStrategy` Bean（函数式接口，入参 `Flyway` 实例） |
| 追加 Flyway 原生配置项（Boot 没暴露的） | `FlywayConfigurationCustomizer` Bean |
| 参与/接管连接信息 | `FlywayConnectionDetails` Bean |
| 迁移前后挂钩子 | `Callback` Bean 或 `db/migration` 下的回调脚本，多个用 `@Order` 定序 |
| 用 Java 写迁移 | 实现 `JavaMigration` 的 Bean 会自动注册（**不要**再放同名 SQL 脚本，会撞版本） |
| 控制"哪些 Bean 算数据源" | 见 §5 |

## 7. 不靠应用启动，手动执行迁移

migrate 默认发生在**应用启动时**。想在命令行跑 `migrate` / `info` / `validate`：starter **不提供**，要在 POM 里另声明 `org.flywaydb:flyway-maven-plugin`（或 Flyway CLI），并在那份配置里**自己给 url / user / password / locations** —— 它读不到 `application.yml`，把 Boot 侧配置照抄一份是常见错法，两边会漂移。CI 里优先用同一条启动路径，避免"命令行能过、启动不过"。

## 8. 打包成 native 镜像时

AOT 处理下嵌套子目录里的脚本可能没被收集进镜像（Spring Boot 曾按单层 glob 生成资源提示，见 spring-boot#49661）。判据很硬：**跑一次镜像，确认 `Successfully applied N migrations` 的 N 不是 0**，别只看本地 JVM 跑通。必要时用 `RuntimeHintsRegistrar` / `ResourceProviderCustomizer` 补资源模式。

## 9. 端点与健康

Boot 4 把 actuator 侧拆成独立的 `FlywayEndpointAutoConfiguration`，`/actuator/flyway` 需要 `spring-boot-starter-actuator` 且端点暴露；健康检查里的 `db` 组件会带上 Flyway 状态。生产环境注意这两个端点别裸露公网。
