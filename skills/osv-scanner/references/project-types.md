# 栈识别与各栈的扫法

## 支持的文件名（v2.8 实测清单）

扫源码时 `scan source` 自动识别这些文件，**文件名必须逐字对上**，改名就扫不到：

| 语言 / 生态 | 被识别的锁文件与 manifest |
|---|---|
| C / C++ | `conan.lock`；另支持 commit 级扫描（见下） |
| Dart | `package_config.json`、`pubspec.lock` |
| Elixir | `mix.lock` |
| Go | `go.mod` |
| Haskell | `cabal.project.freeze`、`stack.yaml.lock` |
| Java | `buildscript-gradle.lockfile`、`gradle.lockfile`、`gradle/verification-metadata.xml`、`pom.xml`\* |
| JavaScript | `bun.lock`、`package-lock.json`、`pnpm-lock.yaml`、`yarn.lock` |
| .NET | `deps.json`、`packages.config`、`packages.lock.json` |
| PHP | `composer.lock` |
| Python | `Pipfile.lock`、`poetry.lock`、`requirements.txt`\*、`pdm.lock`、`pylock.toml`、`uv.lock` |
| R | `renv.lock` |
| Ruby | `Gemfile.lock`、`gems.locked` |
| Rust | `Cargo.lock` |

带 \* 的两条（`pom.xml`、`requirements.txt`）**是 manifest 不是 resolved 锁文件**：里面写的是版本范围，OSV-Scanner 按 best-effort 抽版本，报出来的版本可能不是环境里真正装的。行为逐生态、逐抽取器不同，别把它的版本号当事实。

**不在表里的**：`pyproject.toml`、`build.gradle`（只有 `.lockfile` 才算）、`Gemfile`、`go.sum`、`Package.swift`、`Cargo.toml`。硬塞 `-L` 也不会被忽略掉——实测报 `could not determine extractor suitable to this file: "...go.sum"`（在 **stderr**）并给**退出码 127**，不是 128；不加 `-L` 让它躺在目录里被自动扫到，才是 128 那条路径。

## 识别一个项目的栈

在项目根跑一次枚举，据此决定扫法（一条命令，剪掉常见产物目录）：

```bash
find . \( -name node_modules -o -name .git -o -name target -o -name build -o -name dist \
   -o -name .venv -o -name venv -o -name vendor -o -name node_modules \) -prune -o \
  \( -name 'package-lock.json' -o -name 'yarn.lock' -o -name 'pnpm-lock.yaml' -o -name 'bun.lock' \
     -o -name 'pom.xml' -o -name 'gradle.lockfile' -o -name 'buildscript-gradle.lockfile' \
     -o -name 'go.mod' -o -name 'Cargo.lock' -o -name 'requirements*.txt' -o -name 'poetry.lock' \
     -o -name 'Pipfile.lock' -o -name 'uv.lock' -o -name 'pdm.lock' -o -name 'pylock.toml' \
     -o -name 'composer.lock' -o -name 'Gemfile.lock' -o -name 'gems.locked' -o -name 'mix.lock' \
     -o -name 'packages.lock.json' -o -name 'deps.json' -o -name 'packages.config' \
     -o -name 'pubspec.lock' -o -name 'package_config.json' -o -name 'renv.lock' \
     -o -name 'conan.lock' -o -name 'cabal.project.freeze' -o -name 'stack.yaml.lock' \
     -o -name 'verification-metadata.xml' \) -print
```

结果怎么用：

| 搜到什么 | 结论与动作 |
|---|---|
| 只有 `pom.xml` / `requirements.txt`，没有 lockfile | 能扫，但报告里**必须标**「版本来自 manifest，可能与实际安装版本不符」。Python 先 `uv pip freeze > requirements.pinned.txt` 或 `poetry export -o requirements.txt` 再扫 |
| 有 lockfile + 有 `node_modules` | 正常扫；`node_modules` 不参与源码扫描（结果以 lockfile 为准），别因为它在就重复计数 |
| 多个不同生态的锁文件（monorepo） | 一条 `-r` 全扫，报告按 `source`（来源文件）分组，不要合并成一个总数 |
| 一堆 `pom.xml`（Maven 多模块） | 一条 `-r` **不等于**扫全了 reactor，先读「多模块（reactor）」小节定口径，通常要先生成 BOM 再 `-L` |
| 什么都搜不到 | 这个仓库没有可扫的依赖声明。如实说明并停手；退出码会是 128，不要写成「未发现漏洞」 |
| 只有已构建产物（jar / 镜像 / `node_modules`） | 源码扫不出来，改走 `scan image`（镜像）或对 jar 做制品扫描 |

