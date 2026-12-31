# 交付流水线（delivery-pipeline · 1.30.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../delivery-pipeline/SKILL.md) · [本版变化](../delivery-pipeline/CHANGELOG.md)

一个任务被多个窗口接力时，用已验证的阶段产物决定从哪里继续。

## 试着这样问

> 上一个窗口已把导入和错误展示做好。请接着完成修正重试与试点交接。

## 关键判断

先回读正在使用的版本和最近一次可复现结果。拿含坏行的样本确认行号展示，修正后重新导入，核对首批有效记录有没有重复。发现首批证据与当前版本冲突时，只回到第一个失效环节。

## 怎样检查结果

交付用户能复走的步骤、已确认结果和剩余依赖。交给下一位执行者时指出可以修改的范围、最后一次写入状态和复核入口。

在技能目录执行以下命令。

```sh
python -B scripts/pipeline_state.py selftest
```

自检验证状态工具。试点是否达标仍需走通真实的用户路径。

## 适用边界

单点排错可以只读对应阶段。只有需要并行、工具可用且已得到授权时才拆给多个执行者。上游参考快照各自保留许可。

## 深入阅读

- [决定从哪个阶段继续](../delivery-pipeline/references/模式判定.md)
- [明确执行职责与交接边界](../delivery-pipeline/references/阶段⑥执行与派遣.md)
- [核对试点条件与对外结论](../delivery-pipeline/references/验收模板-上线门禁与口径.md)
- [检查流程状态处理](../delivery-pipeline/scripts/pipeline_state.py)
- [核对快照来源与许可证](../delivery-pipeline/references/第三方来源.md)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [EverSpec](ever-spec.md)
