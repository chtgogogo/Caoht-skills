# 测试纪律（testing-discipline · v1.5.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../testing-discipline/SKILL.md) · [本版变化](../testing-discipline/CHANGELOG.md)

测试能发现哪一种错误，比测试进程是否退出成功更能决定交付判断。

## 试着这样问

> 回归系统显示失败为零，能否宣布导入功能修好了？

## 关键判断

先找实际发现的用例、执行数与跳过数。对同一输入先复现历史错误，再检查修复结果。若新断言只检查“输出文件存在”，用一个总额错误但文件存在的副本试它，观察是否会失败。

## 怎样检查结果

没有执行断言就写未验证。验证空输入是合法用例，前提是确实执行了“返回空结果”的判断。对照 AI 工作流还要固定权限、版本与成本范围。

## 适用边界

只读任务遵守约定范围。测试只覆盖实际试过的路径，重复跑同一输入不能充当多个独立业务场景。

## 深入阅读

- [设计有基线的 AI 工作流比较](../testing-discipline/references/对照示例.md)
- [保存输入、判据与执行结果](../testing-discipline/assets/最小运行记录模板.md)
- [检查报告有没有遗漏未测范围](../testing-discipline/references/验收模板-证据完整性.md)
- [在指定输出目录生成示例证据](../testing-discipline/scripts/td_selftest.py)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [编码行为准则](A-Cao-编码行为准则-写码改bug审查重构.md)
