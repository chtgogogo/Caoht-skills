# 多 Agent 协作治理（multi-agent-team-governance · v1.5.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../multi-agent-team-governance/SKILL.md) · [本版变化](../multi-agent-team-governance/CHANGELOG.md)

多位执行者同时改一个交付物时，先明确谁有权合并，谁只能交出候选改动。

## 试着这样问

> 两个窗口都在修一张表。上一位执行者掉线后又回来了，怎么避免旧内容覆盖新结果？

## 关键判断

有现成版本控制时，先分离修改范围并指定一个合并人。确需共享写入时记录目标、会话、代次和租期。接管后旧会话即使同名也应失去原资格。真正写入前重新核对版本和待合并差异。

## 怎样检查结果

保留接管依据、最后一个已核版本、未合并草稿与当前负责人。检查旧代次不能继续操作，新持有者可正常释放。

在技能目录执行以下命令。

```sh
python -B evals/test_edit_lock.py
```

检查并发、释放与旧会话行为，不能约束绕过协议直接写文件的程序。

## 适用边界

参与者都遵守协议时文件锁才有用。锁检查与业务文件写入之间仍可能发生竞争。需要强保证时在写入服务端核版本，或保留单一写者。

## 深入阅读

- [了解代次和接管条件](../multi-agent-team-governance/references/写入与接管.md)
- [分清写入与合并职责](../multi-agent-team-governance/references/契约模板.md)
- [查看协作式锁实现](../multi-agent-team-governance/scripts/edit_lock.py)
- [运行临时目录中的并发回归](../multi-agent-team-governance/evals/test_edit_lock.py)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [Agent 失败模式](Cao-失败模式与对策库（Agent%20Failure%20Mode%20&%20Playbook）.md)
