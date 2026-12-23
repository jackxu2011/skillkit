# equals / hashCode 与装箱陷阱

## 核心契约

`Object.equals` 与 `hashCode` 的契约：

1. `a.equals(b) == true` → `a.hashCode() == b.hashCode()`（反之不必）
2. 同一对象多次调用 `hashCode` 返回值必须一致（前提：影响 equals 的字段不变）

违反任一条 → `HashMap` / `HashSet` 行为不可预测。

## 1. 只重写 equals 不重写 hashCode

**症状**：

```java
class User {
    String id;
    @Override public boolean equals(Object o) { ... id 相等就相等 ... }
    // ❌ 没重写 hashCode
}

Set<User> set = new HashSet<>();
set.add(new User("u1"));
set.contains(new User("u1"));  // false！
```

**原因**：`HashSet` 内部按 hashCode 分桶，两个 equals 相等的对象 hashCode 不同 → 落在不同桶 → 互相找不到。

**修复**：**永远成对重写**。IDE 的生成器本来就成对产出，别手删其中一个；只删 `hashCode` 能让「找不到元素」的症状消失一小会儿，换来的是 Map 里出现两个 equals 相等的 key。

## 2. Lombok `@Data` 不包含父类字段

**症状**：

```java
@Data
class Base { Long id; }

@Data
class User extends Base { String name; }

new User().equals(new User());  // 只比了 name，没比 id
```

**原因**：Lombok `@Data` / `@EqualsAndHashCode` 默认 `callSuper = false`，**忽略父类字段**。

**修复**：

```java
@Data
@EqualsAndHashCode(callSuper = true)   // ✅ 包含父类字段
class User extends Base { ... }
```

或团队规约：禁止 Entity / DTO 继承，所有字段都在本类。

## 3. equals 字段可变 → Map / Set 找不到

**症状**：

```java
class User {
    String name;
    @Override public boolean equals(Object o) { ... 按 name ... }
    @Override public int hashCode() { return name.hashCode(); }
}

Set<User> set = new HashSet<>();
User u = new User("a");
set.add(u);
u.name = "b";          // 修改了影响 equals 的字段
set.contains(u);       // false！但对象就在 set 里
set.remove(u);         // 也删不掉，set.size() == 1 永远在
```

**原因**：`HashSet` 用第一次 `add` 时的 `hashCode` 把对象放到桶里。修改 `name` 后 `hashCode` 变了，定位不到原桶。

**修复**：

- 作为 Map key / Set 元素的对象，**equals 用的字段必须不可变**（用 final 字段 + record）。
- 业务对象需要修改的，**别放进 Set/Map**——或用 `id` 这种不会变的字段做 equals。

## 4. record 自动生成的 equals 包含全部字段

**症状**：

```java
record UserRequest(String name, String token, Instant createdAt) {}
```

record 自动生成的 `equals`/`hashCode` 包含**所有 component**——包括 `createdAt` 这种用例上不该参与比较的字段。

**修复**：

- 需要自定义比较时，record 也可以**手动重写 equals/hashCode**。
- 或拆 record：把"标识字段"和"附属字段"分到两个类。

## 5. Long / Integer 用 `==` 比较

**症状**：

```java
Long a = 200L, b = 200L;
a == b;  // false（超出 Integer cache 范围）
a.equals(b);  // true
```

**原因**：

- `Long` / `Integer` 是对象，`==` 比较的是引用。
- JDK 缓存 `-128 ~ 127` 之间的 `Integer` 和 `Long`，超出范围每次 new 新对象。

**修复**：包装类型一律用 `.equals()` 或 `Objects.equals()`。最佳实践是 **POJO 字段一律用包装类型**（避免基本类型默认 0 导致语义模糊），但**比较时用 equals**。

## 6. 三目运算符抛 NPE——两侧类型不一致触发拆箱

**症状**：

```java
Map<String, Integer> scores = new HashMap<>();
Integer v = scores.containsKey("k") ? scores.get("k") : 0;   // ✗ NPE，栈顶就在这一行
int total = flag ? boxA : boxB;                              // ✗ boxA / boxB 有一个是 null
```

判空明明写了，还是 `NullPointerException`。

**原因**：

- 三目的两个操作数**一个是包装类型、一个是基本类型**时，整个表达式的类型按 JLS 15.25 被定为**基本类型**，于是包装那一侧被自动拆箱——`scores.get("k")` 返回 `null`（key 不存在，或值本身就存了 `null`）拆箱即 NPE。`containsKey` 只决定走哪一支，不保证那支不是 `null`。
- 同族：表达式类型是包装、接收变量是基本类型（`int total = flag ? boxA : boxB;`），赋值时同样拆箱。

**修复**：让两侧类型一致，或绕开三目。

```java
Integer v = Objects.requireNonNullElse(scores.get("k"), 0);  // JDK 9+
Integer v = scores.get("k") != null ? scores.get("k") : 0;   // 两支都按 Integer 读
```

**注意**：会拆箱的不只三目——`>` `<` `+` 这类关系与算术运算符同样拆（`Integer n = null; n > 0` 一样 NPE）。但 `==` 比较两个包装类型**不拆箱**，走引用比较，那是上面 §5 的坑。

## 7. `String.intern()` 和字符串字面量

```java
String a = "abc";
String b = new String("abc");
a == b;            // false
a == b.intern();   // true
```

**结论**：字符串比较**永远**用 `.equals()`。`==` 只用来判断"是不是同一引用"。

## 8. `WeakHashMap` / `IdentityHashMap` 的语义差别

`WeakHashMap` 的 key 是弱引用，但 **value 是强引用** —— 如果 value 间接引用了 key，key 永远 GC 不掉。

`IdentityHashMap` 用 `==` 比较，不是 `.equals()` —— 与 `HashMap` 行为完全不同。

## 9. 比较器一致性

`Comparator.compare` 必须满足：

- `compare(a, b) == 0` ⇒ `a.equals(b)`（对 `TreeMap` / `TreeSet` 强制要求，否则去重逻辑乱）

**症状**：

```java
TreeSet<User> set = new TreeSet<>(Comparator.comparing(User::getName));
set.add(new User("a", 1));
set.add(new User("a", 2));  // 被认为重复，没加入
```

**修复**：自定义 Comparator 时加 secondary key：

```java
Comparator.comparing(User::getName).thenComparing(User::getId)
```

## 自检清单

- [ ] 重写 equals 时同时重写 hashCode 了吗？
- [ ] Lombok `@Data` 子类加 `@EqualsAndHashCode(callSuper = true)` 了吗？
- [ ] equals 用的字段会不会被修改？该对象会进 Map/Set 吗？
- [ ] record 自动生成的 equals 是不是包含了不该参与比较的字段？
- [ ] Long / Integer 用 `==` 而不是 `.equals()` 比了吗？
- [ ] 三目 / 算术表达式两侧有没有混用包装与基本类型（混用即拆箱，`null` 就 NPE）？
- [ ] `TreeSet` 的 Comparator 是不是漏了 secondary key？
