# 踩坑日志（pitfall-log · 1.9.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../pitfall-log/SKILL.md) · [本版变化](../pitfall-log/CHANGELOG.md)

同一条错误消息可能来自不同根因，同一件事故也可能被多个窗口重复记录。

## 试着这样问

> 导出又提示找不到文件，上次是工作目录错了。这次能直接沿用旧修法吗？

## 关键判断

先验证旧案例的必要条件。进程的工作目录若正确，就检查上游是否实际生成了文件、是否换了输出名称。保留能区分这些解释的命令与观察。

## 怎样检查结果

写清触发条件、复现、可排除的相邻原因、修复与失效边界。多个窗口看到同一次失败只算一个事件。未获得落库授权时交付候选文本即可。

在技能目录执行以下命令。

```sh
python -B scripts/pitfall_log.py selftest
```

检查脚本流程。新现场是否符合旧根因还需要实际证据。

## 适用边界

偶发错误先排查。相似报错和重复出现本身都不足以把经验提升为长期执行规则。

## 深入阅读

- [区分独立事故与重复报告](../pitfall-log/references/incidents.md)
- [保留最小可复用记录](../pitfall-log/assets/entry-lite-template.md)
- [整理已核实的根因](../pitfall-log/assets/root-template.md)
- [运行工具自检](../pitfall-log/scripts/pitfall_log.py)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [交付流水线](Cao-交付流水线-需求到交付分身编排.md)
