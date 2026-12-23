# JSON 序列化 / Jackson 陷阱

后端返给前端的 JSON 数据"看起来对"但前端用起来不对——大多是 Jackson 默认行为踩坑。

## 1. Long ID 末尾几位变 0——雪花 ID / 订单号 精度丢失

**症状**：

- 后端日志打印 `orderId=1234567890123456789`。
- 前端拿到的是 `1234567890123456800`（末尾几位被改了）。
- 前端拿这个 ID 回传查详情，后端报 "记录不存在"。
- 浏览器 DevTools Network 面板看响应原文也是错的——但实际上**原文是对的，是 `JSON.parse` 把它丢的**。

**原因**：JavaScript 的 `Number` 是 IEEE 754 双精度浮点，安全整数范围 `Number.MAX_SAFE_INTEGER = 2^53 - 1 ≈ 9.007e15`。Java `Long` 是 `2^63 - 1 ≈ 9.223e18`，雪花 ID 通常是 18~19 位（≈1e18），**远超安全范围**。`JSON.parse` 解析时静默截断精度，**不报错也不警告**。

> 验证：浏览器控制台执行 `JSON.parse('{"id":1234567890123456789}').id`，输出 `1234567890123456800`。

**修复**：后端把**承载标识符的 `Long`** 序列化为 JSON **string**。

> **范围**：只针对标识符语义的 `Long`（主键 / `*_id` / 订单号 / 外部流水号）与 `BigInteger`。数量、页码、状态、epoch 毫秒等数值 `Long` 都在安全范围内，**保持 number**——全局转 string 会逼前端 `parseInt`。**判据就这一条，本库自足**：承载标识符语义 → string，数值语义 → number。

默认字段级注解：

```java
@JsonSerialize(using = ToStringSerializer.class)
private Long orderId;
```

> 项目已有二方框架的等价注解就**用那个、别混用**（同一份响应里两种写法混着，后面没人能判断哪些字段漏了）。该注解属于哪个框架、怎么引，见它自己的文档。

**全局配置（慎用）**——把所有 `Long` 都变成 string：

```java
@Configuration
public class JacksonConfig {
    @Bean
    public Jackson2ObjectMapperBuilderCustomizer longToStringSerializer() {
        return builder -> builder
            .serializerByType(Long.class, ToStringSerializer.instance)
            .serializerByType(Long.TYPE, ToStringSerializer.instance);
    }
}
```

代价：`{"total":"100","pageSize":"10","status":"1"}`，前端每个数值字段都要 `parseInt`。只在**契约层面就定了"所有 Long 出参均为 string"**的项目里用，否则按字段加注解。

**反例 / 不要这么做**：

- ❌ 前端用 `BigInt` 解析——`JSON.parse` 已经丢精度了，再 `BigInt` 也救不回来。
- ❌ 后端改用 `String` 类型字段——污染领域模型，库表还是 `BIGINT`。
- ❌ 只改"用户可见的 ID 字段"——**承载标识符**的 `Long` 就必须序列化为 string，包括嵌套对象、列表、map 的 key/value。
- ❌ 反过来给所有 `Long` 全局转 string——`total` / `pageSize` / `status` 会变成 `"100"` / `"10"`，前端被迫 `parseInt`。

**延伸**：

- 同样的坑也适用于 `BigInteger`。
- `BigDecimal` 默认保持 number（展示精度靠前端格式化）；只有科学计数法输出才是故障——见 §5。
- 在契约层面统一规定「哪些字段必须是 string」属于接口契约设计，不在本库；本库只管**已经出错时怎么修**。

## 2. `LocalDateTime` 序列化成数组 `[2024,1,15,10,30,0]`

**症状**：接口返回的时间是 `[2024,1,15,10,30,0,123000000]` 这种数组，不是字符串。

**原因**：`java.time.*` 在 `WRITE_DATES_AS_TIMESTAMPS` 打开时输出数组，末尾那位是**纳秒**（不是毫秒）。

**关键判据**：**Spring Boot 容器里那个 `ObjectMapper` 默认已经把它关了**（`JacksonAutoConfiguration` 显式置 `false` 并注册 `JavaTimeModule`），所以经 Spring MVC 返回的 `LocalDateTime` 出厂就是 ISO 字符串。**看到数组，说明这份 JSON 不是走 Boot 的配置出来的**，先找是谁在序列化：

- 自己 `new ObjectMapper()` / `JsonMapper.builder().build()` 去写日志、发消息体、做深拷贝——最常见，它**完全不认 `spring.jackson.*`**；
- 显式配了 `spring.jackson.serialization.write-dates-as-timestamps: true`；
- 手动 `registerModule(new JavaTimeModule())` 却没关 feature。（没注册 `JavaTimeModule` 时 Jackson 2.10+ 是直接抛 `InvalidDefinitionException`，**不会**输出数组——所以「报数组」不等于「少注册模块」。）

**修复**：优先把自建 mapper 改成注入 Boot 的 `ObjectMapper` bean；确实需要独立一份就显式设置：

