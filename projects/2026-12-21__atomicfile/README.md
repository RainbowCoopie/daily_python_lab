# 2026-12-21 · 原子写入与文件锁

> 临时文件 + fsync + os.replace 的原子写入, 以及基于 O_EXCL 的排他锁。

标签: `原子写` `os.replace` `fsync` `文件锁`

## 今天练什么

- 临时文件必须建在目标所在目录, 否则 os.replace 跨文件系统会失败且不原子
- 失败时清理临时文件并保持原文件不动 —— 这是「原子」的另一半
- 锁用 O_CREAT|O_EXCL 创建: 这一步由操作系统保证, 不会两个进程同时成功

## 目录结构

```
atomicfile/atomicfile/      # 核心实现
atomicfile/tests/          # 测试（pytest，零第三方依赖也能跑）
```

## 快速开始

```bash
cd atomicfile
python -m pytest -q
```

## 设计说明

**为什么不能直接写目标文件**: `open(path, "w")` 会先截断再写。如果写到一半进程崩了,
磁盘上留下的是一个半截文件 —— 旧的没了, 新的也不完整。原子写的做法是:
写临时文件(同目录) → flush → fsync → `os.replace(tmp, target)`。
`os.replace` 在同一文件系统内是原子重命名, 读者要么打开旧的 inode, 要么打开新的。

**三个坑**:
1. 临时文件放在 `tempfile.gettempdir()` 里 —— 跨文件系统, `os.replace` 会失败(EXDEV),
   或者退化成复制, 那就不原子了。所以必须 `dir=target.parent`。
2. 用 `shutil.move` 代替 `os.replace` —— Windows 上目标存在时会走复制路径, 同样不原子。
3. 出错后忘了删临时文件 —— 目标没坏, 但目录里留下垃圾, 下次可能被误读。

**文件锁**: 用 `os.open(path, O_CREAT | O_EXCL)` 创建锁文件, 这是内核保证的"只有一个能成功"。
它不是强制锁, 只是协作约定 —— 所有参与方都得按规矩先拿锁。

---
由 `daily_python_lab` 流水线生成，提交前通过 compileall + pytest 双闸门。
