#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""追踪矩阵生成器（trace_matrix）——把「条款↔符号↔测试↔走查↔卡」从人读面变成机读面。

    py scripts/trace_matrix.py gen   --root <项目根> [--apply]   # 默认只打印摘要，--apply 才写 trace/matrix.json
    py scripts/trace_matrix.py check --root <项目根> [--heatmap] # 只读校验：死指针/过期/反标/测试债热区；--heatmap 按模块聚合热区
    py scripts/trace_matrix.py selftest [--tmp-root <目录>]      # 红例自证，只写临时树

产物：`<项目根>/trace/matrix.json`（可机读、可 diff、可被 spec_check C17 复核）。
数据源全是现成件，不需要人工登记：
  · 需求块 `#### R-xx | 标题` ＋ `- 关键定位：` / `- 验收：` 两行（规格层本来就有）
  · 测试代码里反向标记 `@pytest.mark.req("R-xx")` / `# req: R-xx` / `// req: R-xx`（「代码即追踪」）
  · 卡片目录（卡号→文件）、PRD 走查清单（条号）

判据四件（check 用，spec_check C17 复用同一语义）：
  T01 活性：矩阵里每个 code 符号必须在其文件里真出现；tests 的 `文件::用例名` 必须真存在；卡文件必须真在盘
  T02 时效：specs/PRD/卡库任一文件的 md5 与矩阵指纹不符 ⇒ 矩阵过期（改了规格没重生成＝读的是旧账）
  T03 反标：测试里标了 R 号、但该需求验收行没写这条测试 ⇒ 记警（验收行是权威，测试标记只是并行证据源）
  T04 测试债热区（v1.2.0 · K32）：有 code 定位的条款，验收行无测试指针 ∧ 无走查锚 ∧ 反扫无反标
      ⇒ 记警（🔴只警不红——存量项目首跑必然大面积命中，警级不拦人）；--heatmap 按模块聚合输出、行数封顶

  v1.3.0（K40 · 矩阵解析扩容）：解析器扩容，字段不动——LOC_ITEM/CODE_EXT 扩展名表 +groovy/xml，
  TEST_ITEM 加文件名 Tests 形态分支（Java 系测试不在 tests/ 目录，arm3-run1 半链实锚）。

退出码：0 干净｜1 有红（--strict 时含警）｜2 根目录/用法不对。
零第三方依赖，只用标准库。
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

VERSION = "1.4.0"
MATRIX_REL = Path("trace") / "matrix.json"

REQ_HEAD = re.compile(r"^#{2,5}\s+(R-[\w.\-]+)\s*(?:[|｜]\s*(.+?))?\s*$")
META_LINE = re.compile(r"^\s*[-*]?\s*(状态|验收|关联|来源|备注|优先级|负责人|关键定位|修订)\s*[：:]\s*(.*)$")
# 代码定位：路径（带扩展名）＋ 可选的「的 <片段>」
# 🔴 交替按先后命中：tsx 必须排在 ts 前、jsx 排在 js 前，否则 BookingForm.tsx 会被截成 .ts
#    （groovy/xml 与现役各扩展名无前缀冲突，追加在尾部）
# v1.3.0（K40 矩阵解析扩容）：扩展名表抽成单占行常量——单源维护＋变异探针臂锚点
#    （S37/S38 按行首锚点整行替换打哑抽取面，拆行=探针失锚）。
LOC_EXT = "tsx|ts|jsx|js|vue|py|go|rs|java|sql|groovy|xml"   # 🔴 单占一行：S37 变异臂锚点（打哑=换永不匹配形态，code 抽取归零）
LOC_ITEM = re.compile(
    rf"(?P<path>[\w\-./\\]+\.(?:{LOC_EXT}))"
    r"(?:\s*的\s*(?P<tail>[^（(；;，,。\n]*))?"
)
# 测试定位：路径里的 test 文件 ＋ 可选的 `::用例名` 或 ` 的 用例名`
# v1.3.0（K40）：两分支＝①tests?/__tests__ 路径段（原判据，扩展名随 TEST_EXT）②文件名 Tests 形态
#    （Java 系测试不在 tests/ 目录，如 MigrateInvoiceElectronicCodeTests.groovy，arm3 半链实锚）。
# 🔴 大小写敏感是防误伤判据的一半：Contest/Latest 类文件名只含小写 test 子串，不得命中（S34 反例钉住）。
# v1.4.0（K46 F2）：分支①抽单占行常量 TEST_DIR_SEG——允许多级嵌套子目录（tests/pytests/unit/...，
#    K37 salt 实锚三行，S39 回放）＋左边界 (?<![A-Za-z0-9_]) 防 contest/（含 "test/" 子串）误伤
#    （S40 反例钉住；my-tests/ src/tests/ 等合法形态不受影响）。
TEST_EXT = "tsx|ts|jsx|js|mjs|py|groovy|java|xml"   # 🔴 单占一行：S38 变异臂锚点（打哑=换永不匹配形态，tests 抽取归零）
TEST_DIR_SEG = r"[\w\-./\\]*(?<![A-Za-z0-9_])(?:tests?|__tests__)/[\w\-./\\]+"   # 🔴 单占一行：S41 变异臂锚点（K46 F2 嵌套测试路径分支①；打哑=换永不匹配形态，嵌套 tests 抽取归零）
TEST_ITEM = re.compile(
    rf"(?P<path>"
    rf"{TEST_DIR_SEG}\.(?:{TEST_EXT})"
    rf"|[\w\-./\\]*\w+Tests?\.(?:{TEST_EXT})"
    r")"
    r"(?:::(?P<sym1>[A-Za-z_][\w]*))?"
    r"(?:\s*的\s*(?P<sym2>[^\s（(；;，,。\n]+))?"
)
WALK_ITEM = re.compile(r"走查(?:清单)?第\s*([0-9][0-9、/／,，和\s]*?)\s*条")
CARD_ITEM = re.compile(r"卡\s*#?\s*([A-Z]?\d+(?:\s*[/／]\s*[A-Z]?\d+)*)")
SYMBOL = re.compile(r"[A-Za-z_][\w]{2,}")
REQ_MARK = re.compile(r"(?:pytest\.mark\.req\(\s*[\"']|#\s*req:\s*|//\s*req:\s*|@req\s+)(R-[\w.\-]+)")

CODE_EXT = (".py", ".ts", ".tsx", ".js", ".jsx", ".vue", ".go", ".rs", ".java", ".sql",
            ".groovy", ".xml")


def read_text(p: Path) -> str:
    if not p.is_file():
        return ""
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return p.read_text(encoding="utf-8", errors="replace")


def rel(root: Path, p: Path) -> str:
    try:
        return Path(p).relative_to(root).as_posix()
    except ValueError:
        return str(p).replace("\\", "/")


def md5_of(p: Path) -> str:
    if not p.is_file():
        return ""
    return hashlib.md5(p.read_bytes()).hexdigest()


def norm_symbol(raw: str):
    """把 ` 的 XXX` 片段里的符号名抠出来；抠不出可信标识符就返回 None（只查文件存在）。"""
    if not raw:
        return None
    raw = raw.strip()
    if not raw:
        return None
    # `a~d` 展开式 → 取 `~` 前那段（真名就是它）
    if "~" in raw:
        raw = raw.split("~")[0]
    if "*" in raw:
        head = raw.split("*")[0]
        return head if len(head) >= 3 else None
    hits = SYMBOL.findall(raw)
    if not hits:
        return None
    return hits[-1]


