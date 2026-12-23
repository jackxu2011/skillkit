---
name: java-runtime-pitfalls
description: Java 运行时陷阱速查（Spring / JVM / MySQL / MyBatis-Plus），每条按「症状 → 原因 → 修复」写，覆盖注解静默失效（事务·AOP·异步·缓存·调度）、Bean 生命周期与注入时序、配置与自动配置的装配优先级、并发与集合误用、equals/hashCode 契约、OOM 与 GC、索引失效与锁、持久层行为（字段没更新、审计不自动填、分页被忽略、逻辑删除撞唯一约束）、Jackson 序列化（Long 精度、时间格式与时区）。Use when 排查「代码看着对、行为不对」：注解没生效、事务不回滚、注入进来是 null、改了配置没反应或值被别处盖掉、数据没落库或删掉后建不回来、异步与定时任务没按预期执行（仍同步、互相排队、上下文丢失）、线程池打满或死锁、内存一直涨、启动即崩、升级依赖后起不来、返回的数值不对或时间差一年、三目表达式抛 NPE、SQL 没走索引、分页参数被忽略；用户只报现象、连「事务」「序列化」「自动配置」都没提时也算。不覆盖：代码该怎么写的规约（命名、集合与并发用法、日志规约）→ 编码规范类 skill；框架类的方法签名与源码事实 → 对应库官方文档；前端、移动端、非 JVM 语言。
metadata:
  version: "1.0.0"
---

# Java 运行时陷阱 (Java Runtime Pitfalls)

**收录的是「运行时为什么不工作」**——代码写得不算错、行为却不符合预期，而且通常**不报错**，或报错点离真正原因很远。规约怎么写、API 签名是什么，都不在本库。

## 硬约束

- **只读命中的那一个 reference** —— 按下面的索引选文件；同时读三四个文件会把上下文占满，反而不去看用户的代码。索引里没有匹配项就直说「本库没收录」，**不要凭通用知识编一条**。
- **结论必须落回用户的代码** —— reference 给的是机制与通用形态，交付时要指出「你的哪一行对应哪条」并给出取证方式（断点位置 / 一行命令 / 一个日志）。只复述文档不算排查完。
- **先证明没生效，再解释为什么** —— 本库大半的坑是静默失效。先用证据确认链路断在哪一环（代理被绕过？属性源被顶掉？拦截器没注册？值在进 Java 之前就错了？），**不要用「加个配置试试」代替定位**。
- **版本相关的结论必须标版本** —— 依赖 Spring Boot / JDK / MyBatis-Plus 版本才成立的判断，写成「Boot 3.2 之前……」这种带版本的形式；没标版本的按与版本无关读。
- **别把不同层的错交给序列化去修** —— 数据在数据库或 JDBC 层就错了，改 Jackson 只会把错挪个位置（见 `references/json-serialization.md` §3 的分层判据）。
- **只收已复现的坑** —— 新增条目要有能复现的现象（代码 / 配置 + 报错关键行）。传闻、「据说」、从外部手册抄来的规约条目一律不收；**不要引用外部手册的条目编号**（版本漂移、离线读不到）。
- **本库单独可用** —— 正文不写「去调用 / 参见某个 skill」，也不依赖别处的判定表，判据一律就地写全。判定方法：**把那条引用删掉，本库还答得出吗？** 答不出就补内容。文末的边界表只声明归属。

## Quick Start：一次排查怎么走

- [ ] **Step 1 收症状** —— 现象原话（不生效 / 没回滚 / 是 null / 启动崩 / 返回值不对）、涉及的注解或组件、**框架与 JDK 版本**、报错栈（有栈就看栈顶往下第一行业务代码）。
- [ ] **Step 2 选文件** —— 对着索引只开一个 reference；两个都像时，先读更贴近「报错落点」的那个。
- [ ] **Step 3 取证** —— 按该文件末尾的「自检清单」在用户代码里逐条判定，用 Read / Grep 自己查，**不要反问用户「你是不是……」**。
- [ ] **Step 4 给结论** —— 机制 + 具体哪一行 + 修复（reference 里按推荐度排序的，取第一条**当前可行**的；选不了第一条就说明为什么）。
- [ ] **Step 5 自检** —— 结论能不能被一条命令、一个断点或一个最小测试验证？不能就回到 Step 3 继续查。

