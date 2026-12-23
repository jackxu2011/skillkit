# 用测试守住分层

> 分层的规则如果只能靠评审读代码，它一定会漂。这一页给现成的卡控：环依赖交给构建插件，依赖方向与对象串层交给 ArchUnit。**按档位选规则集，别一次全上**——规则越多越容易被加豁免，最后形同虚设。
>
> 下面的 API 按 ArchUnit 1.4.x 写；具体版本跟项目 BOM 或已引入的版本走，别在技能里换版本。

## 第一层：环依赖与版本上界（A 档就要）

```xml
<plugin>
  <groupId>org.apache.maven.plugins</groupId>
  <artifactId>maven-enforcer-plugin</artifactId>
  <executions>
    <execution>
      <id>enforce</id>
      <goals><goal>enforce</goal></goals>
      <configuration>
        <rules>
          <banCircularDependencies/>
          <requireUpperBoundDeps/>
        </rules>
      </configuration>
    </execution>
  </executions>
</plugin>
```

模块之间的环 Maven 能看出来，**包之间的环看不出来**，所以还要下面那条 slices 规则。

## 第二层：ArchUnit 测试

依赖（版本按项目实际取，别写 `LATEST`）：

```xml
<dependency>
  <groupId>com.tngtech.archunit</groupId>
  <artifactId>archunit-junit5</artifactId>
  <version>1.4.1</version>
  <scope>test</scope>
</dependency>
```

### A 档：分层方向 + 包环（这三条就够）

```java
import static com.tngtech.archunit.library.Architectures.layeredArchitecture;
import static com.tngtech.archunit.library.dependencies.SlicesRuleDefinition.slices;

@ArchTest
static final ArchRule layers = layeredArchitecture()
        .consideringAllDependencies()
        .layer("Entry").definedBy("..web..", "..job..", "..listener..")
        .layer("Service").definedBy("..service..")
        .layer("Dal").definedBy("..dal..")
        .layer("Remote").definedBy("..remote..")
        // 入口只被框架调用，不被别的层回头依赖
        .whereLayer("Entry").mayNotBeAccessedByAnyLayer()
        .whereLayer("Service").mayOnlyBeAccessedByLayers("Entry")
        .whereLayer("Dal").mayOnlyBeAccessedByLayers("Service")
        .whereLayer("Remote").mayOnlyBeAccessedByLayers("Service");

@ArchTest
static final ArchRule noPackageCycles = slices()
        .matching("{basePackage}.{module}.(*)..")
        .should().beFreeOfCycles();
```

`matching("..{module}.(*)..")` 里的 `(*)` 就是「顶层包的这一段算一个 slice」，所以 `dal` 反过来依赖 `service` 这种环会被它抓到。

### B 档（有领域层）追加三条

```java
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;

// 1. domain 不许 import 存储 / 远程技术类型
@ArchTest
static final ArchRule domainHasNoTechnicalImports = noClasses()
        .that().resideInAPackage("..domain..")
        .should().dependOnClassesThat().resideInAnyPackage(
                "org.apache.ibatis..", "com.baomidou.mybatisplus..",
                "org.springframework.data..", "redis..", "feign..", "org.apache.kafka..");

// 2. 端口接口只能被 dal / remote（与测试）实现或依赖
@ArchTest
static final ArchRule gatewaysOnlyImplementedByAdapters = classes()
        .that().resideInAPackage("..domain.gateway..")
        .and().areInterfaces()
        .should().onlyHaveDependentClassesThat()
        .resideInAnyPackage("..dal..", "..remote..", "..test..");

// 3. PO 不外泄：web / service 不得依赖 dal 里的表映射对象
@ArchTest
static final ArchRule poStaysInDal = noClasses()
        .that().resideInAnyPackage("..web..", "..service..")
        .should().dependOnClassesThat().resideInAPackage("..dal.database..");
```

### 要对外发布契约时再加一条

```java
@ArchTest
static final ArchRule clientStaysThin = noClasses()
        .that().resideInAPackage("..client..")
        .should().dependOnClassesThat().resideInAnyPackage("..dal..", "..remote..", "..domain..");
```

### 被测范围

```java
@AnalyzeClasses(packages = "{basePackage}", importOptions = ImportOption.DoNotIncludeTests.class)
class ArchitectureTest { /* 上面的 @ArchTest 字段 */ }
```

## 接进 CI

- ArchUnit 测试就是普通单测：**必须落在会跑的那条命令里**（`mvn test` / `./mvnw verify`）。不要挂 `@Tag` 被默认排除、也不要只写在某个业务域模块里——被排除或没人跑的架构测试等于没有。
- 失败信息会列出「哪个类违反、依赖了哪个类」。**照它改代码，不要加豁免**；确需过渡期豁免就写明「豁免 + 到期条件」，否则它会永久留下。

## 报错怎么读

| 报错 | 通常意味着 | 处置 |
|---|---|---|
| `beFreeOfCycles` 命中 | 两个包互相依赖 | 把公共部分下沉（`core` / 契约包），不是新建桥接模块 |
| `domainHasNoTechnicalImports` 命中 | 端口没做倒置，或实体上挂着 MyBatis / JPA 注解 | 注解退回 `dal/` 的 PO，端口接口留在 `domain/` |
| `layers` 报「Service accessed by Entry/Dal…」 | Controller 直接调 mapper，或 `dal` 反向依赖上层 | 编排挪进 `service/`；倒置的依赖改走端口 |
| `poStaysInDal` 命中（B 档） | 表映射对象被当返回值往外传 | 加一层 `dto`，**或承认这个模块该走 A 档** |

最后一条重要：**规则反复被违反，先怀疑档位选错**，而不是继续加规则。A 档允许实体上浮、B 档要求倒置，选错档比违规更难收拾。
