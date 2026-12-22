# MyBatis-Plus 陷阱

> 只收 MP 自身的行为坑。注解到底有没有生效 → [spring-aop-proxy.md](spring-aop-proxy.md)；生效了但事务行为不对 → [spring-transaction.md](spring-transaction.md)；主键 `Long` 返给前端的精度处理 → [json-serialization.md](json-serialization.md) §1。

## 1. 逻辑删除 + 唯一索引冲突

**症状**：

- 字段 `name` 有唯一索引，且启用了逻辑删除（`removed` 字段，0=未删除 / 1=已删除）。
- 用户 A 删除（`removed=1`），用户 B 重新注册同名 → 报 `Duplicate entry`。

**原因**：唯一索引不关心 `removed` 字段。

**修复**（三选一）：

1. **联合唯一索引**：把 `removed` 字段加入唯一索引：

   ```sql
   UNIQUE INDEX uk_name_removed (name, removed)
   ```

   但 `removed` 默认是 0/1，删两次同名仍冲突。需要把 `removed` 改成 **id 风格**（删除时填当前时间戳或 id），让每次删除值不同：

   ```sql
   -- removed: 0 表示未删除，否则填 id 或时间戳
   UNIQUE INDEX uk_name_removed (name, removed)
   ```

   注意这会**偏离**「统一字段 `removed` 用 TINYINT 0/1」这条常见约定——改成填 id / 时间戳后它不再是布尔值，所有按 `removed = 0` / `= 1` 写的查询与 mapper 都要跟着改。仅当唯一索引冲突确实避不开时使用，并在库表注释里写明原因。

2. **物理删除**：放弃逻辑删除，靠归档表保留历史。

3. **应用层校验**：先查 `WHERE name=? AND removed=0`，没有再插入——但有并发问题，需配合分布式锁。

## 2. `updateById` 没更新部分字段

**症状**：调用 `updateById(entity)`，发现 `null` 字段没有被更新成 null（数据库还是原值）。

**原因**：MyBatis-Plus 默认 `FieldStrategy.NOT_NULL`——`null` 字段不会出现在 UPDATE SQL 里。

**修复**：

```java
// 方案1：注解级别指定字段
@TableField(updateStrategy = FieldStrategy.IGNORED)
private String remark;   // 允许更新为 null

// 方案2：全局配置
mybatis-plus:
  global-config:
    db-config:
      update-strategy: ignored  // 慎用，所有字段都更新

// 方案3：用 UpdateWrapper 显式 set
new LambdaUpdateWrapper<User>()
    .set(User::getRemark, null)  // 显式 null
    .eq(User::getId, 1L);
```

## 3. `LambdaQueryWrapper` 字段名 typo / 漏写 `eq`

**症状**：

```java
new LambdaQueryWrapper<User>()
    .eq(User::getStatus, 1)
    .like(User::getName, "foo");
// 漏了某个条件 → 全表扫
```

**典型坑**：

- 条件值是 `null` 时 `.eq(field, null)` **既不报错、也不会变成 `IS NULL`**。MP 3.5.x 的 `AbstractWrapper.addCondition` 只看 `condition` 标志位、不看值，照样把 `#{...}`（绑定 `null`）拼进去，最终 SQL 是 `field = null`——MySQL 里恒为 `NULL`，**结果集直接空**。症状就是「条件传空反而什么都查不出来」。
- 想要「值为空就不拼这条」，必须用带 `condition` 的重载：

  ```java
  .eq(StringUtils.isNotBlank(name), User::getName, name)   // ✅ condition 为 false 时整条跳过
  ```
- 真想匹配 NULL 要显式 `.isNull(User::getName)`，别指望传 null 自动翻译。
- 可选条件多时，把它们收进一个小方法集中写 `condition` 重载，别散在业务里逐处记得——漏一处就是线上空结果。

## 4. 自动填充不触发

**症状**：实现了 `MetaObjectHandler`，但 `createdAt` / `updatedAt` 没自动填。

**常见原因**：

- Entity 字段没标 `@TableField(fill = FieldFill.INSERT)` / `FieldFill.INSERT_UPDATE`。
- 用 `update(Wrapper)` 或自定义 SQL 走的不是 MP 的内置 update 方法，**不会触发自动填充**。
- 业务代码手动给 `createdAt` / `updatedAt` 赋值——MP 的填充策略默认是 `STRICT`，已经有值就不覆盖。审计字段应该让框架填，**业务不要赋值**（具体二方框架的填充约定见其接入文档）。

**修复**：

```java
@TableField(fill = FieldFill.INSERT_UPDATE)
private LocalDateTime updatedAt;

// MetaObjectHandler
@Override
public void updateFill(MetaObject metaObject) {
    this.strictUpdateFill(metaObject, "updatedAt", LocalDateTime.class, LocalDateTime.now());
}
```

