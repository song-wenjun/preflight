#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G0 环境闸 · 第一批（只读）

六项检查，每项输出 id / status(pass|fail|skip) / level(pass|warn|fail) /
detail / evidence(原始输出) / remedy。

命令：
  python g0/gate0.py --check [--root <path>] [--expect-root <path>]

退出码：0 = 无 fail；2 = 有 fail。

本脚本只读，不改 g1/ 任何文件，不写工程。
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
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


def check_projects_root(client, expect_root):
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

    opened = run([client["path"], "open", "--headless", "true"], timeout=180)
    text = opened[1].decode("utf-8", "replace")
    try:
        env = json.loads(text[text.index("{"):])
        sid = (env.get("value") or {}).get("sessionId")
    except Exception:
        sid = None
    if not sid:
        item["detail"] = "无法开会话读取工程根（open 失败）"
        item["evidence"] = {"open_stdout": text.strip()[:400]}
        item["remedy"] = "确认编辑器可启动后重试"
        return item

    js = "return await eda.sys_FileSystem.getProjectsPaths();"
    fd, js_path = tempfile.mkstemp(suffix=".js")
    os.close(fd)
    with open(js_path, "w", encoding="utf-8") as f:
        f.write(js)
    try:
        rc, out, err = run([client["path"], "invoke", "--session", sid,
                            "--code-file", js_path.replace("\\", "/")], timeout=180)
    finally:
        run([client["path"], "session", "close", "--session", sid, "--destroy"])
    itext, ok, why = decode_strict(out)
    item["evidence"] = {"invoke_stdout": itext.strip()[:800], "decode_ok": ok}
    try:
        roots = json.loads(itext[itext.index("{"):])["value"]
    except Exception:
        item["detail"] = "getProjectsPaths() 返回不可解析"
        item["remedy"] = "换一个可用的编辑器会话重试"
        return item

    def norm(p):
        p = str(p or "").replace("\\", "/").rstrip("/")
        return p.lower()

    want = norm(expect_root)
    got = [norm(r) for r in roots]
    if want in got:
        item["status"] = "pass"
        item["level"] = "pass"
        item["detail"] = "工程根包含期望值：%s" % expect_root
        item["evidence"]["expected"] = expect_root
        item["evidence"]["got"] = roots
        return item
    item["detail"] = "期望根 %s 不在 getProjectsPaths() 里" % expect_root
    item["evidence"]["expected"] = expect_root
    item["evidence"]["got"] = roots
    item["remedy"] = "在编辑器里把 APP_PROJECT_DIR 指到期望根后重启（不要手改磁盘 config.json）"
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

    # 编码闸：先把已采集的 CLI 输出统一过一遍
    streams = []
    for it in items:
        ev = it.get("evidence") or {}
        if "decode_ok" in ev:
            streams.append({"argv": " ".join(ev.get("argv") or []),
                            "decode_ok": ev["decode_ok"],
                            "decode_why": ev.get("decode_why", "")})
    enc_item = check_encoding_read(streams)
    items.append(enc_item)
    items.append(check_encoding_write())

    if enc_item["status"] == "fail":
        for it in items:
            if it["id"] not in ("G0.4a", "G0.4b"):
                it["status"] = "skip"
                it["detail"] = "编码前置未通过，本项不采信"
                it["level"] = "fail"
        # G0.2/0.3/0.5 不再执行
    else:
        items.append(check_doctor(client))
        items.append(check_mode(client))
        items.append(check_projects_root(client, expect_root))

    items.append(check_guardrails(root))

    order = {"G0.1": 1, "G0.2": 2, "G0.3": 3, "G0.4a": 4, "G0.4b": 5, "G0.5": 6, "G0.11": 7}
    items.sort(key=lambda i: order.get(i["id"], 99))

    summary = {"pass": 0, "fail": 0, "skip": 0, "warn": 0}
    for it in items:
        summary[it["status"]] = summary.get(it["status"], 0) + 1
        if it["status"] == "pass" and it["level"] == "warn":
            summary["warn"] += 1

    payload = {
        "gate": "G0",
        "batch": "first-readonly",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": root,
        "expect_root": expect_root,
        "client": client,
        "items": items,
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
        mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}.get(it["status"], "?")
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
