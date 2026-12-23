---
name: java-style
description: Java 风格约定（Google Java Style 口径，管格式化插件修不了的那部分）：类 / 方法 / 字段 / 常量取名、POJO 要不要带 Dto·VO·DO 后缀、注释该不该写怎么写、长文本用文本块、日志级别与禁记内容、异常与 try-with-resources、集合与泛型、null 安全、Lombok 与 record 的取舍、测试数据基准怎么加。Use when 问取名或命名是否合规、给类型挑名字、判断某行注释留不留、问日志记什么级别、`Optional` 能不能当参数或字段、实体类用 `@Data` 还是 `record`、异常该不该包成受检、集合该返回 `null` 还是空集合、`@NullMarked` 放哪、要往测试基准数据加行；即使没提「规范」「风格」，只说「这个类叫 OrderDO 行不行」「这处要不要写注释」也算。不定义代码格式（缩进、换行、列宽、导包交给项目的格式化插件自动处理，格式配置不归本技能），不讲类该归属哪个包与模块怎么拆，也不排查「代码看着对、行为不对」的运行时故障。
metadata:
  version: "1.0.0"
---

# Java 风格约定（Google Java Style 口径）

**代码排版不归本技能**：缩进、换行、列宽、导包顺序由项目的格式化插件（spotless + google-java-format 一类）在构建期就地改写，**不要手工调排版**，也不要为「diff 干净」去改插件配置——要看排版差异先跑项目的格式化命令再看结果。本技能管插件修不了的部分。

## 硬约束

- **默认口径是 Google，项目既定规约优先**：本技能给「从零写」或「项目没定规约」时的默认值。项目根 `AGENTS.md` / `CLAUDE.md` 或项目里已定型的写法另有规定（带角色后缀的类名、别的列宽、另一套 null 注解）时**一律从项目**：先读同类现有代码确认现状，再落笔。别拿本技能去改一个已有既定风格的老仓库。
- **缩写当一个词**：`HttpServletResponse` ✓ / `HTTPResponse` ✗；`clientId` ✓ / `cliId` ✗。只有普遍认得的短写可用（`id` `url` `http` `json` `uri`），其余拼全。
- **名字说「值是什么」，不说「怎么存的」**：`authorizationGrantTypes` ✓ / `grantTypesCsv` ✗；`redirectUri` ✓ / `redirectStr` ✗。
- **角色由包表达，不用类名后缀**：`entity/Order`、`dto/OrderDetail`、`web/OrderView` ✓ / `OrderDO`、`OrderDto`、`OrderVO` ✗；也别拿 `XxxPOJO` 当类名。项目规范强制后缀时按第一条走项目。
- **布尔字段默认裸名，不带 `is`**：`enabled` ✓ / `isEnabled` ✗——字段写成 `isX` 时 Lombok `@Data` 生成的 getter 是 `isX()`，而 bean 内省推出来的属性名是 `x`，Jackson 序列化与 Spring 参数绑定的名字会错位。裸名不能用的场合改用 **`has` / `can`**：撞数据库保留字（`order`、`group`、`check`、`default`、`current` 这类不能直接当列名的词），或同类里已有同名概念要区分——`hasPermission`、`canRetry` ✓。**`is` 不在逃生口里**，它只用在查询**方法**名上（`isEnabled()` 作方法名没问题）；`has` / `can` / `should` 方法和字段都可以。
- **注释写读者从代码里得不到的东西**：非直观的聚合 / 游标 / 合并 / 状态机逻辑，先用一句话交代**它在做什么**（抽象层，不是逐行翻译），再补上它靠什么成立——前提、不变式、顺序假设、边界（`// 这里假设 key 已归一化` 、`// 必须先取锁再读快照`）。这类信息代码本身看不见，才是注释该干的活。
- **代码自明的不写**：直白的循环、判空、名字已经说明自己的方法（`loadClientByClientId`）**不写注释**；发现自己在复述方法名或逐行翻译语句，说明该改名 / 该拆方法，而不是该注释。
- **取舍只写局部那一层，一行**：单个方法、单个类内的选择写清为什么——`// 用游标不用 offset：深页会扫全表`；绕外部缺陷（JDK / Hibernate / Spring 的已知问题、协议怪癖）必须点名是谁的什么约束，否则下一个人不知道还能不能删。**跨模块的架构动机不写进注释**：那属于项目的设计文档 / 架构说明——那里改动会被要求同步，留在某行注释里架构一变就成了谎言。
- **不写变更历史，只写现状**：注释里不留「原本是 X，现在改成 Y」、不留带日期的修复说明、不留已完成的 `TODO`；注释掉的代码整段删——git 记过去，注释只说明现在。
- **超过一行的字面量一律文本块**（`"""`）：SQL / JPQL、JSON、HTML、XML、多行错误消息都算。别用 `+` 拼行；一行的短串不要套文本块。闭合的 `"""` 决定要不要尾换行，且正文的缩进会按它的左边界剥离——想让内容从第几列开始就把对齐放到那一列。

  ```java
  // ✗ 手工拼串与转义
  @Query("select r from Role r, UserRole ur "
      + "where ur.roleId = r.id and ur.clientId = :clientId")

  // ✓ 文本块
  @Query("""
      select r
      from Role r, UserRole ur
      where ur.roleId = r.id
        and r.clientId = :clientId
      """)
  ```

