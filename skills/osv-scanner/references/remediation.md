# 修复：`osv-scanner fix`（guided remediation）

## 先确认能不能修、值不值得修

`fix` 会**直接改写你的 manifest 与 lockfile**，且**没有 dry-run**。跑之前：

```bash
git status --porcelain                 # 必须干净，否则改动混进未提交的工作区没法回退
git add -A && git commit -m "wip: before osv-scanner fix"   # 或 cp 一份备份
```

上游自己的告警原样适用：**不要对不可信仓库跑 `fix`** —— 它会调包管理器、可能执行 install script、可能跟随项目里声明的外部 registry。

## 只支持这些组合

| 生态 | 文件 | 可用策略 |
|---|---|---|
| npm | `package-lock.json`（锁文件） | `in-place` |
| npm | `package.json`（manifest） | `relax` |
| Maven | `pom.xml`（manifest） | `override` |

其它生态（Go / Python / Rust / PHP / Ruby / .NET…）**没有修复能力**：`fix` 只负责扫描和建议。对这些栈，报告里给「升级到哪个版本 + 谁来改」，不要跑 `fix`。

## 三种策略

```bash
osv-scanner fix --strategy=in-place -L path/to/package-lock.json
osv-scanner fix --strategy=relax   -M path/to/package.json -L path/to/package-lock.json
osv-scanner fix --strategy=override -M path/to/pom.xml
```

| 策略 | 做什么 | 代价 |
|---|---|---|
| `in-place` | 只在**现有约束范围内**换锁文件里的版本 | 风险最低，修得也最少。manifest 写死精确版本（`"axios": "0.21.1"`）时必然 `No dependency patches are possible` |
| `relax` | 按 manifest 重算整个依赖图、取尽量新的版本 | 修得最多，但依赖图可能大幅变动，需要完整回归 |
| `override` | Maven：升直接依赖 + 往 `<dependencyManagement>` 写版本覆盖 | 覆盖是强制的，可能撞上游的版本假设 |

跑完**不会重装依赖**：npm 侧要自己 `npm ci`；`fix` 也不会替你跑测试。

## 收窄范围（推荐先窄后宽）

```bash
osv-scanner fix --strategy=relax -M package.json -L package-lock.json \
  --min-severity=8 --max-depth=2 --ignore-dev --no-introduce --apply-top=3
```

| flag | 作用 |
|---|---|
| `--min-severity=<分>` | 只考虑 CVSS ≥ 该值。**没有 CVSS 分的不会被排除**（别当成过滤干净了） |
| `--max-depth=<n>` | 只看依赖深度 ≤ n；`1` = 仅直接依赖，`-1` = 全部（默认） |
| `--ignore-dev` | 排除只影响 devDependencies 的漏洞 |
| `--vulns=<ID,...>` | 白名单：只修这些 |
| `--ignore-vulns=<ID,...>` | 黑名单：跳过这些。**`fix` 不读 `osv-scanner.toml`，排除只能靠它** |
| `--upgrade-config=[包名:]level` | 限制升级幅度：`major`（默认）/ `minor` / `patch` / `none`；可重复、可按包名分别设 |
| `--no-introduce` | 排除会**引入新漏洞**的补丁 |
| `--apply-top=<n>` | 只应用最好的前 n 个补丁（默认 `-1` 全应用）。适合脚本里逐个试 |
| `--maven-fix-management` | Maven：连 `<dependencyManagement>` 里没进解析图的依赖一起修 |
| `--maven-registry=<url>` / `--data-source=native` | 私有仓 / 不走 deps.dev |

## 不要用的开关

**`--interactive` 是给 TUI 用的**（方向键 + Enter + TAB 选策略），智能体跑在非交互 shell 里会直接挂住。**只用非交互模式 + `--format json`**。

## 脚本化读结果

```bash
osv-scanner fix --strategy=relax -M package.json -L package-lock.json --format json > fix.json
```

顶层键：`path` / `ecosystem` / `strategy` / `vulnerabilities` / `patches`。

- `vulnerabilities[]`：`{id, packages[{name,version}], unactionable}` —— `unactionable: true` 表示这条**没有任何可行补丁**（要么上游没修，要么约束锁死），报告里要单列成「无法通过升级解决」
- `patches[]`：可执行的改动，按推荐度排序；`packageUpdates` 为 `null` 表示当前状态下没有可应用的补丁
- 文本模式的机器可读行（比 JSON 稳定，适合 CI 里 grep）：`UPGRADED-PACKAGE: <包>,<旧>,<新>`、`FIXED-VULN-IDS: <ID,...>`、`REMAINING-VULNS: <n>`、`UNFIXABLE-VULNS: <n>`

## 计数和 scan 对不上是正常的

| 差异 | 原因 |
|---|---|
| `fix` 报的漏洞数 < `scan` | `fix` 用的是**筛选后**的集合（`--min-severity` / `--max-depth` / `--ignore-dev`），且**不把同一漏洞的别名归组**（scan 会把 PYSEC 与 GHSA 合成一条） |
| 同一个 OSV ID 影响包的两个版本 | `scan` 与 `fix --strategy=in-place` 记 **2 条**，`fix --strategy=relax` 记 **1 条** |

报告里引用两边的数字时**必须标明来源命令**，否则看起来像自相矛盾。

## npm 与 Maven 的已知盲区

- npm：**非 registry 依赖不评估**（本地路径、URL、Git 依赖）；`peerDependencies` 解析不准（按 `--legacy-peer-deps` 处理）；`overrides` 字段在解析时被忽略；**workspaces 只部分支持**
- Maven：`<dependencyManagement>` 中未进入解析图的依赖默认不管（要 `--maven-fix-management`）；profile 支持有限；`settings.xml` 里的加密值读不了
- 离线：`fix` 支持 `--offline-vulnerabilities` / `--download-offline-databases`，但重新解析依赖图本身仍需能取到包元数据

`fix` 之后必做的收口：重装依赖 → 跑测试 → 再扫一次 `scan source` 确认数字下降。**没跑过测试的 fix 结果不算交付**。
