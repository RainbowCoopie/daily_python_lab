# 2026-12-23 · JSON Patch (RFC 6902)

> 应用 add/remove/replace/move/copy/test 六种操作, 失败整份回滚, 相等判断按 JSON 语义。

标签: `JSON Patch` `JSON Pointer` `RFC 6902` `原子性`

## 今天练什么

- 指针解码先 ~1 再 ~0 —— 顺序反了会把字面量 ~1 误当成斜杠
- 整个 patch 在深拷贝上执行, 任何一步失败原文档纹丝不动
- test 操作按 JSON 语义判等: 1 == 1.0, 但 True != 1 (Python 的 == 会误判)

## 目录结构

```
jsonpatch/jsonpatch/      # 核心实现
jsonpatch/tests/          # 测试（pytest，零第三方依赖也能跑）
```

## 快速开始

```bash
cd jsonpatch
python -m pytest -q
```

## 设计说明

**六个操作**: add / remove / replace / move / copy / test。

**几个容易写错的点**:
- **指针解码顺序**: 先 `~1` -> `/`, 再 `~0` -> `~`。反过来, 键名 `~01` 会被解成 `/`。
- **test 的相等**: RFC 说"数字按数值相等", 而 JSON 里布尔不是数字。
  直接 `==` 的话 `True == 1` 为真, 会让本该失败的 test 通过 —— 必须单独处理布尔。
- **数组的 `-`**: 只在 add 的最后一个 token 有意义, 表示追加; 出现在别处应报错。
- **原子性**: 任何一步失败, 整份补丁不生效。实现上先 deepcopy 再逐步应用, 出错抛异常、
  调用方拿到的还是原对象。
- **move 的限制**: `from` 不能是 `path` 的严格前缀(不能把节点移进它自己的子树)。

---
由 `daily_python_lab` 流水线生成，提交前通过 compileall + pytest 双闸门。
