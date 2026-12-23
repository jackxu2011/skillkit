---
name: java-layering
description: Java 应用的分层与包结构：入口层（HTTP / 定时 / 消息）与编排层怎么分、出站访问为什么拆成 `dal`（存储）与 `remote`（非存储）、框架 SPI 实现该落进哪个包、什么时候才该加领域层（信号计数判据）、模型角色（Entity / DTO / VO / PO）怎么归属与何时才该多一种对象、包名的字符与段名怎么写、参数格式 / 功能权限 / 数据权限各落在哪层、横向按业务域拆 Maven 模块与契约独立发布的时机、搬包的重构流程，以及怎么用 enforcer / ArchUnit 把分层真正守住。Use when 新建 Java 模块或应用、判断一个类该放哪个包 / 该不该单开一层、看到 `integration`、`manager`、`infrastructure` 包不知放什么、纠结权限校验写 Controller 还是 Service、包名能不能带下划线或中划线、纠结要不要上领域层、多方言或多存储怎么组织、模块要不要拆、对外发布的 client / api 包怎么定依赖、框架接口实现类找不到归属；即使用户只说「这个类放哪儿」「要不要加一层」「层太多」也算。不讲类名与注释、日志、异常写法，不讲 HTTP 接口的出入参契约，不讲表与字段设计。
metadata:
  version: "1.0.0"
---

# Java 分层与包结构

分层口径以本技能为准，**不引外部参考架构的层名当依据**——它们的层与对象命名互不兼容，摆在一起会互相打架；下面每条判据都自足，不需要先认某套方案。项目已经定了自己的分层与包名时**从项目**：先读项目根 `AGENTS.md` / `CLAUDE.md` 与现有目录树，本技能只补它没写的判断。

## 硬约束

### 结构本身

- **只有三种角色，别数层数**：**入口**（别人来触发你）、**编排**（一个用例怎么走）、**出站**（你去访问别人）。判层数之前先判一个类属于哪种角色——属于不出这三种的类，多半不该存在。
- **出站按失败模型分两个名字**：
  - `dal/` — 存储：数据存在别处、你去取回。失败时关心的是 SQL、约束冲突、事务、死锁、慢查询、缓存过期一致性。含 `dal/database/`（mapper / repository 实现）与 `dal/cache/`。
  - `remote/` — 非存储的外部能力：对方是**一个服务**，会慢、会挂、会改协议。失败时关心超时、重试、熔断、签名、版本不兼容。含三方 HTTP / RPC 客户端、开放平台 SDK、消息**发送**。
  - 缓存归 `dal` 而不是 `remote`：它的失败是「数据旧了」，不是「对方活着但很慢」。分布式锁相反——拿不到锁时你要决定降级还是重试，依赖的是一个会挂的远端服务，所以进 `remote/lock/`。**按「依赖的是数据还是一个服务」分，不按「用的哪个 SDK」分**：同一套 Redis 客户端两侧都用是合法的，但各自封装在自己那侧的适配类里，别让一个 `RedisManager` 被两边直接摸。
- **入站按协议分包，不分层**：`web/`（HTTP）、`job/`（定时任务）、`listener/`（消息消费）是同一角色的三种协议——解析输入、调编排、把结果映射回协议。**不为它们建一个共同的 adapter 层**。
- **框架 SPI 实现按「它出去时碰什么」归包，不按谁调它**：实现框架接口的类（`UserDetailsService`、`RegisteredClientRepository`、类型处理器、MQ 监听…）不自成一族，也不整族塞进同一个包：
  - 只读写表、把行映射成框架的对象 → `dal/`
  - 调用我们不自有的系统（HTTP / MQ / 缓存 / 锁） → `remote/`
  - 应答框架时同时判了业务规则 → `service/`（有领域层时，规则本身进 `domain/`）
  - 自己处理入站协议（filter、advice、消费者、定时任务） → `web/` / `listener/` / `job/`

  「谁调用它」与归属无关——`@RestController` 由容器调用，照样住 `web/`。**stereotype 跟着包走**（`dal/` 里放 `@Repository`，`service/` 里放 `@Service`），`service/` 里残留 `@Repository` 就是搬包没搬干净；**框架的接口名不是分层证据**——`UserDetailsService` 以 `Service` 结尾是 Spring Security 的命名，不代表它在编排业务流程。
