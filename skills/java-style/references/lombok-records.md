# 数据对象：record、Lombok 与相等性

## 分工

| 类型 | 用什么 | 为什么 |
|---|---|---|
| 跨边界的传输对象（DTO、响应体、查询参数对象） | `record` | 不可变；`equals` / `hashCode` / `toString` 白送；语义就是「一个数据形状，不带行为」 |
| 映射表行的实体 | `@Data`（可变，字段跟着行走） | 持久层要写回字段、要无参构造 |
| 想要不可变但做不成 record（需继承 / 多构造器） | `@Value` | — |
| 有行为的领域对象 | 普通类 | `@Data` 会把内部状态全开成 setter，等于没有封装 |

## 判据与陷阱

- **别在当不可变用的类上放 `@Data`**：它生成 setter，和「不可变」直接冲突。
- **`@Builder` 只在构造参数 > ~4 时用**：参数少的时候一个显式构造器比 builder 链更可读，也更难被绕过校验。
- **方法参数多是「收参数对象」，不是「上 `@Builder`」**：两条规则管的位置不同——`@Builder` 治一个类自己的构造器字段太多，参数对象治方法签名上的入参太多。别给调用方写成 `new OrderListQuery.Builder().clientId(c).status(s).build()` 来代替直接构造一个 `record`；只有当参数对象自己也有可选字段、需要分步装配时，才给它加 builder。
- **`@Data` + `isX` 布尔字段是坑**：Lombok 生成的 getter 与字段名对不上（字段 `isX` → getter `isX()`），而 bean 内省推出的属性名是 `x`，依赖内省的框架（Jackson、Spring 参数绑定）会读不到或读错。字段名去掉 `is`（写 `enabled`），getter 让它生成 `isEnabled()`。裸名确实不能用的场合（撞数据库保留字，或要区分同类里已有的同名概念）用 `has` / `can` 前缀（`hasPermission`、`canRetry`），**不要退回 `is` 前缀**。
- **JPA / Hibernate 实体的 `@EqualsAndHashCode` 不要把全部字段算进去**：实体进了 `Set` 或当 `Map` key 之后字段一变哈希就变，后续查找直接失败。要么用主键、要么显式用自然键、要么调 `super.equals` / `hashCode`——选一种并写清楚，别用默认的「全字段」。
- **实体只有一种身份（`id`，UUID）时风险有限**，不必提前堆复杂度；一旦实体有了 `id` 之外的自然键，回来处理上一条。
- **record 不做实体**：JPA 需要无参构造与可变字段，record 不满足——不要为此给 record 加 setter，那是把两件事硬凑一起。
