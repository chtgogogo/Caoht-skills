# 项目验收（project-acceptance · v1.6.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../project-acceptance/SKILL.md) · [本版变化](../project-acceptance/CHANGELOG.md)

给已有成品下验收结论。先读业务约定，再从使用者能观察到的结果判定是否满足。

## 试着这样问

> 这个门店日结工具准备交给第一家店试用。按附件验收，只给能复现的反馈，不改脚本。

## 关键判断

先读试点条款。首批有效记录共 88 元，重试后仍应是 88 元。次批再加 30 元，即使凭证号与首批相同也应保留。换一下批次顺序，可以排查覆盖和累加错误。

## 怎样检查结果

合成样例应保留三笔、共 118 元。实际首批后接次批只剩 82 元，先次批后首批得到 88 元。程序正常退出仍不适合试点。复验需核对条数、身份、总额与同批重试。

在技能目录执行以下命令。

```sh
python -B evals/batch-import/replay.py
```

预期看到 11800 分与实际 8200 分、8800 分的差异。回放返回 0，样例验收不通过。

## 适用边界

样例故意保留错误。回放成功说明差异可复现。项目画像只提示范围，空目录、访问受限或文件被截断时不能宣称完整覆盖。

## 深入阅读

- [先看业务约定](../project-acceptance/evals/batch-import/project/ACCEPTANCE.md)
- [独立审查待验程序](../project-acceptance/evals/batch-import/project/daily.py)
- [核对回放步骤和判定依据](../project-acceptance/evals/batch-import/README.md)
- [检查目录范围和遗漏](../project-acceptance/scripts/profile_project.py)
- [制作验收意见](../project-acceptance/references/report-template.md)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [交付差距审判](Cao-企业级交付差距审判官-四层门槛探针取证与施工路线.md)
