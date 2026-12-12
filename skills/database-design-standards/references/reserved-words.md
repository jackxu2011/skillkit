# 各库保留字差异（跨库命名排雷）

同一个裸词，在 A 库能建、在 B 库直接语法错——这是多库适配里**最便宜也最容易漏**的坑：报错发生在建表那一刻，而命名决策发生在几个月前。**§1** 收业务上高频的差异词并给换名建议，**§7** 是**任一库不能作列名的 555 个词全集**（跨库取名的禁用集），**§6** 是各库的权威查证入口。

覆盖口径与 [type-mapping.md](type-mapping.md) 一致：**MySQL / PostgreSQL / Oracle / SQL Server / 达梦 DM / H2**（KingbaseES 见 §6）。

## 判定口径

- **符号**（表头缩写：`My` MySQL · `Pg` PostgreSQL · `Or` Oracle · `Ms` SQL Server · `Dm` 达梦 · `H2`）
  - **列出库名 = 该库保留**，裸用作表名/列名/索引名**直接语法错**（ORA-00904 / 1064 / syntax error）
  - `OrP` = Oracle **SQL 不保留、PL/SQL 保留**（`end` / `case` / `when` / `exception` 等）——列名能建，写成存储过程里的变量/参数名就炸
  - `Pg†` = PG 官方标注 `reserved, requires AS`：**同样不能作列名**，只是额外要求作 `SELECT` 别名时必须带 `AS`（`limit` `offset` `window` `returning`）。反之 PG 标注 `non-reserved (...)` 的词（`values` `row` `recursive`——注意它们在**别的库**仍可能是保留字，如 `values` 除 PG 外五库全保留、`recursive` 在 MySQL 保留）在 PG 里可作列名，只是不能当函数名/类型名
- **单库项目**：撞本库保留字就换名
- **多库 / 信创适配**：取**列出的所有库的并集**——任一目标库保留即换名，**不要用引号绕**（代价见 §5）
- 六库都保留的 27 个词（`all` `and` `as` … `with`）列在 §7.1，不单独进 §1 表：没人会拿它们裸当列名，但**别指望它们藏在复合名里也安全**——反过来，复合名整体不是关键字就安全（`sort_order` ✓ / `order` ✗）
- 表名风险天然低：规范强制 `模块前缀_功能点`（`sys_user` ✓），前缀让表名不会撞裸词。**风险集中在列名**，以及没有前缀的历史表名 `user`（除 MySQL 外五库全保留）

## 1. 差异词速查

### 时间与周期

| 裸词 | 保留于 | 建议写法 |
|---|---|---|
| `year` `month` `day` `hour` `minute` `second` | **H2** | `stat_year` / `biz_day` / `<语义>_at` |
| `date` | `Or` | `biz_date` / `due_date` / `<实体>_date` |
| `start` | `Or` | `start_at` / `begin_at` |
| `end` | `Pg Ms Dm H2`（`OrP`） | `end_at` |
| `time` `timestamp` `week` | — | 六库都可用 ✓；按语义用 `ts` / `<语义>_at` |
| `interval` | `My Dm H2` | `interval_sec` / `<语义>_gap` |

### 层级、序号与排序

| 裸词 | 保留于 | 建议写法 |
|---|---|---|
| `level` | `Or` | `level_no` / `tier` / `depth` |
| `rank` `row_number` | `My` | `rank_no` / `row_no` |
| `row` `rows` | `My Or Dm H2` / `My Or Dm` | `row_no` / `line_no` |
| `top` | `Dm Ms` | `is_hot` / `top_n` |
| `key` | `My Ms H2` | `biz_key` / `key_name` |
| `index` | `My Or Ms Dm` | `idx_pos` / `pos_no` |
| `number` `num` | `Or` / — | `num` 可用 ✓；`number` → `<实体>_no` |
| `offset` | `Pg† H2` | `offset_pos` / `page_pos` |
| `size` | `Or` | `ext_size` / `byte_len` |
| `percent` | `Dm Ms` | `rate` / `ratio` / `pct` |

### 说明、状态与标记

