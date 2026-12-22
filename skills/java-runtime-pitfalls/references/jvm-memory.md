# JVM 内存与 GC 陷阱

## 1. Heap OOM：`java.lang.OutOfMemoryError: Java heap space`

**症状**：堆内存满，无法分配新对象。

**排查步骤**：

1. **拿堆 dump**：

   ```bash
   # 启动参数自动 dump
   -XX:+HeapDumpOnOutOfMemoryError
   -XX:HeapDumpPath=/var/log/heapdump.hprof

   # 运行时手动 dump
   jmap -dump:format=b,file=heap.hprof <pid>
   ```

2. **用 MAT / VisualVM / JProfiler 分析**：找 Dominator Tree 里占用最大的对象。
3. **典型元凶**：
   - 大集合（缓存无上限、ResultSet 一次性查百万行）
   - `ThreadLocal` 泄漏（参考 [java-concurrency.md](java-concurrency.md)）
   - 静态集合持有不该持有的引用
   - ClassLoader 泄漏（热部署场景）

**临时止血**：扩堆 `-Xmx`，但**先找原因**——盲目扩堆只是把炸弹延后。

## 2. Metaspace OOM：`java.lang.OutOfMemoryError: Metaspace`

**症状**：类元数据区满，常见于：

- 频繁动态生成类（CGLIB / Groovy / JSP 热更新）
- 反复 redeploy 但 ClassLoader 没释放
- Spring `@ConfigurationProperties` 没合理使用导致大量动态代理

**修复**：

```
-XX:MetaspaceSize=256m
-XX:MaxMetaspaceSize=512m
```

并排查动态类生成是否合理。`jcmd <pid> GC.class_histogram` 看类数量趋势。

## 3. 堆外内存 / `DirectByteBuffer` OOM

**症状**：JVM 堆充足，但报 `OutOfMemoryError: Direct buffer memory`，或 RSS 远高于 `-Xmx`。

**原因**：

- Netty / NIO / 文件映射用 `DirectByteBuffer`，走的是堆外。
- 默认 `MaxDirectMemorySize` 等于 `-Xmx`。
- 堆外内存只能等 `DirectByteBuffer` 对象被 GC 时通过 Cleaner 回收——如果晋升到老年代且很少 Full GC，堆外内存就**堆着不释放**。

**修复**：

- 显式设置：`-XX:MaxDirectMemorySize=1g`
- 监控 `BufferPoolMXBean.getMemoryUsed()`
- 高频场景手动 `((DirectBuffer) buf).cleaner().clean()`（不优雅但有效）

## 4. Full GC 频繁

**症状**：业务卡顿，监控显示 GC 暂停时间长且频率高。

**常见原因**：

| 现象 | 原因 |
|---|---|
| 老年代快速增长 | 大对象直接进老年代 / 短命对象错误地晋升 |
| 元空间增长 | 动态类生成 |
| `System.gc()` 被调 | 代码或三方库显式调用；**先别加 `-XX:+DisableExplicitGC`**（见下方注意） |
| RMI / Netty | 默认每小时一次 Full GC，可加 `-Dsun.rmi.dgc.client.gcInterval=...` 调整 |

**排查**：

> **`-XX:+DisableExplicitGC` 的连带后果**：`DirectByteBuffer` 用完靠的是 GC 触发 `Cleaner`，而堆外逼近 `MaxDirectMemorySize` 时正是靠一次 `System.gc()` 来回收（见 §3）。禁掉显式 GC 常把「GC 频繁」换成「堆外内存 OOM」。要抑制的是 STW，用 `-XX:+ExplicitGCInvokesConcurrent`——显式 GC 仍执行，只是走并发周期。

```bash
# GC 日志（推荐生产开启）
-Xlog:gc*=info:file=gc.log:time:filecount=10,filesize=20m

# 在线看
jstat -gcutil <pid> 1000
```

## 5. 选错 GC 算法

| GC | 适用 | 注意 |
|---|---|---|
| Parallel GC | 吞吐优先，批处理 | 暂停长 |
| CMS | **JDK 9 标记弃用，14 移除**，别用 | - |
| G1 | JDK 9+ 默认，**通用首选** | 堆 < 4G 没明显优势 |
| ZGC | 低延迟（亚毫秒），堆几百 GB 也稳 | JDK 11+ 实验，**JDK 15 GA**，**JDK 21 generational ZGC** |
| Shenandoah | 同 ZGC 思路，OpenJDK 提供 | 部分发行版无 |

**经验**：

- 8GB 以下堆：G1 默认就好。
- 几十 GB 堆 / 延迟敏感：ZGC（JDK 17+）。
- 不要默认参数硬上 ParallelGC——已经不是好选择了。

## 6. 启动慢

**常见原因**：

- 类加载多（Spring 大量 component scan）
- 反射 / 动态代理多
- JIT 预热慢

**优化**：

- 用 `Class Data Sharing` (CDS) / AppCDS：把常用类预编译到归档文件。
- Spring Boot 3.x + GraalVM Native Image：编译期完成大部分工作，毫秒启动。
- 减少 `@ComponentScan` 范围。

## 7. 容器化环境的内存陷阱

**症状**：Docker / K8s 里 Java 进程经常被 OOMKilled，但 JVM 堆远没满。

**原因**：

- Java 8u131 之前**不识别 cgroup 限制**，按宿主机内存算堆——上线就 OOMKilled。
- 堆外内存 + Metaspace + 线程栈也吃容器内存，**全部加起来**才是 RSS。

**修复**：

- 用 JDK 11+（cgroup 感知是默认行为）。
- 容器内存限制 = `-Xmx` × **1.5～2**（留给堆外、Metaspace、JIT、线程栈）。
- 监控 RSS 而不仅是 heap used。

## 8. 线程栈过大或线程数过多

每个线程默认 1MB 栈（`-Xss`），1000 个线程 = 1GB 内存。

**症状**：`OutOfMemoryError: unable to create new native thread`

**修复**：

- 用线程池，控制线程总数（参考 [java-concurrency.md](java-concurrency.md)）。
- 调小 `-Xss256k`（递归不深的应用够用）。
- 用虚拟线程（JDK 21+ `Thread.ofVirtual()`）—— I/O 密集场景万级并发轻松。

## 自检清单

- [ ] 是否开了 `-XX:+HeapDumpOnOutOfMemoryError`？
- [ ] GC 日志开了吗？(`-Xlog:gc*`)
- [ ] 容器内存限制 vs `-Xmx` 留 buffer 了吗？
- [ ] Metaspace 上限设了吗？
- [ ] 用的 GC 算法和堆大小匹配吗？
- [ ] 线程数有上限吗？是否考虑虚拟线程？
