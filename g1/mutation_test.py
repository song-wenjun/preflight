#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""G1 变异测试（7 例）

在副本上做：复制 breath 的网表/DRC/attrs → 注入 → 跑 gate.py → 复原（副本丢弃）。
不碰 D:\preflight-samples。

每例记录：
  hit       = 期望规则确实红了
  clean_hit = 只有期望那条红，没有连带误报
"""

import json
import os
import re
import shutil
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE = os.path.join(BASE, "g1", "gate.py")
SPEC = os.path.join(BASE, "spec", "breath.yaml")
ATTRS = os.path.join(BASE, "data", "attrs.csv")
PINMAP = os.path.join(BASE, "data", "pinmap.csv")
NET = os.path.join(BASE, "samples", "lceda-555-breath", "work", "555breath.net")
DRC = os.path.join(BASE, "samples", "lceda-555-breath", "work", "drc-sch-raw.json")

WORK = os.environ.get("PF_MUTATION_WORK") or os.path.join(BASE, "out", "_mut")
OUTDIR = os.environ.get("PF_MUTATION_OUT") or os.path.join(BASE, "out", "mutation")



def rmtree_force(path):
    """只读属性会让 rmtree 静默失败，先摘属性再删。"""
    if not os.path.exists(path):
        return
    for root, _dirs, files in os.walk(path):
        for n in files:
            try:
                os.chmod(os.path.join(root, n), 0o666)
            except OSError:
                pass
    shutil.rmtree(path, ignore_errors=True)

def drop_component(text, ref):
    """删掉器件块 + 所有网表成员行 + 网络里它的引脚"""
    text = re.sub(
        r"DESIGNATOR\r?\n%s\r?\nFOOTPRINT\r?\n\S+\r?\nPARTTYPE\r?\n\S+\r?\n" % re.escape(ref),
        "", text)
    lines, out = text.splitlines(True), []
    for ln in lines:
        if ln.lstrip().startswith("%s-" % ref):
            continue
        out.append(ln)
    return "".join(out)


def drop_pin(text, ref, pin):
    """只删某网络里的一行成员"""
    out = []
    for ln in text.splitlines(True):
        if ln.lstrip().startswith("%s-%s " % (ref, pin)):
            continue
        out.append(ln)
    return "".join(out)


def add_drc_floating(drc_path, ref, pin):
    with open(drc_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    node = None
    for item in data:
        if isinstance(item, dict) and item.get("rule") == "CHECKFLOATPIN":
            node = item
            break
    entry = {"primitiveId": "%s-%s" % (ref, pin), "sheet": "mutated",
             "designator": ref, "name": str(pin)}
    if node is None:
        data.append({"type": "warn", "rule": "CHECKFLOATPIN", "primitives": [entry]})
    else:
        node.setdefault("primitives", []).append(entry)
    with open(drc_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


CASES = [
    {"case": "01-del-D4", "expected": "R6",
     "injection": "删除 D4 及其全部引脚（网表）", "kind": "comp", "ref": "D4"},
    {"case": "02-del-C3-C4", "expected": "R5",
     "injection": "删除 C3、C4（VBUS 去耦）", "kind": "comp", "ref": ["C3", "C4"]},
    {"case": "03-del-C1", "expected": "R3",
     "injection": "删除 C1（555 时基电容）", "kind": "comp", "ref": "C1"},
    {"case": "04-del-R9", "expected": "R1",
     "injection": "删除 R9（CC2 下拉）", "kind": "comp", "ref": "R9"},
    {"case": "05-del-U2-4", "expected": "R2",
     "injection": "VBUS 网络里删 U2-4（VCC），并在 DRC 里标其悬空",
     "kind": "pin", "ref": "U2", "pin": "4", "drc": True},
    {"case": "06-attrs-C23186-10k", "expected": "R1",
     "injection": "attrs.csv 里把 C23186（5.1k）改成 10000Ω", "kind": "attrs"},
    {"case": "08-identity", "expected": None,
     "injection": "原样复制 breath，不做任何改动（恒等测试）", "kind": "none"},
    {"case": "07-del-BAT_P-pin", "expected": "R2",
     "injection": "BAT_P 网络里删 U1-8（VDD），并在 DRC 里标其悬空",
     "kind": "pin", "ref": "U1", "pin": "8", "drc": True},
]


def run_gate(netlist, drc, attrs, prefix):
    cmd = [sys.executable, GATE, "--root", BASE, "--spec", SPEC, "--netlist", netlist,
           "--drc", drc, "--attrs", attrs, "--pinmap", PINMAP,
           "--out", prefix, "--sample", os.path.basename(prefix)]
    subprocess.run(cmd, cwd=BASE, capture_output=True)
    with open(prefix + ".json", "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(OUTDIR, exist_ok=True)
    with open(NET, "r", encoding="utf-8", errors="replace") as f:
        base_net = f.read()

    # 基线：breath 本身已有一条真缺陷（R4），后文 clean_hit 以“相对基线的增量”判定
    base_dir = os.path.join(WORK, "_baseline")
    rmtree_force(base_dir)
    os.makedirs(base_dir, exist_ok=True)
    b_net = os.path.join(base_dir, "net.net")
    b_drc = os.path.join(base_dir, "drc.json")
    b_attr = os.path.join(base_dir, "attrs.csv")
    shutil.copy(NET, b_net); os.chmod(b_net, 0o666)
    shutil.copy(DRC, b_drc); os.chmod(b_drc, 0o666)
    shutil.copy(ATTRS, b_attr); os.chmod(b_attr, 0o666)
    base_payload = run_gate(b_net, b_drc, b_attr, os.path.join(OUTDIR, "_baseline"))
    baseline_rules = sorted(r for r, st in base_payload["summary"]["by_rule"].items() if st == "fail")
    print("baseline reported:", ",".join(baseline_rules) or "-")

    rows = []
    for c in CASES:
        cdir = os.path.join(WORK, c["case"])
        rmtree_force(cdir)
        os.makedirs(cdir, exist_ok=True)
        net_path = os.path.join(cdir, "net.net")
        drc_path = os.path.join(cdir, "drc.json")
        attr_path = os.path.join(cdir, "attrs.csv")

        text = base_net
        if c["kind"] == "comp":
            refs = c["ref"] if isinstance(c["ref"], list) else [c["ref"]]
            for r in refs:
                text = drop_component(text, r)
        elif c["kind"] == "pin":
            text = drop_pin(text, c["ref"], c["pin"])
        with open(net_path, "w", encoding="utf-8") as f:
            f.write(text)

        shutil.copy(DRC, drc_path)
        os.chmod(drc_path, 0o666)
        if c.get("drc"):
            add_drc_floating(drc_path, c["ref"], c["pin"])

        shutil.copy(ATTRS, attr_path)
        os.chmod(attr_path, 0o666)
        if c["kind"] == "attrs":
            with open(attr_path, "r", encoding="utf-8") as f:
                at = f.read()
            at = at.replace("C23186,0603WAF5101T5E,resistor,5100",
                            "C23186,0603WAF5101T5E,resistor,10000")
            with open(attr_path, "w", encoding="utf-8") as f:
                f.write(at)

        payload = run_gate(net_path, drc_path, attr_path,
                           os.path.join(OUTDIR, c["case"]))
        by_rule = payload["summary"]["by_rule"]
        reported = [r for r, st in by_rule.items() if st == "fail"]
        new_rules = sorted(set(reported) - set(baseline_rules))
        if c["expected"] is None:
            hit = (new_rules == [])
            clean = hit
        else:
            hit = c["expected"] in reported
            clean = (new_rules == [c["expected"]] and c["expected"] not in baseline_rules)
        verdict = "PASS" if (hit and clean) else ("HIT_ONLY" if hit else "MISS")
        rec = {
            "case": c["case"],
            "injection": c["injection"],
            "expected_rule": c["expected"],
            "reported_rules": reported,
            "new_rules": new_rules,
            "baseline_rules": baseline_rules,
            "hit": hit,
            "clean_hit": clean,
            "verdict": verdict,
            "fail_reasons": {r["rule"]: {"reason_kind": r["reason_kind"],
                                         "human": r["human"]}
                             for r in payload["results"] if r["status"] == "fail"},
        }
        with open(os.path.join(OUTDIR, c["case"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
        rows.append(rec)
        print("%-24s hit=%-5s clean=%-5s reported=%s"
              % (c["case"], hit, clean, ",".join(reported) or "-"))

    # 主召回：只靠网表/attrs 注入（不借 DRC 辅助通道），排除 05/07 与 no-op
    AUX = {"05-del-U2-4", "07-del-BAT_P-pin"}
    IDENTITY = {"08-identity"}
    primary = [r for r in rows if r["case"] not in AUX and r["case"] not in IDENTITY]
    full = [r for r in rows if r["case"] not in IDENTITY]
    ident = [r for r in rows if r["case"] in IDENTITY]
    p_hit = sum(1 for r in primary if r["hit"])
    f_hit = sum(1 for r in full if r["hit"])
    hits = sum(1 for r in rows if r["hit"])
    cleans = sum(1 for r in rows if r["clean_hit"])
    summary = {
        "cases": len(rows),
        "hit": hits, "clean_hit": cleans,
        "baseline_rules": baseline_rules,
        "clean_rate": round(cleans / len(rows), 4),
        "recall_primary": {"hit": p_hit, "cases": len(primary),
                           "rate": round(p_hit / len(primary), 4),
                           "note": "纯网表/attrs 注入，不含 05/07 的 DRC 辅助通道"},
        "recall_full": {"hit": f_hit, "cases": len(full),
                        "rate": round(f_hit / len(full), 4),
                        "note": "含 05/07：网表删脚 + DRC 同步标悬空"},
        "identity": {"cases": len(ident),
                     "new_rules_empty": all(not r["new_rules"] for r in ident),
                     "note": "no-op 对照：不改动应无新增红"},
        "rows": rows,
    }
    with open(os.path.join(OUTDIR, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print("\nprimary=%d/%d  full=%d/%d  clean=%d/%d  noop_new_rules_empty=%s"
          % (p_hit, len(primary), f_hit, len(full), cleans, len(rows), all(not r["new_rules"] for r in ident)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
