---
name: osv-scanner
description: osv-scanner（Google 依赖漏洞扫描器）的使用口径：装与版本核对、按项目栈选扫描方式、锁文件与传递依赖、Go 调用分析、容器镜像扫描、误报忽略、修复建议与扫描报告产出。Use when 要扫项目 / 镜像的已知依赖漏洞（SCA、CVE、CVSS、GHSA），给仓库装或配 osv-scanner，判断哪些锁文件能被识别、monorepo 与 Maven 多模块为什么漏扫，把扫描结果整理成报告 / CI 门禁 / SARIF，往 osv-scanner.toml 里写忽略项，或用 fix 升依赖。即使用户没提「osv」「OSV-Scanner」，只说「扫一下这仓库有没有 CVE」「这项目依赖安全吗」「log4j 我们中招没」「CI 里加个漏洞扫描」「把扫描结果列个分级表格」，也算。不覆盖：源码缺陷扫描与 SAST、操作系统与基础镜像的补丁排期、密钥与凭证泄露检测、业务处置优先级与合规口径。
metadata:
  version: "1.0.0"
allowed-tools: Bash(osv-scanner *) Bash(osv-scanner) Bash(command -v osv-scanner) Bash(brew install osv-scanner*) Bash(brew upgrade osv-scanner*) Bash(python3 -I *) Bash(find *) Bash(go version *) Bash(go mod tidy *) Bash(uv pip freeze *) Bash(pip freeze *) Bash(poetry export *) Bash(npm ci) Bash(docker pull ghcr.io/google/osv-scanner*) Bash(docker run --rm -v *ghcr.io/google/osv-scanner*) Read Grep Glob
compatibility: Requires osv-scanner >= 2.0 (brew install osv-scanner | scoop | winget | go install github.com/google/osv-scanner/v2/cmd/osv-scanner@latest), python3 for scripts/osv-triage.py; mvn for the Maven multi-module BOM route; Docker daemon for `scan image`; Go toolchain for Go call analysis.
---

# osv-scanner 依赖漏洞扫描

**作用范围**：从「这项目用什么栈」到「一份能交付的分级漏洞报告」；**不管**源码级 SAST、发行版补丁排期、密钥泄露扫描，也不替业务定 CVE 的处置优先级。

## 硬约束

- **先核对大版本再抄命令**：`osv-scanner --version`。**v2 的子命令只有 `scan`（`source` / `image`）、`fix`、`experimental-mcp`**；v1 的 `compare_lock` / `callanalysis` 已删，写出来**不会报「命令不存在」，而是被当成一个目录名**去扫（`Scanning dir compare_lock` + `failed to resolve path`，退出码 127）。`--report` 也已删（换成 `--format` + `--output-file`），用了直接 `Incorrect Usage`。顶层 `-L` / `-r` / `--format` 和裸目录参数还留着兼容层，但**新写的命令一律带 `scan source` 子命令**，别依赖兼容路径 → [references/setup.md](references/setup.md)
- **退出码不等于扫描是否成功**：`0` 干净、`1` 有漏洞、`127` 通用错误（命令写错、路径不存在、flag 不认识）、**`128` = 一个包都没识别出来**。把 128 当「没有漏洞」是最严重的误判，等于整份报告漏报；出现 128 先回去看路径、`-r` 和栈是否被支持
- **落盘统一走 `--output-file`，别按「这个格式能不能管道」临场决定**：实测只有 `-f json` 把进度行（`Scanning dir` / `Scanned ... found N packages`）单独送到 stderr、stdout 是干净 JSON；`table` / `markdown` 的进度行和报告**混在 stdout**，`> x.md` 会把那几行一起灌进文件。写成 `osv-scanner scan source -f json --output-file scan.json <目录>` 再读文件——对每种格式都成立。唯一例外是 `-f gh-annotations`：它只写 stderr，`--output-file` 给它得到 0 字节文件
- **优先扫 resolved 锁文件，manifest 是 best-effort**：`pom.xml` / `package.json` / `requirements.txt` 里的版本范围**不等于**实际装上去的版本，报出来的版本可能根本不是你环境里的。要准确结论：给 lockfile，或给 `pip freeze` 这类全 pin 的产物。支持的清单见 [references/project-types.md](references/project-types.md)
- **monorepo 必须加 `-r`**：不加只扫给定目录本身，子项目里的锁文件一个都看不见（表现为 `No package sources found` + 退出码 128）。`-r` 默认**跳过 `.gitignore` 命中的路径**，要把 `vendor/`、构建产物一起扫才加 `--no-ignore`
- **Maven 多模块的 pom 口径会静默漏掉整棵传递依赖**：`-r` 按文件给每个 `pom.xml` 建一个 source（**parent 没有特殊地位**：只给 parent 就只能看见 parent 自己声明的那几条），但模块依赖兄弟模块 / 内部 `-SNAPSHOT` 时 deps.dev 查不到该坐标 → **该模块的整棵传递图被丢弃，退出码仍是 1**，只在 stderr 留一行 `failed resolution for ...`。要交付的结论先让 Maven 自己解析再扫 BOM：`mvn -B -DskipTests org.cyclonedx:cyclonedx-maven-plugin:makeAggregateBom` → `osv-scanner scan source -L target/bom.json`（`target/` 被 gitignore，`-r` 扫不到它）→ [references/project-types.md](references/project-types.md)
- **Go 项目默认开调用分析，数字会比依赖清单小一个量级**：扫 Go 源码目录时会跑 govulncheck，只报**代码真的调到**的那条；跟别的工具对不上数时先用 `--no-call-analysis go` 拿全量口径，再决定报告哪个。两种口径都得在报告里写明，别只说「N 个漏洞」
- **`fix` 会直接改你的 manifest 与 lockfile，没有 dry-run**：跑之前先 `git commit` 或备份；它不会重装 `node_modules`（要自己跑 `npm ci`）。可用的生态与策略有限（npm 的 in-place / relax、Maven 的 override），见 [references/remediation.md](references/remediation.md)
- **默认扫描要联网，且会把包名版本发出去**：查 api.osv.dev，Maven 传递解析还查 deps.dev。涉密仓库、内网、断网环境改离线：`--download-offline-databases` 先下一份本地库，之后 `--offline` 复用（离线时调用分析与传递解析都关）→ [references/setup.md](references/setup.md)
- **忽略项写在被扫文件所在的目录，且不向子目录传播**：`<目录>/osv-scanner.toml` 只管这一层的文件；要一份配置盖住整棵树用 `--config=/path/to/x.toml`。每条忽略**必须带 `reason`，并且默认写 `effectiveUntil`**——没有到期日的 ignore 就是永久漏报 → [references/triage.md](references/triage.md)
- **镜像扫描和源码扫描是两条命令、两套插件**：容器用 `scan image <image:tag>`（读 `/lib/apk/db/installed`、`/var/lib/dpkg/status`、二进制、`node_modules` 等**已装产物**）。把目录传进去直接 `"./x" is not a tagged image name`，daemon 没起直接 `Cannot connect to the Docker daemon` —— 两种都是**退出码 127**，不是「镜像干净」

