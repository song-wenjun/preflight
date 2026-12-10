#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出 pin_manifest：{ref, lcsc, pins:[{num,name}]}

在线阶段跑一次，离线判定（R2）用；今天只导出，不改 R2。

两条通道：
  1) 画布：sch_PrimitiveComponent.getAll() 遍历当前页器件（需图页已激活）
  2) 源数据：按 BOM 的 ref 逐个 sch_SourcePrimitiveComponent.get(designator)
     再 sch_SourcePin.getGeometry —— 不依赖画布激活，作为兜底

用法：
  python g1/export_pins.py --sample lceda-555-breath \
      --project samples/lceda-555-breath/lceda-555-breath.eprj3

产物：
  out/pin_manifest-<sample>.json (+ .sha256)
"""

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.environ.get("LCEDA_BIN", r"D:\lceda-pro\lceda-pro.exe")

JS_READY = r"""
const p = await eda.dmt_Project.getCurrentProjectInfo().catch(() => null);
return (p && p.uuid) ? p.uuid : null;
"""

JS_CANVAS = r"""
const out = { editor_version: null, parts: [], pages: [], errors: [], dup: [], via: 'canvas' };
const proj = await eda.dmt_Project.getCurrentProjectInfo().catch(() => null);
if (!proj || !proj.uuid) { out.errors.push('no current project'); return out; }
const schs = await eda.dmt_Schematic.getAllSchematicsInfo();
const byUuid = {};
(schs || []).forEach(s => { byUuid[s.uuid] = s.name; });
const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
const g = (o, n) => { const f = o['getState_' + n]; return typeof f === 'function' ? f.call(o) : o[n]; };
const seen = {};
for (const pg of (pages || [])) {
  const schName = byUuid[pg.parentSchematicUuid] || null;
  const tabId = await eda.dmt_EditorControl.openDocument(pg.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(tabId, 15000).catch(() => false);
  let comps = null, lastErr = null;
  for (let i = 0; i < 5 && !comps; i++) {
    try { comps = await eda.sch_PrimitiveComponent.getAll(); }
    catch (e) { lastErr = e.message; await new Promise(r => setTimeout(r, 800)); }
  }
  if (!comps) { out.errors.push('getAll failed on ' + schName + '/' + pg.name + ': ' + lastErr); continue; }
  out.pages.push({ schematic: schName, page: pg.name, components: comps.length });
  for (const c of comps) {
    if (g(c, 'componentType') !== 'part') continue;
    const ref = g(c, 'designator');
    if (!ref) continue;
    if (seen[ref]) { out.dup.push(ref); continue; }
    seen[ref] = true;
    const geo = await eda.sch_SourcePin.getGeometry({
      projectId: proj.uuid, schematicName: schName, pageName: pg.name,
      primitiveId: g(c, 'primitiveId')
    });
    out.parts.push({
      ref: ref, lcsc: g(c, 'supplierId') || '',
      pins: geo.ok ? geo.value.map(p => ({ num: p.pinNumber, name: p.pinName })) : []
    });
    if (!geo.ok) out.errors.push(ref + ': ' + JSON.stringify(geo.error));
  }
}
out.parts.sort((a, b) => a.ref.localeCompare(b.ref, 'en'));
out.editor_version = eda.sys_Environment.getEditorCurrentVersion
  ? eda.sys_Environment.getEditorCurrentVersion() : null;
return out;
"""

JS_SOURCE = r"""
const refs = __REFS__;
const out = { editor_version: null, parts: [], errors: [], via: 'source', pages: [] };
const proj = await eda.dmt_Project.getCurrentProjectInfo().catch(() => null);
if (!proj || !proj.uuid) { out.errors.push('no current project'); return out; }
const schs = await eda.dmt_Schematic.getAllSchematicsInfo();
const byUuid = {};
(schs || []).forEach(s => { byUuid[s.uuid] = s.name; });
const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo() || [];
out.pages = pages.map(p => ({ schematic: byUuid[p.parentSchematicUuid] || null, page: p.name }));
for (const r of refs) {
  let hit = null;
  for (const pg of pages) {
    const schName = byUuid[pg.parentSchematicUuid];
    const got = await eda.sch_SourcePrimitiveComponent.get({
      projectId: proj.uuid, schematicName: schName, pageName: pg.name,
      designator: r.ref
    }).catch(() => null);
    if (!got || !got.ok) continue;
    hit = { schName: schName, pageName: pg.name, pid: got.value.primitiveId };
    break;
  }
  if (!hit) { out.errors.push(r.ref + ': source get 未命中任何图页'); continue; }
  const geo = await eda.sch_SourcePin.getGeometry({
    projectId: proj.uuid, schematicName: hit.schName, pageName: hit.pageName,
    primitiveId: hit.pid
  });
  out.parts.push({
    ref: r.ref, lcsc: r.lcsc || '',
    pins: geo.ok ? geo.value.map(p => ({ num: p.pinNumber, name: p.pinName })) : []
  });
  if (!geo.ok) out.errors.push(r.ref + ': ' + JSON.stringify(geo.error));
}
out.parts.sort((a, b) => a.ref.localeCompare(b.ref, 'en'));
out.editor_version = eda.sys_Environment.getEditorCurrentVersion
  ? eda.sys_Environment.getEditorCurrentVersion() : null;
return out;
"""


def run(argv):
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def envelope(stdout):
    text = (stdout or "").strip()
    i = text.find("{")
    if i < 0:
        raise RuntimeError("非 JSON 输出：%r" % text[:300])
    return json.loads(text[i:])


def wait_project(sid, tries=10, interval=1.5):
    path = os.path.join(tempfile.gettempdir(), "pin_ready.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write(JS_READY)
    for _ in range(tries):
        time.sleep(interval)
        r = run([CLI, "invoke", "--session", sid, "--code-file",
                 path.replace("\\", "/")])
        try:
            env = envelope(r.stdout)
        except Exception:
            continue
        if env.get("ok") and env.get("value"):
            return env["value"]
    return None


def invoke_js(sid, js_text, tmpdir, tag):
    path = os.path.join(tmpdir, tag + ".js")
    with open(path, "w", encoding="utf-8") as f:
        f.write(js_text)
    inv = run([CLI, "invoke", "--session", sid, "--code-file",
               path.replace("\\", "/"), "--timeout", "600000"])
    env = envelope(inv.stdout)
    if not env.get("ok"):
        raise RuntimeError("invoke %s 失败：%s" % (tag, env.get("error")))
    return env["value"]


def load_bom_refs(path):
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("ref"):
                rows.append({"ref": r["ref"].strip(), "lcsc": (r.get("lcsc") or "").strip()})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--bom", default=None, help="源数据兜底时用的 ref 清单，默认 out/<sample>.bom.csv")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    project = args.project
    if not os.path.isabs(project):
        project = os.path.join(REPO_ROOT, project)
    project = os.path.abspath(project).replace("\\", "/")
    out_path = args.out or os.path.join(REPO_ROOT, "out",
                                        "pin_manifest-%s.json" % args.sample)
    bom_path = args.bom
    if not bom_path:
        for cand in ("%s.bom.csv" % args.sample,
                     "%s.bom.csv" % args.sample.replace("lceda-555-", ""),
                     "%s.bom.csv" % args.sample.replace("lceda-", "")):
            p = os.path.join(REPO_ROOT, "out", cand)
            if os.path.exists(p):
                bom_path = p
                break

    opened = run([CLI, "open", "--path", project, "--headless", "true"])
    env = envelope(opened.stdout)
    if not env.get("ok"):
        print("open 失败：", env.get("error"), file=sys.stderr)
        return 2
    sid = env["value"]["sessionId"]
    tmpdir = tempfile.mkdtemp(prefix="pins-")
    try:
        if not wait_project(sid):
            print("工程未就绪（等待超时）", file=sys.stderr)
            return 4
        data = invoke_js(sid, JS_CANVAS, tmpdir, "canvas")
        if not data.get("parts"):
            print("画布通道拿不到器件，转源数据兜底：%s"
                  % "; ".join(data.get("errors") or [])[:200], file=sys.stderr)
            refs = load_bom_refs(bom_path)
            js = JS_SOURCE.replace("__REFS__", json.dumps(refs, ensure_ascii=False))
            data = invoke_js(sid, js, tmpdir, "source")
    finally:
        run([CLI, "session", "close", "--session", sid, "--destroy"])

    manifest = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "editor_version": data.get("editor_version"),
        "cli_version": env.get("value", {}).get("bridgeVersion"),
        "sample": args.sample,
        "project": project,
        "via": data.get("via"),
        "pages": data.get("pages", []),
        "parts": data.get("parts", []),
        "errors": data.get("errors", []),
        "duplicate_refs": data.get("dup", []),
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    digest = hashlib.sha256(open(out_path, "rb").read()).hexdigest()
    with open(out_path + ".sha256", "w", encoding="utf-8") as f:
        f.write("%s  %s\n" % (digest, os.path.basename(out_path)))

    pins = sum(len(p["pins"]) for p in manifest["parts"])
    print(json.dumps({"sample": args.sample, "via": manifest["via"],
                      "parts": len(manifest["parts"]), "pins": pins,
                      "out": out_path, "sha256": digest,
                      "errors": len(manifest["errors"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