def parse_spec_file(f: Path, root: Path):
    """→ [{id, title, status, code[], tests[], walkthrough[], cards[]}]"""
    out, cur = [], None
    for line in read_text(f).splitlines():
        m = REQ_HEAD.match(line)
        if m:
            if cur:
                out.append(cur)
            cur = {"id": m.group(1), "title": (m.group(2) or "").strip(),
                   "spec": rel(root, f), "specKey": Path(f).parent.name,
                   "status": "", "code": [], "tests": [], "walkthrough": [], "cards": []}
            continue
        if cur is None:
            continue
        mm = META_LINE.match(line)
        if not mm:
            continue
        key, body = mm.group(1), mm.group(2)
        if key == "状态":
            cur["status"] = re.split(r"[（(]", body, maxsplit=1)[0].strip()
        elif key == "关键定位":
            for it in LOC_ITEM.finditer(body):
                tail = norm_symbol(it.group("tail"))
                cur["code"].append({"file": it.group("path").replace("\\", "/"), "symbol": tail})
        elif key == "验收":
            cur["acceptance"] = body
            for it in TEST_ITEM.finditer(body):
                sym = it.group("sym1") or norm_symbol(it.group("sym2"))
                cur["tests"].append({"file": it.group("path").replace("\\", "/"), "symbol": sym})
            for it in WALK_ITEM.finditer(body):
                for n in re.split(r"[、/／,，\s]+", it.group(1)):
                    if n.isdigit():
                        cur["walkthrough"].append(int(n))
            for it in CARD_ITEM.finditer(body):
                for n in re.split(r"\s*[/／]\s*", it.group(1)):
                    if n:
                        cur["cards"].append(n)
    if cur:
        out.append(cur)
    for b in out:
        b["code"] = dedup(b["code"], ("file", "symbol"))
        b["tests"] = dedup(b["tests"], ("file", "symbol"))
        b["walkthrough"] = sorted(set(b["walkthrough"]))
        b["cards"] = sorted(set(b["cards"]))
    return out


def dedup(items, keys):
    seen, out = set(), []
    for it in items:
        k = tuple(it.get(x) for x in keys)
        if k in seen:
            continue
        seen.add(k)
        out.append(it)
    return out


def parse_walkthrough_prd(root: Path) -> int:
    """PRD 走查清单的条目数（实测），用来给 C18 当分母。"""
    prd = root / "docs" / "pipeline" / "PRD.md"
    text = read_text(prd)
    if not text:
        return 0
    m = re.search(r"^#+\s*用户视角走查清单.*?$(.*)", text, re.M | re.S)
    if not m:
        return 0
    body = re.split(r"^#+\s", m.group(1), maxsplit=1, flags=re.M)[0]
    return len([l for l in body.splitlines() if re.match(r"^\s*\d+[.、)]\s*\S", l)])


def find_cards(root: Path):
    cards = []
    for sub in ("docs/pipeline/cards", "docs/pipeline/具体任务卡"):
        d = root / sub
        if d.is_dir():
            cards.extend(sorted(d.rglob("*.md")))
    return cards


def card_index(root: Path):
    """卡号 → 文件相对路径（一个卡号可能多文件，取集合）。"""
    idx = {}
    rx = re.compile(r"卡\s*#?\s*([A-Z]?\d+)")
    for f in find_cards(root):
        for m in rx.finditer(f.name):
            idx.setdefault(m.group(1), []).append(rel(root, f))
        # 文件名不带卡号时，退回扫正文首 40 行（施工图卡头通常有卡号）
        if not rx.search(f.name):
            for line in read_text(f).splitlines()[:40]:
                mm = rx.search(line)
                if mm:
                    idx.setdefault(mm.group(1), []).append(rel(root, f))
                    break
    return {k: sorted(set(v)) for k, v in idx.items()}


def scan_reverse(root: Path):
    """测试代码里的 R 号标记（代码即追踪）；返回 {R-xx: [文件::用例]}。"""
    rev = {}
    files = []
    for base in ("tests", "frontend/tests", "test", "src"):
        d = root / base
        if d.is_dir():
            files.extend(sorted(p for p in d.rglob("*") if p.suffix in CODE_EXT))
    for f in files:
        text = read_text(f)
        if not text or "req:" not in text and "mark.req(" not in text and "@req" not in text:
            continue
        lines = text.splitlines()
        def_line = [i for i, line in enumerate(lines)
                    if re.match(r"^\s*(?:async\s+)?def\s+test_|^\s*(?:test|it)\s*\(", line)]

        def name_after(idx):
            """标记行之后最近的用例定义名（装饰器在 def 之前的惯例；node:test 的字符串名整段取）。"""
            for i in def_line:
                if i >= idx:
                    m = re.search(r"(?:def\s+)([\w]+)|\(\s*[\"']([^\"']*)[\"']", lines[i])
                    if not m:
                        return ""
                    return (m.group(1) or m.group(2) or "").strip()
            return ""

        for i, line in enumerate(lines):
            for m in REQ_MARK.finditer(line):
                tname = name_after(i)
                key = f"{rel(root, f)}::{tname}" if tname else rel(root, f)
                rev.setdefault(m.group(1), [])
                if key not in rev[m.group(1)]:
                    rev[m.group(1)].append(key)
    return rev


def build_fingerprint(root: Path, spec_files, card_files):
    fp = {}
    for f in spec_files:
        fp[rel(root, f)] = md5_of(f)
    prd = root / "docs" / "pipeline" / "PRD.md"
    if prd.is_file():
        fp[rel(root, prd)] = md5_of(prd)
    fp["__cards__"] = md5_of_list([md5_of(f) for f in card_files])
    fp["__tests__"] = md5_of_list([md5_of(f) for f in (root / "tests").rglob("*.py")]) \
        if (root / "tests").is_dir() else ""
    return fp


def md5_of_list(items):
    return hashlib.md5("".join(sorted(items)).encode("utf-8")).hexdigest()


def gen(root: Path):
    specs_dir = root / "specs"
    if (root / "openspec" / "specs").is_dir():
        specs_dir = root / "openspec" / "specs"
    spec_files = sorted(specs_dir.rglob("*.md")) if specs_dir.is_dir() else []
    reqs = []
    for f in spec_files:
        reqs.extend(parse_spec_file(f, root))

    cards = card_index(root)
    walk_count = parse_walkthrough_prd(root)
    reverse = scan_reverse(root)

    requirements = {}
    walk_index = {}
    for b in reqs:
        entry = dict(b)
        entry["cardFiles"] = {c: cards.get(c, []) for c in b["cards"]}
        entry["reverseTests"] = reverse.get(b["id"], [])
        requirements[b["id"]] = entry
        for n in b["walkthrough"]:
            walk_index.setdefault(str(n), [])
            if b["id"] not in walk_index[str(n)]:
                walk_index[str(n)].append(b["id"])

    matrix = {
        "schema": 1,
        "generator": f"trace_matrix.py v{VERSION}",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": {
            "requirements": len(requirements),
            "with_code": sum(1 for r in requirements.values() if r["code"]),
            "with_tests": sum(1 for r in requirements.values() if r["tests"]),
            "with_walkthrough": sum(1 for r in requirements.values() if r["walkthrough"]),
            "with_cards": sum(1 for r in requirements.values() if r["cards"]),
            "walkthrough_items_in_prd": walk_count,
            "walkthrough_items_covered": len(walk_index),
            "cards_on_disk": len({p for v in cards.values() for p in v}),
        },
        "fingerprint": build_fingerprint(root, spec_files, find_cards(root)),
        "requirements": requirements,
        "walkthrough": walk_index,
        "reverse_tests": reverse,
    }
    return matrix


