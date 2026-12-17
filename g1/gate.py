#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G1 意图闸 v0.1

输入（都是文本，可 diff、可审计）：
  导出网表(Protel2) + BOM(ref,mpn,lcsc —— 由网表派生并落盘) + data/pinmap.csv + data/attrs.csv
  另加 spec/*.yaml

已实现：R2 引脚悬空、R1 受电端 CC 下拉
预留：R3 时基 / R4 电流预算 / R5 去耦 / R6 接口保护
      预留 warn 通道（result.level），v0.1 只产出 fail

判定粒度：每条规则输出**一条**结果（pass 或 fail），命中的每个具体对象放进 details，
这样 min 的最终验收是「6 条红」而不是每脚一条。

数据缺失一律 fail-closed：需要的 C 号在 attrs.csv 里没有行 → INPUT_MISSING，
不允许用默认值或推测值继续。
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass
from datetime import datetime

# ---------------------------------------------------------------- YAML 子集


def _scalar(tok):
    tok = tok.strip()
    if tok == "":
        return None
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
        return tok[1:-1]
    low = tok.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~"):
        return None
    try:
        return int(tok)
    except ValueError:
        pass
    try:
        return float(tok)
    except ValueError:
        pass
    return tok


def _split_flow(body):
    parts, depth, cur, quote = [], 0, "", None
    for ch in body:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            cur += ch
            continue
        if ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


def _value(tok):
    tok = tok.strip()
    if tok.startswith("{") and tok.endswith("}"):
        out = {}
        for item in _split_flow(tok[1:-1]):
            if ":" in item:
                k, v = item.split(":", 1)
                out[_scalar(k)] = _value(v)
        return out
    if tok.startswith("[") and tok.endswith("]"):
        return [_value(x) for x in _split_flow(tok[1:-1])]
    return _scalar(tok)


class _Y:
    def __init__(self, text):
        self.lines = []
        for raw in text.splitlines():
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            body = raw.strip()
            if " #" in body:
                body = body.split(" #")[0].rstrip()
            self.lines.append((indent, body))
        self.i = 0

    def parse(self, indent=-1):
        if self.i >= len(self.lines):
            return None
        ind, body = self.lines[self.i]
        if body.startswith("- "):
            return self._list(ind)
        return self._map(ind)

    def _list(self, ind):
        out = []
        while self.i < len(self.lines):
            cur_ind, body = self.lines[self.i]
            if cur_ind != ind or not body.startswith("- "):
                break
            rest = body[2:].strip()
            self.i += 1
            if rest == "":
                out.append(self.parse())
            elif ":" in rest and not rest.startswith(("{", "[")):
                k, v = rest.split(":", 1)
                item = {}
                item[_scalar(k)] = _value(v) if v.strip() else None
                while self.i < len(self.lines) and self.lines[self.i][0] > ind:
                    cind, cbody = self.lines[self.i]
                    if cbody.startswith("- "):
                        break
                    if ":" in cbody:
                        ck, cv = cbody.split(":", 1)
                        self.i += 1
                        item[_scalar(ck)] = _value(cv) if cv.strip() else self.parse(cind)
                    else:
                        self.i += 1
                out.append(item)
            else:
                out.append(_value(rest))
        return out

    def _map(self, ind):
        out = {}
        while self.i < len(self.lines):
            cur_ind, body = self.lines[self.i]
            if cur_ind < ind or body.startswith("- "):
                break
            if cur_ind > ind:
                break
            if ":" not in body:
                self.i += 1
                continue
            k, v = body.split(":", 1)
            key = _scalar(k)
            self.i += 1
            if v.strip():
                out[key] = _value(v)
            else:
                if self.i < len(self.lines) and self.lines[self.i][0] > cur_ind:
                    out[key] = self.parse(self.lines[self.i][0])
                else:
                    out[key] = None
        return out


def load_spec(path):
    with open(path, "r", encoding="utf-8") as f:
        d = _Y(f.read()).parse()
    # fail-closed: a spec missing required sections would otherwise make every
    # rule vacuously pass ("no requirement = satisfied").
    required = ("power", "interfaces", "ics", "functions", "current_budget")
    missing = [k for k in required if not isinstance(d, dict) or k not in d or d.get(k) is None]
    if missing:
        raise ValueError("spec missing required section(s): " + ", ".join(missing))
    return d

# ---------------------------------------------------------------- CSV / 网表


def load_table(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        content = "\n".join(ln for ln in f.read().splitlines() if not ln.startswith("#"))
    rows = []
    for r in csv.DictReader(content.splitlines()):
        clean = {}
        for k, v in r.items():
            if k is None:
                continue
            if isinstance(v, list):
                v = ",".join(x for x in v if x is not None)
            clean[(k or "").strip()] = (v or "").strip()
        rows.append(clean)
    return rows


def load_attrs(path):
    """§2：每行必须带 source_url + fetched_at + fetched_via，缺一即该行无效。

    无效行不参与判定（等价于该 C 号不存在 → 使用方 fail-closed）。
    """
    by_lcsc, by_mpn, invalid = {}, {}, []
    for r in load_table(path):
        if not r.get("lcsc"):
            continue
        missing = [k for k in ("source_url", "fetched_at", "fetched_via")
                   if not r.get(k)]
        if missing:
            invalid.append({"lcsc": r["lcsc"], "mpn": r.get("mpn", ""),
                            "missing": missing})
            continue
        by_lcsc[r["lcsc"]] = r
        if r.get("mpn"):
            by_mpn[r["mpn"]] = r
    return by_lcsc, by_mpn, invalid


def load_pinmap(path):
    return {(r["class"], r["pin"]): r["function"] for r in load_table(path)}


def lookup_attr(by_lcsc, by_mpn, mpn):
    """网表里的 MPN 可能带 lceda 追加的 _C<编号> 后缀，按三种方式解析。"""
    if not mpn:
        return None
    if mpn in by_mpn:
        return by_mpn[mpn]
    m = re.match(r"^(.*)_C(\d+)$", mpn)
    if m:
        base, cid = m.group(1), "C" + m.group(2)
        if base in by_mpn:
            return by_mpn[base]
        if cid in by_lcsc:
            return by_lcsc[cid]
    return None



def parse_netlist_json(text):
    """EDA JSON netlist (sch_Netlist.getNetlist) -> (comps, nets, pin_net)."""
    data = json.loads(text)
    comps, nets, pin_net = {}, {}, {}
    for uid, c in (data.get("components") or {}).items():
        pr = c.get("props") or {}
        ref = pr.get("Designator") or c.get("designator") or uid
        comps[ref] = {"ref": ref,
                      "footprint": pr.get("Footprint") or "",
                      "mpn": pr.get("Manufacturer Part") or pr.get("Device") or ""}
        for _k, pin in (c.get("pinInfoMap") or {}).items():
            num = str(pin.get("number") or _k or "").strip()
            net = (pin.get("net") or "").strip()
            if not num or not net:
                continue
            pin_net[(ref, num)] = net
            nets.setdefault(net, []).append((ref, num))
    return comps, nets, pin_net


def parse_netlist(text):
    if text.lstrip().startswith("{"):
        return parse_netlist_json(text)
    comps = {}
    for m in re.finditer(
        r"DESIGNATOR\s*\r?\n(\S+)\s*\r?\nFOOTPRINT\s*\r?\n(\S+)\s*\r?\nPARTTYPE\s*\r?\n(\S+)",
        text,
    ):
        comps[m.group(1)] = {"ref": m.group(1), "footprint": m.group(2), "mpn": m.group(3)}
    nets, pin_net = {}, {}
    for m in re.finditer(r"\(\r?\n(\S+) *\r?\n(.*?)\r?\n\)", text, re.S):
        name = m.group(1)
        members = []
        for line in m.group(2).splitlines():
            line = line.strip()
            if not line:
                continue
            tok = line.split()[0]
            if "-" not in tok:
                continue
            ref, pin = tok.split("-", 1)
            members.append((ref, pin))
            pin_net[(ref, pin)] = name
        nets[name] = members
    for ref, _pin in pin_net:
        comps.setdefault(ref, {"ref": ref, "footprint": "", "mpn": ""})
    return comps, nets, pin_net


def parse_drc_floating(path):
    """从 DRC 原始 JSON 里取 CHECKFLOATPIN 的引脚集合 {(designator, pinName)}。

    返回 (set, ok)；文件缺失或结构不认识时 ok=False，供 fail-closed 使用。
    """
    if not path or not os.path.exists(path):
        return set(), False
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)
    except Exception:
        return set(), False
    found = set()

    def walk(node):
        if isinstance(node, dict):
            if node.get("rule") == "CHECKFLOATPIN":
                for prim in node.get("primitives") or []:
                    ref = prim.get("designator")
                    pin = prim.get("name")
                    if ref is not None and pin is not None:
                        found.add((str(ref), str(pin)))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return found, True



def load_pin_manifest(path):
    """读取 pin_manifest，返回 ({(ref, pin)} , ok)。文件缺失/坏掉 -> ok=False。"""
    if not path or not os.path.exists(path):
        return set(), False
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return set(), False
    pins = set()
    for part in data.get("parts") or []:
        ref = str(part.get("ref") or "")
        if not ref:
            continue
        for pin in part.get("pins") or []:
            num = pin.get("num")
            if num is not None:
                pins.add((ref, str(num)))
    return pins, bool(pins)

def result(rule, level, status, human, basis, fix, details=None, reason_kind=None):
    return {
        "rule": rule,
        "level": level,          # fail | warn  ← warn 通道预留给 R7
        "status": status,        # fail | pass
        "reason_kind": reason_kind,  # violation | missing_data | None(pass)
        "human": human,
        "basis": basis,
        "fix": fix,
        "details": details or [],
    }

# ---------------------------------------------------------------- R2


def _valid_exempt(ic):
    """v0.3 §9.1：exempt_pins 每项必须带 reason + ref_doc，缺一即无效。"""
    ok = {}
    for item in ic.get("exempt_pins") or []:
        if not isinstance(item, dict):
            continue
        pin = str(item.get("pin") or "").strip()
        reason = str(item.get("reason") or "").strip()
        doc = str(item.get("ref_doc") or "").strip()
        if pin and reason and doc:
            ok[pin] = {"reason": reason, "ref_doc": doc}
    return ok


def rule_R2(spec, ctx, drc_floating, drc_ok, manifest_pins, manifest_ok):
    """R2 双通道（pin_manifest 为第五件输入）

        悬空 = 引脚全集(manifest) − 网表成员 − 生效的 NC(exempt_pins)
        DRC CHECKFLOATPIN 降为交叉校验：
          manifest 有 / DRC 无 → warn「DRC 未报，可能漏检」
          DRC 有 / manifest 无 → warn「证据不一致」+ details 差集
        manifest 缺失 → 回落 DRC 单通道，channel="drc_only"

    返回 (results, channel)；results 里 level="warn" 的条目由 main 分拣到 warn 数组。
    """
    exempt_map = {ic.get("ref"): _valid_exempt(ic) for ic in (spec.get("ics") or [])}

    if not manifest_ok and not drc_ok:
        return ([result(
            "R2", "fail", "fail",
            "数据缺失：pin_manifest 与 DRC 两条通道都不可用，无法判定引脚悬空。",
            "R2 需要 pin_manifest 或 DRC CHECKFLOATPIN 至少一条",
            "补导 pin_manifest 或补跑 DRC",
            reason_kind="missing_data")], "unavailable")

    if not manifest_ok:
        # ---- 回落：DRC 单通道 ----
        checked, hits = 0, []
        for ic in spec.get("ics") or []:
            ref = ic.get("ref")
            need = [str(p) for p in (ic.get("required_pins") or [])]
            checked += len(need)
            exempt = exempt_map.get(ref, {})
            for p in need:
                if p in exempt:
                    continue
                if (str(ref), p) in drc_floating:
                    hits.append({"ref": ref, "pin": p})
        if hits:
            desc = "；".join("%s 的 %s" % (h["ref"], h["pin"]) for h in hits)
            return ([result(
                "R2", "fail", "fail",
                "有 %d 个 IC 引脚悬空：%s。（DRC 单通道：报了 %d 个悬空脚）"
                % (len(hits), desc, len(drc_floating)),
                "spec.ics[*].required_pins ∩ DRC CHECKFLOATPIN，扣除有效 exempt_pins（共检查 %d 脚）" % checked,
                "把这些脚接到对应网络，或在原理图里显式标 No-Connect",
                details=hits, reason_kind="violation")], "drc_only")
        return ([result(
            "R2", "fail", "pass",
            "DRC 单通道：spec 列出的 %d 个 IC 引脚都不在悬空列表里（DRC 悬空脚 %d 个）。"
            % (checked, len(drc_floating)),
            "spec.ics[*].required_pins ∩ DRC CHECKFLOATPIN", "")], "drc_only")

    # ---- 双通道 ----
    all_pins = set(manifest_pins)
    floating = set()
    exempted = []
    for ref, pin in all_pins:
        if (ref, pin) in ctx["pin_net"]:
            continue
        if pin in exempt_map.get(ref, {}):
            exempted.append({"ref": ref, "pin": pin})
            continue
        floating.add((ref, pin))

    results = []
    only_manifest = sorted(floating - drc_floating)
    only_drc = sorted(drc_floating - floating)
    if only_manifest:
        results.append(result(
            "R2", "warn", "warn",
            "manifest 判为悬空、DRC 未报（可能漏检）：%s"
            % "、".join("%s-%s" % (r, p) for r, p in only_manifest),
            "双通道交叉校验：pin_manifest − 网表 − NC 与 DRC CHECKFLOATPIN 应对齐",
            "复核这些脚是否真悬空；如属显式 NC，应在 spec.exempt_pins 里登记",
            details=[{"ref": r, "pin": p, "side": "manifest_only"} for r, p in only_manifest],
            reason_kind=None))
    if only_drc:
        results.append(result(
            "R2", "warn", "warn",
            "证据不一致：DRC 报悬空、manifest 未列：%s"
            % "、".join("%s-%s" % (r, p) for r, p in only_drc),
            "双通道交叉校验：DRC CHECKFLOATPIN 应落在 manifest 引脚全集内",
            "检查 pin_manifest 是否导全（器件/页缺失会漏脚）",
            details=[{"ref": r, "pin": p, "side": "drc_only"} for r, p in only_drc],
            reason_kind=None))

    checked, hits = 0, []
    for ic in spec.get("ics") or []:
        ref = ic.get("ref")
        need = [str(p) for p in (ic.get("required_pins") or [])]
        checked += len(need)
        for p in need:
            if (str(ref), p) in floating:
                hits.append({"ref": ref, "pin": p})

    if hits:
        desc = "；".join("%s 的 %s" % (h["ref"], h["pin"]) for h in hits)
        results.append(result(
            "R2", "fail", "fail",
            "有 %d 个 IC 引脚悬空：%s。（引脚全集 %d − 网表成员 %d − NC %d = 悬空 %d；DRC 报 %d）"
            % (len(hits), desc, len(all_pins), len(all_pins & set(ctx["pin_net"].keys())),
               len(exempted), len(floating), len(drc_floating)),
            "spec.ics[*].required_pins ∩ (manifest 引脚全集 − 网表成员 − 生效 NC)（共检查 %d 脚）" % checked,
            "把这些脚接到对应网络，或在原理图里显式标 No-Connect",
            details=hits, reason_kind="violation"))
    else:
        results.append(result(
            "R2", "fail", "pass",
            "spec 列出的 %d 个 IC 引脚都不悬空（manifest 引脚 %d，悬空 %d，DRC 报 %d，有效 NC %d）。"
            % (checked, len(all_pins), len(floating), len(drc_floating), len(exempted)),
            "spec.ics[*].required_pins ∩ (manifest 引脚全集 − 网表成员 − 生效 NC)", ""))
    return (results, "dual")

# ---------------------------------------------------------------- R1


def _resistor_between(ctx, net_a, net_b):
    """返回 (ref, ohms, lcsc, unattributed_refs)。

    unattributed_refs：确实跨接在 net_a/net_b 之间、但 attrs.csv 里没有它的行。
    v0.2 §3：这种情况属于数据缺失，调用方必须 fail-closed，不能当作"没有电阻"。
    """
    unattributed = []
    for ref in ctx["comps"]:
        pins = sorted(p for (r, p) in ctx["pin_net"] if r == ref)
        if len(pins) != 2:
            continue
        na, nb = ctx["pin_net"].get((ref, pins[0])), ctx["pin_net"].get((ref, pins[1]))
        if {na, nb} != {net_a, net_b}:
            continue
        info = ctx["class_of"].get(ref)
        if info is None:
            unattributed.append(ref)
            continue
        if info["class"] != "resistor":
            continue
        return ref, info["ohms"], info["lcsc"], unattributed
    return None, None, None, unattributed


def rule_R1(spec, ctx):
    hits, passed = [], []
    for idx, itf in enumerate(spec.get("interfaces") or []):
        if itf.get("kind") != "usb_c" or itf.get("role") != "sink":
            continue
        want_k = float(itf.get("cc_pulldown_kohm") or 5.1)
        want_ohm = want_k * 1000.0
        conns = [ref for ref, c in ctx["class_of"].items() if c["class"] == "usb_c"]
        if not conns:
            hits.append({"ref": "-", "pin": "-",
                         "why": "spec 声明 USB-C 受电口，但网表里没有 class=usb_c 的连接器"})
            continue
        for ref in conns:
            for want_pin in ("CC1", "CC2"):
                pins = [p for (cls, p), fn in ctx["pinmap"].items()
                        if cls == "usb_c" and fn == want_pin]
                if not pins:
                    hits.append({"ref": ref, "pin": want_pin,
                                 "why": "pinmap.csv 缺 usb_c/%s 定义" % want_pin})
                    continue
                pin = pins[0]
                net = ctx["pin_net"].get((ref, pin))
                if net is None:
                    hits.append({
                        "ref": ref, "pin": want_pin, "why": "no_pulldown",
                        "human": "Type-C 的 %s 没有下拉电阻，主机不会给 5V，整条充电路径不上电。" % want_pin})
                    continue
                rref, ohms, lcsc, unattributed = _resistor_between(ctx, net, "GND")
                if rref is None and unattributed:
                    hits.append({
                        "ref": ",".join(unattributed), "pin": want_pin, "why": "data_missing",
                        "human": "%s 与 GND 之间的 %s 在 attrs.csv 里没有对应行，无法判定下拉阻值。"
                                 % (want_pin, "/".join(unattributed))})
                    continue
                if rref is None:
                    hits.append({
                        "ref": ref, "pin": want_pin, "why": "no_pulldown",
                        "human": "%s 挂在网络 %s 上，但该网络与 GND 之间没有电阻，起不到下拉作用。" % (want_pin, net)})
                    continue
                if ohms in (None, ""):
                    hits.append({
                        "ref": rref, "pin": want_pin, "why": "no_value",
                        "human": "%s 的下拉电阻 %s(%s) 在 attrs.csv 里没有阻值，无法判定。" % (want_pin, rref, lcsc)})
                    continue
                lo, hi = want_ohm * 0.9, want_ohm * 1.1
                if not (lo <= float(ohms) <= hi):
                    hits.append({
                        "ref": rref, "pin": want_pin, "why": "wrong_value",
                        "human": "%s 下拉是 %sΩ（%s），应为 %gΩ±10%%，主机可能识别成别的电流档或不供电。"
                                 % (want_pin, ohms, rref, want_ohm)})
                else:
                    passed.append("%s 经 %s 下拉到 GND，%sΩ，符合 %gk±10%%"
                                  % (want_pin, rref, ohms, want_k))
    if hits:
        uniq = []
        for h in hits:
            if h.get("human") and h["human"] not in uniq:
                uniq.append(h["human"])
        human = " ".join(uniq) if uniq else "；".join(
            "%s/%s: %s" % (h["ref"], h["pin"], h["why"]) for h in hits)
        kind = "missing_data" if any(h.get("why") in ("data_missing", "no_value")
                                     for h in hits) else "violation"
        return [result(
            "R1", "fail", "fail", human,
            "spec.interfaces[*].role=sink 要求 CC1/CC2 各一只 %gk±10%% 下拉"
            % float((spec.get("interfaces") or [{}])[0].get("cc_pulldown_kohm") or 5.1),
            "在 CC1/CC2 与 GND 之间各加一只 5.1k 电阻",
            details=hits, reason_kind=kind)]
    return [result(
        "R1", "fail", "pass", "；".join(passed) + "。",
        "spec.interfaces[*].role=sink 要求 CC1/CC2 各一只 5.1k 下拉", "")]

# ---------------------------------------------------------------- R3


def _pins_of(ctx, ref):
    return sorted(p for (r, p) in ctx["pin_net"] if r == ref)


def _nets_of(ctx, ref):
    return {ctx["pin_net"][(r, p)] for (r, p) in ctx["pin_net"] if r == ref}


def rule_R3(spec, ctx):
    """合并版 §5 R3（判据收紧）：

        N_common = (所有 r 的引脚网络并集) ∩ (所有 c 的引脚网络并集)
        通过条件：N_common ∩ nets_of(timer_pins) ≠ ∅
        timer_pins = pinmap 中 function ∈ {TRIG, THRES, DISCH, CONT}

    只判"有共网"会假通过（上拉电阻 + 去耦电容同挂 GND），必须落在定时脚上。
    """
    FUNCS = ("TRIG", "THRES", "DISCH", "CONT")
    _funcs = spec.get("functions") or []
    if not any(isinstance(f, dict) and f.get("kind") == "oscillator" for f in _funcs):
        return [result(
            "R3", "fail", "pass",
            "spec 没有声明 kind=oscillator 的功能，本条不适用。",
            "§5 R3 只判 spec.functions 里 kind=oscillator 的项", "")]
    timers = [ref for ref, c in ctx["class_of"].items() if c["class"] == "timer"]
    if not timers:
        return [result(
            "R3", "fail", "fail",
            "数据缺失：attrs.csv 里没有 class=timer 的器件，无法定位定时器引脚。",
            "§5 R3 用 pinmap 按 class=timer 找 TRIG/THRES/DISCH/CONT",
            "补抓定时器的 LCSC 页面，让它在 attrs.csv 里有 class=timer 的行",
            reason_kind="missing_data")]

    timer_nets, floating = set(), []
    for ref in timers:
        for fn in FUNCS:
            pins = [p for (cls, p), f in ctx["pinmap"].items()
                    if cls == "timer" and f == fn]
            if not pins:
                return [result(
                    "R3", "fail", "fail",
                    "数据缺失：pinmap.csv 缺少 timer/%s 定义，无法定位定时脚。" % fn,
                    "§5 R3 的 timer_pins 来自 pinmap",
                    "补 data/pinmap.csv 的 timer 行",
                    reason_kind="missing_data")]
            net = ctx["pin_net"].get((ref, pins[0]))
            if net is None:
                floating.append("%s.%s" % (ref, fn))
            else:
                timer_nets.add(net)

    if not timer_nets:
        return [result(
            "R3", "fail", "fail",
            "%s 的 TRIG/THRES/DISCH/CONT 全部悬空，没有时基网络，电路不会起振。"
            % "/".join(timers),
            "§5 R3 要求 RC 共网落在定时脚所在网络上",
            "把定时脚接出来，并在这些网络上挂时基电阻与电容",
            details=[{"floating": floating}], reason_kind="violation")]

    # spec 声明的时基件（§5 R3：N_common 由 timing_parts.r / .c 计算）
    declared_r, declared_c = [], []
    for fn in spec.get("functions") or []:
        if fn.get("kind") == "oscillator":
            tp = fn.get("timing_parts") or {}
            declared_r += [str(x) for x in (tp.get("r") or [])]
            declared_c += [str(x) for x in (tp.get("c") or [])]

    if declared_r and declared_c:
        absent = [d for d in declared_r + declared_c if d not in ctx["comps"]]
        if absent:
            return [result(
                "R3", "fail", "fail",
                "没有时基元件：spec 声明的 %s 在网表中不存在。" % "/".join(absent),
                "§5 R3：timing_parts 指定的时基件必须存在于网表",
                "补上时基电阻/电容",
                reason_kind="violation")]
        unattr = [d for d in declared_r + declared_c if d not in ctx["class_of"]]
        if unattr:
            return [result(
                "R3", "fail", "fail",
                "数据缺失：spec 声明的时基件 %s 在 attrs.csv 里没有对应行，无法确认类别。"
                % "/".join(unattr),
                "§3 fail-closed：规则需要的 C 号缺行即判不了",
                "补抓这些器件的 LCSC 页面",
                reason_kind="missing_data")]
        rs = [r for r in declared_r if ctx["class_of"][r]["class"] == "resistor"]
        cs = [c for c in declared_c if ctx["class_of"][c]["class"] == "capacitor"]
        bad = [x for x in declared_r + declared_c
               if x not in rs and x not in cs]
        if bad:
            return [result(
                "R3", "fail", "fail",
                "时基件类别不对：%s 里没有取到 resistor/capacitor 的正确类别。"
                % "/".join(bad),
                "§5 R3：R 必须是 resistor、C 必须是 capacitor",
                "核对 spec 的 timing_parts 与器件类别",
                reason_kind="violation")]
        r_nets = set()
        for r in rs:
            r_nets |= _nets_of(ctx, r)
        c_nets = set()
        for c in cs:
            c_nets |= _nets_of(ctx, c)
        scope = "spec 声明的 timing_parts"
    else:
        r_nets, c_nets, rs, cs = set(), set(), [], []
        for ref in ctx["comps"]:
            info = ctx["class_of"].get(ref)
            if info is None:
                continue
            if info["class"] == "resistor":
                r_nets |= _nets_of(ctx, ref)
                rs.append(ref)
            elif info["class"] == "capacitor":
                c_nets |= _nets_of(ctx, ref)
                cs.append(ref)
        scope = "全网 R/C（spec 未声明 timing_parts）"

    if not rs or not cs:
        return [result(
            "R3", "fail", "fail",
            "时基网络上缺%s，振荡器没有完整 RC，不会起振。"
            % ("电阻" if not rs else "电容"),
            "§5 R3 要求 timing_parts.r/.c 类别正确且都存在",
            "补上时基%s" % ("电阻" if not rs else "电容"),
            reason_kind="violation")]

    n_common = r_nets & c_nets
    hit = n_common & timer_nets
    if not hit:
        if n_common:
            return [result(
                "R3", "fail", "fail",
                "RC 只在 %s 上共网，没有落在定时脚（%s）上，振荡器不会起振——典型的假通过形态。"
                % ("/".join(sorted(n_common)), "/".join(sorted(timer_nets))),
                "§5 R3：N_common ∩ nets_of(timer_pins) ≠ ∅",
                "把时基 R/C 接到 TRIG/THRES/DISCH/CONT 上",
                details=[{"n_common": sorted(n_common), "timer_nets": sorted(timer_nets)}],
                reason_kind="violation")]
        return [result(
            "R3", "fail", "fail",
            "时基 R（%s）与 C（%s）没有任何公共网络，RC 没有构成回路。"
            % ("/".join(rs), "/".join(cs)),
            "§5 R3：N_common 为空",
            "让时基 R 与 C 共网，并落在定时脚上",
            reason_kind="violation")]

    return [result(
        "R3", "fail", "pass",
        "时基共网 %s 落在定时脚网络 %s 上，R(%s)/C(%s) 齐备。"
        % ("/".join(sorted(hit)), "/".join(sorted(timer_nets)),
           "/".join(rs), "/".join(cs)),
        "§5 R3：N_common ∩ nets_of(timer_pins) ≠ ∅", "")]


def rule_R4(spec, ctx):
    """合并版 §5 R4：电流预算。

    驱动电压必须由 spec 显式给出（drive.v_at_bat_min / v_at_bat_max + drive.basis），
    不得从电源轨推导；缺 basis 直接 fail。
    Vf 是区间，两端都算：I_min 判会不会太暗，I_max 判会不会超额定。
    """
    budgets = spec.get("current_budget") or []
    if not budgets:
        return [result(
            "R4", "fail", "pass",
            "spec 没有声明 current_budget，本条不适用。",
            "§5 R4 只判 spec.current_budget 列出的项", "")]

    hits, passed, blocked = [], [], []
    for b in budgets:
        name = b.get("name") or "unnamed"
        drive = b.get("drive") or {}
        basis = str(drive.get("basis") or "").strip()
        src = str(drive.get("source") or "").strip()
        vmin = drive.get("v_at_bat_min")
        vmax = drive.get("v_at_bat_max")

        # §5 R4.1 分类优先于数值：先看链路是否成立，再看驱动电压是否给全
        path = [str(x) for x in (b.get("path") or [])]
        if not path:
            blocked.append({"name": name, "why": "缺 path（串联器件列表）"})
            continue
        unknown = [p for p in path if p not in ctx["comps"]]
        if unknown:
            hits.append({"name": name, "why": "missing_part", "parts": unknown,
                         "human": "%s 的 path 里指定的 %s 在网表中不存在——设计缺件，"
                                  "这条链路根本没接通。" % (name, "/".join(unknown))})
            continue
        unattr = [p for p in path if p in ctx["comps"] and p not in ctx["class_of"]]
        if unattr:
            blocked.append({"name": name, "why": "path 里的 %s 在 attrs.csv 里没有行" % "/".join(unattr)})
            continue

        if not basis:
            blocked.append({"name": name, "why": "缺 drive.basis（驱动电压假设必须有出处）"})
            continue
        if not src:
            blocked.append({"name": name, "why": "缺 drive.source"})
            continue
        if vmin is None or vmax is None:
            blocked.append({"name": name,
                            "why": "缺 drive.v_at_bat_min / v_at_bat_max（不得从电源轨推导）"})
            continue

        ohms, vf_min, vf_max = None, None, None
        for p in path:
            info = ctx["class_of"][p]
            if info["class"] == "resistor" and info.get("ohms") not in (None, ""):
                ohms = float(info["ohms"])
            elif info["class"] == "led":
                if info.get("vf_min") not in (None, ""):
                    vf_min = float(info["vf_min"])
                if info.get("vf_max") not in (None, ""):
                    vf_max = float(info["vf_max"])
        if ohms is None:
            blocked.append({"name": name, "why": "path 里找不到带阻值的 resistor"})
            continue
        if vf_min is None or vf_max is None:
            blocked.append({"name": name, "why": "path 里找不到带 Vf 区间的 led"})
            continue

        i_min = 1000.0 * (float(vmin) - vf_max) / ohms
        i_max = 1000.0 * (float(vmax) - vf_min) / ohms
        lo = float(b.get("min_ma") or 0)
        hi = float(b.get("max_ma") or 0)
        detail = {"name": name, "source": src, "basis": basis,
                  "v_drive": [float(vmin), float(vmax)], "vf": [vf_min, vf_max],
                  "ohms": ohms, "i_min_ma": round(i_min, 3), "i_max_ma": round(i_max, 3),
                  "window_ma": [lo, hi]}
        # §5：V_drive_min < Vf_max → 完全不导通，最严重形态，不是"偏暗"
        if float(vmin) < vf_max:
            hits.append({**detail, "why": "not_conducting",
                         "human": "%s 在最坏情况下根本不导通：%s=%.2fV < Vf_max=%.2fV，"
                                  "LED 一点电流都没有（不只是偏暗）。"
                                  % (name, src, float(vmin), vf_max)})
        elif i_min < lo:
            hits.append({**detail, "why": "too_dim",
                         "human": "%s 最坏情况只有 %.2fmA（%s=%.2fV − Vf_max=%.2fV）/%.0fΩ，"
                                  "低于 %.1fmA，会暗到看不出。"
                                  % (name, i_min, src, float(vmin), vf_max, ohms, lo)})
        elif i_max > hi:
            hits.append({**detail, "why": "too_bright",
                         "human": "%s 最好情况达 %.2fmA（%s=%.2fV − Vf_min=%.2fV）/%.0fΩ，"
                                  "超过额定 %.1fmA。"
                                  % (name, i_max, src, float(vmax), vf_min, ohms, hi)})
        else:
            passed.append("%s %.2f–%.2fmA ∈ [%.1f, %.1f]（%s）"
                          % (name, i_min, i_max, lo, hi, src))

    if hits:
        return [result(
            "R4", "fail", "fail",
            " ".join(h["human"] for h in hits),
            "§5 R4：I_min=(V_drive_min−Vf_max)/R ≥ min_ma，I_max=(V_drive_max−Vf_min)/R ≤ max_ma",
            "调整串联限流电阻或更换驱动方式，使电流落在 window 内",
            details=hits, reason_kind="violation")]
    if blocked:
        return [result(
            "R4", "fail", "fail",
            "数据缺失：%s。"
            % "；".join("%s：%s" % (x["name"], x["why"]) for x in blocked),
            "§5 R4 要求 spec 显式给 drive.source/v_at_bat_min/v_at_bat_max/basis",
            "在 spec.current_budget 里补全 drive 块（含 basis 出处）",
            details=blocked, reason_kind="missing_data")]
    return [result(
        "R4", "fail", "pass",
        "；".join(passed) + "。",
        "§5 R4：电流区间落在 spec 声明的 window 内", "")]

# ---------------------------------------------------------------- R5


def rule_R5(spec, ctx):
    """§5 R5：power.require_decoupling[*] 中每个网络到 GND 的电容总量 ≥ min_uf。"""
    reqs = ((spec.get("power") or {}).get("require_decoupling")) or []
    if not reqs:
        return [result(
            "R5", "fail", "pass",
            "spec 没有声明 power.require_decoupling，本条不适用。",
            "§5 R5 只判 spec 列出的网络", "")]

    hits, passed, blocked = [], [], []
    for d in reqs:
        net = str(d.get("on") or "").strip()
        need = float(d.get("min_uf") or 0)
        if not net:
            blocked.append({"net": "-", "why": "缺 on（网络名）"})
            continue

        total, caps, unknown_parts = 0.0, [], []
        for ref in ctx["comps"]:
            info = ctx["class_of"].get(ref)
            nets = _nets_of(ctx, ref)
            if net not in nets or "GND" not in nets:
                continue
            if info is None:
                # 类别未知的器件（如 TVS）不能算作电容，也不能假定它是电容；
                # 只在"已知电容不够"时作为不确定项上报。
                unknown_parts.append(ref)
                continue
            if info["class"] != "capacitor":
                continue
            uf = info.get("uf")
            if uf in (None, ""):
                unknown_parts.append(ref)
                continue
            total += float(uf)
            caps.append("%s=%guF" % (ref, float(uf)))

        if not caps and unknown_parts:
            blocked.append({"net": net,
                            "why": "该网络上 %s 类别/容值不可得，无法确认是否有电容"
                                   % "/".join(unknown_parts)})
            continue
        if not caps:
            hits.append({"net": net, "why": "no_cap",
                         "human": "%s 到 GND 上一只电容都没有，应 ≥ %guF——纹波与瞬态全靠电池硬扛。"
                                  % (net, need)})
        elif total < need:
            if unknown_parts:
                blocked.append({"net": net,
                                "why": "已知电容只有 %guF，另有 %s 容值不可得，判不了是否达标"
                                       % (round(total, 4), "/".join(unknown_parts))})
                continue
            hits.append({"net": net, "why": "too_small", "total_uf": round(total, 4),
                         "human": "%s 到 GND 只有 %guF（%s），应 ≥ %guF。"
                                  % (net, round(total, 4), "/".join(caps), need)})
        else:
            passed.append("%s %guF（%s）≥ %guF" % (net, round(total, 4), "/".join(caps), need))

    if hits:
        return [result(
            "R5", "fail", "fail",
            " ".join(h["human"] for h in hits),
            "§5 R5：require_decoupling 指定网络上到 GND 的电容总量 ≥ min_uf",
            "在该网络与 GND 之间补足电容",
            details=hits, reason_kind="violation")]
    if blocked:
        return [result(
            "R5", "fail", "fail",
            "数据缺失：%s。" % "；".join("%s：%s" % (b["net"], b["why"]) for b in blocked),
            "§5 R5 需要 attrs.csv 里有容值",
            "补抓相关电容的 LCSC 页面",
            details=blocked, reason_kind="missing_data")]
    return [result(
        "R5", "fail", "pass", "；".join(passed) + "。",
        "§5 R5：require_decoupling 各网络电容总量达标", "")]

# ---------------------------------------------------------------- R6


def rule_R6(spec, ctx):
    """§5 R6：protection.tvs == required 的接口，其引入的电源网络上必须有 class=tvs 的器件。"""
    itfs = [i for i in (spec.get("interfaces") or [])
            if (i.get("protection") or {}).get("tvs") == "required"]
    if not itfs:
        return [result(
            "R6", "fail", "pass",
            "spec 没有声明 protection.tvs=required 的接口，本条不适用。",
            "§5 R6 只判声明了 TVS 必需的接口", "")]

    hits, passed, blocked = [], [], []
    POWER_FN = ("VBUS", "VIN", "VCC", "VBAT")
    for itf in itfs:
        name = itf.get("name") or "interface"
        kind = itf.get("kind")
        conns = [ref for ref, c in ctx["class_of"].items() if c["class"] == kind]
        if not conns:
            blocked.append({"iface": name,
                            "why": "attrs.csv 里没有 class=%s 的连接器" % kind})
            continue
        nets = set()
        for ref in conns:
            for (cls, pin), fn in ctx["pinmap"].items():
                if cls == kind and fn in POWER_FN:
                    n = ctx["pin_net"].get((ref, pin))
                    if n:
                        nets.add(n)
        if not nets:
            blocked.append({"iface": name,
                            "why": "该接口的电源脚在网表里没有连到任何网络，判不了引入网络"})
            continue

        tvss, unknown = [], []
        for ref in ctx["comps"]:
            if not (_nets_of(ctx, ref) & nets):
                continue
            info = ctx["class_of"].get(ref)
            if info is None:
                unknown.append(ref)
            elif info["class"] == "tvs":
                tvss.append(ref)

        if tvss:
            passed.append("%s 的 %s 上有 TVS（%s）" % (name, "/".join(sorted(nets)), "/".join(tvss)))
        elif unknown:
            blocked.append({"iface": name,
                            "why": "%s 上有 %s 在 attrs.csv 里没有行，无法确认是否为 TVS"
                                   % ("/".join(sorted(nets)), "/".join(unknown))})
        else:
            hits.append({"iface": name, "nets": sorted(nets), "why": "no_tvs",
                         "human": "%s 没有 TVS/ESD 保护：%s 直接暴露到连接器，静电会直打座子和芯片。"
                                  % (name, "/".join(sorted(nets)))})

    if hits:
        return [result(
            "R6", "fail", "fail",
            " ".join(h["human"] for h in hits),
            "§5 R6：protection.tvs=required 的接口，其电源网络上必须有 class=tvs 的器件",
            "在接口电源网络与 GND 之间加一只 TVS/ESD",
            details=hits, reason_kind="violation")]
    if blocked:
        return [result(
            "R6", "fail", "fail",
            "数据缺失：%s。" % "；".join("%s：%s" % (b["iface"], b["why"]) for b in blocked),
            "§5 R6 需要 attrs.csv 里能确认 class=tvs",
            "补抓相关器件的 LCSC 页面或 EDA 库快照",
            details=blocked, reason_kind="missing_data")]
    return [result(
        "R6", "fail", "pass", "；".join(passed) + "。",
        "§5 R6：接口电源网络上有 class=tvs 的器件", "")]

# ---------------------------------------------------------------- selftest


SELFTEST_BASELINE_NAME = os.path.join("out", "selftest-baseline.json")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FROZEN_INPUTS = ("netlist", "drc", "attrs", "pinmap", "pinmanifest", "spec")


def input_paths(root):
    """仓库相对路径：root 默认为仓库根，可用 --root 覆盖，不写死盘符。"""
    p = lambda *a: os.path.join(root, *a)  # noqa: E731
    return {
        "breath": {
            "netlist": p("samples", "lceda-555-breath", "work", "555breath.net"),
            "drc": p("samples", "lceda-555-breath", "work", "drc-sch-raw.json"),
            "attrs": p("data", "attrs.csv"),
            "pinmap": p("data", "pinmap.csv"),
            "spec": p("spec", "breath.yaml"),
            "pinmanifest": p("out", "pin_manifest-lceda-555-breath.json"),
        },
        "min": {
            "netlist": p("samples", "lceda-555-min", "work", "netlist", "min-555.net"),
            "drc": p("samples", "lceda-555-min", "work", "drc", "drc-sch-raw.json"),
            "attrs": p("data", "attrs.csv"),
            "pinmap": p("data", "pinmap.csv"),
            "spec": p("spec", "min.yaml"),
            "pinmanifest": p("out", "pin_manifest-lceda-555-min.json"),
        },
    }


def _run_one(sample, out_prefix, spec=None, root=None):
    root = root or REPO_ROOT
    a = input_paths(root)[sample]
    argv = [sys.executable, os.path.abspath(__file__), "--root", root,
            "--spec", spec or a["spec"], "--netlist", a["netlist"],
            "--drc", a["drc"], "--attrs", a["attrs"], "--pinmap", a["pinmap"],
            "--pinmanifest", a["pinmanifest"],
            "--out", out_prefix, "--sample", sample]
    subprocess_run(argv)
    with open(out_prefix + ".json", "r", encoding="utf-8") as f:
        return json.load(f)


def subprocess_run(argv):
    import subprocess
    return subprocess.run(argv, capture_output=True)


def selftest(root=None):
    root = os.path.abspath(root or REPO_ROOT)
    outdir = os.path.join(root, "out")
    os.makedirs(outdir, exist_ok=True)
    baseline_path = os.path.join(root, SELFTEST_BASELINE_NAME)
    fails = []
    print("== G1 selftest ==")
    print("  root=%s" % root)

    breath = _run_one("breath", os.path.join(outdir, "_selftest_breath"), root=root)
    minp = _run_one("min", os.path.join(outdir, "_selftest_min"), root=root)

    baseline_rules = sorted(r for r, st in breath["summary"]["by_rule"].items()
                            if st == "fail")
    cur_hash = {k: breath["inputs"][k]["fingerprint"] for k in FROZEN_INPUTS}

    # 1) 恒等：无新增红 + 四个输入指纹与上次一致
    if not os.path.exists(baseline_path):
        paths = input_paths(root)["breath"]
        frozen = {"frozen_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                  "baseline_rules": baseline_rules, "inputs": cur_hash,
                  "resolved_inputs": {k: os.path.relpath(paths[k], root).replace("\\", "/")
                                      for k in FROZEN_INPUTS}}
        with open(baseline_path, "w", encoding="utf-8") as f:
            json.dump(frozen, f, ensure_ascii=False, indent=2)
        print("  恒等：首次运行，已冻结基线 %s" % baseline_path)
    else:
        with open(baseline_path, "r", encoding="utf-8") as f:
            frozen = json.load(f)
        if baseline_rules != sorted(frozen["baseline_rules"]):
            fails.append("恒等/基线红名单漂移：期望 %s，实际 %s"
                         % (sorted(frozen["baseline_rules"]), baseline_rules))
        drift = {k: (frozen["inputs"].get(k), cur_hash[k]) for k in FROZEN_INPUTS
                 if frozen["inputs"].get(k) != cur_hash[k]}
        if drift:
            fails.append("输入指纹变了：%s" % json.dumps(drift, ensure_ascii=False))
        print("  恒等：new_rules=%s  指纹一致=%s"
              % ([r for r in baseline_rules if r not in frozen["baseline_rules"]] or "[]",
                 not drift))

    # 2) 基线：min 6 红全 violation、breath 全绿（spec drive 段 2026-12-15 修正后）
    mf = minp["summary"]
    if mf["fail"] != 6 or mf["violation"] != 6:
        fails.append("min 基线：期望 fail=6/violation=6，实际 fail=%s/violation=%s"
                     % (mf["fail"], mf["violation"]))
    bf = breath["summary"]
    if bf["fail"] != 0 or bf["violation"] != 0:
        fails.append("breath 基线：期望 fail=0/violation=0，实际 fail=%s/violation=%s"
                     % (bf["fail"], bf["violation"]))
    print("  基线：min fail=%s violation=%s ｜ breath fail=%s violation=%s"
          % (mf["fail"], mf["violation"], bf["fail"], bf["violation"]))

    # 3) 8 例变异全部重跑
    # selftest must not dirty the working tree: write mutation outputs to a temp dir
    import tempfile as _tf
    _mut_tmp = _tf.mkdtemp(prefix="pf-selftest-mut-")
    _saved_env = {k: os.environ.get(k) for k in ("PF_MUTATION_OUT", "PF_MUTATION_WORK")}
    os.environ["PF_MUTATION_OUT"] = _mut_tmp
    os.environ["PF_MUTATION_WORK"] = os.path.join(_mut_tmp, "_mut")
    try:
        r = subprocess_run([sys.executable, os.path.join(root, "g1", "mutation_test.py")])
    finally:
        for _k, _v in _saved_env.items():
            if _v is None:
                os.environ.pop(_k, None)
            else:
                os.environ[_k] = _v
    if r.returncode != 0:
        fails.append("变异套件退出码 %s：%s" % (r.returncode, r.stderr.decode("utf-8", "replace")[-300:]))
    with open(os.path.join(_mut_tmp, "summary.json"), "r", encoding="utf-8") as f:
        ms = json.load(f)
    bad = [row["case"] for row in ms["rows"]
           if not (row["hit"] and row["clean_hit"])]
    if bad:
        fails.append("变异未全过：%s" % bad)
    if not ms["identity"]["new_rules_empty"]:
        fails.append("no-op 对照出现新增红")
    if ms["recall_primary"]["hit"] != ms["recall_primary"]["cases"]:
        fails.append("主召回 %s/%s" % (ms["recall_primary"]["hit"], ms["recall_primary"]["cases"]))
    if ms["recall_full"]["hit"] != ms["recall_full"]["cases"]:
        fails.append("全召回 %s/%s" % (ms["recall_full"]["hit"], ms["recall_full"]["cases"]))
    print("  变异：primary=%d/%d full=%d/%d clean=%d/%d noop=%s"
          % (ms["recall_primary"]["hit"], ms["recall_primary"]["cases"],
             ms["recall_full"]["hit"], ms["recall_full"]["cases"],
             ms["clean_hit"], ms["cases"], ms["identity"]["new_rules_empty"]))

    # 4) 结论
    if fails:
        print("\nSELFTEST FAILED（%d 项）" % len(fails))
        for f_ in fails:
            print("  - " + f_)
        return 1
    print("\nSELFTEST PASSED")
    return 0

# ---------------------------------------------------------------- main


def sha16(path):
    """内容哈希（只看文件字节）。"""
    if not path or not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()[:16]


def fingerprint(path, root):
    """指纹 = sha256(resolved_path + "|" + content_hash)[:16]

    resolved_path 取相对仓库根的路径（正斜杠）：既能反映"输入换了位置"，
    又不会因为仓库被 clone 到别的盘符而使指纹整体漂移。
    """
    if not path or not os.path.exists(path):
        return None
    try:
        rel = os.path.relpath(os.path.abspath(path), root).replace("\\", "/")
    except ValueError:
        # different drive (e.g. input on C:, repo on D:)
        rel = os.path.abspath(path).replace("\\", "/")
    content = hashlib.sha256()
    with open(path, "rb") as f:
        data = f.read()
    # LF-normalize: CRLF vs LF must not change the fingerprint (checkout settings differ by platform)
    content.update(data.replace(b"\r\n", b"\n"))
    return hashlib.sha256((rel + "|" + content.hexdigest()).encode("utf-8")).hexdigest()[:16]


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if "--selftest" in argv:
        root = None
        if "--root" in argv:
            i = argv.index("--root")
            if i + 1 < len(argv):
                root = argv[i + 1]
        return selftest(root)

    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--netlist", required=True)
    ap.add_argument("--drc", default="",
                    help="DRC 原始 JSON（可选；R2 的交叉校验源，缺省时 R2 走 pin_manifest 单通道）")
    ap.add_argument("--root", default=None,
                    help="仓库根目录，默认取 gate.py 所在仓库，不写死盘符")
    ap.add_argument("--attrs", default=None, help="默认 <root>/data/attrs.csv")
    ap.add_argument("--pinmap", default=None, help="默认 <root>/data/pinmap.csv")
    ap.add_argument("--pinmanifest", default=None,
                    help="默认 <root>/out/pin_manifest-<sample>.json；缺失则回落 DRC 单通道")
    ap.add_argument("--out", required=True, help="输出前缀，如 out/min")
    ap.add_argument("--sample", default="")
    ap.add_argument("--selftest", action="store_true",
                    help="改过 gate.py 必须先跑：恒等 + 8 例变异 + 基线")
    args = ap.parse_args(argv)
    if not args.sample:
        _parts = os.path.normpath(os.path.abspath(args.netlist)).split(os.sep)
        if "samples" in _parts:
            _i = _parts.index("samples")
            if _i + 1 < len(_parts):
                args.sample = _parts[_i + 1]

    # --- fail-closed input guard: missing inputs end with a clear message, not a traceback ---
    for _k, _p in (("spec", args.spec), ("netlist", args.netlist)):
        if not _p or not os.path.isfile(_p):
            sys.stderr.write("G1 INPUT ERROR: %s not found: %s\n" % (_k, _p))
            return 2

    root = os.path.abspath(args.root or REPO_ROOT)
    if args.attrs is None:
        args.attrs = os.path.join(root, "data", "attrs.csv")
    if args.pinmap is None:
        args.pinmap = os.path.join(root, "data", "pinmap.csv")
    if args.pinmanifest is None:
        sample = args.sample or os.path.splitext(os.path.basename(args.netlist))[0]
        cand = os.path.join(root, "out", "pin_manifest-%s.json" % sample)
        args.pinmanifest = cand

    with open(args.netlist, "r", encoding="utf-8", errors="replace") as f:
        ntext = f.read()
    try:
        comps, nets, pin_net = parse_netlist(ntext)
    except Exception as _e:
        sys.stderr.write("G1 INPUT ERROR: cannot parse netlist: %s\n" % _e)
        return 2
    drc_floating, drc_ok = parse_drc_floating(args.drc)

    manifest_pins, manifest_ok = load_pin_manifest(args.pinmanifest)

    try:
        spec = load_spec(args.spec)
    except Exception as _e:
        sys.stderr.write("G1 INPUT ERROR: cannot parse spec: %s\n" % _e)
        return 2
    by_lcsc, by_mpn, invalid_attrs = load_attrs(args.attrs)
    pinmap = load_pinmap(args.pinmap)

    bom_rows, class_of, missing = [], {}, []
    for ref, c in sorted(comps.items()):
        mpn = c["mpn"]
        a = lookup_attr(by_lcsc, by_mpn, mpn)
        if a is None:
            missing.append({"ref": ref, "mpn": mpn, "reason": "attrs.csv 无对应行"})
            bom_rows.append({"ref": ref, "mpn": mpn, "lcsc": "", "class": ""})
            continue
        class_of[ref] = {"class": a["class"], "ohms": a.get("ohms", ""),
                         "lcsc": a["lcsc"], "uf": a.get("uf", ""),
                         "vf_min": a.get("vf_min", ""), "vf_max": a.get("vf_max", "")}
        bom_rows.append({"ref": ref, "mpn": mpn, "lcsc": a["lcsc"], "class": a["class"]})

    ctx = {"comps": comps, "nets": nets, "pin_net": pin_net,
           "pinmap": pinmap, "class_of": class_of}

    r2_results, r2_channel = rule_R2(spec, ctx, drc_floating, drc_ok,
                                     manifest_pins, manifest_ok)
    all_results = (
        r2_results
        + rule_R1(spec, ctx)
        + rule_R3(spec, ctx)
        + rule_R4(spec, ctx)
        + rule_R5(spec, ctx)
        + rule_R6(spec, ctx)
    )

    warns = [r for r in all_results if r["level"] == "warn"]
    results = [r for r in all_results if r["level"] != "warn"]

    fails = [r for r in results if r["status"] == "fail"]
    by_rule = {r["rule"]: r["status"] for r in results}

    blocked = []
    for inv in invalid_attrs:
        blocked.append({"kind": "attrs_invalid", "lcsc": inv["lcsc"], "mpn": inv["mpn"],
                        "reason": "provenance 不全，缺 %s，该行按 §2 视为无效"
                                  % "/".join(inv["missing"])})
    for m in missing:
        blocked.append({"kind": "attrs_missing", "ref": m["ref"], "mpn": m["mpn"],
                        "reason": m["reason"]})
    for r in fails:
        if r["reason_kind"] == "missing_data":
            blocked.append({"kind": "rule_blocked", "rule": r["rule"],
                            "reason": r["human"]})

    outdir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(outdir, exist_ok=True)

    bom_path = args.out + ".bom.csv"
    with open(bom_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ref", "mpn", "lcsc", "class"])
        w.writeheader()
        w.writerows(bom_rows)

    payload = {
        "gate": "G1",
        "version": "0.1",
        "implemented_rules": ["R1", "R2", "R3", "R4", "R5", "R6"],
        "reserved_rules": ["R7"],
        "warn_channel": True,
        "sample": args.sample or os.path.basename(args.netlist),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "inputs": {
            "spec": {"path": args.spec, "sha256_16": sha16(args.spec),
                     "fingerprint": fingerprint(args.spec, root)},
            "netlist": {"path": args.netlist, "sha256_16": sha16(args.netlist),
                        "fingerprint": fingerprint(args.netlist, root)},
            "drc": {"path": args.drc, "sha256_16": sha16(args.drc),
                    "fingerprint": fingerprint(args.drc, root),
                    "parsed": drc_ok, "floating_pins": len(drc_floating)},
            "attrs": {"path": args.attrs, "sha256_16": sha16(args.attrs),
                      "fingerprint": fingerprint(args.attrs, root),
                     "invalid_rows": invalid_attrs},
            "pinmanifest": {"path": args.pinmanifest, "sha256_16": sha16(args.pinmanifest),
                            "fingerprint": fingerprint(args.pinmanifest, root),
                            "used": manifest_ok, "channel": r2_channel},
            "pinmap": {"path": args.pinmap, "sha256_16": sha16(args.pinmap),
                       "fingerprint": fingerprint(args.pinmap, root)},
            "bom": {"path": bom_path, "sha256_16": sha16(bom_path)},
        },
        "results": results,
        "warn": warns,
        "r2_channel": r2_channel,
        "fail_closed_policy": "enabled",
        "blocked_by_missing": blocked,
        "native_nc": {
            "available": False,
            "checked": ["SCH_SourcePin", "ISCH_SourcePinGeometryItem",
                        "ISCH_SourcePrimitiveComponentPinItem"],
            "finding": "源数据层无 NC 读取接口；noConnected 只在画布图元 "
                       "ISCH_PrimitiveComponentPin 上可写/可读，需要活会话，离线闸门取不到",
            "fallback": "spec.ics[*].exempt_pins（每项必须带 reason + ref_doc）",
        },
        "summary": {
            "fail": len(fails),
            "pass": len(results) - len(fails),
            "by_rule": by_rule,
            "violation": len([r for r in fails if r["reason_kind"] == "violation"]),
            "missing_data": len([r for r in fails if r["reason_kind"] == "missing_data"]),
            "missing_attrs": missing,
        },
    }
    with open(args.out + ".json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    lines = ["# G1 判定 · %s" % payload["sample"], "",
             "生成时间：%s" % payload["generated_at"],
             "已实现规则：%s ｜ 预留：%s" % (", ".join(payload["implemented_rules"]), ", ".join(payload["reserved_rules"])), ""]
    if missing:
        lines += ["> **数据缺失（fail-closed）**：" + "，".join(
            "%s(%s)" % (m["ref"], m["mpn"]) for m in missing),
                  "> 这些器件在 attrs.csv 里没有对应行，涉及它们的规则必须报红而不能猜。", ""]
    lines += ["## 失败项：%d 条" % len(fails), ""]
    for r in fails:
        _locs = []
        for d in r["details"]:
            if not isinstance(d, dict):
                continue
            if d.get("ref"):
                _locs.append("%s/%s" % (d.get("ref"), d.get("pin") or "-"))
            else:
                for _k in ("net", "nets", "name", "iface", "floating", "why", "kind"):
                    if d.get(_k):
                        _locs.append("%s=%s" % (_k, d[_k]))
                        break
        loc = "，".join(_locs) or "-"
        lines += ["**[%s] %s**（%s）" % (r["rule"], r["human"], r["reason_kind"]),
                  "",
                  "     位置：%s" % loc,
                  "     依据：%s" % r["basis"],
                  "     改法：%s" % (r["fix"] or "-"), ""]
    if not fails:
        lines += ["（无）", ""]
    if warns:
        lines += ["## 告警：%d 条（不改变判定）" % len(warns), ""]
        for w in warns:
            lines += ["- [%s] %s" % (w["rule"], w["human"])]
        lines.append("")
    lines += ["## 通过项：%d 条" % (len(results) - len(fails)), ""]
    for r in results:
        if r["status"] == "pass":
            lines.append("- [%s] %s" % (r["rule"], r["human"]))
    with open(args.out + ".md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(json.dumps(payload["summary"], ensure_ascii=False))
    for r in fails:
        print("[%s] %s" % (r["rule"], r["human"]))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
