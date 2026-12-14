#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G5 DRC/PCB 复核 · G5.1–G5.4

G5.1 DRC 采集归集（离线）：samples/<sample>/work 下 DRC 原始 JSON，按 sch/pcb 分开。
G5.2 DRC 阈值判定（离线）：读 spec.drc（max_hard_errors / allowed_codes / max_warnings）。
G5.3 覆铜与板框（live API）：pcb_PrimitivePour.getAll() 每块覆铜必须有非空 net；
     层 11 折线首尾点重合（容差 0.01mm）。
G5.4 pad→net 与网表一致（live API + 离线网表）：component→pads 的 net 与
     samples/<sample>/work 下导出的网表逐个比对。

live 路径只读：open --headless → waitForReady → openDocument → invoke → close --destroy。
min 若没有 PCB 侧数据（0 焊盘/0 覆铜/0 板框）则 G5.3/G5.4 skip 并注明，不当 0 处理。

已知盲区：孤铜不可判，替代路径是 .epcb2 离线几何解析，暂不实现。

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
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SEVERITIES = ("error", "warning", "info")

# PCB 原始 JSON 没有稳定 code 字段，只有分类路径（category|subcategory）。
# 已知组合登记短码（与 spec.drc.allowed_codes 对齐）；未知组合回退为
# 分类路径的 SNAKE 全名，便于第一时间发现“新 code”。
PCB_CODE_ALIAS = {
    "Clearance Error|Slot Region to Track": "CLEARANCE_SLOT_REGION",
}

# G5.3 板框闭合容差。数据/bbox 单位为 mil（doc api 明确），1 mil = 0.0254 mm。
OUTLINE_TOLERANCE_MM = 0.01
MIL_TO_MM = 0.0254

PCB_CLI_NAMES = ("lceda-pro", "easyeda-pro")
PCB_CLI_DIRS = (
    r"D:\lceda-pro",
    r"C:\Program Files\easyeda-pro",
    r"C:\Program Files\lceda-pro",
)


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


# ---------------------------------------------------------------- PCB live 采集


def _run(argv, timeout=180):
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout or b"", p.stderr or b""
    except FileNotFoundError:
        return -1, b"", ("not found: %s" % argv[0]).encode()
    except subprocess.TimeoutExpired:
        return -2, b"", b"timeout"


def _find_client():
    for name in PCB_CLI_NAMES:
        hit = shutil.which(name)
        if hit:
            return hit
        for d in PCB_CLI_DIRS:
            p = os.path.join(d, name + ".exe")
            if os.path.exists(p):
                return p
    return None


def _json_from_stdout(raw):
    text = raw.decode("utf-8", "replace")
    try:
        return json.loads(text[text.index("{"):]), text
    except Exception:
        return None, text


