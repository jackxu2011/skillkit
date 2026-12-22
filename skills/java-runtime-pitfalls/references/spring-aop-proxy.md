# Spring AOP 代理失效 (self-invocation 与相关陷阱)

Spring 的 `@Transactional` / `@Async` / `@Cacheable` / `@Retryable` / 自定义切面，**全部依赖 AOP 代理**。一旦调用绕过了代理对象，注解就完全不生效——而且**不会报错**，行为静默退化成普通方法调用。

## 1. self-invocation（自调用）

**症状**：同类里 A 方法调用 B 方法，B 上的 `@Transactional` / `@Async` / `@Cacheable` 不生效。

**现象**：

```java
@Service
public class OrderService {

    public void createOrder(Order order) {
        // ❌ this.save() 直接走原始对象，不经过代理 → @Transactional 不生效
        this.save(order);
    }

    @Transactional(rollbackFor = Exception.class)
    public void save(Order order) {
        orderMapper.insert(order);
        // 抛异常，不会回滚
        throw new RuntimeException("boom");
    }
}
```

**原因**：Spring AOP 通过**代理对象**拦截方法调用织入切面（JDK 动态代理 / CGLIB）。`this.save()` 是对**原始对象**的直接调用，根本不经过代理，切面自然不执行。

**修复**（按推荐度排序）：

1. **拆类**（首选，最干净）：把被注解的方法拆到另一个 Bean，通过依赖注入调用。

   ```java
   @Service
   @RequiredArgsConstructor
   public class OrderService {
       private final OrderTxService orderTxService;

       public void createOrder(Order order) {
           orderTxService.save(order);  // ✅ 走代理
       }
   }

   @Service
   public class OrderTxService {
       @Transactional(rollbackFor = Exception.class)
       public void save(Order order) { ... }
   }
   ```

2. **自注入**（次选，能用但有循环依赖味道）：

   ```java
   @Service
   public class OrderService {
       @Resource
       private OrderService self;  // Spring 4.3+ 允许自注入

       public void createOrder(Order order) {
           self.save(order);  // ✅
       }

       @Transactional(rollbackFor = Exception.class)
       public void save(Order order) { ... }
   }
   ```

3. **`AopContext.currentProxy()`**（不推荐，强耦合 Spring）：

   ```java
   // 启动类需加 @EnableAspectJAutoProxy(exposeProxy = true)
   ((OrderService) AopContext.currentProxy()).save(order);
   ```

4. **编程式事务**（绕开代理体系，最稳）：

   ```java
   @Resource private TransactionTemplate tx;

   public void createOrder(Order order) {
       tx.executeWithoutResult(status -> save(order));
   }
   ```

## 2. `private` / `final` / `static` 方法

**症状**：方法上加了 `@Transactional` 但不生效，调用方甚至在另一个 Bean。

**原因**：

- **`private`**：JDK 动态代理基于接口，CGLIB 基于继承——子类无法重写 `private` 方法，代理拦截不到。
- **`final`**：CGLIB 无法重写 `final` 方法/类，注解失效。
- **`static`**：属于类不属于实例，AOP 是实例级别的拦截，注解失效。

**修复**：把方法改成 `public` 非 `final` 非 `static` 的实例方法。**别指望框架替你报错**——较新版本的 Spring 会对 `@Transactional` 标在非 `public` 方法上给告警，但 `@Async` / `@Cacheable` 仍是静默失效，而且告警只在启动时打一次，很容易漏。

## 3. `@PostConstruct` 中调用注解方法

**症状**：`@PostConstruct` 里调用 `@Async` / `@Transactional` 方法，注解不生效。

**原因**：`@PostConstruct` 触发时机早于 AOP 后置处理器织入代理，**此时 `this` 还没被代理包装**，调用任何注解方法都走原始对象（Bean 生命周期各钩子的先后见 [spring-lifecycle.md](spring-lifecycle.md) §3）。

**修复**：把这段逻辑挪到容器就绪之后——`ApplicationRunner` / `@EventListener(ApplicationReadyEvent.class)`（选哪个看 [spring-lifecycle.md](spring-lifecycle.md) §3 的时序表）。**注入自身代理（修复 2）在这里救不了你**：`@PostConstruct` 执行时 `this` 仍是原始对象，只有从代理入口进来的调用才会被拦截。

## 4. 代理类型不一致导致注入失败

**症状**：启动报错 `BeanNotOfRequiredTypeException: ... expected single matching bean ... but found ...`，或注入字段是 `null`。

**原因**：当类实现了接口，Spring 默认用 **JDK 动态代理**——代理对象只实现接口、不继承实现类。如果用实现类类型注入，类型不匹配。

**修复**：

- 注入**接口类型**而非实现类（推荐）。
- 或强制 CGLIB：`@EnableAspectJAutoProxy(proxyTargetClass = true)`（Spring Boot 2.x 默认就是 CGLIB）。

## 5. 同一个切面对多个注解只匹配一次

**症状**：同时有 `@Transactional` 和自定义 `@Lock` 注解时，行为不符合预期。

**原因**：多个切面的执行顺序由 `@Order` / `Ordered` 决定，没显式声明时顺序不确定，可能导致"先开事务再加锁"或"先加锁再开事务"——后者会**事务结束后才释放锁**，可能引发数据可见性问题。

**修复**：所有自定义切面**显式声明 `@Order`**，把锁切面排在事务切面**外层**（`@Order` 值更小）：

```java
@Aspect
@Order(0)  // 锁在最外层：先获取锁 → 开事务 → 提交 → 释放锁
public class LockAspect { ... }
```

`@Transactional` 默认 `Ordered.LOWEST_PRECEDENCE`，可通过 `@EnableTransactionManagement(order = Ordered.LOWEST_PRECEDENCE - 1)` 调整。

## 自检清单

遇到"注解没生效"先按这个顺序排查：

- [ ] 方法是不是 `public` 非 `final` 非 `static`？
- [ ] 调用方在不在**别的 Bean** 里？（不在 → self-invocation）
- [ ] 是不是在 `@PostConstruct` / 构造器里调的？
- [ ] Bean 是不是真的被 Spring 管理？（被 `new` 出来的对象没有代理）
- [ ] 切面顺序对吗？（多个切面叠加时）
