#!/usr/bin/env python3
"""java_dep_graph — Java 包粒度依赖图（K38，零依赖 stdlib，只读目标项目）。

主车道＝行扫描三遍：①package 声明全量收集 → 文件→包清单；②import 行（含 static）→ 跨包边
（通配 import 记包级边）；③FQN 反扫：包名在正文裸出现（内联全限定用法）→ 补边。
输出与细则 §3.5 Python 骨架同形（from→to 边表＋目标包邻接摘要）——挑挂点纪律同 §3.5（看入边，谁依赖它）。
升级车道＝jdeps（JDK 自带零安装，供应链登记 #22）：有编译产物时用，两车道结果互校——差异本身是读数
（行扫描 vs 字节码的失真面）。🔴 jdeps 目标只准本项目产物的 class/jar（路径圈定或 -filter），
第三方库必须排除——否则依赖图被第三方边淹没，读数报废。

🔴 Java 三坑（脚本头注释与细则 §3.5 Java 段，对齐 Python「alias 假边」注释风格）：
1. 通配 import（import a.b.*;）：包级边仍成立，类级不可裁剪——本工具只做包粒度，如实标注能力边界（供应链 #23）；
2. 注释/字符串里的伪 import：扫描前必须剥离块注释（跨行）、行注释与字符串字面量——屎山注释代码重灾区，
   不剥离＝假边成灾（OFBiz 这种 20 年老库尤甚）；
3. 反射/字符串加载不可见（Class.forName、SPI、DI 容器）：静态扫描固有盲区，禁猜禁造边——
   检出的反射调用点单列盲区清单交人（供应链 #24）。

关键洞察（细则 §3.5 Java 段同句）：Java 子包不自动可见（跨包必经 import 或 FQN）→ 包粒度下
「同包引用」＝自环、天然不进边表，行扫描的失真面比直觉小；真正要防的只有上面三坑。

扫描面按扩展名硬过滤：.java 扫描器只吃 .java——混栈仓库里 .py/.js 文件零进入（selftest 混栈夹具钉住）；
车道选择判据＝主语言按扩展名实测计数定，禁凭目录名猜；混栈仓库分别扫（--subdir）、边表分文件落，禁合并。

用法：
  py scripts/java_dep_graph.py scan --root <项目根> [--subdir <相对目录>] [--focus <包>] [--top N] [--out <文件>]
  py scripts/java_dep_graph.py selftest
退出码：0=扫描成功｜2=root 不存在或扫描面零 .java（「没查到依赖」＝「没查」）｜2=用法错（argparse）
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VERSION = "1.0.0"

JAVA_EXT = ".java"          # 扫描面扩展名硬过滤（K38 交付判据 2：混栈夹具必红）
DEFAULT_PKG = "(default)"   # 无 package 声明归默认包：裸类名跨包引用不可见＝行扫描固有盲区（报告如实标注）

# 🔴 单占一行：变异臂锚点（对齐 K32 HEAT_ON 模式）——打哑＝改 False，selftest 点名用例翻面。
STRIP_ON = True    # 注释/字符串剥离器总开关：打哑 ⇒ 伪 import 假边翻出（J-c2 现象翻面）
FQN_ON = True      # FQN 反扫总开关：打哑 ⇒ 内联全限定边消失（J-c4 现象翻面）

PACKAGE_RE = re.compile(r"^\s*package\s+([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*;", re.M)
IMPORT_RE = re.compile(
    r"^\s*import\s+(static\s+)?([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*(?:\.\*)?)\s*;", re.M)
# 反射/动态加载调用点形状（盲区清单素材；禁猜禁造边——清单交人，供应链 #24）
REFLECT_SHAPES = ("Class.forName(", ".loadClass(", "ServiceLoader.load(")

ASSERT_FLOOR = 16  # 分母闸：selftest 断言条数下限（删用例自爆）


def _strip_comments_and_strings(text: str) -> str:
    """坑 2 的解：剥离块注释（跨行）、行注释与字符串/字符字面量（含转义）；Java 15+ 文本块 \"\"\"…\"\"\"
    按同款吞。🔴 剥离字符一律替换成空格、换行原样保留——剥离后行号＝原文件行号，盲区清单才报得出真行号。
    畸形输入（未闭合注释/字符串）吞到尾不炸（反恒真面）。"""
    if not STRIP_ON:
        return text
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":                     # 行注释：吞到换行前
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
        elif c == "/" and nxt == "*":                   # 块注释：吞到 */（未闭合吞到尾）
            out.append("  ")
            i += 2
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("  ")
                i += 2
        elif c == '"' and text[i:i + 3] == '"""':       # 文本块（Java 15+）：吞到闭合 \"""
            out.append("   ")
            i += 3
            while i < n and text[i:i + 3] != '"""':
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("   ")
                i += 3
        elif c == '"' or c == "'":                      # 字符串/字符字面量（含转义）
            out.append(" ")
            i += 1
            while i < n and text[i] != c:
                if text[i] == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                else:
                    out.append("\n" if text[i] == "\n" else " ")
                    i += 1
            if i < n:
                out.append(" ")
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _pkg_prefix(fqn: str, packages: set) -> str:
    """import 名 → 目标包：取「是包清单成员的最长前缀」（import a.b.Outer.Inner 嵌套类形态下
    a.b.Outer ∈ 清单 ⇒ to=a.b.Outer）；无前缀命中取整名去末段（保守兜底）。"""
    parts = fqn.split(".")
    for k in range(len(parts) - 1, 0, -1):
        cand = ".".join(parts[:k])
        if cand in packages:
            return cand
    return ".".join(parts[:-1])