# ---------------------------------------------------------------- 校验（C17 复用这一套语义）

def symbol_hits(root: Path, f: str, sym):
    """文件在不在、符号在不在。返回 (ok, 原因)。"""
    p = root / f
    if not p.is_file():
        return False, "文件不存在"
    if not sym:
        return True, ""
    text = read_text(p)
    if sym in text:
        return True, ""
    if "*" in sym or "~" in sym:  # 模式式锚点：用前缀兜一层
        head = re.split(r"[~*]", sym)[0]
        if head and head in text:
            return True, ""
    return False, f"符号 {sym} 在文件里找不到（死指针）"


# v1.2.0（K32 · T04 测试债热区）两面开关：
HEAT_ON = True   # 🔴 单占一行：变异探针臂（S28）按行首锚点整行替换打哑 T04，拆行=探针失锚。
HEATMAP_MAX_LINES = 60   # 🔴 单占一行：--heatmap 输出封顶（K32 注记≤60 行，防红牌洪水逼人关尺）；S30 按行首锚点打小验证真被读。


def _is_hot(e) -> bool:
    """T04 热区判定（单源，lint_matrix 与 heatmap 共用）：有 code 定位 ∧ 验收行无测试指针
    ∧ 无走查锚 ∧ 反扫无反标。只警不红——存量项目首跑必然大面积命中，警级不拦人（细则 §6.5）。"""
    if not HEAT_ON:
        return False
    return bool(e.get("code")) and not e.get("tests") \
        and not e.get("walkthrough") and not e.get("reverseTests")


def lint_matrix(root: Path, strict=False):
    """→ (items, exited)  items=[(级别, 位置, 人话)]，级别 ∈ {"红","警"}"""
    items = []
    mp = root / MATRIX_REL
    if not mp.is_file():
        items.append(("警", rel(root, mp), "没有追踪矩阵（可选增强：跑 trace_matrix.py gen --root <项目根> --apply）"))
        return items
    try:
        m = json.loads(read_text(mp))
    except json.JSONDecodeError as e:
        items.append(("红", rel(root, mp), f"矩阵不是合法 JSON：{e}"))
        return items

    reqs = m.get("requirements") or {}
    if not reqs:
        items.append(("红", rel(root, mp), "矩阵里没有任何需求条目（空矩阵＝没追踪）"))
        return items

    # T02 时效：指纹对不上 ⇒ 读的是旧账
    specs_dir = root / "openspec" / "specs" if (root / "openspec" / "specs").is_dir() else root / "specs"
    spec_files = sorted(specs_dir.rglob("*.md")) if specs_dir.is_dir() else []
    now_fp = build_fingerprint(root, spec_files, find_cards(root))
    old_fp = m.get("fingerprint") or {}
    stale = sorted(k for k in now_fp if old_fp.get(k) != now_fp[k])
    if stale:
        items.append(("警", rel(root, mp),
                      f"矩阵已过期（{len(stale)} 个源文件变过，首条 {stale[0]}）——重跑 gen --apply"))

    # T01 活性
    for rid, e in reqs.items():
        for c in e.get("code") or []:
            ok, why = symbol_hits(root, c.get("file", ""), c.get("symbol"))
            if not ok:
                items.append(("红", rel(root, mp), f"{rid} 的 code 定位失效：{c.get('file')}——{why}"))
        for t in e.get("tests") or []:
            ok, why = symbol_hits(root, t.get("file", ""), t.get("symbol"))
            if not ok:
                items.append(("红", rel(root, mp), f"{rid} 的 tests 定位失效：{t.get('file')}——{why}"))
        for cid, files in (e.get("cardFiles") or {}).items():
            if not files:
                items.append(("红", rel(root, mp), f"{rid} 声称卡 {cid} 接住，但卡库里找不到卡 {cid}"))
        if not e.get("code") and not e.get("tests") and not e.get("walkthrough"):
            items.append(("警", rel(root, mp), f"{rid} 三面皆空（无符号/无测试/无走查）——纯文字条款？"))
        # T03 反标：测试标了 R 号但验收行没提这个测试文件
        # 判据按**文件级**（验收行已指向该测试文件就算登记；逐用例比对会把「文件里新加一条用例」
        # 也判成未登记，噪声大于信号）。
        # 🔴 目录/通配也算登记（外部评审指出的假阳面）：验收行常写「tests/api/ 全量回归」，
        #    反标却落在 tests/api/test_r36.py——父目录被验收行提到即视为已登记。
        rev = e.get("reverseTests") or []
        acc = e.get("acceptance") or ""
        declared_files = {t.get("file") for t in (e.get("tests") or []) if t.get("file")}

        def _registered(path):
            if path in declared_files:
                return True
            # 只认「至少两级」的目录前缀（tests/api）；单独一个 tests 几乎每行都出现，认它等于关掉 T03
            parent = path.rsplit("/", 1)[0] if "/" in path else ""
            return "/" in parent and parent in acc

        undeclared = [x for x in rev if not _registered(x.split("::")[0])]
        if undeclared:
            items.append(("警", rel(root, mp),
                          f"{rid} 有 {len(undeclared)} 处测试反标，验收行里没有这个测试文件（首条 {undeclared[0]}）"))
        # T04 测试债热区（v1.2.0 · K32）：判定单源＝_is_hot；警点名条款与模块，只警不红
        if _is_hot(e):
            items.append(("警", rel(root, mp),
                          f"{rid} 测试债热区：有代码定位但四路皆无测试（验收行无测试指针/无走查锚/无反标）"
                          f"——模块 {e.get('specKey', '')}，动刀前先补核心链路测试"))
    return items


# v1.1.0（K02 · MUST-17 运行读数）：每次运行向证据家（skill 库根旁 __ever-spec-evidence/，K36 外移）的 runs.log 追加一行读数——
# 目标项目零写入（只读承诺不变），写不进去静默跳过（尽力而为，绝不影响退出码）。
# 环境变量 EVSPEC_RUNS_LOG 改落点（selftest 重定向进临时树用）。行格式单源＝细则 §6.7。
RUNSLOG_ON = True   # 🔴 单占一行：变异探针臂（S22）按行首锚点整行替换，拆行=探针失锚。


def _append_runs_log(tool, action, where, red=None, warn=None, detail=""):
    try:
        log = Path(os.environ.get("EVSPEC_RUNS_LOG") or
                   (Path(__file__).resolve().parent.parent.parent / "__ever-spec-evidence" / "runs.log"))
        log.parent.mkdir(parents=True, exist_ok=True)
        parts = [datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), tool, action, where]
        if red is not None:
            parts.append(f"红 {red}｜警 {warn}")
        if detail:
            parts.append(detail)
        with log.open("a", encoding="utf-8") as f:
            f.write("｜".join(parts) + "\n")
    except Exception:
        pass


