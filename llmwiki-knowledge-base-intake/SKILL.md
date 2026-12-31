---
name: llmwiki-knowledge-base-intake
description: "将工具、项目或外部知识收录进采用资产卡与导读结构的知识库，或检查和恢复中断的入库操作。普通资料查询和只读建议不写库。"
metadata:
  displayName: 知识库入库流水线
  agent_created: "true"
  version: 1.2.0
---

# 知识库入库流水线

## 分清要读、要写还是要恢复

- **查询或草拟**。按问题定位库内索引和相关条目，返回来源、拟归属与冲突。没有写入授权时只给草稿，连使用日志、报告和版本号都不更新。
- **正式入库**。先核对库根、现行规则、模板和同义条目。区分新增、替代、补充来源和重复内容。只收有明确未来用途、来源和核实范围的内容。外部原文保留出处、版本与允许复用的范围。
- **中断恢复**。先读操作日志和现有文件，区分已完成、未执行和其他写者的新改动。确认仍适用原授权。新改动与旧计划冲突时保留两边，先解决冲突。不要重领编号重做一遍。

## 执行

从技能根运行，按本机环境替换启动命令和路径。首次使用可复制 `templates/最小可运行库/` 练习。若存在 `personal.local.md`，仅用于定位已配置的库。缺少外部工具按 [必需文件与工具清单](references/必需文件与工具清单.md) 选择可用检查。

```text
python scripts/kb_intake.py diagnose --vault "<库根>"
python scripts/kb_intake.py apply --vault "<库根>" --plan "<计划文件>" --host "<宿主名>" --dry-run
python scripts/kb_intake.py status --vault "<库根>"
```

目标是写入时，按 [入库操作](references/入库操作.md) 生成计划，核对预演列出的对象、锚点和现有变更，再去掉 `--dry-run`。预演不占号。实际号以写入时的台账为准。`resume` 和 `rollback` 都会写盘。`diagnose --fix` 仅用于获准补建骨架。

## 交付证据

回读卡片、导读和版本账，验证从索引可以找到正文，检查相邻条目与原有编辑未被覆盖。若返回 3 先处理一致性问题，4 先核持有者与锁状态。明确哪些已写、哪些待恢复。提交和推送分别按当前授权处理。维护执行器可用 `python scripts/kb_intake.py selftest` 跑合成库。
