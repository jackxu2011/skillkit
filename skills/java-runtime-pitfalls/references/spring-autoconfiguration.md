# Spring 自动配置与条件装配陷阱

## 1. 没引某个库，升级依赖后启动即 `NoClassDefFoundError`

**症状**：应用根本不用 Flyway（classpath 上没有 `flyway-core`），升级某个 starter 版本后所有 `@SpringBootTest` 起不来、应用启动即崩，报错类型与"配置"毫无关系：

```
NoClassDefFoundError: [Lorg/flywaydb/core/api/Location;
    at java.lang.Class.getDeclaredMethods0(Native Method)
    at org.springframework.util.ReflectionUtils.getDeclaredMethods
```

崩栈落在 `getDeclaredMethods`，说明是**读取某个类的全部方法签名**时解析不到参数 / 返回类型——不是某行代码真的调用了它。

**原因**：自动配置类的 `@ConditionalOnClass` 判了 **Spring Boot 自己的类型**，而不是那个可选三方库的类型。以某个自研 Flyway starter 的配置类为例，条件写成 `@ConditionalOnClass(FlywayConfigurationCustomizer.class)`：该接口由 Boot 提供，只要引入 Boot 就在，与是否用 Flyway 无关 → **条件恒真**，配置类被无条件装配。装配之后 Spring 要反射 `@Bean` 方法解析签名，签名里出现的 `Location[]` 才是第一次真正触碰 `flyway-core` 的地方，于是崩在一个"看起来跟条件无关"的栈上，`Location` 前面的 `[` 是数组描述符，别去找一个叫 `[Lorg...` 的类。

**判据**：条件要判**被关闭的那个依赖自己的类型**：

| 条件里写的类 | 效果 |
|---|---|
| 可选三方库的类型（`org.flywaydb.core.Flyway`） | 正确——不引该库即不装配 |
| Spring Boot 的类型（`FlywayConfigurationCustomizer`） | 恒真——Boot 在场就在 |
| 自己项目里恒在的类型 | 分两种：判"某个可选模块 / starter 在不在"（`@ConditionalOnClass(JjwtJwtDecoder)` 这种"有该 starter 才有这个类"）是有意设计，没错；拿恒在的业务类当可选依赖的开关，同样是恒真 |

**修复**（starter 侧，正例）：

```java
@AutoConfiguration(before = FlywayAutoConfiguration.class)
@ConditionalOnClass({Flyway.class, FlywayConfigurationCustomizer.class})  // org.flywaydb.core.Flyway，不是 core.api.Flyway
public class MyFlywayAutoConfiguration { ... }
```

- 对齐 Boot 官方 `FlywayAutoConfiguration` 的条件（它就是 `@ConditionalOnClass(Flyway.class)`），注意包名是 `org.flywaydb.core.Flyway`。
- **Boot 3 / 4 要一起判**：Boot 4 把 Flyway 自动配置拆进独立模块 `spring-boot-flyway`，于是两个方向都可能缺——只判 `Flyway.class`，在"有 `flyway-core`、没有 Boot 的 Flyway 模块"时退化成 `@Bean` 返回类型缺失；只判 Boot 的接口就是本条坑。两个都判才覆盖全。
- Boot 3 线上 Boot 的 flyway 类在 `spring-boot-autoconfigure` 里（恒在）→ 条件必真，任何不引 `flyway-core` 的应用都中招；Boot 4 线上 `spring-boot-flyway` 由 `spring-boot-starter-flyway` 带入且 compile 依赖 `flyway-core`，要撞坑得显式 exclude 掉 `flyway-core`。**同一个错条件，Boot 3 线必现、Boot 4 线看运气**，别拿 Boot 4 的实测结论给 Boot 3 线定级。

**怎么测**：写条件装配的 starter 必须有一条"可选依赖不在 classpath"的用例，`FilteredClassLoader` 就够，不需要单独的模块或 CI 环境：

```java
new ApplicationContextRunner()
    .withConfiguration(AutoConfigurations.of(MyFlywayAutoConfiguration.class))
    .withClassLoader(new FilteredClassLoader(Flyway.class))
    .run(context -> assertThat(context).doesNotHaveBean("flywayVendorCustomizer"));
```

把条件改回错写法时这条必红——它测的是装配与否，不是 `@Bean` 方法的逻辑。

**下游怎么止血**：根因要升级修好的 starter，但等不及时可以先把这个自动配置排掉——

- `spring.autoconfigure.exclude: <该自动配置类的全限定名>`
- 或主类上 `@SpringBootApplication(exclude = MyFlywayAutoConfiguration.class)`——编译期就生效，不会因为某个 profile 漏配而失效

排除是临时手段，**要落成一条待办跟着**，否则下次升级又会把它带回来（连带把坑一起带回来）。

注意优先级：`@SpringBootTest(properties = ...)` / `@TestPropertySource` 里的 `spring.autoconfigure.exclude` **顶掉 application.yml 里的那条**（测试属性源优先级高于配置文件）。测试上下文用主类构建时，写在 yml 里的排除在测试里不生效，`exclude` 得落到主类注解或测试属性上。某个具体二方 starter 的接入细节（版本、依赖、`locations` 按方言切）归该框架自己的文档，不在本篇——本库只留与框架无关的机制。

## 2. 条件判错时崩栈不在 `before =` / `after =` 上

**症状**：照着崩栈怀疑 `@AutoConfiguration(before = FlywayAutoConfiguration.class)` 引用了 classpath 上不存在的类。

**原因**：自动配置类的注解读取走 ASM 元数据（`MetadataReader` / `SimpleMetadataReader`），属性值是类名字符串、不加载类——`before` / `after` 指向缺失的类是安全的，`@ConditionalOnClass` 的判定同样靠名字探测才不会抛 `ClassNotFoundException`。真正加载类的是条件通过之后对 `@Bean` 方法的反射。

**修复**：不用动 `before` / `after`；把条件判对即可（见第 1 条）。看到 `getDeclaredMethods` 往栈顶方向找**条件恒真**的配置类。

## 自检清单

- [ ] 每个 `@ConditionalOnClass` 判的都是"要关掉的那个依赖自己的类型"，不是 Boot / 自己项目的恒在类型
- [ ] 跨 Boot 大版本维护的 starter，条件同时判三方库类型与 Boot 的模块类型
- [ ] 每个可选依赖配一条 `FilteredClassLoader` 退避用例，且改回错条件能跑红
- [ ] `spring-boot-autoconfigure` 里对三方库的引用是 `<optional>`，别让下游被动继承
