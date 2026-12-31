#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate_self — coding-behavior 自检尺（零依赖；改正文后必跑，跑不绿不交付）。

为什么存在：正文是给任何 AI 执行的规程，最怕「哪天只改一处、规矩偷偷跑偏」（CHANGELOG
v2.2 版本漂移、v2.4 尺子锯短未遂都是先例）。本脚本把「不能被动掉的东西」钉成
needle：改正文时先跑它看哪条翻红，**逐条申报改钉**，不许改松断言凑绿。

用法：
  py _validate_self.py                # 自检本技能目录（脚本所在目录）
  py _validate_self.py --root <目录>  # 自检指定副本（勿用正本做变异实验）
  --record <路径>                     # 迭代记录文件路径（默认＝库根 修订记录/<skill名>.md；
                                      # --root 指副本时副本旁没有修订记录，变异实验用本参指回正本记录）

退出码：0=全 PASS；1=有 FAIL；2=用法/缺文件错误。

断言变更申报纪律（同 CHANGELOG v2.4 先例）：
  * needle 跟正文形状走，形状变了先「申报」再改钉，编号 KEEP；
  * 禁止把 == 放宽成 in / >= / 存在性检查来消红；
  * 该红的断言必须能用变异翻红（牙口），否则视为恒真断言＝没有。

2026-12-23 改钉申报（v2.8.x 入口路由结构迁移；编号 KEEP，逐字强度不减）：
  v2.8.0（2026-12-15，GPT-6.3 规则迁移）把 SKILL.md 改为 34 行入口路由卡，
  执行细则迁 `references/迁移细则.md`（五节 30 行）；旧长篇结构（触发细则节/〇节红线
  清单/四节共通十条/六八节反例降级表/九节防腐三锚/C·D 流程）随之移除。旧尺对旧形状
  27 项恒红（修订记录 v2.8.0 验证状态节明示「校验器更新被发布基线阻塞挡住」）。
  本版改钉按新形状逐条承接，语义点双文件互证，逐字强度不减：
    C01-C04 → desc 触发域句/兜底句/正文首段句逐字 + 路由表五行逐字；
    RD01-RD08 → 红线六条语义落点=SKILL「约束」节+细则第三节，双文件双点互证；
    TD01-TD03 → 细则一/二/四节的任务类型-完成判据-测试边界；
    CF01/AF10-AF12 → 细则二节判据句逐字（未经测量不宣称收益等）；
    AF01-AF03/EX01 → SKILL「验收」节+约束节主流程唯一句；
    S12/S13 → 路由表/判据表数据行数 == 5；
    RG01-RG03 → 修订记录版本互证，兼容「## vX.Y.Z（日期…）」与「## 日期 · vX.Y.Z · …」
    两种标题格式，按节内日期取最新与 frontmatter 对表。