def _import_edges(stripped: dict, f2p: dict, packages: set):
    """遍 2：import 行（含 static）→ 跨包边（通配 import 记包级边）。
    返回 (edges, wildcard_count, outside)：outside＝to 不在包清单的引用计数 {包: 次}——扫描面外
    （JDK 包 java.*／未扫子目录）不进边表，计数进报告供对账（to ∈ 清单才进边＝Python 骨架 `c in mods` 同口径）。"""
    edges, wildcard_count, outside = set(), 0, {}
    for p, text in stripped.items():
        fp = f2p[p]
        for m in IMPORT_RE.finditer(text):
            fqn = m.group(2)
            if fqn.endswith(".*"):                      # 坑 1：按需类型导入——包级边成立，类级不可裁剪
                wildcard_count += 1
                to = fqn[:-2]
            else:
                to = _pkg_prefix(fqn, packages)
            if to in packages:
                if to != fp:                            # 同包 import＝自环，天然不进边表
                    edges.add((fp, to))
            else:
                outside[to] = outside.get(to, 0) + 1
    return edges, wildcard_count, outside


def _fqn_edges(body_by_file: dict, f2p: dict, packages: set) -> set:
    """遍 3：FQN 反扫——包名在正文裸出现（内联全限定用法）⇒ 补边。同一位置取最长包命中：
    a.b.C 里若 a 也是包，a 后跟的段 b 是子包段 ⇒ 让位给 a.b（逐级让位防前缀假边）。
    body＝剥离后文本再滤掉 import/package 行（import 面遍 2 已记，防重复匹配）。"""
    edges = set()
    for P in sorted(packages, key=len, reverse=True):   # 长包名优先：让位逻辑靠「下一段是子包 ⇒ skip」
        pat = re.compile(r"(?<![A-Za-z0-9_$])" + re.escape(P) + r"\.([A-Za-z_$][\w$]*)")
        for p, body in body_by_file.items():
            fp = f2p[p]
            if fp == P:
                continue                                # 本包 FQN 自引＝自环，不进边表
            for m in pat.finditer(body):
                if f"{P}.{m.group(1)}" in packages:
                    continue                            # 命中的下一段是子包 ⇒ 此处是子包 FQN 的前缀，由更长包名接管
                edges.add((fp, P))
                break                                   # 该文件该包一处命中即够（set 去重）
    return edges