JS_PCB_SNAPSHOT = r"""
const PP = __PROJECT_PATH__;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let state = "notLoaded";
const deadline = Date.now() + 10000;
while (Date.now() < deadline) {
  state = await eda.dmt_Project.getReadyState(PP);
  if (state === "ready" || state === "failed") break;
  await sleep(250);
}
if (state !== "ready") return { ok: false, reason: "getReadyState=" + state };
const treeReady = await eda.dmt_Project.waitForReady(PP, 30000);
if (!treeReady) return { ok: false, reason: "waitForReady=false" };
const boards = await eda.dmt_Board.getAllBoardsInfo() || [];
let pcbUuid = boards[0] && boards[0].pcb && boards[0].pcb.uuid;
if (!pcbUuid) {
  const pcbs = await eda.dmt_Pcb.getAllPcbsInfo() || [];
  pcbUuid = pcbs[0] && pcbs[0].uuid;
}
if (!pcbUuid) {
  return { ok: true, empty: true, reason: "工程内无 PCB 文档",
           pours: [], outlines: [], components: [], padApiCount: 0 };
}
const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
const docReady = tabId ? await eda.dmt_EditorControl.waitForDocumentReady(tabId, 30000) : false;
if (!docReady) return { ok: false, reason: "PCB 文档未就绪", pcbUuid };
const safe = (fn, d = null) => { try { return fn(); } catch (e) { return "ERR:" + String(e); } };

function pointsFromSource(seq) {
  const pts = [];
  if (!Array.isArray(seq)) return pts;
  let i = 0;
  if (typeof seq[0] === "number" && typeof seq[1] === "number") { pts.push([seq[0], seq[1]]); i = 2; }
  while (i < seq.length) {
    const tok = seq[i];
    if (tok === "L") {
      i += 1;
      while (i + 1 < seq.length && typeof seq[i] === "number" && typeof seq[i + 1] === "number") {
        pts.push([seq[i], seq[i + 1]]); i += 2;
        if (typeof seq[i] === "string") break;
      }
    } else if (tok === "ARC") {
      i += 2;
      if (i + 1 < seq.length) { pts.push([seq[i], seq[i + 1]]); i += 2; }
    } else if (typeof tok === "number" && typeof seq[i + 1] === "number") {
      pts.push([tok, seq[i + 1]]); i += 2;
    } else { i += 1; }
  }
  return pts;
}

const pours = (await eda.pcb_PrimitivePour.getAll() || []).map((p) => ({
  id: safe(() => p.getState_PrimitiveId()),
  net: safe(() => p.getState_Net()) || "",
  layer: safe(() => p.getState_Layer()),
  name: safe(() => p.getState_PourName()),
  preserveSilos: safe(() => p.getState_PreserveSilos()),
}));

const polylines = await eda.pcb_PrimitivePolyline.getAll() || [];
const outlines = polylines.filter((p) => safe(() => p.getState_Layer()) === 11).map((p) => {
  const src = safe(() => p.getState_Polygon().getSource());
  const pts = pointsFromSource(src);
  return {
    id: safe(() => p.getState_PrimitiveId()),
    pointCount: pts.length,
    first: pts.length ? pts[0] : null,
    last: pts.length ? pts[pts.length - 1] : null,
    srcPreview: JSON.stringify(src).slice(0, 200),
  };
});

const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const components = comps.map((c) => ({
  designator: safe(() => c.getState_Designator()) || "",
  pads: (safe(() => c.getState_Pads()) || []).map((p) => ({
    id: p.primitiveId, pin: p.padNumber, net: p.net,
  })),
}));

const pads = await eda.pcb_PrimitivePad.getAll() || [];
return { ok: true, pcbUuid, treeReady, pours, outlines, components, padApiCount: pads.length };
"""