| 裸词 | 保留于 | 建议写法 |
|---|---|---|
| `comment` | `Or Dm` | `remark` / `comment_text` |
| `desc` | `My Pg Or Ms Dm`（H2 可用） | `remark` / `<实体>_desc` |
| `read` | `My Ms` | `read_flag` / `read_status` |
| `write` | `My` | `write_flag` |
| `if` | `My Ms Dm H2` | `cond` / `<语义>_flag` |
| `status` `state` `flag` `type` `name` `code` `data` `value_text` | — | 六库都可用 ✓（`value` 单独不行，见下） |

### 用户、权限与会话

| 裸词 | 保留于 | 建议写法 |
|---|---|---|
| `user` | `Pg Or Ms Dm H2` | `user_id` / `username` |
| `uid` `access` `resource` `raw` `session` | `Or` | `uid_no` / `access_type` / `session_id` |
| `audit` `connect` `prior` `synonym` `sysdate` | `Or Dm` | `<实体>_audit` / `conn_str` |
| `admin` `login` `privileges` `class` `object` | **Dm** | `is_admin` / `login_name` / `class_id` / `obj_id` |
| `role` | — | 六库都可用 ✓（`role_id` 亦可） |
| `schema` | `My Ms Dm` | `schema_name` |

### 结构与查询语义

| 裸词 | 保留于 | 建议写法 |
|---|---|---|
| `value` | **H2** | `value_text` / `metric_value` |
| `values` | `My Or Ms Dm H2` | `value_text` |
| `array` | `Pg† Dm H2` | `arr_data` / `json_data` |
| `groups` `range` | `My` | `grp` / `<语义>_range` |
| `window` | `My Pg† Dm H2` | `win_size` / `time_window` |
| `over` | `My Ms Dm` | `extra_amount` / `overflow_qty` |
| `partition` | `My Dm` | `part_key` |
| `cast` `trim` `extract` | `Pg Dm H2` / `Dm` / `Dm` | 函数名别当列名：`convert_rule` / `str_len` / `extract_from` |
| `plan` `file` | `Ms` / `Or Ms` | `plan_id` / `file_path` / `file_id` |
| `transaction` | `Ms` | `txn_id` / `biz_no` |
| `view` | `Or Ms Dm` | `view_name` |
| `limit` | `My Pg† H2` | `row_limit` / `max_rows` |
| `minus` | `Or Dm H2` | `sub_amount` / `diff_qty` |
| `unknown` | **H2** | `state` / `unknown_flag` |

## 2. 只在某一家炸的词（适配时的漏网主力）

- **只在 H2 炸**：`year` `month` `day` `hour` `minute` `second` `value` `unknown` `current_path`（`offset` 与 `current_schema` 是 H2 + PG 两家的坑，见 §1）。H2 是单测/CI 的默认库，这批词在 MySQL、PG、Oracle 基本都能建，**只有跑到 H2 才报 `Syntax error ... unexpected keyword "YEAR"`** → 数仓统计表的 `year`/`month`、KV 表的 `value` 必须换名，或在 H2 连接串加 `NON_KEYWORDS=YEAR,VALUE`（实测有效，但只该当临时救急：它让测试与生产的语法宽严不一致）
- **只在达梦炸**：`admin` `login` `class` `object` `record` `member` `context` `domain` `enable` `disable` `switch` `keep` `first` `versions` `raise` `ref` `trim` `extract`。达梦共 265 个保留字（多数是 Oracle 兼容的类型名/函数名），Java 项目爱用的 `class`/`object`/`record` 恰好都在里面
- **只在 PG 炸**：`analyse` `deferrable` `initially` `only` `placing` `variadic` —— PG 最宽松，**"在 PG 上建表通过"完全不能证明别的库能过**
- **只在 MySQL 炸**：`rank` `row_number` `first_value` `last_value` `dense_rank` `cume_dist` `percent_rank` `nth_value` `ntile` `lead` `lag` `groups` `range` `system` `empty` `recursive` `write` `replace` `ignore` `match` `keys` `undo` `purge` `signal` `mod` `div` `dual` `usage` `show` `lines`。前 11 个是**窗口函数名**——MySQL 8.0 引入窗口函数时把它们变成保留字，**同一份脚本在 5.7 能建、升到 8.0 就报错**，而改列名要 `ALTER TABLE ... RENAME COLUMN`（8.0 才支持的语法），成本远高于建表前换名；存量库升级前按 §6 的 SQL 对 8.x 的保留字清单跑一遍比对
- **两三家共有、但容易只测一边**：`read`(`My Ms`) `key`(`My Ms H2`) `cursor`(`My Ms Dm`) `schema`(`My Ms Dm`) `top` `percent`(`Dm Ms`) `file`(`Or Ms`) —— 只在 MySQL 系或只在 PG 系上测过的项目，这批是漏网主力