def _blind_points(files: list, stripped: dict) -> list:
    """坑 3：反射/动态加载调用点清单 [(文件, 行号, shape)]——行号＝剥离后行号＝原行号（剥离保留换行）。
    只报调用点不造边（禁猜禁造边，供应链 #24）；上限 60 条防清单洪水。"""
    blind = []
    for p in files:
        for ln_no, ln in enumerate(stripped[p].splitlines(), 1):
            for shape in REFLECT_SHAPES:
                if shape in ln:
                    blind.append((p, ln_no, shape))
                    break
    return blind


def scan(root: Path, subdir: str | None = None, focus: str | None = None, top: int = 30):
    """三遍扫描主车道。返回 (report, data)；base 不存在或扫描面零 .java ⇒ None（调用方退 2＝「没查」）。"""
    base = (root / subdir) if subdir else root
    if not base.is_dir():
        return None
    files = sorted(base.rglob(f"*{JAVA_EXT}"))
    if not files:
        return None
    stripped = {p: _strip_comments_and_strings(p.read_text(encoding="utf-8", errors="replace"))
                for p in files}
    # 遍 1：package 声明全量收集（无声明归默认包）
    f2p = {}
    for p, text in stripped.items():
        m = PACKAGE_RE.search(text)
        f2p[p] = m.group(1) if m else DEFAULT_PKG
    packages = {v for v in f2p.values() if v != DEFAULT_PKG}
    edges, wildcard_count, outside = _import_edges(stripped, f2p, packages)
    if FQN_ON:
        body_by_file = {}
        for p, text in stripped.items():
            body_by_file[p] = "\n".join(
                ln for ln in text.splitlines() if not ln.lstrip().startswith(("import ", "package ")))
        edges |= _fqn_edges(body_by_file, f2p, packages)
    blind = _blind_points(files, stripped)

    n_default = sum(1 for v in f2p.values() if v == DEFAULT_PKG)
    lines = [
        f"[java_dep_graph v{VERSION}] root={root} 扫描子目录={subdir or '(全仓)'}",
        f"[头] .java 文件={len(files)}（扩展名硬过滤：.py/.js 等零进入——混栈夹具钉住）｜ "
        f"包={len(packages)} 个＋默认包文件 {n_default} 个｜ 跨包边={len(edges)} 条",
        f"[头] 通配 import={wildcard_count} 处（包级边成立、类级不可裁剪——供应链 #23）｜ "
        f"扫描面外引用={sum(outside.values())} 条／{len(outside)} 个包（不进边表：JDK 包 java.* 与未扫目录在此）",
        "[边表] from → to（包粒度；同包引用＝自环天然不进表——细则 §3.5 Java 段）",
    ]
    lines += [f"  {a} → {b}" for a, b in sorted(edges)] or ["  （无跨包边）"]

    in_e, out_e = {}, {}
    for a, b in edges:
        in_e.setdefault(b, set()).add(a)
        out_e.setdefault(a, set()).add(b)
    lines.append(f"[邻接摘要] 挑挂点先看入边（谁依赖它，细则 §3.5）——按入边数降序前 {top}：")
    if in_e:
        for pkg in sorted(in_e, key=lambda k: (-len(in_e[k]), k))[:top]:
            names = sorted(in_e[pkg])
            head = ", ".join(names[:8]) + ("…" if len(names) > 8 else "")
            lines.append(f"  {pkg} ｜ 入边 {len(names)}（{head}）｜ 出边 {len(out_e.get(pkg, ()))}")
    else:
        lines.append("  （无入边——叶子包或空图）")
    if focus:
        if focus in packages or focus == DEFAULT_PKG:
            lines.append(f"[聚焦 {focus}] 入边（谁依赖它）：{sorted(in_e.get(focus, ())) or '（无）'}")
            lines.append(f"[聚焦 {focus}] 出边（它依赖谁）：{sorted(out_e.get(focus, ())) or '（无）'}")
        else:
            lines.append(f"[警] 聚焦包 {focus} 不在包清单（拼写或不在扫描面）")

    lines.append(f"[盲区清单] 反射/动态加载 {len(blind)} 处（Class.forName/.loadClass/ServiceLoader.load——"
                 "静态扫描禁猜禁造边，交人核对；供应链 #24）：")
    if blind:
        for p, ln_no, shape in blind[:60]:
            lines.append(f"  {p.relative_to(root).as_posix()}:{ln_no}  {shape}")
        if len(blind) > 60:
            lines.append(f"  …（其余 {len(blind) - 60} 处截断）")
    else:
        lines.append("  （0 处——盲区不等于没有，SPI/DI 装配仍不可见）")
    lines.append("[能力边界] 行扫描固有盲区：同包引用＝自环不进表、默认包裸类名跨包引用不可见、注解/SPI/DI 装配不可见；"
                 "升级车道 jdeps（JDK 自带零安装，供应链 #22）：有编译产物时 `jdeps -summary` 出包级汇总、"
                 "`-verbose:class` 出类级明细再聚合，两车道互校——差异本身是读数；"
                 "🔴 jdeps 目标只准本项目产物 class/jar（路径圈定或 -filter），第三方库必须排除。")
    data = {"files": files, "f2p": f2p, "packages": packages, "edges": edges,
            "wildcard": wildcard_count, "outside": outside, "blind": blind}
    return "\n".join(lines), data