- **同一个失败模型不许有两个名字**：`dal/` 与 `dao/` 并存 ✗；`remote/` 与 `integration/` / `manager/` / `client-adapter/` 并存 ✗。存储与非存储**应当**分开，但每边只能有一个名字。项目已有 `manager/` 之类的既定名，沿用它对应角色的那一个，别再加第三个。
- **编排层不做业务规则的归宿**：`service/` 负责取输入、组上下文、调下游、发通知。纯 CRUD 时业务分支就留在这里；一旦上领域层（下一条），规则要收敛进 `domain/`。
- **多端适配不预建一层**：默认 `web/` 一层、多端共用一套接口。只有「同一用例真要给不同端出不同形状」（字段裁剪、脱敏、不同签名）时才在 `web/` 内析出 assembler / 视图对象，或把差异推到网关 / BFF。**不要因为参考架构里有 Adapter 层就建它。**
- **CQRS 式 executor 不预建**：`CommandExecutor` / `QueryExecutor` 是编排的写法而非一层。只有当同一段编排被 ≥2 类入口复用（HTTP + 定时 + 消息）时，才从 `service/` 析出为独立的执行器。

### 要不要领域层（唯一的「加一层」决定）

- **默认贫血（A 档）**：`web` / `job` / `listener` → `service` → `dal` / `remote`，业务分支在 `service`。
- **命中下面信号 ≥2 才上领域层（B 档）**，命中 0~1 别上（上了就是维护负担）：
  - 有跨字段的状态迁移或不变式（不是简单判空），且规则会随需求变
  - 同一条业务规则被 ≥2 类入口用到
  - 核心规则现在必须连数据库才能测
  - 有外部消费方依赖你的领域概念（二方库 / SDK / 开放平台）
  - 出现「同一实体在不同上下文含义不同」（真正的有界上下文）
- **反向信号（命中就别上）**：CRUD 为主、规则集中在字段校验、小团队快迭代、没有外部消费方、表结构几乎就是业务模型。
- **B 档只买一条机制：依赖倒置**——端口接口定义在 `domain/`（业务语义命名，如 `EntitlementGateway`），实现按它的出站性质落在 `dal/` 或 `remote/`。这是让核心规则能脱离数据库单测的唯一原因，除此之外别默认把整套领域层构件建齐。端口方法名用**业务语言**：`findEffectiveGrants(user)` ✓ / `selectByUserIdAndStatus(:id, 1)` ✗ —— 后者只是给 SQL 换了个名字，倒置等于没做。
- **一个模块只选一档，不许混**：既要求端口倒置、又留着 `service` 直接调 mapper，比选错档更糟——下一个人不知道规则的权威位置在哪。

### 对象与包

- **包名段只用小写字母和数字**：段间用 `.` 分隔，段内禁驼峰、禁下划线、**禁中划线**——`-` 在 Java 里是非法字符，所以 Maven `artifactId` 的 kebab-case 永远不照搬进包名（坐标 `daas-order` 对应的包段是 `order`）；连续词直接连写（`deepspace`，不写 `deepSpace` / `deep_space`）；段不得以数字开头（`com.x.3d` 非法、`com.x.daas3` 合法）。段用单数（`util` 不写 `utils`、`entity` 不写 `entities`），**只管新建包**——存量已叫 `utils` 的不为这条改名。
- **枚举跟它所描述的东西同包，不开一个全局大杂包**：状态枚举描述实体 → 与实体同包（`entity/` 或 `domain/`）；描述某个出站协议 → 跟那个适配类放一起。只有**确实跨模块共享**的常量才进 `constant/`，且按来源分文件——一个 `CommonConstants` 往里堆会变成谁都不敢删的垃圾场。字面量该不该提成枚举或常量是写法规约，本 skill 只管提出来之后放哪。
- **模型角色由包表达，不靠类名后缀**：Entity（表映射）在 `entity/`（A 档）或 `domain/`（B 档），传输对象在 `dto/`，渲染给端的在 `web/` 内。
- **每加一种对象，必须指得出边界上的真实差异**：`PO` 与 `Entity` 在小 CRUD 里是同一个东西的两个名字 → 合并；`VO` 只是 `DTO` 的字段子集复制 → 合并；`DTO` 值得存在是因为「改 DB 字段不能打破调用方」——说不出这层差异就不加。只许一级级加：`Entity = PO`（合一）→ `+ DTO` → `+ VO`，不默认建全。
- **`entity/` 的位置跟着档位走**：A 档与 `dal/` 平级、可被上层直接使用（DO 会离开持久层）；B 档带行为的实体进 `domain/`，纯表映射的 PO 留在 `dal/` 不外泄。
- **`domain/` 只放有行为的东西**：绝不拿来停数据载体；不用富领域模型就把逻辑留在 `service/`，也别建空包。

### 校验与权限落哪一层

- **只有参数格式校验留在入口层**：必填、类型、长度、取值范围这类**不看数据库就判得出**的，用 `@Valid` + Bean Validation 在入口拦掉，交给全局异常处理统一转成错误响应。除此之外都不在入口层。

