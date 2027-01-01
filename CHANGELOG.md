# 版本记录

## 2027-01-01 · 18 支技能按任务独立分发

### 使用变化

- 保留现有调用名。用“评审计划、签收成品、评估生产差距”区分三类容易混淆的任务。普通修改不要求启动完整交付流程。
- 记忆检索保留有效命中与覆盖限制。高分历史记录只作线索。多 Agent 交接优先复用已有进度，接管时检查编辑资格。
- 把旧版长篇说明改成可直接试用的指南。每支技能的当前修订摘要在所在目录的 `CHANGELOG.md`，历史版本可通过 Git 查看。

### 修正与验证

- 项目画像区分空目录、扫描截断和父级 Git 工作树。缓存回退默认预演，目标有新增内容时保护现状。编辑锁释放后保留代次，旧会话不能沿用原资格。
- 新增[日结单导入练习](project-acceptance/evals/batch-import/README.md)。用同批重试与跨批同号检验最终条数及金额。
- 修复检查器把 `1.30.0` 的首段当作列表序号的问题。提供[解析回归](tests/test_library_check_versions.py)与[脚本回放](tests/run_examples.py)。
- 公开包移除维护侧清单、历史施工材料和第三方独立技能副本。外部工具指向 [NVIDIA SkillSpector](https://github.com/NVIDIA/SkillSpector)。保留参考快照的[来源与许可](delivery-pipeline/references/第三方来源.md)。
- 明确收录范围。技能目录只收维护者构思、与 AI 协作完善的作品。随包附带的第三方参考资料须获准再分发，并保留署名与许可。

### 兼容性

更新时先备份自己的本机覆盖层，按目录替换所需技能。旧版文档中的强制流程和宿主专用路径以当前入口及所在项目要求为准。历史 Git 提交未改写。

<a id="historical-notices"></a>
## 早期版本中的第三方工具

下面两项仅说明历史版本的来源。当前技能目录和安装包不含这些独立入口或旧工具。

| 早期内容 | 来源与改动 | 许可 |
| --- | --- | --- |
| 2026 年 10 月的 `skill-inspector` | [NVIDIA SkillSpector](https://github.com/NVIDIA/SkillSpector/blob/cfd4e64abe00fabbee84a7508787df5e95e7dad7/skills/skill-inspector/SKILL.md) 的官方技能。旧版添加了版本号和中文展示名，保留了原正文。2027 年 1 月移出目录。 | [Apache-2.0 · NVIDIA](licenses/NVIDIA-SkillSpector.txt) |
| 2026 年 7 月 `engramory-discipline` 中的 `engramory_check.py` 和 `engramory_doctor.py` | 两个检查脚本沿用并修改了 [Engramory 的工具](https://github.com/tinqiao-oss/engramory/tree/99823eb1dece18ddd608088c2e7494812321d0cb/tools)。链接指向核对所用的上游版本。旧目录已于 2026 年 9 月移除。 | [MIT · Beijing Tinqiao Technology Co., Ltd.](licenses/Tinqiao-Engramory.txt) |

现行[记忆纪律](docs/A-Cao-记忆纪律-跨会话存整召评分衰减升华.md)和[资深工程师五模板](docs/A-Cao-资深工程师五模板-构建审查根因架构计划.md)的指南说明了各自的设计来源。当前交付流水线内的参考附件另见[随包署名与许可](delivery-pipeline/references/第三方来源.md)。

## 早期里程碑

- **2026-10-29**　引入独立的 EverSpec 规格维护技能。
- **2026-10-14**　发布目录统一使用调用名，中文名放入元数据与使用指南。
- **2026-10-11**　增加公开版的个人配置分离和仓库体检。
- **2026-09-25**　恢复随仓库分发完整技能目录，补充项目级验收模板。

[返回技能目录](README.md#skills-index)
