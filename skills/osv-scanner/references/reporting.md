# 输出、报告与门禁

## 选格式

`--format` / `-f` 的取值（`scan source` 与 `scan image` 同一套）：

| 格式 | 给谁 | 实测要点 |
|---|---|---|
| `table`（默认） | 终端 | 列：OSV URL / CVSS / ECOSYSTEM / PACKAGE / VERSION / FIXED VERSION / SOURCE。别名（同一漏洞的 GHSA / CVE）另起一行挤在同一格里，宽度不够会折行 |
| `vertical` | 终端、窄屏 | 按生态 → 锁文件 → 包分组，每条给 `Severity` / `Minimal Fix Version`，比 table 好读，适合贴进聊天回复 |
| `markdown` | 文档 / PR 评论 | 直接是 `| OSV URL | CVSS | ... |` 表格；**文件开头带 `Total N packages affected by ...` 汇总行**，拼报告时要么保留要么删掉，别双份 |
| `json` | 脚本 / CI / 再加工 | 唯一稳定的机器可读出口，结构见下 |
| `html` | 给人看的单文件 | 自包含约 70 KB，标题 `Vulnerability Scan Report`；`--serve` 等价于「出 HTML 并本地起服务」，默认端口 8000（`--port` 改） |
| `sarif` | 代码扫描类平台 | SARIF 2.1.0，`runs[0].results` 有条目但 `rules` 为空数组（= 0）——**Code Quality / Dependabot 那种带 rule 的视图对不上，上传 GitHub security 前知道这点** |
| `gh-annotations` | GitHub Actions | **写 stderr，不写 stdout，`--output-file` 给它只会得到 0 字节文件**。粒度是**每个来源锁文件一条** `::error file=<path>,line=1::...`（一个 monorepo 两个锁文件 = 两条），内容是那张表整体按 GitHub Actions 语法转义成一串。**会直接把 CI 标红**，只想看不想失败就别用它；抓下来另存要 `2>annotations.txt` 而不是 `--output-file` |
| `cyclonedx-1` | 交 SBOM | 实际产出 CycloneDX **1.7**（`bom-1.7.schema.json`） |
| `spdx-2-3` | 交 SBOM | SPDX 2.3 JSON |

**默认 JSON 只包含命中漏洞的包**（实测一个只写了两行的 `requirements.txt`，默认出 2 个包，加 `--all-packages` 出 5 个）。加 `--all-packages` 后有两条实测规律，统计前必须知道：

- **同一个 `source.path` 会出现两条 `results[]`**：一条装命中漏洞的包，一条装没命中的包 → 按 `source.path` 合并再计数，别 `len(results)`
- 没命中的包**根本没有 `vulnerabilities` 键** → `p['vulnerabilities']` 会 `KeyError`，用 `p.get('vulnerabilities', [])`

SBOM 反扫回去时 `source.path` 会变成 `<SBOM 文件>:<原始锁文件>`、`type` 为 `"sbom"`（不是 `"lockfile"`），按文件名匹配来源的正则要能吃这个冒号。

SBOM 两种格式（`cyclonedx-1` / `spdx-2-3`）默认同样只含命中漏洞的包，要全量清单加 `--all-packages`；但被 `PackageOverrides.ignore` 忽略的包**仍然不会出现**（配置里的 ignore 优先级高于这个开关）。做「这项目到底装了哪些依赖」的清单时别指望它给全。

## 落盘的固定写法

各格式的标准流实测如下，**统一用 `--output-file` 就不用记这张表**：

| 写法 | stdout | stderr |
|---|---|---|
| `-f json`（无 output-file） | 纯 JSON | 4 行进度 |
| `-f table` / `-f markdown`（无 output-file） | **进度行 + 汇总 + 表格全在这** | 空 |
| 任意格式 + `--output-file` | 进度行（`markdown` 还含汇总行） | `-f json` 时是进度，其余为空 |

```bash
osv-scanner scan source -r --format json     --output-file scan.json .
osv-scanner scan source -r --format markdown --output-file scan.md  .
```

- `--verbosity error` 实测只压掉 `Scanning dir` / `Starting filesystem walk` / `Scanned ... found N packages` / `End status` 这几行，汇总与表格照旧（`error` / `warn` / `info`，默认 `info`）
- `--output` 已弃用，写 `--output-file`
- 非零退出码会让 `set -e` 的脚本中断：**有漏洞就是 1**，所以要么先 `|| true` 再判码，要么显式接住