| 校验 | 落点 | 怎么做 |
|---|---|---|
| 参数格式（必填 / 类型 / 长度 / 范围） | 入口层（`web/` `job/` `listener/`） | `@Valid` + Bean Validation，一处全局异常处理转错误响应 |
| 功能权限（能不能调这个接口 / 这个方法） | **切面，声明式** | 框架的 URL 级拦截，或方法注解（Spring Security 的 `@PreAuthorize` 一类）；统一规则写在一处 |
| 数据权限（能不能碰**这一条**数据） | 编排层 `service/`（B 档时规则本身进 `domain/`） | 归属条件并进查询（组织 / 创建人），或取回后比对归属 |
| 业务规则（状态允不允许、库存够不够） | 编排层，与数据权限同层 | — |

- **为什么非这么分不可**：
  - **入口层手里只有 id**——数据权限要先取到记录、拿到归属关系才判得出来，那一步本身就是业务逻辑；放入口层等于在 Controller 里查库。
  - **编排层才是全部调用方的公共入口**——MQ 消费、定时任务、进程内其他 Service 都不经过 HTTP 入口，校验写在 Controller 里对它们全不生效，留下的是越权口子。「校验点越靠近入口越省」只对格式校验成立，因为每个入口各自有一份入参。
  - **手写进方法体必漏**——N 个方法各写一遍，漏一个是一个洞；声明式的切面加没加一眼可查。

```java
// ✗ 功能权限手写进方法体，且没校验归属：任何人都能删别人的单
@DeleteMapping("/orders/{id}")
public void delete(@PathVariable Long id) {
    if (!currentUser().isAdmin()) {
        throw new IllegalStateException("no permission");
    }
    orderService.removeById(id);
}

// ✓ 功能权限声明式，数据权限随查询生效
@DeleteMapping("/orders/{id}")
@PreAuthorize("hasAuthority('order:delete')")
public void delete(@PathVariable Long id) {
    orderService.deleteOwned(id);   // 归属条件并进查询，不是查完再 if
}
```

- **请求体里的身份与归属字段一律不可信**：`update(@RequestBody Order order)` 直接采用入参的 `id` / 组织字段，是水平越权最常见的成因——归属从服务端上下文取，不从不透明的客户端字段取。
- **归属查不到时按「这条数据不存在」返回**，不区分「存在但你不能动」（具体状态码是接口契约的事）。

### 模块与依赖

- **先横向切域，再纵向分层**：顶层 Maven 模块按**业务域 / 能力域**切（每个域内部自己用上面的包结构），不要按层切模块（`xxx-web` / `xxx-service` / `xxx-dao` 各一个模块）——按层切会把一个业务域的改动拆到三个模块里去评审。
- **契约独立发布是另一根轴，与分层无关**：只有出现外部消费方（上游按 GAV 依赖、开放平台、独立 SDK）时，才把 `dto` 抽成 `client` / `api` 模块单独发布，且只放接口与数据载体、不带框架依赖、不外泄实现类型。没有就留在 `dto/`。注意 `client` 这个名字留给对外发布，别拿来当出站包名。
- **依赖单向、无环**：入口 → 编排 → 出站；域模块之间不直接依赖，要么依赖对方的 `client` 契约，要么走消息。
- **分层由测试守住，不靠口头约定**：环依赖用 `maven-enforcer-plugin` 卡；依赖方向与对象串层用 ArchUnit 写成测试（A 档至少卡环依赖 + 入口不直连 `dal`；B 档加「`domain` 不许 import 存储 / 远程技术类型」）。规则与示例见 [references/enforcing-layers.md](references/enforcing-layers.md)。

## Quick Start：给一个 Java 业务模块定结构

- [ ] Step 1: **定规模**——按下面的表选「单模块包分层」还是「拆模块」
- [ ] Step 2: **判档位**——数领域层信号，命中 ≥2 走 B 档，否则 A 档，并在模块说明里写下选了哪档、依据是什么
- [ ] Step 3: **落包**——照下面的模板建包；已有目录就对照找差异，别平行开第二个同职责包名
- [ ] Step 4: **写守护测试**——ArchUnit 用例 + enforcer 规则先落地，再写业务代码
- [ ] Step 5: **搬包时同步引用**——包名还藏在字符串里、编译器查不到：`@MapperScan`、`@ComponentScan` 的 basePackages、yml / XML 的 `typeAliasesPackage` 与 `mapperLocations`、覆盖率工具的 per-package excludes、按包的日志级别；**grep 旧包名扫全仓**才算改完
- [ ] Step 6: **验证**——跑项目的完整构建（`./mvnw clean install` 或等价命令）绿了再收

