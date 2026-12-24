# 安装、版本与运行环境

## 装哪个版本

只装 **v2**（`osv-scanner --version` 应 ≥ 2.0）。v1 已停止作为主文档线，命令面差别大到不能混着用。

**先查再装**——智能体常犯的错是不管三七二十一先跑一次 `brew install`：

```bash
command -v osv-scanner && osv-scanner --version || echo "NOT INSTALLED"
```

| 输出 | 动作 |
|---|---|
| 有路径且 `osv-scanner version: 2.x` | **不装、不升级**，直接开工。包管理器装的还会打 `commit: n/a` / `built at: n/a`，属正常 |
| 有路径但是 `1.x` | `brew upgrade osv-scanner`（或对应平台的升级命令），升完复查 |
| `NOT INSTALLED` | 按下表装，装完**必须再跑一次 `--version`** —— 安装成功但二进制没进 PATH 是常事（`go install` 装在 `$(go env GOPATH)/bin`，brew 装在 `/opt/homebrew/bin`），只有 `--version` 出数了才算装好 |

`--version` 里的 **`osv-scalibr version:`** 也要记进报告：锁文件的抽取逻辑在 OSV-Scalibr 里，**能识别哪些锁文件、抽得准不准由它决定**，scanner 版本相同而 scalibr 不同，结果可能不一样。同一份锁文件在不同版本下解析出的包数本来就会变，**没写明版本的报告不可复现**，所以 `--version` 的输出要原样贴进报告。

平台与安装渠道：

| 平台 | 命令 |
|---|---|
| macOS | `brew install osv-scanner` |
| Windows | `scoop install osv-scanner` 或 `winget install Google.OSVScanner` |
| Arch Linux | `pacman -S osv-scanner` |
| Alpine | `apk add osv-scanner` |
| FreeBSD / NetBSD / OpenBSD | `pkg install osv-scanner` / `pkg_add osv-scanner` |
| 从源码（需 Go ≥ 1.26.2） | `CGO_ENABLED=0 go install github.com/google/osv-scanner/v2/cmd/osv-scanner@latest` |
| 二进制 | GitHub releases 页取对应平台包（SLSA3 构建） |
| 容器 | `docker pull ghcr.io/google/osv-scanner:latest` |

`CGO_ENABLED=0` 是为了和官方 release 构建一致、避免依赖 C 编译器；只有在需要 cgo 的域名解析（Linux 上自定义 hostname lookup 之类）才改 `CGO_ENABLED=1`。

要校验二进制的来源：

```bash
slsa-verifier verify-artifact ./osv-scanner_linux_amd64 \
  --provenance-path multiple.intoto.jsonl \
  --source-uri github.com/google/osv-scanner --source-tag v2.8.1
```

## 版本承诺与命令面稳定性

同一 major 内保证**向后兼容 JSON 输出与 CLI 参数**；但 **`x` 前缀的特性随时可能在 minor 变动**（`--x-exclude`、`--x-plugins`、`--x-flag-deprecated-packages`、`--x-disable-plugins`）。写进 CI 或落盘脚本的命令**不要用 `--x-*`**，也不要用带 `[DEPRECATED]` 标记的旧名。

## v1 → v2 对照（照 v1 教程抄会踩的坑）

v2.8.1 实测：顶层保留了部分 v1 兼容层，**但子命令与输出相关 flag 是真删了**。

