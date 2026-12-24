# 脚本类型、命名与版本号

## 1. 前缀决定执行语义

文件名 = `前缀` + `版本` + `__` + `描述` + `.sql`。`db/migration/` 下按前缀分四类：

| 前缀 | 种类 | 执行语义 | 什么时候用 |
|---|---|---|---|
| `V<版本>__` | 版本化迁移 | 按版本号升序，**每个版本只执行一次** | 建表、改表、一次性数据修正——绝大多数变更 |
| `R__` | 可重复迁移 | 所有 `V` 跑完后，按**描述字母序**执行；**内容 checksum 变了才重跑**，没变则跳过 | 视图、存储过程、函数、每次都要重刷的 seed |
| `U<版本>__` | undo | 回滚对应版本 | **不要用**：undo 属 Flyway 付费版，社区版扫到 `U` 开头的文件会报 `Unrecognised migration name format`。回滚一律写成新的 `V`（见 §6） |
| `B<版本>__` | baseline 迁移 | 作为基线版本 | 少用，绝大多数场景直接配 `spring.flyway.baseline-version` 更清楚 |

回调脚本（`beforeMigrate.sql` / `afterMigrate.sql` 等）也放在 locations 目录下，按 stage 名而非版本触发；不确定的 stage 名查官方文档，别猜。

**双下划线是两个**：`V2.3.1__add.sql` ✓ / `V2.3.1_add.sql` ✗（后者不匹配命名规则，会被**静默忽略**，这是"我明明加了脚本却没执行"的头号原因）。

## 2. 版本号怎么写、怎么比

- 点号和下划线等价：`V2.3.1__` 与 `V2_3_1__` 是同一个版本。**同一项目里只用一种**，混用会让"下一个号取多少"变得要猜
- **按数值逐级比较，不是字符串**：`V1.10` > `V1.9`；前导零不影响大小，`V001` == `V1`
- 描述里的下划线和空格等价，`V1__add_index.sql` 与 `V1__add index.sql` 是同一份。用下划线，文件名里带空格会在 shell 与 CI 里添麻烦
- 描述写**动词 + 对象**、不带版本号、不复用：`V2.3.4__add_wo_workorder_status.sql` ✓ / `V2.3.4__v2.sql` ✗ / `V2.3.4__change.sql` ✗（历史表里描述是给人读的定位线索，写成 `tmp` / `final` / `改一下` 等于毁掉这条线索）

## 3. 取号：跟随主应用版本

`V<主>.<次>.<修订>__<描述>.sql` 的**主.次与主应用当前版本一致**，本周期内新增脚本只递增第三位：

```
主应用 2.3.x：V2.3.1__x.sql → V2.3.2__y.sql  ✓
主应用 2.3.x：V2.4.1__z.sql                   ✗ 抢了还没发布的版本区间
主应用 2.3.x：V2.2.9__old.sql                 ✗ 落回上一版本区间，会与已应用的撞号
```

- **同一处变更各方言用同一个版本号**：`mysql/V2.3.4__add_index.sql` 对应 `postgresql/V2.3.4__add_index.sql`。同号是"这三份是同一件事"的唯一标记，也是 references/layout.md 里"一个环境只喂一个方言目录"的原因——locations 一旦指到父目录，同号会被当成撞车
- **发版开新版本区间**时（主应用从 2.3 升到 2.4），新脚本从 `V2.4.0__` 起
- **撞号了**（两个人各自取了 `V2.3.5`，或各方言取了不同号）：还没进主干、没在任何环境执行过的一方直接改号即可；**已经执行过的号不能改**，后来者让号，并在描述里写清关系
- `out-of-order` 保持默认 `false`：低版本的脚本在高版本已执行后出现会直接报错。宁可改号顺序，也不要为了省事打开它——打开后"版本号代表时间顺序"这个约定就没了

## 4. 幂等：两种脚本要分开对待

**`V` 只执行一次，但"一次"不保证"完整一次"。** MySQL / MariaDB 的 DDL **不参与事务回滚**：脚本跑到第 3 条语句崩了，前两条已经落库，历史表里留下一行 `success = 0`。Flyway 下次启动**不会重放**这个版本（它会先报 validate 失败），但你要手工收拾这个半成品状态。所以：

