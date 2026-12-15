# G1 判定 · 07-del-BAT_P-pin

生成时间：2026-12-15T17:06:56+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

## 失败项：1 条

**[R2] 有 1 个 IC 引脚悬空：U1 的 8。（DRC 单通道：报了 1 个悬空脚）**（violation）

     位置：U1/8
     依据：spec.ics[*].required_pins ∩ DRC CHECKFLOATPIN，扣除有效 exempt_pins（共检查 16 脚）
     改法：把这些脚接到对应网络，或在原理图里显式标 No-Connect

## 通过项：5 条

- [R1] CC1 经 R8 下拉到 GND，5100Ω，符合 5.1k±10%；CC2 经 R9 下拉到 GND，5100Ω，符合 5.1k±10%。
- [R3] 时基共网 N_TRIG 落在定时脚网络 N_CONT/N_DIS/N_TRIG 上，R(R1/R2)/C(C1) 齐备。
- [R4] led_forward 1.40–5.58mA ∈ [1.0, 15.0]（BAT_P (R4 -> D1 -> Q1 drain; Q1 gate driven by U1.OUT)）。
- [R5] BAT_P 10.2uF（C5=10uF/C6=0.1uF/C7=0.1uF）≥ 1uF；VBUS 10.1uF（C3=10uF/C4=0.1uF）≥ 1uF。
- [R6] usb_c_in 的 VBUS 上有 TVS（D4）。
