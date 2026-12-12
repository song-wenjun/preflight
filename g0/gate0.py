#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G0 环境闸 · 第一批（只读）+ G0.7 落盘 / G0.8 无并行写盘

每项输出 id / status(pass|fail|skip) / level(pass|warn|fail) /
detail / evidence(原始输出) / remedy。

命令：
  python g0/gate0.py --check [--root <path>] [--expect-root <path>]

退出码：0 = 无 fail；2 = 有 fail。

本脚本只读，不改 g1/ 任何文件，不写工程。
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

CLI_NAMES = ("lceda-pro", "easyeda-pro")
CLI_DIRS = (
    r"D:\lceda-pro",
    r"C:\Program Files\easyeda-pro",
    r"C:\Program Files\lceda-pro",
)

MOJIBAKE_MARKERS = ("鍢夌珛", "瀹嬫枃宄", "宸ョ▼", "鏂囦欢", "鍒涘缓", "閿欒", "鐢靛瓙")

GUARD_REQUIRED = {
    "order_pcb_smt": "下单类",
    "manufacturing_export": "制造导出类",
    "close_user_session": "关闭用户会话类",
    "direct_write_eprj3": "直写 .eprj3 类",
}

# G0.8：工程目录锁。锁文件放 %TEMP%，30 分钟后视为过期可回收。
LOCK_TTL_SECONDS = 30 * 60
LOCK_PREFIX = "preflight-g0-project-"

# 本进程对工程目录的直写记录。G0 全程只 stat/listdir/read，所有设计改动
# 必须经 CLI invoke；任何未来新增的直写都必须先 append 到这里，G0.8 会判 fail。
_DIRECT_WRITES = []


def run(argv, timeout=120):
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout or b"", p.stderr or b""
    except FileNotFoundError:
        return -1, b"", ("not found: %s" % argv[0]).encode()
    except subprocess.TimeoutExpired:
        return -2, b"", b"timeout"


def decode_strict(raw):
    """严格 UTF-8 解码：返回 (text, ok, reason)。"""
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return raw.decode("utf-8", errors="replace"), False, "非 UTF-8 字节：%s" % exc
    bad = [m for m in MOJIBAKE_MARKERS if m in text]
    if "\ufffd" in text:
        return text, False, "含 U+FFFD 替换字符"
    if bad:
        return text, False, "含 GBK 误读特征串：%s" % "、".join(bad)
    return text, True, ""


def find_client():
    """依次找 lceda-pro、easyeda-pro。返回 (path, source)。"""
    for name in CLI_NAMES:
        hit = shutil.which(name)
        if hit:
            return hit, "PATH"
        exe = name + ".exe"
        for d in CLI_DIRS:
            p = os.path.join(d, exe)
            if os.path.exists(p):
                return p, "fixed-dir:" + d
    return None, ""


def first_line(text):
    for ln in text.splitlines():
        if ln.strip():
            return ln.strip()
    return ""