## Quick Start：从项目到报告 5 步

- [ ] **1. 先核对，缺了才装**（别一上来就跑 `brew install`）
      ```bash
      command -v osv-scanner && osv-scanner --version || echo "NOT INSTALLED"
      ```
      | 结果 | 动作 |
      |---|---|
      | 已装且 `osv-scanner version:` ≥ 2.0 | **跳过安装**，把这两行版本号（scanner + `osv-scalibr`）记进报告，直接进第 2 步 |
      | 已装但是 1.x | 升级（macOS `brew upgrade osv-scanner`，其它平台见 `references/setup.md`），升级后复查 |
      | `NOT INSTALLED` | 按平台装（macOS `brew install osv-scanner`），装完**必须再跑一次 `--version`** 确认真的可用（PATH 没接上时 `install` 也会成功） |
      `osv-scalibr` 那行也要记——它决定哪些锁文件能被识别，同一份扫描在两个 scalibr 版本下结果可能不同 → `references/setup.md`
- [ ] **2. 识别栈**：在项目根枚举被支持的锁文件（一条 `find`，命令与全量文件名清单在 [references/project-types.md](references/project-types.md)），据此判断有没有 resolved 锁文件——只有 `pom.xml` / `package.json` / `requirements.txt` 这类 manifest 的，报告里必须标注「版本可能与实际安装不符」；`pom.xml` 出现**不止一个**就是多模块，第 3 步从 pom 口径换成 BOM 口径
      一个都没搜到 → 这个仓库没有可扫的依赖声明，如实说明并停手（硬扫会得到退出码 128，那不是「无漏洞」）
- [ ] **3. 按栈选命令**（默认全仓递归一次扫完，多服务 monorepo 也只用一条）：
      | 项目 | 命令 |
      |---|---|
      | npm / yarn / pnpm / bun | `osv-scanner scan source -r .` |
      | Maven 单模块（依赖都在公共仓） | `osv-scanner scan source -r .`（默认走 deps.dev 解析；私有仓加 `--maven-registry`；只想知道直接依赖加 `--no-resolve`） |
      | Maven 多模块 / 有内部制品 | `mvn -B -DskipTests org.cyclonedx:cyclonedx-maven-plugin:makeAggregateBom` 再 `osv-scanner scan source -L target/bom.json` —— `-r .` 在这种项目上覆盖面不够，见上条硬约束 |
      | Go | `osv-scanner scan source -r .`（默认调用分析）；要对齐全量加 `--no-call-analysis go` |
      | Python / PHP / Ruby / Rust / Dart / Elixir / .NET | `osv-scanner scan source -r .`，只有 `pyproject.toml` 而无锁文件时先 `uv pip freeze` / `poetry export` 生成 |
      | 只扫某几个锁文件 | `osv-scanner scan source -L path/to/package-lock.json -L path/to/pom.xml` |
      | 容器镜像 | `osv-scanner scan image alpine:3.20`（本地 tar 包加 `--archive`） |
      | 已有 SBOM | `osv-scanner scan source -L sbom.cdx.json`（`-S/--sbom` 已弃用） |
