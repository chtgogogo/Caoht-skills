# 知识库入库（llmwiki-knowledge-base-intake · 1.2.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../llmwiki-knowledge-base-intake/SKILL.md) · [本版变化](../llmwiki-knowledge-base-intake/CHANGELOG.md)

为采用资产卡和导读索引的知识库登记材料，尤其适合处理正文已写、索引还没更新的中断。

## 试着这样问

> 上一轮入库时窗口关闭了。请先判断卡片到底写到哪里，暂时不要续写。

## 关键判断

从目标库配置定位资产卡、导读和版本台账。按已有标识与别名查同一对象，查看事务状态。先区分已完整、部分完成、从未开始，再决定是否需要恢复。

## 怎样检查结果

只读阶段报告每个位置的观察和下一步。获准写入时先预演，再核对实际编号。完成后从导读反查卡片，同时确认相邻条目没有被覆盖。

在技能目录执行以下命令。

```sh
python -B scripts/kb_intake.py diagnose --vault "templates/最小可运行库"
```

诊断对象是随包示例。不要对真实库照搬示例路径或修复参数。

## 适用边界

普通查询不会创建新卡。恢复和回滚都会写盘。目标库结构不同，应先核实配置和必需文件，避免套用示例路径。

## 深入阅读

- [了解合成库的目录与练习步骤](../llmwiki-knowledge-base-intake/templates/最小可运行库/README.md)
- [选择预演、续写或回滚](../llmwiki-knowledge-base-intake/references/入库操作.md)
- [判断缺少哪些文件和工具](../llmwiki-knowledge-base-intake/references/必需文件与工具清单.md)
- [运行诊断与事务处理](../llmwiki-knowledge-base-intake/scripts/kb_intake.py)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [多 Agent 协作治理](Cao-多Agent团队协作文档治理-防撞车.md)