- 一个 `V` 脚本**只做一件事**，别把十个不相关的 DDL 塞进一份 `V2.3.7__misc.sql`——失败时无法判断执行到哪
- DDL 尽量写成可安全重放的，但 **`IF NOT EXISTS` 不是通用语法**，按目标库方言那一份写、不跨库照抄：

  | 写法 | MySQL | MariaDB | PostgreSQL | Oracle | SQL Server |
  |---|---|---|---|---|---|
  | `CREATE TABLE IF NOT EXISTS` | ✓ | ✓ | ✓ | ✗ | ✗（用 `IF OBJECT_ID(...) IS NULL` 包一层） |
  | `ADD COLUMN IF NOT EXISTS` | ✗ | ✓ | ✓ | ✗ | ✗ |
  | 查列是否存在再决定 | `information_schema.COLUMNS` | 同左 | `information_schema.columns` | `USER_TAB_COLUMNS` | `sys.columns` |

  Oracle 与 SQL Server 那两份要么用容器语句，要么接受"重跑会报错、由人工判断执行到哪"——这正是上面「一份脚本只做一件事」的理由。
- DML 修正数据要**自带边界条件**（`WHERE` 精确到位、幂等的 `UPDATE`），假设它可能被重跑一次
- 半成品的处理顺序在 references/troubleshooting.md §4

**`R` 每次启动都可能重跑**，必须可重入。不写清理段的 seed 每跑一次累积一份脏数据：

```sql
-- ✓ 先按依赖逆序清掉本脚本管的行，再插基准行
DELETE FROM wo_task;
DELETE FROM wo_workorder;

INSERT INTO wo_workorder (id, wo_no, status) VALUES (1001, 'WO-1001', 0);
```

```sql
-- ✗ 只有插入：第二次启动就主键冲突，或者悄悄多一倍数据
INSERT INTO wo_workorder (id, wo_no, status) VALUES (1001, 'WO-1001', 0);
```

主键与业务键用**固定值**，别用随机数——用例要靠业务键定位数据，随机值让 seed 不可复现。

## 5. `full_schema.sql`：全量快照，不是迁移

`db/migration/<vendor>/full_schema.sql` 这类文件**不带 Flyway 前缀**，Flyway 不执行它。用途是给本地新环境、测试冷启动、或"跳过 Flyway 直接建库"提供一条捷径，由 `spring.sql.init.schema-locations` 或人工执行。

**必须可重入**：脚本**最前面**放一段按依赖逆序的全库删除（`DROP TABLE` / `DROP VIEW` / `DROP FUNCTION` …），之后才是建表与初始化数据——重复执行结果一致，既能初始化空库，也能把已有库恢复到同一初始状态。

它与 `V<版本>__init_schema.sql` 内容重叠但用途不同：**快照 vs 版本化变更，互不可替代**。硬约束是**两者必须同步**——每加一个 `V` 脚本就更新同方言的 `full_schema.sql`，否则新环境按快照建出来的库与线上跑完迁移的库结构不一致，这类漂移排查起来极痛。

> 已经接了 Flyway 的项目，测试与开发的数据装载优先走 Flyway 的 locations（references/layout.md §4），不要再叠 `spring.sql.init`；只有这条快照路径留给不接 Flyway 的场景。

## 6. 改错了怎么办（四条不许越的线）

| 情形 | 做法 |
|---|---|
| 已应用的 `V` 写错了 | **新增一个更高版本的 `V` 修正**，不动老脚本。老脚本是历史事实，改了就和历史表的 checksum 对不上 |
| 想回滚一次变更 | 写一个正向的 `V` 把结构/数据改回去（`V2.3.6__revert_x.sql`）。不删脚本、不用 `U` |
| 老脚本必须改（比如从未在任何共享环境跑过） | 改完必须 `flyway repair` 刷新历史表 checksum，**这一步要人工确认**——repair 等于主动放弃"改动已应用脚本"这道保护 |
| 生产环境误跑过 `clean` | 没有救。所以 `clean-disabled` 保持默认 `true`，任何时候都不要为了"本地方便"把它全局关掉 |
