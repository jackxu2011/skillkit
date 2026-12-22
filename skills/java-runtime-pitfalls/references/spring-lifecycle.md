# Spring Bean 生命周期陷阱

## 1. 构造器里读 `@Value` / `@Autowired` 字段是 null

**症状**：构造器里读 `@Value` 注入的字段或 `@Autowired` 字段，拿到 `null`。

**现象**：

```java
@Service
public class FooService {
    @Value("${app.name}")
    private String appName;

    @Autowired
    private BarService barService;

    public FooService() {
        log.info(appName);    // ❌ null
        barService.doSth();   // ❌ NPE
    }
}
```

**原因**：Spring 创建 Bean 的顺序是：

1. 调用构造器实例化
2. 字段/setter 注入（此时 `@Value` / `@Autowired` 才赋值）
3. `BeanPostProcessor` 前置处理
4. `@PostConstruct` / `InitializingBean.afterPropertiesSet`
5. `BeanPostProcessor` 后置处理（AOP 代理在这一步生成）

构造器执行时**字段还没注入**。

**修复**：

- **首选**：用**构造器注入**，所有依赖通过构造器参数传入：

  ```java
  @Service
  @RequiredArgsConstructor  // Lombok 自动生成构造器
  public class FooService {
      private final BarService barService;
      private final String appName;
      // 构造器里就能用
  }
  ```

  `@Value` 也能用在构造器参数上：`public FooService(@Value("${app.name}") String appName)`。

  > **用 Lombok 时要多一步**：`@RequiredArgsConstructor` 默认**不会**把字段上的 `@Value` 复制到生成的构造器参数上，于是 Spring 会把 `private final String appName` 当成一个要按类型找的 bean，报 `NoSuchBeanDefinitionException` 或注入到别的 String。修法是在 `lombok.config` 里加 `lombok.copyableAnnotations += org.springframework.beans.factory.annotation.Value`（`@Qualifier` 同理），或者老老实实手写构造器。

- 字段/setter 注入时，初始化逻辑放 `@PostConstruct`，**不要放构造器**。

## 2. `@PostConstruct` 调用 `@Async` / `@Transactional` 不生效

**症状**：在 `@PostConstruct` 里调用本类或刚注入的 Bean 上的 `@Async` / `@Transactional` 方法，注解失效。

**原因**（机制的权威处在本文件 §3 的时序表与 [spring-aop-proxy.md](spring-aop-proxy.md) §3）：`@PostConstruct` 在 AOP 后置处理**之前**触发——此时 `this` 还没被代理包装，调用任何注解方法都走原始对象。

**修复**：换成 `ApplicationRunner` / `CommandLineRunner` / `@EventListener(ApplicationReadyEvent.class)`，这些都在容器完全就绪后才触发：

```java
@Component
@RequiredArgsConstructor
public class Warmup {
    private final FooService fooService;

    @EventListener(ApplicationReadyEvent.class)
    public void onReady() {
        fooService.asyncMethod();  // ✅ 此时已经是代理对象
    }
}
```

## 3. `ApplicationRunner` / `CommandLineRunner` / `@PostConstruct` 时序

**症状**：依赖某 Bean 的初始化结果，但执行时数据还没准备好。

**触发时序**（早 → 晚）：

| 钩子 | 触发时机 | 适用场景 |
|---|---|---|
| 构造器参数 | Bean 实例化 | 简单字段赋值 |
| `@PostConstruct` / `InitializingBean` | 当前 Bean 注入完成 | **单 Bean 初始化**，不依赖其它 Bean 就绪 |
| `SmartInitializingSingleton.afterSingletonsInstantiated` | 所有单例 Bean 实例化后 | 需要拿到所有同类型 Bean |
| `ApplicationRunner` / `CommandLineRunner` | 容器 refresh 完成后 | 启动后跑一次任务，需要完整的 Spring 上下文 |
| `@EventListener(ApplicationReadyEvent.class)` | 同上，但更晚（embedded server 起来后） | 需要 HTTP 端口已监听 |
| `ContextRefreshedEvent` | 容器 refresh 时（含运行时 refresh） | 监听重启 |

**经验法则**：

- 写 Bean 自己的初始化 → `@PostConstruct`。
- 需要"等所有 Bean 就绪" → `ApplicationRunner`。
- 需要"等 HTTP 端口就绪"（如注册到注册中心后健康检查） → `@EventListener(ApplicationReadyEvent.class)`。

## 4. 单例 Bean 注入 prototype，prototype 只创建一次

**症状**：把 `@Scope("prototype")` Bean 注入到 singleton，每次用它都是同一个实例。

**原因**：依赖注入只在 singleton 创建时发生一次，注入后字段持有的就是那一个 prototype 实例。

**修复**（三选一）：

1. **`ObjectProvider` / `Provider`**（推荐）：

   ```java
   @Autowired
   private ObjectProvider<MyProto> protoProvider;

   public void use() {
       MyProto p = protoProvider.getObject();  // 每次新实例
   }
   ```

2. **`@Lookup`**：

   ```java
   @Lookup
   public MyProto getProto() { return null; }  // 方法体随便写，Spring 会替换
   ```

3. **`ApplicationContext.getBean`**（最差，强耦合）。

## 5. Bean 初始化顺序依赖

**症状**：A Bean 在 `@PostConstruct` 里用 B Bean 的数据，但 B 的 `@PostConstruct` 还没跑。

**原因**：**正常声明了依赖就不是问题**——A 注入 B 时，Spring 会先把 B 完整创建好（含 B 的 `@PostConstruct`）再交给 A。会撞上这个坑的只有三种写法：

- A 与 B **循环依赖**，A 拿到的是 B 的早期引用（B 还没跑完初始化）；
- B 以 **`@Lazy` 代理**注入，真正实例化推迟到首次调用，可能落在 A 的 `@PostConstruct` 之后；
- A **没有声明依赖**去拿 B：静态字段、事件、`Map<String, XxxService>` 收集、`ApplicationContext.getBean` —— Spring 无从知道先后。

**先分清是哪种，再决定要不要 `@DependsOn`**（它是给「第三种」兜底的，前两种应该按 [spring-circular-dependency.md](spring-circular-dependency.md) 处理）。

**修复**：

- 加 `@DependsOn("beanName")`：强制初始化顺序。
- 或把"等待数据"的逻辑移到 `ApplicationRunner`。
- 实质上**任何"启动后才能用"的状态**都应该放 `ApplicationRunner`，不要塞 `@PostConstruct`。

## 6. `@Value` 不支持静态字段

**症状**：`@Value` 标在 `static` 字段上，永远是 `null`。

**原因**：`@Value` 走实例字段注入，静态字段不参与。

**修复**：通过 setter 注入静态字段：

```java
public class Config {
    private static String apiKey;

    @Value("${api.key}")
    public void setApiKey(String v) {
        Config.apiKey = v;  // ✅
    }
}
```

更推荐：放进 `@ConfigurationProperties` 类，按实例注入用，别用静态。

## 自检清单

- [ ] 是不是在构造器里读字段？→ 改 `@PostConstruct` 或构造器注入
- [ ] `@PostConstruct` 里调了注解方法？→ 改 `ApplicationRunner`
- [ ] singleton 里注入 prototype？→ 用 `ObjectProvider`
- [ ] 启动时依赖另一个 Bean 的初始化数据？→ 用 `@DependsOn` 或挪到 `ApplicationRunner`
