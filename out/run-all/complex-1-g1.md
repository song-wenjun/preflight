# G1 判定 · complex-1

生成时间：2026-12-18T20:52:59+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

## 失败项：0 条

（无）

## 告警：1 条（不改变判定）

- [R2] manifest 判为悬空、DRC 未报（可能漏检）：D1-1、U3-4、U4-10、U4-12、U4-13、U4-15、U4-16、U4-17、U4-24、U4-25、U4-26、U4-27、U4-28、U4-29、U4-32、U4-33、U4-34、U4-35、U4-4、U4-5、U4-7、U4-9、U5-3

## 通过项：6 条

- [R2] spec 列出的 51 个 IC 引脚都不悬空（manifest 引脚 176，悬空 23，DRC 报 0，有效 NC 8）。
- [R1] CC1 经 R1 下拉到 GND，5100Ω，符合 5.1k±10%；CC2 经 R2 下拉到 GND，5100Ω，符合 5.1k±10%。
- [R3] spec 没有声明 kind=oscillator 的功能，本条不适用。
- [R4] spec 没有声明 current_budget，本条不适用。
- [R5] VBUS 10uF（C1=10uF）≥ 1uF；BAT_P 11uF（C2=10uF/C4=1uF）≥ 1uF；3V3 11.4uF（C5=1uF/C6=10uF/C7=0.1uF/C9=0.1uF/C10=0.1uF/C11=0.1uF）≥ 1uF。
- [R6] usb_c_in 的 VBUS 上有 TVS（D2）。
