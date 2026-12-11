#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G0.4a 解码器单元测试：固定夹具，结果与运行环境无关。

  a) 纯 ASCII            -> 必须通过
  b) 正常 UTF-8 中文      -> 必须通过
  c) "工程文件格式" 的 GBK 字节 -> 必须判 fail

用法：python g0/test_decode.py    退出码 0=全过，1=有失败
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gate0 import decode_strict  # noqa: E402

CASES = [
    ("a_ascii", "纯 ASCII", b"JLCEDA Pro 4.1.128.eafc08c8", True),
    ("b_utf8_cjk", "正常 UTF-8 中文", "工程文件格式".encode("utf-8"), True),
    ("c_gbk_cjk", "GBK 编码的「工程文件格式」",
     b"\xb9\xa4\xb3\xcc\xce\xc4\xbc\xfe\xb8\xf1\xca\xbd", False),
]


def main():
    failed = 0
    print("== decode_strict 单元测试 ==")
    for name, desc, raw, expect_ok in CASES:
        text, ok, why = decode_strict(raw)
        good = (ok == expect_ok)
        if not good:
            failed += 1
        print("  [%s] %-22s expect_ok=%-5s actual=%-5s %s"
              % ("PASS" if good else "FAIL", name, expect_ok, ok,
                 "" if good else ("reason=" + (why or "-"))))
        print("         bytes=%r" % (raw[:32],))
        print("         decoded=%r" % (text[:40],))
    print("  result: %d/%d" % (len(CASES) - failed, len(CASES)))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