## 3. 换名规则（命中保留字时怎么改）

优先级从上到下，改完必须回到 §1 / §6 复验：

1. **加语义后缀**（首选，改动最小、可读性最好）：`_no` `_flag` `_status` `_text` `_name` `_id` `_at` `_size` → `level_no` / `read_flag` / `value_text` / `start_at`
2. **加业务限定前缀**：`biz_` `stat_` `sys_` `is_` → `biz_date` / `stat_year` / `is_admin`
3. **换成同义的非保留词**：`comment`→`remark`、`percent`→`rate`/`pct`、`desc`→`remark`、`transaction`→`txn_id`、`plan`→`plan_id`、`size`→`byte_len`
4. **禁止的做法**：裸词加引号（§5）；首字母大写躲关键字（`Year` —— 六库的关键字判定全部**大小写不敏感**，大写照样炸）；加无意义后缀（`year1`、`value_x`）

## 4. 复合名与统一字段

本规范的统一字段已全部核对，六库都不是保留字，**可放心直接用**：
`id` `created_at` `created_by` `updated_at` `updated_by` `removed` `version` `sort_order` `revision`

判定原则：关键字表里的词**都不带下划线**（除 `CURRENT_*` / `SESSION_USER` / `SYSTEM_USER` / `AUTO_INCREMENT` 等固定形态），所以带下划线的复合名天然安全——前提是每一段拼起来后不等于表里那些固定形态。反例：`current_schema`（H2/PG 保留）、`session_user`。

## 5. 为什么不能靠加引号解决

| 库 | 标识符引号 | 未加引号时的大小写折叠 |
|---|---|---|
| MySQL | `` ` `` （`ANSI_QUOTES` 下 `"` 也行） | 列名大小写不敏感 |
| PostgreSQL / KingbaseES | `"` | 折叠成**小写** |
| Oracle / 达梦 | `"` | 折叠成**大写**（达梦受建库参数「大小写敏感」影响，默认敏感） |
| SQL Server | `[ ]` 或 `"`（需 `QUOTED_IDENTIFIER ON`，驱动默认值不一） | 依数据库排序规则（collation） |
| H2 | `"` | 默认 `DATABASE_TO_UPPER=TRUE`，折叠成**大写** |

三个后果，任一都足以否决"加引号"：

1. **一份 DDL 不能跨库**：`` `year` `` / `"YEAR"` / `[year]` 三种写法互不兼容，迁移脚本必须各方言各一份
2. **加了引号就变大小写敏感**：`"year"` 与 `year` 在 PG 里是**两个不同列**，后续所有 SQL、ORM 映射、MyBatis XML 都得始终带引号写，漏一处即 42703 / ORA-00904
3. **下游全要跟着改**：Flyway 校验、`information_schema` 比对、数据同步工具、BI 取数的列名引用都要处理引号

**结论**：撞保留字一律**换名**。唯一例外是接手的历史库里列名已经撞了——那要各方言各出脚本，并把该词加进项目禁用名单。

## 6. 权威查证（本文件不穷举，以目标库为准）