- [ ] **4. 扫一次，两份产出**（`scan.json` 给脚本与 CI，`report.md` 给人；跑两次扫描只会让结论更难对齐）
      ```bash
      osv-scanner scan source -r --verbosity error --format json --output-file scan.json .
      echo "scan exit=$?"                       # 0 干净 / 1 有漏洞 / 127 命令错 / 128 没识别到包
      python3 -I "$S/scripts/osv-triage.py" scan.json --format md --output report.md
      ```
      （`$S` 是技能加载时给出的本技能根目录；命令里的脚本路径必须带上它——你的 cwd 是项目目录，裸写 `scripts/...` 命中不了。`--verbosity error` 只压掉那几行扫描进度，表格照旧。Maven 多模块只把这条扫描命令的 `-r ... .` 换成 `-L target/bom.json`，落盘文件名与后面几步都不变）
      还想要工具自带的那张原始表，再补一条 `--format markdown --output-file scan.md`，别拿它替换 `report.md`
- [ ] **5. 收口**：核对退出码含义 → 按 `references/reporting.md` 的报告模板补上「范围 / 口径 / 无法修的 / 建议」四段，再交付

## 产出前自检

- [ ] 报告里写明工具与版本（`osv-scanner x.y.z` 与 `osv-scalibr x.y.z` 两行）、数据源（OSV.dev）、扫描时间与目标路径
- [ ] 环境是**先查后动**的：已装且 ≥ 2.0 就没重复安装；新装或升级过的已用 `--version` 复查过能真的调到
- [ ] 退出码已按 0 / 1 / 127 / **128** 分别处置；128 没有被当成「无漏洞」
- [ ] 说明了口径：**锁文件**还是 **manifest**（后者标注「实际安装版本可能不同」）；**全量**还是 **调用可达**（Go / Rust）
- [ ] 递归范围说清楚（是否 `-r`、是否 `--no-ignore`）；用了 `--x-exclude` 的，**已对比排除前后的来源条数**确认真的排掉了（写法不对时它静默无效）
- [ ] Maven 结果说明了口径是 **pom** 还是 **BOM**；走 pom 的已数过 stderr 里 `failed resolution` 的条数（每一条 = 一个模块的整棵传递依赖没进结果），并说明有没有开传递解析（`--no-resolve` 前后数量差很多）
- [ ] 每条 finding 有：级别、包名与当前版本、CVE / 公告 ID、修复版本（没有修复的显式写「暂无版本」而不是留空）、来源文件
- [ ] Critical / High 单独列出，并给出「升级 / 加 `osv-scanner.toml` 忽略（带到期日）/ 接受风险」三选一的处置建议
- [ ] 跑过 `fix` 的仓库：改动前已 commit，且已重装依赖并跑过测试
- [ ] 没有把「扫描 0 条」写成「该仓库无漏洞」——只写「OSV 数据库中未收录已知漏洞」
- [ ] 需要留档或进门禁的：SARIF / GitHub Action / `--fail-on-severity` 的选型与理由写在报告里

## 索引

| 需要 | 加载文件 |
|---|---|
| 各平台安装、release 二进制与校验、v1 → v2 命令对照、Docker / pre-commit / GitHub Action 接入、离线模式与本地库目录 | [references/setup.md](references/setup.md) |
| 栈识别与支持清单、锁文件 vs manifest、monorepo 与 `.gitignore`、Maven 传递解析、多模块（reactor）与 BOM 口径、私有仓、Go/Rust 调用分析、C/C++ commit 扫描、容器镜像扫描、SBOM 与自定义清单 | [references/project-types.md](references/project-types.md) |
| 误报与忽略：`osv-scanner.toml` 的 `IgnoredVulns` / `PackageOverrides` 全字段、别名联动、到期日、什么该忽略什么不该 | [references/triage.md](references/triage.md) |
| 修复：`fix` 三种策略（in-place / relax / override）各支持什么、脚本化与 JSON 输出、改文件的安全边界、Maven 与 npm 的已知坑 | [references/remediation.md](references/remediation.md) |
| 出报告：`--format` 全表与选型、退出码、JSON 结构与 jq、`scripts/osv-triage.py` 用法、报告模板、CI 门禁与 SARIF | [references/reporting.md](references/reporting.md) |
