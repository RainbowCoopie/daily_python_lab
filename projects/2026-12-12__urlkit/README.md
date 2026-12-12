# 2026-12-12 · URL 拼装与查询参数

> 按目录语义拼接 URL 路径、增删查询参数并保留重复键, 空格统一用 %20 避开 + 的歧义。

标签: `URL` `urljoin 坑` `百分号编码` `查询参数`

## 今天练什么

- join_path 按「目录」语义拼接, 不依赖 urljoin 的「最后一段是文件名」规则
- 查询参数用 parse_qsl 保留重复键与空值, 再 doseq 编码回去
- 空格一律编成 %20 而不是 +: RFC 3986 没规定 + 是空格, 各家实现不一致

## 目录结构

```
urlkit/urlkit/      # 核心实现
urlkit/tests/          # 测试（pytest，零第三方依赖也能跑）
```

## 快速开始

```bash
cd urlkit
python -m pytest -q
```

## 设计说明

为什么不用 `urljoin`? 因为它遵循 RFC 1808 的**相对引用解析**, 而那条规则里
"base 路径的最后一段"是要被替换掉的 —— 这对"从某个页面解析相对链接"是对的,
对"把一段路径接到 API 前缀后面"就是错的:

```
urljoin("https://t.com/api/v1", "users")     -> https://t.com/api/users    # v1 没了
urljoin("https://t.com/api/v1/", "users")    -> https://t.com/api/v1/users # 对了
```

本模块的 `join_path` 直接按目录语义拼: 去掉两端的斜杠、用单个斜杠连接, 结果与 base 有没有尾斜杠无关。
代价是它不做 `..` 归一化 —— 需要那个语义时请显式用 `urljoin` 或 `posixpath.normpath`。

**关于 `+`**: `urlencode` 默认走 `quote_plus`, 空格会变成 `+`。这在表单场景没问题,
但在签名、OAuth、对象存储预签名 URL 里会被当成字面加号, 导致签名不一致。
所以这里的编码统一用 `quote`(空格 -> `%20`), 需要表单语义时传 `plus_as_space=True`。

---
由 `daily_python_lab` 流水线生成，提交前通过 compileall + pytest 双闸门。