```java
objectMapper.registerModule(new JavaTimeModule())
            .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
```

配置文件里的全局默认：

```yaml
spring:
  jackson:
    time-zone: GMT+8
    serialization:
      write-dates-as-timestamps: false
```

> `spring.jackson.date-format` 只管 `java.util.Date` / `Calendar`，**对 `java.time.*` 无效**——想统一 `LocalDateTime` 的输出格式得用 `JavaTimeModule` 里的 serializer 或逐字段 `@JsonFormat`，配在 `date-format` 上不会有任何反应。

单字段控制（`spring.jackson.date-format` 配的是**默认 pattern**，个别字段要偏离时用它——如前端只展示到日就写 `yyyy-MM-dd`）：

```java
@JsonFormat(pattern = "yyyy-MM-dd HH:mm:ss", timezone = "GMT+8")
private LocalDateTime createdAt;
```

## 3. `@JsonFormat` 时区差 8 小时

**症状**：数据库里存的 `2024-01-15 10:30:00`，前端拿到 `2024-01-15 02:30:00`，差 8 小时。

**先判错在哪一层**——差 8 小时有三个来源，只有第三个能用 Jackson 修：

| 层 | 成因 | 特征 |
|---|---|---|
| JDBC | 连接参数的时区与库/会话时区不一致 | 值**一进 Java 就已经偏了**，改任何序列化配置都没用 |
| JVM | 容器镜像默认 UTC，而库里存的是本地时间字面量 | 同一份代码本机正常、线上差 8 小时；`Instant` / `Date` 字段首当其冲 |
| Jackson | `@JsonFormat(timezone = ...)` 加在 `LocalDateTime` 上 | **平移**：`LocalDateTime` 本无时区，Jackson 会按「默认时区 → 目标时区」换算一次；值本来就是本地时间，再换算就是双倍偏移 |

**定位**：在 Controller 入口把字段原样打日志，和返回的 JSON 对比——Java 里就已经错，跟序列化无关。

**修复**：

- 容器时区设对（`TZ=Asia/Shanghai` 或 `-Duser.timezone=Asia/Shanghai`），**不要用 `spring.jackson.time-zone` 去补运行时区设错**——它只影响输出，数据本身还是错的。
- 字段级写 `@JsonFormat(pattern = "yyyy-MM-dd HH:mm:ss")`，**只定格式、不写 timezone**，避开上表第三行的双倍平移。
- 跨时区业务统一存带绝对时刻的 `Instant` / `OffsetDateTime`，由前端按用户时区渲染；别存 `LocalDateTime` 再猜它属于哪个时区。

## 4. 双向关联实体序列化栈溢出

**症状**：`StackOverflowError`，堆栈里反复出现 `User.getOrders` → `Order.getUser` → `User.getOrders` ...

**原因**：JPA / MyBatis-Plus 实体双向引用（`User` 持有 `List<Order>`，`Order` 持有 `User`），Jackson 递归序列化无终止。

**修复**：

- 任一端加 `@JsonIgnore`：

  ```java
  class Order {
      @JsonIgnore
      private User user;
  }
  ```

- 或用 `@JsonManagedReference` / `@JsonBackReference` 配对。
- 推荐做法：**API 层不返回实体**，转 DTO，从根本上避免双向引用进入序列化路径。

## 5. `BigDecimal` 被输出成 `1.0E+2` 科学计数法

**症状**：金额 `100` 导出到 CSV / Excel 后变成 `1E+2`，或前端直接把 JSON 原文贴进页面时显示成 `1.0E+2`。

**先排除一个误判**：`new BigDecimal("100.00").toString()` 就是 `"100.00"`——Jackson 默认按 `toString()` 输出，**不会**把 `100.00` 变成科学计数法，也**不会**丢小数位。JSON number 本身不带 scale，前端 JS 拿到 `100.00` 后是 `100`，但那是**显示前没格式化**（`toFixed(2)` / `Intl.NumberFormat` 给 `"100.00"`），不是精度问题，也不是这个故障。

**真正的原因**：`BigDecimal` 自身带指数时，`toString()` 会走科学计数法——`new BigDecimal("1E+2")`、`BigDecimal.valueOf(1_000_000).setScale(-2)`、`new BigDecimal("1.23E+10")`。JS 解析 `1E+2` 得到的数值是**对的**，所以纯前端链路不受影响；坏的是 CSV / Excel 导出、以及前端直接显示 raw 文本的场景。

**修复**——关掉科学计数法，**保持 number**：

```yaml
spring:
  jackson:
    generator:
      write-bigdecimal-as-plain: true
```

**不要**用 `serializerByType(BigDecimal.class, ToStringSerializer.instance)` 全局转 string 来解决这个症状：展示精度靠前端格式化，转 string 只会让每个金额字段都要 `parseFloat`。金额转 string 只在两种情况下才是对的（前端要做金额算术并回传 / 导出链路有非 JS 解析器）。这两种情况之外把金额转成 string，是拿整个契约换一个症状。

