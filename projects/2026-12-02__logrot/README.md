# 2026-12-02 · 日志轮转与保留

> 按编号滚动归档并清理过期: rename 与 copytruncate 两种策略, 用 inode 断言证明它们差在哪。

标签: `日志轮转` `inode` `copytruncate` `运维`

## 今天练什么

- 编号约定与 logrotate 一致: .1 是最新归档, 数字越大越旧
- copytruncate 用原地截断而不是重建文件, 所以 inode 不变 —— 这是它与 rename 的本质区别
- 轮转计划与执行分开, plan_rotation 可以先看会做什么再动手

## 目录结构

```
logrot/logrot/      # 核心实现
logrot/tests/          # 测试（pytest，零第三方依赖也能跑）
```

## 快速开始

```bash
cd logrot
python -m pytest -q
```

## 设计说明

两种策略的差别, 一句话: **rename 换掉的是路径, copytruncate 换掉的是内容**。

- `rename`: `app.log` → `app.log.1`, 然后由写者(或 logrotate 的 create)新建 `app.log`。
  旧的 inode 跟着改名走了。如果某个进程一直握着旧 fd, 它会继续往 `.1` 里写,
  而新的 `app.log` 一直空着 —— 这就是"服务在跑但日志没了"的成因。
- `copytruncate`: 先把内容复制成 `.1`, 再把 `app.log` **原地**截断为 0。
  inode 没变, 握着 fd 的进程继续写同一个 inode, 于是新日志正常出现在 `app.log` 里。
  代价是复制与截断之间有个极短窗口, 窗口内写入的几行可能丢失。

选哪个取决于"你有没有办法让写者重新打开文件": 能(比如发信号让进程 reopen)就 rename,
更干净; 不能(第三方二进制、容器里的 stdio)就 copytruncate, 接受那个小窗口。

本模块只负责文件层面 —— 它不会、也无法发信号给写者。这一点在接口上体现为:
调用方拿到 `actions` 之后, 自己决定要不要在同一时刻通知写者。

---
由 `daily_python_lab` 流水线生成，提交前通过 compileall + pytest 双闸门。