`UpdateWrapper`/`LambdaUpdateWrapper` 走 MP 内置 update，会触发；自己写的 `@Update` SQL 不会。

## 5. `selectBatchIds` 返回顺序不固定

**症状**：传入 `[3, 1, 2]`，返回的 List 顺序是 `[1, 2, 3]` 或随机。

**原因**：底层是 `WHERE id IN (3, 1, 2)`，MySQL 按主键顺序返回。

**修复**：

- 业务里别依赖返回顺序，用 `id → entity` 的 map：

  ```java
  Map<Long, User> map = userMapper.selectBatchIds(ids).stream()
      .collect(Collectors.toMap(User::getId, Function.identity()));
  ids.stream().map(map::get).toList();  // 按传入顺序还原
  ```

## 6. `LambdaQueryWrapper` 的 `or()` 优先级陷阱

**症状**：

```java
.eq(User::getStatus, 1).or().eq(User::getName, "foo").eq(User::getAge, 18)
```

期望 `status=1 OR (name='foo' AND age=18)`，实际是 `(status=1 OR name='foo') AND age=18`——因为 `or()` 只影响**紧邻**的下一个条件。

**修复**：用 lambda 把 OR 子句括起来：

```java
.eq(User::getStatus, 1)
.or(w -> w.eq(User::getName, "foo").eq(User::getAge, 18))
```

## 7. 主键策略选错导致分库分表混乱

| 策略 | 说明 | 适用 |
|---|---|---|
| `IdType.AUTO` | 数据库自增 | 单库单表 |
| `IdType.ASSIGN_ID` | 雪花算法（默认） | 分布式 / 分表 / 非自增数字主键 |
| `IdType.ASSIGN_UUID` | UUID / ULID | 字符串主键（推荐 ULID，性能更好） |
| `IdType.INPUT` | 手动赋值 | 业务自定义（如订单号） |
| `IdType.UUID` | 原生 UUID | 不推荐做主键（索引页分裂） |

> 通用选型：数据库自增列 → `AUTO`；非自增数字主键 → `ASSIGN_ID`；非自增字符串主键 → `ASSIGN_UUID`（要更好的索引局部性可自定义 `IdentifierGenerator` 发 ULID，比随机 UUID 的页分裂小）。项目里若框架已定死选型规则，按框架的来。

**陷阱**：

- 分库分表场景用了 `AUTO`，每个分片各自增，主键冲突。
- 默认 `ASSIGN_ID` 生成 `Long`，前端 JS 会丢精度——序列化侧的判据与写法见 [json-serialization.md](json-serialization.md) §1，别在两处各写一套。

## 8. 分页插件忘记装

**症状**：调用 `selectPage`，结果是**所有数据**，分页参数被忽略。

**原因**：没注册 `MybatisPlusInterceptor`。

**修复**：

```java
@Configuration
public class MybatisConfig {
    @Bean
    public MybatisPlusInterceptor mybatisPlusInterceptor() {
        MybatisPlusInterceptor i = new MybatisPlusInterceptor();
        i.addInnerInterceptor(new PaginationInnerInterceptor(DbType.MYSQL));
        return i;
    }
}
```

## 9. `@TableField(exist = false)` 与 SQL 解析

**症状**：实体里有非数据库字段（如关联对象、计算字段），调用 `insert` / `selectList` 报 `Unknown column`。

**修复**：非持久化字段必须标 `@TableField(exist = false)`。

## 10. 枚举 / JSON 字段需要 TypeHandler

**症状**：

- enum 字段存的是 0/1，但实体里是 enum 类型 → 报类型转换错误。
- 字段是 JSON 字符串，希望自动序列化成对象 → 默认存的是 `toString()` 结果。

**修复**：

```java
// 枚举：实现 IEnum<Integer> 接口 + 全局配置 type-enums-package
public enum Status implements IEnum<Integer> {
    ENABLED(1), DISABLED(0);
    ...
}

// JSON：用 @TableField + TypeHandler
@TableField(typeHandler = JacksonTypeHandler.class)
private List<String> tags;
// 类上加 @TableName(autoResultMap = true)
```

## 自检清单

- [ ] 逻辑删除 + 唯一索引有没有冲突？
- [ ] `updateById` 想更新为 null 的字段策略对吗？
- [ ] `LambdaQueryWrapper` 的 `or()` 优先级是不是被误解？
- [ ] 条件值为 null 时 `.eq` 是不是变成了 `IS NULL`？
- [ ] 主键策略和部署架构匹配吗（单库 / 分库分表）？
- [ ] 分页插件注册了吗？
- [ ] 非持久化字段有没有标 `@TableField(exist = false)`？
- [ ] 枚举 / JSON 字段有 TypeHandler 吗？
- [ ] 自动填充字段标了 `@TableField(fill = ...)` 吗？
