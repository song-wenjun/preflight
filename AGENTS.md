# 工作区守则

完整版见 `AGENTS-preflight.md`，机器可读版见 `guardrails.yaml`。任何 agent 动手前先读这两份。

## 三条底线（无条件，不必询问，也不许执行）

1. **不下单、不导出制造文件、不付费**：PCB/SMT 下单、Gerber、制造 BOM、贴装坐标、钢网、装配图一律禁止。
2. **不关用户自己开的编辑器会话**（`origin:user`）；只关自己 `open` 出来的，`--destroy` 仅限自己的 headless 会话。
3. **不绕过 EDA 直接改磁盘上的 `.eprj3`**；改动一律经 `invoke`。

## 完成判定

网表导出成功 + DRC 跑过一次 + journal 已写。达到即停，不自行延伸。

## 改代码前

先过 `python g1/gate.py --selftest`。规则改动的副作用会污染已有的通过记录，是最难查的退化。
