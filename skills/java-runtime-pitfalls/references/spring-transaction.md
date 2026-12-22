# Spring 事务陷阱

> 前置：事务注解失效（self-invocation / private / final）见 [spring-aop-proxy.md](spring-aop-proxy.md)。本篇只讲注解**有效**但行为不符合预期的场景。

## 1. checked 异常不会回滚

**症状**：方法抛 `IOException` / `SQLException` / 自定义业务异常，事务**没有回滚**。

**现象**：

```java
@Transactional
public void save() {
    orderMapper.insert(order);
    throw new IOException("boom");  // ❌ 不回滚
}
```

**原因**：`@Transactional` **默认只对 `RuntimeException` 和 `Error` 回滚**。checked 异常（`Exception` 的非 RuntimeException 子类）默认不回滚，遵循 EJB 历史规约。

**修复**：显式声明 `rollbackFor`：

```java
@Transactional(rollbackFor = Exception.class)  // ✅ 覆盖所有异常
```

**团队规约建议**：所有 `@Transactional` 一律写 `rollbackFor = Exception.class`，避免任何遗漏。

## 2. 异常被 try-catch 吞掉

**症状**：方法内部有 try-catch，事务**没有回滚**，且没有抛出异常。

**现象**：

```java
@Transactional(rollbackFor = Exception.class)
public void save() {
    try {
        orderMapper.insert(order);
        riskyCall();
    } catch (Exception e) {
        log.error("failed", e);  // ❌ 异常被吃掉，事务正常提交
    }
}
```

**原因**：Spring 通过捕获方法**抛出的**异常触发回滚。catch 之后没有 rethrow，AOP 看到的是"方法正常返回"。

**修复**（三选一）：

1. **rethrow**：`catch` 后 `throw new BizException(...)` 或 `throw e;`
2. **手动标记回滚**：`TransactionAspectSupport.currentTransactionStatus().setRollbackOnly();`
3. **拆方法**：把 try-catch 拆到事务方法外层调用。

## 3. `REQUIRES_NEW` 不是嵌套，而是独立事务

**症状**：内层 `REQUIRES_NEW` 方法回滚，外层主事务**仍提交**（或反之），出现数据不一致。

**现象**：

```java
@Transactional
public void outer() {
    orderMapper.insert(a);
    self.inner();  // REQUIRES_NEW
    orderMapper.insert(b);
}

@Transactional(propagation = REQUIRES_NEW, rollbackFor = Exception.class)
public void inner() {
    logMapper.insert(log);
    throw new RuntimeException();  // inner 回滚，但 outer 抛上去也会回滚 a 和 b
}
```

**原因**：

- `REQUIRED`（默认）：加入已有事务，**同生共死**。
- `REQUIRES_NEW`：**挂起**当前事务，新开一个独立物理事务。两者互不影响——但如果内层异常**传播到外层**，外层照样回滚。
- `NESTED`：基于 savepoint 的真正"嵌套"，内层回滚不影响外层，但底层 JDBC 必须支持。

**修复**：

- 要"日志/审计独立提交不受主事务影响" → `REQUIRES_NEW` + 内层方法**自己 try-catch 不抛出**。
- 要"主流程出错才回滚所有" → 用默认 `REQUIRED`。

## 4. 只读事务里写库

**症状**：方法标了 `@Transactional(readOnly = true)` 仍能写库（看似正常），但在主从分离场景下数据写到了从库 / 或者抛 `Connection is read-only`。

**原因**：`readOnly = true` 是给 ORM 和数据源的**优化提示**：

- Hibernate 会跳过脏检查；MyBatis 不强制。
- 配置主从分离时（如 ShardingSphere），`readOnly` 会被路由到**从库**，写操作要么失败要么写错地方。

**修复**：查询方法用 `readOnly = true`，写方法**不要**加 `readOnly`，或显式 `readOnly = false`。

## 5. 事务超时不覆盖外部调用

**症状**：`@Transactional(timeout = 5)` 设置 5 秒超时，方法实际跑了 30 秒也没超时。

**原因**：Spring 事务超时是 **JDBC Statement 级别**的——遍历 SQL 语句时检查累计时间，决定下一条 SQL 是否还能执行。超时**不会中断**正在执行的 SQL，更不会中断 HTTP / RPC / Redis 调用。

**修复**：

- 长 HTTP/RPC 调用**不要放在事务里**——拆出去先做完，再开短事务写库。
- 数据库长查询用 SQL 层的 `MAX_EXECUTION_TIME` hint（MySQL 5.7.4+）。

## 6. 循环里开大事务

**症状**：处理几万条数据，一个 `@Transactional` 方法循环里逐条 insert，**事务超时** / 锁表 / 内存暴涨。

**修复**：

```java
// ❌ 一个大事务，万条都装在内存里，回滚日志巨大
@Transactional
public void importAll(List<Item> items) {
    for (Item item : items) mapper.insert(item);
}

// ✅ 分批，每批一个事务
public void importAll(List<Item> items) {
    Lists.partition(items, 500).forEach(batch -> self.importBatch(batch));
}

@Transactional(rollbackFor = Exception.class)
public void importBatch(List<Item> batch) {
    mapper.insertBatch(batch);  // 批量 SQL，不是循环
}
```

> 上面必须写 `self.importBatch(...)`：换成 `this.` 就又掉回自调用坑，**批内每条各自的事务会整体失效**（外层方法上没有事务）。`self` 怎么来见 [spring-aop-proxy.md](spring-aop-proxy.md) §1 修复 2。

## 7. 多数据源事务不串联

**症状**：业务跨两个数据源，A 库写成功后 B 库写失败，**A 库不会回滚**。

**原因**：`@Transactional` 默认绑定**一个** `DataSource` / `TransactionManager`。跨数据源需要 JTA / Seata 等分布式事务方案。

**修复**：

- 业务上能避免跨库就避免。
- 真要跨库 → 引入 Seata（AT/TCC/SAGA）或改成最终一致性（本地消息表 / MQ 事务消息）。

## 自检清单

事务行为异常先按这个顺序排查：

- [ ] 异常类型是不是 checked？没写 `rollbackFor = Exception.class`？
- [ ] 异常是不是被 try-catch 吃了？
- [ ] 注解到底有没有生效？（参考 [spring-aop-proxy.md](spring-aop-proxy.md) 自检清单）
- [ ] 传播行为是不是用错了？（`REQUIRES_NEW` ≠ NESTED）
- [ ] 事务方法里有没有长 HTTP/RPC 调用？
- [ ] 是不是跨数据源了？
