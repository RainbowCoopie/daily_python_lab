# 2026-12-14 · robots.txt 解析与判定

> 解析 robots.txt: UA 前缀匹配与组合并、路径最长匹配、同长 Allow 优先、* 与 $ 通配。

标签: `robots.txt` `RFC 9309` `最长匹配` `爬虫合规`

## 今天练什么

- 路径规则按字面长度取最长匹配, 同长度时 Allow 胜过 Disallow
- 同一 UA 的多个组会合并, 但具名组不会与 * 组合并
- crawl-delay 与 sitemap 明确标注为「不在 RFC 里但广泛支持」

## 目录结构

```
robots/robots/      # 核心实现
robots/tests/          # 测试（pytest，零第三方依赖也能跑）
```

## 快速开始

```bash
cd robots
python -m pytest -q
```

## 设计说明

四条必须按规范实现的规则, 少一条行为就不对:

1. **最长匹配**。`Disallow: /a` 加 `Allow: /a/b`, 那么 `/a/b/c` 允许、`/a/c` 禁止。
   如果只按"文件里出现的第一条"判断, 结果取决于书写顺序 —— 而规范说顺序无关。
2. **同长度 Allow 优先**。`Allow: /x` 与 `Disallow: /x` 同时存在时, 允许。
3. **组合并**。同一个 UA 出现多个组时, 规则合并; 但具名组与 `*` 组是两回事 ——
   只要有具名组匹配上, `*` 组就完全不参与。
4. **UA 前缀匹配**。`User-agent: Googlebot` 匹配 `Googlebot/2.1`; 反过来写 `googlebot*` 也等价。

还有一个实用提醒: `crawl-delay` 和 `sitemap` 都不在 RFC 9309 里。前者只被部分引擎支持
(Google 明确不支持), 后者被主流引擎支持。把它们当成"约定"而不是"标准"来用。

---
由 `daily_python_lab` 流水线生成，提交前通过 compileall + pytest 双闸门。
