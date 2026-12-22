# 2026-12-22 · Webhook 签名校验

> 对 "时间戳.原始body" 做 HMAC-SHA256; 验签含时间容差、多签名轮换、常量时间比较。

标签: `HMAC` `webhook` `重放防护` `常量时间比较`

## 今天练什么

- 签名覆盖时间戳和原始 body, 中间用点号分隔 —— 和 Stripe 的做法一致
- 比较用 hmac.compare_digest, 不用 == —— 后者泄露时序
- 头部可以有多个 v1(密钥轮换), 任意一个匹配即通过

## 目录结构

```
webhooksign/webhooksign/      # 核心实现
webhooksign/tests/          # 测试（pytest，零第三方依赖也能跑）
```

## 快速开始

```bash
cd webhooksign
python -m pytest -q
```

## 设计说明

三个容易写错的点:

1. **必须对原始 body 验签**。用 `json.loads` 之后再 `json.dumps` 回去, 键序或空白一变就对不上。
   本模块接受 bytes 或 str, 不做任何解析 —— 验签是"拿到字节就立刻做"的事。
2. **时间戳也是被签名的**。攻击者改不了签名覆盖的时间戳, 所以只能原样重放旧请求;
   这时容差窗口负责挡住: `|now - t| > tolerance` 直接拒绝。
   边界取 `>`: 正好等于 tolerance 仍然接受。
3. **比较用常量时间**。`==` 在第一个不同字节就返回, 理论上能让攻击者逐字节猜出签名。
   `hmac.compare_digest` 不会。多签名轮换时也对每个候选都做常量时间比较。

还有一个不在本模块范围内的点: 如果对方签名不包含时间戳(比如 GitHub), 重放防护要靠
delivery id 去重 —— 签名本身挡不住重放。

---
由 `daily_python_lab` 流水线生成，提交前通过 compileall + pytest 双闸门。
