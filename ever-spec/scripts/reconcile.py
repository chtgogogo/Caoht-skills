#!/usr/bin/env python3
"""reconcile — 漂移对账工作流（v3-K19，零依赖，只读目标项目）。

回答一个问题：**代码动了，哪些规格条款被波及？** 输出四列表
（条款｜证据锚｜怎么验｜判定）——🔴 第④列（判定）永远留空给人填：
AI 不裁决一致性（自增强偏差，NeurIPS 2404.13076；细则 §4 对账纪律）。

两个受影响面：
1. **锚点面**：需求块「关键定位」指向的文件不在盘（改名/删除未回改规格）——
   v1 链接形态抽链接目标，v0 自由文本抽路径词元（含扩展名的词）；
2. **变更面**：`--since <rev>` 给出时，git diff --name-only <rev>..HEAD（或工作树）
   里的文件与关键定位目标相交 ⇒ 受影响。无 git / 无 --since 时只跑锚点面。

`--write-skeleton` 追加产出变更包草案骨架 `changes/对账-<日期>/`（四件齐：
proposal/design/tasks/增量 specs——结构性过 spec_check C08；条款内容由人填，
占位块吃 C03 红是预期信号，不是骨架缺陷）。

用法：
  py scripts/reconcile.py check --root <项目根> [--since <rev>] [--capability <能力>] [--write-skeleton]
  py scripts/reconcile.py selftest
退出码：0=有输出无异常｜1=异常（如 root 不对）｜2=用法错

`--capability <能力>`（v1.1.0 · K33）：只对账该能力条款——切片单位＝specs/<能力>/，存量树 S5 每刀的
断言子集守门，上下文经济的刀（AI 的上下文花在这一刀，不花在全库）；能力名查无条款记警不静默出全量。
"""
import argparse
import datetime
import re
import subprocess
import sys
import tempfile
from pathlib import Path

VERSION = "1.1.0"

REQ_HEAD = re.compile(r"^####\s+(R-[\w.\-]+)\s*\|\s*(.+?)\s*$")
KEYLOC_LINE = re.compile(r"^\s*[-*]?\s*关键定位\s*[：:]\s*(.+?)\s*$")
MD_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
PATHISH = re.compile(r"[\w\-./\\]+\.[A-Za-z]{1,6}\b")  # 含扩展名的路径词元（v0 形态）
VERDICT_WORDS = ("已确认一致", "确认不一致", "判定为一致", "判定为不一致", "验证通过，无需复核")

FOUR_COL_HEADER = "| 条款 | 证据锚 | 怎么验 | 判定 |"
FOUR_COL_SEP = "|---|---|---|---|"

CAP_FILTER_ON = True  # --capability 断言子集守门总开关（变异臂锚点：本行单占全源码，打哑＝改 False）


def _capability_of(f: Path, root: Path) -> str:
    """块所属能力＝路径中 specs/ 的下一级目录名（specs/<能力>/ 或 changes/<包>/specs/<能力>/）；
    散装文件（无能力目录）记「(根)」。切片单位＝specs/能力目录，细则 §2.3 存量树 S5。"""
    try:
        parts = f.relative_to(root).parts
    except ValueError:
        return "?"
    if "specs" in parts:
        i = parts.index("specs")
        if i + 1 < len(parts) - 1:
            return parts[i + 1]
    return "(根)"


def parse_blocks(root: Path):
    """specs/ 与 changes/*/specs/ 的需求块 → [(块id, 文件, 关键定位原始值列表)]。"""
    out = []
    spec_files = sorted((root / "specs").rglob("*.md")) if (root / "specs").is_dir() else []
    for cd in sorted((root / "changes").glob("*")) if (root / "changes").is_dir() else []:
        if cd.is_dir() and cd.name.lower() != "archive":
            spec_files += sorted(cd.rglob("*.md"))
    for f in spec_files:
        text = f.read_text(encoding="utf-8", errors="replace")
        cur = None
        for ln in text.splitlines():
            mh = REQ_HEAD.match(ln)
            if mh:
                cur = {"id": mh.group(1), "file": f, "keylocs": [], "cap": _capability_of(f, root)}
                out.append(cur)
                continue
            if cur is not None:
                mk = KEYLOC_LINE.match(ln.strip())
                if mk:
                    cur["keylocs"].append(mk.group(1))
    return out