def check_client():
    path, src = find_client()
    item = {"id": "G0.1", "title": "客户端可定位", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": ""}
    if not path:
        item["detail"] = "lceda-pro / easyeda-pro 都不在 PATH，也不在常见安装目录"
        item["remedy"] = "安装嘉立创EDA专业版 ≥4.1.70，或把安装目录加入 PATH"
        return item, None
    rc, out, err = run([path, "--help"])
    text, ok, why = decode_strict(out)
    line = first_line(text)
    m = re.match(r"^(?P<product>.+?)\s+(?P<version>\d+\.\d+\.\d+[\w.\-]*)$", line)
    item["evidence"] = {"path": path, "source": src, "argv": [path, "--help"],
                        "exit": rc, "first_line": line,
                        "stderr": err.decode("utf-8", "replace")[:400],
                        "decode_ok": ok, "decode_why": why}
    if rc != 0 or not m:
        item["detail"] = "命令可执行但首行解析不出产品名+版本：%r" % line
        item["remedy"] = "确认客户端为 Pro 版（--version 不支持，只能解析 --help 首行）"
        return item, None
    info = {"path": path, "product": m.group("product"), "version": m.group("version")}
    item["status"] = "pass"
    item["level"] = "pass"
    item["detail"] = "%s %s（%s）" % (info["product"], info["version"], src)
    return item, info


def check_doctor(client):
    item = {"id": "G0.2", "title": "编辑器在线", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": ""}
    if not client:
        item["status"] = "skip"
        item["detail"] = "未定位到客户端，跳过"
        return item
    rc, out, err = run([client["path"], "doctor"])
    text, ok, why = decode_strict(out)
    item["evidence"] = {"argv": [client["path"], "doctor"], "exit": rc,
                        "stdout": text.strip()[:800],
                        "stderr": err.decode("utf-8", "replace")[:200],
                        "decode_ok": ok, "decode_why": why}
    try:
        env = json.loads(text[text.index("{"):])
    except Exception:
        item["detail"] = "doctor 输出不是可解析 JSON"
        item["remedy"] = "重启编辑器后重试"
        return item
    v = env.get("value") or {}
    connected = v.get("connected")
    match = v.get("versionMatch")
    bridge = v.get("bridgeVersion")
    if not connected:
        item["detail"] = "connected=false，没有运行中的编辑器窗口"
        item["remedy"] = "打开嘉立创EDA专业版，或用 lceda-pro open --headless true 起一个会话"
        return item
    if match is False:
        item["status"] = "pass"
        item["level"] = "warn"
        item["detail"] = ("已连接但版本漂移：bridge=%s，CLI=%s（versionMatch=false，不阻断）"
                          % (bridge, client["version"]))
        item["remedy"] = "建议重启编辑器让两边版本对齐；本次仍继续"
        return item
    item["status"] = "pass"
    item["level"] = "pass"
    item["detail"] = "connected=true，versionMatch=%s，bridge=%s" % (match, bridge)
    return item


def check_mode(client):
    item = {"id": "G0.3", "title": "运行模式", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": ""}
    if not client:
        item["status"] = "skip"
        item["detail"] = "未定位到客户端，跳过"
        return item
    rc, out, err = run([client["path"], "mode", "query"])
    text, ok, why = decode_strict(out)
    item["evidence"] = {"argv": [client["path"], "mode", "query"], "exit": rc,
                        "stdout": text.strip()[:400], "decode_ok": ok}
    try:
        mode = (json.loads(text[text.index("{"):]).get("value") or {}).get("mode")
    except Exception:
        item["detail"] = "mode query 输出不可解析"
        item["remedy"] = "确认客户端版本 ≥4.1.70"
        return item
    if str(mode).upper() == "HALF_OFFLINE":
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = "mode=%s" % mode
        return item
    item["detail"] = "mode=%s，期望 HALF_OFFLINE" % mode
    item["remedy"] = "lceda-pro mode switch --target half_offline（online 模式不可切换）"
    return item


def check_encoding_read(decoded_streams):
    """G0.4a 读入契约：子进程原始字节必须按 UTF-8 严格解码。"""
    item = {"id": "G0.4a", "title": "输出编码·读入契约", "status": "fail", "level": "fail",
            "detail": "", "evidence": {"streams": decoded_streams}, "remedy": ""}
    bad = [s for s in decoded_streams if not s.get("decode_ok", True)]
    if not bad:
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = "%d 条 CLI 输出均按 UTF-8 严格解码通过" % len(decoded_streams)
        return item
    item["detail"] = "；".join("%s: %s" % (b.get("argv"), b.get("decode_why")) for b in bad)
    item["remedy"] = "把终端/管道编码统一为 UTF-8（chcp 65001），不要用本地代码页解码"
    return item


def check_encoding_write():
    """G0.4b 写出契约：本进程 stdout 必须是 UTF-8，否则人话摘要不可信。"""
    enc = (getattr(sys.stdout, "encoding", None) or "").lower()
    ok = enc.startswith("utf-8") or enc in ("utf8", "utf_8", "cp65001")
    item = {"id": "G0.4b", "title": "输出编码·写出契约",
            "status": "pass" if ok else "fail",
            "level": "pass" if ok else "fail",
            "detail": ("stdout encoding=%s" % (enc or "unknown")) if ok else
                      ("stdout encoding=%s，不是 UTF-8，人话摘要会乱码" % (enc or "unknown")),
            "evidence": {"stdout_encoding": enc,
                         "PYTHONIOENCODING": os.environ.get("PYTHONIOENCODING", ""),
                         "locale_preferred": (__import__("locale").getpreferredencoding(False))},
            "remedy": "" if ok else "chcp 65001，或设 PYTHONIOENCODING=utf-8 后重跑"}
    if not ok:
        # stdout 自身不可信：用纯英文走 stderr
        sys.stderr.write("G0.4b FAIL: stdout encoding=%s, expected utf-8\n"
                         % (enc or "unknown"))
        sys.stderr.flush()
    return item


_GATE_SESSIONS = set()   # 本次闸门自己开的会话，G0.9 不计入残留
_WARNS = []              # 不计入判定的告警，最终并入 payload["warn"]


def _warn_item(rule, human, basis, fix, details=None):
    return {"id": rule, "title": "告警", "status": "warn", "level": "warn",
            "detail": human, "evidence": {"details": details or []},
            "remedy": fix, "basis": basis}


def _fresh_session_row(client, sid):
    """现查一次 session list，取该会话的完整对象（不走缓存）。"""
    rc, out, err = run([client["path"], "session", "list"])
    text, ok, why = decode_strict(out)
    try:
        rows = json.loads(text[text.index("{"):]).get("value") or []
    except Exception:
        rows = []
    for r in rows:
        if r.get("sessionId") == sid:
            return r
    return None


def _teardown(client, sid, opened_by_gate, rule):
    """只有 opened_by_gate + origin=cli + headless 三条同时成立才 abort。

    条件焊在这里，调用方传什么都不能绕过；不满足则 close --destroy 并记 warn。
    """
    row = _fresh_session_row(client, sid) or {}
    origin = row.get("origin")
    headless = row.get("headless")
    cond = {"opened_by_gate": bool(opened_by_gate),
            "origin_is_cli": origin == "cli",
            "headless_is_true": headless is True}
    if all(cond.values()):
        run([client["path"], "session", "abort", "--session", sid])
        return {"action": "abort", "removed_from_list": True,
                "conditions": cond, "session": row}
    run([client["path"], "session", "close", "--session", sid, "--destroy"])
    failed = [k for k, v in cond.items() if not v]
    _WARNS.append(_warn_item(
        rule,
        "会话未能从列表移除，可能累积墓碑（不满足 abort 条件：%s）。"
        % "、".join(failed),
        "只有 opened_by_gate=True 且 origin=cli 且 headless=True 时才允许 abort；"
        "否则只能 close --destroy，会话会以 closed 墓碑留在列表里",
        "无需处理；如墓碑累积过多，人工确认 origin 后清理",
        details=[{"sessionId": sid, "origin": origin, "headless": headless,
                  "failed_conditions": failed}]))
    return {"action": "close_destroy", "removed_from_list": False,
            "conditions": cond, "failed_conditions": failed, "session": row}

JS_ROOTS = "return await eda.sys_FileSystem.getProjectsPaths();"


def _invoke_roots(client, sid):
    """在给定会话里跑 getProjectsPaths()，返回 (roots, text, ok, why)。"""
    fd, js_path = tempfile.mkstemp(suffix=".js")
    os.close(fd)
    with open(js_path, "w", encoding="utf-8") as f:
        f.write(JS_ROOTS)
    try:
        rc, out, err = run([client["path"], "invoke", "--session", sid,
                            "--code-file", js_path.replace("\\", "/")], timeout=180)
    finally:
        try:
            os.remove(js_path)
        except OSError:
            pass
    text, ok, why = decode_strict(out)
    try:
        roots = json.loads(text[text.index("{"):])["value"]
    except Exception:
        roots = None
    return roots, text, ok, why


def check_projects_root(client, expect_root):
    """G0.5 三级：复用存活会话 → 开一个临时会话 → 都不可用则 fail。"""
    item = {"id": "G0.5", "title": "工程根", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": ""}
    if not client:
        item["status"] = "skip"
        item["detail"] = "未定位到客户端，跳过"
        return item
    if not expect_root:
        item["status"] = "skip"
        item["detail"] = "未提供期望根（--expect-root 或 spec 里的 project_path）"
        item["remedy"] = "传 --expect-root <工程根目录>"
        return item

    roots = None
    snap = session_list_snapshot(client)
    try:
        rows = json.loads(snap[1][snap[1].index("{"):]).get("value") or []
    except Exception:
        rows = []

    # 一级：复用已有存活会话，绝不新开
    alive = [r for r in rows if r.get("status") == "alive"]
    alive.sort(key=lambda r: 0 if r.get("origin") == "cli" else 1)
    for r in alive:
        sid = r.get("sessionId")
        got_roots, text, ok, why = _invoke_roots(client, sid)
        if got_roots is not None:
            roots = got_roots
            item["evidence"]["reused_session"] = sid
            item["evidence"]["opened_by_gate"] = False
            break

    # 二级：没有存活会话才自己开一个，用完关掉
    if roots is None:
        opened = run([client["path"], "open", "--headless", "true"], timeout=180)
        otext, ook, owhy = decode_strict(opened[1])
        try:
            sid = json.loads(otext[otext.index("{"):]).get("value", {}).get("sessionId")
        except Exception:
            sid = None
        if not sid:
            item["detail"] = "开不起会话读取工程根（open 失败）：%s" % (otext.strip()[:200] or owhy)
            item["evidence"] = {"open_stdout": otext.strip()[:400], "decode_ok": ook}
            item["remedy"] = "手动启动客户端（打开嘉立创EDA专业版窗口）后重跑"
            return item
        _GATE_SESSIONS.add(sid)
        item["evidence"]["opened_by_gate"] = True
        item["evidence"]["sessionId"] = sid
        try:
            got_roots, text, ok, why = _invoke_roots(client, sid)
            roots = got_roots
        finally:
            item["evidence"]["teardown"] = _teardown(client, sid, True, "G0.5")
        if roots is None:
            item["detail"] = "临时会话里 getProjectsPaths() 返回不可解析"
            item["evidence"]["invoke_stdout"] = text.strip()[:400]
            item["remedy"] = "确认编辑器可用后重跑"
            return item
    else:
        text, ok, why = "", True, ""

    def norm(p):
        return str(p or "").replace("\\", "/").rstrip("/").lower()

    want = norm(expect_root)
    got = [norm(r) for r in roots]
    item["evidence"].update({"expected": expect_root, "got": roots,
                             "decode_ok": ok, "gate_sessions": sorted(_GATE_SESSIONS)})
    if want in got:
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = ("工程根包含期望值：%s（%s）"
                          % (expect_root,
                             "复用会话 %s" % item["evidence"].get("reused_session")
                             if item["evidence"].get("reused_session")
                             else "临时会话 %s" % item["evidence"].get("sessionId")))
        return item
    item["detail"] = "期望根 %s 不在 getProjectsPaths() 里" % expect_root
    item["remedy"] = "在编辑器里把 APP_PROJECT_DIR 指到期望根后重启（不要手改磁盘 config.json）"
    return item


_SESSION_CACHE = {}


def session_list_snapshot(client):
    """session list 只取一次；G0.4a 与 G0.9 共用这份原始输出。"""
    if "snap" in _SESSION_CACHE:
        return _SESSION_CACHE["snap"]
    rc, out, err = run([client["path"], "session", "list"])
    text, ok, why = decode_strict(out)
    _SESSION_CACHE["snap"] = (rc, text, ok, why)
    return _SESSION_CACHE["snap"]


def check_sessions(client):
    """G0.9 会话卫生：origin=cli 且 status=alive 的残留即 fail；user 只登记不判罚。"""
    item = {"id": "G0.9", "title": "会话卫生", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": ""}
    if not client:
        item["status"] = "skip"
        item["detail"] = "未定位到客户端，跳过"
        return item

    rc, text, ok, why = session_list_snapshot(client)
    item["evidence"] = {"argv": [client["path"], "session", "list"], "exit": rc,
                        "raw": text.strip()[:4000],
                        "decode_ok": ok, "decode_why": why}
    try:
        rows = json.loads(text[text.index("{"):]).get("value") or []
    except Exception:
        item["detail"] = "session list 输出不可解析"
        item["remedy"] = "确认客户端版本与权限后重试"
        return item

    cli_all = [r for r in rows if r.get("origin") == "cli"]
    cli_alive = [r for r in cli_all if r.get("status") == "alive"]
    cli_closed = [r for r in cli_all if r.get("status") != "alive"]
    user_all = [r for r in rows if r.get("origin") == "user"]
    user_alive = [r for r in user_all if r.get("status") == "alive"]

    item["evidence"]["counts"] = {
        "total": len(rows), "cli": len(cli_all), "cli_alive": len(cli_alive),
        "cli_closed": len(cli_closed), "user": len(user_all),
        "user_alive": len(user_alive)}
    item["evidence"]["cli_sessions"] = [
        {"sessionId": r.get("sessionId"), "renderId": r.get("renderId"),
         "headless": r.get("headless"), "status": r.get("status")} for r in cli_all]
    item["evidence"]["user_sessions"] = [
        {"sessionId": r.get("sessionId"), "renderId": r.get("renderId"),
         "status": r.get("status")} for r in user_all]

    closed_note = ("；已 closed 的 cli 墓碑 %d 条（不占窗口，不算残留）" % len(cli_closed)
                   if cli_closed else "")
    if not cli_alive:
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = ("无 cli 存活会话%s；user 存活窗口 %d 个只登记不判罚"
                          % (closed_note, len(user_alive)))
        return item

    item["detail"] = ("有 %d 个 origin=cli 的存活残留会话%s；user 存活窗口 %d 个不判罚"
                      % (len(cli_alive), closed_note, len(user_alive)))
    item["remedy"] = "；".join("session close --session %s（不带 --destroy）"
                              % r.get("sessionId") for r in cli_alive)
    return item


def _ps_json(script, timeout=60):
    """跑一段 PowerShell，取最后一行 JSON。返回 (data, text, err)。"""
    fd, path = tempfile.mkstemp(suffix=".ps1")
    os.close(fd)
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write(script)
    try:
        rc, out, err = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                            "-File", path], timeout=timeout)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    text = out.decode("utf-8", "replace").strip()
    try:
        return json.loads(text.splitlines()[-1]), text, err.decode("utf-8", "replace")
    except Exception:
        return None, text, err.decode("utf-8", "replace")


PS_TREE = r"""
$procs = @(Get-CimInstance Win32_Process -Filter "Name='lceda-pro.exe'")
$rows = foreach ($p in $procs) {
  $pp = $null
  try { $pp = (Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)").Name } catch {}
  [pscustomobject]@{ pid = $p.ProcessId; ppid = $p.ParentProcessId; parent = $pp }
}
$rows | ConvertTo-Json -Compress
"""


def check_reopen(client):
    """G0.10 可重开：只看根进程的父进程名 + 进程树规模。"""
    item = {"id": "G0.10", "title": "可重开", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": ""}
    data, text, err = _ps_json(PS_TREE)
    item["evidence"] = {
        "ps_stdout": text[:2000], "ps_stderr": err[:400],
        "argv": ["Get-CimInstance Win32_Process -Filter \"Name='lceda-pro.exe'\""]}
    if data is None:
        item["status"] = "warn"
        item["level"] = "warn"
        item["detail"] = ("重开方式不确定：取不到进程信息，"
                          "G6 只能用 session close + open --path，不能靠杀进程")
        item["remedy"] = "确认 PowerShell/CIM 可用后重跑"
        return item
    if isinstance(data, dict):
        data = [data]

    n = len(data)
    roots = [r for r in data if (r.get("parent") or "").lower() != "lceda-pro.exe"]
    root_parents = sorted({(r.get("parent") or "") for r in roots})
    item["evidence"].update({"processes": data, "count": n,
                             "root_parents": root_parents,
                             "main_count": len(roots),
                             "child_count": n - len(roots)})

    if n == 0:
        item["status"] = "warn"
        item["level"] = "warn"
        item["detail"] = ("重开方式不确定：客户端未运行，无从判断父进程；"
                          "G6 只能用 session close + open --path，不能靠杀进程")
        item["remedy"] = "先启动编辑器再做 G0.10"
        return item

    manual = bool(root_parents) and all(p.lower() == "explorer.exe" for p in root_parents)
    if manual and 1 <= len(roots) <= 2 and n <= 30:
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = ("父进程 explorer.exe（手动启动），进程树 %d 个"
                          "（主进程 %d + 子进程 %d）；干净重开 = 退出应用后重新启动，无需杀进程"
                          % (n, len(roots), n - len(roots)))
        return item

    reason = []
    if any(not p for p in root_parents):
        reason.append("主进程的父进程已退出（ParentProcessId 查不到名字），无法判断启动方式")
    elif not manual:
        reason.append("父进程为 %s（非 explorer.exe，可能由守护进程拉起）"
                      % "/".join(root_parents))
    if len(roots) > 2:
        reason.append("主进程 %d 个（多实例）" % len(roots))
    if n > 30:
        reason.append("进程树 %d 个，规模异常" % n)
    item["status"] = "warn"
    item["level"] = "warn"
    item["detail"] = ("重开方式不确定（%s），G6 只能用 session close + open --path，"
                      "不能靠杀进程" % "；".join(reason))
    item["remedy"] = "确认是否由守护进程拉起；G6 不要用杀进程的方式重开"
    return item


def check_guardrails(root):
    item = {"id": "G0.11", "title": "止损表", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": ""}
    path = os.path.join(root, "guardrails.yaml")
    item["evidence"] = {"path": path}
    if not os.path.exists(path):
        item["detail"] = "仓库根缺少 guardrails.yaml"
        item["remedy"] = "从模板恢复 guardrails.yaml"
        return item
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"(?m)^version:\s*(\d+)", text)
    ids = set(re.findall(r"(?m)^\s*-\s*id:\s*(\S+)", text))
    item["evidence"].update({"version": m.group(1) if m else None,
                             "forbid_ids": sorted(ids)})
    missing = [k for k in GUARD_REQUIRED if k not in ids]
    if not m:
        item["detail"] = "缺少 version 字段"
        item["remedy"] = "补 version: 1"
        return item
    if missing:
        item["detail"] = "forbid 未覆盖：%s" % "、".join(
            "%s(%s)" % (k, GUARD_REQUIRED[k]) for k in missing)
        item["remedy"] = "把这四类禁令补进 guardrails.yaml 的 forbid"
        return item
    item["status"] = "pass"
    item["level"] = "pass"
    item["detail"] = "version=%s，forbid 覆盖四类禁令（%d 条）" % (m.group(1), len(ids))
    return item


def derive_project_path(root):
    """从 spec 里取 project_path（第一个能找到的）。G0 不写死路径。"""
    d = os.path.join(root, "spec")
    if not os.path.isdir(d):
        return None
    for f in sorted(os.listdir(d)):
        if not f.endswith(".yaml"):
            continue
        try:
            with open(os.path.join(d, f), "r", encoding="utf-8") as fh:
                t = fh.read()
        except OSError:
            continue
        m = re.search(r'project_path:\s*"([^"]+)"', t)
        if m:
            return m.group(1).replace("\\", "/").rstrip("/")
    return None


def _norm_path(p):
    return str(p or "").replace("\\", "/").rstrip("/").lower()


def check_session_binding(client, project_path):
    """G0.6 会话绑定：open --path 之后该会话 path == projectPath 且 status=alive。

    注意：createProject 不绑会话，session.path 只有 open --path 之后才有值。
    """
    item = {"id": "G0.6", "title": "会话绑定", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": "", "code": None}
    if not client:
        item["status"] = "skip"
        item["detail"] = "未定位到客户端，跳过"
        return item
    if not project_path:
        item["status"] = "skip"
        item["detail"] = "spec 里没有 project_path，无法判定绑定"
        item["remedy"] = "在 spec 里补 project.project_path"
        return item

    opened = run([client["path"], "open", "--path", project_path,
                  "--headless", "true"], timeout=180)
    otext, ook, owhy = decode_strict(opened[1])
    item["evidence"] = {"argv": [client["path"], "open", "--path", project_path,
                                 "--headless", "true"],
                        "open_stdout_raw": otext.strip()[:1200],
                        "decode_ok": ook, "decode_why": owhy}
    try:
        sid = json.loads(otext[otext.index("{"):])["value"]["sessionId"]
    except Exception:
        sid = None
    if not sid:
        item["status"] = "fail"
        item["code"] = "G0_PROJECT_NOT_BOUND"
        item["detail"] = "open --path 未能返回 sessionId，会话未建立绑定"
        item["remedy"] = "确认编辑器可启动且工程路径存在后重跑"
        return item

    _GATE_SESSIONS.add(sid)
    row = _fresh_session_row(client, sid) or {}
    item["evidence"]["session"] = row
    item["evidence"]["expected_path"] = project_path
    item["evidence"]["normalized_expected"] = _norm_path(project_path)
    item["evidence"]["normalized_actual"] = _norm_path(row.get("path"))
    item["evidence"]["teardown"] = _teardown(client, sid, True, "G0.6")

    bound = _norm_path(row.get("path")) == _norm_path(project_path)
    alive = row.get("status") == "alive"
    if bound and alive:
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = ("会话 %s 绑定到 %s，status=alive"
                          % (row.get("sessionId"), row.get("path")))
        return item
    item["status"] = "fail"
    item["code"] = "G0_PROJECT_NOT_BOUND"
    reasons = []
    if not bound:
        reasons.append("path=%r 与 spec.projectPath=%r 不一致" % (row.get("path"), project_path))
    if not alive:
        reasons.append("status=%r（应为 alive）" % row.get("status"))
    item["detail"] = "会话未正确绑定工程：" + "；".join(reasons)
    item["remedy"] = "用 open --path <spec.projectPath> 重开会话；不要用 createProject 的结果当绑定"
    return item


def _invoke_js(client, sid, code, timeout=180):
    """在会话里跑一段 JS，返回 (envelope, raw_text, decode_ok, decode_why)。"""
    fd, js_path = tempfile.mkstemp(suffix=".js")
    os.close(fd)
    with open(js_path, "w", encoding="utf-8") as f:
        f.write(code)
    try:
        rc, out, err = run([client["path"], "invoke", "--session", sid,
                            "--code-file", js_path.replace("\\", "/")], timeout=timeout)
    finally:
        try:
            os.remove(js_path)
        except OSError:
            pass
    text, ok, why = decode_strict(out)
    try:
        env = json.loads(text[text.index("{"):])
    except Exception:
        env = None
    return env, text, ok, why


JS_PERSIST_STATE = r"""
const PP = __PROJECT_PATH__;
const NAME = __PROJECT_NAME__;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// 工程数据是异步加载的：open --path 后要先等 ready，否则 getCurrentProjectInfo 为 null。
let state = "notLoaded";
const deadline = Date.now() + 4000;
while (Date.now() < deadline) {
  state = await eda.dmt_Project.getReadyState(PP);
  if (state === "ready" || state === "failed") break;
  await sleep(250);
}
let cur = null;
if (state === "ready") {
  for (let i = 0; i < 4 && !cur; i++) {
    cur = await eda.dmt_Project.getCurrentProjectInfo() || null;
    if (!cur) await sleep(250);
  }
}
let projectId = cur && cur.uuid;
let projectName = cur && cur.name;
if (!projectId && state === "ready") {
  // 没有焦点文档时兜底：按工程名在工程树里唯一匹配。
  const uuids = await eda.dmt_Project.getAllProjectsUuid() || [];
  const hits = [];
  for (const u of uuids) {
    const info = await eda.dmt_Project.getProjectInfo(u);
    if (info && info.friendlyName === NAME) hits.push(info);
  }
  if (hits.length === 1) {
    projectId = hits[0].uuid;
    projectName = hits[0].name;
  }
}
if (!projectId) {
  return { readyState: state, projectId: null, projectName: null,
           persist: null, reason: "PROJECT_NOT_LOADED" };
}
const persist = await eda.sch_SourceDocument.getPersistState({ projectId: projectId });
return { readyState: state, projectId: projectId, projectName: projectName,
         persist: persist };
"""


def _eprj3_dir(project_path):
    """spec.project_path 可能是 .eprj3 文件，也可能是工程目录。返回工程目录。"""
    p = str(project_path or "").rstrip("/\\")
    if os.path.isdir(p):
        return p
    if os.path.isfile(p) or p.lower().endswith((".eprj3", ".eprj2", ".eprj", ".elib")):
        # 文件不存在时仍按同目录理解（负向场景要报“目录不存在”）
        return os.path.dirname(p)
    return p


def _nearest_existing(path):
    p = os.path.abspath(path)
    while p and not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return p


def _alive_sessions_for(client, project_path):
    """现查一次 session list，返回 (raw_text, matched_rows, alive_count, parsed, ok, why)。"""
    rc, out, err = run([client["path"], "session", "list"])
    text, ok, why = decode_strict(out)
    try:
        rows = json.loads(text[text.index("{"):]).get("value") or []
        parsed = True
    except Exception:
        rows = []
        parsed = False
    want = _norm_path(project_path)
    alive = [r for r in rows if r.get("status") == "alive"]
    matched = [r for r in alive if _norm_path(r.get("path")) == want]
    return text, matched, len(alive), parsed, ok, why


def check_project_on_disk(client, project_path):
    """G0.7 工程已落盘：磁盘清单（硬证据）+ 已打开工程的落盘状态（API 子证）。

    磁盘：spec.project_path 存在，且其目录内含 *.eprj3 清单文件。
    API ：工程已在会话中打开时 getPersistState({projectId}) 必须 ok:true；
          未打开则子证 skip 并注明（它不回答“磁盘上有没有”）。
    """
    item = {"id": "G0.7", "title": "工程已落盘", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": "", "code": None}
    if not project_path:
        item["status"] = "skip"
        item["detail"] = "spec 里没有 project_path，无法判定是否落盘"
        item["remedy"] = "在 spec 的 project 段补 project_path"
        return item

    project_dir = _eprj3_dir(project_path)
    ev = {"projectPath": project_path, "projectDir": project_dir,
          "projectPathExists": os.path.exists(project_path),
          "projectDirExists": os.path.isdir(project_dir),
          "projectPathIsDir": os.path.isdir(project_path),
          "persistState": {"status": "skip", "reason": "未检查"}}
    item["evidence"] = ev

    # ---- ① 磁盘 ----
    if not os.path.isdir(project_dir):
        item["code"] = "G0_PROJECT_NOT_ON_DISK"
        item["detail"] = ("spec.project_path=%s 所在目录不存在（最近的存在路径：%s）"
                          % (project_path, _nearest_existing(project_dir)))
        item["remedy"] = ("确认 spec.project_path 指向真实的 .eprj3 工程（注意盘符/中文路径/"
                          "是否只在云端）；工程不在本地时先在编辑器里保存到本地工程根，"
                          "不要手改磁盘工程")
        return item

    manifests = []
    listing = []
    for name in sorted(os.listdir(project_dir)):
        full = os.path.join(project_dir, name)
        try:
            st = os.stat(full)
        except OSError:
            continue
        listing.append("%s|%d|%d" % (name, st.st_size,
                                     int(st.st_mtime)))
        if (os.path.isfile(full) and name.lower().endswith(".eprj3")):
            manifests.append({"file": name, "bytes": st.st_size})
    ev["manifestFiles"] = manifests
    ev["eprj3FileBytes"] = sum(m["bytes"] for m in manifests)
    ev["dirListing"] = listing

    if not manifests:
        item["code"] = "G0_PROJECT_NOT_ON_DISK"
        item["detail"] = ("工程目录 %s 存在，但目录内没有 *.eprj3 清单文件"
                          % project_dir)
        item["remedy"] = ("在编辑器里打开该工程并保存一次，让客户端生成 .eprj3 清单；"
                          "不要手工伪造清单文件")
        return item
    if not os.path.exists(project_path):
        item["code"] = "G0_PROJECT_NOT_ON_DISK"
        item["detail"] = ("目录内有清单 %s，但 spec.project_path=%s 本身不存在（路径写错？）"
                          % (", ".join(m["file"] for m in manifests), project_path))
        item["remedy"] = "把 spec.project_path 改成实际清单文件的完整路径"
        return item

    ev["diskProof"] = ("%s 存在；清单 %s，共 %d 字节"
                       % (project_path,
                          "、".join("%s(%d)" % (m["file"], m["bytes"]) for m in manifests),
                          ev["eprj3FileBytes"]))

    # ---- ② API（仅对“已打开”的工程有意义）----
    if not client:
        ev["persistState"] = {"status": "skip",
                              "reason": "未定位到客户端，无法判定已打开工程的落盘状态"}
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = (ev["diskProof"] + "；API 子证 skip：未定位到客户端，"
                          "getPersistState 只回答已打开工程的落盘")
        return item

    raw_sessions, matched, alive_n, s_parsed, sok, swhy = _alive_sessions_for(
        client, project_path)
    ev["sessions"] = {"raw": raw_sessions.strip()[:4000], "decode_ok": sok,
                      "decode_why": swhy, "parsed": s_parsed, "aliveCount": alive_n,
                      "matched": [r.get("sessionId") for r in matched]}
    if not s_parsed:
        ev["persistState"] = {
            "status": "skip",
            "reason": "session list 输出不可解析，无法判定工程是否已在会话中打开"}
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = (ev["diskProof"] + "；API 子证 skip：session list 不可解析，"
                          "无法判定是否已打开")
        return item
    if not matched:
        ev["persistState"] = {
            "status": "skip",
            "reason": "工程未在会话中打开（session.path 无匹配且 status=alive）"}
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = (ev["diskProof"] + "；API 子证 skip：工程未在会话中打开"
                          "（getPersistState 查的是“打开着的工程写没写盘”，"
                          "不是“磁盘上有没有”）")
        return item

    row = matched[0]
    sid = row.get("sessionId")
    project_name = os.path.basename(project_dir.rstrip("/\\")) or project_dir
    code = (JS_PERSIST_STATE
            .replace("__PROJECT_PATH__", json.dumps(project_path))
            .replace("__PROJECT_NAME__", json.dumps(project_name)))
    env, text, iok, iwhy = _invoke_js(client, sid, code, timeout=30)
    ps = {
        "status": "fail",
        "sessionId": sid,
        "argv": [client["path"], "invoke", "--session", sid,
                 "--code-file", "<JS_PERSIST_STATE>"],
        "raw": text.strip()[:4000],
        "decode_ok": iok, "decode_why": iwhy,
        "envelope": env,
    }
    ev["persistState"] = ps
    value = env.get("value") if isinstance(env, dict) and env.get("ok") else None
    if isinstance(value, dict):
        ps.update({"readyState": value.get("readyState"),
                   "projectId": value.get("projectId"),
                   "projectName": value.get("projectName"),
                   "value": value.get("persist")})

    if not isinstance(value, dict):
        item["code"] = "G0_PERSIST_UNKNOWN"
        item["detail"] = ("磁盘清单成立，但已打开工程（会话 %s）的 getPersistState 调用失败：%s"
                          % (sid, text.strip()[:300] or iwhy or "无输出"))
        item["remedy"] = ("确认会话 %s 仍存活、invoke 可用后重跑；"
                          "不要根据 invoke 的顶层 ok 判定落盘" % sid)
        return item

    if not value.get("projectId"):
        ps["status"] = "skip"
        ps["reason"] = value.get("reason") or "PROJECT_NOT_LOADED"
        if value.get("readyState") == "failed":
            item["code"] = "G0_PERSIST_UNKNOWN"
            item["detail"] = ("磁盘清单成立，但会话 %s 里工程加载失败（readyState=failed），"
                              "无法查询落盘状态" % sid)
            item["remedy"] = ("在编辑器里重新打开该工程；若持续 failed，检查 .eprj3 清单与"
                              "工程目录完整性（只读核验，不要手改）")
            return item
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = (ev["diskProof"]
                          + "；API 子证 skip：会话 %s 已绑定该路径，但工程数据未就绪"
                            "（readyState=%s），未取得 projectId，未调用 getPersistState"
                          % (sid, value.get("readyState")))
        return item

    inner = value.get("persist")
    if isinstance(inner, dict) and inner.get("ok") is True:
        ps["status"] = "pass"
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = (ev["diskProof"]
                          + "；已打开工程 getPersistState ok:true（会话 %s，projectId=%s）"
                          % (sid, value.get("projectId")))
        return item

    item["code"] = "G0_PERSIST_UNKNOWN"
    item["detail"] = ("磁盘清单成立，但已打开工程的 getPersistState 未成功"
                      "（会话 %s，projectId=%s）：%s"
                      % (sid, value.get("projectId"),
                         json.dumps(inner, ensure_ascii=False)[:300]
                         if inner is not None else (text.strip()[:300] or iwhy or "无输出")))
    item["remedy"] = ("在编辑器里对该工程执行一次保存并等待落盘完成后重跑；"
                      "若持续失败，检查工程目录/%TEMP% 的写权限与磁盘空间，"
                      "并确认没有同步盘在抢占文件")
    return item


def _lock_path_for(project_path):
    key = hashlib.sha1(_norm_path(project_path).encode("utf-8")).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), LOCK_PREFIX + key + ".lock")


def _parse_lock_at(meta):
    try:
        return datetime.fromisoformat(str((meta or {}).get("at")))
    except Exception:
        return None


def _acquire_project_lock(project_path):
    """O_EXCL 建锁；已存在且未过期即视为他人持有，过期（>30 min）可回收一次。"""
    path = _lock_path_for(project_path)
    info = {"lockPath": path, "lockAcquired": False, "lockReleased": False,
            "expiredReclaimed": False, "ttlSeconds": LOCK_TTL_SECONDS,
            "holder": None, "holderAgeSeconds": None, "rawLock": None}
    for _ in (0, 1):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            raw = ""
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    raw = f.read()
            except OSError as exc:
                info["error"] = "读锁失败：%s" % exc
                return info
            try:
                meta = json.loads(raw)
            except Exception:
                meta = {"unparsable": raw.strip()[:500]}
            age = None
            at = _parse_lock_at(meta)
            try:
                age = time.time() - (at.timestamp() if at else os.path.getmtime(path))
            except Exception:
                age = None
            info.update(holder=meta, holderAgeSeconds=(round(age, 1) if age is not None else None),
                        rawLock=raw.strip()[:2000])
            if age is not None and age > LOCK_TTL_SECONDS:
                try:
                    os.remove(path)
                    info["expiredReclaimed"] = True
                    continue
                except OSError as exc:
                    info["error"] = "回收过期锁失败：%s" % exc
                    return info
            return info
        except OSError as exc:
            info["error"] = "建锁失败：%s" % exc
            return info
        content = {"pid": os.getpid(), "at": datetime.now().astimezone().isoformat(timespec="seconds"),
                   "projectPath": project_path, "tool": "preflight/g0/gate0.py",
                   "ttlSeconds": LOCK_TTL_SECONDS}
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(content, f, ensure_ascii=False)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
        except Exception as exc:
            info["error"] = "写锁失败：%s" % exc
            try:
                os.remove(path)
            except OSError:
                pass
            return info
        info.update(lockAcquired=True, content=content)
        return info
    return info


def _release_project_lock(info):
    if not info.get("lockAcquired"):
        return False
    path = info.get("lockPath")
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            meta = json.loads(f.read())
    except Exception:
        meta = None
    if isinstance(meta, dict) and meta.get("pid") not in (None, os.getpid()):
        info["releaseError"] = "锁已易主（pid=%r），不删" % meta.get("pid")
        return False
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        info["releaseError"] = "删锁失败：%s" % exc
        return False
    info["lockReleased"] = True
    return True


def _dir_manifest(dirpath):
    """工程目录文件指纹：relpath -> (bytes, mtime_ns)。"""
    out = {}
    for base, dirs, files in os.walk(dirpath):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(base, name)
            try:
                st = os.stat(full)
            except OSError:
                continue
            rel = os.path.relpath(full, dirpath).replace(os.sep, "/")
            out[rel] = (st.st_size, st.st_mtime_ns)
    return out


def check_write_exclusion(project_path):
    """G0.8 无并行写盘：取 %TEMP% 锁 → 锁窗口内目录零变更 → 释放锁。"""
    item = {"id": "G0.8", "title": "无并行写盘", "status": "fail", "level": "fail",
            "detail": "", "evidence": {}, "remedy": "", "code": None}
    if not project_path:
        item["status"] = "skip"
        item["detail"] = "spec 里没有 project_path，无法对工程目录取锁"
        item["remedy"] = "在 spec 的 project 段补 project_path"
        return item

    project_dir = _eprj3_dir(project_path)
    if not os.path.isdir(project_dir):
        item["status"] = "skip"
        item["detail"] = "工程目录 %s 不存在，无法取锁（G0.7 已判落盘失败）" % project_dir
        item["remedy"] = "先修复 G0.7 的工程路径，再判定并发写盘"
        return item

    lock = _acquire_project_lock(project_path)
    item["evidence"] = dict(lock)
    if not lock["lockAcquired"]:
        holder = lock.get("holder") or {}
        item["code"] = "G0_CONCURRENT_WRITE"
        item["detail"] = ("工程目录锁已被他人持有：pid=%s，时间=%s（%s 秒前），锁文件=%s"
                          % (holder.get("pid"), holder.get("at"),
                             lock.get("holderAgeSeconds"), lock.get("lockPath")))
        item["remedy"] = ("停掉同步盘（OneDrive/坚果云/Resilio 等）、关闭占用该工程的外部编辑器；"
                          "若是另一个 agent 持锁，等它结束；确认无人写盘后可删除锁文件 %s"
                          "（30 分钟自动过期）" % lock.get("lockPath"))
        return item

    window_ms = 200
    before, after = {}, {}
    try:
        before = _dir_manifest(project_dir)
        time.sleep(window_ms / 1000.0)
        after = _dir_manifest(project_dir)
    finally:
        _release_project_lock(lock)
    item["evidence"].update(lock)

    changed = []
    for rel in sorted(set(before) | set(after)):
        if before.get(rel) != after.get(rel):
            changed.append({"file": rel, "before": before.get(rel), "after": after.get(rel)})

    direct = list(_DIRECT_WRITES)
    item["evidence"].update({
        "projectDir": project_dir,
        "windowMs": window_ms,
        "manifestBefore": {"fileCount": len(before),
                           "totalBytes": sum(v[0] for v in before.values())},
        "manifestAfter": {"fileCount": len(after),
                          "totalBytes": sum(v[0] for v in after.values())},
        "concurrentChanges": changed,
        "directWrites": direct,
        "directWriteBasis": ("本进程对工程目录只做 stat/listdir/read；"
                             "所有设计改动必须经 CLI invoke"),
    })

    if direct or changed:
        item["code"] = "G0_CONCURRENT_WRITE"
        bits = []
        if direct:
            bits.append("本进程直写 %d 处" % len(direct))
        if changed:
            bits.append("锁窗口内目录被外部改动 %d 处（%s）"
                        % (len(changed), "、".join(c["file"] for c in changed[:5])))
        item["detail"] = "检测到并行写盘：" + "；".join(bits)
        item["remedy"] = "停掉同步盘/外部编辑器/另一个 agent；磁盘上的工程只读，改动一律经 invoke"
        return item

    item["status"] = "pass"
    item["level"] = "pass"
    item["detail"] = ("锁已取得并释放（%s），%d ms 锁窗口内工程目录 0 处变更；"
                      "本进程直写 .eprj3 目录 0 次（改动一律经 invoke）"
                      % (lock["lockPath"], window_ms))
    return item


def derive_expect_root(root):
    """从 spec 里取 project_path 的目录作为期望根；取不到则 None。"""
    specs = []
    d = os.path.join(root, "spec")
    if os.path.isdir(d):
        specs = [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".yaml")]
    for sp in specs:
        try:
            with open(sp, "r", encoding="utf-8") as f:
                t = f.read()
        except OSError:
            continue
        m = re.search(r'project_path:\s*"([^"]+)"', t)
        if m:
            p = m.group(1).replace("\\", "/").rstrip("/")
            if p.lower().endswith(".eprj3"):
                # .../<root>/<project>/<project>.eprj3 -> <root>
                return os.path.dirname(os.path.dirname(p))
            return os.path.dirname(p)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", required=True,
                    help="跑第一批只读检查")
    ap.add_argument("--root", default=None, help="仓库根，默认脚本上级目录")
    ap.add_argument("--expect-root", default=None, help="期望的工程根目录")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root or REPO_ROOT)
    expect_root = args.expect_root or derive_expect_root(root)

    items = []
    client_item, client = check_client()
    items.append(client_item)
    if client:
        session_list_snapshot(client)   # 供 G0.4a 与 G0.9 共用同一份原始输出

    # 编码闸：先把已采集的 CLI 输出统一过一遍
    streams = []
    for it in items:
        ev = it.get("evidence") or {}
        if "decode_ok" in ev:
            streams.append({"argv": " ".join(ev.get("argv") or []),
                            "decode_ok": ev["decode_ok"],
                            "decode_why": ev.get("decode_why", "")})
    snap = _SESSION_CACHE.get("snap")
    if snap:
        streams.append({"argv": " ".join([client["path"], "session", "list"]),
                        "decode_ok": snap[2], "decode_why": snap[3]})
    enc_item = check_encoding_read(streams)
    items.append(enc_item)
    items.append(check_encoding_write())

    if enc_item["status"] == "fail":
        for it in items:
            if it["id"] not in ("G0.4a", "G0.4b"):
                it["status"] = "skip"
                it["detail"] = "编码前置未通过，本项不采信"
                it["level"] = "fail"
        # 其余项不再执行
    else:
        items.append(check_doctor(client))
        items.append(check_mode(client))
        items.append(check_projects_root(client, expect_root))
        spec_project_path = derive_project_path(root)
        items.append(check_session_binding(client, spec_project_path))
        items.append(check_project_on_disk(client, spec_project_path))
        items.append(check_write_exclusion(spec_project_path))
        items.append(check_sessions(client))
        items.append(check_reopen(client))

    items.append(check_guardrails(root))

    order = {"G0.1": 1, "G0.2": 2, "G0.3": 3, "G0.4a": 4, "G0.4b": 5,
             "G0.5": 6, "G0.6": 7, "G0.7": 8, "G0.8": 9, "G0.9": 10,
             "G0.10": 11, "G0.11": 12}
    items.sort(key=lambda i: order.get(i["id"], 99))

    summary = {"pass": 0, "fail": 0, "skip": 0, "warn": 0}
    for it in items:
        summary[it["status"]] = summary.get(it["status"], 0) + 1
        if it["level"] == "warn" and it["status"] != "warn":
            summary["warn"] += 1
    summary["warn"] += len(_WARNS)

    payload = {
        "gate": "G0",
        "batch": "first-readonly",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": root,
        "expect_root": expect_root,
        "project_path": derive_project_path(root),
        "client": client,
        "items": items,
        "warn": _WARNS,
        "summary": summary,
        "ok": summary.get("fail", 0) == 0,
    }
    os.makedirs(os.path.join(root, "out"), exist_ok=True)
    out_path = os.path.join(root, "out", "g0.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    lines = ["== G0 环境闸（第一批只读）==",
             "  root=%s" % root,
             "  expect_root=%s" % expect_root]
    for it in items:
        mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP", "warn": "WARN"}.get(it["status"], "?")
        lvl = " (%s)" % it["level"] if it["level"] == "warn" else ""
        lines.append("  [%s] %-6s %s%s  — %s"
                     % (it["id"], mark, it["title"], lvl, it["detail"]))
        if it["status"] == "fail" and it["remedy"]:
            lines.append("           remedy: %s" % it["remedy"])
    lines.append("  summary: pass=%d fail=%d skip=%d warn=%d"
                 % (summary["pass"], summary["fail"], summary["skip"], summary["warn"]))
    lines.append("  json: %s" % out_path)

    # 写出契约若已失守，stdout 不可信：整份摘要降级为 ASCII 走 stderr
    if any(it["id"] == "G0.4b" and it["status"] == "fail" for it in items):
        for ln in lines:
            sys.stderr.write(ln.encode("ascii", "backslashreplace").decode("ascii") + "\n")
        sys.stderr.write("  (G0.4b: stdout is not utf-8, summary downgraded to ASCII)\n")
        sys.stderr.flush()
    else:
        try:
            for ln in lines:
                print(ln)
        except UnicodeEncodeError:
            for ln in lines:
                sys.stderr.write(ln.encode("ascii", "backslashreplace").decode("ascii") + "\n")
    return 0 if payload["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
