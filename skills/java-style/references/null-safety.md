# null 安全：`Optional` 边界与可空注解

一句话判据：**「可能没有」→ 返回 `Optional<T>`；「可能是零个」→ 返回空集合；「字段本来就可能是 null」→ 标可空注解。**

## `Optional` 的允许与禁止位置

| 位置 | 判定 | 理由 / 替代 |
|---|---|---|
| 方法返回类型 | ✓ | 这就是它的设计用途 |
| 方法参数 | ✗ | 用重载，或标 `@Nullable` 的参数 |
| 字段 | ✗ | 序列化支持差、极易误用；用可空字段 + 注解 |
| `Optional<List<T>>` | ✗ | 直接返回空集合 |
| `Optional<Optional<T>>` | ✗ | 展平 |
| 框架签名给的 `Optional`（`findAny()` / `findFirst()` / `findById()`） | ✓ | 照用，不要 unwrap 再包回去 |

未判空的 `get()` 就是一枚等第一个空用例触发的 `NoSuchElementException`：改 `orElse` / `orElseGet` / `orElseThrow` / `map` / `flatMap` / `ifPresent`。

## 用哪套注解

一个仓库只用**一套** nullability 注解。混用（JSR-305 + Spring + JetBrains）等于让静态分析各信一边，标了也白标。

- 项目没选定过 → 用 **JSpecify**（`org.jspecify.annotations`）。
- 项目已经在用别的体系 → 沿用项目那套，**不要在同一仓库里开第二套**。
- 注解依赖从哪来（已随框架传递进来，还是要显式声明依赖）**按本项目实际依赖确认**：跑 `mvn dependency:tree`（或项目等价命令）看，别照抄别的项目的结论——不同 Spring Boot / 框架版本传递关系不一样。

## `@NullMarked` 放在 `package-info.java`

包级声明，**不在每个类上重复**：

```java
@NullMarked
package com.example.app.auth.config;

import org.jspecify.annotations.NullMarked;
```

给有业务含义的包各放一份（`config/`、`service/`、`dal/`、`remote/`、`entity/`、`dto/`、`constant/`、`security/` 等，按项目实际包名列）。

`@NullMarked` 的意思是「本包内默认非空，**除非另标**」——它是默认值，不是禁令。包内确实可能为 null 的东西继续标：

```java
@Nullable private String email;
```

## 和 schema 的关系

可空的数据库列**仍然是** `@Nullable`：`@NullMarked` 不改表结构说的话，它只是把「可能为空」从隐性变成显性。字段可不可空以 schema 为准，不以注解为准；反过来，代码里标了 `@Nullable` 但列是 `NOT NULL` 也是信号，去核对哪边错了。

## 数据对象里的 null 是正常状态

「用户没填邮箱」时 `email` 就是 `null`——这种**缺席属于正常取值**的字段，用可空字段加注解，不要为了消灭 null 把它包成 `Optional` 字段或强行给个空串（空串和没填是两件事）。
