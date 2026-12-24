# 2026-12-24 · 文件类型嗅探（魔数）

> 按文件头魔数判类型; 处理 RIFF 变体、ZIP 家族(Office 文档)与弱签名 MZ 的边界。

标签: `magic bytes` `MIME` `上传校验` `ZIP 家族`

## 今天练什么

- 只看文件头: 扩展名与 Content-Type 都由客户端决定, 不能作为依据
- RIFF 容器要看偏移 8 的第四段才能分清 WAVE / WEBP / AVI
- docx/xlsx/pptx 都是 ZIP —— 要区分得读 zip 的条目名, 不代表要解压

## 目录结构

```
magic/magic/      # 核心实现
magic/tests/          # 测试（pytest，零第三方依赖也能跑）
```

## 快速开始

```bash
cd magic
python -m pytest -q
```

## 设计说明

**为什么不用扩展名/Content-Type**: 两者都是发送方给的。一个 `.png` 文件里可以是任何东西;
真正的类型只能从内容开头判断。

**两处必须多看一眼的边界**:
1. **RIFF 容器**: `RIFF` 只是容器头, 偏移 8 处的四个字节才是类型 —— `WEBP` 是图片,
   `WAVE` 是音频, `AVI ` 是视频。
2. **ZIP 家族**: `PK\x03\x04` 开头的可能是普通 zip, 也可能是 docx/xlsx/pptx/odt。
   本模块会在文件路径可用时打开 zip 读**目录**(不解压任何内容): 有 `word/document.xml` 判 docx,
   有 `xl/workbook.xml` 判 xlsx, 有 `ppt/presentation.xml` 判 pptx。

**弱签名**: `MZ` 只有两个字节, 一个恰好以 MZ 开头的纯文本也会被认成 Windows 可执行文件。
本模块保留它(确实常用), 但在文档里标明是弱签名 —— 用于安全判断时要再确认。

---
由 `daily_python_lab` 流水线生成，提交前通过 compileall + pytest 双闸门。