def collect_pcb_snapshot(client, project_path):
    """headless 打开样本工程，采集 pour / 板框 / component-pad-net；只读。"""
    res = {"ok": False, "error": None, "value": None, "raw": "",
           "projectPath": project_path, "sessionId": None}
    if not project_path:
        res["error"] = "样本无 .eprj3 工程文件"
        return res
    if not client:
        res["error"] = "未定位到客户端（lceda-pro/easyeda-pro）"
        return res

    # Gate must not touch the live sample: open a staged copy instead.
    # lceda-pro keeps file handles on the opened project until the main process exits,
    # so opening samples/ directly locks them for every later gate.
    import shutil as _shutil
    _src_dir = os.path.dirname(os.path.abspath(project_path))
    _stage_root = tempfile.mkdtemp(prefix="g5-live-")
    _stage_dir = os.path.join(_stage_root, os.path.basename(_src_dir))
    _shutil.copytree(_src_dir, _stage_dir)
    res["sourcePath"] = project_path
    project_path = os.path.join(_stage_dir, os.path.basename(project_path))
    res["projectPath"] = project_path

    fd, js_path = tempfile.mkstemp(suffix=".js")
    os.close(fd)
    with open(js_path, "w", encoding="utf-8") as f:
        f.write(JS_PCB_SNAPSHOT.replace("__PROJECT_PATH__", json.dumps(project_path)))

    sid = None
    try:
        rc, out, err = _run([client, "open", "--path", project_path,
                             "--headless", "true"], 180)
        env, text = _json_from_stdout(out)
        res["raw"] = text[:2000]
        if not isinstance(env, dict) or not env.get("ok"):
            res["error"] = "open 失败：%s" % (text.strip()[:300]
                                              or err.decode("utf-8", "replace")[:300])
            return res
        sid = (env.get("value") or {}).get("sessionId")
        res["sessionId"] = sid
        if not sid:
            res["error"] = "open 未返回 sessionId"
            return res

        rc2, out2, err2 = _run([client, "invoke", "--session", sid,
                                "--code-file", js_path.replace("\\", "/"),
                                "--timeout", "120000"], 180)
        env2, text2 = _json_from_stdout(out2)
        res["raw"] = text2[:6000]
        if not isinstance(env2, dict) or not env2.get("ok"):
            msg = text2.strip()[:300]
            if isinstance(env2, dict) and isinstance(env2.get("error"), dict):
                msg = "%s: %s" % (env2["error"].get("code"), env2["error"].get("message"))
            res["error"] = "invoke 失败：%s" % msg
            return res
        value = env2.get("value") or {}
        res["value"] = value
        if not value.get("ok"):
            res["error"] = "PCB 采集失败：%s" % (value.get("reason") or "未知")
            return res
        res["ok"] = True
        return res
    finally:
        if sid:
            # sid was opened by this function with --headless, so origin=cli + headless=true.
            # abort is the strongest session teardown. NOTE (tested 2026-12-14): neither
            # close --destroy nor abort releases the server-level lock on
            # samples/<sample>/eprj3-intro.md; the lock lives in the lceda-pro server
            # process. run-all therefore takes a verified snapshot before G5.
            _run([client, "session", "abort", "--session", sid], 120)
        try:
            os.remove(js_path)
        except OSError:
            pass
        try:
            _shutil.rmtree(_stage_root, ignore_errors=True)
        except Exception:
            pass


# ---------------------------------------------------------------- G5.3 覆铜/板框


def _norm_net(v):
    return str(v or "").strip().upper()


def _norm_ref(v):
    s = str(v or "").strip().upper().replace(" ", "")
    return s.lstrip("#$")


def _norm_pin(v):
    s = str(v or "").strip().upper()
    if s.isdigit():
        return str(int(s))
    return s


