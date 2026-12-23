---
name: rest-api-standards
description: REST API 契约规范（从零定契约时的默认口径）：成功响应不做统一包体、错误体走 RFC 7807 Problem Detail 加稳定 `code`、字段校验失败回 `errors` 数组、请求跟踪落 `X-Request-Id` 响应头而非包体、分页只回 `total` 与 `items`、时间 ISO 8601、标识符用 string、更新统一 `PUT` 不用 `PATCH`、状态或口令这类单一值的变更走子资源 `PUT`、动词端点只留 `login` / `logout` / `register`、有协议规范的端点照协议不套本约定。Use when 设计或评审 HTTP 接口、定请求与响应体的形状、定响应字段的 JSON 类型怎么给才不会让调用方拿到失真的值、错误返回形态与状态码选择、校验失败前端怎么定位到输入框、requestId 与日志跟踪落在哪里、分页排序怎么给、URL 与 HTTP 方法怎么取名；即使只说「这个接口该返回什么」「前端怎么知道哪个字段错了」「要不要包一层 success」也算。项目已经定了响应契约（统一包体、平台错误码格式）时从项目规范，本技能不覆盖它。不设计表结构与字段命名、不讲 Java 代码怎么写（异常、日志、分层），也不排查「契约定了但实际返回不对」的运行时行为。
metadata:
  version: "1.0.0"
---

# REST API 契约

**默认口径，不是唯一口径**：以下规则适用于**项目还没定响应契约**的时候。项目已经定了响应契约（自带统一包体、自定义错误码格式，或既有客户端已经按壳解析）时**照项目的来**，别拿本技能去改一个已经定型的契约——先读项目根 `AGENTS.md` / `CLAUDE.md` 与同类接口的实际返回再决定。细则拆在 `references/` 下：错误契约见 [references/error-contract.md](references/error-contract.md)，URL 与方法见 [references/url-and-methods.md](references/url-and-methods.md)。

## 硬约束

- **协议优先**：外部规范已经规定应答形状的面（OAuth2 / OIDC 的 token、introspect、revoke、`/.well-known/*`、JWK set、authorize 的重定向错误等）**照协议**——不套 RFC 7807、不加 `code`、不改状态码语义，也**不得**被统一异常处理改写。要保证这点靠「协议端点不经过 MVC 全局 advice」，并配一个断言协议形状未被改写的守卫测试；接入时从这条接着写，不要新发明一套。
- **成功响应不做包装层**：直接返回资源表示，用 HTTP 状态码表达结果（查询单个 200 + 资源；集合 / 分页 200 + 分页对象；创建 201 + 资源 + `Location` 头；更新或删除成功且无需回传 204 空体）。不返回 `{ "success": true, "data": ... }`——四条代价见 `references/error-contract.md`。
- **错误响应用 RFC 7807**，`Content-Type: application/problem+json`，并加一个机器可判的稳定 `code` 扩展字段（如 `USERNAME_TAKEN`）；前端分支只依赖 `code`，不依赖文案。框架侧用现成的 ProblemDetail 类型承载，**不自造包体类**。
- **字段校验失败必须逐条回**：用 `errors` **数组**扩展字段（`field` / `code` / `message`），嵌套与集合路径写成 `items[0].name`。**不是 `key: msg` map**（一个字段可能同时违反多条规则），也不是只回一句概括。详见 `references/error-contract.md`。
- **请求跟踪走响应头**：`X-Request-Id` 在成功与失败响应上**都带**，服务端用 MDC 把同一个值打进该请求的每一条日志；接 OpenTelemetry 时用 W3C `traceparent`，口径不变——**标识在头上，不在包体里**。失败体里可以额外放一份 `requestId`（用户截图报错时能带上），成功体不放。「日志要 requestId」**不构成**改包体的理由。
- **分页只回 `total` 与 `items`**：派生字段一律不返回（`totalPages`、`hasNext` / `hasPrevious` / `first` / `last`、`page` / `size` 都是请求参数的回声或可算出来的）。为让 `page` / `size` 确实可派生，**服务端不得静默规范化分页参数**：`size` 超上限直接 400，不截断；`page` 越界返回空 `items` 加真实 `total`，不回退到最后一页。
- **排序用 `sort=<field>,<asc|desc>`**，多字段重复该参数；未指定排序时按主键排序，保证同一份数据重复查询结果一致。
- **数据类型**：标识符 → `string`（不用数字承载 ID）；时间 → ISO 8601 字符串（如 `2026-11-07T10:30:00+08:00`），**不要**改成 `yyyy-MM-dd HH:mm:ss`；枚举 → 枚举名字符串，不输出 `ordinal`；金额 → `number`（前端负责格式化展示）；布尔 → `boolean`，字段名不带 `is` 前缀。
- **URL 与方法**：资源用名词复数（`/api/users` ✓ / `/api/getUser` ✗），嵌套最多 2 层；方法只用 `GET` / `POST` / `PUT` / `DELETE`，**不用 `PATCH`**；更新一律 `PUT`，默认口径是「只更新提交的字段、未提交的保持不变」，真做整体替换的端点必须在契约里写明「未提交字段会被清空」；`POST` 不幂等，调用方不得自动重试；请求体只放业务数据，凭据走 `Authorization` 头。细则与动词端点的例外见 `references/url-and-methods.md`。
- **单一值的变更建模成子资源**，不用动词：`PUT /api/{resources}/{id}/password`、`PUT /api/{resources}/{id}/status` ✓ / `POST /api/users/{id}/disable` ✗。
- **状态码分界照表**，不自创语义：400 参数非法 / 格式错 / 分页参数越界，401 未认证，403 已认证但无权，404 资源不存在，409 重复创建 / 唯一键冲突 / 状态冲突，422 格式正确但业务规则不通过。
- **认证类端点要不要发 `WWW-Authenticate` 是项目决定**：改了这条必须连带改认证入口（entry point / filter）的实现，**不能只改文档**。

