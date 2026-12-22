# Spring 配置加载陷阱

## 1. `@ConfigurationProperties` 不生效

**症状**：字段全是默认值 / null，配置文件里明明写了。

**常见原因 → 修复**：

| 原因 | 修复 |
|---|---|
| 类没注册成 Bean | 加 `@Component`，或在配置类上 `@EnableConfigurationProperties(FooProperties.class)` |
| 字段没 setter | 加 setter（Lombok `@Data`）；或类上加 `@ConstructorBinding`（Spring Boot 2.x）/ 直接用 record（Spring Boot 3.x，无需任何注解） |
| 前缀写错 / yml 缩进错 | 检查 `@ConfigurationProperties(prefix = "app.foo")` 与 yml `app.foo.xxx` |
| 字段名 vs yml key 大小写不匹配 | Spring Boot 默认支持 `kebab-case` ↔ `camelCase`，但 `SNAKE_CASE` 不行 |
| 类是内部类但不是静态 | 必须是 `public static` 内部类，否则无法实例化 |

**最稳的现代写法**（Spring Boot 3.x）：

```java
@ConfigurationProperties(prefix = "app.foo")
public record FooProperties(String name, int timeout, Duration ttl) {}

@Configuration
@EnableConfigurationProperties(FooProperties.class)
public class FooConfig { ... }
```

## 2. `@Value` 读不到值

**症状**：`@Value("${app.name}")` 启动报 `Could not resolve placeholder` 或返回字面量 `${app.name}`。

**常见原因**：

- 配置文件**不在** `src/main/resources` 下，或文件名拼错（`application.yml` 不是 `application.yaml.bak`）。
- 用 `bootstrap.yml`（Spring Cloud）但没加 spring-cloud-context 依赖。
- 占位符层层引用：`${a:${b}}`——`b` 没定义会**整体**当字面量返回。
- 用 `@PropertySource` 加载 `.yml` 文件——**不支持**，只支持 `.properties`。yml 必须叫 `application*.yml` 或自己写 `YamlPropertySourceFactory`。

**修复**：

- yml 文件改回 `application.yml` 或加 `application-{profile}.yml`。
- 写默认值兜底：`@Value("${app.name:default-name}")`。
- 启动加 `--debug` 或 `logging.level.org.springframework.core.env=DEBUG` 看实际加载的属性源。

## 3. `@Value` / 配置属性在 unit test 里是 null

**症状**：直接 `new` 出来的对象或 `@ExtendWith(MockitoExtension.class)` 的纯单测里，`@Value` 字段是 null。

**原因**：Mockito 不会处理 Spring 注解。`@Value` 需要 Spring 上下文解析占位符。

**修复**：

- 用 `@SpringBootTest`（重，加载完整容器）。
- 用 `@SpringJUnitConfig` + 指定最小配置类。
- 纯单测：用 `ReflectionTestUtils.setField(bean, "fieldName", value)` 手动塞值。
- 长远：把 `@Value` 字段改成构造器参数，测试时直接 `new Foo("test-name")`。

## 4. profile 没切换 / 配置优先级与加载顺序

**症状**：明明 `application-prod.yml` 配的是 A，运行时却用了 B；或 `spring.config.import` 里想覆盖导入的某个值却不生效。

**`spring.profiles.active` 设置优先级**（高 → 低，高的覆盖低的）：

1. 命令行 `--spring.profiles.active=prod`
2. JVM 系统属性 `-Dspring.profiles.active=prod`
3. 环境变量 `SPRING_PROFILES_ACTIVE=prod`
4. 配置文件里写的 `spring.profiles.active`

> **系统属性压过环境变量**，不是反过来。K8s 里「我明明用 env 设了 prod，怎么没切」通常就是镜像的 `JAVA_OPTS` 里还留着 `-Dspring.profiles.active=...`。

**配置文件加载顺序**（后加载的**覆盖**先加载的）：

1. classpath 下 `application.yml` / `application.properties`
2. classpath 下 `application-{profile}.yml`
3. 外部 `./config/application.yml`
4. 外部 `./application.yml`
5. 同上 `{profile}` 版本
6. 环境变量
7. 系统属性（`-D`）
8. 命令行参数