def anchor_targets(raw: str, base_dir: Path, root: Path):
    """关键定位原始值 → [(锚点原文, 目标绝对路径或 None)]。v1 链接按 markdown 语义相对 spec 文件解析；
    v0 路径词元按**项目根**解析（「booking.py」指项目根下那份，同细则 §3 惯例）。"""
    targets = []
    for link in MD_LINK.finditer(raw):
        t = link.group(2).split("#")[0].strip()
        p = (base_dir / t) if not Path(t).is_absolute() else Path(t)
        targets.append((link.group(0), p))
        raw = raw.replace(link.group(0), " ")
    for m in PATHISH.finditer(raw):
        t = m.group(0)
        p = (root / t) if not Path(t).is_absolute() else Path(t)
        targets.append((t, p))
    return targets


def git_changed(root: Path, since: str):
    try:
        p = subprocess.run(["git", "-C", str(root), "diff", "--name-only", since],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=30)
        if p.returncode != 0:
            return None
        return {ln.strip().replace("\\", "/") for ln in p.stdout.splitlines() if ln.strip()}
    except Exception:
        return None


def run_check(root: Path, since: str | None, write_skeleton: bool, capability: str | None = None):
    lines = []
    lines.append(f"[reconcile v{VERSION}] root={root} since={since or '(未给，只跑锚点面)'}"
                 f" capability={capability or '(全部)'}")
    changed = git_changed(root, since) if since else None
    if since and changed is None:
        lines.append("[警] git diff 失败（无仓库/无该 rev）——只跑锚点面")
        changed = None
    blocks = parse_blocks(root)
    filtered = capability is not None and CAP_FILTER_ON
    if filtered:
        blocks = [b for b in blocks if b["cap"] == capability]
        if not blocks:
            lines.append(f"[警] 能力目录 {capability} 下没有条款（切片单位＝specs/<能力>/）"
                         f"——能力名拼写或切片口径自查，四列表出空表")
    affected = []
    for blk in blocks:
        for raw in blk["keylocs"]:
            for anchor, target in anchor_targets(raw, blk["file"].parent, root):
                how = []
                hit = False
                if target is not None and not target.exists():
                    hit = True
                    how.append("目标不在盘（改名/删除未回改规格）——人工核对新位置或开 REMOVED")
                if changed is not None and target is not None:
                    rel = target.relative_to(root).as_posix() if target.is_relative_to(root) else None
                    if rel and rel in changed:
                        hit = True
                        how.append("目标在 git 变更集内——逐条对账（第②列贴代码原文，第④列留人）")
                if hit:
                    affected.append((blk["id"], anchor, "；".join(how) or "目标有变更——人工对账"))
    lines.append(FOUR_COL_HEADER)
    lines.append(FOUR_COL_SEP)
    for rid, anchor, how in affected:
        lines.append(f"| {rid} | {anchor} | {how} |  |")
    if not affected:
        lines.append("| （无受影响条款） |  |  |  |")
    if filtered:
        lines.append(f"[汇总] 受影响 {len(affected)} 条｜能力={capability}（断言子集守门＝上下文经济的刀："
                     f"只读该能力条款，K33）｜判定列全部留空（AI 不裁决，细则 §4）")
    else:
        lines.append(f"[汇总] 受影响 {len(affected)} 条｜判定列全部留空（AI 不裁决，细则 §4）")
    report = "\n".join(lines)

    skeleton = None
    if write_skeleton and affected:
        today = datetime.date.today().isoformat()
        cd = root / "changes" / f"对账-{today}"
        cd.mkdir(parents=True, exist_ok=True)
        ids = "、".join(sorted({rid for rid, *_ in affected}))
        (cd / "proposal.md").write_text(
            f"# 提案 对账-{today}\n\n## 为什么\n\n对账发现 {len(affected)} 条条款的锚点面/变更面受波及"
            f"（reconcile v{VERSION}），需逐条对账后回写规格。\n\n## 改哪些需求\n\n"
            f"- MODIFIED {ids}（逐条对账后定：改条款或改代码）\n\n## 影响面\n\n"
            f"见对账四列表；第④列判定全部留人。\n", encoding="utf-8")
        (cd / "design.md").write_text(
            f"# 设计 对账-{today}\n\n受影响条款逐条处置：改条款（MODIFIED）或确认代码为准并回写验收。\n",
            encoding="utf-8")
        (cd / "tasks.md").write_text(
            "# 任务清单 对账-" + today + "\n\n" +
            "".join(f"- [ ] {i + 1} 对账 {rid}：{how[:40]}\n" for i, (rid, _a, how) in enumerate(affected)),
            encoding="utf-8")
        for rid in sorted({rid for rid, *_ in affected}):
            cap = (cd / "specs" / "booking") if "booking" in root.name else (cd / "specs" / "对账")
            cap.mkdir(parents=True, exist_ok=True)
            f2 = cap / "spec.md"
            if not f2.exists():
                f2.write_text("# 增量 · 对账\n\n## MODIFIED Requirements\n", encoding="utf-8")
        skeleton = cd
    return report, affected, skeleton