def cmd_gen(args):
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"[根目录不对] {root} 不存在或不是目录 ⇒ 退 2")
        return 2
    m = gen(root)
    s = m["summary"]
    print(f"[trace_matrix v{VERSION}] root={root}")
    print(f"[摘要] 需求 {s['requirements']}｜有符号 {s['with_code']}｜有测试 {s['with_tests']}"
          f"｜有走查 {s['with_walkthrough']}｜有卡 {s['with_cards']}"
          f"｜PRD 走查 {s['walkthrough_items_in_prd']} 条/覆盖 {s['walkthrough_items_covered']}"
          f"｜卡文件 {s['cards_on_disk']}")
    if not args.apply:
        print(f"[干跑] 未写盘。加 --apply 写到 {MATRIX_REL.as_posix()}")
        if RUNSLOG_ON:
            _append_runs_log("trace_matrix", "gen", f"root={root}", detail="干跑")
        return 0
    out = root / MATRIX_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(m, ensure_ascii=False, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    tmp.replace(out)
    print(f"[已写] {rel(root, out)}（{out.stat().st_size} 字节）")
    if RUNSLOG_ON:
        _append_runs_log("trace_matrix", "gen", f"root={root}", detail="--apply")
    return 0


def _print_heatmap(root: Path):
    """--heatmap（v1.2.0 · K32）：T04 热区按模块聚合输出，行数封顶 HEATMAP_MAX_LINES。
    只读显示面：矩阵缺席/坏档只提示不拦人（与 T04 只警不红同一口径）。"""
    mp = root / MATRIX_REL
    if not mp.is_file():
        print("[热区图] 无矩阵——先跑 gen --root <项目根> --apply 生成 trace/matrix.json 再看热区")
        return
    try:
        m = json.loads(read_text(mp))
    except json.JSONDecodeError:
        print("[热区图] 矩阵不是合法 JSON，热区无从谈起（重跑 gen --apply 修复）")
        return
    zones = {}
    reqs = m.get("requirements") or {}
    for rid, e in reqs.items():
        if _is_hot(e):
            zones.setdefault(e.get("specKey") or "(无模块)", []).append(rid)
    if not zones:
        print("[热区图] 零热区：所有带代码定位的条款都有测试指针/走查锚/反标接住")
        return
    total = sum(len(v) for v in zones.values())
    with_code = sum(1 for e in reqs.values() if e.get("code"))
    rows = [f"  {mod}｜{len(rids)} 条｜{'、'.join(rids)}"
            for mod, rids in sorted(zones.items(), key=lambda kv: (-len(kv[1]), kv[0]))]
    lines = [f"[热区图] T04 测试债热区按模块聚合（{len(zones)} 模块 {total} 条，按条数降序）"]
    budget = HEATMAP_MAX_LINES - 3   # 头行＋截断提示行＋汇总行各占 1
    if len(rows) > budget:
        lines += rows[:budget]
        lines.append(f"  …（截断：其余 {len(rows) - budget} 个模块见 trace/matrix.json，先修热区多的模块）")
    else:
        lines += rows
    lines.append(f"[热区汇总] 热区 {total} 条／带定位条款 {with_code} 条——警级不拦人，动刀前按存量树 S3 补核心链路测试")
    for l in lines:
        print(l)


def cmd_check(args):
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"[根目录不对] {root} 不存在或不是目录 ⇒ 退 2")
        return 2
    items = lint_matrix(root, strict=args.strict)
    print(f"[trace_matrix check v{VERSION}] root={root}")
    for level, where, msg in items:
        print(f"[{level}] T01–T04｜{where}｜{msg}")
    if not items:
        print("[全绿] 矩阵活性、时效、反标、测试债热区四件零红零警")
    if getattr(args, "heatmap", False):
        _print_heatmap(root)
    reds = sum(1 for i in items if i[0] == "红")
    warns = len(items) - reds
    print(f"[汇总] 红 {reds}｜警 {warns}")
    if RUNSLOG_ON:
        _append_runs_log("trace_matrix", "check", f"root={root}", red=reds, warn=warns)
    return 1 if reds or (args.strict and warns) else 0


# ---------------------------------------------------------------- 夹具

GOOD_SPEC = """# 主规格 · 预约

> 唯一真源。

#### R-1 | 营业窗
系统应在时间落在 08:00 至 20:00 之外时拒绝该次预约。
- 状态：生效
- 验收：tests/test_rules.py::test_window＋走查清单第 3、4 条
- 关键定位：app/rules.py 的 validate_window（实况定位）

#### R-2 | 取消
当用户取消自己的预约时，系统应把状态置为已取消。
- 状态：生效
- 验收：tests/test_cancel.py 的 test_cancel_a~b
- 关键定位：app/cancel.py 的 cancel_booking
"""

GOOD_PRD = """# PRD

### 项目宪章

1. 端口固定 8000。
2. 禁止 GPL 依赖。

## 用户视角走查清单

1. 打开首页看到三张卡。
2. 创建一场成功。
3. 超窗创建被拒。
"""

GOOD_TEST_RULES = """import pytest


@pytest.mark.req("R-1")
def test_window():
    assert True
"""

GOOD_TEST_CANCEL = """def test_cancel_a():
    assert True


def test_cancel_b():
    assert True
"""


_SEQ = [0]


def mk_tree(tmp_root: Path):
    _SEQ[0] += 1
    root = tmp_root / f"p{_SEQ[0]}"
    (root / "specs" / "booking").mkdir(parents=True)
    (root / "docs" / "pipeline" / "cards").mkdir(parents=True)
    (root / "tests").mkdir(parents=True)
    (root / "app").mkdir(parents=True)
    (root / "specs" / "booking" / "spec.md").write_text(GOOD_SPEC, encoding="utf-8")
    (root / "docs" / "pipeline" / "PRD.md").write_text(GOOD_PRD, encoding="utf-8")
    (root / "docs" / "pipeline" / "cards" / "卡B1_预约校验.md").write_text("# 卡B1\n\n覆盖 R-1 R-2\n", encoding="utf-8")
    (root / "tests" / "test_rules.py").write_text(GOOD_TEST_RULES, encoding="utf-8")
    (root / "tests" / "test_cancel.py").write_text(GOOD_TEST_CANCEL, encoding="utf-8")
    (root / "app" / "rules.py").write_text("def validate_window():\n    return True\n", encoding="utf-8")
    (root / "app" / "cancel.py").write_text("def cancel_booking():\n    return True\n", encoding="utf-8")
    return root


