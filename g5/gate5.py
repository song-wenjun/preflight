#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G5 DRC 复核 · 离线两步（G5.1 采集归集 / G5.2 阈值判定）

输入：samples/<sample>/work 下已导出的 DRC 原始 JSON（递归查找）
  - 原理图：文件名含 drc + sch，形如 [{"type":"warn","rule":"ATTRMATCHCODE",...}]
  - PCB   ：文件名含 drc + pcb，形如 [{"name":"Clearance Error","list":[...]}]
  缺哪一路就对该路记 skip 并注明原因，绝不当 0 处理。

判定：读 spec 的 drc 段（max_hard_errors / allowed_codes / max_warnings）
  hard_errors > max_hard_errors          -> fail G5_DRC_OVER_BUDGET
  error code 不在 allowed_codes 内        -> fail G5_DRC_UNEXPECTED_CODE
  max_warnings 只作预算告警（level=warn），不改变通过与否，避免超出本步判据。

命令：
  python g5/gate5.py --check [--root <path>]

输出：out/g5.json；退出码 0 = 无 fail，2 = 有 fail。
本脚本只读 samples/ 与 spec/，不写工程，不改 g0/ g1/。
"""

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SEVERITIES = ("error", "warning", "info")

# PCB 原始 JSON 没有稳定 code 字段，只有分类路径（category|subcategory）。
# 已知组合登记短码（与 spec.drc.allowed_codes 对齐）；未知组合回退为
# 分类路径的 SNAKE 全名，便于第一时间发现“新 code”。
PCB_CODE_ALIAS = {
    "Clearance Error|Slot Region to Track": "CLEARANCE_SLOT_REGION",
}


# ---------------------------------------------------------------- YAML 子集
# 与 g1/gate.py 的依赖零方案保持一致（本仓库不依赖 PyYAML），复制其子集解析器。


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
        return _Y(f.read()).parse()


# ---------------------------------------------------------------- 通用小工具


def sha16(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except OSError:
        return None


def _rel(path, root):
    return os.path.relpath(path, root).replace("\\", "/")


def _empty_counts():
    return {"error": {}, "warning": {}, "info": {}}


def _bump(counts, severity, code, n=1):
    bucket = counts.setdefault(severity, {})
    bucket[code] = bucket.get(code, 0) + n


def _prim_label(prim):
    if isinstance(prim, str):
        return prim
    if not isinstance(prim, dict):
        return str(prim)
    ref = prim.get("designator")
    name = prim.get("name")
    if ref and name:
        return "%s-%s" % (ref, name)
    if ref:
        return str(ref)
    if name:
        return str(name)
    return str(prim.get("primitiveId") or prim)


def _obj_label(obj):
    if not isinstance(obj, dict):
        return str(obj)
    parts = [obj.get("typeName"), obj.get("suffix")]
    return "".join(str(p) for p in parts if p) or "?"


def _sch_severity(raw):
    t = str(raw or "").strip().lower()
    if t in ("error", "err", "fatal"):
        return "error"
    if t in ("warn", "warning"):
        return "warning"
    if t in ("info", "note", "tip"):
        return "info"
    return "warning"      # 未知类型不吞掉：计入 warning 并在 unknownTypes 里登记


def _pcb_severity(text):
    t = text.lower()
    if "error" in t:
        return "error"
    if "warn" in t:
        return "warning"
    if "info" in t:
        return "info"
    return "error"        # PCB DRC 树默认按硬错误处理，宁可多报


def _pcb_code(path):
    key = "|".join(path)
    if key in PCB_CODE_ALIAS:
        return PCB_CODE_ALIAS[key], "alias:" + key
    derived = re.sub(r"[^A-Z0-9]+", "_", key.upper()).strip("_")
    return derived or "PCB_UNKNOWN", "derived"


# ---------------------------------------------------------------- DRC 解析


def parse_sch(data):
    """原理图 DRC：数组，每项 {type, rule, primitives[]}；一项=一次命中。"""
    if isinstance(data, dict) and isinstance(data.get("value"), list):
        data = data["value"]
    if not isinstance(data, list):
        raise ValueError("原理图 DRC 顶层不是数组（实际 %s）" % type(data).__name__)
    out = []
    for i, ent in enumerate(data):
        if not isinstance(ent, dict):
            raise ValueError("第 %d 项不是对象" % i)
        rule = ent.get("rule")
        if not rule:
            raise ValueError("第 %d 项缺 rule 字段" % i)
        raw_type = ent.get("type")
        prims = ent.get("primitives") or []
        out.append({"severity": _sch_severity(raw_type),
                    "code": str(rule),
                    "objects": [_prim_label(p) for p in prims],
                    "rawType": raw_type})
    return out


def parse_pcb(data):
    """PCB DRC：树 [{name, list:[{name, list:[leaf...], count}]}]；叶子=一次命中。"""
    if isinstance(data, dict) and isinstance(data.get("value"), list):
        data = data["value"]
    if not isinstance(data, list):
        raise ValueError("PCB DRC 顶层不是数组（实际 %s）" % type(data).__name__)
    out = []

    def walk(node, path):
        if not isinstance(node, dict):
            return
        children = node.get("list")
        if isinstance(children, list):
            name = node.get("name")
            sub = path + ([str(name)] if name else [])
            for child in children:
                walk(child, sub)
            return
        if not any(k in node for k in ("errorType", "errorObjType", "errData")):
            return
        text = " ".join(path + [str(node.get("errorType") or ""),
                                str(node.get("errorObjType") or "")])
        code, code_src = _pcb_code(path or [str(node.get("errorType") or "PCB")])
        objs = [x for x in (_obj_label(node.get("obj1")), _obj_label(node.get("obj2"))) if x != "?"]
        out.append({"severity": _pcb_severity(text),
                    "code": code,
                    "codeSource": code_src,
                    "rawPath": "|".join(path),
                    "objects": objs,
                    "rawType": node.get("errorType") or node.get("errorObjType")})

    for root in data:
        walk(root, [])
    return out


# ---------------------------------------------------------------- 采集


def discover_drc_files(work_dir):
    """递归找 work 下的 DRC JSON，按文件名分流 sch / pcb。"""
    found = {"sch": [], "pcb": [], "unclassified": []}
    if not os.path.isdir(work_dir):
        return found
    for base, dirs, files in os.walk(work_dir):
        dirs.sort()
        for name in sorted(files):
            low = name.lower()
            if not low.endswith(".json") or "drc" not in low:
                continue
            full = os.path.join(base, name)
            if "pcb" in low:
                found["pcb"].append(full)
            elif "sch" in low:
                found["sch"].append(full)
            else:
                found["unclassified"].append(full)
    return found


def _collect_route(route, files, root):
    ev = {"status": "skip", "files": [], "errors": [],
          "bySeverity": {"error": 0, "warning": 0, "info": 0},
          "byCode": _empty_counts(), "objectHits": {},
          "violations": [], "unknownTypes": []}
    if not files:
        ev["reason"] = "work 下没有 *drc*%s*.json" % route
        return ev

    ok_any = False
    for path in files:
        item = {"path": _rel(path, root), "sha256_16": sha16(path)}
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            violations = parse_sch(data) if route == "sch" else parse_pcb(data)
        except Exception as exc:
            item["error"] = "%s: %s" % (type(exc).__name__, exc)
            ev["errors"].append(item)
            continue
        ok_any = True
        item["hits"] = len(violations)
        item["bySeverity"] = {"error": 0, "warning": 0, "info": 0}
        item["byCode"] = _empty_counts()
        for v in violations:
            sev = v["severity"]
            code = v["code"]
            ev["bySeverity"][sev] = ev["bySeverity"].get(sev, 0) + 1
            item["bySeverity"][sev] += 1
            _bump(ev["byCode"], sev, code)
            _bump(item["byCode"], sev, code)
            ev["objectHits"][code] = ev["objectHits"].get(code, 0) + len(v["objects"])
            if v.get("rawType"):
                rt = str(v["rawType"])
                if route == "sch" and rt.lower() not in (
                        "error", "err", "fatal", "warn", "warning", "info", "note", "tip"):
                    ev["unknownTypes"].append(rt)
        ev["violations"].extend([dict(v, file=item["path"]) for v in violations])
        ev["files"].append(item)

    if ev["errors"]:
        ev["status"] = "fail"
    elif ok_any:
        ev["status"] = "collected"
    else:
        ev["status"] = "fail"
        ev["reason"] = "文件存在但一个都没解析成功"
    return ev


def _route_brief(route, ev):
    if ev["status"] == "skip":
        return "%s: skip（%s）" % (route, ev.get("reason"))
    if ev["status"] == "fail":
        why = "；".join("%s: %s" % (f.get("path"), f.get("error")) for f in ev["errors"])
        return "%s: FAIL（%s）" % (route, why or ev.get("reason") or "采集失败")
    s = "%s: %d 文件，error %d / warning %d / info %d" % (
        route, len(ev["files"]), ev["bySeverity"]["error"],
        ev["bySeverity"]["warning"], ev["bySeverity"]["info"])
    codes = []
    for sev in SEVERITIES:
        for code, n in sorted(ev["byCode"][sev].items()):
            codes.append("%s×%d" % (code, n))
    if codes:
        s += "（%s）" % "、".join(codes)
    return s


def check_g51(sample, routes):
    item = {"id": "G5.1", "title": "DRC 结果采集与归集",
            "status": "pass", "level": "pass", "detail": "",
            "evidence": {}, "remedy": "", "code": None}
    totals = {"error": 0, "warning": 0, "info": 0}
    for ev in routes.values():
        for sev in SEVERITIES:
            totals[sev] += ev["bySeverity"].get(sev, 0)

    missing = [r for r in ("sch", "pcb") if routes[r]["status"] == "skip"]
    failed = [r for r in ("sch", "pcb") if routes[r]["status"] == "fail"]
    collected = [r for r in ("sch", "pcb") if routes[r]["status"] == "collected"]

    item["evidence"] = {
        "sample": sample,
        "routes": routes,
        "totals": totals,
        "collectedRoutes": collected,
        "missingRoutes": missing,
        "failedRoutes": failed,
    }
    item["detail"] = "；".join(_route_brief(r, routes[r]) for r in ("sch", "pcb"))
    if missing:
        item["detail"] += "；缺失路按 skip 处理，未当作 0"

    if failed:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_DRC_UNREADABLE"
        item["remedy"] = ("重新导出该路 DRC 原始 JSON，确认是完整 JSON（不是 HTML/日志/半截文件）；"
                          "不要手改 samples/ 下的样本")
        return item
    if not collected:
        item["status"] = "skip"
        item["level"] = "skip"
        item["remedy"] = ("把 DRC 原始 JSON 放到 samples/%s/work/ 下："
                          "原理图命名含 drc+sch，PCB 命名含 drc+pcb" % sample)
        return item
    return item


# ---------------------------------------------------------------- 阈值判定


def _spec_drc(spec):
    drc = (spec or {}).get("drc")
    if not isinstance(drc, dict):
        return None
    max_errors = drc.get("max_hard_errors")
    allowed = drc.get("allowed_codes")
    if isinstance(max_errors, bool) or not isinstance(max_errors, int) or max_errors < 0:
        return None
    if not isinstance(allowed, list) or any(not isinstance(c, str) for c in allowed):
        return None
    max_warn = drc.get("max_warnings")
    if max_warn is not None and (isinstance(max_warn, bool) or not isinstance(max_warn, int)
                                 or max_warn < 0):
        return None
    return {"max_hard_errors": max_errors,
            "allowed_codes": allowed,
            "max_warnings": max_warn}


def check_g52(sample, spec_path, spec, routes, spec_ok):
    item = {"id": "G5.2", "title": "DRC 阈值判定",
            "status": "pass", "level": "pass", "detail": "",
            "evidence": {}, "remedy": "", "code": None}

    collected = [r for r in ("sch", "pcb") if routes[r]["status"] == "collected"]
    missing = [r for r in ("sch", "pcb") if routes[r]["status"] == "skip"]
    failed = [r for r in ("sch", "pcb") if routes[r]["status"] == "fail"]

    errors_by_code = {}
    hard = warn = info = 0
    for r in collected:
        ev = routes[r]
        for code, n in ev["byCode"]["error"].items():
            errors_by_code[code] = errors_by_code.get(code, 0) + n
        hard += ev["bySeverity"]["error"]
        warn += ev["bySeverity"]["warning"]
        info += ev["bySeverity"]["info"]

    item["evidence"] = {
        "sample": sample,
        "spec": spec_path,
        "specLoaded": bool(spec_ok),
        "thresholds": _spec_drc(spec),
        "observed": {"hard_errors": hard, "warnings": warn, "infos": info,
                     "errors_by_code": errors_by_code,
                     "routes_used": collected,
                     "routes_missing": missing,
                     "routes_failed": failed},
        "allowed_codes": None,
        "unexpected_codes": [],
    }

    if not collected:
        item["status"] = "skip"
        item["level"] = "skip"
        item["detail"] = "无可用 DRC 数据，无法判定阈值（%s）" % (
            "；".join(_route_brief(r, routes[r]) for r in ("sch", "pcb")))
        item["remedy"] = "先补齐 G5.1 所需的 DRC 原始 JSON"
        return item

    if not spec_ok:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_DRC_SPEC_MISSING"
        item["detail"] = "spec 读取失败：%s" % spec_path
        item["remedy"] = "检查 spec 文件是否存在且为 UTF-8 YAML"
        return item

    th = _spec_drc(spec)
    if th is None:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_DRC_SPEC_MISSING"
        item["detail"] = ("spec 缺 drc 段或字段非法（需要 max_hard_errors ≥ 0、"
                          "allowed_codes 为字符串数组，max_warnings 可选）")
        item["remedy"] = ("在 spec 增加：\n"
                          "drc:\n"
                          "  max_hard_errors: 1\n"
                          "  allowed_codes: [\"CLEARANCE_SLOT_REGION\"]\n"
                          "  max_warnings: 200")
        return item

    allowed = th["allowed_codes"]
    item["evidence"]["allowed_codes"] = allowed
    allowed_set = set(allowed)
    unexpected = sorted(c for c in errors_by_code if c not in allowed_set)
    item["evidence"]["unexpected_codes"] = unexpected

    over = hard > th["max_hard_errors"]
    warn_over = th["max_warnings"] is not None and warn > th["max_warnings"]

    codes_desc = ("、".join("%s×%d" % (c, n) for c, n in sorted(errors_by_code.items()))
                  or "无")
    detail = ("hard_errors %d / max %d；warnings %d%s；error codes：%s"
              % (hard, th["max_hard_errors"], warn,
                 " / max %d" % th["max_warnings"] if th["max_warnings"] is not None else "",
                 codes_desc))
    if missing:
        detail += "；%s 路缺失（skip，未计入）" % "/".join(missing)
    if failed:
        detail += "；%s 路采集失败（未计入）" % "/".join(failed)

    if over:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_DRC_OVER_BUDGET"
        item["detail"] = detail + "；硬错误数超预算"
        if unexpected:
            item["detail"] += "；另有未允许的 error code：%s" % "、".join(unexpected)
        item["remedy"] = ("修掉 DRC 硬错误，或经评审后调整 spec.drc.max_hard_errors"
                          "（不得为过闸而放宽判据）")
        return item

    if unexpected:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_DRC_UNEXPECTED_CODE"
        item["detail"] = detail + "；出现 allowed_codes 之外的 error code：%s" % "、".join(unexpected)
        item["remedy"] = ("确认这些 code 是否可接受：可接受则加入 spec.drc.allowed_codes 并写明理由，"
                          "否则修复对应 DRC 问题")
        return item

    item["detail"] = detail + ("；error code 均在 allowed_codes 内" if errors_by_code
                               else "；未触发 allowed_codes")
    if warn_over:
        item["level"] = "warn"
        item["detail"] += "；warning 数超 max_warnings 预算（仅告警，不改变通过判定）"
    return item


# ---------------------------------------------------------------- 样本装配


def load_specs(root):
    """spec/*.yaml -> {project.name: (path, spec, ok)}"""
    out = {}
    d = os.path.join(root, "spec")
    if not os.path.isdir(d):
        return out
    for name in sorted(os.listdir(d)):
        if not name.endswith(".yaml"):
            continue
        path = os.path.join(d, name)
        try:
            spec = load_spec(path)
            project = (spec or {}).get("project") or {}
            key = project.get("name")
            out[str(key)] = (path, spec, True)
        except Exception:
            out.setdefault("__unreadable__", []).append(path)
    return out


def build_sample(root, sample, spec_map):
    work = os.path.join(root, "samples", sample, "work")
    found = discover_drc_files(work)
    routes = {
        "sch": _collect_route("sch", found["sch"], root),
        "pcb": _collect_route("pcb", found["pcb"], root),
    }
    g51 = check_g51(sample, routes)

    spec_path, spec, spec_ok = spec_map.get(sample, (None, None, False))
    rel_spec = _rel(spec_path, root) if spec_path else None
    g52 = check_g52(sample, rel_spec, spec, routes, spec_ok)

    items = [g51, g52]
    summary = {"pass": 0, "fail": 0, "skip": 0, "warn": 0}
    for it in items:
        summary[it["status"]] = summary.get(it["status"], 0) + 1
        if it["level"] == "warn":
            summary["warn"] += 1
    return {
        "sample": sample,
        "workDir": _rel(work, root),
        "spec": rel_spec,
        "drcFiles": {k: [_rel(p, root) for p in v] for k, v in found.items()},
        "items": items,
        "summary": summary,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", required=True,
                    help="跑 G5 离线 DRC 复核")
    ap.add_argument("--root", default=None, help="仓库根，默认脚本上级目录")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root or REPO_ROOT)
    spec_map = load_specs(root)
    samples_dir = os.path.join(root, "samples")
    names = []
    if os.path.isdir(samples_dir):
        names = sorted(n for n in os.listdir(samples_dir)
                       if os.path.isdir(os.path.join(samples_dir, n)))

    samples = [build_sample(root, n, spec_map) for n in names]

    overall = {"pass": 0, "fail": 0, "skip": 0, "warn": 0}
    for s in samples:
        for k in overall:
            overall[k] += s["summary"].get(k, 0)

    payload = {
        "gate": "G5",
        "version": "1",
        "batch": "offline-g51-g52",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": root,
        "samples": samples,
        "summary": overall,
        "ok": overall.get("fail", 0) == 0,
    }

    os.makedirs(os.path.join(root, "out"), exist_ok=True)
    out_path = os.path.join(root, "out", "g5.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    lines = ["== G5 DRC 复核（G5.1 采集 / G5.2 阈值）==",
             "  root=%s" % root]
    for s in samples:
        lines.append("  [%s]" % s["sample"])
        for it in s["items"]:
            mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP",
                    "warn": "WARN"}.get(it["status"], "?")
            lvl = " (%s)" % it["level"] if it["level"] == "warn" else ""
            lines.append("    [%s] %-4s %s%s  — %s"
                         % (it["id"], mark, it["title"], lvl, it["detail"]))
            if it["status"] == "fail" and it["remedy"]:
                lines.append("             remedy: %s" % it["remedy"])
    lines.append("  summary: pass=%d fail=%d skip=%d warn=%d"
                 % (overall["pass"], overall["fail"], overall["skip"], overall["warn"]))
    lines.append("  json: %s" % out_path)

    try:
        for ln in lines:
            print(ln)
    except UnicodeEncodeError:
        for ln in lines:
            sys.stderr.write(ln.encode("ascii", "backslashreplace").decode("ascii") + "\n")
    return 0 if payload["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
