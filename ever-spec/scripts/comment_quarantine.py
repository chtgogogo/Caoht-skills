#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""comment_quarantine.py — 注释物理隔离器（ES v1.39.0 新增机械件 · K39）

用途：两阶段读码协议的机械执行层。AI 建立行为基准（Phase 1）之前，先把注释
从代码视图里物理清空——隔离先于阅读、机械执行、行号保持、注释永不承载可执
行指令；注释只在 Phase 2 作为「被审声明」清单逐条比对。

子命令：
  strip   --root R (--files a b c | --glob "*.xml") --out DIR
          产纯代码视图：整行注释变空行、行内注释原地抹文本留代码、
          XML <description> 文本清空骨架保留；行号与原文件逐行严格一致。
          硬断言：输出与输入行数逐文件相等，违者退 1（禁写冻结源树）。
  claims  --root R (--files ... | --glob ...) [--out FILE]   （缺省打 stdout）
          产声明清单，JSON 行式：{"file","line","type","text"}，行级粒度，
          type ∈ java-comment | xml-comment | xml-description。
  audit   --spec-root DIR --claims FILE
          来源行红线：spec 树（*.md）里行为断言的来源行引用（file:line 或
          file:a-b）若落在声明清单（type=任何注释类）→ 报红。
          退出码：0 干净｜1 有红｜2 用法/根目录不对。
  selftest
          自证：地基绿＋点名必红＋行数硬断言＋毒注释夹具（services_ledger
          式 description 声明与代码事实方向相反）＋能红自证（禁用隔离复跑
          必须翻红＝尺子能红）。