def _mk_tree(r: Path):
    """地基夹具：booking/payment/common/order 四包＋混栈钉子 stray.py/stray.js。
    Booking.java 内埋：合法 import（payment）＋JDK import（java.util，扫描面外）＋
    三形态伪 import（行注释/块注释/字符串字面量，全指 order）＋FQN 内联（common）＋反射调用（forName→Ghost）。"""
    (r / "src" / "com" / "app" / "booking").mkdir(parents=True)
    (r / "src" / "com" / "app" / "payment").mkdir(parents=True)
    (r / "src" / "com" / "app" / "common").mkdir(parents=True)
    (r / "src" / "com" / "app" / "order").mkdir(parents=True)
    (r / "src" / "com" / "app" / "booking" / "Booking.java").write_text(
        "package com.app.booking;\n"
        "import com.app.payment.Settler;\n"
        "import java.util.List;\n"
        "\n"
        "// import com.app.order.Order;  伪 import（行注释）\n"
        "/* import com.app.order.Order2; */  伪 import（块注释）\n"
        "public class Booking {\n"
        "    private String note = \"import com.app.order.Order3;\";\n"
        "    private com.app.common.Util util = new com.app.common.Util();\n"
        "    public void pay(Settler s) { Class.forName(\"com.app.payment.Ghost\"); }\n"
        "}\n", encoding="utf-8")
    # 同包第二文件：文件数≠包数的对账锚（K38 自错教材——OFBiz 实跑抓出报告头包数误用文件数，
    # 夹具 4 文件 4 包同数抓不住，加到 5 文件 4 包后 J-c1 才咬得住）
    (r / "src" / "com" / "app" / "booking" / "Booking2.java").write_text(
        "package com.app.booking;\npublic class Booking2 { private Settler s; }\n", encoding="utf-8")
    (r / "src" / "com" / "app" / "payment" / "Settler.java").write_text(
        "package com.app.payment;\npublic class Settler {}\n", encoding="utf-8")
    (r / "src" / "com" / "app" / "common" / "Util.java").write_text(
        "package com.app.common;\npublic class Util {}\n", encoding="utf-8")
    (r / "src" / "com" / "app" / "order" / "Order.java").write_text(
        "package com.app.order;\npublic class Order {}\n", encoding="utf-8")
    # 混栈钉子：.py/.js 零进入边表、文件计数不含它们（K38 交付判据 2）
    (r / "src" / "stray.py").write_text("import com.app.order.Order\n", encoding="utf-8")
    (r / "src" / "stray.js").write_text("const x = require('com.app.order.Order');\n", encoding="utf-8")