## 索引（左列 = 用户会说的症状）

| 需要 | 加载文件 |
|---|---|
| 注解标了却没生效 / 同类自调用 / `private`·`final`·`static` 方法上的注解 / 对象是自己 `new` 的 / 注入实现类报类型不符 / 多个切面先后不可控 | [references/spring-aop-proxy.md](references/spring-aop-proxy.md) |
| 事务没回滚 / checked 异常不回滚 / 异常被 catch 吞了 / `REQUIRES_NEW` 与 `NESTED` 分不清 / 只读事务里写库 / `timeout` 设了不管用 / 批量导入撑爆事务 / 跨数据源各回各家 | [references/spring-transaction.md](references/spring-transaction.md) |
| 构造器里 `@Value`·`@Autowired` 是 null / `@PostConstruct` 时序 / 启动任务该放哪个钩子 / prototype 注入单例只创建一次 / 要用别的 Bean 初始化好的数据 / `@Value` 标在 static 上 | [references/spring-lifecycle.md](references/spring-lifecycle.md) |
| `@ConfigurationProperties` 全是默认值 / `@Value` 读不到 / profile 没切换 / 改了配置不生效 / `spring.config.import` 的值反过来盖掉本文件 / List 追加变成整体覆盖 / 单测里字段是 null | [references/spring-config.md](references/spring-config.md) |
| `@Async` 用的什么线程池 / 高并发下内存暴涨 / 异步任务抛异常没人知道 / `ThreadLocal`·MDC·SecurityContext 跨线程丢失 / 异步方法里没有事务 / `CompletableFuture` 默认池 / `.get()` 不返回 / `@Scheduled` 任务互相排队 | [references/spring-async.md](references/spring-async.md) |
| 启动报 `BeanCurrentlyInCreationException` / 升到 Boot 2.6+ 突然禁止循环依赖 / `@Lazy` 顶一下 / `@Configuration` 里 `@Bean` 方法互调却每次是新对象 | [references/spring-circular-dependency.md](references/spring-circular-dependency.md) |
| 升级依赖后启动即 `NoClassDefFoundError` / 没用某个库却报它的类缺失 / 崩栈落在 `getDeclaredMethods` / 自动配置该退避却没退避 / `spring.autoconfigure.exclude` 写了不生效（被测试属性顶掉） | [references/spring-autoconfiguration.md](references/spring-autoconfiguration.md) |
| `HashMap` 并发丢数据 / 死循环占满 CPU / `ConcurrentHashMap` 的 `containsKey + put` / `ThreadLocal` 泄漏 / DCL 单例 / `volatile` 计数照丢 / `synchronized` 锁不住 / 线程池堆任务不拒绝 / `Future.get()` 卡死 | [references/java-concurrency.md](references/java-concurrency.md) |
| `ConcurrentModificationException` / foreach 里删元素 / `Arrays.asList`·`List.of` 改不动 / `subList` 之后报错 / `Collectors.toMap` 重复 key 或 NPE / `Stream.toList()` 返回的不能改 / enum 当 key | [references/java-collection.md](references/java-collection.md) |
| `HashSet.contains` 是 false / 相同对象被重复存 / `@Data` 没比父类字段 / 改过字段后从 Set 里删不掉 / `Long` 用 `==` 比 / `TreeSet` 把数据当重复吃了 / 一行明明判了空的三目抛 NPE / 包装与基本类型混用 | [references/java-equals-hashcode.md](references/java-equals-hashcode.md) |
| OOM（heap / Metaspace / Direct buffer）/ RSS 远高于 `-Xmx` / Full GC 频繁 / 容器里被 OOMKilled 但堆没满 / GC 怎么选 / 启动慢 / `unable to create new native thread` | [references/jvm-memory.md](references/jvm-memory.md) |
| 有索引却全表扫 / 函数包住列 / 字符串列传了数字 / 联合索引顺序 / `LIKE '%x'` / `OR` 之后索引没用了 / 大 offset 分页慢 / `UPDATE` 锁等待或死锁 / 隔离级别 RR 还是 RC | [references/mysql-pitfalls.md](references/mysql-pitfalls.md) |
| 逻辑删除后同名建不回来 / `updateById` 某字段没更新 / 条件传 null 反而查不到 / `or()` 的优先级 / 审计字段没自动填 / 分页参数被忽略 / `selectBatchIds` 返回顺序 / 主键策略选错 | [references/mybatis-plus.md](references/mybatis-plus.md) |
| 前端拿到的 ID 末尾变 0 / 雪花 ID 精度丢失 / 时间是数组或差 8 小时 / 元旦前后的日期差一整年 / `@JsonFormat` 越改越歪 / 实体双向引用 `StackOverflowError` / 金额输出成 `1E+2` / 前端多传一个字段就报错 / `@JsonIgnore` 加了没用 | [references/json-serialization.md](references/json-serialization.md) |

