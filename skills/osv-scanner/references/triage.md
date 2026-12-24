# 误报判定与忽略配置

## 配置文件放哪

`osv-scanner.toml`，放在**被扫文件所在的同一个目录**，**不向子目录传播**：

```
/Cargo.lock
/osv-scanner.toml            ← 只管 Cargo.lock
/child-dir/go.mod
/child-dir/osv-scanner.toml  ← 只管 go.mod
/child-dir/nested/package-lock.json   ← 没有配置生效
```

要一份配置盖住整棵树，显式传：`osv-scanner scan source -r --config=/path/to/global.toml .`（此时目录里那些 `osv-scanner.toml` 全被忽略）。

`fix` 子命令**不读 `osv-scanner.toml`** —— 想让 fix 跳过某些漏洞只能用 `--ignore-vulns=<ID>`。这是最容易踩的一条：配置文件里 ignore 了，`fix` 照样给你升。

## `[[IgnoredVulns]]` —— 按公告 ID 忽略

```toml
[[IgnoredVulns]]
id = "GHSA-jfh8-c2jp-5v3q"
reason = "未启用 JNDI lookup，log4j2.formatMsgNoLookups=true 且无远程输入"
effectiveUntil = 2026-03-31
```

- `id` 用扫描结果里给出的**主 ID**（OSV URL 上那个）。忽略一条公告会**连带忽略它的所有别名**（忽略 `PYSEC-2021-439` 会一并吃掉 `CVE-2021-44420` / `GHSA-v6rh-hp5x-86rv`），别为同一个漏洞的每个别名各写一条
- `effectiveUntil` 是日期（`YYYY-MM-DD`），到期后 ignore 自动失效。可选，但**本仓库口径要求必填**：没有到期日的例外等于永久漏报
- `reason` 技术上可选，实际必填——写清「为什么不适用」，只写「误报」/「不影响」两字的评审时按未处理

## `[[PackageOverrides]]` —— 按包忽略或改属性

匹配字段全为空 = 匹配当前目录所有包；填得越多越精确，**所有已填字段都命中才生效**。

```toml
[[PackageOverrides]]
name = "internal-.*"
nameIsRegex = true          # 正则会自动加 ^ $ 锚定，Go 正则语法；写错直接配置加载失败
ignore = true
reason = "公司内部包，走自己的补丁节奏"

[[PackageOverrides]]
name = "axios"
ecosystem = "npm"
group = "dev"               # npm 的 devDependencies、Maven 的 scope、Gradle 的 configuration
ignore = true
reason = "只在构建脚本里用"

[[PackageOverrides]]
name = "libflate"
version = "0.1.27"
vulnerability.ignore = true # 只忽略漏洞，许可证照常查
license.override = ["MIT", "0BSD"]
effectiveUntil = 2026-06-30
reason = "上游无修复版本，已加输入长度上限"
```

| 动作 | 效果 |
|---|---|
| `ignore = true` | 整个包不报漏洞、不算许可证越界 |
| `vulnerability.ignore = true` | 只不报该包的漏洞，许可证仍查 |
| `license.ignore = true` | 只放过许可证，漏洞仍报 |
| `license.override = [...]` | 改这个包算作哪些许可证（SPDX 标识符） |
| `nameIsRegex = true` | `name` 当正则，全名锚定匹配 |

`ignore = true` 的优先级**高于 `--all-packages`** —— 被忽略的包不会出现在 SBOM/JSON 的全量包清单里，做「装了哪些依赖」清单时别用它。

## Go 专属的两个开关

默认**不扫 `go.mod` 里的 `go` 指令**（那是最低语言版本，不代表实际构建用的工具链版本，容易误导）。要按 Go 版本出 finding：

```toml
ScanGoModVersion = true
GoVersionOverride = "1.24.2"   # 前面不要加 "go"，写 1.24.2
```

检测不到正确 Go 版本、或要强制某个版本时也用 `GoVersionOverride`。

## 判断是不是误报（按这个顺序，别跳）

1. **这条漏洞影响的是不是你环境里真正跑的代码？** 有 resolved 锁文件的直接看版本；只有 manifest 的（`pom.xml` / `requirements.txt` / `package.json`）先确认实际安装版本再判——扫描器报的版本可能压根不是你装的
2. **它在你项目里是不是只出现在 dev / test / 构建作用域？** 看 JSON 里包的 `groups`（scope/configuration/devDependencies）与 `Source` 文件是哪一份锁文件。`--ignore-dev` 能在 `fix` 里一次性排除
3. **可达吗？** Go / Rust 的调用分析给了 `called` 字段。`called = false` 表示代码路径没调到——这是「可缓办」的依据，**不是**「可忽略」的依据（下次改动就可能调到）
4. **有没有修复版本？** 表格里 `Fixed Version` 为空或 `--` = 上游无补丁，这类只能靠缓解措施或忽略，不能列成「升级到 X」
5. **传递依赖引进来的？** Maven 直接依赖只有 3 个却报 20 条时，先定位是谁带进来的，修在带它的那一层，而不是给传递依赖硬加 `PackageOverrides`

## 什么不该写进忽略配置

| 情形 | 为什么 | 该怎么做 |
|---|---|---|
| 「太多了先压一下」 | 一次性 ignore 几十条 = 把整份风险清单关掉 | 只忽略逐条判过的；剩下的按级别排期 |
| Critical 且未验证可利用 | 判据是推测，不是事实 | 先跑一次调用分析或确认入口点，再决定 |
| 没有 `reason` / 没有 `effectiveUntil` | 半年后没人知道为什么 | 两条都补齐 |
| 用 `ignore = true` 掩盖「这个包本来就该删」 | 忽略会让它继续留在依赖树里 | 直接移除依赖 |
| 整生态 ignore（只填 `ecosystem = "Go"`） | 等于关掉一门语言的全部检测 | 收窄到 `name` + `version` |

忽略项是**代码变更**：走正常评审（PR + 理由 + 到期日），不要本地改完就算。
