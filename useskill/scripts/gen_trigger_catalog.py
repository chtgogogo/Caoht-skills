# -*- coding: utf-8 -*-
"""触发评测目录生成器：把「模型在第一层真正看见的东西」机械汇成一份 catalog。

三源与优先级（重名时前者胜，冲突行会打印）：
  1) 本地库已挂载件  --lib <库根> --mount <宿主技能目录>：只取挂载目录里真实存在的条目，
     沿符号链接/junction 解析回本体读 frontmatter，未挂载的库内件不进目录。
  2) 插件市场件        --plugins <cache/qoder-marketplace> --settings <settings.json>：
     只取 enabledPlugins=true 的插件，每个插件取最新版本目录，注入名 = <Plugin>:<技能目录名>。
  3) 宿主内置件        --builtin <内置技能清单>：人工转录件，原样透传（provenance 已在文件头声明）。

判据：目录只含 name + description 两个字段——多给一个字段，测的就不是 description 独扛触发的能力了。
输出 UTF-8 无 BOM、按注入名排序、逐次可复跑。
"""
import argparse
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

FM_KEY = re.compile(r"^(name|description)\s*:\s*(.*)$")


def strip_quotes(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def read_frontmatter(path):
    """返回 (name, description)。只认单行标量；块标量/续行一律报警并截断到首行。"""
    try:
        text = io.open(path, encoding="utf-8", errors="ignore").read()
    except OSError as e:
        return None, None, "读不到：%s" % e
    if not text.startswith("---"):
        return None, None, "无 frontmatter"
    m = re.search(r"\n---\s*\n", text[3:])
    if not m:
        return None, None, "frontmatter 未闭合"
    fm = text[3:3 + m.end()]
    got, warn = {}, []
    lines = fm.split("\n")
    i = 0
    while i < len(lines):
        km = FM_KEY.match(lines[i])
        if km:
            key, val = km.group(1), km.group(2)
            if val.strip() in ("|", ">", "|-", ">-", ">+"):
                warn.append("%s 用了块标量，本脚本只取标记后首个非空行" % key)
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                val = lines[j].strip() if j < len(lines) else ""
                i = j
            elif val.strip() == "":
                j = i + 1
                cont = []
                while j < len(lines) and re.match(r"^\s+\S", lines[j]):
                    cont.append(lines[j].strip())
                    j += 1
                if cont:
                    warn.append("%s 是折行标量，已按空格拼接 %d 行" % (key, len(cont)))
                    val = " ".join(cont)
                    i = j - 1
            got[key] = strip_quotes(val)
        i += 1
    if "name" not in got or "description" not in got:
        return got.get("name"), got.get("description"), "缺字段：%s" % (
            [k for k in ("name", "description") if k not in got])
    return got["name"], got["description"], None


def newest_version(plugin_dir):
    subs = [d for d in os.listdir(plugin_dir) if os.path.isdir(os.path.join(plugin_dir, d))]
    if not subs:
        return None
    return sorted(subs)[-1]


def from_mount(lib_root, mount_dir, entries, conflicts, src):
    if not os.path.isdir(mount_dir):
        print("⚠️  挂载目录不在场，跳过本地库层：%s" % mount_dir)
        return
    for name in sorted(os.listdir(mount_dir)):
        p = os.path.join(mount_dir, name)
        if not os.path.isdir(p):
            continue
        skill_md = os.path.join(p, "SKILL.md")
        if not os.path.isfile(skill_md):
            print("⚠️  挂载项无 SKILL.md，跳过：%s" % name)
            continue
        nm, desc, err = read_frontmatter(skill_md)
        if err:
            print("🔴 %s：%s（%s）" % (name, err, skill_md))
            continue
        key = nm
        real = os.path.realpath(p)
        if lib_root and os.path.normcase(os.path.realpath(lib_root)) in os.path.normcase(real):
            origin = "本地库"
        else:
            origin = "挂载"
        add(entries, conflicts, key, desc, "%s/%s" % (src, name), origin)


def from_plugins(plugins_root, settings_path, entries, conflicts, src):
    enabled = {}
    if os.path.isfile(settings_path):
        try:
            enabled = json.load(io.open(settings_path, encoding="utf-8")).get("enabledPlugins", {})
        except (OSError, ValueError) as e:
            print("🔴 读不到 settings.json 的 enabledPlugins：%s（插件层整个跳过）" % e)
            return
    else:
        print("🔴 settings.json 不在场：%s（插件层整个跳过）" % settings_path)
        return
    if not os.path.isdir(plugins_root):
        print("⚠️  插件缓存目录不在场，跳过：%s" % plugins_root)
        return
    for plugin in sorted(os.listdir(plugins_root)):
        pdir = os.path.join(plugins_root, plugin)
        if not os.path.isdir(pdir):
            continue
        flag = plugin + "@qoder-marketplace"
        if not enabled.get(flag, False):
            continue
        ver = newest_version(pdir)
        if not ver:
            continue
        skills = os.path.join(pdir, ver, "skills")
        if not os.path.isdir(skills):
            print("⚠️  已启用插件无 skills 目录：%s %s" % (plugin, ver))
            continue
        for sd in sorted(os.listdir(skills)):
            skill_md = os.path.join(skills, sd, "SKILL.md")
            if not os.path.isfile(skill_md):
                continue
            nm, desc, err = read_frontmatter(skill_md)
            if err:
                print("🔴 %s/%s：%s" % (plugin, sd, err))
                continue
            add(entries, conflicts, "%s:%s" % (plugin, sd), desc,
                "%s/%s/%s/skills/%s" % (src, plugin, ver, sd), "插件")


def from_builtin(path, entries, conflicts, src):
    if not os.path.isfile(path):
        print("🔴 内置件转录件不在场：%s（宿主内置层缺席＝目录不完整，别拿这份跑）" % path)
        return 0
    n = cur = None
    for line in io.open(path, encoding="utf-8"):
        if line.startswith("### "):
            cur = line[4:].strip()
            n = d = None
        elif cur and line.startswith("name: "):
            n = line[6:].strip()
        elif cur and line.startswith("description: "):
            d = strip_quotes(line[13:].strip())
            if n and d:
                add(entries, conflicts, n, d, src + "#" + cur, "内置(转录)")
            cur = None
    return sum(1 for k in entries if entries[k][2] == "内置(转录)")


def add(entries, conflicts, key, desc, where, origin):
    if key in entries:
        conflicts.append((key, entries[key][1], where))
        return
    entries[key] = (key, desc, origin, where)


def main():
    ap = argparse.ArgumentParser()
    packaged_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    ap.add_argument("--lib", default=packaged_root, help="技能库根。默认取本包的父目录")
    ap.add_argument("--mount", help="要评估的挂载根。省略时使用 --lib，仅代表包清单")
    ap.add_argument("--plugins", help="可选的插件目录，和 --settings 一起使用")
    ap.add_argument("--settings", help="插件启用清单")
    ap.add_argument("--builtin", help="可选的宿主内置技能目录文本")
    ap.add_argument("--out", required=True)
    ap.add_argument("--corpus", help="给了就把语料期望名与目录对账，缺件当场报红")
    args = ap.parse_args()

    entries, conflicts = {}, []
    from_mount(args.lib, args.mount or args.lib, entries, conflicts, "mount")
    if bool(args.plugins) != bool(args.settings):
        ap.error("--plugins 与 --settings 需同时给出")
    if args.plugins:
        from_plugins(args.plugins, args.settings, entries, conflicts, "plugin")
    builtin_n = from_builtin(args.builtin, entries, conflicts, "builtin") if args.builtin else 0
    if not entries:
        ap.error("没有可用条目，未写入空目录")

    missing_desc = [k for k in entries if not (entries[k][1] or "").strip()]
    if missing_desc:
        print("🔴 以下条目没有 description，目录不可用于触发评测：%s" % sorted(missing_desc))
        sys.exit(1)
    for key in sorted(entries):
        d = entries[key][1]
        if len(d) < 20:
            print("⚠️  %s description 仅 %d 字（<20，宿主可能不注入）" % (key, len(d)))

    keys = sorted(entries)
    total_bytes = sum(len(("%s %s" % (k, entries[k][1])).encode("utf-8")) for k in keys)
    with io.open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# 触发评测目录（注入面 L0：仅 name + description）\n")
        f.write("# 生成：scripts/gen_trigger_catalog.py  条目 %d 件  正文 %d 字节\n" % (
            len(keys), total_bytes))
        f.write("# 分层：本地库/挂载 %d ｜ 插件 %d ｜ 内置(人工转录) %d\n" % (
            sum(1 for k in keys if entries[k][2] in ("本地库", "挂载")),
            sum(1 for k in keys if entries[k][2] == "插件"), builtin_n))
        f.write("# 🔴 未显式指定挂载根时仅为技能库清单。内置层若有，来自用户提供的文本。\n")
        if conflicts:
            f.write("# 重名冲突（保留先入者）：%s\n" % "; ".join(
                "%s 弃 %s" % (c[0], c[2]) for c in conflicts))
        f.write("\n")
        for k in keys:
            f.write("### %s\nname: %s\ndescription: %s\n\n" % (k, k, entries[k][1]))

    print("目录已写：%s（%d 件，%d 字节）" % (args.out, len(keys), total_bytes))
    if conflicts:
        print("⚠️  重名冲突 %d 处：%s" % (len(conflicts), [c[0] for c in conflicts]))

    if args.corpus and os.path.isfile(args.corpus):
        corpus = json.load(io.open(args.corpus, encoding="utf-8"))
        norm = set(keys) | set(k.split(":")[-1] for k in keys)
        absent = sorted({exp for c in corpus["cases"] for exp in
                         (c["exp_pre"], c["exp_post"]) if exp not in ("NONE",)}
                        - norm - {"useskill", "skill-market-fetch"})
        print("== 语料期望名对账 ==")
        if absent:
            print("⚠️  以下期望件不在当期目录（评判时不可能被选中；计分器按 README §五 处理）：%s"
                  % absent)
        else:
            print("✅ 语料期望件全在目录内")


if __name__ == "__main__":
    main()