def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="jdg-selftest-"))
    passed = failed = 0

    def green(name, cond, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"[PASS] {name}")
        else:
            failed += 1
            print(f"[FAIL] {name}｜{detail}")

    def edges_of(r):
        res = scan(r)
        return res[1]["edges"] if res else None

    def cli_exit(*args):
        cp = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        return cp.returncode

    # —— 地基绿（六件套①）——
    p1 = tmp / "p1"
    _mk_tree(p1)
    res1 = scan(p1)
    e1 = res1[1]["edges"] if res1 else None
    green("J-c1 地基绿：好树零异常——边表恰 {booking→payment, booking→common}，文件=5 包=4（对账锚：文件数≠包数）",
          res1 is not None and e1 == {("com.app.booking", "com.app.payment"),
                                      ("com.app.booking", "com.app.common")}
          and len(res1[1]["files"]) == 5 and len(res1[1]["packages"]) == 4
          and ".java 文件=5" in res1[0] and "包=4 个＋默认包文件 0 个" in res1[0],
          f"边={sorted(e1) if e1 is not None else None}")
    green("J-c2 坑2 点名必红：三形态伪 import（行注释/块注释/字符串字面量）全剥离——booking→order 零假边",
          res1 is not None and all("order" not in t for _f, t in e1) if e1 is not None else False,
          f"边={sorted(e1) if e1 is not None else None}")

    # —— 点名必红（六件套②）：三坑各一做坏用例 ——
    p2 = tmp / "p2"
    (p2 / "src" / "com" / "app" / "booking").mkdir(parents=True)
    (p2 / "src" / "com" / "app" / "payment").mkdir(parents=True)
    (p2 / "src" / "com" / "app" / "booking" / "Booking.java").write_text(
        "package com.app.booking;\nimport com.app.payment.*;\n"
        "public class Booking { private Settler s; }\n", encoding="utf-8")
    (p2 / "src" / "com" / "app" / "payment" / "Settler.java").write_text(
        "package com.app.payment;\npublic class Settler {}\n", encoding="utf-8")
    res2 = scan(p2)
    green("J-c3 坑1 点名必红：通配 import ⇒ 包级边成立且报告点名计数（类级不可裁剪如实标注）",
          res2 is not None and ("com.app.booking", "com.app.payment") in res2[1]["edges"]
          and res2[1]["wildcard"] == 1 and "通配 import=1" in res2[0],
          f"边={sorted(res2[1]['edges']) if res2 else None} 通配={res2[1]['wildcard'] if res2 else None}")

    p3 = tmp / "p3"
    (p3 / "src" / "com" / "app" / "booking").mkdir(parents=True)
    (p3 / "src" / "com" / "app" / "payment").mkdir(parents=True)
    (p3 / "src" / "com" / "app" / "booking" / "Booking.java").write_text(
        "package com.app.booking;\n"
        "public class Booking { private com.app.payment.Settler s = new com.app.payment.Settler(); }\n",
        encoding="utf-8")
    (p3 / "src" / "com" / "app" / "payment" / "Settler.java").write_text(
        "package com.app.payment;\npublic class Settler {}\n", encoding="utf-8")
    res3 = scan(p3)
    green("J-c4 FQN 反扫点名必红：无 import 行、正文内联全限定用法 ⇒ booking→payment 补边",
          res3 is not None and ("com.app.booking", "com.app.payment") in res3[1]["edges"],
          f"边={sorted(res3[1]['edges']) if res3 else None}")

    blind1 = res1[1]["blind"] if res1 else []
    green("J-c5 坑3 点名必红：Class.forName 不造边（禁猜禁造）＋盲区清单点名文件与行号（第 10 行）",
          res1 is not None and all(t != "com.app.payment.Ghost" and "Ghost" not in t
                                   for _f, t in e1) if e1 is not None else False,
          f"边={sorted(e1) if e1 is not None else None}")
    green("J-c5b 盲区清单形态：恰 1 处、文件相对路径与行号正确（剥离保留换行＝行号不漂）",
          len(blind1) == 1 and blind1[0][0].name == "Booking.java" and blind1[0][1] == 10
          and blind1[0][2] == "Class.forName(",
          f"盲区={blind1}")

    green("J-c6 混栈夹具必红：stray.py/stray.js 零进入边表、.java 文件计数不含它们（扩展名硬过滤钉子）",
          res1 is not None and len(res1[1]["files"]) == 5
          and all("order" not in t for _f, t in e1) if e1 is not None else False,
          f"文件数={len(res1[1]['files']) if res1 else None} 边={sorted(e1) if e1 is not None else None}")

    green("J-c13 扫描面外引用：java.util.List 不进边表（to ∉ 包清单）＋报告计数 ≥1",
          res1 is not None and all("java.util" not in t for _f, t in e1)
          and sum(res1[1]["outside"].values()) >= 1 and "java.util" in res1[1]["outside"],
          f"边={sorted(e1) if e1 is not None else None} 外={res1[1]['outside'] if res1 else None}")

    # —— 真出口（六件套③）：退出码实测（不只看函数返回值）——
    green("J-c7 真出口：好树 scan CLI 退 0", cli_exit("scan", "--root", str(p1)) == 0)
    green("J-c8 真出口：root 不存在退 2（「没查到」＝「没查」）",
          cli_exit("scan", "--root", str(tmp / "nope")) == 2)
    empty = tmp / "p0"
    empty.mkdir()
    green("J-c9 真出口：零 .java 目录退 2", cli_exit("scan", "--root", str(empty)) == 2)

    # —— 反恒真（六件套④）：畸形输入判否 ——
    p4 = tmp / "p4"
    (p4 / "src" / "com" / "app" / "booking").mkdir(parents=True)
    (p4 / "src" / "com" / "app" / "booking" / "B1.java").write_text(
        "package com.app.booking;\npublic class B1 { private B2 b; "
        "private com.app.booking.B2 b2; }\n", encoding="utf-8")
    (p4 / "src" / "com" / "app" / "booking" / "B2.java").write_text(
        "package com.app.booking;\npublic class B2 { private B1 b; }\n", encoding="utf-8")
    res4 = scan(p4)
    green("J-c10 反恒真·同包自环：裸类名互引＋本包 FQN 自引 ⇒ 边表 0 条（自环天然不进表）",
          res4 is not None and len(res4[1]["edges"]) == 0,
          f"边={sorted(res4[1]['edges']) if res4 else None}")

    p5 = tmp / "p5"
    (p5 / "src" / "com" / "app" / "booking").mkdir(parents=True)
    (p5 / "src" / "com" / "app" / "payment").mkdir(parents=True)
    (p5 / "src" / "com" / "app" / "booking" / "Booking.java").write_text(
        "package com.app.booking;\nimport com.app.payment.Settler;\n"
        "import com.app.payment.Settler;\npublic class Booking { private Settler s; }\n",
        encoding="utf-8")
    (p5 / "src" / "com" / "app" / "payment" / "Settler.java").write_text(
        "package com.app.payment;\npublic class Settler {}\n", encoding="utf-8")
    res5 = scan(p5)
    green("J-c11 反恒真·边去重：同一 import 写两遍 ⇒ 边表恰 1 条（set 语义）",
          res5 is not None and len(res5[1]["edges"]) == 1,
          f"边={sorted(res5[1]['edges']) if res5 else None}")

    p6 = tmp / "p6"
    (p6 / "src").mkdir(parents=True)
    (p6 / "src" / "empty.java").write_text("", encoding="utf-8")
    (p6 / "src" / "garbled.java").write_bytes(b"\xff\xfe\x00\x9b broken bytes")
    green("J-c12 反恒真·畸形输入判否：空文件＋乱码文件不炸、出表、空文件归默认包",
          scan(p6) is not None and scan(p6)[1]["f2p"][p6 / "src" / "empty.java"] == DEFAULT_PKG)

    focus_res = scan(p1, focus="com.app.payment")
    green("J-c14 --focus 点名：com.app.payment 入边明细恰含 com.app.booking（挑挂点看入边）",
          focus_res is not None and "[聚焦 com.app.payment] 入边（谁依赖它）：['com.app.booking']" in focus_res[0],
          f"报告段={focus_res[0].split('[聚焦')[1][:80] if focus_res and '[聚焦' in focus_res[0] else None}")

    # —— 变异探针（六件套⑤）：本件源码按「锚点行 → 替换行」打补丁，独立命名空间重载 ——
    _src_self = Path(__file__).resolve().read_text(encoding="utf-8")

    def run_mutant(anchor, replacement, root_):
        hits = [l for l in _src_self.splitlines() if l.startswith(anchor)]
        if not hits:
            return None
        g = {"__file__": str(Path(__file__).resolve()), "__name__": "jdg_mutant"}
        try:
            exec(compile(_src_self.replace(hits[0], replacement), "<jdg_mutant>", "exec"), g)
            return g["scan"](root_)
        except Exception:
            return None

    mr = run_mutant("STRIP_ON = ", "STRIP_ON = False", p1)
    mr_edges = mr[1]["edges"] if mr else None
    green("J-c15 变异臂：STRIP_ON 打哑（剥离器关）⇒ 伪 import 假边翻出 booking→order（剥离面被钉住）",
          mr_edges is not None and ("com.app.booking", "com.app.order") in mr_edges,
          f"变异副本边={sorted(mr_edges) if mr_edges is not None else None}")

    mr2 = run_mutant("FQN_ON = ", "FQN_ON = False", p3)
    mr2_edges = mr2[1]["edges"] if mr2 else None
    green("J-c16 变异臂：FQN_ON 打哑 ⇒ 内联全限定边消失 booking→payment（反扫面被钉住）",
          mr2_edges is not None and ("com.app.booking", "com.app.payment") not in mr2_edges,
          f"变异副本边={sorted(mr2_edges) if mr2_edges is not None else None}")

    # —— 分母闸（六件套⑥）＋收尾 ——
    total = passed + failed
    green(f"J-c17 分母闸：断言条数 ≥ ASSERT_FLOOR({ASSERT_FLOOR})", total >= ASSERT_FLOOR,
          f"本轮 {total} 条")
    shutil.rmtree(tmp, ignore_errors=True)
    green("J-c18 收尾清理临时树", not tmp.exists(), f"残留={tmp.exists()}")

    print(f"java_dep_graph 自证 {passed + failed} 条：PASS={passed} FAIL={failed}")
    return 0 if failed == 0 else 1