规模档（决定横向要不要拆模块）：

| 情形 | 建议 |
|---|---|
| 单体、小团队（< 5 人）、无外部消费方 | 单 Maven 模块 + 包分层，别拆——模块边界现在买不到东西 |
| 中型、多业务域 | 按业务域拆模块，域内用包分层；公共技术骨架才下沉 |
| 平台 / 中台型，有外部接入方 | 按能力域拆，**契约模块（`api` / `client`）与内核下沉强制**，域之间只走契约或事件 |

单模块包模板：

```
{basePackage}.{module}
+-- {App}Application.java   # 启动类（多模块时放 start 模块）
+-- web/                    # HTTP 入口 + 响应对象
+-- job/                    # 定时任务入口
+-- listener/               # 消息消费入口（只消费；发送在 remote/）
+-- service/                # 用例编排
+-- domain/                 # 可选（B 档）：带行为的模型 + 端口接口
+-- dal/                    # 出站 · 存储
+   +-- database/           # mapper / repository 实现（扫描注解指向这里）
+   +-- cache/
+-- remote/                 # 出站 · 非存储：三方客户端、消息发送（每个外部系统一个子包）
+-- entity/                 # A 档：表映射对象（B 档时带行为的进 domain/）
+-- dto/                    # 跨边界传输对象（要对外发布时抽成 client 模块）
+-- config/  constant/  util/   # constant/ 只放跨模块共享的，枚举跟所描述的实体同包
```

## 产出前自检清单

- [ ] 每个类都能归进「入口 / 编排 / 出站」三种角色之一
- [ ] 出站只有两个名字：存储进 `dal/`、非存储进 `remote/`；没有并存的 `manager/` / `integration/` / 第二个技术层名
- [ ] 入口按协议分包（`web` / `job` / `listener`），没有为它们新建一个共同的 adapter 层
- [ ] 没有跨角色调用（入口未直连 `dal` / `remote`；编排是唯一入口收口处）
- [ ] 档位判据写过（信号计数），全模块只用一档，没有混用
- [ ] 上 B 档时：端口定义在 `domain/`、实现在 `dal/` 或 `remote/`，`domain/` 不 import 存储与远程技术类型
- [ ] 每种对象都指得出它挡住的真实差异，说不出就合并（无 `PO` / `Entity` 双份、无字段一一对应的 `VO`）
- [ ] `domain/`（若存在）只有带行为的东西，没有空包与载体收纳
- [ ] 包名段只用小写字母和数字（无驼峰、无下划线、无中划线），段不以数字开头
- [ ] 枚举与它描述的东西同包，`constant/` 里只有确实跨模块共享的，没有一个 `CommonConstants`
- [ ] 格式校验在入口层，功能权限是声明式切面，数据权限与业务规则在编排层——没有把归属判定写进 Controller
- [ ] 顶层模块按业务域 / 能力域切，不是按层切
- [ ] 契约模块只在有外部消费方时才建，且不含实现类型与框架依赖
- [ ] 环依赖与依赖方向有测试守着（enforcer + ArchUnit），且测试在当前构建里会跑
- [ ] 旧包名在字符串里也清干净（`@MapperScan` / yml / XML / 覆盖率 excludes），项目根 `AGENTS.md` / `CLAUDE.md` 与 README 的结构说明已同步

## 索引

| 需要 | 加载文件 |
|---|---|
| 横向拆模块、契约与内核下沉、域间依赖规则、二方库 GAV 与版本、多模块布局 | [references/module-splitting.md](references/module-splitting.md) |
| 把分层变成可执行校验：enforcer 规则、ArchUnit 用例（分档给现成规则）、CI 接法 | [references/enforcing-layers.md](references/enforcing-layers.md) |

## 与其它 skill 的边界

| 这件事 | 归谁 |
|---|---|
| 类归属哪个包、层与模块怎么分、出站/入口的组织、SPI 实现落点（本 skill） | 本 skill |
| 类 / 方法 / 字段取名、注释、日志、异常写法、`Optional` 与 null 注解 | `java-style`（本仓库内） |
| 字面量该不该提成枚举 / 常量（写法） | `java-style`（本仓库内）；提出来之后落哪个包归本 skill |
| 越权与校验失败返回什么状态码、错误体 | `rest-api-standards`（本仓库内） |
| HTTP 接口的出入参形态、错误体、分页与状态码 | `rest-api-standards`（本仓库内） |
| 表与字段命名、索引、DDL、多方言脚本 | `database-design-standards`（本仓库内） |
| 依赖版本冲突、自动配置没生效一类的运行时行为 | `java-runtime-pitfalls`（本仓库内） |
