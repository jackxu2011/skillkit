---
name: java-layering
description: Java 应用的分层与包结构：Web / Service / Manager / DAL 四层各自负责什么、跨层调用为什么禁、框架 SPI 实现（`UserDetailsService`、`Repository`、MQ 监听、类型处理器等）该落进哪个包、DO / DTO / VO / BO / Query 这些模型角色怎么归属、`domain/` 要不要建、单模块包模板、什么时候才拆成多模块，以及搬包的重构流程。Use when 新建 Java 业务模块或应用、判断一个类该放哪个包 / 该不该单开一层、看到 `integration/`、`infrastructure/`、`handler/` 包不知放什么、框架接口实现类找不到归属、把类搬包或重构目录、模块要不要拆、二方库（对外发布的 client / api 包）怎么定依赖；即使用户只说「这个类放哪儿」「要不要加一层」「目录怎么分」也算。不讲类名与注释、日志、异常写法（那归 Java 编码规范类 skill），不讲 HTTP 接口的出入参契约，不讲数据库表设计。
metadata:
  version: "1.0.0"
---

# Java 分层与包结构

**默认口径是四层（Web / Service / Manager / DAL），概念取自阿里 Java 开发手册的「工程结构」章**（原文与偏离点见 [references/alibaba-project-spec.md](references/alibaba-project-spec.md)）。项目已经有自己的分层规范（公司内部框架定了包名与层数）时**从项目**：先读项目根 `AGENTS.md` / `CLAUDE.md` 与现有目录树，本技能只补它没写的判断。

## 硬约束

- **从上往下依赖，不跨层**：上层可调下层；下层不得回调上层。**跨层调用禁**——Web 直接伸进 DAL、Service 绕过 Manager 去调外部系统。
- **一句话定归属**：我们自己主动发起的出站调用 → `manager`；唯一 I/O 是存储的 → `dal`；一个业务流程的编排 → `service`；协议入口 → `web`。
- **不造平行的第二个名字**：`manager` 保持「集成层」的含义，不要再开 `integration/` / `infrastructure/` 把同一个职责摊到两个包名上；反过来 `dal` 也不许吞 MQ 生产者、HTTP 客户端——包名承诺了「持久化」，下一个人就会按 SQL 与事务的失败模型去读一段实际会超时、重试风暴、重复投递的代码。
- **框架 SPI 实现按「出去时碰什么」判，不按谁调它**：实现框架接口的类（`UserDetailsService`、`RegisteredClientRepository`、类型处理器、MQ 监听…）不是自成一层的特殊公民，也不整族塞进一个包：
  - 只读一张表、把行映射成框架的对象 → `dal/`
  - 在应答框架的同时判了业务规则 → `service/`
  - 调用我们不自有的系统（HTTP / MQ / 缓存） → `manager/`
  - 自己处理入站协议（filter、handler、advice） → `web/` / `security/`

  「谁调用它」与分层无关——`@RestController` 由 Tomcat 调用，照样住 `web/`。同一族 SPI 跨两个包是合法的：一个认证问题里「只读写会话表」「校验口令时把『用户不存在』和『口令错』保持不可区分」「把令牌换成这次请求代表谁」三件事的出站依赖完全不同，正是不能整族塞一处的情形。
- **stereotype 跟着包走**：`dal/` 里放 `@Repository`，`service/` 里放 `@Service`；`service/` 里残留一个 `@Repository` 就是搬包没搬干净。
- **框架的接口名不是分层证据**：`UserDetailsService` 以 `Service` 结尾是因为 Spring Security 这么命名，不是因为它在编排业务流程。
- **模型角色用包表达，不用类名后缀**：下表是**角色描述**，不是 `XxxDO` / `XxxDTO` / `XxxVO` 的命名要求（类名规则由 Java 编码规范管，本技能只管归属）：

  | 角色 | 手册叫法 | 含义 | 归属 |
  |---|---|---|---|
  | 数据对象 | DO | 对应一张表的一行 | `entity/` |
  | 传输对象 | DTO | 跨一个服务边界 | `dto/` |
  | 视图对象 | VO | 渲染给前端 / 页面 | `web/`（响应体） |
  | 业务能力产物 | BO | 组合能力的输出 | `manager/` |
  | 查询对象 | Query | 查询参数 >2 个（不许用裸 `Map`） | 跟着它的消费者 |