- **日志只用占位参数**：`LOGGER.debug("client {} registered", clientId)` ✓ / 字符串拼接 ✗——拼接在级别关掉时也已经构造了字符串。
- **级别按「谁会在什么时候看它」定**：`ERROR` = 得有个人来看；`WARN` = 可恢复但值得注意；`INFO` = 以后会被检索的生命周期事件（启动、关停、改变了状态的那次请求）；`DEBUG` = 只在排查某个具体问题时有用。**不要把 `INFO` 当成每个方法入口的默认级别。**
- **不记凭据**：口令、client secret、access / refresh token、`Authorization` 头值、可能含凭据的完整请求体一律不进日志，改记稳定标识（`clientId`、`username`）。
- **异常默认非受检**：业务异常继承 `RuntimeException`；受检异常留给「调用方本就该处理」的条件（应用代码少见，框架 SPI 适配多一些）。业务错误还撑不起一个共用基类时**不要预先造**。
- **不 `catch (Exception)` / `catch (Throwable)` 求安稳**：那会连 `NullPointerException` 这种 bug 和不可恢复的 `Error` 一起吞掉。只 catch 你会处理的那个具体类型。
- **不留空 catch**：确实可以忽略就写一行说明为什么可以忽略；没说明的空 catch 和 bug 长得一样。
- **包装异常必须带上原因**：`throw new XxxException("...", ex)` ✓ / 丢掉 cause ✗。
- **`AutoCloseable` 一律 try-with-resources**，不在 `finally` 里手写 `.close()`。
- **不用异常做控制流**：拿 throw 当循环出口、拿异常当正常返回值都不行。
- **集合：声明用接口，实例用实现**：`List<String> scopes = new ArrayList<>();` ✓ / `ArrayList<String> scopes` ✗；用 diamond `<>`；按真正需要的**最窄**接口（有序 `List`、去重 `Set`、两者都不在意 `Collection`）。
- **集合不返回 `null`**：返回 `List.of()` / `Map.of()`——概念上永远是集合的东西，不该让调用方判空。
- **不改你不拥有的集合**：内部构造、外部可能改的返回值，用 `List.copyOf(...)` / `Map.copyOf(...)`（或 `Collections.unmodifiable…`）交出去。
- **`Optional` 只当返回类型**：不作参数类型、不作字段类型、不包集合。「可能没有结果」返回 `Optional<T>`，「可能是空列表」直接返回空集合而不是 `Optional<List<T>>`；`get()` 之前必须先判 `isPresent()`，或改用 `orElse` / `orElseThrow` / `map` / `flatMap`。
- **nullability 注解一套到底**：选 JSpecify 就全用 JSpecify，不混 JSR-305、`org.springframework.lang.Nullable`、JetBrains 那套；项目已选定别的体系就沿用项目的。放哪、和可空列怎么对上见 [references/null-safety.md](references/null-safety.md)。
- **数据对象用 `record`、实体用 `@Data`**，`@Builder` 与相等性的取舍见 [references/lombok-records.md](references/lombok-records.md)。