| 库 | 查证方式 | 备注 |
|---|---|---|
| MySQL 8.x | `SELECT word FROM information_schema.keywords WHERE reserved;` | 8.x 起才有该表；8.4 共 264 个保留字。不带 `WHERE` 出来的是**关键字全集**（非保留的也能当列名），别混用 |
| PostgreSQL | `SELECT word, catdesc FROM pg_get_keywords() WHERE catdesc LIKE 'reserved%';` | `catdesc` 以 **reserved 开头的都不能作列名**：严格保留 56 个 + `reserved, requires AS` 45 个（即表里的 `Pg†`）。以 `non-reserved` 开头的（含 `non-reserved (cannot be function or type name)`，如 `values` / `row` / `recursive`）可作列名，只是不能当函数名/类型名。另有 `non-reserved, requires AS`（如 `year` `minute`）**能作列名**，只是作别名要带 `AS` |
| Oracle | `SELECT keyword FROM v$reserved_words WHERE reserved='Y';` | SQL 侧官方列表 110 词。**PL/SQL 另有一套**（更严，含 `end`/`case`/`when`/`exception`），SQL*Plus 里 `help reserved words` 两份都列 |
| SQL Server | `SELECT name FROM sys.keywords;` | 该视图不分保留/非保留，是**超集**；严格口径看文档的 Reserved Keywords (Transact-SQL) 表（含 Azure Synapse 独有的 `LABEL`） |
| 达梦 DM8 | `SELECT keyword FROM v$reserved_words;` | 官方手册附录 1 里带 `*` 的是保留字（265 个）。`RESERVED=Y 且 RES_FIXED=N` 可用 ini 参数 `EXCLUDE_RESERVED_WORDS` 解除。**`ROWID` / `TRXID` / `VERSIONS_*` 加双引号也不能作列名** |
| H2 | 无字典表；直接实测：`CREATE TABLE t_probe(<word> INT);` | 2.5.252 实测作列名会失败的 88 个词即本文件 H2 列的口径。当前放开项查 `SELECT * FROM INFORMATION_SCHEMA.SETTINGS WHERE name='NON_KEYWORDS'`，临时放开 `SET NON_KEYWORDS=YEAR,VALUE` |
| KingbaseES | `SELECT word, catdesc FROM pg_get_keywords() WHERE catdesc LIKE 'reserved%';` | 内核同 PG，但**保留字随兼容模式分套**（PG / Oracle / MySQL / SQL Server 模式各一份官方清单），另可用 `Exclude_reserved_words` 参数排除、`max_identifier_length` 控长度。按目标实例的兼容模式查对应章节，**不要照抄 PG 列** |
| 兜底（任何库） | 把候选名放进真 DDL 在目标库跑一次 | 比查表更硬，适合纳管新库/国产库时一次性建基线 |

**取名动作顺序**：先按 [naming.md](naming.md) 定名 → 拿裸词过 **§7 全集**（多库项目 = 六库并集，命中任一档里有你的目标库就弃用；§1 / §2 只是高频速查，不能替代它）→ 命中就按 §3 换名 → 目标库里真跑一次 `CREATE TABLE` 收口。

## 7. 保留字全集：任一库不能作列名的所有词

**这一节才是「跨库通用命名」的禁用集**：555 个词，按被几家库保留分档。**只要某个词命中了你目标库清单里的任意一家，这个名字就不能用**（六库项目 = 全 555 个都避开）。

- §7.1–§7.5 多是语法词（`select` `join` `foreign`），实际取名不会撞，扫一眼即可
- **§7.6「仅一家保留」是迁移事故的主要来源**：源库能建、换库就报错，且报错发生在建表那一刻而不是评审时
- 想写**可迁移**的 SQL：命名只用 §7 之外的英文单词；类型换算见 [type-mapping.md](type-mapping.md)，各方言脚本怎么分目录见项目目录类 skill，分页/函数等语法层差异不在本文件范围

各家词条数（均为「不能作列名」口径）：MySQL 264 · PostgreSQL 101 · Oracle 110 · SQL Server 185 · 达梦 265 · H2 88 → 并集 555。

### 7.1 六库都保留——任何库都不能裸用（27 词）

- **My + Pg + Or + Ms + Dm + H2**（27）：`all` `and` `as` `check` `default` `distinct` `else` `for` `from` `group` `having` `in` `intersect` `is` `like` `not` `null` `on` `or` `order` `select` `table` `to` `union` `unique` `where` `with`

### 7.2 五库保留，只差一家（25 词）

- **My + Pg + Ms + Dm + H2**（13）：`case` `constraint` `cross` `current_date` `current_timestamp` `fetch` `foreign` `inner` `join` `left` `primary` `right` `when`

- **My + Pg + Or + Ms + Dm**（6）：`asc` `column` `create` `desc` `grant` `into`

- **My + Or + Ms + Dm + H2**（4）：`between` `exists` `set` `values`

- **Pg + Or + Ms + Dm + H2**（2）：`any` `user`

### 7.3 四库保留（26 词）