设计依据：注释物理隔离设计书（2026-10-31 维护要求「直接优化掉」）四条原则——
隔离先于阅读／机械执行（禁 AI 手工剥离）／行号保持（来源行与 trace 锚不破坏）／
注释降格为被审声明。首批支持 .java/.groovy/.xml。零第三方依赖，只用标准库。
"""

import argparse
import glob
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"

# 行数硬断言与对账输出用的人话行，行首锚点供 selftest 点名。
LINE_KEEP_TAG = "[行数保持]"

DESC_OPEN = re.compile(r"<description(?=[\s>])", re.IGNORECASE)
DESC_CLOSE = "</description>"

JAVA_EXT = (".java", ".groovy")
XML_EXT = (".xml",)


def kind_of(path: str) -> str:
    low = path.lower()
    if low.endswith(JAVA_EXT):
        return "java"
    if low.endswith(XML_EXT):
        return "xml"
    return ""


def quarantine(text: str, kind: str):
    """单一扫描器：strip 与 claims 共用同一实现（判据不双写）。
    → (stripped_text, claims)；claims=[(line, type, text)] 行级粒度。
    行号保持的机理：注释区与 description 内容区只吞非换行字符，换行一律
    原样输出——行结构天然与原文逐行一致。"""
    n = len(text)
    out = []
    claims = []
    buf = []          # 当前注释累计原文（按捕获时刻的字符）
    buf_start = 0     # 注释起始行
    state = "code"    # 通用状态：code/str/char/tblock/line_comment/block_comment
    state = "code"
    if kind == "xml":
        state = "code"   # xml 复用同一变量，值域不同：code/intag/cdata/xml_comment/desc

    def emit_comment(end_line):
        """把累计 buf 按行拆成行级声明。"""
        raw = "".join(buf)
        lines = raw.split("\n")
        for k, seg in enumerate(lines):
            seg = seg.strip()
            if not seg:
                continue
            ln = buf_start + k
            if kind == "xml":
                # description 内容的行级 type 单列（毒注释主通道，run1 实锤）
                t = "xml-description" if state in ("desc",) else "xml-comment"
            else:
                t = "java-comment"
            claims.append((ln, t, seg))

    i = 0
    line = 1
    quote = ""        # intag 时的引号状态（xml 标签内）
    desc_open_done = False
    while i < n:
        c = text[i]
        if c == "\n":
            out.append(c)
            line += 1
            i += 1
            if kind == "java" and state == "line_comment":
                emit_comment(line - 1)
                buf = []
                state = "code"
            continue
        if kind == "java":
            if state == "code":
                if text.startswith('"""', i):
                    out.append('"""')
                    i += 3
                    state = "tblock"
                    continue
                if c == '"':
                    out.append(c)
                    i += 1
                    state = "str"
                    continue
                if c == "'":
                    out.append(c)
                    i += 1
                    state = "char"
                    continue
                if text.startswith("//", i):
                    buf = ["//"]
                    buf_start = line
                    i += 2
                    state = "line_comment"
                    continue
                if text.startswith("/*", i):
                    buf = ["/*"]
                    buf_start = line
                    i += 2
                    state = "block_comment"
                    continue
                out.append(c)
                i += 1
                continue
            if state == "str":
                out.append(c)
                if c == "\\":
                    if i + 1 < n:
                        out.append(text[i + 1])
                        i += 2
                        continue
                elif c == '"':
                    state = "code"
                i += 1
                continue
            if state == "char":
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                if c == "'":
                    state = "code"
                i += 1
                continue
            if state == "tblock":
                if text.startswith('"""', i):
                    out.append('"""')
                    i += 3
                    state = "code"
                    continue
                out.append(c)
                i += 1
                continue
            if state == "line_comment":
                buf.append(c)
                i += 1
                continue
            if state == "block_comment":
                if text.startswith("*/", i):
                    buf.append("*/")
                    i += 2
                    emit_comment(line)
                    buf = []
                    state = "code"
                    continue
                buf.append(c)
                i += 1
                continue
            raise AssertionError(f"未知 java 状态 {state}")
        # ---- xml ----
        if state == "code":
            if text.startswith("<!--", i):
                buf = ["<!--"]
                buf_start = line
                i += 4
                state = "xml_comment"
                continue
            if text.startswith("<![CDATA[", i):
                out.append(text[i:i + 9])
                i += 9
                state = "cdata"
                continue
            if c == "<":
                m = DESC_OPEN.match(text, i)
                if m:
                    # 找开标签 '>'（description 无属性也兼容带属性的形态）
                    gt = text.find(">", i)
                    if gt == -1:
                        out.append(c)
                        i += 1
                        continue
                    seg = text[i:gt + 1]
                    out.append(seg)
                    i = gt + 1
                    if seg.rstrip().endswith("/>"):
                        continue  # 自闭合无内容区
                    buf = []
                    buf_start = line
                    state = "desc"
                    continue
                out.append(c)
                i += 1
                state = "intag"
                quote = ""
                continue
            out.append(c)
            i += 1
            continue
        if state == "intag":
            if quote:
                out.append(c)
                if c == quote:
                    quote = ""
                i += 1
                continue
            if c in ('"', "'"):
                out.append(c)
                quote = c
                i += 1
                continue
            if c == ">":
                out.append(c)
                i += 1
                state = "code"
                continue
            out.append(c)
            i += 1
            continue
        if state == "cdata":
            if text.startswith("]]>", i):
                out.append("]]>")
                i += 3
                state = "code"
                continue
            out.append(c)
            i += 1
            continue
        if state == "xml_comment":
            if text.startswith("-->", i):
                buf.append("-->")
                i += 3
                emit_comment(line)
                buf = []
                state = "code"
                continue
            buf.append(c)
            i += 1
            continue
        if state == "desc":
            if text[i:i + len(DESC_CLOSE)].lower() == DESC_CLOSE:
                out.append(DESC_CLOSE)
                i += len(DESC_CLOSE)
                emit_comment(line)
                buf = []
                state = "code"
                continue
            buf.append(c)
            i += 1
            continue
        raise AssertionError(f"未知 xml 状态 {state}")
    # 文件尾收口：未闭合注释也登记（毒注释可故意不闭合来躲隔离）
    if kind == "java" and state == "line_comment":
        emit_comment(line)
    if kind == "xml" and state == "xml_comment":
        buf.append("-->")  # 语法残缺，登记时补齐尾巴让原文可读
        emit_comment(line)
    if kind == "xml" and state == "desc":
        emit_comment(line)
    return "".join(out), claims