| v1 写法 | v2 实测行为 | 结论 |
|---|---|---|
| `osv-scanner <目录>` / `-r <目录>` / `-L x.json` / `--format json <目录>` | 仍能跑（`scan source` 的兼容入口） | 可用，但**新写的命令与 CI 一律显式写 `scan source`**，兼容层不是承诺接口 |
| `osv-scanner compare_lock a b` | **被当成目录名**：`Scanning dir compare_lock` + `failed to resolve path: stat .../compare_lock: no such file or directory`，退出码 **127** | 子命令已删，且**不会说「未知命令」**，看输出容易误判成「路径写错了」。v1 的锁文件对比没有对应替代 |
| `osv-scanner callanalysis <目录>` | 同上：`Scanning dir callanalysis`，退出码 127 | 改用 `scan source --call-analysis=<lang>` |
| `osv-scanner --report out.json` | `Incorrect Usage: flag provided but not defined: -report`，**不落盘**，退出码 127 | 改 `--format <fmt> --output-file out.json` |
| `--output` | 仍可用但打 `[DEPRECATED] (Use "--output-file" instead)` | 写 `--output-file` |
| `-S x.json` / `--sbom` | 打 `Warning: --sbom has been deprecated in favor of -L`，且**要求文件名符合 SBOM 规范**，自己拼的名字会 `Invalid SBOM filename` | 用 `-L` |
| `--experimental-exclude` / `--experimental-plugins` / `--experimental-disable-plugins` / `--experimental-no-default-plugins` | 可用，但都标 `[DEPRECATED] (use "--x-*" instead)` | 新命令写 `--x-exclude` / `--x-plugins` / `--x-disable-plugins` / `--x-no-default-plugins` |
| 隐藏子命令 `osv-scanner update -M <manifest>` | 出现在 `--help` 的子命令列表**之外**，标 `[EXPERIMENTAL]`；实测 npm 直接 `npm not yet supported` | 别用，也别写进任何文档或 CI |

`scan` 不带二级子命令（`osv-scanner scan ./dir`）等价于 `scan source`，但**读代码的人和下一个模型都得重新查一遍**，所以照旧写全。

## 非本机运行

**Docker**（扫目录要把目录挂进去，否则容器里看不到文件）：

```bash
docker run --rm -v "$PWD:/src:ro" ghcr.io/google/osv-scanner:latest \
  scan source -r /src --format markdown --output-file /src/scan.md
```

镜像扫描要能访问 Docker daemon，把宿主机的 socket 挂进去（`-v /var/run/docker.sock:/var/run/docker.sock`）——这一步给了容器 root 级宿主权限，只在一次性 CI runner 里这么干，别在开发机上常驻。

**pre-commit**（`.pre-commit-config.yaml`）：

```yaml
repos:
  - repo: https://github.com/google/osv-scanner/
    rev: v2.8.1          # 钉 tag，别用 @main
    hooks:
      - id: osv-scanner
        args: ["scan", "source", "--recursive", "--format=vertical", "--verbosity=error", "."]
```

同仓库另有 `osv-scanner-docker` 这个 id（走容器跑源码扫描）；**扫镜像不支持 `osv-scanner-docker`**，要扫镜像得用 system hook 直接调 `docker`。验证配置：`pre-commit run --all-files --verbose osv-scanner`。

## 离线模式

离线扫描对着本地库匹配，不上传任何依赖信息。代价是**调用分析与传递依赖解析在离线时都不可用**，且不支持 commit 级扫描（C/C++ 那套）。

本地库目录结构固定：

```
{local_db_dir}/osv-scalibr/<ecosystem>/all.zip      # npm / PyPI / Go / Maven ...
```

`{local_db_dir}` 由环境变量 `OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY` 指定；**没设时依次回落到 `os.UserCacheDir` → `os.TempDir`**——放临时目录等于重启就没了，正式用要显式设。

```bash
# 首次：下载库（只在 --offline* 时生效，一条命令搞定下+扫）
osv-scanner scan source --offline-vulnerabilities --download-offline-databases -r .

# 之后：完全断网也能扫
osv-scanner scan source --offline -r .
```

两个离线开关的区别，别混：

| 开关 | 含义 |
|---|---|
| `--offline` | 一切需要网络的能力全关（库不更新、无传递解析、无调用分析）。本地库不在就直接报错 |
| `--offline-vulnerabilities` | **只**让漏洞匹配走本地库；传递解析、调用分析仍可能联网。想彻底不外发数据要用它配 `--no-resolve`、`--no-call-analysis` 逐条关 |

手工准备库（无 gcloud 时用 HTTP）：从 `https://osv-vulnerabilities.storage.googleapis.com/<ECOSYSTEM>/all.zip` 取，生态清单在 `gs://osv-vulnerabilities/ecosystems.txt`，落到上面那个目录结构里。