## 退出码

| 码 | 含义 | 该怎么处置 |
|---|---|---|
| 0 | 找到包，没有匹配到已知漏洞 | 可以写「OSV 未收录已知漏洞」，**不能写「无漏洞」** |
| 1 | 找到包，**有**漏洞（1–126 段留给结果相关错误） | 正常，继续出报告 |
| 127 | 通用错误 | 四个高频真因：**用了已删的 v1 子命令**（会被当目录名，日志里出现 `Scanning dir compare_lock` + `failed to resolve path`）、用了不存在的 flag（如 `--report`，先打 `Incorrect Usage` 再吐一大段帮助）、`-L` 指向不被支持的抽取器文件（`could not determine extractor suitable to this file`）、`scan image` 的环境问题（镜像名没带 tag、Docker daemon 没起）。都不是「扫过了」 |
| **128** | **一个包都没识别出来**（路径错、栈不支持、没加 `-r`、锁文件改名） | **必须回到栈识别那一步**，绝不能写进「无漏洞」 |
| 129–255 | 非结果类错误段 | 当失败处理 |

## JSON 结构与常用取法

```
results[]                       一个来源一条（加了 --all-packages 会变成同一来源两条，见下）
├─ source { path, type }        type: "lockfile" / "sbom"
└─ packages[]                   一个包一条
   ├─ package { name, version, ecosystem, purl }
   ├─ groups[]                  同一漏洞的别名合并成一组 —— 报告按这个数
   │  ├─ ids[]                  主 ID 在 [0]（PYSEC-…/GHSA-…/GO-…）
   │  ├─ aliases[]              CVE 藏在这里
   │  ├─ max_severity           字符串分数，可能为 ""（实测 Go 有 7/31 条没分）
   │  └─ experimental_analysis  { <ID>: { called, unimportant } } 只有跑了调用分析才有
   └─ vulnerabilities[]         完整 OSV 记录：id / aliases / details / affected / references / published
```

要点：**表格和「漏洞条数」都按 `groups` 数**，按 `vulnerabilities` 数会因为 PySEC/GHSA 别名重复计数（实测 django 33 条 finding，`vulnerabilities` 里混着别名）。修复版本在 `vulnerabilities[].affected[].ranges[].events[].fixed`，不在 group 里。

```bash
# 受影响包数（按来源分组）
jq -r '.results[] | "\(.source.path): \(.packages | length) 个包有 finding"' scan.json

# 只看 Critical / High 的组
jq -r '.results[].packages[] | .package as $p | .groups[]
       | select((.max_severity // "0") | tonumber >= 7)
       | "\($p.ecosystem)\t\($p.name)\t\($p.version)\t\(.ids[0])\t\(.max_severity)"' scan.json

# 抽出所有 CVE
jq -r '[.results[].packages[].groups[].aliases[] | select(startswith("CVE-"))] | unique | .[]' scan.json
```

## 用 `scripts/osv-triage.py` 出表

一条命令把 JSON 压成分级清单（标准库实现，无依赖）：

```bash
S=<本技能根目录>
python3 -I "$S/scripts/osv-triage.py" scan.json --format md --output report.md
python3 -I "$S/scripts/osv-triage.py" scan.json --min-cvss 7 --format tsv    # 进表 / 进 issue
python3 -I "$S/scripts/osv-triage.py" scan.json --only-called --fail-on-severity 9   # CI 门禁
```

| 参数 | 作用 | 退出码 |
|---|---|---|
| `--format md\|tsv\|json` | 报告表 / 可再加工的 TSV / 原始数组 | 0 正常 |
| `--min-cvss <分>` | 丢弃低于该分的组（**无 CVSS 分的也会被丢**，要留全量别加它） | 1 指定了 `--fail-on-severity` 且有命中 |
| `--only-called` | 丢掉调用分析判定「未被调用」的组（只有 Go/Rust 有该字段，其余生态不受影响） | 2 输入不是 v2 的 JSON |
| `--top <n>` | 只列前 n 行（汇总行仍按全量算） | |
| `--fail-on-severity <分>` | 达到该分即退出码 1，当门禁 | |
| `--output <file>` | 写文件，stderr 报条数 | |