## 6. `FAIL_ON_UNKNOWN_PROPERTIES` 反序列化报错

**症状**：前端多传了一个字段，后端报 `UnrecognizedPropertyException: Unrecognized field "xxx"`。

**原因**：Jackson 默认 `FAIL_ON_UNKNOWN_PROPERTIES = true`——反序列化遇到 DTO 没有的字段直接抛异常。

**修复**：

```yaml
spring:
  jackson:
    deserialization:
      fail-on-unknown-properties: false
```

或类级注解：

```java
@JsonIgnoreProperties(ignoreUnknown = true)
public class UserDto { ... }
```

**反例**：不要因为这个错就在 DTO 上加无用字段——前后端契约用 DTO 字段定义，多传字段忽略掉即可。

## 7. Lombok `@Data` + `@JsonIgnore` 在 getter 上不生效

**症状**：DTO 字段标了 `@JsonIgnore` 还是被序列化了。

**原因**：Jackson 把「字段 + getter + setter」合成**一个属性**看，注解只落在其中一处时，属性可能仍被另一个访问器重新暴露出来：

- 标在**字段**上最稳——整个属性（序列化与反序列化一起）被忽略。
- 想标在 getter 上，而 getter 是 Lombok 生成的——**做不到**，你没法给生成的方法加注解（`@Getter(onMethod_ = @JsonIgnore)` 那种写法各版本 IDE 支持不一，别用）。这就是「明明加了注解却没生效」的主要来源。
- 字段标了 `@JsonIgnore`，但同类里还有 `@JsonProperty("password")` 或另一个视图对象把它带出来——看起来就是「加了没用」。
- 想**掩码输出**（返回 `138****0000`）不是「忽略」，那是脱敏，属于安全规范，别用 `@JsonIgnore` 硬凑——它会把入参方向一起屏蔽掉。

**修复**：

```java
@JsonIgnore
private String password;   // ✅ 标字段：入参和出参一起屏蔽

@JsonProperty(access = JsonProperty.Access.WRITE_ONLY)
private String rawPassword;  // 只接收、不出现在响应里

@JsonIgnoreProperties("password")   // 类级等价写法
public class UserDto { ... }
```

## 8. 元旦前后的日期差一整年——pattern 里用了大写 `Y`

**症状**：`2027-01-01` 格式化出来是 `2026-01-01`，`MM-dd` 部分完全正常。全年绝大多数日子都对，只在 1 月初 / 12 月末那几天错，所以单测和日常自测都撞不到。

```java
@JsonFormat(pattern = "YYYY-MM-dd")           // ✗
String s = LocalDate.now().format(DateTimeFormatter.ofPattern("YYYY-MM-dd"));  // ✗
```

**原因**：`Y` / `YYYY` 是 **week-based-year**（ISO-8601 周年份），不是日历年份。ISO 的一周从周一开始、可能跨月跨年，元旦那几天所属的那一周常常还归在上一年，于是 `YYYY` 输出上一年。`DateTimeFormatter`、`SimpleDateFormat`、`@JsonFormat` 走的是同一套 pattern 字母，所以**这不是 Jackson 独有的坑**，只是序列化时最容易被人看见。

**修复**：日期 pattern 的年份一律小写——`yyyy-MM-dd`、`yyyy-MM-dd HH:mm:ss`。同一行里顺手核对另一处大小写：小写 `hh` 是 12 小时制（下午会输出 `01:30`），24 小时制要写 `HH`。

**注意**：真要 ISO 周历（`2026-W53-1` 这类）才该用 `YYYY`，并在那行写注释说明依据；除此之外按笔误处理。数据已经写进库的话，改 pattern 只修将来，历史值要单独核对年末那批。

## 自检清单

- [ ] 标识符 `Long`（主键 / `*_id` / 订单号 / 外部流水号）与 `BigInteger` 是否序列化为 string？（雪花 ID、订单号、用户 ID）
- [ ] 非标识符 `Long`（数量 / 页码 / 状态 / epoch 毫秒）是否**保持 number**，没被全局配置误转成 string？
- [ ] `BigDecimal`（金额）是否**保持 number**，没被全局配置误转成 string？展示精度由前端 `toFixed(2)` 负责
- [ ] `spring.jackson.generator.write-bigdecimal-as-plain` 是否设为 `true`？（防科学计数法进 CSV / Excel）
- [ ] 出问题的那份 JSON 是 Boot 的 `ObjectMapper` 产出的，还是自建 mapper / 手工拼接的？（`spring.jackson.*` 只管前者）
- [ ] 时间差 8 小时时，先分清错在 JDBC / JVM 时区 / Jackson 哪一层，而不是只改 `@JsonFormat`？
- [ ] `@JsonFormat` 是不是只写了 `pattern`、没写 `timezone`？
- [ ] API 返回的是 DTO 还是实体？是实体的话有没有双向关联？
- [ ] `FAIL_ON_UNKNOWN_PROPERTIES` 是否关闭？（兼容前端多传字段）