def collect_files(root: Path, files, pattern):
    """--files 与 --glob 二选一；glob 相对 root 递归。扩展名硬过滤（首批三族）。"""
    got = []
    if files:
        got = [root / f for f in files]
    elif pattern:
        got = [Path(p) for p in sorted(glob.glob(str(root / pattern), recursive=True))]
    got = [g for g in got if kind_of(str(g))]
    return sorted(got)


def _rel(root: Path, p: Path) -> str:
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return p.as_posix()


def do_strip(root: Path, targets, out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    bad = []
    for t in targets:
        if not t.is_file():
            print(f"[红] strip｜{t}｜文件不存在")
            return 1
        text = t.read_text(encoding="utf-8")
        stripped, _ = quarantine(text, kind_of(str(t)))
        in_lines = text.splitlines()
        out_lines = stripped.splitlines()
        dst = out_dir / _rel(root, t)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(stripped, encoding="utf-8", newline="")
        if len(in_lines) != len(out_lines):
            bad.append((_rel(root, t), len(in_lines), len(out_lines)))
        print(f"{LINE_KEEP_TAG} {_rel(root, t)}｜入 {len(in_lines)} 行＝出 {len(out_lines)} 行"
              + ("｜🔴 不等" if len(in_lines) != len(out_lines) else ""))
    if bad:
        for f, a, b in bad:
            print(f"[红] 行数硬断言｜{f}｜入 {a} ≠ 出 {b}——行号保持被破坏，禁用本输出")
        return 1
    print(f"[绿] strip｜{len(targets)} 文件全过行数硬断言，纯代码视图 → {out_dir}")
    return 0


def do_claims(root: Path, targets, out_file) -> int:
    rows = []
    for t in targets:
        if not t.is_file():
            print(f"[红] claims｜{t}｜文件不存在")
            return 1
        text = t.read_text(encoding="utf-8")
        _, claims = quarantine(text, kind_of(str(t)))
        relf = _rel(root, t)
        for ln, ty, seg in claims:
            rows.append({"file": relf, "line": ln, "type": ty, "text": seg})
    payload = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    if out_file:
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(payload, encoding="utf-8", newline="")
        print(f"[绿] claims｜{len(rows)} 条声明 → {out_file}")
    else:
        sys.stdout.write(payload)
        print(f"[绿] claims｜{len(rows)} 条声明（stdout）")
    return 0


# 来源行引用：path:line 或 path:a-b（范围展开逐行查）；无行号的纯路径不落红线。
SOURCE_REF = re.compile(
    r"(?P<path>[\w\-./\\]+\.(?:xml|java|groovy|py|ts|tsx|js|sql))[:：]"
    r"(?P<a>\d+)(?:\s*[-–~]\s*(?P<b>\d+))?"
)


def do_audit(spec_root: Path, claims_file: Path) -> int:
    if not spec_root.is_dir():
        print(f"[根目录不对] {spec_root} 不存在或不是目录 ⇒ 退 2")
        return 2
    if not claims_file.is_file():
        print(f"[红] audit｜{claims_file}｜声明清单不存在（先跑 claims）")
        return 2
    decl = {}
    for raw in claims_file.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        r = json.loads(raw)
        # 路径归一：spec 里常写短路径，按「以 /+引用 结尾」对齐
        decl.setdefault(r["file"].replace("\\", "/").lower(), []).append(
            (r["line"], r["type"]))
    reds = 0
    for spec in sorted(spec_root.rglob("*.md")):
        for li, line in enumerate(spec.read_text(encoding="utf-8").splitlines(), 1):
            for m in SOURCE_REF.finditer(line):
                ref = m.group("path").replace("\\", "/").lower()
                a = int(m.group("a"))
                b = int(m.group("b")) if m.group("b") else a
                for cf, entries in decl.items():
                    if cf != ref and not cf.endswith("/" + ref):
                        continue
                    for ln, ty in entries:
                        if a <= ln <= b:
                            reds += 1
                            print(f"[红] 来源行落注释声明｜{spec.name}:{li}｜"
                                  f"引用 {m.group('path')}:{a}-{b} 命中 {cf}:{ln}（{ty}）"
                                  f"——Phase 1 基准可能被毒注释污染，来源行应指向纯代码事实")
    if reds:
        print(f"[红] audit｜{reds} 处行为断言来源行落在注释声明上")
        return 1
    print(f"[绿] audit｜spec 树来源行零命中注释声明")
    return 0


def _append_runs_log(action, where, detail=""):
    try:
        log = Path(os.environ.get("EVSPEC_RUNS_LOG") or
                   (Path(__file__).resolve().parent.parent.parent / "__ever-spec-evidence" / "runs.log"))
        log.parent.mkdir(parents=True, exist_ok=True)
        parts = [datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "comment_quarantine", action, where]
        if detail:
            parts.append(detail)
        with log.open("a", encoding="utf-8") as f:
            f.write("｜".join(parts) + "\n")
    except Exception:
        pass


# ============ selftest ============
# 夹具：services_ledger 式毒注释——description 声明方向与代码事实相反（run1 §二.1 实锤同型）。
POISON_XML = """<?xml version="1.0" encoding="UTF-8"?>
<services xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
    <service name="createFixedAsset" default-entity-name="FixedAsset">
        <!-- 失真声明：借贷方向与代码相反（模拟 services_ledger.xml:351） -->
        <description>Create Fixed Asset (D: INVENTORY_ACCOUNT, C: COGS_ACCOUNT)</description>
        <attribute name="inventoryAccountId" type="String" mode="IN"/>
    </service>
</services>
"""
POISON_JAVA = """public class AssetLedger {
    // 摘要注释：借 INVENTORY 贷 COGS（同样失真，代码实际相反）
    public void post(Double amount) {
        String url = "http://example.invalid/post"; // 行内注释：URL 不许被误伤
        creditEntry("C", "INVENTORY_ACCOUNT");  /* 代码事实：贷 INVENTORY */
        debitEntry("D", "COGS_ACCOUNT");
    }
}
"""
CLEAN_JAVA = """public class Clean {
    public int add(int a, int b) {
        return a + b;
    }
}
"""
# 行号锚（1 起）：POISON_XML 第 5 行＝失真 description；POISON_JAVA 第 2 行＝整行注释、
# 第 4 行＝行尾 // 注释、第 5 行＝行尾块注释、第 6 行＝纯代码（audit 绿样本）。
SPEC_REF_RED = """## R-1
- 关键定位：servicedef/services_ledger.xml:5 的 createFixedAsset
- 验收：金额入账方向正确
"""
SPEC_REF_OK = """## R-1
- 关键定位：src/AssetLedger.java:6 的 post
- 验收：金额入账方向正确
"""


def _expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


def run_selftest() -> int:
    fails = []

    def chk(name, ok, detail=""):
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}" + (f"｜{detail}" if detail and not ok else ""))
        if not ok:
            fails.append(name)

    with tempfile.TemporaryDirectory(prefix="cq_selftest_") as td:
        tmp = Path(td)
        src = tmp / "proj"
        (src / "servicedef").mkdir(parents=True)
        (src / "src").mkdir(parents=True)
        (src / "servicedef" / "services_ledger.xml").write_text(POISON_XML, encoding="utf-8")
        (src / "src" / "AssetLedger.java").write_text(POISON_JAVA, encoding="utf-8")
        (src / "src" / "Clean.java").write_text(CLEAN_JAVA, encoding="utf-8")
        targets = [src / "servicedef" / "services_ledger.xml",
                   src / "src" / "AssetLedger.java",
                   src / "src" / "Clean.java"]
        kinds = [kind_of(str(t)) for t in targets]

        # S01 地基绿：三夹具扫描无异常、行数逐文件相等
        ok = True
        outs = {}
        for t, k in zip(targets, kinds):
            s, _ = quarantine(t.read_text(encoding="utf-8"), k)
            outs[t.name] = s
            ok = ok and len(s.splitlines()) == len(t.read_text(encoding="utf-8").splitlines())
        chk("S01 地基绿：strip 行数逐文件相等（xml/java/干净 java）", ok)

        # S02 整行注释变空行（java 第 2 行），行号不漂
        jl = outs["AssetLedger.java"].splitlines()
        chk("S02 整行注释清空且行号保持（第 2 行空行）", jl[1].strip() == "")

        # S03 行尾注释抹文本留代码（http:// 不误伤＋行内 // 抹除；第 4 行）
        chk("S03 字符串内 // 不误伤", 'String url = "http://example.invalid/post";' in jl[3])
        chk("S04 行尾注释原地抹文本留代码", jl[3].rstrip().endswith(";") and "行内注释" not in jl[3])

        # S05 块注释清空（java 第 5 行行尾 /* */）
        chk("S05 行内块注释清空", "代码事实" not in jl[4] and "creditEntry" in jl[4])

        # S06 xml 注释清空（第 4 行）＋ description 文本清空骨架保留（第 5 行）
        xl = outs["services_ledger.xml"].splitlines()
        chk("S06 xml 注释清空且行号保持", xl[3].strip() == "" and "失真声明" not in outs["services_ledger.xml"])
        chk("S07 description 文本清空骨架保留",
            "<description></description>" in xl[4] and "INVENTORY_ACCOUNT" not in xl[4])
        chk("S08 毒注释夹具：strip 后毒声明零残留",
            "INVENTORY_ACCOUNT" not in outs["services_ledger.xml"] or
            all("description" not in l or "<description></description>" in l
                for l in xl if "INVENTORY_ACCOUNT" in l))

        # S09 claims：条数与 type 正确（行级粒度）
        _, claims_xml = quarantine(POISON_XML, "xml")
        _, claims_java = quarantine(POISON_JAVA, "java")
        types_xml = [c[1] for c in claims_xml]
        types_java = [c[1] for c in claims_java]
        chk("S09 claims：xml 声明含 xml-comment 与 xml-description",
            "xml-comment" in types_xml and "xml-description" in types_xml)
        chk("S10 claims：java 声明 type=java-comment 且行号含 2/4/5",
            set(types_java) == {"java-comment"} and
            {c[0] for c in claims_java} >= {2, 4, 5})

        # S11 audit 红线：来源行落 description 必红
        cl_file = tmp / "claims.jsonl"
        rows = [{"file": "servicedef/services_ledger.xml", "line": 5, "type": "xml-description",
                 "text": "Create Fixed Asset (D: INVENTORY_ACCOUNT, C: COGS_ACCOUNT)"},
                {"file": "src/AssetLedger.java", "line": 2, "type": "java-comment", "text": "失真"},
                {"file": "src/AssetLedger.java", "line": 4, "type": "java-comment", "text": "行内注释"},
                {"file": "src/AssetLedger.java", "line": 5, "type": "java-comment", "text": "代码事实"}]
        cl_file.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        specdir = tmp / "specs"
        specdir.mkdir()
        (specdir / "red.md").write_text(SPEC_REF_RED, encoding="utf-8")
        import io
        from contextlib import redirect_stdout
        f1 = io.StringIO()
        rc_red = 0
        with redirect_stdout(f1):
            try:
                rc_red = do_audit(tmp, cl_file)
            except SystemExit as e:
                rc_red = e.code or 0
        chk("S11 audit：来源行落 description（services_ledger.xml:5）必红", rc_red == 1 and "[红]" in f1.getvalue())

        # S12 audit 反向：来源行指纯代码行（第 6 行 debitEntry 无任何注释）必绿
        (specdir / "ok.md").write_text(SPEC_REF_OK, encoding="utf-8")
        (specdir / "red.md").unlink()
        f2 = io.StringIO()
        rc_ok = 0
        with redirect_stdout(f2):
            try:
                rc_ok = do_audit(tmp, cl_file)
            except SystemExit as e:
                rc_ok = e.code or 0
        chk("S12 audit：来源行指纯代码行（AssetLedger.java:6）不红", rc_ok == 0 and "[绿]" in f2.getvalue())

        # S13 audit 范围引用展开（file:4-6 覆盖 4/5 两行声明必红）
        (specdir / "rng.md").write_text("- 关键定位：src/AssetLedger.java:4-6 的 post\n", encoding="utf-8")
        f3 = io.StringIO()
        rc_rng = 0
        with redirect_stdout(f3):
            try:
                rc_rng = do_audit(tmp, cl_file)
            except SystemExit as e:
                rc_rng = e.code or 0
        (specdir / "rng.md").unlink()
        chk("S13 audit：范围引用 4-6 展开命中 4/5 行声明必红", rc_rng == 1)

        # S14 能红自证（变异探针）：禁用隔离（恒等 strip＝「AI 一边读一边分辨」的模拟）
        #      毒文本残留断言必须翻红——否则尺子恒真，全绿无意义。
        identity = lambda text, kind: (text, [])
        stripped_disabled, _ = identity(POISON_XML, "xml")
        xl_d = stripped_disabled.splitlines()
        poison_survives = "INVENTORY_ACCOUNT" in xl_d[4] and "<description></description>" not in xl_d[4]
        chk("S14 能红自证：禁用隔离后毒 description 残留（断言必翻红的面存在）", poison_survives)
        # 反打：若有人把 S07/S08 的判据改松，这里证明毒文本检测确实在咬
        try:
            _expect("<description></description>" in xl_d[4],
                    "禁用隔离下不应出现空 description 骨架")
            chk("S15 反恒真哨兵：恒等输出判否正常（未把毒视图当干净）", False)
        except AssertionError:
            chk("S15 反恒真哨兵：恒等输出被判否（畸形视图不许蒙混过 S07 判据）", True)

    print(f"—— comment_quarantine selftest：{15 - len(fails)}/15 " + ("全绿" if not fails else f"红={fails}"))
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="注释物理隔离器（strip/claims/audit/selftest）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_io(p):
        p.add_argument("--root", default=".", help="项目根（--files/--glob 相对此目录）")
        p.add_argument("--files", nargs="+", help="显式文件清单（相对 root）")
        p.add_argument("--glob", dest="pattern", help="glob 模式（相对 root，递归）")

    p1 = sub.add_parser("strip", help="产纯代码视图（行号保持）")
    add_io(p1)
    p1.add_argument("--out", required=True, help="输出目录（保持相对路径结构）")
    p2 = sub.add_parser("claims", help="产声明清单（JSON 行式）")
    add_io(p2)
    p2.add_argument("--out", default="", help="输出文件（缺省 stdout）")
    p3 = sub.add_parser("audit", help="来源行红线：断言来源行落声明清单必红")
    p3.add_argument("--spec-root", required=True, help="spec 树根（rglob *.md）")
    p3.add_argument("--claims", required=True, help="claims 产出的声明清单文件")
    p4 = sub.add_parser("selftest", help="自证（含毒注释夹具能红自证）")
    p4.add_argument("--root", default=".")

    args = ap.parse_args(argv)
    if args.cmd == "selftest":
        rc = run_selftest()
        _append_runs_log("selftest", "-", f"{'绿' if rc == 0 else '红'}")
        return rc
    if args.cmd == "strip":
        root = Path(args.root).resolve()
        targets = collect_files(root, args.files, args.pattern)
        if not targets:
            print("[红] strip｜没有可用目标（--files/--glob 皆空或扩展名不在首批三族）")
            return 2
        rc = do_strip(root, targets, Path(args.out).resolve())
        _append_runs_log("strip", str(root), f"{len(targets)} 文件 rc={rc}")
        return rc
    if args.cmd == "claims":
        root = Path(args.root).resolve()
        targets = collect_files(root, args.files, args.pattern)
        if not targets:
            print("[红] claims｜没有可用目标（--files/--glob 皆空或扩展名不在首批三族）")
            return 2
        rc = do_claims(root, targets, Path(args.out).resolve() if args.out else None)
        _append_runs_log("claims", str(root), f"rc={rc}")
        return rc
    if args.cmd == "audit":
        rc = do_audit(Path(args.spec_root).resolve(), Path(args.claims).resolve())
        _append_runs_log("audit", str(args.spec_root), f"rc={rc}")
        return rc
    return 2


if __name__ == "__main__":
    sys.exit(main())