列含义：级别 / CVSS / 包 / 当前版本 / **建议升级到** / 公告与 CVE / 来源锁文件 / 是否被调用。

「建议升级到」是按 OSV 的受影响区间（`introduced <= 当前 < fixed`）算出来的最小修复版本，最多给 3 个候选；**不做区间过滤会算错**——log4j-core@2.14.1 若直接取所有 `fixed` 排序，会拿到 `1.9.2` 这种别的分支线的版本，把降级当升级推荐给读者。Git commit 型区间（40 位十六进制）不参与推算，显示 `--`；只有 `last_affected` 没有 `fixed` 的同样显示 `--`，这类要在报告第 4 段写成「暂无修复版本」。脚本口径与工具自身 `FIXED VERSION` 列在 PyPI / npm / Maven / Go（含伪版本）四个生态共 145 条 finding 上逐条一致，改这个函数后要重新对一遍。

## 报告模板

交付的 Markdown 按这五段写，缺一段就还不完整：

```markdown
# <项目> 依赖漏洞扫描报告

## 1. 范围与口径
- 工具：osv-scanner <版本>｜OSV-Scalibr <版本>｜数据源：OSV.dev（Maven 传递解析走 deps.dev）
- 目标：<路径 / 镜像:tag>｜方式：`scan source -r`｜扫描时间：<UTC>
- 识别到的依赖清单：<package-lock.json ×2, pom.xml ×1 …>
- 口径：<锁文件 / manifest（版本可能与实际安装不符）>｜<全量 / 调用可达>
- 排除项：<.gitignore 命中的目录、--x-exclude 的内容>

## 2. 结论
- 共 N 条 finding，涉及 M 个包：<Critical a / High b / Medium c / Low d / 无分 e>
- 必须处理：<列出 Critical 与可远程触发的 High，一句一条>
- 与上次对比：<新增 x / 已修 y>（没有基线就写「首次扫描，无基线」）

## 3. 明细
<!-- 直接贴 osv-triage.py --format md 的表 -->

## 4. 无法通过升级解决
- <包@版本> <ID>：上游无修复版本 / 受 manifest 精确约束锁死 —— 建议缓解措施：<...>

## 5. 处置建议
| 项 | 动作 | 归属 | 期限 |
|---|---|---|---|
| <ID> | 升级到 <版本> | <模块> | <日期> |
| <ID> | 加 osv-scanner.toml 忽略（带 reason 与 effectiveUntil） | | |
| <ID> | 接受风险（说明理由） | | |
```

写法约束：**不要只贴一张 67 行的表格当结论**；Critical / High 必须逐条给动作与归属。「无法修复」要单独成段，这是读者最需要知道却最容易被表格埋掉的部分。

## CI 与门禁

**GitHub Action**（官方复用工作流，两种）：

```yaml
# .github/workflows/osv-scanner-pr.yml —— 只报本 PR 新增的漏洞
name: OSV-Scanner PR Scan
on:
  pull_request: { branches: [main] }
  merge_group:  { branches: [main] }
permissions:
  actions: read            # 上传 SARIF 给 CodeQL 需要
  security-events: write   # 上传到 security 页需要
  contents: read
jobs:
  scan-pr:
    uses: "google/osv-scanner-action/.github/workflows/osv-scanner-reusable-pr.yml@v2.8.1"
```

定期全量扫（有漏洞即失败）换 `osv-scanner-reusable.yml`，触发条件用 `schedule` + `push`。结论只以 annotations 出现在 PR 的 Files changed 页。**tag 要钉版本**，别跟 `@main`。

非 GitHub 平台的门禁自己拼，两个口径可选：

```bash
osv-scanner scan source -r --format json --output-file scan.json . || true
python3 -I "$S/scripts/osv-triage.py" scan.json --fail-on-severity 9 --top 0 >/dev/null   # 有 ≥9.0 就红
```

**两份结果做 diff（只看新增）**：官方 `osv-reporter` 无预编译包，只能 `go install github.com/google/osv-scanner/v2/cmd/osv-reporter@latest`，且明确「随时可能变」。没有 Go 工具链时改用 `jq` 比两次的 ID 集合，别为了这个装工具链：

```bash
comm -13 <(jq -r '[.results[].packages[].groups[].ids[0]] | .[]' old.json | sort -u) \
         <(jq -r '[.results[].packages[].groups[].ids[0]] | .[]' new.json | sort -u)
```
