# Daily Python Lab · 索引

每个工作日在本地 ollama 辅助下生成一个小而完整的 Python 工程，编译与测试全绿后才提交。技术栈覆盖 CPython / FastAPI / 爬虫 / RPA / LLM / CV 标注。

| 日期 | 项目 | 技术点 |
|---|---|---|
| 2027-01-02 | [平滑加权轮询调度](./projects/2027-01-02__swrr) | 负载均衡 · 加权轮询 · SWRR · nginx 算法 |
| 2027-01-01 | [布隆过滤器](./projects/2027-01-01__bloom) | 布隆过滤器 · 概率数据结构 · 双哈希 · 去重 |
| 2026-12-31 | [LRU + TTL 缓存](./projects/2026-12-31__ttlcache) | LRU · TTL · 缓存淘汰 · 可注入时钟 |
| 2026-12-30 | [Base64 变体与规范校验](./projects/2026-12-30__b64x) | Base64 · base64url · RFC 4648 · 非规范编码 |
| 2026-12-29 | [编辑距离与模糊匹配](./projects/2026-12-29__fuzzy) | Levenshtein · Damerau · 相似度 · 模糊匹配 |
| 2026-12-28 | [gitignore 风格路径匹配](./projects/2026-12-28__ignorefile) | gitignore · 通配匹配 · 取反 · 路径过滤 |
| 2026-12-27 | [HTTP 缓存指令解析](./projects/2026-12-27__cachectl) | Cache-Control · ETag · RFC 9111 · 条件请求 |
| 2026-12-26 | [语义版本比较与约束](./projects/2026-12-26__semverkit) | SemVer · 版本比较 · 约束匹配 · 依赖管理 |
| 2026-12-25 | [cron 表达式解析与下次触发](./projects/2026-12-25__cronkit) | cron · 定时任务 · Vixie OR 规则 · 日期计算 |
| 2026-12-24 | [文件类型嗅探（魔数）](./projects/2026-12-24__magic) | magic bytes · MIME · 上传校验 · ZIP 家族 |
| 2026-12-23 | [JSON Patch (RFC 6902)](./projects/2026-12-23__jsonpatch) | JSON Patch · JSON Pointer · RFC 6902 · 原子性 |
| 2026-12-22 | [Webhook 签名校验](./projects/2026-12-22__webhooksign) | HMAC · webhook · 重放防护 · 常量时间比较 |
| 2026-12-21 | [原子写入与文件锁](./projects/2026-12-21__atomicfile) | 原子写 · os.replace · fsync · 文件锁 |
| 2026-12-20 | [RAG 文本分块](./projects/2026-12-20__chunker) | RAG · 分块 · 中文句子边界 · 重叠控制 |
| 2026-12-18 | [一致性哈希环](./projects/2026-12-18__hashring) | 一致性哈希 · 虚拟节点 · 分片 · 稳定哈希 |
| 2026-12-17 | [可复现随机采样](./projects/2026-12-17__samplekit) | 蓄水池抽样 · 加权抽样 · 定种洗牌 · 算法 |
| 2026-12-16 | [相对时间与时长的人话表示](./projects/2026-12-16__timeago) | 相对时间 · 阈值表 · 中文文案 · 时长格式化 |
| 2026-12-15 | [logfmt 结构化日志](./projects/2026-12-15__logfmt) | logfmt · 日志格式 · 转义规则 · 序列化/解析 |
| 2026-12-14 | [robots.txt 解析与判定](./projects/2026-12-14__robots) | robots.txt · RFC 9309 · 最长匹配 · 爬虫合规 |
| 2026-12-12 | [URL 拼装与查询参数](./projects/2026-12-12__urlkit) | URL · urljoin 坑 · 百分号编码 · 查询参数 |
| 2026-12-11 | [校验和清单](./projects/2026-12-11__cksum) | sha256sum · 清单格式 · 路径转义 · 完整性校验 |
| 2026-12-10 | [正则风险体检](./projects/2026-12-10__redos) | ReDoS · star height · 静态体检 · 假阳性意识 |
| 2026-12-09 | [进度与 ETA 估算](./projects/2026-12-09__progress) | 进度条 · EMA 平滑 · ETA 精度 · 渲染节流 |
| 2026-12-08 | [安全模板填充](./projects/2026-12-08__promptfill) | 模板渲染 · 占位符 · 避免求值 · 缺变量聚合 |
| 2026-12-06 | [CSV 方言探测](./projects/2026-12-06__dialect) | CSV · 编码探测 · 分隔符 · 试解析 |
| 2026-12-05 | [分页：页码与游标](./projects/2026-12-05__paging) | 分页 · keyset · base64url 游标 · off-by-one |
| 2026-12-04 | [分层配置合并与来源追踪](./projects/2026-12-04__configmerge) | 配置分层 · 环境变量 · 类型转换 · 来源追踪 |
| 2026-12-03 | [幂等键状态机](./projects/2026-12-03__idemkey) | 幂等键 · 三态与租约 · 载荷指纹 · 重复提交 |
| 2026-12-02 | [日志轮转与保留](./projects/2026-12-02__logrot) | 日志轮转 · inode · copytruncate · 运维 |
| 2026-12-01 | [限流器（固定窗口 / 滑动窗口 / 令牌桶）](./projects/2026-12-01__ratelimit) | 限流 · 边界尖峰 · 令牌桶 · 可注入时钟 |
| 2026-11-30 | [文本差异（行级 + 词级）](./projects/2026-11-30__textdiff) | diff · 中文切分 · 统一格式 · difflib |
| 2026-11-29 | [对话上下文预算裁剪](./projects/2026-11-29__ctxbudget) | token 估算 · 上下文窗口 · 消息裁剪 · LLM 工程 |
| 2026-11-28 | [时区偏移与时间戳解析](./projects/2026-11-28__tzoff) | RFC 3339 · 时区偏移 · -00:00 语义 · datetime |
| 2026-11-27 | [文本等价归一](./projects/2026-11-27__textfold) | Unicode 归一 · casefold · 不可见字符 · 去重键 |
| 2026-11-26 | [声明式配置校验](./projects/2026-11-26__confcheck) | 配置校验 · 错误聚合 · 类型严格性 · 字段路径 |
| 2026-11-25 | [JSON 结构比对](./projects/2026-11-25__structdiff) | JSON Pointer · RFC 6902 · 配置对比 · 边界语义 |
| 2026-11-24 | [重试策略与重试预算](./projects/2026-11-24__retrykit) | 重试风暴 · 退避抖动 · 幂等性 · HTTP 状态分类 |
| 2026-11-22 | [容量与时长换算](./projects/2026-11-22__unitconv) | 单位换算 · IEC/SI 前缀 · 歧义检测 · 配置解析 |
| 2026-11-21 | [下载文件名与分段请求解析](./projects/2026-11-21__httpname) | HTTP 头 · RFC 6266 · 中文文件名 · Range |
| 2026-11-20 | [日志模板挖掘](./projects/2026-11-20__logmine) | 日志分析 · Drain 算法 · 模板聚类 · 运维 |
| 2026-11-19 | [金额舍入与格式化](./projects/2026-11-19__moneyfmt) | Decimal · 财务舍入 · 整数分 · 浮点陷阱 |
| 2026-11-18 | [目录清单对账（新增/删除/修改/改名/移动）](./projects/2026-11-18__dirdigest) | 文件清单 · SHA-256 · 改名检测 · 归档校验 |
| 2026-11-17 | [Windows 文件名清洗](./projects/2026-11-17__winname) | 文件名 · 保留设备名 · 路径穿越 · 爬虫/下载 |
| 2026-11-16 | [证件与卡号校验和脱敏](./projects/2026-11-16__cnvalid) | 身份证校验 · 统一社会信用代码 · Luhn · 数据脱敏 |
| 2026-11-15 | [近似重复检测（SimHash / MinHash）](./projects/2026-11-15__simdup) | SimHash · MinHash · 去重 · RAG 预处理 |
| 2026-11-13 | [中文数字与金额大写互转](./projects/2026-11-13__cnnum) | 中文数字 · 金额大写 · 财务场景 · 往返验证 |
| 2026-11-12 | [导出表格的字段保护](./projects/2026-11-12__xlsafe) | CSV 注入 · BOM · 长数字 · 数据管线 |
| 2026-11-11 | [ISO 周与工作日边界计算](./projects/2026-11-11__isoweek) | 日期边界 · ISO 8601 · 报表周期 · 62 周年 |
| 2026-11-10 | [乱码检测与修复建议](./projects/2026-11-10__mojibake) | 编码 · 乱码修复 · GBK/UTF-8 · 启发式打分 |
| 2026-11-09 | [显示宽度与表格对齐](./projects/2026-11-09__widegrid) | 终端渲染 · East Asian Width · CJK 对齐 · stdlib |
| 2026-11-08 | [取值监控与变更告警](./projects/2026-11-08__watch_value) | 监控预警 · 快照比对 · RPA 场景 · stdlib |
| 2026-11-08 | [Excel 地址与列名解析器](./projects/2026-11-08__sheetref) | Excel · RPA 场景 · 双射进制 · A1 引用 |
| 2026-11-08 | [ComfyUI 工作流图校验器](./projects/2026-11-08__comfy_graph) | ComfyUI · DAG · 拓扑排序 · 环检测 |
| 2026-11-08 | [任意进制双向转换器](./projects/2026-11-08__algo_base_convert) | CPython · 算法 · stdlib · 边界值 |

---

共 54 个项目。最近更新: 2027-01-02
