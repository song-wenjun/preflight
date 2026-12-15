# G1 判定 · 04-del-R9

生成时间：2026-12-15T16:59:24+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

## 失败项：1 条

**[R1] CC2 挂在网络 N_CC2 上，但该网络与 GND 之间没有电阻，起不到下拉作用。**（violation）

     位置：J1/CC2
     依据：spec.interfaces[*].role=sink 要求 CC1/CC2 各一只 5.1k±10% 下拉
     改法：在 CC1/CC2 与 GND 之间各加一只 5.1k 电阻

## 通过项：5 条

- [R2] DRC 单通道：spec 列出的 16 个 IC 引脚都不在悬空列表里（DRC 悬空脚 0 个）。
- [R3] 时基共网 N_TRIG 落在定时脚网络 N_CONT/N_DIS/N_TRIG 上，R(R1/R2)/C(C1) 齐备。
- [R4] led_forward 1.40–5.58mA ∈ [1.0, 15.0]（BAT_P (R4 -> D1 -> Q1 drain; Q1 gate driven by U1.OUT)）。
- [R5] BAT_P 10.2uF（C5=10uF/C6=0.1uF/C7=0.1uF）≥ 1uF；VBUS 10.1uF（C3=10uF/C4=0.1uF）≥ 1uF。
- [R6] usb_c_in 的 VBUS 上有 TVS（D4）。