- **My + Or + Ms + Dm**（11）：`add` `alter` `by` `delete` `drop` `index` `insert` `of` `revoke` `trigger` `update`

- **My + Pg + Dm + H2**（4）：`localtimestamp` `natural` `using` `window`

- **Pg + Ms + Dm + H2**（4）：`authorization` `end` `full` `some`

- **My + Pg + Ms + H2**（3）：`current_time` `current_user` `except`

- **My + Ms + Dm + H2**（1）：`if`

- **My + Or + Dm + H2**（1）：`row`

- **My + Pg + Ms + Dm**（1）：`references`

- **My + Pg + Or + Ms**（1）：`then`

### 7.4 三库保留（39 词）

- **My + Ms + Dm**（12）：`continue` `convert` `cursor` `declare` `double` `exit` `function` `over` `procedure` `return` `schema` `while`

- **My + Or + Dm**（4）：`char` `decimal` `float` `rows`

- **My + Pg + Dm**（4）：`binary` `both` `leading` `trailing`

- **My + Pg + H2**（4）：`false` `limit` `localtime` `true`

- **My + Pg + Ms**（3）：`collate` `outer` `tablesample`

- **Or + Ms + Dm**（3）：`current` `public` `view`

- **Or + Dm + H2**（2）：`minus` `rownum`

- **Pg + Dm + H2**（2）：`array` `cast`

- **Pg + Ms + H2**（2）：`session_user` `system_user`

- **My + Dm + H2**（1）：`interval`

- **My + Ms + H2**（1）：`key`

- **My + Or + Ms**（1）：`option`

### 7.5 两库保留（67 词）

- **Ms + Dm**（15）：`begin` `break` `commit` `contains` `distributed` `exec` `execute` `goto` `identity` `percent` `print` `rollback` `top` `truncate` `within`

- **My + Dm**（15）：`call` `cube` `elseif` `explain` `get` `grouping` `int` `json_table` `loop` `optimize` `out` `partition` `repeat` `sql_calc_found_rows` `virtual`

- **My + Ms**（9）：`cascade` `database` `kill` `load` `precision` `read` `restrict` `use` `varying`

- **Or + Dm**（9）：`audit` `cluster` `comment` `connect` `immediate` `prior` `synonym` `sysdate` `whenever`

- **My + Or**（6）：`integer` `lock` `long` `rename` `smallint` `varchar`

- **Pg + H2**（6）：`asymmetric` `current_catalog` `current_role` `current_schema` `offset` `symmetric`

- **Pg + Dm**（3）：`collation` `do` `returning`

- **My + Pg**（2）：`analyze` `lateral`

- **My + H2**（1）：`qualify`

- **Or + Ms**（1）：`file`

### 7.6 只有一家保留——迁移时最容易漏的一档（371 词）

**仅 MySQL**（129）

`accessible` `asensitive` `before` `bigint` `blob` `change` `character` `condition` `cume_dist` `databases` `day_hour` `day_microsecond` `day_minute` `day_second` `dec` `delayed` `dense_rank` `describe` `deterministic` `distinctrow` `div` `dual` `each` `empty` `enclosed` `escaped` `first_value` `float4` `float8` `force` `fulltext` `generated` `groups` `high_priority` `hour_microsecond` `hour_minute` `hour_second` `ignore` `infile` `inout` `insensitive` `int1` `int2` `int3` `int4` `int8` `io_after_gtids` `io_before_gtids` `iterate` `keys` `lag` `last_value` `lead` `leave` `linear` `lines` `longblob` `longtext` `low_priority` `master_bind` `master_ssl_verify_server_cert` `match` `maxvalue` `mediumblob` `mediumint` `mediumtext` `middleint` `minute_microsecond` `minute_second` `mod` `modifies` `no_write_to_binlog` `nth_value` `ntile` `numeric` `optimizer_costs` `optionally` `outfile` `percent_rank` `purge` `range` `rank` `reads` `read_write` `real` `recursive` `regexp` `release` `replace` `require` `resignal` `rlike` `row_number` `schemas` `second_microsecond` `sensitive` `separator` `show` `signal` `spatial` `specific` `sql` `sqlexception` `sqlstate` `sqlwarning` `sql_big_result` `sql_small_result` `ssl` `starting` `stored` `straight_join` `system` `terminated` `tinyblob` `tinyint` `tinytext` `undo` `unlock` `unsigned` `usage` `utc_date` `utc_time` `utc_timestamp` `varbinary` `varcharacter` `write` `xor` `year_month` `zerofill`