- **`entity/` 与 `dal/` 平级，不嵌在里面**：DAL 这一层是 mapper 调用链，DO 是会向上流、上层会直接用的数据形状。只有**从不离开持久层边界**的实体才嵌进 `dal/`。
- **每个模型一个独立文件**，放在它所属层的包里——不许因为「就三个字段」把它藏成 Service 里的嵌套 record。
- **`domain/` 可选，且只放有行为的东西**：富领域模型（带行为、聚合、值对象、领域服务）才用它。DDD 的 domain 层和手册的 DO/DTO/VO 贫血载体是两回事；**绝不为了停数据载体建 `domain/`**。项目不用富领域模型就把逻辑留在 Service / Manager。
- **拆多模块要命中触发条件**（任一即可，没命中就别拆）：① 接口或 DTO 被别的仓库 / 模块按 GAV 依赖（要发布成二方库）；② 出现第二个消费方（RPC、开放平台、独立 BFF）；③ 类数量已经明显拖慢构建与评审（经验值：业务类 >40）。拆法与二方库依赖规则见 `references/alibaba-project-spec.md`。

## Quick Start：把一个业务模块落成分层结构

单模块包模板（多模块时 `start` 独立成模块）：

```
cn.{company}.{app}.{module}
+-- {App}Application.java   # 启动类（单模块才有；多模块放 start）
+-- web/                    # @RestController + 响应体（角色 = VO）
+-- service/                # 业务流程编排；判业务规则的 SPI 实现
+-- manager/                # 出站集成：客户端、MQ、缓存、分布式锁（角色 = BO）
+-- dal/                    # 只碰存储
+   +-- mapper/             # MyBatis-Plus BaseMapper（@MapperScan 指这里）
+   +-- repository/         # Spring Data JPA Repository
+   +-- entity/             # 表映射对象（角色 = DO；也可与 dal/ 平级）
+-- dto/                    # 跨边界传输对象
+-- domain/                 # 可选：带行为的富领域模型
+-- config/                 # 框架配置
+-- constant/               # 常量 / 枚举
+-- util/                   # 工具
```

搬包（重构）按序走，**每步做完再下一步**：

- [ ] Step 1: **对着真实目录列清单**——每个源文件 + 引用关系（mapper 泛型、config / security 适配、测试镜像包），读文件确认，不许凭印象假设包布局
- [ ] Step 2: **`git mv` 移动**（保留历史），同步改 `package` 声明
- [ ] Step 3: **把藏起来的载体归位**——嵌套 / 错放的类型提进 `entity/` / `dto/` / `web/`
- [ ] Step 4: **改引用**：主源码 → 框架适配（security / config）→ 测试（镜像包与测试类名一起改）。**包名还藏在字符串里、编译器查不到**：`@MapperScan`、`@ComponentScan` 的 basePackages、yml / XML 里的 `typeAliasesPackage` 与 `mapperLocations`、覆盖率工具的 per-package excludes、按包的日志级别——**grep 旧包名扫全仓**才算改完
- [ ] Step 5: **同步构建配置**——覆盖率 excludes 对齐最终包结构（不放无逻辑的数据载体与常量）、BOM 条目、聚合覆盖率模块
- [ ] Step 6: **验证**——跑项目的完整构建（`./mvnw clean install` 或项目等价命令）绿了再收；格式化插件会在构建期就地改写文件，属正常

## 产出前自检清单

- [ ] 没有跨层调用（Web 未直连 DAL，Service 未绕过 Manager 调外部系统）
- [ ] 没有 `integration/` / `infrastructure/` 与 `manager/` 并存分同一个职责
- [ ] `dal/` 里没有 MQ / HTTP 客户端
- [ ] 每个框架 SPI 实现按**出站依赖**落在对应层，不是整族塞一个包；stereotype 与包一致
- [ ] 没有把框架接口名当分层依据
- [ ] 模型角色由包表达，各自独立成文件；`entity/` 位置符合「会不会离开持久层」
- [ ] `domain/`（若存在）只有带行为的东西
- [ ] 拆模块命中了上面三个触发条件之一，否则没拆
- [ ] 旧包名在字符串里也清干净（`@MapperScan` / yml / XML / 覆盖率 excludes）
- [ ] 项目根 `AGENTS.md` / `CLAUDE.md`、README 的结构说明已同步

## 索引

| 需要 | 加载文件 |
|---|---|
| 阿里手册原文口径（六层图、分层异常处理、DO/DTO/BO/VO/Query 定义）、本口径与它的偏离点、二方库 GAV 与版本规则、多模块拆分布局 | [references/alibaba-project-spec.md](references/alibaba-project-spec.md) |

## 与其它 skill 的边界

| 这件事 | 归谁 |
|---|---|
| 类归属哪个包、层怎么分、模块拆不拆、SPI 实现落点（本 skill） | 本 skill |
| 类 / 方法 / 字段取名、注释、日志、异常写法、`Optional` 与 null 注解 | `java-style`（本仓库内） |
| HTTP 接口的出入参形态、错误体、分页与状态码 | REST / API 契约类 skill（本仓库内是 `rest-api-standards`） |
| 表与字段命名、索引、DDL | `database-design-standards`（本仓库内） |
| 依赖版本冲突、自动配置没生效一类的运行时行为 | 运行时行为类 skill（本仓库内是 `java-runtime-pitfalls`） |