def cmd_selftest(args):
    home = Path(__file__).resolve().parent
    tmp_root = Path(args.tmp_root) if args.tmp_root else home.parent / "_tmp-trace-selftest"
    if tmp_root.exists():
        shutil.rmtree(tmp_root, ignore_errors=True)
    tmp_root.mkdir(parents=True, exist_ok=True)
    os.environ["EVSPEC_RUNS_LOG"] = str(tmp_root / "runs.log")   # v1.1.0（K02）：运行读数落临时树
    results = []

    def chk(desc, cond, detail=""):
        results.append((desc, bool(cond), detail))

    _src_self = Path(__file__).resolve().read_text(encoding="utf-8")

    def run_mutant(anchor, replacement, cli):
        """变异探针（v1.1.0 随 K02 runs.log 接线臂引入）：打坏实现本体后重载，点名现象必须翻面。"""
        import io
        import contextlib
        hits = [l for l in _src_self.splitlines() if l.strip().startswith(anchor)]
        if not hits:
            return None, ""
        g = {"__file__": str(Path(__file__).resolve()), "__name__": "trace_mutant"}
        try:
            exec(compile(_src_self.replace(hits[0], replacement), "<trace_mutant>", "exec"), g)
        except Exception:
            return None, ""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = g["main"](list(cli))
        return rc, buf.getvalue()

    root = mk_tree(tmp_root)
    m = gen(root)
    reqs = m["requirements"]
    chk("S01 gen 抽到 2 条需求", len(reqs) == 2, f"实际={list(reqs)}")
    chk("S02 R-1 的 code 抽到 app/rules.py::validate_window",
        {"file": "app/rules.py", "symbol": "validate_window"} in reqs["R-1"]["code"],
        f"实际={reqs['R-1']['code']}")
    chk("S03 R-1 的 tests 抽到 test_window（::形式）",
        {"file": "tests/test_rules.py", "symbol": "test_window"} in reqs["R-1"]["tests"],
        f"实际={reqs['R-1']['tests']}")
    chk("S04 R-2 的 tests 抽到 test_cancel_a（`的 X~Y` 形式取前半段）",
        {"file": "tests/test_cancel.py", "symbol": "test_cancel_a"} in reqs["R-2"]["tests"],
        f"实际={reqs['R-2']['tests']}")
    chk("S05 R-1 的走查抽到 [3,4]", reqs["R-1"]["walkthrough"] == [3, 4],
        f"实际={reqs['R-1']['walkthrough']}")
    chk("S06 反向扫描抓到 @pytest.mark.req('R-1')",
        any("test_window" in x for x in m["reverse_tests"].get("R-1", [])),
        f"实际={m['reverse_tests']}")
    chk("S07 PRD 走查条目数实测 3", m["summary"]["walkthrough_items_in_prd"] == 3,
        f"实际={m['summary']['walkthrough_items_in_prd']}")

    # —— 干净树：活性能绿
    out = root / MATRIX_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    items0 = lint_matrix(root)
    greens_only = [i for i in items0 if i[0] == "红"]
    chk("S08 新鲜矩阵零红（T03 允许警）", not greens_only, f"红={greens_only}")

    # —— 符号死指针
    (root / "app" / "rules.py").write_text("def validate_other():\n    return True\n", encoding="utf-8")
    red1 = [i for i in lint_matrix(root) if i[0] == "红"]
    chk("S09 符号被改名 ⇒ T01 红且点名 R-1", any("R-1" in i[2] for i in red1), f"红={red1}")

    # —— 测试文件消失
    root2 = mk_tree(tmp_root)
    m2 = gen(root2)
    (root2 / MATRIX_REL).parent.mkdir(parents=True, exist_ok=True)
    (root2 / MATRIX_REL).write_text(json.dumps(m2, ensure_ascii=False), encoding="utf-8")
    (root2 / "tests" / "test_rules.py").unlink()
    red2 = [i for i in lint_matrix(root2) if i[0] == "红"]
    chk("S10 测试文件被删 ⇒ T01 红且点名 R-1", any("R-1" in i[2] for i in red2), f"红={red2}")

    # —— 卡声称存在但卡库没有
    root3 = mk_tree(tmp_root)
    m3 = gen(root3)
    m3["requirements"]["R-2"]["cards"] = ["Z9"]
    m3["requirements"]["R-2"]["cardFiles"] = {"Z9": []}
    (root3 / MATRIX_REL).parent.mkdir(parents=True, exist_ok=True)
    (root3 / MATRIX_REL).write_text(json.dumps(m3, ensure_ascii=False), encoding="utf-8")
    red3 = [i for i in lint_matrix(root3) if i[0] == "红"]
    chk("S11 卡号查无此卡 ⇒ T01 红", any("Z9" in i[2] for i in red3), f"红={red3}")

    # —— 矩阵过期
    root4 = mk_tree(tmp_root)
    m4 = gen(root4)
    (root4 / MATRIX_REL).parent.mkdir(parents=True, exist_ok=True)
    (root4 / MATRIX_REL).write_text(json.dumps(m4, ensure_ascii=False), encoding="utf-8")
    (root4 / "specs" / "booking" / "spec.md").write_text(GOOD_SPEC + "\n#### R-3 | 新条款\n系统应做点什么。\n", encoding="utf-8")
    warns4 = [i for i in lint_matrix(root4) if i[0] == "警"]
    chk("S12 改了规格没重生成 ⇒ T02 记警（不记红）",
        any("过期" in i[2] for i in warns4) and not [i for i in lint_matrix(root4) if i[0] == "红"],
        f"警={warns4}")

    # —— 缺矩阵记警不记红（可选增强，不许炸老项目）
    root5 = mk_tree(tmp_root)
    items5 = lint_matrix(root5)
    chk("S13 没有矩阵 ⇒ 记警不记红", [i[0] for i in items5] == ["警"], f"实际={items5}")

    # —— 反标未登记
    root6 = mk_tree(tmp_root)
    (root6 / "tests" / "test_rules.py").write_text(
        'import pytest\n\n@pytest.mark.req("R-2")\ndef test_extra():\n    assert True\n', encoding="utf-8")
    m6 = gen(root6)
    (root6 / MATRIX_REL).parent.mkdir(parents=True, exist_ok=True)
    (root6 / MATRIX_REL).write_text(json.dumps(m6, ensure_ascii=False), encoding="utf-8")
    warns6 = [i for i in lint_matrix(root6) if i[0] == "警"]
    chk("S14 测试标了 R-2 但验收行没写 ⇒ T03 记警", any("R-2" in i[2] for i in warns6), f"警={warns6}")

    # —— 外部评审回流（2026-10-18）：验收行常写「tests/api/ 全量回归」这种目录形式，
    # 反标却落在具体文件里 ⇒ 不认目录就会满屏假警（判据必须先过"不误伤"这一关）
    root7 = mk_tree(tmp_root)
    (root7 / "tests" / "api").mkdir(parents=True)
    (root7 / "tests" / "api" / "test_x.py").write_text(
        'import pytest\n\n@pytest.mark.req("R-2")\ndef test_dir_case():\n    assert True\n', encoding="utf-8")
    sp7 = root7 / "specs" / "booking" / "spec.md"
    sp7.write_text(read_text(sp7).replace("- 验收：tests/test_cancel.py 的 test_cancel_a~b",
                                         "- 验收：tests/api/ 全量回归"), encoding="utf-8")
    m7 = gen(root7)
    (root7 / MATRIX_REL).parent.mkdir(parents=True, exist_ok=True)
    (root7 / MATRIX_REL).write_text(json.dumps(m7, ensure_ascii=False), encoding="utf-8")
    warns7 = [i for i in lint_matrix(root7) if i[0] == "警"]
    chk("S19 目录形式验收（tests/api/ 全量回归）不被误报为「反标未登记」",
        not any("反标" in i[2] for i in warns7), f"警={warns7}")

    # —— 真出口
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc_ok = cmd_check(argparse.Namespace(root=str(root4), strict=False))
        rc_missing = cmd_check(argparse.Namespace(root=str(tmp_root / "不存在"), strict=False))
        rc_dry = cmd_gen(argparse.Namespace(root=str(root4), apply=False))
    chk("S15 真出口：有警非 strict 退 0", rc_ok == 0, f"退码={rc_ok}")
    chk("S16 真出口：根目录不存在退 2", rc_missing == 2, f"退码={rc_missing}")
    chk("S17 gen 干跑不写盘退 0", rc_dry == 0 and "[干跑]" in buf.getvalue(), f"退码={rc_dry}")

    # —— v1.1.0 S20~S22（K02 · MUST-17）：runs.log 运行读数接线
    rlog = tmp_root / "runs.log"

    def _rl_lines():
        return rlog.read_text(encoding="utf-8").splitlines() if rlog.is_file() else []

    n20 = len(_rl_lines())
    rc20 = cmd_check(argparse.Namespace(root=str(root4), strict=False))
    ls20 = _rl_lines()
    chk("S20 runs.log 接线：check 跑一次追加恰一行（带 trace_matrix/root/红警）",
        len(ls20) == n20 + 1 and "trace_matrix" in ls20[-1] and f"root={root4}" in ls20[-1],
        f"行数 {n20}→{len(ls20)} 尾行={ls20[-1][:64] if ls20 else '（无）'}")

    n21 = len(_rl_lines())
    rc21 = cmd_gen(argparse.Namespace(root=str(root4), apply=False))
    ls21 = _rl_lines()
    chk("S21 runs.log 接线：gen 干跑也落一行（带 干跑 标记）",
        rc21 == 0 and len(ls21) == n21 + 1 and "trace_matrix" in ls21[-1] and "干跑" in ls21[-1],
        f"行数 {n21}→{len(ls21)} 尾行={ls21[-1][:64] if ls21 else '（无）'}")

    n22 = len(_rl_lines())
    rc_m22, _ = run_mutant("RUNSLOG_ON = ", "RUNSLOG_ON = False", ["check", "--root", str(root4)])
    chk("S22 变异臂：RUNSLOG_ON 打哑 ⇒ 读数不再追加（接线被钉住）",
        rc_m22 == 0 and len(_rl_lines()) == n22,
        f"行数 {n22}→{len(_rl_lines())} 变异退码={rc_m22}")

    # —— v1.2.0 S23~S30（K32 · T04 测试债热区）：有 code 定位 ∧ 验收行无测试指针 ∧ 无走查锚
    # ∧ 反扫无反标 ⇒ 记警（只警不红——存量项目首跑必然大面积命中，警级不拦人）。
    # 三态＝有测试零警／无测试警点名条款与模块／走查锚豁免；反标豁免；变异臂打哑识别面翻面；
    # --heatmap 按模块聚合输出、行数封顶（K32 注记：防红牌洪水逼人关尺）。
    rootH = mk_tree(tmp_root)          # 好树：R-1 有 tests＋走查锚，R-2 有 tests ⇒ 天然零热区
    mH = gen(rootH)
    (rootH / MATRIX_REL).parent.mkdir(parents=True, exist_ok=True)
    (rootH / MATRIX_REL).write_text(json.dumps(mH, ensure_ascii=False), encoding="utf-8")
    chk("S23 T04 三态·好树零热区警（有规格有测试不许误伤）",
        not any("热区" in i[2] for i in lint_matrix(rootH)),
        f"警={[i[2] for i in lint_matrix(rootH) if '热区' in i[2]]}")

    (rootH / "app" / "report.py").write_text("def export_csv():\n    return True\n", encoding="utf-8")
    (rootH / "specs" / "booking" / "spec.md").write_text(GOOD_SPEC + """
#### R-3 | 报表导出
当用户点击导出时，系统应生成 CSV 文件。
- 状态：生效
- 关键定位：app/report.py 的 export_csv
""", encoding="utf-8")
    mH2 = gen(rootH)
    (rootH / MATRIX_REL).write_text(json.dumps(mH2, ensure_ascii=False), encoding="utf-8")
    hot24 = [i for i in lint_matrix(rootH) if "热区" in i[2]]
    chk("S24 T04 三态·有规格无测试 ⇒ 警（不红）且点名条款与模块",
        len(hot24) == 1 and hot24[0][0] == "警" and "R-3" in hot24[0][2] and "booking" in hot24[0][2],
        f"热区警={hot24}")

    import io as _io_h
    import contextlib as _ctx_h
    bufH = _io_h.StringIO()
    with _ctx_h.redirect_stdout(bufH):
        rcH = cmd_check(argparse.Namespace(root=str(rootH), strict=False, heatmap=True))
    outH = bufH.getvalue()
    chk("S27 --heatmap 按模块聚合：点名模块 booking 与条款 R-3，退 0",
        rcH == 0 and "booking" in outH and "R-3" in outH and "热区" in outH,
        f"退码={rcH} 输出尾={outH[-96:] if outH else '（无）'}")

    (rootH / "app" / "auth.py").write_text("def check_perm():\n    return True\n", encoding="utf-8")
    (rootH / "specs" / "booking" / "spec.md").write_text(
        read_text(rootH / "specs" / "booking" / "spec.md") + """
#### R-4 | 权限拦截
当无权限用户访问时，系统应拒绝该请求。
- 状态：生效
- 验收：走查清单第 3 条
- 关键定位：app/auth.py 的 check_perm
""", encoding="utf-8")
    mH3 = gen(rootH)
    (rootH / MATRIX_REL).write_text(json.dumps(mH3, ensure_ascii=False), encoding="utf-8")
    hot25 = [i for i in lint_matrix(rootH) if "热区" in i[2]]
    chk("S25 T04 三态·走查锚豁免（有 code 有走查锚无 tests 不记热区）",
        len(hot25) == 1 and "R-3" in hot25[0][2] and "R-4" not in hot25[0][2],
        f"热区警={hot25}")

    hot_pre = [i for i in lint_matrix(rootH) if "热区" in i[2]]
    rc_m28, out_m28 = run_mutant("HEAT_ON = ", "HEAT_ON = False",
                                 ["check", "--root", str(rootH), "--heatmap"])
    chk("S28 变异臂：HEAT_ON 打哑 ⇒ T04 识别面翻面（变异副本热区警消失且 heatmap 转零热区话术）",
        len(hot_pre) >= 1 and rc_m28 == 0
        and "R-3 测试债热区" not in (out_m28 or "") and "零热区" in (out_m28 or ""),
        f"打哑前={len(hot_pre)} 变异退码={rc_m28} 打哑后含热区警={'R-3 测试债热区' in (out_m28 or '')}")

    (rootH / "tests" / "test_report.py").write_text(
        'import pytest\n\n@pytest.mark.req("R-3")\ndef test_export():\n    assert True\n', encoding="utf-8")
    mH4 = gen(rootH)
    (rootH / MATRIX_REL).write_text(json.dumps(mH4, ensure_ascii=False), encoding="utf-8")
    hot26 = [i for i in lint_matrix(rootH) if "热区" in i[2]]
    chk("S26 T04 三态·反标豁免（反扫抓到 R-3 反标 ⇒ 热区消）",
        not any("R-3" in i[2] for i in hot26), f"热区警={hot26}")

    # heatmap 封顶（K32 注记 ≤60 行）：65 个模块各 1 条热区条款 ⇒ 必截断
    rootZ = mk_tree(tmp_root)
    (rootZ / "app").mkdir(exist_ok=True)
    for k in range(65):
        mod = rootZ / "specs" / f"mod{k:02d}"
        mod.mkdir()
        (mod / "spec.md").write_text(
            f"# 规格 mod{k:02d}\n\n#### R-K{k} | 条款 {k}\n当事件 {k} 发生，系统应处理 {k}。\n"
            f"- 状态：生效\n- 关键定位：app/m{k}.py 的 handle_{k}\n", encoding="utf-8")
        (rootZ / "app" / f"m{k}.py").write_text(f"def handle_{k}():\n    return {k}\n", encoding="utf-8")
    mZ = gen(rootZ)
    (rootZ / MATRIX_REL).parent.mkdir(parents=True, exist_ok=True)
    (rootZ / MATRIX_REL).write_text(json.dumps(mZ, ensure_ascii=False), encoding="utf-8")
    bufZ = _io_h.StringIO()
    with _ctx_h.redirect_stdout(bufZ):
        rcZ = cmd_check(argparse.Namespace(root=str(rootZ), strict=False, heatmap=True))
    zlines = bufZ.getvalue().splitlines()
    _zs = next((i for i, l in enumerate(zlines) if l.startswith("[热区图]")), None)
    _ze = next((i for i, l in enumerate(zlines) if l.startswith("[热区汇总]")), None)
    heat_block = zlines[_zs:_ze + 1] if _zs is not None and _ze is not None else []
    chk("S29 --heatmap 行数封顶：65 模块热区输出 ≤60 行且带截断提示",
        rcZ == 0 and heat_block and len(heat_block) <= 60 and any("截断" in l for l in heat_block),
        f"热区块行数={len(heat_block)} 截断提示={'截断' in bufZ.getvalue()}")

    rc_m30, out_m30 = run_mutant("HEATMAP_MAX_LINES = ", "HEATMAP_MAX_LINES = 3",
                                 ["check", "--root", str(rootZ), "--heatmap"])
    body30 = [l for l in (out_m30 or "").splitlines()
              if l.startswith("  ") and "截断" not in l]
    chk("S30 变异臂：HEATMAP_MAX_LINES 打小 ⇒ 截断提前发生（封顶参数真被读，防写死恒真）",
        rc_m30 == 0 and len(body30) == 0 and "截断" in (out_m30 or ""),
        f"数据行={len(body30)} 变异退码={rc_m30}")

    # —— v1.3.0 S31~S38（K40 · 矩阵解析扩容）：LOC_ITEM/CODE_EXT +groovy/xml，TEST_ITEM 加
    # 文件名 Tests 形态分支。夹具＝arm3-run1 真实行逐字（specs/invoice-ecode 形态），矩阵半链
    # （with_code=0/with_tests=0）是三臂 run1 实锚事故。判据改写=解析器扩容，字段不动。
    rootR = tmp_root / "p-arm3-replay"
    (rootR / "specs" / "invoice-ecode").mkdir(parents=True)
    _svc = (rootR / "applications" / "accounting" / "src" / "main" / "groovy"
            / "org" / "apache" / "ofbiz" / "accounting" / "invoice")
    _svc.mkdir(parents=True)
    (rootR / "applications" / "datamodel" / "entitydef").mkdir(parents=True)
    (rootR / "specs" / "invoice-ecode" / "spec.md").write_text(
        "# 主规格 · 电子发票码迁移\n\n#### R-901 | 电子发票码迁移\n系统应把纸质发票迁移为电子发票并保持幂等。\n"
        "- 状态：生效\n"
        "- 验收：走查清单第 2 条（行为验证＝MigrateInvoiceElectronicCodeTests.groovy 的 "
        "testMigrateInvoiceElectronicCodeBackfillAndIdempotency）\n"
        "- 关键定位：applications/accounting/src/main/groovy/org/apache/ofbiz/accounting/invoice/"
        "InvoiceServicesScript.groovy 的 migrateInvoiceElectronicCode()\n\n"
        "#### R-902 | 发票实体模型\n系统应登记发票实体模型。\n"
        "- 状态：生效\n"
        "- 关键定位：applications/datamodel/entitydef/accounting-entitymodel.xml 的 Invoice\n",
        encoding="utf-8")
    (_svc / "InvoiceServicesScript.groovy").write_text(
        "def migrateInvoiceElectronicCode() {\n    return true\n}\n", encoding="utf-8")
    (rootR / "applications" / "datamodel" / "entitydef" / "accounting-entitymodel.xml").write_text(
        '<entities>\n    <entity entity-name="Invoice" '
        'package-name="org.apache.ofbiz.accounting.invoice"/>\n</entities>\n', encoding="utf-8")
    (rootR / "MigrateInvoiceElectronicCodeTests.groovy").write_text(
        "class MigrateInvoiceElectronicCodeTests {\n"
        "    void testMigrateInvoiceElectronicCodeBackfillAndIdempotency() {\n"
        "    }\n}\n", encoding="utf-8")
    mR = gen(rootR)
    r901 = mR["requirements"]["R-901"]
    r902 = mR["requirements"]["R-902"]
    chk("S31 arm3 回放·groovy 符号抽取（关键定位 .groovy 路径＋ 的 片段）",
        {"file": "applications/accounting/src/main/groovy/org/apache/ofbiz/accounting/invoice/"
                 "InvoiceServicesScript.groovy",
         "symbol": "migrateInvoiceElectronicCode"} in r901["code"],
        f"实际={r901['code']}")
    chk("S32 arm3 回放·xml 实体名抽取（关键定位 .xml 路径）",
        {"file": "applications/datamodel/entitydef/accounting-entitymodel.xml",
         "symbol": "Invoice"} in r902["code"],
        f"实际={r902['code']}")
    chk("S33 arm3 回放·文件名 Tests 形态抽取（Java 系测试不在 tests/ 目录）",
        {"file": "MigrateInvoiceElectronicCodeTests.groovy",
         "symbol": "testMigrateInvoiceElectronicCodeBackfillAndIdempotency"} in r901["tests"],
        f"实际={r901['tests']}")
    chk("S35 arm3 真实两行回放：with_code>=2 ∧ with_tests>=1（半链修复）",
        mR["summary"]["with_code"] >= 2 and mR["summary"]["with_tests"] >= 1,
        f"摘要={mR['summary']}")

    # 防误伤反例：Contest/Latest 只含小写 test 子串，文件名形态不得命中（大小写敏感是判据一半）
    rootD = mk_tree(tmp_root)
    spD = rootD / "specs" / "booking" / "spec.md"
    spD.write_text(read_text(spD).replace(
        "- 验收：tests/test_cancel.py 的 test_cancel_a~b",
        "- 验收：Contest.py 的 test_con 与 Latest.vue 的 test_lat"), encoding="utf-8")
    mD = gen(rootD)
    chk("S34 防误伤反例：Contest/Latest（小写 test 子串）不命中测试定位 ⇒ tests 空",
        mD["requirements"]["R-2"]["tests"] == [],
        f"实际={mD['requirements']['R-2']['tests']}")

    # T01 活性对 .groovy 有牙：符号在盘零红；符号不在盘 ⇒ 红且点名条款
    rootT = mk_tree(tmp_root)
    (rootT / "specs" / "booking" / "spec.md").write_text(GOOD_SPEC + """
#### R-9 | groovy 活性
系统应迁移电子发票码。
- 状态：生效
- 关键定位：svc/InvoiceServicesScript.groovy 的 migrateInvoiceElectronicCode
""", encoding="utf-8")
    (rootT / "svc").mkdir()
    (rootT / "svc" / "InvoiceServicesScript.groovy").write_text(
        "def migrateInvoiceElectronicCode() {\n    return true\n}\n", encoding="utf-8")
    mT = gen(rootT)
    (rootT / MATRIX_REL).parent.mkdir(parents=True, exist_ok=True)
    (rootT / MATRIX_REL).write_text(json.dumps(mT, ensure_ascii=False), encoding="utf-8")
    green_T = [i for i in lint_matrix(rootT) if i[0] == "红"]
    (rootT / "svc" / "InvoiceServicesScript.groovy").write_text(
        "def renamed() {\n    return true\n}\n", encoding="utf-8")
    red_T = [i for i in lint_matrix(rootT) if i[0] == "红"]
    chk("S36 T01 对 .groovy 有牙：符号不在盘 ⇒ 红且点名条款（符号在盘零红）",
        not green_T and any("R-9" in i[2] for i in red_T),
        f"符号在盘红={green_T} 符号不在盘红={red_T}")

    # 变异臂：LOC_EXT/TEST_EXT 打哑 ⇒ 抽取面归零（单占行锚点被钉住）
    rc_m37, out_m37 = run_mutant("LOC_EXT = ", 'LOC_EXT = "(?!x)x"', ["gen", "--root", str(rootR)])
    chk("S37 变异臂：LOC_EXT 打哑 ⇒ gen 摘要有符号归零（code 抽取面被钉住）",
        rc_m37 == 0 and "有符号 0" in (out_m37 or ""),
        f"变异退码={rc_m37} 摘要行={[l for l in (out_m37 or '').splitlines() if '摘要' in l]}")
    rc_m38, out_m38 = run_mutant("TEST_EXT = ", 'TEST_EXT = "(?!x)x"', ["gen", "--root", str(rootR)])
    chk("S38 变异臂：TEST_EXT 打哑 ⇒ gen 摘要有测试归零（tests 抽取面被钉住）",
        rc_m38 == 0 and "有测试 0" in (out_m38 or ""),
        f"变异退码={rc_m38} 摘要行={[l for l in (out_m38 or '').splitlines() if '摘要' in l]}")

    # —— v1.4.0 S39~S41（K46 · 二轮批 F2 面）：TEST_ITEM 分支①扩嵌套多级子目录＋左边界防误伤。
    # 事故锚＝K37 salt 实锚（层1 自证逐字）：tests/pytests/unit/modules/win_lgpo/… 嵌套布局
    # 全不命中 ⇒ T04 热区误报×4；contest/data.py 子串陷阱（"contest/" 含 "test/"）现役误命中
    # 实锤（K46 探针读数）——扩嵌套同时必须钉左边界，否则陷阱变误报新源。
    rootN = mk_tree(tmp_root)
    spN = rootN / "specs" / "booking" / "spec.md"
    spN.write_text(read_text(spN).replace(
        "- 验收：tests/test_rules.py::test_window＋走查清单第 3、4 条",
        "- 验收：tests/pytests/unit/modules/win_lgpo/test__policy_info.py::test_policy_info"
        "＋tests/pytests/unit/modules/win_lgpo/test_admx_policies.py"
        "＋tests/pytests/unit/modules/win_lgpo/test_reg_pol.py＋走查清单第 3、4 条"), encoding="utf-8")
    for tp, fn in (("tests/pytests/unit/modules/win_lgpo/test__policy_info.py", "test_policy_info"),
                   ("tests/pytests/unit/modules/win_lgpo/test_admx_policies.py", "test_admx_policies"),
                   ("tests/pytests/unit/modules/win_lgpo/test_reg_pol.py", "test_reg_pol")):
        fN = rootN / tp
        fN.parent.mkdir(parents=True, exist_ok=True)
        fN.write_text(f"def {fn}():\n    pass\n", encoding="utf-8")
    mN = gen(rootN)
    files39 = {t["file"] for t in mN["requirements"]["R-1"]["tests"]}
    chk("S39 F2 回放：tests/pytests/unit/modules/win_lgpo/ 嵌套路径三行抽取（K37 salt 实锚形态）",
        files39 == {"tests/pytests/unit/modules/win_lgpo/test__policy_info.py",
                    "tests/pytests/unit/modules/win_lgpo/test_admx_policies.py",
                    "tests/pytests/unit/modules/win_lgpo/test_reg_pol.py"}
        and mN["summary"]["with_tests"] >= 1,
        f"实际={sorted(files39)} 摘要={mN['summary']}")

    rootX = mk_tree(tmp_root)
    spX = rootX / "specs" / "booking" / "spec.md"
    spX.write_text(read_text(spX).replace(
        "- 验收：tests/test_cancel.py 的 test_cancel_a~b",
        "- 验收：contest/data.py 的 parser 校验"), encoding="utf-8")
    mX = gen(rootX)
    chk("S40 防误伤反例：contest/（含 test/ 子串）目录不命中测试定位 ⇒ tests 空",
        mX["requirements"]["R-2"]["tests"] == [],
        f"实际={mX['requirements']['R-2']['tests']}")

    rc_m41, out_m41 = run_mutant("TEST_DIR_SEG = ", 'TEST_DIR_SEG = r"(?!x)x"',
                                 ["gen", "--root", str(rootN)])
    chk("S41 变异臂：TEST_DIR_SEG 打哑 ⇒ 嵌套回放有测试归零（嵌套分支识别面被钉住）",
        rc_m41 == 0 and "有测试 0" in (out_m41 or ""),
        f"变异退码={rc_m41} 摘要行={[l for l in (out_m41 or '').splitlines() if '摘要' in l]}")

    # —— 零写入证据：临时树之外不许动
    chk("S18 临时树落在 tmp-root 内", tmp_root.is_dir() and home not in tmp_root.parents, f"tmp_root={tmp_root}")

    shutil.rmtree(tmp_root, ignore_errors=True)
    total = len(results)
    npass = sum(1 for _, ok, _ in results if ok)
    print(f"[trace_matrix selftest v{VERSION}] 临时树={tmp_root}")
    for desc, ok, detail in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {desc}｜{detail}")
    print(f"断言 {total} 条：PASS={npass} FAIL={total - npass}")
    return 0 if npass == total else 1


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="追踪矩阵生成器（条款↔符号↔测试↔走查↔卡）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen", help="生成 trace/matrix.json（默认干跑）")
    g.add_argument("--root", required=True)
    g.add_argument("--apply", action="store_true", help="真写盘")
    g.set_defaults(func=cmd_gen)
    c = sub.add_parser("check", help="只读校验矩阵活性/时效/反标/测试债热区")
    c.add_argument("--root", required=True)
    c.add_argument("--strict", action="store_true", help="把警当红")
    c.add_argument("--heatmap", action="store_true", help="按模块聚合 T04 测试债热区输出（封顶 60 行）")
    c.set_defaults(func=cmd_check)
    s = sub.add_parser("selftest", help="红例自证（只写临时树）")
    s.add_argument("--tmp-root", default=None)
    s.set_defaults(func=cmd_selftest)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
