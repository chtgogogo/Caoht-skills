# 从一次交付看技能怎样配合

[技能目录](README.md#skills-index) · [可运行样例](project-acceptance/evals/batch-import/README.md) · [贡献说明](CONTRIBUTING.md)

## 同一笔账，五个不同问题

用户只说“重复导入不要算两次”。如果把凭证号当成全局唯一值，重试测试会通过，另一个批次的同号记录却会消失。下面各行可以独立使用，已有证据可沿用。

| 现在要判断什么 | 使用哪个入口 | 应当留下什么 |
| --- | --- | --- |
| 方案能开工吗 | [计划评审](plan-review/SKILL.md) | 找业务方确认凭证号的唯一范围 |
| 约定怎样长期维护 | [EverSpec](ever-spec/SKILL.md) | 同批重试与跨批同号两个场景，关联实现和测试 |
| 怎样修复 | [编码行为](coding-behavior/SKILL.md) | 核对写入键、历史数据迁移与读取方的兼容性 |
| 什么输入能让错误暴露 | [测试纪律](testing-discipline/SKILL.md) | 用同组数据调换先后顺序，同时断言条数和总额 |
| 能否交给门店 | [项目验收](project-acceptance/SKILL.md) | 预期 11800 分，实测 8200 或 8800 分，列明复验条件 |

错误保留在[合成练习](project-acceptance/evals/batch-import/project/daily.py)中，方便检验验收者能否识别它。只做验收时保持原样。真实修改要另核旧数据能否恢复，单纯替换键无法补回已丢失的凭证。

## 分层

| 层 | 内容 | 作用 |
| --- | --- | --- |
| 索引 | README 与每支技能的 name、description | 先判断相关性，再决定是否加载正文 |
| 入口 | 各目录的 SKILL.md | 说明适用边界、关键流程、完成条件与参考资料路由 |
| 细则 | references 与 assets | 为一个具体模式提供规则、实例或模板 |
| 工具与回归 | scripts、tools、evals 与 tests | 脚本负责重复操作，回归用例负责复现已知错误 |
| 详解 | 本页与 docs 页面 | 解释本仓库的选择、背景、案例与限制 |

```mermaid
flowchart TD
  Goal[用户目标] --> Known{目标技能是否明确}
  Known -->|是| Direct[直接读取该技能入口]
  Known -->|否| Route[useskill 按交付物筛选]
  Route --> Entry[读取入选技能的 SKILL.md]
  Direct --> Entry
  Entry --> Detail{当前任务是否需要细则}
  Detail -->|是| Reference[按入口读取相关 reference]
  Detail -->|否| Work[完成当前任务]
  Reference --> Work
  Work --> Check[按交付目标验证]
  Check --> Report[报告证据和未测范围]
```

## 组合原则

优先使用最接近当前交付物的一个主流程。跨阶段工作才引入交付流水线，只有并发写入或决策治理确有需要时才使用团队协作技能。验收技能用于检查现有交付，计划评审用于动工前方案，二者的检查对象不同。

检测到失败后应先查看本次现场和已有证据。Agent 失败模式技能适用于重复调用、超时恢复、交接丢失等 Agent 工作流问题。单个普通函数报错按常规调试处理。

## 怎样验证

从仓库根运行 [README 中的三条命令](README.md#checks)。[GitHub Actions](.github/workflows/verify.yml) 用 Windows 与 Python 3.12 对主分支提交和拉取请求执行同一组检查。工作流使用只读仓库权限，检出后不保留 Git 凭据。

| 检查 | 能支持的判断 | 仍需另查 |
| --- | --- | --- |
| [仓库体检](library_check.py) | 入口格式、目录、版本和链接是否一致 | 实际宿主能否发现与调用技能 |
| [仓库级测试](tests/) | 版本标题解析、发布摘要、指南导航、链接大小写与样例文件是否正确 | 指南中的业务判断是否适用于新项目 |
| [离线脚本回归](tests/run_examples.py) | 临时副本能否复现已知正确及错误场景 | 用户目标环境、真实成本和长期稳定性 |
| [相邻意图样例](useskill/references/eval-route-cases.md) | 如何设计容易混淆的对照请求 | 当前模型的实际选技准确率 |

**本轮本地记录（2027-01-01）**　Windows 上 18 个技能入口分别通过 OpenAI skill-creator 的 quick_validate 检查。另有 40 项离线命令回归，合计 58 项。仓库级测试另行计数。离线命令中的单元测试属于子项，不重复计入总数。

- EverSpec 的无效根目录用例应返回 2。最小项目不包含完整的交付流水线，保留未提供任务卡、追踪矩阵等警告。验收时查看具体输出。
- 独立记忆包没有提供宿主清单时，自检应返回 2，并且仅报告清单未接入。需要验证实际宿主时另传该环境的清单。
- Windows 专用迁移行为在其他系统上可能被跳过。检查跳过数和未覆盖范围。
- 对真实模型做比较时，固定任务版本、可用工具、权限和预算，分别记录最终正确性、重复写入、恢复过程、时间及成本。已用于调试的案例不能替代新的评测任务。

## 参考材料怎样影响设计

以下是设计取舍和出处。论文中的结果依赖它们的任务与实验设置，不能直接推算本仓库的效果。

| 依据 | 具体取舍 |
| --- | --- |
| [Agent Skills 规范](https://github.com/agentskills/agentskills/blob/83021e2be457a9b6679148719c1f6074f0ad975e/docs/specification.mdx) · [技能评估指南](https://github.com/agentskills/agentskills/blob/83021e2be457a9b6679148719c1f6074f0ad975e/docs/skill-creation/evaluating-skills.mdx) | 用标准调用名做发现，正文只指向本次需要的资料。脚本能运行、技能选得对、任务有效果分开验证。 |
| [OpenAI 的工程实践](https://openai.com/index/harness-engineering/) · [技能作者指南](https://github.com/openai/skills/blob/main/skills/.system/skill-creator/SKILL.md) | 让入口承担导航，把反复可判定的问题交给可执行检查。 |
| [Anthropic 的上下文工程](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) · [Agent 评估方法](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | 接手时先找已核实的进度。评估既复查最终状态，也查看是否发生了多次写入。 |
| [SkillsBench](https://arxiv.org/abs/2602.12670) · [What Makes an Agent Skill Effective?](https://arxiv.org/abs/2612.12725) | 保留能帮助定位、决策与执行的细节。优先测试“给了技能才可能改变答案”的场景，同时保留无需技能的反例。 |
| [多 Agent 系统的规模研究](https://arxiv.org/abs/2512.08296) | 可分解任务才考虑并行。需要按顺序写入的操作保留明确的合并人。 |
| [过期仓库上下文研究](https://arxiv.org/abs/2612.33355) | 对版本和使用指南做交叉校验，避免旧指令与现行入口并存。该研究的主要比较未达显著，不能据此判断哪种文件一定更危险。 |
| [AI 辅助与技能学习](https://www.anthropic.com/research/AI-assistance-coding-skills) | 带教时区分“看过一次”“在提示下完成”和“换条件后独立完成”。用户只要代办时直接交付。 |

## 可移植性与许可

每个技能目录只提供一个安装入口 `SKILL.md`。例如，交付流水线在 `references/` 中附有供查阅的上游材料，随该技能安装，保留[原作者署名和许可](delivery-pipeline/references/第三方来源.md)。独立的第三方技能只链接到上游。

安装时按调用名复制完整技能目录。私有部署清单、真实工作记录和个人适配层留在本地。根目录 [MIT 许可](LICENSE) 只覆盖本项目有权授予的部分。
