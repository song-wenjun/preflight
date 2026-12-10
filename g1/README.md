# g1 · 意图闸实现

代码在本机开发目录，首次提交时同步至此：

- `gate.py` — R1–R6 判定 + `--selftest`
- `mutation_test.py` — 8 例变异套件（7 注入 + 1 恒等）

判定输入（五件）：

```
导出网表(.net) + BOM + data/attrs.csv + data/pinmap.csv + pin_manifest.json（待实现）
```

输出契约见 `docs/gates/G1.md` §6。
