# 资深工程师五模板（senior-engineer-playbook · v1.2.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../senior-engineer-playbook/SKILL.md) · [本版变化](../senior-engineer-playbook/CHANGELOG.md)

先明确本次要做哪个工程决定，再从构建、审查、归因、架构和计划中挑一种方法。

## 设计来源

五类工程场景的灵感来自社交平台流传的五条提示词。早期记录没有留下可核实的原作者与首发链接。本项目将这些场景整理为可执行的工作流，为每种任务补充输入、允许的操作和结束条件。例如，审查时先区分只读诊断和实际修复，架构决策要说明什么证据会推翻当前建议。

## 试着这样问

> 报表越来越慢，应该上缓存吗？先给判断依据，不动代码。

## 关键判断

把同一份报表拆成查询、传输和渲染。若主要耗时在浏览器，数据库缓存帮助有限。若查询慢，先比执行计划与数据量。只有热点稳定、允许短暂陈旧、失效策略可控时再估算命中收益。

## 怎样检查结果

给出测量方式、首选方案、推翻该方案的观察，以及改动后的回退路径。缺少现场数据时，结论带上必要前提。

## 适用边界

单个函数修复可以直接走编码流程。已有计划需要判断能否开工时，使用计划评审。

## 深入阅读

- [复现故障并排除相邻解释](../senior-engineer-playbook/references/debug-root-cause.md)
- [用相同标准比较候选架构](../senior-engineer-playbook/references/design-architecture.md)
- [审查变更的影响](../senior-engineer-playbook/references/review-code.md)
- [规划一条可运行路径](../senior-engineer-playbook/references/build-app.md)
- [把高风险假设转成可行试验](../senior-engineer-playbook/references/idea-to-plan.md)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [GitHub 仓库研究](Cao-GitHub仓库检索提取-通用提炼有用内容.md)