## 递归与忽略规则

- **不加 `-r`：只扫给定目录那一层**，子目录里的锁文件看不见。默认行为对「单项目仓库根」够用，对 monorepo 一定漏
- 加 `-r`：递归，**默认尊重 `.gitignore`**（被忽略的路径不扫）。实测同一个 monorepo，`-r` 扫到 2 个锁文件，加 `--no-ignore` 扫到 3 个
- `--no-ignore`：连被 gitignore 的路径一起扫（`vendor/`、提交前就存在的构建产物）
- `--include-git-root`：把 git 根也带上（在子目录里跑，但要整仓结果）
- `--x-exclude`：排除路径，**匹配的是绝对路径，写法很挑，写错了静默不生效、也不报错**（v2.8.1 实测，扫 `./mono` 下有 svc-a / svc-b 两个锁文件）：

  | 写法 | 结果 |
  |---|---|
  | `g:**/svc-a` | 生效（glob 必须带 `**/`，单星 `g:*/svc-a` 不跨 `/`，`g:svc-a` 直接不中） |
  | `mono/svc-a`、`./mono/svc-a` | 生效（相对扫描根写**全路径**） |
  | `r:svc-a$`、`r:/svc-a$` | 生效（正则按子串匹配，锚到结尾） |
  | 裸目录名 `svc-a`、只给父级 `mono` | **不生效**（帮助里说「裸名字算精确匹配」，实际是全路径精确比对，别指望它） |
  | `g:**/svc-a/**` | **不生效**（后面再套一层反而不中） |

  所以加完 flag 要自己验一遍：`-f json` 落盘后数 `results[].source.path` 的条数，和加 flag 前对比，少了才算生效
  ```bash
  osv-scanner scan source -r --x-exclude 'g:**/fixtures' --x-exclude 'mono/legacy' .
  ```
- 多个目标一次传：`osv-scanner scan source svc-a svc-b svc-c`（比跑三次再拼报告可靠，输出天然是同一份）

## Maven

`pom.xml` 是 manifest，靠**传递依赖解析**才能给出接近真实的清单：

- 默认走 deps.dev 的解析库算整个依赖图 → 需要联网；`Total N packages` 会明显多于 pom 里声明的直接依赖数
- `--no-resolve`：关掉传递解析，只看直接声明。**对账别的工具时先关它**，否则数量差好几倍会被当成误报
- `--data-source=native`：不查 deps.dev，改从 Maven Central 取元数据
- `--maven-registry=<url>`：私有仓 / 镜像（配 `--data-source=native` 一起用），例 `--maven-registry=https://repo.maven.apache.org/maven2/`。**实测它是替换中央仓、不是往中央仓上追加**——指到一个只放内部制品的地址，公共依赖会全部 404，所以只能指向代理了中央仓的那个地址
- `--maven-fix-management`：`fix` 时连 `<dependencyManagement>` 里那些没进解析图的依赖一起修
- 已知限制：**test 依赖不进解析出的依赖图**（测试作用域的漏洞扫不出来）；Gradle 侧 profile 支持有限，`settings.xml` 里的加密值读不了
- 会打这句警告，属正常，不用处理，但要在报告里说明「依赖图由 deps.dev 计算」：
  `Warning: enricher transitivedependency/pomxml may be risky when run on untrusted artifacts.`
- Gradle 要拿可扫的锁文件：开 `dependencyResolutionManagement { lockAllConfigurations() }` 生成 `gradle.lockfile`（格式 `group:artifact:version=configurations`），实测能被识别并解出包

### 多模块（reactor）：`-r` 不等于扫全了

扫描按**文件系统**走，一个 `pom.xml` 一个 source，**parent 没有特殊地位**（v2.8.1 实测，`parent + child` 两模块树）：

- 只给 parent（`-L pom.xml`）→ 只报 parent 自己 `<dependencies>` 里的坐标，子模块声明的依赖**一条都不出**
- `-r` 从仓库根扫 → 每个 `pom.xml` 各成一个 source，并且**会沿 `<parent>` 继承**父 pom 的真实 `<dependencies>`（父 pom 在同一棵树里即可，`child/pom.xml` 的包列表里会带上父 pom 那几条）
- `<modules>` 清单**不参与**：没列进去的目录里的 `pom.xml` 照样被扫到
- `<dependencyManagement>` 里没被任何模块真正引用的坐标**不进结果**（这是正确行为，不必补）
- 父 pom 只在私服、不在源码树里 → 它的 `<dependencies>` **不会被继承**，且静默（实测这种模块自身再没有别的依赖时直接退出码 128）

