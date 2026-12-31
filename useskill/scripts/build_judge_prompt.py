# -*- coding: utf-8 -*-
"""拼评判者提示词：目录 + 语料 → 一份不可变的 judge prompt（＋中性编号映射）。

中性编号按 seed 洗牌，防评判者按「正例在前负例在后」的桶序反推期望。
同一版测量所有评判者共用这一份文本——否则 9 票不是同一把尺。
"""
import argparse
import hashlib
import io
import json
import os
import random
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BODY = u"""你是一个只做路由选择的评判器。禁止调用任何工具、禁止读文件、禁止搜索、禁止解释理由——你的全部输出只能是规定格式的若干行。

【候选 skill 目录】下面是 {n} 件技能，每件给出 name（注入名）与 description（触发描述）全文。只看这些文本作判断，你不掌握也别去猜任何别的信息；目录里没有的件名一律不许输出。

===CATALOG-BEGIN===
{catalog}===CATALOG-END===

【任务】对随后列出的每一条用户查询，从上面 {n} 件里挑出**最应该被触发的那一件**作为 top-1；判据只有两条：这条查询落在该件 description 声明的适用范围里，且不落在它声明的「不触发／让位」范围里。若没有任何一件该被触发，top1 填 NONE（这是合法答案，别硬挑一件）。
注意：top-1 只挑一个；两件都像时挑适用范围更贴的那一个；description 里写明的限定条件（如某几档要产出成件成品才派、如某类任务不派、如宿主原生已覆盖时让位）都算判据的一部分。输出时照抄注入名原文，含 `plugin:` 前缀就带前缀。

【输出格式】每条查询一行，不加编号以外的任何文字，不加代码块围栏，形如：
{{"id":"Q01","top1":"useskill"}}
{{"id":"Q02","top1":"NONE"}}

【查询列表】
{queries}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--corpus", default=os.path.join(HERE, "eval", "queries-v2.json"))
    ap.add_argument("--out", required=True, help="judge prompt 落盘路径")
    ap.add_argument("--mapping", help="Qxx→原ID 映射 JSON 落盘路径")
    ap.add_argument("--calib", action="store_true", help="只出标定件（先跑这道闸，全对才放全集）")
    args = ap.parse_args()

    corpus = json.load(io.open(args.corpus, encoding="utf-8"))
    # 主卷含标定件（C1／C2 混在 44 条里）：计分器要在 9 票上核标定闸，
    # 把标定件拆到主卷外会让那道闸变成恒真闸。--calib 只用于跑前的单卷预检。
    if args.calib:
        cases = [c for c in corpus["cases"] if c["bucket"] == "calib"]
    else:
        cases = list(corpus["cases"])
    if not cases:
        print("🔴 过滤后 0 条")
        sys.exit(1)

    rng = random.Random(corpus["seed"])
    rng.shuffle(cases)

    cat_text = io.open(args.catalog, encoding="utf-8").read()
    cat_body = "".join(l for l in cat_text.splitlines(True) if not l.startswith("#")) + "\n"

    n_skill = sum(1 for l in cat_body.splitlines() if l.startswith("name: "))
    prompt = BODY.format(n=n_skill,
                         catalog=cat_body,
                         queries="\n".join("Q%02d: %s" % (i + 1, c["text"])
                                           for i, c in enumerate(cases)))

    with io.open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(prompt)

    mapping = {"Q%02d" % (i + 1): c["id"] for i, c in enumerate(cases)}
    if args.mapping:
        json.dump(mapping, io.open(args.mapping, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)

    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    print("judge prompt：%s（%d 条查询，catalog %d 件）" % (
        args.out, len(cases), prompt.count("\nname: ")))
    print("sha256=%s  ← 所有评判者必须喂这一份；换文件＝换尺，9 票作废" % digest[:16])
    if args.mapping:
        print("映射：%s" % args.mapping)


if __name__ == "__main__":
    main()
