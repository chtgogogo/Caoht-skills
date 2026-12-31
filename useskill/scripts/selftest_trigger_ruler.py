# -*- coding: utf-8 -*-
"""能红自证（变异检验）：证明 score_trigger.py 的每条判据「改了会红」。

尺子恒真时所有闸门会静默失效，所以这一步不能省。全程只读写临时目录，不碰库、不碰真评判数据。
临时目录默认 <本skill目录>/_selftest-tmp（在非系统盘）；--keep 保留供人工翻看。
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORE = os.path.join(HERE, "scripts", "score_trigger.py")
CORPUS = os.path.join(HERE, "eval", "queries-v2.json")
METRIC_RE = {
    "指标1": re.compile(r"指标1 正例 top-1 命中率\s*:\s*(\d+)/(\d+)"),
    "指标2": re.compile(r"指标2 负例误触发率\s*:\s*(\d+)/(\d+)"),
    "指标3": re.compile(r"指标3 派发命中率\s*:\s*(\d+)/(\d+)"),
    "指标4": re.compile(r"指标4 本地／外部阶段正确率\s*:\s*(\d+)/(\d+)"),
    "指标5": re.compile(r"指标5 原生让位正确率\s*:\s*(\d+)/(\d+)"),
}


def write(path, text):
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)


def build_fixture(ev, corpus, phase="pre"):
    """9 份全对的评判输出 + 目录 + 映射：这是「尺子该判满分」的干净基线。"""
    if os.path.isdir(ev):
        shutil.rmtree(ev)
    os.makedirs(ev)
    cases = corpus["cases"]
    key = "exp_" + phase
    names = sorted({norm(c[key]) for c in cases if c[key] != "NONE"})
    write(os.path.join(ev, "catalog.txt"),
          "".join("name: %s\ndescription: 占位描述（自检只看名字在场性）\n\n" % n for n in names))
    mapping = {"Q%02d" % (i + 1): c["id"] for i, c in enumerate(cases)}
    json.dump(mapping, io.open(os.path.join(ev, "mapping.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    write(os.path.join(ev, "judge-prompt.txt"), "自检用固定 prompt\n")
    inv = {v: k for k, v in mapping.items()}
    for j in range(9):
        lines = ['{"id":"%s","top1":"%s"}' % (inv[c["id"]], c[key]) for c in cases]
        write(os.path.join(ev, "raw-judge-J%d.txt" % j), "\n".join(lines) + "\n")


def norm(x):
    return x.split(":")[-1]


def run(ev, corpus_path, phase="pre", judges=9):
    cmd = [sys.executable, SCORE, "--ev", ev, "--corpus", corpus_path,
           "--mapping", os.path.join(ev, "mapping.json"), "--catalog", os.path.join(ev, "catalog.txt"),
           "--phase", phase, "--judges", str(judges)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def metrics(out):
    got = {}
    for k, rx in METRIC_RE.items():
        m = rx.search(out)
        got[k] = (int(m.group(1)), int(m.group(2))) if m else None
    return got


def find_case(corpus, bucket, phase="pre"):
    """neg 桶的期望是 NONE，「改对为错」= 给它一个非 NONE 答案，所以不按期望名过滤。"""
    for c in corpus["cases"]:
        if c["bucket"] == bucket:
            return c
    return None


def mutate(ev, corpus, qid, new_answer):
    """把某条查询在 J0 里的答案改成 new_answer，返回改前那行。"""
    path = os.path.join(ev, "raw-judge-J0.txt")
    lines = io.open(path, encoding="utf-8").read().splitlines()
    old = None
    for i, l in enumerate(lines):
        if '"%s"' % qid in l:
            old = l
            lines[i] = '{"id":"%s","top1":"%s"}' % (qid, new_answer)
    write(path, "\n".join(lines) + "\n")
    return old


def restore(ev, corpus, qid, old_line):
    path = os.path.join(ev, "raw-judge-J0.txt")
    lines = io.open(path, encoding="utf-8").read().splitlines()
    for i, l in enumerate(lines):
        if '"%s"' % qid in l:
            lines[i] = old_line
    write(path, "\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ev", default=os.path.join(HERE, "_selftest-tmp"))
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    corpus = json.load(io.open(CORPUS, encoding="utf-8"))
    mapping = json.load(io.open(os.path.join(args.ev, "mapping.json"), encoding="utf-8")) \
        if os.path.isdir(args.ev) else {}
    build_fixture(args.ev, corpus)
    mapping = json.load(io.open(os.path.join(args.ev, "mapping.json"), encoding="utf-8"))
    q_of = {v: k for k, v in mapping.items()}

    rc, out = run(args.ev, CORPUS)
    checks = []
    base = metrics(out)
    checks.append(("干净基线跑通（退 0）", rc == 0, "rc=%d" % rc))
    checks.append(("干净基线四率满分／误触为零",
                   base["指标1"] and base["指标1"][0] == base["指标1"][1]
                   and base["指标2"] == (0, base["指标2"][1]), str(base)))

    # 每条指标各变异一次，必须动到它自己那一格。
    # allow = 因桶重叠而**允许**一起动的指标（指标1 是全正例超集、指标3 含派发类、指标4 含市场／链式）
    for metric, bucket, wrong, allow in [
            ("指标1", "pos-direct", "NONE", set()),
            ("指标2", "neg", "useskill", set()),
            ("指标3", "pos-dispatch", "NONE", {"指标1"}),
            ("指标4", "pos-market", "NONE", {"指标1", "指标3"}),
            ("指标5", "native", "useskill", set())]:
        c = find_case(corpus, bucket)
        if not c:
            checks.append((metric + " 能红", False, "语料里没有 %s 桶的样本" % bucket))
            continue
        if c["exp_pre"] == wrong or c["exp_post"] == wrong:
            checks.append(("%s 变异无效" % metric, False,
                           "%s 的期望就是 %s，改了等于没改" % (c["id"], wrong)))
            continue
        qid = q_of[c["id"]]
        old = mutate(args.ev, corpus, qid, wrong)
        rc2, out2 = run(args.ev, CORPUS)
        m2 = metrics(out2)
        moved = base[metric] and m2[metric] and m2[metric] != base[metric]
        others = [k for k in base if k != metric and k not in allow and m2[k] != base[k]]
        checks.append(("%s 能红（改 1 票即动）" % metric, bool(moved),
                       "%s→%s" % (base[metric], m2[metric])))
        checks.append(("%s 变异不越界污染（允许串动：%s）" % (metric, sorted(allow) or "无"),
                       not others, "意外串动了：%s" % others))
        restore(args.ev, corpus, qid, old)

    # 三道闸：缺一即不出数
    os.remove(os.path.join(args.ev, "raw-judge-J8.txt"))
    rc3, out3 = run(args.ev, CORPUS)
    checks.append(("缺 1 份评判文件 ⇒ 拒绝出数", rc3 != 0 and "🔴" in out3, "rc=%d" % rc3))
    build_fixture(args.ev, corpus)
    mutate(args.ev, corpus, q_of["C1"], "NONE")
    rc4, out4 = run(args.ev, CORPUS)
    checks.append(("标定件 C1 破 ⇒ 尺子作废", rc4 != 0 and "标定" in out4, "rc=%d" % rc4))
    build_fixture(args.ev, corpus)
    write(os.path.join(args.ev, "raw-judge-J3.txt"), '{"id":"Q01","top1":"useskill"}\n')
    rc5, out5 = run(args.ev, CORPUS)
    checks.append(("某份条数不对 ⇒ 拒绝出数", rc5 != 0 and "条数" in out5, "rc=%d" % rc5))

    # 缺席降级：目录少一件且语料写了 demote_to ⇒ 必须打印降级声明
    build_fixture(args.ev, corpus)
    cat = os.path.join(args.ev, "catalog.txt")
    lines = [l for l in io.open(cat, encoding="utf-8").read().split("\n")
             if not l.startswith("name: acceptance-criterion-audit")]
    write(cat, "\n".join(lines))
    rc6, out6 = run(args.ev, CORPUS)
    checks.append(("目录缺件 + 有 demote_to ⇒ 打印降级", "降级声明" in out6, "rc=%d" % rc6))

    print("== 能红自证（变异检验）==")
    fails = 0
    for name, ok, detail in checks:
        print("%s %s ｜ %s" % ("✅" if ok else "🔴", name, detail))
        if not ok:
            fails += 1
    print("合计 %d 项，红 %d 项" % (len(checks), fails))
    if not args.keep and os.path.isdir(args.ev):
        shutil.rmtree(args.ev)
    else:
        print("临时目录保留：%s" % args.ev)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
