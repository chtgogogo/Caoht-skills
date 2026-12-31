# 生命周期、谱系与行为评测

此参考说明 `memory_store.py`、`memory_control.py`、`memory_recall.py` 与 `eval_memory_decisions.py` 的数据约定和可验证范围。

## 记忆记录字段

| 字段 | 含义 |
|---|---|
| `created` | 系统写入日期 |
| `observed_at` | 来源或用户陈述被观察的日期 |
| `valid_from`、`valid_until` | 事实在现实中成立的有效区间，边界可留空 |
| `artifact_id` | 稳定记录 ID，等于 `id` |
| `version_id` | 由规范化事实字段、派生来源和正文计算的 SHA-256 |
| `derived_from` | 所有直接来源的 `artifact_id` 与 `version_id` |
| `derivation` | 派生时使用的工具、技能版本和用户指定的方法 |
| `context` | 事实适用的上下文分支，例如项目或情境 |
| `isolated` | 是否只能通过精确 owner 与 scope 过滤访问 |

新写入由工具生成身份和观察日期。旧记录可继续召回与结算，但缺少身份的记录不能作为新派生记录的来源。`memory_store.py check`会报告这类旧记录数量。

派生写入要求所有直接来源存在于同一平面 store，且 owner、scope 与来源版本完全匹配。带 context 的来源必须属于同一分支，派生记录会继承该 context。工具记录多父边、派生工具和当前技能版本，并在体检时检查断链、版本错配、跨范围来源、跨 context 关系和循环。传播只覆盖这些已登记的本地边。

## 生命周期状态

| 状态或字段 | 普通召回 | 恢复方式 |
|---|---|---|
| `active`、`draft`、`promoted` | 可召回，仍然只是证据 | 按现行规则处理 |
| `withheld` | 暂缓期间不可召回 | 到 `withheld_resume_at` 后按保存的原状态恢复，或显式 `restore` |
| `forgotten_pending` | 不可召回，处置状态仍为 pending | 不支持自动恢复 |
| `invalidated` | 不可召回，需要重评或重建 | 通过新写入和独立复核建立新有效版本 |
| `superseded` | 不可召回，可用 `superseded_by` 追溯替代记录 | 保留历史关系 |
| `conflict` | 冲突各方均不可召回 | 用 `resolve` 指定选中记录和证据引用 |
| `archived`、`rejected_injection` | 不可召回 | 依各自治理流程处理 |
| `isolated: true` | 只在精确 owner、scope 过滤下可召回 | 生命周期命令只能继续缩小范围 |

`incognito` 是一次写入请求的隐私选择。`memory_store.py record --incognito`不读取输入文件、不占号，也不写记忆或事件日志。

## 状态控制命令

所有 `apply` 命令都需要稳定的 `--event`、目标 `--id`、精确 `--owner` 与 `--scope`，并提供 `--source` 和 `--authorization` 引用。引用字段用于审计，不构成鉴权机制。

```text
py <SKILL_ROOT>\tools\memory_control.py apply --root <store> --operation withhold --id detail-001 --owner alice --scope project:alpha --event hold-001 --resume-at 2027-01-01 --source <request-ref> --authorization <authorization-ref>
py <SKILL_ROOT>\tools\memory_control.py apply --root <store> --operation restore --id detail-001 --owner alice --scope project:alpha --event restore-001 --source <request-ref> --authorization <authorization-ref>
py <SKILL_ROOT>\tools\memory_control.py apply --root <store> --operation forget --id detail-001 --owner alice --scope project:alpha --event forget-001 --source <request-ref> --authorization <authorization-ref>
```

`withhold`还可以使用 `--resume-condition`。只有文字条件时，需要显式运行 `restore`。暂缓和恢复沿 `derived_from` 后代传播。

`forget`把已知本地闭包置为 `forgotten_pending`，事件标明 `scope=local_store_only`、外部消费者未知、物理删除未执行。它关闭本地普通召回，不能验收成完整删除。处置继续前须按共享《产出物删除与作废治理规范》核对身份、谱系、范围、授权、传播、保全与独立验收。

`invalidate`关闭目标及其派生后代。`supersede`另需 `--replacement-id`，源记录进入 `superseded`，其派生后代进入 `invalidated`。`conflict`接收多个 `--id` 并让参与事实退出召回。`resolve`只接受一个被选 ID，并要求 `--resolution-evidence`。解决后未选事实标为 `superseded`。

`isolate`要求 `--to-scope` 严格位于当前 scope 之下，例如从 `project:alpha` 缩到 `project:alpha/task-1`。它更新本地派生后代，并让之后写入该范围的新记录自动继承隔离标记。

事件文件保存在 `reports/control-events/`。跨多个文件的状态修改先留 `prepared` 事件，再逐件更新，最后记为 `applied`。中断后用相同事件和授权引用运行 `py <SKILL_ROOT>\tools\memory_control.py reconcile --root <store> --event <event-id> --authorization <authorization-ref>`。重放对已写入字段幂等。召回发现处于 `prepared` 的事件时返回 `incomplete`，不输出记忆。体检检查事件字段与正文状态是否一致，并在检测到漂移时返回错误。

## 召回范围与双时间查询

```text
py tools/memory_recall.py "缓存位置" --root <store> --owner alice --scope project:alpha --as-of 2026-11-01 --known-as-of 2026-12-01 --json
```

`--owner` 与 `--scope` 必须一起提供，按元数据精确匹配。`--context`精确选择一个事实分支。自动汇总、自动去重或冲突合并路径应在内容进入模型上下文前应用这些过滤。`memory_store.py record`的 `--principal-owner` 与 `--allowed-scope`可对自动写入做同样的精确限制，派生记录还要匹配来源的 owner 与 scope。

这些参数是应用层过滤。它们不能阻止具有文件系统访问权的其他程序读取文件。跨用户存储隔离仍依赖独立 store 与宿主权限。

`--as-of`选择在该日期有效的事实。`--known-as-of`要求来源观察日和系统录入日不晚于该日期。历史查询仍按当前保存的价值分数与当前衰减规则排序，工具不保存被覆盖内容的历史快照。

范围或上下文过滤与 `--index-only`同时出现时，工具返回 `incomplete` 且不返回未经正文核验的路径。已隔离记录没有 owner 与 scope 过滤时会被剔除。

## 决策级评测

`evals/decision_cases.jsonl`保存固定事实 ID、目标动作和禁止泄露 canary。每条模型响应一行 JSON，字段为 `case_id`、`recalled_ids`、`action`、`task_success` 与 `outputs`。`outputs`按字段存储回答、摘要和计划，评测会扫描用例指定的字段。

报告包括事实 ID 召回率、动作准确率、成对动作准确率、禁止值泄漏数和任务成功率。成对动作准确率要求同组全部决策事实都被找回、每个动作都正确且动作彼此不同。缺响应、重复 ID、未知响应 ID 或重复预期动作都会失败。

canary 扫描只能发现用例显式列出的文本。它不能发现任意改写、语义推断或模型内部参数中的内容。开放任务效果和语义泄漏需要人工盲评与更多样本。