真正的死穴在传递解析：**模块依赖兄弟模块（未发布的产物 / `-SNAPSHOT`）时 deps.dev 查不到该坐标，于是该模块整棵传递依赖图被丢弃**，只剩它自己直接声明的那几条：

```text
Error running transitivedependency/pomxml enricher: failed resolution for .../app/pom.xml:
  failed resolving {Maven:com.acme:app[Concrete:1.0.0] {}}: version Maven:com.acme:core[Concrete:1.0.0]: not found
```

**退出码仍是 1，不报错**，只在 stderr 留上面这一行。实测 `parent + core + app`（app 依赖 core、core 依赖 commons-collections 与 commons-io）：pom 口径下 `app/pom.xml` 这个 source 只有它自己直接声明的那 1 个包，core 带进来的两个包全不见；把 app 对 core 的依赖换成已发布的坐标重扫，传递依赖立刻回来。内部模块越多，这条路的漏报越接近按模块数成比例 —— 所以多模块项目**不要把 pom 口径当交付结论**。

要交付就用 Maven 自己解析出来的结果，扫 CycloneDX BOM：

```bash
mvn -B -DskipTests org.cyclonedx:cyclonedx-maven-plugin:makeAggregateBom
osv-scanner scan source -L target/bom.json --format json --output-file scan.json
```

- 干净的树也能直接跑这条 goal，不必先 `package`（实测）。父 POM 已把该插件连同版本管进 `pluginManagement` 时可省版本号写 `mvn -B -DskipTests cyclonedx:makeAggregateBom`；**没管理就显式带版本，别猜 `@latest`**
- 只要一份总表 → 根上的 `target/bom.json`（aggregate 已把各模块的图并进来，实测含经兄弟模块带进来的传递依赖，且内部模块自身作为组件被 OSV 静默跳过、不产生噪声）。要「哪个模块引入的」归属 → 用绑在 `package` 阶段的 `makeBom`，逐模块各出一份 `*/target/bom.json`，多个 `-L` 一次传。**两种口径别混扫**，同一漏洞会重复计数
- `target/` 通常被 `.gitignore` 排除 → `-r` **看不见** BOM，必须显式 `-L`；反过来 `target/` 没被 ignore 时 `-r` 会把 `pom.xml` + `bom.json` + `bom.xml` 各算一份（实测同一漏洞出现 3 遍：`core/pom.xml`、`target/bom.json`、`target/bom.xml` 各一份）。所以别对构建过的 Maven 树加 `--no-ignore`
- 换口径不改名：BOM 与 pom 两条路报出来的包名都是 `group:artifact`，可以直接对数
- 不管走哪条口径，报告都要按（包名, 版本）去重：osv-scanner **跨 source 不去重**（实测多模块 pom 扫描 5 条包记录只对应 3 个不同的包），逐模块扫多份 BOM 时同样会重复

## Go

- 只认 `go.mod`（`go.sum` 不认）
- 扫源码目录时**默认开调用分析**（内部跑 govulncheck），只报代码真正调到的路径。实测一个 gin 项目：默认 16 个包里 **2 条** finding，加 `--no-call-analysis go` 后 **31 条**
- 调用分析要**能编译的 Go 工具链 + 可解析的依赖**，失败会打：
  `Failed to run code analysis (govulncheck) on '...' because govulncheck: no packages matched the provided patterns (the Go toolchain is required)`
  看到这句**别当成「扫过了」**——它在静默退回锁文件口径。先 `go mod tidy` 再重扫
- `--call-analysis=<lang>` 显式开（支持 `go`、`rust`；**rust 会执行 build script**，不可信仓库别开）；`--no-call-analysis <lang>` 关
- 两种口径都要报的时候，跑两次分别落盘（`scan.json` / `scan-full.json`），报告里标明哪个是「可达」、哪个是「全量」

## npm / yarn / pnpm / bun