## 产出前自检

**给排查结论时**
- [ ] 只加载了一个 reference，且结论指到了用户代码的具体行（不是「大概是 AOP 问题」）
- [ ] 有取证方式：一个断点位置 / 一条命令 / 一处日志，用户能自己验
- [ ] 版本相关的判断都带了版本号
- [ ] 修复方案取的是该文件里推荐度最高那条；换了别的就说明了原因

**新增陷阱条目时**
- [ ] 现象是自己复现过的，贴了报错关键行或最小代码
- [ ] 条目五段齐全（症状 / 现象 / 原因 / 修复 / 注意），小标题用症状口径
- [ ] 索引表加了对应症状关键词，该文件的「自检清单」同步了一条
- [ ] 正文没有跨 skill 的调用指令（只有文末边界表声明归属）、没引外部手册的条目号

## 条目格式

`references/` 里每条陷阱固定这个结构（写新条目照抄，缺项就删该行，不要改名）：

```markdown
## N. <症状，用用户会说的措辞>

**症状**：<看到的现象 / 报错关键行>
**现象**：<最小可复现代码或配置>        ← 与症状不重复时才单列
**原因**：<机制，说清为什么它静默出错>
**修复**：<按推荐度排序，1 是首选；能给判据就给判据>
**注意**：<版本差异 / 反例 / 为什么别选另一条>   ← 可选
```

每个文件末尾固定一节 `## 自检清单`，条目写成「是不是……？→ 怎么办」，让它既能当排查顺序也能当收口检查。**改正文时索引行的症状关键词要同步**。

## 添加新陷阱

1. 先确认它属于「运行时行为不符合预期」，不属于规约或 API 事实——否则不归本库。
2. 归到已有分类文件；确实没有该主题才新建 `references/<topic>.md`（文件名小写连字符，**不在 `references/` 下再套目录**）。
3. 按上面的条目格式写，**现象必须是自己复现过的**（贴报错关键行或最小代码）。
4. 在索引表加或补一行症状关键词，中文口语优先，覆盖「用户不知道原因时会怎么说」。
5. 该文件的「自检清单」同步加一条。

## 与其它 skill 的边界

下表**只声明归属**：本库正文自带完成排查所需的全部判据，不要求你先加载谁，也不假设你装了谁。要同时用几个 skill，由派发方（子代理的 brief）安排。

| 这类事 | 归哪一类能力 |
|---|---|
| 运行时行为为什么不正确（本库） | 本 skill |
| 代码该怎么写：命名、集合与并发的用法规约、日志与异常规约 | `java-style`（本仓库内） |
| 表与字段怎么命名、索引与 DDL 规范 | `database-design-standards`（本仓库内） |
| 某个框架类的方法签名、字段、版本差异等事实 | 对应库的官方文档 / Javadoc 类 skill |
| 某公司二方框架的接入方式与自带注解 | 该框架的接入文档，**不写进本库**（本库要随仓库分发到别的项目） |

与外部规约手册（如阿里 Java 开发手册）重叠的条目，本库只保留「症状 → 原因 → 修复」的增量，**不复述规约、不标注手册里的条目号**。
