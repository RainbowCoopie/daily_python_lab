# 2026-12-27 · HTTP 缓存指令解析

> 解析 Cache-Control(含引号内逗号)、按 max-age/s-maxage 判新鲜、按弱比较匹配 ETag。

标签: `Cache-Control` `ETag` `RFC 9111` `条件请求`

## 今天练什么

- 切分 Cache-Control 时逗号必须在引号之外 —— private="Set-Cookie, Authorization" 是合法的
- 共享缓存优先用 s-maxage, 没有才用 max-age; 私有缓存忽略 s-maxage
- If-None-Match 用弱比较: W/"1" 与 "1" 算匹配; If-Match 用强比较, 不算

## 目录结构

```
cachectl/cachectl/      # 核心实现
cachectl/tests/          # 测试（pytest，零第三方依赖也能跑）
```

## 快速开始

```bash
cd cachectl
python -m pytest -q
```

## 设计说明

**引号里的逗号**: `private="Set-Cookie, Authorization"` 是一个指令, 它的值里带逗号。
按逗号无脑 `split(",")` 会切成两段, 于是既认出一个错误的 `private="Set-Cookie`,
又多出一个叫 `Authorization"` 的指令。正确的做法是只在引号外切分(并且处理 `\"` 转义)。

**s-maxage 只对共享缓存有意义**: CDN 用 s-maxage 覆盖 max-age; 浏览器(私有缓存)则忽略它。
所以本模块的宽松/共享开关是显式的。

**新鲜度是严格小于**: `age < freshness_lifetime` 才算新鲜; 等于就已经过期。
(规范原文: "age has not yet exceeded its freshness lifetime"。)

**ETag 的强弱**: `W/"1"` 表示弱标签 —— 内容语义相同但不保证逐字节相同。
- **强比较**(If-Match、Range): 两边都不能是弱标签, 且不透明标签逐字符相同; `W/"1"` vs `"1"` 不匹配。
- **弱比较**(If-None-Match): 忽略 W/ 前缀, 只比不透明标签; `W/"1"` vs `"1"` 匹配。

---
由 `daily_python_lab` 流水线生成，提交前通过 compileall + pytest 双闸门。
