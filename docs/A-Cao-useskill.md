# 技能调度（useskill · 2.10.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../useskill/SKILL.md) · [本版变化](../useskill/CHANGELOG.md)

同一句“帮我看看能不能交付”，可能要看计划、验成品，也可能只是在估算上生产的差距。

## 试着这样问

> 这里有一份还没动工的导入方案。先判断能否开工，不改文件。

## 关键判断

看手里有什么，再看要做哪个决定。当前有方案，交付物是开工意见，读 plan-review 即可。换成可运行的成品和试点条款，才进入 project-acceptance。客户只给了演示，想知道离生产还有多远，就选 enterprise-delivery-gap-audit。

## 怎样检查结果

预期只选择计划评审，说明哪个事实改变后才需要换流程。可以把同一句话分别配上方案、成品与演示，观察实际选用的入口。

在技能目录执行以下命令。

```sh
python -B scripts/selftest_trigger_ruler.py
```

它检查评分器能否识别错误输入，实际模型是否选对需要另行观察。

## 适用边界

点名且目标明确时直达对应入口。普通改写直接完成。目录生成成功只能证明技能可见，选对任务要另测。

## 深入阅读

- [按交付物对照所有技能](../useskill/references/cao-index.md)
- [用容易混淆的请求检查选择](../useskill/references/eval-route-cases.md)
- [区分候选目录、评分脚本和真实选技](../useskill/eval/README-触发评测.md)
- [从指定挂载目录生成候选清单](../useskill/scripts/gen_trigger_catalog.py)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [抗幻觉纪律](A-Cao-抗幻觉纪律-结论必须可证伪.md)
