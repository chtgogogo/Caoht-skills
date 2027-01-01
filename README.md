# CaoHT Skills

**18 支中文 Agent 技能，按任务单独选用。** 从评审一个计划，到验收一条用户路径，再到让多个 Agent 安全接力。每个目录都有独立的 `SKILL.md`，按需附带案例、脚本和回归测试。

[下载整包](https://github.com/chtgogogo/Caoht-skills/releases/latest/download/CaoHT-Skills.zip) · [单支下载](https://github.com/chtgogogo/Caoht-skills/releases/latest) · [全部技能](#skills-index) · [安装](#install) · [架构与研究依据](ARCHITECTURE.md) · [变更记录](CHANGELOG.md) · [参与贡献](CONTRIBUTING.md) · [检查结果](https://github.com/chtgogogo/Caoht-skills/actions/workflows/verify.yml)

## 先试一笔账

两批日结单合计 **118 元**。同一批重试不能重复入账，不同批次可以出现相同的凭证号。程序每次都正常退出，换一下导入顺序，结果却变了。

| 导入顺序 | 应有金额 | 样例实际金额 |
| --- | ---: | ---: |
| 首批 → 次批 | 118 元 | 82 元 |
| 次批 → 首批 | 118 元 | 88 元 |

用 Python 在本地复现，不需要模型、账号或真实账目。

```sh
git clone https://github.com/chtgogogo/Caoht-skills.git
cd Caoht-skills
python -B project-acceptance/evals/batch-import/replay.py
```

回放会在临时目录重试并调换批次。**回放成功，样例验收不通过。** 这个教学样例刻意保留了跨批次覆盖错误。金额输出单位为分。查看[试点要求](project-acceptance/evals/batch-import/project/ACCEPTANCE.md)、[待验代码](project-acceptance/evals/batch-import/project/daily.py)和[复核方法](project-acceptance/evals/batch-import/README.md)。

## 现在应该用哪支

| 你手上的任务 | 建议入口 | 能得到什么 |
| --- | --- | --- |
| 方案还没动工 | [计划评审](plan-review/SKILL.md) | 哪些承诺无法验证、能先做哪部分 |
| 业务规则需要长期维护 | [EverSpec](ever-spec/SKILL.md) | 可追溯到实现和测试的行为规格 |
| 成品准备交给第一家门店 | [项目验收](project-acceptance/SKILL.md) | 可复现的验收结论和复验条件 |
| 演示能跑，想评估正式上线 | [交付差距](enterprise-delivery-gap-audit/SKILL.md) | 已有依据、待验证项和实施顺序 |
| 多个窗口会写同一份材料 | [协作治理](multi-agent-team-governance/SKILL.md) | 谁写、谁合并、掉线后怎样接管 |
| 几个技能看起来都能用 | [按需调度](useskill/SKILL.md) | 按交付目标判断先加载哪个入口 |

<a id="install"></a>
## 安装一支技能

1. 从[最新发布](https://github.com/chtgogogo/Caoht-skills/releases/latest)选择单支 ZIP 或整包，解压到空目录。也可克隆仓库。首次试用可先[只下载项目验收](https://github.com/chtgogogo/Caoht-skills/releases/latest/download/project-acceptance.zip)。
2. 将需要的完整目录复制到 Agent 支持的技能位置，例如 [`project-acceptance/`](project-acceptance/)。保留目录名与内部结构。已有同名技能时先比较版本和本地修改。
3. 按宿主要求刷新或新建会话，确认技能可见。先用样例试一次，再接入实际项目。

每期发布附 [SHA-256 校验值](https://github.com/chtgogogo/Caoht-skills/releases/latest/download/SHA256SUMS.txt)。Windows 可在 PowerShell 中运行 `Get-FileHash .\CaoHT-Skills.zip -Algorithm SHA256`，macOS 可用 `shasum -a 256 CaoHT-Skills.zip`，Linux 可用 `sha256sum CaoHT-Skills.zip`。请使用同一个发布版本的校验清单。

例如，支持项目级 `.agents/skills/` 的宿主可以使用以下结构。其他宿主以各自的文档为准。

```text
your-project/
└── .agents/skills/project-acceptance/
    ├── SKILL.md
    ├── references/
    ├── scripts/
    └── evals/
```

在包含验收条款和合成输入的项目里，可以直接提出下面的请求。

> 用 project-acceptance 读取项目的 ACCEPTANCE.md，用合成数据验收同批重试与跨批次同号。只给出复现步骤和能否试点的判断，不改代码。

一般阅读和选用技能无需安装 Python。运行示例或检查工具时需要 Python，完整回归还用到 Git。使用前先看对应入口中的运行条件与写入范围。可选的 `personal.local.md` 由使用者自行保管。

<a id="skills-index"></a>
## 全部技能

点击第一列查看用法。第二列是安装目录和调用名，中文名与版本来自入口的 `metadata`。下表为 2027-01-01 的发布快照。

| Skill | 目录（＝name） | 中文名 | 版本 | 说明 |
| --- | --- | --- | --- | --- |
| [技能调度](docs/A-Cao-useskill.md) | `useskill` | useskill — Skill 按需调度 | 2.10.0 | 根据交付物和触发边界选择必要技能，避免普通任务全库搜索，并为相近评审意图提供判别案例。[详读 →](docs/A-Cao-useskill.md) |
| [抗幻觉纪律](docs/A-Cao-抗幻觉纪律-结论必须可证伪.md) | `anti-hallucination-discipline` | 抗幻觉纪律（结论必须可证伪） | v1.5.0 | 核验易变事实、现场状态与完成声明，要求反例和独立回读，区分事实、推断与未知。[详读 →](docs/A-Cao-抗幻觉纪律-结论必须可证伪.md) |
| [测试纪律](docs/A-Cao-测试纪律-测试证据形态规范.md) | `testing-discipline` | 测试纪律（证据形态规范） | v1.5.0 | 按交付目标选择检查，保留空集、负例与同输入回归，并明确测试范围和过程成本。[详读 →](docs/A-Cao-测试纪律-测试证据形态规范.md) |
| [编码行为准则](docs/A-Cao-编码行为准则-写码改bug审查重构.md) | `coding-behavior` | 编码行为准则（任务专用） | v2.9.0 | 面向代码、SQL 与运行配置，按接口影响和风险选流程，尊重只读、禁测与用户给定的验收要求。[详读 →](docs/A-Cao-编码行为准则-写码改bug审查重构.md) |
| [记忆纪律](docs/A-Cao-记忆纪律-跨会话存整召评分衰减升华.md) | `memory-scoring-lifecycle` | 记忆纪律 | v4.4-sc5.3 | 管理跨会话记忆的归属、检索、更新与作废，项目续工优先核现状，写后回读并检查冲突。[详读 →](docs/A-Cao-记忆纪律-跨会话存整召评分衰减升华.md) |
| [磁盘与缓存纪律](docs/A-Cao-磁盘缓存纪律-禁止落C盘与缓存重定向.md) | `disk-cache-discipline` | 磁盘与缓存纪律（禁止落 C 盘 · 缓存重定向） | v1.3.0 | 处理模型、依赖和缓存的选址、迁移或清理，先核对当前目标与内容，再验证回退条件。[详读 →](docs/A-Cao-磁盘缓存纪律-禁止落C盘与缓存重定向.md) |
| [踩坑日志](docs/A-Cao-踩坑日志-经验教训沉淀.md) | `pitfall-log` | 踩坑日志（Pitfall Log） | 1.9.0 | 按根因比较重复故障，记录可迁移的复现和失效边界，不因报错文字相似就合并问题。[详读 →](docs/A-Cao-踩坑日志-经验教训沉淀.md) |
| [交付流水线](docs/Cao-交付流水线-需求到交付分身编排.md) | `delivery-pipeline` | Cao 交付流水线：需求到交付分身编排 | 1.30.0 | 用阶段产物接续多步工作，先选择当前阶段，并沿已有进度继续，减少整条流程重复开跑。[详读 →](docs/Cao-交付流水线-需求到交付分身编排.md) |
| [EverSpec](docs/ever-spec.md) | `ever-spec` | Cao-EverSpec：常新规格·规格驱动开发 | 1.47.0 | 将需求承诺写成可追踪规格，用行为回归与漂移对账校验规格和实现，并按项目形态选择工具。[详读 →](docs/ever-spec.md) |
| [计划评审](docs/Cao-评审计划-审判问题库.md) | `plan-review` | 评审计划（plan-review）——计划审判问题库 | v1.3.0 | 动工前按计划画像选择评审问题，给出有证据的开工结论、剩余阻塞和终止条件。[详读 →](docs/Cao-评审计划-审判问题库.md) |
| [项目验收](docs/Cao-项目验收官-四层漏斗固定清单加动态启发.md) | `project-acceptance` | 项目验收官（漏斗分层 + 按需无障碍/用户可交付层 · 固定清单 + 动态启发） | v1.6.0 | 按已约定目标检查真实用户路径、失败恢复与证据边界，用合成跨批导入样例捕捉批次覆盖错误。[详读 →](docs/Cao-项目验收官-四层漏斗固定清单加动态启发.md) |
| [交付差距审判](docs/Cao-企业级交付差距审判官-四层门槛探针取证与施工路线.md) | `enterprise-delivery-gap-audit` | 企业级交付差距审判官（四层门槛 + 三态证据 + 施工路线） | v1.3.0 | 区分演示、单企业试点、正式生产与多客户交付的差距，并把未发现、未验证与已验证分开。[详读 →](docs/Cao-企业级交付差距审判官-四层门槛探针取证与施工路线.md) |
| [资深工程师五模板](docs/A-Cao-资深工程师五模板-构建审查根因架构计划.md) | `senior-engineer-playbook` | 资深工程师五模板（senior-engineer-playbook） | v1.2.0 | 在复杂方案、系统审查、根因诊断、架构决策和计划设计之间选择对应模板，避免小改动触发整套流程。[详读 →](docs/A-Cao-资深工程师五模板-构建审查根因架构计划.md) |
| [GitHub 仓库研究](docs/Cao-GitHub仓库检索提取-通用提炼有用内容.md) | `github-repo-extract` | GitHub 仓库检索提取（通用） | 1.3.0 | 研究固定提交的源码、文档和许可证，按复用决策收敛阅读范围，记录结论及可验证来源。[详读 →](docs/Cao-GitHub仓库检索提取-通用提炼有用内容.md) |
| [知识库入库](docs/Cao-LLMwiki知识库入库-资产卡与导读登记.md) | `llmwiki-knowledge-base-intake` | 知识库入库流水线 | 1.2.0 | 按目标知识库契约完成查询、草稿、登记和恢复，区分只读检查与真实写入，防止重复登记。[详读 →](docs/Cao-LLMwiki知识库入库-资产卡与导读登记.md) |
| [多 Agent 协作治理](docs/Cao-多Agent团队协作文档治理-防撞车.md) | `multi-agent-team-governance` | 多Agent团队协作文档治理 | v1.5.0 | 根据共享程度选择现有写入队列或编辑锁，并验证释放、接管与会话代次，避免双写覆盖。[详读 →](docs/Cao-多Agent团队协作文档治理-防撞车.md) |
| [Agent 失败模式](docs/Cao-失败模式与对策库（Agent%20Failure%20Mode%20&%20Playbook）.md) | `agent-failure-playbook` | Agent 失败模式与对策库（agent-failure-playbook） | v1.3.0 | 诊断循环调用、超时恢复与交接丢失，按操作状态设计重试和恢复核验，避免重复写入。[详读 →](docs/Cao-失败模式与对策库（Agent%20Failure%20Mode%20&%20Playbook）.md) |
| [贴身导师](docs/Cao-贴身导师-长期陪跑逐点教学.md) | `personal-mentor` | 贴身导师（Personal Mentor） | 1.5.0 | 区分 AI 代办和本人学习证据，围绕当前目标设计迁移练习，核实延迟后的独立完成情况。[详读 →](docs/Cao-贴身导师-长期陪跑逐点教学.md) |

<a id="checks"></a>
## 复核发布包

从仓库根目录运行。Windows 上也可把 `python` 换成 `py`。

```sh
python -B library_check.py
python -B -m unittest discover -s tests
python -B tests/run_examples.py
```

第一条检查技能和目录，第二条检查仓库工具与指南，第三条从临时副本运行各项脚本。运行结果、预期非零退出与适用边界见[架构说明](ARCHITECTURE.md)。

## 许可与来源

我只把自己构思、与 AI 协作完善的技能列入目录。需要独立的第三方技能时，请到原作者的仓库获取，例如 [NVIDIA SkillSpector](https://github.com/NVIDIA/SkillSpector)。

交付流水线随包附有部分参考资料。原作者、使用范围和许可文本见[第三方来源说明](delivery-pipeline/references/第三方来源.md)。根目录的 [MIT 许可](LICENSE) 只覆盖本项目有权再许可的内容。

[早期工具的来源与许可](CHANGELOG.md#historical-notices)随仓库保留，供查阅旧版本时核对。

贡献方式和文件规则见 [CONTRIBUTING.md](CONTRIBUTING.md)。
