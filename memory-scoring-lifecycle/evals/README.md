# 记忆工具回归

在本技能根运行 `python -B -m unittest discover -s evals -p "test_*.py" -v`。测试使用合成库。可用 `MEMORY_TEST_TMP` 指向专用临时目录。原先给回归与安全脚本传入包根目录的方式仍可用。用例通过只代表所测工具行为，不证明已经部署到任何宿主。


所有写入和生命周期场景只使用合成库。临时库默认放在 `evals/.tmp`，可用 `MEMORY_TEST_TMP` 指向其他目录。

## 回归命令

```text
py evals/test_memory_regression.py <包根>
py evals/test_memory_safety.py <包根>
py evals/test_memory_lifecycle.py
py evals/test_memory_decisions.py
```

M9 覆盖单轮 ID 排除。生命周期回归覆盖派生链传播、暂缓和恢复、忘记处置门、范围隔离、双时间检索、上下文分支、冲突处理与中断恢复。决策回归检查成对行动、缺失回答、未授权范围拦截与禁止内容泄露。

## 决策评测

`decision_cases.jsonl` 定义固定真值。每个模型回答文件按一题一行提供 JSON，字段包括 `case_id`、`recalled_ids`、`action`、`task_success` 和 `outputs`。

```text
py evals/eval_memory_decisions.py --cases evals/decision_cases.jsonl --responses <responses.jsonl> --output <report.json>
```

报告分开计算事实恢复率、行动准确率、成对行动准确率、禁止值泄漏数和任务成功率。成对题要求两种早期事实分别导向各自正确的动作。禁止值检查覆盖回答、摘要和计划中的指定 canary 字符串，语义检查仍需人工复核。

本次验证使用评测器的固定合成回答，尚未运行真实模型回答集，因此没有真实任务的效果读数。

## 解释范围

合成评测证明工具在固定输入下符合断言。它不能标定开放任务上的整体准确率，也不能替代模型实际行为评审。当前没有模型自动合并入口，写路径检查只覆盖受限写入参数、派生来源校验和隔离范围传播。

记忆召回的 `--exclude-id` 只影响当前一次检索。身份按表格首列 ID 或旧式链接目标文件名判定。它不会创建跨轮控制状态。
