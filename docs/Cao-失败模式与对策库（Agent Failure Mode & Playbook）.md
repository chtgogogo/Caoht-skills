# Agent 失败模式（agent-failure-playbook · v1.3.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../agent-failure-playbook/SKILL.md) · [本版变化](../agent-failure-playbook/CHANGELOG.md)

Agent 写请求超时之后，先分清外部动作已经生效、明确没生效，还是状态仍未知。

## 试着这样问

> 创建工单的调用超时了。能再发一次吗？

## 关键判断

以业务标识查回工单和关联动作。已创建就从后续流程继续。确定没创建且重试获准时，再检查幂等条件。状态未知时保留待核标识，先做独立工作，避免新增第二张工单。

## 怎样检查结果

恢复后核对工单数量、后续通知和记录状态。循环调用时比较连续两次输入与结果，判断是否有新证据可以改变下一步。

在技能目录执行以下命令。

```sh
python -B scripts/fm_catalog.py check
```

目录完整只表明资料可查。实际故障恢复仍需核对业务结果。

## 适用边界

普通函数抛错走常规调试。做上线评审时，优先选择会反复产生副作用或静默破坏结果的模拟场景。

## 深入阅读

- [查找重试与中断故障](../agent-failure-playbook/references/01-failure-modes/FM-错误与恢复.md)
- [定位现场的首个异常动作](../agent-failure-playbook/references/05-checklists/排错时检查.md)
- [选用相应的恢复机制](../agent-failure-playbook/references/02-patterns/对策模式库.md)
- [检查模式目录的一致性](../agent-failure-playbook/scripts/fm_catalog.py)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [贴身导师](Cao-贴身导师-长期陪跑逐点教学.md)