**其中 `spring.config.import` 的优先级（反直觉）**：

导入的文件不是"合并到当前文件之下作为兜底"，而是被当作**紧贴在声明 import 的文档下方插入的附加文档**，所以**导入文件的优先级高于声明 import 的当前配置文件**（官方原话：*Values from the imported files take precedence over the file that triggered the import*）。这和 include 语义"本地可覆盖引入内容"的直觉正好相反。官方文档：<https://docs.spring.io/spring-boot/reference/features/external-config.html#importing-additional-data>

```yaml
# common.yml（被导入）
app:
  timeout: 10

# application.yml
spring:
  config:
    import: "classpath:common.yml"
app:
  timeout: 30   # ❌ 不生效，最终 app.timeout = 10
```

- 一个 `spring.config.import` 写多个 location 时按顺序处理，**后面的 location 优先于前面的**；import 语句本身写在文件前面还是后面，不影响优先级。
- 导入的配置仍然**低于**命令行 / 环境变量 / 系统属性（所有 config data 都是以最低优先级追加进 PropertySource 的）。
- 想覆盖导入的值：**当前文件做不到**。用 profile 配置 `application-{profile}.yml`（仅当 import 声明在非 profile 文件里时有效）或命令行 / 环境变量（始终有效）；或者干脆别把需要环境差异化的 key 放进被导入的公共文件。

> 上面 1~5 是「配置文件之间」的相对次序，各 Boot 版本在细节上有出入（`./config/*`、jar 内外与 profile 版怎么交叉排序），**别背**——真出现「两个文件都配了同一个 key，用哪个」的争议，直接跑 `--debug` 看属性源顺序。会记错而不会查错的那一条是 6~8：**命令行 > `-D` > 环境变量 > 配置文件**，这条各版本都没变。

**排查命令**：启动加 `--debug`（看 `Property Source` 与实际取值），或访问 actuator `/actuator/env` 看每个 key 最终来自哪个源。

## 5. 列表 / Map 类型的配置覆盖（而非合并）

**症状**：`application.yml` 里定义了一个数组，`application-prod.yml` 想"追加一项"，结果原数组**整个被覆盖**。

**原因**：Spring 配置加载语义是**整 key 覆盖**，不是深度合并。列表类型尤其明显。

**修复**：

- 在 prod 配置里**写完整列表**，不指望追加。
- 真要灵活，改成 Map 形式按 key 覆盖单项。

## 6. 配置里的 `${...}` 被环境变量意外替换

**症状**：yml 里写 `password: ${db.password}`，结果启动报 `Could not resolve placeholder 'db.password'`——但本地明明定义了。

**原因**：Spring 的 `${...}` 优先级最高，找不到才看默认值。Docker / K8s 环境变量也会被同名匹配。

**修复**：

- 写默认值：`${DB_PASSWORD:}`（空字符串兜底）。
- 显式区分用途：`${env.db.password:}`。
- 敏感配置走 secret manager，不要 yml 硬编码。

## 7. `@Value` 注入集合 / 数组的语法

```yaml
app:
  ids: 1,2,3
  hosts:
    - a.com
    - b.com
```

```java
@Value("${app.ids}")        private int[] ids;          // ✅ "1,2,3" 自动按 , 拆
@Value("#{'${app.ids}'.split(',')}") private List<String> idList;  // SpEL 解析字符串
@Value("${app.hosts}")      private List<String> hosts; // ❌ 抛异常！yml 数组语法不被 @Value 支持

// ✅ 正确做法：用 @ConfigurationProperties
```

**结论**：数组/集合配置一律走 `@ConfigurationProperties`，别用 `@Value`。

## 自检清单

- [ ] `@ConfigurationProperties` 类有没有注册成 Bean？
- [ ] 有没有 setter / record / `@ConstructorBinding`？
- [ ] 配置文件名是不是 `application*.yml`？放对位置了吗？
- [ ] `spring.profiles.active` 实际被谁覆盖了？跑一下 `--debug`
- [ ] List/Map 是不是想"合并"但实际被"覆盖"了？
- [ ] `spring.config.import` 导入的值是不是反过来覆盖了当前文件想写的值？
- [ ] 单测里用 `@SpringBootTest` 还是裸 Mockito？
