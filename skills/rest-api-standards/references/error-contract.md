# 错误响应契约

## 统一形状：RFC 7807 Problem Detail

`Content-Type: application/problem+json`：

```json
{
  "type": "about:blank",
  "title": "用户名已被占用",
  "status": 409,
  "detail": "登录标识 admin 已属于某个现有账号",
  "instance": "/api/users",
  "code": "USERNAME_TAKEN"
}
```

| 字段 | 说明 |
|---|---|
| `type` | 问题类型 URI，默认 `about:blank`；有稳定错误标识时指向它 |
| `title` | 人类可读的简短概括 |
| `status` | HTTP 状态码，与实际响应状态一致 |
| `detail` | 针对本次的具体说明，**不得含敏感信息**（口令、token、内部 SQL、堆栈） |
| `instance` | 出问题的请求路径 |
| `code` | 扩展字段，机器可判的稳定标识（如 `USERNAME_TAKEN`）；**前端分支只依赖它，不依赖文案** |

不用数字错误码前缀体系（`A`/`B`/`C` + 4 位之类），除非项目规范另有规定。框架侧用现成的 `ProblemDetail` 与全局 advice 承载，**不自造包体类**。

## 字段校验失败：`errors` 扩展数组

参数校验失败不能只回一句概括——前端要能定位到具体输入框：

```json
{
  "type": "about:blank",
  "title": "Bad Request",
  "status": 400,
  "detail": "请求体不合法",
  "instance": "/api/users",
  "code": "VALIDATION_FAILED",
  "errors": [
    { "field": "username", "code": "NOT_BLANK", "message": "登录标识不能为空" },
    { "field": "password", "code": "SIZE", "message": "口令至少 8 个字符" }
  ]
}
```

| 字段 | 说明 |
|---|---|
| `field` | 违规字段在请求体里的路径；嵌套与集合写成 `items[0].name` |
| `code` | 该条违规的稳定标识（约束名，如 `NOT_BLANK` / `SIZE`） |
| `message` | 给人看的一句话，不得含敏感信息 |

**必须是数组，不是 `key: msg` map**，三个理由：① 一个字段可能同时违反多条规则（`@NotBlank` + `@Size`），map 只留得下一条；② 前端要认稳定 `code` 而不是文案；③ `items[0].name` 这种路径当 map key 会被点号与方括号搞出歧义。

顶层 `code` 仍是 `VALIDATION_FAILED`（这一类失败的标识），`errors` 是它的明细，**两者不互相替代**。

## 三种写法明确否掉

| 写法 | 为什么不行 |
|---|---|
| `success=false` 时把错误塞进 `data` | `data` 有两种形状，靠布尔判别；每个消费方都得先分支再解析 |
| 顶层加 `error` 字段与 `msg` 并列 | 与 `msg` 职责重叠，说不清 `msg` 是给人看还是给机器判 |
| `key: msg` 的校验错误 map | 见上一条的三个理由 |

## 加统一包体的代价（有人提 `{ requestId, success, data, msg }` 时按这四条回答）

1. **`success` 是第二份真相**：状态码已经表达成功 / 失败，两者会不一致，客户端还得先解包才知道要不要看状态码。
2. **丢互操作**：前端与通用 HTTP 客户端按 `application/problem+json` 直接读 `status` / `code` / `errors`；包一层后每个消费方都要先剥壳，`code` 与逐条校验错误都换了位置。
3. **流式响应包不了**：SSE 是逐块透传的。
4. **既有约定要重新定义**：`201` + `Location`、`204` 空体、分页 `{ total, items }` 全得塞进 `data` 里另立规矩。

**反过来说**：项目已经定了统一包体（内部平台规范、既有前端 SDK 按壳解析）时，照项目的走——这四条代价是「从零定契约」时的判据，不是让你去改一个已经跑着的系统。
