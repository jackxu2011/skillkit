# MySQL 常见陷阱

> 本篇是**故障视角**：索引没走、死锁、慢查询发生时怎么判与怎么改。建表与索引的命名规范、该不该建这条索引属数据库设计范畴——**本篇不依赖它**，判「已有索引为什么没被选中」的判据本篇自己给全。

## 1. 索引失效：函数 / 表达式包裹列

**症状**：明明有索引，EXPLAIN 显示 `type=ALL` 全表扫。

**反例**：

```sql
WHERE DATE(created_at) = '2026-01-01'      -- ❌ 函数包裹列
WHERE YEAR(created_at) = 2026              -- ❌
WHERE id + 1 = 100                         -- ❌ 表达式
WHERE SUBSTRING(name, 1, 3) = 'abc'        -- ❌
```

**修复**：把变换搬到右边，让列保持"裸"：

```sql
WHERE created_at >= '2026-01-01' AND created_at < '2026-01-02'   -- ✅
WHERE created_at >= '2026-01-01' AND created_at <  '2027-01-01'  -- ✅
WHERE id = 99                                                     -- ✅
WHERE name LIKE 'abc%'                                            -- ✅（前缀匹配走索引）
```

**MySQL 8 例外**：支持**函数索引** `CREATE INDEX ON t((YEAR(created_at)))`，可以保留函数写法——但要显式建。

## 2. 索引失效：隐式类型转换

**症状**：字段是 `VARCHAR`，查询用数字：

```sql
WHERE phone = 13800138000   -- ❌ phone 是 VARCHAR，参数是 BIGINT
```

**原因**：MySQL 会把列全部 `CAST(phone AS DECIMAL)` 再比，索引失效。

**修复**：

- 参数和字段类型对齐：`WHERE phone = '13800138000'`（加引号）
- ORM / MyBatis 里检查传参类型

## 3. 联合索引最左前缀

**索引** `idx(a, b, c)` 能命中的查询：

- `WHERE a = ?` ✅
- `WHERE a = ? AND b = ?` ✅
- `WHERE a = ? AND b = ? AND c = ?` ✅
- `WHERE a = ? AND c = ?` 部分用上（用 a 定位，c 不走索引）
- `WHERE b = ? AND c = ?` ❌ 全表扫
- `WHERE a > ? AND b = ?` 部分（范围列之后的列不走索引）

**经验**：

- 高频等值查询字段放前面。
- 范围查询字段放最后。
- 想都走索引：拆成多个查询或建多个索引。

## 4. `LIKE '%xx'` 走不了索引

`LIKE '%xx'` / `LIKE '%xx%'` 都全表扫，只有 `LIKE 'xx%'` 走索引。

**修复**：模糊匹配走全文索引（FULLTEXT）或外挂搜索引擎（Elasticsearch / Meilisearch）。

## 5. `OR` 可能让索引失效

```sql
WHERE a = 1 OR b = 2
```

只有 a 有索引、b 没索引时，**整个查询都全表扫**。

**修复**：

- 两边都建索引（MySQL 8 的 index_merge 优化器可能合并）。
- 改 `UNION`：分两次查再合并。

## 6. 「`NULL` 不走索引」是错的归因

InnoDB **把 NULL 存进索引**，`IS NULL` / `IS NOT NULL` 都能走索引。之所以普遍看到「加了 `IS NULL` 就全表扫」，是**优化器按统计信息算下来全表扫更快**（该列绝大部分是 NULL 时，索引扫描 + 回表比顺序扫更贵），不是 NULL 有什么特殊限制。这种计划会随数据分布和版本变化，别把它当规律。

**真正会让索引失效**的是本篇前几节：函数包住列（§1）、类型不匹配触发隐式转换（§2）、不满足最左前缀（§3）、前导通配（§4）。

实践：

- 业务字段尽量 `NOT NULL` + 默认值（''/0），避免 NULL 语义模糊。
- 区分"未设置"和"显式为空"才考虑允许 NULL。

## 7. 隐藏的全表更新 / 删除

**症状**：`UPDATE / DELETE FROM t WHERE name = 'foo'`，name 没索引 → 触发**间隙锁** → 锁全表。

**风险**：

- 高并发下导致大量锁等待。
- 主从复制延迟（行格式 binlog 也会大量产生）。

**修复**：

- 修改语句的 `WHERE` 列必须走索引。
- 大批量更新分批 + sleep。

## 8. 事务隔离级别陷阱

MySQL InnoDB 默认 `REPEATABLE READ`：

| 现象 | RR 下 |
|---|---|
| 幻读 | 通过间隙锁基本解决（普通 select 是快照） |
| 当前读（`SELECT ... FOR UPDATE`） | 间隙锁可能锁住不存在的区间，引发死锁 |
| 长事务 | undo log 大量堆积，影响其它查询 |

Spring 默认使用数据库默认隔离级别。`@Transactional(isolation = READ_COMMITTED)` 改成 RC 在很多互联网公司是常态——减少锁范围。

## 9. 间隙锁与死锁

**症状**：高并发 `INSERT` + `SELECT ... FOR UPDATE` 时频繁死锁。

**原因**：InnoDB 在 RR 下用间隙锁防止幻读，两个事务可能各持有对方需要的间隙。

**排查**：`SHOW ENGINE INNODB STATUS\G` 看 `LATEST DETECTED DEADLOCK`。

**修复**：

- 改 RC 隔离级别（牺牲一点幻读保护）。
- 业务上**统一加锁顺序**（按 id 升序加锁）。
- 缩短事务长度。

## 10. `SELECT *` 与覆盖索引

```sql
SELECT * FROM user WHERE name = 'foo';   -- ❌ 即使 name 有索引，也要回表
SELECT id, name FROM user WHERE name = 'foo';  -- ✅ 走覆盖索引
```

**建议**：业务查询**列出明确字段**——既能走覆盖索引，也避免新增字段污染 ORM 实体。

## 11. `LIMIT offset, n` 大 offset 性能差

**症状**：`LIMIT 1000000, 20` 查询慢。

**原因**：MySQL 实际扫描了 1,000,020 行再丢弃前 100 万行。

**修复**：

- 用**游标分页**：`WHERE id > {last_id} LIMIT 20`
- 或 `WHERE id >= (SELECT id FROM t ORDER BY id LIMIT 1000000, 1) LIMIT 20`（延迟关联）

## 12. `count(*)` 性能误区

| 写法 | 行为 |
|---|---|
| `COUNT(*)` | InnoDB 推荐，**忽略字段** |
| `COUNT(1)` | 等价 `COUNT(*)`，没有性能差异 |
| `COUNT(column)` | 排除 column 为 NULL 的行 |

InnoDB 没有 MyISAM 那种存好的 count，所有 count 都要遍历。大表统计**走单独的统计表 / Redis 计数**。

## 自检清单

- [ ] WHERE 子句的列有没有被函数 / 表达式包裹？
- [ ] 参数类型和字段类型对齐了吗？
- [ ] 联合索引顺序符合最左前缀吗？
- [ ] `LIKE '%xx'` / `OR` / 大 offset 的查询有没有？
- [ ] UPDATE / DELETE 的 WHERE 列走索引了吗？
- [ ] 业务关键事务的隔离级别是 RR 还是 RC？
- [ ] 查询是不是 `SELECT *`？
- [ ] 分页是不是 `LIMIT offset, n` 大 offset？