## Quick Start：定一个新接口的契约

- [ ] Step 1: 判断这个端点归谁管——有外部协议规定应答形状？是 → 按协议，本文件不适用（见硬约束第一条）
- [ ] Step 2: 定资源与 URL：名词复数、嵌套 ≤2 层、单一值变更走子资源（`references/url-and-methods.md`）
- [ ] Step 3: 定方法与状态码：只四动词，按「成功响应」表挑码
- [ ] Step 4: 定成功响应体：资源字段直出，分页只 `total` + `items`，类型按「数据类型」表
- [ ] Step 5: 定失败响应：RFC 7807 + `code`，校验失败加 `errors` 数组（`references/error-contract.md`）
- [ ] Step 6: 补跟踪与文档：`X-Request-Id` 两头都带，契约写进接口文档后过下面的自检清单

## 产出前自检清单

- [ ] 没有协议管辖的端点被套上本文件的错误形状；若有，协议原文未被统一异常处理改写（有守卫测试）
- [ ] 成功响应无包装层，`201` 带 `Location`
- [ ] 错误响应是 `application/problem+json`，含稳定 `code`
- [ ] 字段校验失败带 `errors` 数组（`field` / `code` / `message`），不是概括一句话，也不是 `key: msg` map
- [ ] `X-Request-Id` 在成功与失败响应上都有；跟踪标识没有变成改包体的理由
- [ ] 分页只有 `total` 与 `items`；分页参数越界不会被静默截断或回退
- [ ] 时间 ISO 8601、ID 为 `string`、枚举为枚举名、金额为 `number`
- [ ] 更新一律 `PUT`（无 `PATCH`），端点已自述「未提交字段保持不变」还是「会被清空」
- [ ] URL 为名词复数；动词端点只有 `login` / `logout` / `register`，没有为新增动作开第四个
- [ ] 状态 / 口令这类单一值变更走子资源 `PUT`，没写成动词端点
- [ ] 请求体不带 token / version 等元信息，凭据在 `Authorization` 头上

## 索引

| 需要 | 加载文件 |
|---|---|
| 错误响应的字段表、`errors` 数组示例、明确被否的三种写法、加统一包体的四条代价 | [references/error-contract.md](references/error-contract.md) |
| URL 命名、为什么砍 `PATCH`、动词端点的例外清单、单一值变更的子资源范式、看着像动词的场景怎么回落成资源、状态码分界 | [references/url-and-methods.md](references/url-and-methods.md) |

## 与其它 skill 的边界

| 这件事 | 归谁 |
|---|---|
| HTTP 接口的出入参契约、错误体、分页与状态码（本 skill） | 本 skill |
| 表结构、字段与索引命名、DDL | `database-design-standards`（本仓库内） |
| 类归属哪个包、四层分工、模块拆分 | `java-layering`（本仓库内） |
| Java 侧异常怎么抛、日志记什么 | `java-style`（本仓库内） |
| 契约定了但实际返回不对（时间偏移、ID 精度丢失、序列化没生效） | `java-runtime-pitfalls`（本仓库内） |
| 项目自己已经定好的响应契约（统一包体、错误码格式） | 那份契约本身（优先级高于本文件） |