def check_g53(sample, snap):
    item = {"id": "G5.3", "title": "覆铜与板框", "status": "pass", "level": "pass",
            "detail": "", "evidence": {"sample": sample,
                                       "toleranceMm": OUTLINE_TOLERANCE_MM},
            "remedy": "", "code": None}
    if not snap or not snap.get("ok"):
        item["status"] = "skip"
        item["level"] = "skip"
        item["detail"] = "无 PCB 侧数据，skip：%s" % (
            (snap or {}).get("error") or "未采集")
        item["remedy"] = "确认客户端可用且样本 .eprj3 可打开；min 无 PCB 数据属预期 skip"
        item["evidence"]["probe"] = {"ok": False, "error": (snap or {}).get("error"),
                                     "projectPath": (snap or {}).get("projectPath")}
        return item

    value = snap.get("value") or {}
    pours = value.get("pours") or []
    raw_outlines = value.get("outlines") or []
    item["evidence"].update({
        "projectPath": snap.get("projectPath"),
        "pcbUuid": value.get("pcbUuid"),
        "padApiCount": value.get("padApiCount"),
        "treeReady": value.get("treeReady"),
        "probeRaw": (snap.get("raw") or "")[:3000],
    })

    if not pours and not raw_outlines:
        item["status"] = "skip"
        item["level"] = "skip"
        item["detail"] = "PCB 侧无覆铜/板框数据（0 pour / 0 outline），skip"
        item["remedy"] = "该样本没有可判的 PCB 覆铜/板框；若预期有，检查 pcb/*.epcb2"
        item["evidence"]["pours"] = []
        item["evidence"]["outlines"] = []
        return item

    outlines = []
    for o in raw_outlines:
        first, last = o.get("first"), o.get("last")
        gap_mil = None
        if (isinstance(first, list) and isinstance(last, list)
                and len(first) >= 2 and len(last) >= 2):
            gap_mil = ((first[0] - last[0]) ** 2 + (first[1] - last[1]) ** 2) ** 0.5
        gap_mm = gap_mil * MIL_TO_MM if gap_mil is not None else None
        row = dict(o)
        row["gapMil"] = round(gap_mil, 4) if gap_mil is not None else None
        row["gapMm"] = round(gap_mm, 5) if gap_mm is not None else None
        row["closed"] = (gap_mm is not None
                         and gap_mm <= OUTLINE_TOLERANCE_MM + 1e-9)
        outlines.append(row)

    empty = [p for p in pours if not _norm_net(p.get("net"))]
    open_ = [o for o in outlines if not o["closed"]]
    item["evidence"].update({"pours": pours, "emptyNetPours": empty,
                             "outlines": outlines,
                             "outlineCount": len(outlines)})

    if empty:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_POUR_NO_NET"
        desc = "、".join("%s(%s/L%s)" % (p.get("id"), p.get("name"), p.get("layer"))
                        for p in empty)
        item["detail"] = "有 %d/%d 块覆铜 net 为空：%s" % (len(empty), len(pours), desc)
        if open_:
            item["detail"] += "；另有 %d 条板框未闭合" % len(open_)
        item["remedy"] = "给覆铜指定网络后重建覆铜；无网络覆铜不允许过闸"
        return item

    if not outlines:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_OUTLINE_OPEN"
        item["detail"] = "层 11 无板框折线，无法证明板框闭合"
        item["remedy"] = "在 Board Outline 层（11）补闭合板框折线后重跑"
        return item

    if open_:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_OUTLINE_OPEN"
        desc = "、".join("%s(gap=%smm)" % (o.get("id"), o.get("gapMm")) for o in open_)
        item["detail"] = ("%d 条板框折线未闭合（容差 %.2fmm）：%s"
                          % (len(open_), OUTLINE_TOLERANCE_MM, desc))
        item["remedy"] = "闭合 Board Outline 层（11）折线，首尾点差需 ≤0.01mm"
        return item

    item["detail"] = ("覆铜 %d 块，net 均非空；板框 %d 条，闭合（容差 %.2fmm）"
                      % (len(pours), len(outlines), OUTLINE_TOLERANCE_MM))
    return item


# ---------------------------------------------------------------- G5.4 pad→net


def parse_netlist(path):
    """Protel 2.0 网表：'(' 后一行是 net，条目 token 为 REF-PIN。"""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    pins, duplicates, nets = {}, [], set()
    i = 0
    while i < len(lines):
        if lines[i].strip() != "(":
            i += 1
            continue
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j >= len(lines):
            break
        net = _norm_net(lines[j])
        nets.add(net)
        i = j + 1
        while i < len(lines) and lines[i].strip() != ")":
            tok = lines[i].strip().split()
            if tok and "-" in tok[0]:
                ref, pin = tok[0].split("-", 1)
                key = (_norm_ref(ref), _norm_pin(pin))
                if key in pins and pins[key] != net:
                    duplicates.append({"ref": key[0], "pin": key[1],
                                       "nets": [pins[key], net]})
                pins[key] = net
            i += 1
    return {"path": path, "pins": pins, "nets": sorted(nets),
            "duplicates": duplicates, "lineCount": len(lines)}


def find_netlist(work_dir):
    candidates = []
    if os.path.isdir(work_dir):
        for base, dirs, names in os.walk(work_dir):
            dirs.sort()
            for n in sorted(names):
                if n.lower().endswith(".net"):
                    candidates.append(os.path.join(base, n))
    best = None
    for p in candidates:
        try:
            parsed = parse_netlist(p)
        except Exception:
            continue
        if best is None or len(parsed["pins"]) > len(best[1]["pins"]):
            best = (p, parsed)
    return (best[0], best[1], candidates) if best else (None, None, candidates)