**仅达梦**（121）

`absolute` `abstract` `admin` `arraylen` `assign` `auto_increment` `bigdatediff` `bool` `bstring` `byte` `catch` `class` `clusterbtr` `commitwork` `connect_by_root` `const` `context` `corresponding` `crypto` `dateadd` `datediff` `datepart` `dbtimezone` `decode` `dimension` `disable` `diskspace` `distance` `domain` `efconstruction` `elsif` `enable` `equ` `exchange` `extern` `extract` `final` `finally` `first` `flashback` `fully` `ifnull` `inline` `json_arrayagg` `json_transform` `keep` `large` `less` `lexer` `list` `lnnvl` `login` `member` `model` `multiset` `new` `next` `nocopy` `nocycle` `nosort` `object` `overlay` `override` `parameters` `pendant` `pipe` `private` `privileges` `protected` `raise` `record` `ref` `reference` `referencing` `regexp_split_to_table` `relative` `replicate` `reverse` `rollup` `savepoint` `sbyte` `sealed` `section` `sessiontimezone` `sets` `short` `sizeof` `static` `struct` `subpartition` `switch` `systimestamp` `than` `throw` `timestampadd` `timestampdiff` `to_vector` `treat` `trim` `try` `typedef` `typeof` `uint` `ulong` `until` `ushort` `varray` `verify` `versions` `void` `without` `xml` `xmlagg` `xmlattributes` `xmlcast` `xmlelement` `xmlnamespaces` `xmlparse` `xmlquery` `xmlserialize` `xmltable`

**仅 SQL Server**（65）

`backup` `browse` `bulk` `checkpoint` `close` `clustered` `coalesce` `compute` `containstable` `dbcc` `deallocate` `deny` `disk` `dump` `errlvl` `escape` `external` `fillfactor` `freetext` `freetexttable` `holdlock` `identitycol` `identity_insert` `lineno` `merge` `national` `nocheck` `nonclustered` `nullif` `off` `offsets` `open` `opendatasource` `openquery` `openrowset` `openxml` `pivot` `plan` `proc` `raiserror` `readtext` `reconfigure` `replication` `restore` `revert` `rowcount` `rowguidcol` `rule` `save` `securityaudit` `semantickeyphrasetable` `semanticsimilaritydetailstable` `semanticsimilaritytable` `setuser` `shutdown` `statistics` `textsize` `tran` `transaction` `try_convert` `tsequal` `unpivot` `updatetext` `waitfor` `writetext`

**仅 Oracle**（32）

`access` `column_value` `compress` `date` `exclusive` `identified` `increment` `initial` `level` `maxextents` `mlslabel` `mode` `modify` `nested_table_id` `noaudit` `nocompress` `nowait` `number` `offline` `online` `pctfree` `raw` `resource` `rowid` `session` `share` `size` `start` `successful` `uid` `validate` `varchar2`

**仅 PostgreSQL**（14）

`analyse` `concurrently` `deferrable` `freeze` `ilike` `initially` `isnull` `notnull` `only` `overlaps` `placing` `similar` `variadic` `verbose`

**仅 H2**（10）

`current_path` `day` `hour` `minute` `month` `second` `uescape` `unknown` `value` `year`

## 来源与版本口径

MySQL 8.4 Reference Manual §11.3 · PostgreSQL 当前版 Appendix C（SQL Keywords）· Oracle 19c/23ai SQL Language Reference「Oracle SQL Reserved Words」· Microsoft Learn「Reserved Keywords (Transact-SQL)」· H2 2.5.252（源码 `ParserUtil` + 本机内存库建表实测）· 达梦《DM8 使用手册》附录 1「关键字和保留字」· KingbaseES 应用开发指南「关键字和保留字」（按兼容模式分章）。

差异词的判定以**官方列表**为准；H2 列以**实测**为准（源码口径与"能否作列名"不一致，源码里的 `create`/`add` 实测可作列名）。补测新库时更新本文件并在上表登记版本。