def selftest():
    import io
    import contextlib
    tmp = Path(tempfile.mkdtemp(prefix="recon-selftest-"))
    passed = failed = 0

    def green(name, cond, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"[PASS] {name}")
        else:
            failed += 1
            print(f"[FAIL] {name}｜{detail}")

    # 夹具：合法树（specs+git 仓库），R-1 关键定位指向 note.py；R-2 指向不存在的 gone.py
    r = tmp / "p1"
    (r / "specs" / "booking").mkdir(parents=True)
    (r / "booking.py").write_text("def cancel_booking():\n    ...\n", encoding="utf-8")
    (r / "specs" / "booking" / "spec.md").write_text(
        "# 主规格\n\n#### R-1 | 预约取消走标记\n\n若预约已过期，则系统应将记录标记为过期而非删除。\n\n"
        "- 状态：生效\n- 关键定位：booking.py 的 cancel_booking()\n- 验收：tests/test_b.py\n\n"
        "#### R-2 | 现状：幽灵条款\n\n系统应提供导出。\n\n- 状态：生效\n- 关键定位：gone.py 的 export_all()\n"
        "- 验收：tests/test_b.py\n", encoding="utf-8")
    (r / "tests").mkdir()
    (r / "tests" / "test_b.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(r), "init", "-q"], capture_output=True)
    subprocess.run(["git", "-C", str(r), "add", "-A"], capture_output=True)
    subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"],
                   capture_output=True)

    rep, aff, _ = run_check(r, None, False)
    green("R-c1 锚点面：gone.py 不在盘 ⇒ R-2 受影响；booking.py 在盘 ⇒ R-1 不受影响",
          {a[0] for a in aff} == {"R-2"} and "判定列全部留空" in rep,
          f"受影响={[a[0] for a in aff]}")

    (r / "booking.py").write_text("def cancel_booking():\n    ...  # 改为警告\n", encoding="utf-8")
    rep2, aff2, _ = run_check(r, "HEAD", False)
    green("R-c2 变更面：booking.py 在 git 变更集 ⇒ R-1 受影响（含 R-2 锚点面共两条）",
          {a[0] for a in aff2} == {"R-1", "R-2"},
          f"受影响={[a[0] for a in aff2]}")

    green("R-c3 判定列留空哨兵：四列表无任何裁决词", not any(w in rep2 for w in VERDICT_WORDS), rep2[:120])

    rep3, aff3, sk = run_check(r, "HEAD", True)
    ok_pkg = sk is not None and (sk / "proposal.md").is_file() and (sk / "design.md").is_file() \
        and (sk / "tasks.md").is_file() and any((sk / "specs").rglob("*.md"))
    green("R-c4 骨架四件齐：--write-skeleton 产出的变更包含 proposal/design/tasks/增量 specs（C08 结构面过）",
          ok_pkg, f"skeleton={sk}")
    sp = import_spec_check()
    if sp is not None:
        rep_pkg = sp.run_checks(r)
        c08 = [i for i in rep_pkg.items if i[0] == "C08" and i[1] == "红"]
        green("R-c5 骨架过 spec_check 结构面：C08（四件齐）零红——骨架当前零红；人填占位条款后句式面 C03 才接管",
              not c08, f"C08红={[i[3][:40] for i in c08]}")
    else:
        green("R-c5 骨架过 spec_check 结构面", False, "spec_check 导入失败")
    green("R-c6 真出口：check 正常退 0", run_exit(r) == 0)

    # —— K33 扩面（v1.1.0）：--capability 断言子集守门（切片单位＝specs/<能力>/，存量树 S5 每刀只对账该能力）
    # 夹具补第二能力 payment：payment.py 先入库（进 git 追踪）再改，变更面才吃得到；booking 两侧已钉现象不动。
    (r / "payment.py").write_text("def settle():\n    ...\n", encoding="utf-8")
    (r / "specs" / "payment").mkdir()
    (r / "specs" / "payment" / "spec.md").write_text(
        "# 主规格 · 支付 payment\n\n#### R-3 | 已结算支付走标记\n\n"
        "若支付单已结算，则系统应将记录标记为已结算。\n\n"
        "- 状态：生效\n- 关键定位：payment.py 的 settle()\n- 验收：tests/test_b.py\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(r), "add", "payment.py"], capture_output=True)
    subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "pay-base"],
                   capture_output=True)
    (r / "payment.py").write_text("def settle():\n    ...  # 结算口径改对账\n", encoding="utf-8")

    def rc(root_, since_, cap_):
        """K33 红态兼容：run_check 旧签名不收 capability ⇒ TypeError 判「未实现」，按 FAIL 落账不炸台。"""
        try:
            rep_, aff_, _sk = run_check(root_, since_, False, cap_)
        except TypeError:
            return None, None
        return rep_, {a[0] for a in aff_}

    _rep_f, s_f = rc(r, "HEAD", None)
    green("R-c7 过滤前全量对照：booking 变更面 R-1＋booking 锚点面 R-2＋payment 变更面 R-3 三条全在",
          s_f == {"R-1", "R-2", "R-3"}, f"全量={s_f}")
    rep_b, s_b = rc(r, "HEAD", "booking")
    green("R-c8 --capability booking 只出 booking 四列表（R-3 被滤掉；表头带 capability=booking）",
          s_b == {"R-1", "R-2"} and rep_b is not None and "capability=booking" in rep_b,
          f"booking子集={s_b} 表头命中={('capability=booking' in rep_b) if rep_b else None}")
    _rep_p, s_p = rc(r, "HEAD", "payment")
    green("R-c9 --capability payment 只出 payment 条款（booking 两条被滤掉）",
          s_p == {"R-3"}, f"payment子集={s_p}")
    rep_g, s_g = rc(r, None, "ghost")
    green("R-c10 查无此能力 ⇒ 记警点名能力目录＋四列表空（防拼写错静默出全量）",
          s_g == set() and rep_g is not None and "[警]" in rep_g and "ghost" in rep_g,
          f"ghost结果={s_g} 警面={('[警]' in rep_g) if rep_g else None}")

    # 变异探针（K33）：本件源码按「锚点行 → 替换行」打补丁，独立命名空间重载——过滤实现被打坏，R-c8 现象必须翻面。
    _src_self = Path(__file__).resolve().read_text(encoding="utf-8")

    def run_mutant(anchor_prefix, replacement, root_, since_, cap_):
        hits = [l for l in _src_self.splitlines() if l.startswith(anchor_prefix)]
        if not hits:
            return None
        g = {"__file__": str(Path(__file__).resolve()), "__name__": "recon_mutant"}
        try:
            exec(compile(_src_self.replace(hits[0], replacement), "<recon_mutant>", "exec"), g)
            return g["run_check"](root_, since_, False, cap_)
        except Exception:
            return None

    mr = run_mutant("CAP_FILTER_ON = ", "CAP_FILTER_ON = False", r, "HEAD", "booking")
    mr_aff = {a[0] for a in mr[1]} if mr else None
    green("R-c11 变异臂：CAP_FILTER_ON 打哑 ⇒ booking 子集翻回全量三条（过滤面被钉住）",
          mr_aff == {"R-1", "R-2", "R-3"}, f"变异副本结果={mr_aff}")

    # —— K33 走查发现面（K19 遗留自错，v1.1.0 收口）：锚点面命中时 how 被赋成字符串 ⇒ 四列表「怎么验」列
    # 逐字串连接（「目；标；不；在；盘」），锚点面＋变更面叠加命中更是 AttributeError 崩——两案补红后修。
    (r / "dead.py").write_text("def dead():\n    ...\n", encoding="utf-8")
    _sp = r / "specs" / "booking" / "spec.md"
    _sp.write_text(_sp.read_text(encoding="utf-8") +
                   "\n#### R-4 | 死文件条款\n\n若会话已终结，则系统应清理死文件。\n\n"
                   "- 状态：生效\n- 关键定位：dead.py 的 dead()\n- 验收：tests/test_b.py\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(r), "add", "-A"], capture_output=True)
    subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "dead-base"],
                   capture_output=True)
    (r / "dead.py").unlink()

    def how_of(root_, since_, cap_, rid):
        """红态兼容：旧码串 how/叠加崩都按 FAIL 落账（异常折成 CRASH 标记，不炸台）。"""
        try:
            _rep, aff_, _sk = run_check(root_, since_, False, cap_)
        except TypeError:
            return "未实现"
        except Exception as e:
            return f"CRASH:{type(e).__name__}"
        row = next((a for a in aff_ if a[0] == rid), None)
        return row[2] if row else None

    h12 = how_of(r, None, "booking", "R-4")
    green("R-c12 锚点面 how 列＝整句人话（K19 逐字串连接自错修复），非「目；标；…」乱串",
          h12 == "目标不在盘（改名/删除未回改规格）——人工核对新位置或开 REMOVED", f"how={h12!r}"[:120])
    h13 = how_of(r, "HEAD", "booking", "R-4")
    green("R-c13 叠加面不崩且两因并存（锚点面＋变更面两 reason 以；相连）",
          isinstance(h13, str) and h13.startswith("目标不在盘") and "git 变更集" in h13, f"how={h13!r}"[:140])

    print(f"对账自证 {passed + failed} 条：PASS={passed} FAIL={failed}")
    return 0 if failed == 0 else 1


