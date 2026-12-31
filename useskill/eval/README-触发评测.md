# 调度测试怎样区分目录和行为

从技能目录执行 `python scripts/gen_trigger_catalog.py --out "<输出文件>"`。默认列出同级技能，只说明包内有哪些候选。用 `--mount` 指定实际挂载目录，按需显式提供 `--plugins` 与 `--settings`，或用 `--builtin` 提供经授权的内置目录文本。目录为空时工具拒绝写入结果。

`queries-v2.json` 是旧环境下积累的样例和评分器回归输入，遇到宿主差异应重新标注。它不定义当前技能触发范围。简单回放先看 [相邻意图测试](../references/eval-route-cases.md)，使用相同宿主、任务和权限，记录真实选择与多余读取。`scripts/selftest_trigger_ruler.py` 检查评分器能否识别坏输入，不验证实际模型表现。只有实际测试过的组合才能报告命中率。