def check_g54(sample, snap, netlist_path, netlist, candidates, root):
    item = {"id": "G5.4", "title": "pad→net 与网表一致",
            "status": "pass", "level": "pass", "detail": "",
            "evidence": {"sample": sample}, "remedy": "", "code": None}
    if not snap or not snap.get("ok"):
        item["status"] = "skip"
        item["level"] = "skip"
        item["detail"] = "无 PCB 侧数据，skip：%s" % (
            (snap or {}).get("error") or "未采集")
        item["remedy"] = "确认客户端可用且样本 .eprj3 可打开；min 无 PCB 数据属预期 skip"
        return item

    value = snap.get("value") or {}
    components = value.get("components") or []
    pad_count = sum(len(c.get("pads") or []) for c in components)
    item["evidence"]["pcb"] = {
        "components": len(components),
        "pads": pad_count,
        "padApiCount": value.get("padApiCount"),
        "projectPath": snap.get("projectPath"),
        "pcbUuid": value.get("pcbUuid"),
    }
    if pad_count == 0:
        item["status"] = "skip"
        item["level"] = "skip"
        item["detail"] = "PCB 侧 0 焊盘（无 PCB 数据），skip"
        item["remedy"] = "若该样本应有 PCB，检查 pcb/*.epcb2 是否为空"
        return item
    if not netlist_path or not netlist:
        item["status"] = "skip"
        item["level"] = "skip"
        item["detail"] = "samples/%s/work 下无可用 *.net 网表，skip" % sample
        item["remedy"] = "把导出的 Protel 网表放到 samples/%s/work/ 下" % sample
        item["evidence"]["netlistCandidates"] = [_rel(p, root) for p in candidates]
        return item

    pcb = {}
    dup_pads = []
    for c in components:
        ref = _norm_ref(c.get("designator"))
        for p in c.get("pads") or []:
            pin = _norm_pin(p.get("pin"))
            if not ref or not pin:
                continue
            key = (ref, pin)
            net = _norm_net(p.get("net"))
            if key in pcb and pcb[key] != net:
                dup_pads.append({"ref": ref, "pin": pin, "nets": [pcb[key], net]})
            pcb[key] = net

    net_pins = netlist["pins"]
    missing = sorted(k for k in net_pins if k not in pcb)
    diffs = sorted((k, net_pins[k], pcb[k]) for k in net_pins
                   if k in pcb and pcb[k] != net_pins[k])
    pcb_only = sorted(k for k, v in pcb.items() if v and k not in net_pins)
    netlist_dups = netlist.get("duplicates") or []

    mismatches = []
    for k in missing:
        mismatches.append({"kind": "missing_on_pcb", "ref": k[0], "pin": k[1],
                           "netlist": net_pins[k], "pcb": None})
    for k, want, got in diffs:
        mismatches.append({"kind": "net_mismatch", "ref": k[0], "pin": k[1],
                           "netlist": want, "pcb": got})
    for d in netlist_dups:
        mismatches.append({"kind": "netlist_duplicate", "ref": d["ref"],
                           "pin": d["pin"], "netlist": "/".join(d["nets"]),
                           "pcb": None})
    for d in dup_pads:
        mismatches.append({"kind": "pcb_duplicate_pad", "ref": d["ref"],
                           "pin": d["pin"], "netlist": None,
                           "pcb": "/".join(d["nets"])})

    item["evidence"].update({
        "netlist": {
            "path": _rel(netlist_path, root),
            "pins": len(net_pins),
            "nets": len(netlist.get("nets") or []),
            "candidates": [_rel(p, root) for p in candidates],
        },
        "normalization": {
            "net": "strip + upper",
            "ref": "strip + upper + 去 #/$ 前缀",
            "pin": "strip + upper；纯数字去前导零",
        },
        "mappedPins": len(pcb),
        "counts": {
            "missingOnPcb": len(missing),
            "netMismatch": len(diffs),
            "pcbOnly": len(pcb_only),
            "netlistDuplicates": len(netlist_dups),
            "pcbDuplicatePads": len(dup_pads),
        },
        "mismatches": mismatches[:200],
        "pcbOnly": [{"ref": k[0], "pin": k[1], "net": pcb[k]} for k in pcb_only[:200]],
    })

    if mismatches:
        item["status"] = "fail"
        item["level"] = "fail"
        item["code"] = "G5_PCB_NETLIST_MISMATCH"
        head = "；".join(
            "%s-%s netlist=%s pcb=%s" % (m["ref"], m["pin"], m["netlist"], m["pcb"])
            for m in mismatches[:10])
        item["detail"] = ("网表 %d 个连接中 %d 个与 PCB 不一致（缺 %d / 网名差 %d）：%s%s"
                          % (len(net_pins), len(mismatches), len(missing), len(diffs),
                             head, "…" if len(mismatches) > 10 else ""))
        item["remedy"] = ("按网表修正 PCB 网络（导入变更/重新布线）；"
                          "不要手改 .eprj3 磁盘文件")
        return item

    item["detail"] = ("网表 %d 个连接与 PCB 完全一致（%d 器件 / %d 焊盘，"
                      "mapped %d）；PCB 独有非空连接 %d"
                      % (len(net_pins), len(components), pad_count, len(pcb),
                         len(pcb_only)))
    return item


