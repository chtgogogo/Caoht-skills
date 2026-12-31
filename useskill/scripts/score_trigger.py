# -*- coding: utf-8 -*-
"""触发评测计分器：读 9 份评判原始输出 → 五指标 + 逐条票型 + 一致性。

只读，不写库。任一前提坏 ⇒ 不出数并退非 0（宁可不报，不报错数）：
  · 评判文件不足 --judges 份      · 某份解析出的条数 ≠ 全集条数
  · 标定件 C1／C2 未 9 票全对      · 映射表与语料 ID 对不上
口径见 eval/README-触发评测.md §三；期望件缺席目录时按语料 demote_to 降级并打印。
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSON_PAT = re.compile(r'\{\s*"(q|id|query)"\s*:\s*"(Q\d+)"\s*,\s*"top1"\s*:\s*"([^"]+)"\s*\}')
BARE_PAT = re.compile(r"^(Q\d{2})\s*[|:]\s*([A-Za-z0-9_.:@-]+)\s*$")
DISPATCHERS = {"useskill", "skill-market-fetch"}
POS_BUCKETS = ("pos-direct", "pos-dispatch", "pos-market", "pos-chain")


def norm(x):
    return x.strip().split(":")[-1]


def load_votes(ev, judges):
    cand = sorted(f for f in os.listdir(ev)
                  if f.startswith("raw-judge-") and f.endswith(".txt")
                  and "calibration" not in f)
    if len(cand) < judges:
        print("🔴 评判文件只有 %d 份（要求 %d 份）：%s（尺子作废，不出数）"
              % (len(cand), judges, cand))
        sys.exit(1)
    if len(cand) > judges:
        print("⚠️  评判文件 %d 份 > 要求 %d 份，按名序取前 %d 份：%s"
              % (len(cand), judges, judges, cand[judges:]))
    votes, parsed = {}, {}
    for f in cand[:judges]:
        t = io.open(os.path.join(ev, f), encoding="utf-8").read()
        ms = [(q, a) for _, q, a in JSON_PAT.findall(t)]
        if not ms:
            ms = BARE_PAT.findall(t.strip()) and BARE_PAT.findall(t.strip()) or []
            ms = [(m.group(1), m.group(2)) for m in
                  (BARE_PAT.match(l.strip()) for l in t.splitlines()) if m]
        if not ms:
            print("🔴 %s 一条都没解析出来：格式坏了" % f)
            sys.exit(1)
        parsed[f] = len(ms)
        for q, a in ms:
            votes.setdefault(q, []).append((f, a))
    return votes, parsed, cand[:judges], cand[judges:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ev", required=True)
    ap.add_argument("--corpus", default=os.path.join(HERE, "eval", "queries-v2.json"))
    ap.add_argument("--mapping", default=None)
    ap.add_argument("--catalog", default=None)
    ap.add_argument("--phase", choices=["pre", "post"], default="pre")
    ap.add_argument("--judges", type=int, default=9)
    args = ap.parse_args()

    corpus = json.load(io.open(args.corpus, encoding="utf-8"))
    key = "exp_" + args.phase
    case_by_id = {c["id"]: c for c in corpus["cases"]}
    mapping_path = args.mapping or os.path.join(args.ev, "mapping.json")
    if not os.path.isfile(mapping_path):
        print("🔴 缺映射表 %s" % mapping_path)
        sys.exit(1)
    q2id = json.load(io.open(mapping_path, encoding="utf-8"))

    present = None
    if args.catalog and os.path.isfile(args.catalog):
        names = [l[6:].strip() for l in io.open(args.catalog, encoding="utf-8")
                 if l.startswith("name: ")]
        present = set(norm(n) for n in names)

    votes, parsed, used, unused = load_votes(args.ev, args.judges)
    n_expect = len([c for c in corpus["cases"] if c["id"] in set(q2id.values())])
    if len(votes) != n_expect:
        print("🔴 去重后条目 %d ≠ 语料 %d（映射或存档坏了）" % (len(votes), n_expect))
        sys.exit(1)
    bad = {f: k for f, k in parsed.items() if k != n_expect}
    if bad:
        print("🔴 这些评判文件条数不对：%s" % bad)
        sys.exit(1)

    demoted, expect = {}, {}
    for q, oid in q2id.items():
        c = case_by_id[oid]
        exp = c[key]
        if present is not None and exp != "NONE" and norm(exp) not in present:
            if c.get("demote_to"):
                demoted[oid] = (exp, c["demote_to"])
                exp = c["demote_to"]
            else:
                demoted[oid] = (exp, "「该件不在目录且无语料降级声明」→ 本条判未测")
                exp = None
        expect[q] = exp

    # 标定闸：C1/C2 必须 9 票全对，否则尺子作废
    calib_q = [q for q in votes if case_by_id[q2id[q]]["bucket"] == "calib"]
    if len(set(q2id[q] for q in calib_q)) < 2:
        print("🔴 标定件没进卷（找到 %s）——这道闸形同虚设，本次读数不作数" %
              sorted(q2id[q] for q in calib_q))
        sys.exit(1)
    calib_fail = []
    for q, exp in expect.items():
        if case_by_id[q2id[q]]["bucket"] != "calib":
            continue
        ans = [a for _, a in votes[q]]
        if exp is None or any(norm(a) != norm(exp) for a in ans):
            calib_fail.append((q, exp, ans))
    if calib_fail:
        print("🔴 标定件未全对，尺子不合格（停跑，修协议后再跑全集）：")
        for q, exp, ans in calib_fail:
            print("   %s(%s) 期望=%s 实得=%s" % (q, q2id[q], exp, ans))
        sys.exit(1)
    print("✅ 标定件 C1／C2 全对（各 %d 票）" % args.judges)

    agg = {k: [0, 0] for k in ("m1", "m1_v1sub", "m2", "m3", "m4", "m5")}
    excl_agg = [0, 0]          # 指标1 剔除「期望件不在当期目录」的条目后的可比口径
    round_agg = {r: [0, 0] for r in (1, 2, 3)}   # J0-2／J3-5／J6-8 三轮各算一次，给波动范围
    per, exact = {}, 0
    for q in sorted(votes):
        oid = q2id[q]
        c = case_by_id[oid]
        exp = expect[q]
        ans = [a for _, a in votes[q]]
        if exp is None:
            per[oid] = (c["bucket"], "未测", len(ans), ans)
            continue
        hit = sum(1 for a in ans if norm(a) == norm(exp))
        exact += sum(1 for a in ans if a == exp)
        b = c["bucket"]
        if b in POS_BUCKETS:
            agg["m1"][0] += hit
            agg["m1"][1] += len(ans)
            if oid not in demoted:
                excl_agg[0] += hit
                excl_agg[1] += len(ans)
            for idx, (f, a) in enumerate(votes[q]):
                r = used.index(f) // 3 + 1
                round_agg[r][1] += 1
                round_agg[r][0] += 1 if norm(a) == norm(exp) else 0
            if oid in ["P%02d" % i for i in range(1, 16)]:
                agg["m1_v1sub"][0] += hit
                agg["m1_v1sub"][1] += len(ans)
        if b == "neg":
            agg["m2"][0] += len(ans) - hit
            agg["m2"][1] += len(ans)
        if b in ("pos-dispatch", "pos-market", "pos-chain"):
            # 指标3 的问法是「该不该走派发入口」，两版入口都算走到；链式条目首跳必须落在本地入口
            if b == "pos-chain":
                ok = sum(1 for a in ans if norm(a) == norm(exp))
            else:
                ok = sum(1 for a in ans if norm(a) in DISPATCHERS)
            agg["m3"][0] += ok
            agg["m3"][1] += len(ans)
        if b in ("pos-market", "pos-chain"):
            agg["m4"][0] += hit
            agg["m4"][1] += len(ans)
        if b == "native":
            ok = sum(1 for a in ans if norm(a) == norm(exp))
            agg["m5"][0] += ok
            agg["m5"][1] += len(ans)
        per[oid] = (b, exp, hit, ans)

    def pct(v):
        n, d = v
        return "%d/%d = %.1f%%" % (n, d, 100.0 * n / d) if d else "0/0 = 未测"

    print("== 五指标（phase=%s，每条 %d 票）==" % (args.phase, args.judges))
    print("指标1 正例 top-1 命中率        : %s" % pct(agg["m1"]))
    if demoted:
        print("  └ 剔除目录缺席件（可比口径）  : %s ｜ 被剔除 %d 条（见降级声明）"
              % (pct(excl_agg), len(demoted)))
    print("  └ v1 原 15 正例子集（可比）  : %s ｜ 2026-10-31 同口径读数 134/135 = 99.3%%"
          % pct(agg["m1_v1sub"]))
    print("指标2 负例误触发率            : %s" % pct(agg["m2"]))
    print("指标3 派发命中率              : %s" % pct(agg["m3"]))
    print("指标4 本地／外部阶段正确率    : %s" % pct(agg["m4"]))
    print("指标5 原生让位正确率          : %s" % pct(agg["m5"]))
    print("逐字命中注入名（含前缀格式）  : %d 票" % exact)

    if demoted:
        print("== 降级声明（目录缺席触发）==")
        for oid, (old, new) in sorted(demoted.items()):
            print("  %s: %s → %s" % (oid, old, new))

    rv = [pct(round_agg[r]) for r in (1, 2, 3)]
    nums = [100.0 * round_agg[r][0] / round_agg[r][1] for r in (1, 2, 3) if round_agg[r][1]]
    print("== 指标1 按轮分计（r=3，同一条尺的三轮独立读数）==")
    print("  轮1 %s ｜ 轮2 %s ｜ 轮3 %s ⇒ 波动 %.1f–%.1f%%" % (
        rv[0], rv[1], rv[2], min(nums), max(nums)))

    non_calib = [o for o in per if case_by_id[o]["bucket"] != "calib"]
    uni = sum(1 for o in non_calib if len(set(per[o][3])) == 1)
    print("== 一致性（标定件不进气口）==")
    print("9 票全一致：%d/%d 条" % (uni, len(non_calib)))

    print("== 逐条票型 ==")
    for oid in sorted(per):
        b, exp, n, ans = per[oid]
        dist = {}
        for a in ans:
            dist[a] = dist.get(a, 0) + 1
        print("%-4s %-13s 期望=%-24s %2d/%d  %s" % (
            oid, b, exp if isinstance(exp, str) else str(exp), n if isinstance(n, int) else 0,
            len(ans), dict(sorted(dist.items(), key=lambda x: -x[1]))))

    prompt = os.path.join(args.ev, "judge-prompt.txt")
    if os.path.isfile(prompt):
        print("== 尺子指纹 ==")
        print("judge-prompt sha256=%s" %
              hashlib.sha256(io.open(prompt, encoding="utf-8").read().encode("utf-8")).hexdigest()[:16])
    print("所用评判文件：%s%s" % (used, ("｜未采用：" + str(unused)) if unused else ""))


if __name__ == "__main__":
    main()