"""
import argparse
import re
import sys
from pathlib import Path

FM_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*", re.S)
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# ---- 触发面契约（v2.8.1 入口卡形状） ---------------------------------
DESC_TRIGGER = "新增或修改代码、SQL、运行配置，调试故障、重构或审查代码时使用"
DESC_TAIL = "纯概念说明不触发"
BODY_HEADLINE = "本技能只在代码、SQL 或运行配置需要实际修改、调试、重构或审查时加载。纯概念解释不触发。"
ROUTE_TASKS = ["判别改动类型与影响范围", "修复故障", "重构或性能优化", "只读代码审查", "记忆或踩坑记录"]
ROUTE_TARGET = "references/迁移细则.md"
ROUTE_MEMO_ANCHOR = "共享踩坑日志 pitfall-log"   # v2.8.1 锚点补路由行

# ---- 红线语义落点（SKILL 约束节 + 细则第三节，双文件双点） ------------
RED_SKILL = [
    "遵循系统、开发者和用户当前指令",
    "改动限于任务范围",
    "审查任务保持只读",
    "处理凭据时不记录凭据值",
    "删除或改变现有行为前确认当前授权，并保留可行的回退方式",
]
RED_RULES = [
    "审查任务保持只读",
    "不得把凭据值写入代码、日志或报告",
    "删除、不可逆修改和对外操作按当前授权执行",
    "对可能丢失数据或改变既有行为的改动，保留任务范围内可行的恢复方式",
]

# ---- 细则契约（references/迁移细则.md） ------------------------------
RULE_TASKS = ["故障排查", "功能实现", "重构", "性能或成本优化", "只读审查"]
RULE_TYPE_LINE = "先区分实现、故障排查、重构、优化和只读审查"
# v2.9.0 TD03 改钉。目标与授权同时满足，入口 AF04 也需出现同一完整语句。
RULE_TEST_LINE = "按当前授权和交付目标选择最小有效检查，遵守明确的禁测、只读和成本限制"
RULE_SCOPE_LINE = "结果只覆盖实际运行的范围"
RULE_UNMEASURED = "未经测量不宣称收益"
RULE_REVIEW_ANCHOR = "不修改被审查对象，问题带可定位依据"

# ---- 验收与约束（SKILL.md） ------------------------------------------
ACCEPT_LINE = "按用户当前要求和项目现有验收约定完成工作"
ACCEPT_UNTESTED = "未运行时如实说明"
ONE_FLOW_LINE = "一次任务选择最贴合的一种主流程"
LOCAL_READ_LINE = "本机路径、命令及其他参数只在任务确实需要时读取 personal.local.md"

TABLE_ROUTE_ROWS = 5      # S12：SKILL 路由表数据行
TABLE_RULE_ROWS = 5       # S13：细则第二节判据表数据行
LINE_BUDGET = 500         # LC01/LC02：两文件行数帽

# 修订记录两种标题格式：## vX.Y.Z（…） / ## YYYY-MM-DD · vX.Y.Z · …
VER_HEAD_A = re.compile(r"^## (v[\w.]+)", re.M)
VER_HEAD_B = re.compile(r"^## (\d{4}-\d{2}-\d{2}) · (v[\w.]+)", re.M)


def section(text, title_pattern):
    """切出 `## <标题>` 段（到下一个 `## ` 为止）。"""
    m = re.search(title_pattern, text, re.M)
    if not m:
        return None
    start = m.start()
    nxt = re.search(r"\n## ", text[start + 1:])
    end = start + 1 + nxt.start() if nxt else len(text)
    return text[start:end]


def latest_record_version(log_raw):
    """从修订记录提取最新版本节（两种标题格式，按节内日期；无日期节视作最旧）。"""
    best = (None, "")
    for m in VER_HEAD_B.finditer(log_raw):
        date, ver = m.group(1), m.group(2)
        if best[0] is None or date >= best[0]:
            best = (date, ver)
    for m in VER_HEAD_A.finditer(log_raw):
        ver = m.group(1)
        seg = log_raw[m.start():m.start() + 200]
        dm = re.search(r"(\d{4}-\d{2}-\d{2})", seg)
        date = dm.group(1) if dm else ""
        if best[0] is None or date >= best[0]:
            best = (date, ver)
    return best[1]


def table_rows(sec_text):
    return len([l for l in sec_text.splitlines() if l.startswith("|")]) - 2


def check(root: Path, record_path: Path):
    """返回 [(标识, PASS/FAIL, 说明)，有失败则非空其中含 FAIL]。"""
    out = []

    def add(idx, ok, detail=""):
        out.append((idx, bool(ok), detail))

    skill_path = root / "SKILL.md"
    rules_path = root / "references" / "迁移细则.md"
    if not skill_path.is_file():
        add("E01", False, f"拿不到 SKILL.md：{skill_path}")
        return out
    if not rules_path.is_file():
        add("E03", False, f"拿不到分片细则：{rules_path}")
        return out
    if not record_path.is_file():
        add("E02", False, f"拿不到修订记录：{record_path}")
        return out
    raw = skill_path.read_text(encoding="utf-8-sig")
    rules = rules_path.read_text(encoding="utf-8-sig")
    log_raw = record_path.read_text(encoding="utf-8-sig")

    # ---- frontmatter ---------------------------------------------------
    fm = FM_RE.search(raw)
    fm_text = fm.group(1) if fm else ""
    add("Fm01", bool(fm), "frontmatter 存在且可切分")
    m = re.search(r"^name:\s*(\S+)", fm_text, re.M)
    ok = bool(m) and len(m.group(1)) <= 64 and NAME_RE.match(m.group(1))
    add("Fm02", ok, f"name={m.group(1) if m else '（无）'}")
    m = re.search(r"^description:\s*(.+?)(?=^\w[\w-]*:|\Z)", fm_text, re.M | re.S)
    desc = m.group(1).strip().strip('"') if m else ""
    add("Fm03", 1 <= len(desc) <= 1024, f"description 长度={len(desc)}")
    add("Fm04", bool(re.search(r"^metadata:", fm_text, re.M)), "metadata 块存在")
    m = re.search(r"^\s*version:\s*(v[\w.]+)", fm_text, re.M)
    version = m.group(1).strip() if m else ""
    add("Fm05", bool(re.match(r"^v\d+(\.\d+)+$", version)), f"version={version or '（无）'}")

    # ---- 触发面契约（C01-C04：desc 双句 + 正文首段句 + 路由表五行） ------
    add("C01", DESC_TRIGGER in desc, "desc 触发域句逐字在场")
    add("C02", DESC_TAIL in desc, "desc 纯概念兜底句逐字在场")
    add("C03", BODY_HEADLINE in raw, "正文首段加载边界句逐字在场")
    route_sec = section(raw, r"^## 按需路由")
    ok = bool(route_sec) and all(t in route_sec for t in ROUTE_TASKS) \
        and route_sec.count(ROUTE_TARGET) >= 5 and ROUTE_MEMO_ANCHOR in route_sec
    add("C04", ok, "路由表五行任务齐+统一指细则+pitfall-log 锚在场")

    # ---- 红线契约（RD01-RD08：SKILL 约束节 + 细则第三节双点互证） --------
    constraint_sec = section(raw, r"^## 约束")
    add("RD01", bool(constraint_sec), "约束节在场")
    rules_sec = section(rules, r"^## 三、安全与写入边界")
    add("RD02", "审查任务保持只读" in (constraint_sec or "") and "审查任务保持只读" in (rules_sec or ""),
        "审查只读双文件互证")
    add("RD03", "处理凭据时不记录凭据值" in (constraint_sec or "")
        and "不得把凭据值写入代码、日志或报告" in (rules_sec or ""),
        "凭据不落盘双文件互证")
    add("RD04", "确认当前授权" in (constraint_sec or "") and "按当前授权执行" in (rules_sec or ""),
        "写入要授权双文件互证")
    add("RD05", "保留可行的回退方式" in (constraint_sec or "")
        and "保留任务范围内可行的恢复方式" in (rules_sec or ""),
        "退路在场双文件互证")
    add("RD06", "改动限于任务范围" in (constraint_sec or ""), "改动限于任务范围逐字在场")
    add("RD07", "遵循系统、开发者和用户当前指令" in (constraint_sec or ""), "指令层级句逐字在场")
    add("RD08", raw.count("🔴") == 0 and rules.count("🔴") == 0,
        f"两文件 🔴 计数=0（强调靠措辞不靠符号；实读 {raw.count('🔴')}+{rules.count('🔴')}）")

    # ---- 细则契约（TD01-TD03：任务类型/判据表/测试边界） -----------------
    t1 = section(rules, r"^## 一、任务类型与范围")
    add("TD01", bool(t1) and RULE_TYPE_LINE in t1, "细则一节类型区分句逐字在场")
    t2 = section(rules, r"^## 二、按任务确定完成标准")
    ok = bool(t2) and all(t in t2 for t in RULE_TASKS) and RULE_REVIEW_ANCHOR in t2 \
        and RULE_UNMEASURED in t2
    add("TD02", ok, "细则二节判据表五类型齐+审查/测量判据句在场")
    t4 = section(rules, r"^## 四、测试和验证")
    add("TD03", bool(t4) and RULE_TEST_LINE in t4, "细则四节测试边界句逐字在场")

    # ---- 流程与验收锚（CF01/AF 组/EX01） --------------------------------
    add("CF01", RULE_SCOPE_LINE in (t4 or ""), "验证范围句逐字在场（结果只覆盖实际运行的范围）")
    add("AF10", bool(t2) and all(x in t2 for x in ("原因", "影响", "边界", "证据", "收益")),
        "判据表五列语义要素（原因/影响/边界/证据/收益）在场")
    add("AF11", bool(route_sec) and "只读代码审查" in route_sec, "路由表含只读审查行")
    add("AF12", bool(route_sec) and "查第三节" in route_sec, "审查行接到细则第三节")
    accept_sec = section(raw, r"^## 验收")
    add("AF04", RULE_TEST_LINE in (accept_sec or ""), "验收节授权与禁测限制在场")
    add("TD04", RULE_SCOPE_LINE in (t4 or ""), "结果范围限制在场")
    add("AF01", bool(accept_sec), "验收节在场")
    add("AF02", ACCEPT_LINE in (accept_sec or ""), "验收判据句逐字在场")
    add("AF03", ACCEPT_UNTESTED in (accept_sec or ""), "未运行如实说明句逐字在场")
    add("EX01", ONE_FLOW_LINE in (constraint_sec or ""), "主流程唯一句逐字在场")
    add("EX02", LOCAL_READ_LINE in raw, "personal.local.md 按需读取句逐字在场")

    # ---- 形状快照（申报制改钉） ------------------------------------------
    if route_sec:
        add("S12", table_rows(route_sec) == TABLE_ROUTE_ROWS,
            f"路由表数据行={table_rows(route_sec)}")
    else:
        add("S12", False, "路由节缺失")
    if t2:
        add("S13", table_rows(t2) == TABLE_RULE_ROWS, f"判据表数据行={table_rows(t2)}")
    else:
        add("S13", False, "判据表节缺失")
    add("LC01", len(raw.splitlines()) <= LINE_BUDGET, f"SKILL.md 行数={len(raw.splitlines())}（≤{LINE_BUDGET}）")
    add("LC02", len(rules.splitlines()) <= LINE_BUDGET, f"迁移细则行数={len(rules.splitlines())}（≤{LINE_BUDGET}）")
    add("WD01", "共通九条" not in raw and "宁多触发" not in raw and "勿少触发" not in raw,
        "旧称呼「共通九条」与旧全局要求「宁多触发勿少触发」清除")

    # ---- 版本一致性（RG01-RG03：兼容两种标题格式） ----------------------
    heads_a = VER_HEAD_A.findall(log_raw)
    heads_b = VER_HEAD_B.findall(log_raw)
    add("RG01", bool(heads_a or heads_b), "修订记录有版本节")
    latest = latest_record_version(log_raw)
    add("RG02", latest == version, f"修订记录最新节={latest or '（无）'} ↔ frontmatter={version}")
    add("RG03", version in log_raw, f"修订记录含 {version} 版本串")
    return out


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--root", default=None)
    ap.add_argument("--record", default=None)
    args = ap.parse_args()
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parent.parent
    record_path = Path(args.record).resolve() if args.record else root.parent / "修订记录" / f"{root.name}.md"
    if not args.record and root.name == "coding-behavior" and (root / "CHANGELOG.md").is_file():
        record_path = root / "CHANGELOG.md"
    if not (root / "SKILL.md").is_file():
        print(f"USAGE-ERR：{root} 下没有 SKILL.md", file=sys.stderr)
        return 2
    results = check(root, record_path)
    if not results:
        print("NO-CHECKS：断言表为空——尺子坏了", file=sys.stderr)
        return 2
    npass = sum(1 for _, ok, _ in results if ok)
    nfail = len(results) - npass
    for idx, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {idx}  {detail}")
    print(f"---- PASS={npass} FAIL={nfail} / {len(results)}")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