# ---------------------------------------------------------------- 样本装配


def _sample_project_path(root, sample, spec):
    p = os.path.join(root, "samples", sample, sample + ".eprj3")
    if os.path.exists(p):
        return p
    proj = (spec or {}).get("project") or {}
    sp = proj.get("project_path")
    if sp:
        p2 = str(sp).replace("/", os.sep)
        if os.path.exists(p2):
            return p2
    return None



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


def build_sample(root, sample, spec_map, client):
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

    project_path = _sample_project_path(root, sample, spec)
    snap = collect_pcb_snapshot(client, project_path)
    netlist_path, netlist, netlist_candidates = find_netlist(work)
    g53 = check_g53(sample, snap)
    g54 = check_g54(sample, snap, netlist_path, netlist, netlist_candidates, root)

    items = [g51, g52, g53, g54]
    summary = {"pass": 0, "fail": 0, "skip": 0, "warn": 0}
    for it in items:
        summary[it["status"]] = summary.get(it["status"], 0) + 1
        if it["level"] == "warn":
            summary["warn"] += 1
    return {
        "sample": sample,
        "workDir": _rel(work, root),
        "spec": rel_spec,
        "pcbProject": _rel(project_path, root) if project_path else None,
        "pcbProbe": {"ok": bool(snap.get("ok")), "error": snap.get("error"),
                     "sessionId": snap.get("sessionId")},
        "netlist": _rel(netlist_path, root) if netlist_path else None,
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
    client = _find_client()
    samples_dir = os.path.join(root, "samples")
    names = []
    if os.path.isdir(samples_dir):
        names = sorted(n for n in os.listdir(samples_dir)
                       if os.path.isdir(os.path.join(samples_dir, n)))

    samples = [build_sample(root, n, spec_map, client) for n in names]

    overall = {"pass": 0, "fail": 0, "skip": 0, "warn": 0}
    for s in samples:
        for k in overall:
            overall[k] += s["summary"].get(k, 0)

    payload = {
        "gate": "G5",
        "version": "1",
        "batch": "drc+pcb-g51-g54",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": root,
        "client": client,
        "samples": samples,
        "summary": overall,
        "ok": overall.get("fail", 0) == 0,
    }

    os.makedirs(os.path.join(root, "out"), exist_ok=True)
    out_path = os.path.join(root, "out", "g5.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    lines = ["== G5 DRC/PCB 复核（G5.1–G5.4）==",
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