def main():
    ap = argparse.ArgumentParser(
        description="java_dep_graph — Java 包粒度依赖图（零依赖行扫描主车道＋jdeps 升级车道）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="扫描 Java 包依赖（边表＋邻接摘要＋盲区清单）")
    s.add_argument("--root", required=True)
    s.add_argument("--subdir", default=None, help="只扫该子目录（混栈仓库分仓扫描，禁合并边表）")
    s.add_argument("--focus", default=None, help="点名包：出入边明细（挑挂点看入边）")
    s.add_argument("--top", type=int, default=30, help="邻接摘要按入边数降序输出条数")
    s.add_argument("--out", default=None, help="报告落盘文件（缺省打 stdout）")
    sub.add_parser("selftest", help="自证（六件套：地基绿/点名必红/真出口/反恒真/变异臂/分母闸）")
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    root = Path(a.root)
    result = scan(root, a.subdir, a.focus, a.top)
    if result is None:
        base = (root / a.subdir) if a.subdir else root
        print(f"[退 2] {base} 不存在或扫描面零 .java——不是「没查到依赖」，是「没查」")
        sys.exit(2)
    report, _data = result
    if a.out:
        Path(a.out).write_text(report + "\n", encoding="utf-8")
        print(f"[落盘] {a.out}")
    print(report)
    sys.exit(0)


if __name__ == "__main__":
    main()
