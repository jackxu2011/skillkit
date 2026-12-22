# Spring 循环依赖陷阱

## 1. Spring 默认支持循环依赖——但只有部分场景

**Spring 三级缓存**解决 setter / 字段循环依赖：

```
singletonObjects   (成品) ←─ 第三级
earlySingletonObjects (半成品，已实例化未注入) ←─ 第二级
singletonFactories   (lambda 工厂) ←─ 第一级
```

- A 创建 → 提前曝光 ObjectFactory（一级）→ 注入 B
- B 创建 → 从一级拿到 A 的早期引用 → 注入 A 自己 → B 完成
- A 继续完成注入

**前提**：必须是 **setter / 字段注入**，且 Bean 是 singleton 范围。

## 2. 构造器循环依赖 → 启动失败

**症状**：

```
BeanCurrentlyInCreationException: Error creating bean with name 'a':
Requested bean is currently in creation: Is there an unresolvable circular reference?
```

**原因**：构造器注入要求"对方构造器完成的成品"，A 等 B、B 等 A，三级缓存无法救场。

**修复**（按推荐度）：

1. **拆类 / 重构**（首选）：循环依赖本身就是设计问题，引入第三方 C 承担共同职责。
2. **`@Lazy`**：在其中一方的构造器参数前加 `@Lazy`，Spring 注入代理对象，首次调用时才真正初始化对方：

   ```java
   @Service
   public class A {
       private final B b;
       public A(@Lazy B b) { this.b = b; }
   }
   ```

3. **改字段注入**：把其中一个改回 `@Resource` 字段注入（牺牲构造器注入的好处）。

## 3. Spring Boot 2.6+ 默认禁用循环依赖

**症状**：从 Spring Boot 2.5 升到 2.6+，启动报错：

```
Relying upon circular references is discouraged and they are prohibited by default.
```

**原因**：Spring Boot 2.6 起 `spring.main.allow-circular-references` 默认 `false`，强制要求消除循环依赖。

**修复**：

- **首选**：按官方建议**消除循环依赖**（拆类 / `@Lazy`）。
- **应急**：`spring.main.allow-circular-references: true`（不推荐，技术债）。

## 4. `@Async` / `@Transactional` + 字段循环依赖会失败

**症状**：A、B 互相字段注入，A 上有 `@Async` / `@Transactional`，启动报错或代理对象注入异常。

**原因**：

- AOP 代理在 Bean 初始化**最后阶段**生成。
- 但 A 的早期引用已经在三级缓存里被 B 持有——B 拿到的是 **A 的原始对象**而非代理。
- Spring 检测到这种"代理类型不一致"会抛 `BeanCurrentlyInCreationException`。

**修复**：

- 加 `@Lazy` 让 B 拿到代理；
- 或彻底拆类，消除循环。

## 5. `@Configuration` 类里方法互相调用

**症状**：`@Configuration` 类里 `@Bean` 方法互相调用，Spring 怎么保证返回的是同一个 singleton？

**原理**：`@Configuration` 类会被 CGLIB 代理——所有 `@Bean` 方法的内部调用走代理，**自动返回容器里的 singleton**：

```java
@Configuration
public class Conf {
    @Bean public A a() { return new A(b()); }   // ✅ b() 走代理，返回 singleton
    @Bean public B b() { return new B(); }
}
```

**陷阱**：如果标的是 `@Configuration(proxyBeanMethods = false)` 或 `@Component`，方法调用是**普通 Java 调用**，每次 new 一个新对象，配置就坏了。

**修复**：

- 普通配置类：用默认 `@Configuration`（即 `proxyBeanMethods = true`）。
- 性能敏感场景才用 `proxyBeanMethods = false`，此时方法间引用必须用**方法参数**：

  ```java
  @Configuration(proxyBeanMethods = false)
  public class Conf {
      @Bean public A a(B b) { return new A(b); }  // ✅ 由 Spring 注入 b
      @Bean public B b() { return new B(); }
  }
  ```

## 自检清单

- [ ] 启动报 `BeanCurrentlyInCreationException`？→ 改字段注入 / 加 `@Lazy` / 拆类
- [ ] Spring Boot ≥ 2.6 升级后启动失败？→ 消除循环，不要打开 `allow-circular-references`
- [ ] AOP 代理对象怎么也对不上？→ 加 `@Lazy` 或拆类
- [ ] `@Configuration` 类里 `@Bean` 方法互相调用了？→ 确保用默认 `proxyBeanMethods = true`
