# Java 并发陷阱

## 1. `HashMap` 并发死循环（JDK 7） / 数据丢失（JDK 8+）

**症状**：

- JDK 7：多线程 `put` 触发 resize，链表形成环，后续 `get` **死循环占满 CPU**。
- JDK 8+：死循环修了，但仍可能丢数据、size 不准。

**原因**：`HashMap` 不是线程安全的。

**修复**：

- 并发场景一律用 `ConcurrentHashMap`。
- 只读场景可用 `Map.copyOf(...)` / `Collections.unmodifiableMap(...)`。
- `Hashtable` / `Collections.synchronizedMap` 全表锁，性能差，**不推荐**。

## 2. `ConcurrentHashMap` 的复合操作不是原子的

**症状**：

```java
if (!map.containsKey(k)) {
    map.put(k, v);  // ❌ 两步之间可能被其他线程插入
}
```

**修复**：用原子复合方法：

```java
map.putIfAbsent(k, v);
map.computeIfAbsent(k, key -> compute(key));
map.merge(k, v, Integer::sum);
```

**注意**：`computeIfAbsent` 的 mapping function 内**不能再访问当前 key 所在的 bin**——会死锁（JDK 8 的已知 bug，JDK 9+ 抛异常）。

## 3. `ThreadLocal` 内存泄漏

**症状**：使用 `ThreadLocal` 的应用长时间运行后 OOM，堆里大量 `ThreadLocal$Entry`。

**原因**：

- `ThreadLocal` key 是弱引用，可以被 GC；
- 但 **value 是强引用**，挂在 `Thread.threadLocals` map 里。
- 在线程池场景下，线程不死，`threadLocals` 不清理。

**修复**：

- 用完**立刻 `remove()`**，放在 `finally` 块：

  ```java
  ThreadLocal<X> tl = new ThreadLocal<>();
  try {
      tl.set(x);
      ...
  } finally {
      tl.remove();
  }
  ```

- 拦截器 / 切面里通过 `ThreadLocal` 传递上下文的，请求结束时务必清理。

## 4. double-checked locking 不加 `volatile` 至今仍是错的

**症状**：经典单例模式不加 `volatile`：

```java
private static Singleton instance;
public static Singleton get() {
    if (instance == null) {
        synchronized (Singleton.class) {
            if (instance == null) {
                instance = new Singleton();  // ❌ 非原子，可能拿到半构造对象
            }
        }
    }
    return instance;
}
```

**原因**：`new` 不是原子操作——分为"分配内存→初始化→赋值给 instance"三步，JVM 可能重排序。其他线程在第一次 `if` 中可能拿到**尚未初始化完**的对象。

> JDK 5 的 JSR-133 修的是「没有 `volatile` 时读不到最新引用」，**没有**让不加 `volatile` 的 DCL 变正确。别把「JDK 5 之后内存模型修好了」读成「DCL 可以放心写了」。

**修复**：

- 加 `volatile`：`private static volatile Singleton instance;`
- 或用**静态内部类**（推荐，最优雅）：

  ```java
  public class Singleton {
      private Singleton() {}
      private static class Holder { static final Singleton INSTANCE = new Singleton(); }
      public static Singleton get() { return Holder.INSTANCE; }
  }
  ```

## 5. `synchronized` 锁错对象

**症状**：

```java
public void inc(Integer tenantId) {
    synchronized (Integer.valueOf(tenantId)) {   // ❌ 锁对象可能每次都不是同一个
        ...
    }
}
```

**原因**：`Integer.valueOf` 只缓存 `-128 ~ 127`，取值一超出范围，每次装箱都是新对象，各线程锁各自的锁，**互斥完全没建立**——而且不报错，只是数据悄悄错。

**常见错锁**：

- 锁装箱类型 / 临时构造的对象（`new String(...)`、DTO、每次 `new` 的 key）：锁对象不唯一。字符串**字面量**相反——它全局唯一，于是跨业务互不相干的两段代码会莫名争锁，还会被常量池带到别的类。
- 锁 `this` 但 `this` 是 `prototype` Bean 或多实例：根本起不到互斥作用。
- 锁普通字段：字段被重新赋值后，锁就丢了。

**修复**：

- 锁**专用的、final、不可变**的对象：`private static final Object LOCK = new Object();`
- 单实例对象的方法级互斥可用 `synchronized` 修饰方法（锁 `this`）。

## 6. `volatile` 不保证复合操作原子性

**症状**：`volatile int counter; counter++;` 在多线程下计数丢失。

**原因**：`volatile` 只保证**可见性**和**禁止重排序**，不保证 `++` 的"读-改-写"原子性。

**修复**：用 `AtomicInteger` / `LongAdder`。高并发计数器用 `LongAdder` 性能远好于 `AtomicLong`（分段累加）。

## 7. `CompletableFuture.get()` 没设置超时

**症状**：依赖的下游服务卡死，业务线程被 `.get()` 永久阻塞。

**修复**：

```java
future.get(5, TimeUnit.SECONDS);     // ✅
future.orTimeout(5, TimeUnit.SECONDS);  // JDK 9+
```

## 8. 线程池满了不抛异常

**症状**：用 `Executors.newFixedThreadPool(10)` 提交大量任务，看似正常，实际任务堆积内存暴涨。

**原因**：`Executors.newFixedThreadPool` 内部用 **无界 LinkedBlockingQueue**，永远不会触发拒绝策略。

**修复**：用 `ThreadPoolExecutor` 显式配置**有界队列 + 拒绝策略**：

```java
new ThreadPoolExecutor(
    10, 50, 60, TimeUnit.SECONDS,
    new ArrayBlockingQueue<>(1000),  // ✅ 有界
    new ThreadFactoryBuilder().setNameFormat("biz-%d").build(),
    new ThreadPoolExecutor.CallerRunsPolicy()  // ✅ 满了让调用方自己执行
);
```

`Executors.newFixedThreadPool` / `newSingleThreadExecutor` 用无界队列，`newCachedThreadPool` 线程数上限是 `Integer.MAX_VALUE`——**三个都不要用来跑生产流量**，要池子就手写 `ThreadPoolExecutor` 把队列和上限说清楚。

## 9. `synchronized` + 锁升级的成本

JDK 6 后的 `synchronized` 经历**无锁 → 偏向锁 → 轻量级锁 → 重量级锁**升级。但**JDK 15 起偏向锁默认关闭**（[JEP 374](https://openjdk.org/jeps/374)），高竞争场景直接升级成重量级锁，性能下降。极高并发场景考虑 `ReentrantLock` / `StampedLock`。

## 自检清单

- [ ] 是不是用了 `HashMap` 当并发 Map？
- [ ] `ConcurrentHashMap` 的 `containsKey + put` 是不是被拆成两步？
- [ ] `ThreadLocal` 有没有 `finally { remove(); }`？
- [ ] 单例 DCL 加了 `volatile` 吗？或者直接用静态内部类
- [ ] `synchronized` 锁的是不是 final 对象？
- [ ] `volatile` 字段是不是在做 `++` / 复合更新？
- [ ] 线程池是不是用 `Executors` 工厂方法创建的？换 `ThreadPoolExecutor`
- [ ] `Future.get()` 设了超时吗？