## Quick Start：写或改一段 Java 的 4 步

1. **定口径**——项目根 `AGENTS.md` / `CLAUDE.md` 与同类现有代码有没有既定规范？有就从项目，本技能只补它没写的部分；没有按上面的默认值。
2. **命名过三问**——是不是名词 / 动词短语？说的是值本身还是序列化形式？角色能不能由包表达（不加后缀）？
3. **注释按「读者从代码里拿不到」判**——非直观逻辑补「做什么 + 靠什么成立」；复述语句、变更史、注释掉的代码，删；跨模块的架构动机留给设计文档而不是注释。
4. **收口**——跑项目的格式化插件 → 过下面自检清单 → 跑本任务相关的窄测试（不在这一步扩到全量）。

## 产出前自检清单

- [ ] 没有手改排版（缩进 / 换行 / 导包）——交给项目的格式化插件
- [ ] 类名无 `DO` / `DTO` / `VO` / `POJO` 后缀，角色由包表达（按项目规范保留的除外，并说明依据哪份规范）
- [ ] 缩写当一个词；布尔字段裸名，裸名不可用时用 `has` / `can`，没有 `isX` 字段
- [ ] 命名描述值本身，不是序列化形式
- [ ] 非直观逻辑的注释交代了「做什么 + 靠什么成立」（前提 / 不变式 / 顺序 / 边界）
- [ ] 没有逐行复述代码或复述方法名的注释，自明的地方没写注释
- [ ] 取舍类注释只写局部（绕外部缺陷的已点名是谁的约束），跨模块架构动机在项目的设计文档里、不在注释里
- [ ] 注释里没有「原本 / 现在」式变更史、没有日期与已完成的 `TODO`、没有留着的注释掉的代码
- [ ] 超一行的字面量是文本块；一行的仍是普通串
- [ ] 日志用占位参数、级别判据过、无凭据字段
- [ ] 无 `catch (Exception / Throwable)`、无静默空 catch、包装带上原异常、`AutoCloseable` 走 try-with-resources
- [ ] 集合按接口声明、空集合代替 `null`、该不可变的返回 `copyOf`
- [ ] `Optional` 没出现在参数 / 字段位置；没有未判空的 `get()`
- [ ] nullability 注解只用一套
- [ ] DTO 是 `record`、实体是 `@Data`、`@Builder` 只在构造参数 >4 时用

## 索引

| 需要 | 加载文件 |
|---|---|
| `@NullMarked` / `@Nullable` 放哪、和数据库可空列怎么对上、注解体系从哪来 | [references/null-safety.md](references/null-safety.md) |
| `record` / `@Data` / `@Value` / `@Builder` 怎么选，实体 `equals` / `hashCode` 的坑 | [references/lombok-records.md](references/lombok-records.md) |
| 要加测试数据、基准脚本放哪、改了基准把老用例改挂了谁去修 | [references/test-data.md](references/test-data.md) |

## 与其它 skill 的边界

| 这件事 | 归谁 |
|---|---|
| 取名、注释、日志、异常、集合、null 安全的**写法规约**（本 skill） | 本 skill |
| 代码排版（缩进、换行、列宽、导包顺序） | 项目的格式化插件，不是任何规范 skill 的活 |
| 类归属哪个包、层怎么分、模块拆不拆、SPI 实现落点 | `java-layering`（本仓库内） |
| HTTP 接口的出入参形态、错误体、状态码 | `rest-api-standards`（本仓库内） |
| 注解标了没生效、事务不回滚、序列化出来的值不对 | `java-runtime-pitfalls`（本仓库内） |
| 表 / 字段命名、索引、DDL | `database-design-standards`（本仓库内） |
| 测试框架选型、Mock 边界、覆盖率门禁 | 测试规范类 skill |
