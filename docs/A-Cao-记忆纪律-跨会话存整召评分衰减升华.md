# 记忆纪律（memory-scoring-lifecycle · v4.4-sc5.3）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../memory-scoring-lifecycle/SKILL.md) · [本版变化](../memory-scoring-lifecycle/CHANGELOG.md)

让旧经验帮助定位信息，同时保留用户当前选择和项目现状的决定权。

## 设计来源

早期的记忆整理参考了 [Engramory](https://github.com/tinqiao-oss/engramory) 用短索引定位独立笔记的做法。现行流程按归属、范围和时效筛选记录。分数影响排序，能否执行仍取决于当前授权和现场证据。[早期工具及许可](../CHANGELOG.md#historical-notices)另有记录。

## 试着这样问

> 旧记录说默认从 A 目录读取，当前项目的配置却指向 B。接下来怎么处理？先别写记忆。

## 关键判断

先辨明记录属于个人偏好、某个宿主还是项目。回读当前项目实际加载的配置和最近成功记录。如果本项目已明确改到 B，按现场继续。另一个项目是否也切换仍需独立核实。

## 怎样检查结果

给出来源时间、适用范围、冲突点和本次采用的依据。只读检索没有覆盖全部目录时，保留有效命中并说明限制。更新获准后再核对正文、索引与旧记录状态。

在技能目录执行以下命令。

```sh
python -B -m unittest discover -s evals -p "test_*.py"
```

确认确实发现并执行了用例。独立包未配置宿主清单时，单独执行 skill_selfcheck.py 会提示未接入。

## 适用边界

分数和命中次数可以用于排序。采用规则要有当前依据和相应授权。未接入文件库的宿主继续使用已有机制。

## 深入阅读

- [首次接入文件记忆时的选择](../memory-scoring-lifecycle/references/first-run.md)
- [理解评分、衰减和索引一致性](../memory-scoring-lifecycle/references/详解手册.md)
- [核对生命周期与评估方法](../memory-scoring-lifecycle/references/lifecycle-and-evaluation.md)
- [检查包结构和可选的宿主清单](../memory-scoring-lifecycle/tools/skill_selfcheck.py)
- [只用临时数据执行回归](../memory-scoring-lifecycle/evals/README.md)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [磁盘与缓存纪律](A-Cao-磁盘缓存纪律-禁止落C盘与缓存重定向.md)