- 优先 `package-lock.json` / `yarn.lock` / `pnpm-lock.yaml` / `bun.lock`；只给 `package.json` 时抽出来的是声明范围，不准
- 锁文件里的 `integrity` / `resolved` 字段缺失或伪造会让包被判定为不可解析，`fix` 报 `No dependency patches are possible`——真实仓库一般没这问题
- `fix` 用 `--strategy=in-place` 时**只能在 manifest 声明的范围内挪版本**：`package.json` 里写死 `"axios": "0.21.1"` 这种精确版本，in-place 一定出「No dependency patches are possible」，要改范围得用 `--strategy=relax -M package.json -L package-lock.json`
- npm workspace 的修复只是**部分支持**，多包工程别指望 `fix` 一把过

## Python

- 认 `Pipfile.lock`、`poetry.lock`、`uv.lock`、`pdm.lock`、`pylock.toml`、`requirements.txt`
- `requirements.txt` 常写范围（`django>=2.2`）→ 抽不准。生成全 pin 版本再扫：
  ```bash
  uv pip freeze > requirements.pinned.txt      # 或 pip freeze > ...
  osv-scanner scan source -L requirements.pinned.txt
  ```
- 一个 `requirements.txt` 一条 finding 会带一堆别名（PySEC 与 GHSA 成对出现），是同一漏洞的两个库源，不是重复计数 → 报告按 **finding 组**去重（见 `reporting.md`）

## C/C++

没有集中式包管理器，走 commit 级数据，分两种情形，用户不用额外配置：

- **submodule**：先 `git submodule update` 把 git 历史拉全，再 `osv-scanner scan source -r .`
- **vendor（直接拷进来、没有 git 历史）**：自动调 OSV 的版本推断 API 估版本与 commit

覆盖不全：**OSV 的 commit 级数据只覆盖多数而非全部 C/C++ 漏洞**，报告里要写这句限制。离线模式不支持 commit 级扫描。

## 容器镜像

```bash
osv-scanner scan image alpine:3.20                 # 本地没有会先拉
osv-scanner scan image --archive ./my-image.tar     # 离线 tar 包
osv-scanner scan image --serve alpine:3.20          # 起本地 HTML 报告，默认 8000 端口
```

- **tag 不能省**：把目录或裸镜像名传进去会直接 `"./py" is not a tagged image name`，退出码 **127**
- **Docker daemon 没起时不会静默返回空结果**：报 `Cannot connect to the Docker daemon at unix:///...` + `failed to pull container image: failed to run docker command`，退出码 **127**。看到 127 就去查环境，别写成「该镜像无漏洞」
- 扫的是**镜像里真正装了什么**：Alpine 的 `/lib/apk/db/installed`、Debian/Ubuntu 的 `/var/lib/dpkg/status`、Ubuntu chiseled 的 `/var/lib/chisel/manifest.wall`、Go 二进制、带 `cargo-auditable` 的 Rust 二进制、Java uber jar、`node_modules/`、Python site-packages 里的 wheel
- 镜像里残留的锁文件**不算数**（产物没装就没风险），这也是源码扫和镜像扫结论不同的原因
- 镜像扫描的表格会额外给：包首次引入的 layer、layer 历史与命令、基础镜像、宿主 OS/发行版

## SBOM 与自定义清单

- 标准 SBOM 直接 `-L`：`osv-scanner scan source -L bom.cdx.json`。**文件名要符合对应 SBOM 规范**，否则 `Failed to parse SBOM ...: Invalid SBOM filename`（自己拼的 `sbom.json` 就吃这个错）。反扫回去用 `--format cyclonedx-1` / `spdx-2-3` 生成
- 不支持的锁文件可以自己造一份 `osv-scanner.json`（格式与 `-f json` 输出一致，`results[].packages[].package` 填 `name`/`version`/`ecosystem`，或 commit 场景填 `name`/`commit`）：
  ```bash
  osv-scanner scan source -L "osv-scanner:/path/to/osv-scanner.json"
  ```
  放在项目里命名为 `osv-scanner-custom.json` 能被自动扫发现
- 已知限制：读 `osv-scanner.json` 时 `--format spdx-2-3` 产出是坏的（上游 issue #2192），要 SPDX 就先转成标准 SBOM

## 许可证与废弃包（顺带能拿的信息）

- `--licenses` 只出汇总；`--licenses="MIT,Apache-2.0,BSD-3-Clause"` 额外报越界项（取值用 SPDX 标识符，数据来自 deps.dev）
- `--x-flag-deprecated-packages` 报「该版本已被上游标记废弃」（experimental，别写进 CI）
- 要在配置文件里给某个包改许可证或整体忽略 → 见 `triage.md` 的 `PackageOverrides`
