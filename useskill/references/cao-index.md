# 按交付物选择技能

表中是调用键，不假设其他技能已安装。用宿主清单核对可用性，缺少一支时独立完成能做的部分。

| 调用键 | 触发示例 | 容易误选的情形 |
| --- | --- | --- |
| `useskill` | 找技能或比较适用范围 | 已经确定并可直接调用 |
| `anti-hallucination-discipline` | 核验事实、诊断或外部主张 | 只改文风 |
| `testing-discipline` | 设计能区分结果的测试、比较收益 | 只讲业务需求 |
| `disk-cache-discipline` | 定位缓存、规划大文件、处理迁移 | 普通文本修改 |
| `coding-behavior` | 授权动代码或按位置评审代码 | 只解释概念 |
| `memory-scoring-lifecycle` | 跨会话回忆、保存或作废 | 接手项目先读项目进度 |
| `pitfall-log` | 复用反复出现的故障根因 | 首次报错还无根因 |
| `ever-spec` | 规格与实现分歧、需求变更和追溯 | 一次性答疑 |
| `github-repo-extract` | 研究仓库实现、评估可借鉴内容 | 推送、建分支或改 README |
| `llmwiki-knowledge-base-intake` | 按知识库契约收录或核对知识卡 | 只检索资料 |
| `delivery-pipeline` | 目标跨越需求、实现与交付多个阶段 | 局部修复 |
| `enterprise-delivery-gap-audit` | 比较试点、生产或多客户交付差距 | 按已有标准签收 |
| `multi-agent-team-governance` | 有并发编辑、决策冲突或交接丢失 | 单人单文件 |
| `agent-failure-playbook` | 定位 Agent 循环、误调工具、交接丢失 | 普通业务函数报错 |
| `plan-review` | 审查动工前的方案、找阻塞条件 | 签收现有成果 |
| `personal-mentor` | 跟踪学习进度、设计迁移练习 | 单次解答 |
| `senior-engineer-playbook` | 明确要结构化架构、根因、构建等方案 | 小改动直接做 |
| `project-acceptance` | 用约定验证现有交付物 | 只讨论未来方案 |
