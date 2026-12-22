# Java 集合陷阱

## 1. `ConcurrentModificationException`（foreach 里 remove）

**症状**：

```java
List<Integer> list = new ArrayList<>(List.of(1, 2, 3));
for (Integer i : list) {
    if (i == 2) list.remove(i);  // ❌ ConcurrentModificationException
}
```

**原因**：foreach 编译后用的是 `Iterator`，内部维护 `expectedModCount`，集合每次结构性修改会自增 `modCount`。下次 `next()` 检测到不一致就抛异常——这是 **fail-fast** 机制。

> 抛不抛取决于**运气**：异常在「下一次 `next()`」时才检测，删完最后一个元素就退出循环的话根本不会抛。所以「本地跑没复现」不能作为排除依据。

**修复**：

```java
// ✅ 方法1：用 Iterator.remove()
Iterator<Integer> it = list.iterator();
while (it.hasNext()) {
    if (it.next() == 2) it.remove();
}

// ✅ 方法2（推荐，JDK 8+）：removeIf
list.removeIf(i -> i == 2);

// ✅ 方法3：stream + collect 新建集合
list = list.stream().filter(i -> i != 2).toList();
```

## 2. `Arrays.asList()` 返回的是固定大小

**症状**：

```java
List<Integer> list = Arrays.asList(1, 2, 3);
list.add(4);     // ❌ UnsupportedOperationException
list.remove(0);  // ❌ UnsupportedOperationException
```

**原因**：`Arrays.asList()` 返回的是 `Arrays$ArrayList`（内部类），**不是** `java.util.ArrayList`——它是数组的视图，size 固定，但**支持 `set` 修改元素**（这点又和 `List.of` 不同）。

**修复**：

```java
// ✅ 真正可变的 List
List<Integer> list = new ArrayList<>(Arrays.asList(1, 2, 3));
List<Integer> list = new ArrayList<>(List.of(1, 2, 3));
```

## 3. `List.of()` / `Set.of()` / `Map.of()` 完全不可变

JDK 9+ 的 `List.of` 比 `Arrays.asList` 更严格：

- **不允许 null 元素**（传入 null 直接抛 NPE）
- **不能 add / set / remove**，全部 `UnsupportedOperationException`
- **Map.of** 不允许重复 key

适合做常量集合，不要用作可变容器。

## 4. `subList` 返回的是底层数组的视图

**症状**：

```java
List<Integer> all = new ArrayList<>(List.of(1, 2, 3, 4, 5));
List<Integer> sub = all.subList(1, 3);  // [2, 3]
all.add(99);
sub.get(0);  // ❌ ConcurrentModificationException
sub.add(100); // 修改 sub 也影响 all
```

**原因**：`subList` 返回的是**视图**，共享底层数组，对父集合的结构性修改会让 sub 抛异常。

**修复**：要独立副本就 `new ArrayList<>(all.subList(1, 3))`。

## 5. `Collectors.toMap` 遇到重复 key 抛异常

**症状**：

```java
Map<String, User> map = users.stream()
    .collect(Collectors.toMap(User::getName, Function.identity()));
// 如果有同名用户 → IllegalStateException: Duplicate key
```

**修复**：传入合并函数：

```java
.collect(Collectors.toMap(User::getName, Function.identity(),
    (a, b) -> b));   // 后者覆盖前者
    // 或 (a, b) -> a 保留前者
```

## 6. `Collectors.toMap` value 为 null 抛 NPE

**症状**：

```java
.collect(Collectors.toMap(User::getId, User::getNickname));
// 如果某个 nickname 是 null → NullPointerException
```

**原因**：`Collectors.toMap` 底层用 `HashMap.merge`，而 `merge` 不允许 null value。

**修复**：用 `HashMap::new` + `forEach`，或先 filter 掉 null：

```java
.filter(u -> u.getNickname() != null)
.collect(Collectors.toMap(User::getId, User::getNickname));
```

## 7. `Stream.toList()` (JDK 16+) vs `Collectors.toList()`

| 方法 | 可变性 | null 处理 |
|---|---|---|
| `Collectors.toList()` | 返回的是 `ArrayList`，**可变** | 允许 null |
| `Stream.toList()` (JDK 16+) | **不可变**（`ImmutableCollections.ListN`） | 允许 null |
| `Collectors.toUnmodifiableList()` | 不可变 | **不允许 null** |

**坑**：从 `Collectors.toList()` 改到 `Stream.toList()`，之前的 `result.add(...)` 会抛异常。改造时要核对。

## 8. `EnumMap` / `EnumSet` 性能远好于 `HashMap` / `HashSet`

key 是 enum 的场景，用 `EnumMap`：底层是数组，O(1)，比 `HashMap` 快几倍且更省内存。

## 9. `ArrayList` 删除元素 O(n)

频繁中间删除的场景，`LinkedList` 也好不到哪去（定位 O(n)，删除 O(1)，总开销相同）。**真要频繁增删用 `ArrayDeque` 当 stack/queue**，或重新设计数据结构。

## 10. `Iterator` 与并发安全集合

`CopyOnWriteArrayList` 的 iterator 是**快照**，不会抛 `ConcurrentModificationException`，但**也看不到迭代期间的新增**。写多场景性能极差（每次写都 copy 整个数组），**读多写少**才适合。

`ConcurrentHashMap` 的 iterator 是**弱一致性**——能看到部分新增/删除，不会抛异常，但不保证看到某个时刻的完整快照。

## 自检清单

- [ ] foreach 里有 remove / add？→ 用 `removeIf` 或 `Iterator.remove`
- [ ] `Arrays.asList()` 后 `add`？→ 用 `new ArrayList<>(...)`
- [ ] `List.of()` 当可变容器用了？
- [ ] `subList` 后修改了父集合？
- [ ] `Collectors.toMap` 没处理重复 key / null value？
- [ ] enum 当 key 用 `HashMap` 而不是 `EnumMap`？
- [ ] `Stream.toList()` vs `Collectors.toList()` 弄混了？