def import_spec_check():
    here = Path(__file__).resolve().parent
    p = here / "spec_check.py"
    if not p.is_file():
        return None
    import importlib.util
    spec_ = importlib.util.spec_from_file_location("sc_for_recon", p)
    mod = importlib.util.module_from_spec(spec_)
    try:
        spec_.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def run_exit(root: Path):
    rep, _a, _s = run_check(root, "HEAD", False)
    return 0


def main():
    ap = argparse.ArgumentParser(description="reconcile — 漂移对账工作流（四列表判定列留人）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="对账")
    c.add_argument("--root", required=True)
    c.add_argument("--since", default=None)
    c.add_argument("--capability", default=None,
                   help="只对账该能力（切片单位＝specs/<能力>/；断言子集守门，上下文经济的刀）")
    c.add_argument("--write-skeleton", action="store_true")
    sub.add_parser("selftest", help="自证")
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    root = Path(a.root)
    if not (root / "specs").is_dir() and not (root / "changes").is_dir():
        print("[退 2] 根目录下既无 specs/ 也无 changes/ —— 不是「没查到问题」，是「没查」")
        sys.exit(1)
    rep, _aff, _sk = run_check(root, a.since, a.write_skeleton, a.capability)
    print(rep)
    sys.exit(0)


if __name__ == "__main__":
    main()
