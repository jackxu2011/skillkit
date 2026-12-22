# Spring 异步与上下文传递陷阱

## 1. `@Async` 用了默认线程池——生产事故级别陷阱

**症状**：高并发下系统响应变慢、内存暴涨、最终 OOM。

**原因**：Boot 3.2 之前，容器里没有唯一的 `TaskExecutor` bean 时，`@Async` 落到 `SimpleAsyncTaskExecutor`——**每次调用新建线程**，不复用、不限流。

> Boot 3.2+ 默认改用 `applicationTaskExecutor`（`ThreadPoolTaskExecutor`），**但仍不是安全带**：默认 `coreSize=8`，`queueCapacity` 与 `maxPoolSize` 都是 `Integer.MAX_VALUE`，队列实际无界 → 慢任务照样把内存堆爆，只是故障形态从「线程数爆炸」变成「队列堆积、`maxPoolSize` 永远到不了」。**要边界必须自己配**，别指望升级版本解决。

**修复**：**永远显式配置线程池**：

```java
@Configuration
@EnableAsync
public class AsyncConfig implements AsyncConfigurer {
    @Override
    @Bean("taskExecutor")
    public Executor getAsyncExecutor() {
        ThreadPoolTaskExecutor ex = new ThreadPoolTaskExecutor();
        ex.setCorePoolSize(10);
        ex.setMaxPoolSize(50);
        ex.setQueueCapacity(500);
        ex.setThreadNamePrefix("async-");
        ex.setRejectedExecutionHandler(new ThreadPoolExecutor.CallerRunsPolicy());
        ex.initialize();
        return ex;
    }
}

// 使用时指定线程池：
@Async("taskExecutor")
public void doSth() { ... }
```

> 也可以只暴露一个 `@Bean("taskExecutor")`——容器里有**唯一**的 `TaskExecutor` 时 `@Async` 直接用它，不必实现 `AsyncConfigurer`；两者都在时以 `AsyncConfigurer` 为准。

不同业务用**不同线程池**，避免一个慢调用拖垮全部异步任务。

## 2. `@Async` 方法的返回值 / 异常处理

**症状**：

- 返回 `void` 的 `@Async` 方法抛了异常，没人知道。
- 返回 `CompletableFuture` 的 `@Async` 方法，`.get()` 后才发现异常。

**修复**：

- `void` 方法：实现 `AsyncUncaughtExceptionHandler`：

  ```java
  @Override
  public AsyncUncaughtExceptionHandler getAsyncUncaughtExceptionHandler() {
      return (ex, method, params) -> log.error("Async error in {}", method, ex);
  }
  ```

- 返回值：用 `CompletableFuture<T>` 而非 `Future<T>`，调用方 `.exceptionally(e -> ...)` 处理。

## 3. `ThreadLocal` 跨 `@Async` 丢失

**症状**：主线程设置了 `ThreadLocal`（如租户 ID、TraceId），异步方法里取出来是 null。

**原因**：`ThreadLocal` 顾名思义按线程隔离，新线程拿不到原线程的值。

**修复**：

| 场景 | 方案 |
|---|---|
| 用户态业务上下文 | 用 `transmittable-thread-local`（TTL），配合 `TtlExecutors.getTtlExecutor()` 包装线程池 |
| 日志 MDC | 用 `MDCContext`（slf4j 提供）或 TTL 方案 |
| Spring Security 上下文 | `SecurityContextHolder.setStrategyName(MODE_INHERITABLETHREADLOCAL)` 或用 `DelegatingSecurityContextExecutor` |
| Spring 请求上下文 | `RequestContextHolder.setRequestAttributes(attrs, true)` |

## 4. `@Transactional` 跨 `@Async` 不传播

**症状**：主线程开了事务，调用 `@Async` 方法，异步方法里**没有事务**（或在新事务里运行）。

**原因**：Spring 事务通过 `TransactionSynchronizationManager`（基于 `ThreadLocal`）管理，新线程拿不到事务上下文。

**修复**：

- 异步方法**自己**标 `@Transactional`，把它当独立事务对待。
- 异步方法**不能"加入"**主线程事务，这是物理限制，不是配置问题。
- 业务设计上避免"主事务还没提交，异步任务就读到数据"——异步任务通常在主事务**提交后**才执行：

  ```java
  TransactionSynchronizationManager.registerSynchronization(
      new TransactionSynchronization() {   // 5.3+ 直接实现接口；TransactionSynchronizationAdapter 已废弃、6.0 移除
          @Override public void afterCommit() { asyncService.fire(orderId); }
      }
  );
  ```

  或用 `@TransactionalEventListener(phase = AFTER_COMMIT)`。

## 5. `@Async` 配合事务：异步保存的数据查不到

**症状**：主线程方法里调用 `asyncService.save(x)`，紧接着读数据库查不到。

**原因**：`@Async` 立刻返回，异步任务可能还没执行完——查询时数据真还没落库。

**修复**：

- 业务上不要在"发起异步"后立刻读：异步本质就是"未来某个时间完成"。
- 真要等：用 `CompletableFuture` + `.get()`，但这就**失去了异步的意义**。
- 重新审视：如果调用方需要立刻读，那这步不应该异步。

## 6. `CompletableFuture` 默认线程池是 `ForkJoinPool.commonPool()`

**症状**：用 `CompletableFuture.supplyAsync(() -> ...)`（不指定 executor），高并发下任务堆积。

**原因**：默认走 JVM 共享的 `ForkJoinPool.commonPool()`——线程数 = CPU 核数 - 1，**全 JVM 共享**，被任何一个慢任务占满都会拖垮其它使用方。

**修复**：永远显式传 Executor：

```java
CompletableFuture.supplyAsync(() -> ..., myExecutor);
CompletableFuture.runAsync(() -> ..., myExecutor);
.thenApplyAsync(fn, myExecutor);   // ✅ 链式调用每一步都指定
```

## 7. Scheduled 任务串行执行

**症状**：`@Scheduled` 任务 A 执行慢，导致同样标 `@Scheduled` 的任务 B 也被延后。

**原因**：Spring 默认 `@Scheduled` 用**单线程**调度器（`ThreadPoolTaskScheduler` 默认 poolSize=1）。

**修复**：

```java
@Configuration
public class SchedulingConfig implements SchedulingConfigurer {
    @Override
    public void configureTasks(ScheduledTaskRegistrar registrar) {
        ThreadPoolTaskScheduler s = new ThreadPoolTaskScheduler();
        s.setPoolSize(10);
        s.setThreadNamePrefix("sched-");
        s.initialize();
        registrar.setTaskScheduler(s);
    }
}
```

或在 `application.yml`：

```yaml
spring:
  task:
    scheduling:
      pool:
        size: 10
```

## 自检清单

- [ ] `@Async` 有没有配线程池？
- [ ] 异步异常有没有兜底处理？
- [ ] 跨线程是不是有 `ThreadLocal` / 事务 / MDC / SecurityContext 需要透传？
- [ ] `CompletableFuture.xxxAsync` 有没有显式传 Executor？
- [ ] `@Scheduled` 有没有配多线程？
