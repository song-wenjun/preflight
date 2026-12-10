# G1 判定 · 03-del-C1

生成时间：2026-12-09T21:52:04+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

## 失败项：2 条

**[R3] 没有时基元件：spec 声明的 C1 在网表中不存在。**（violation）

     位置：-
     依据：§5 R3：timing_parts 指定的时基件必须存在于网表
     改法：补上时基电阻/电容

**[R4] led_forward 在最坏情况下根本不导通：U1.OUT=1.50V < Vf_max=2.40V，LED 一点电流都没有（不只是偏暗）。**（violation）

     位置：None/None
     依据：§5 R4：I_min=(V_drive_min−Vf_max)/R ≥ min_ma，I_max=(V_drive_max−Vf_min)/R ≤ max_ma
     改法：调整串联限流电阻或更换驱动方式，使电流落在 window 内

## 通过项：4 条

- [R2] spec 列出的 16 个 IC 引脚都不在 DRC 悬空列表里（DRC 悬空脚共 0 个，有效豁免 0 个）。
- [R1] CC1 经 R8 下拉到 GND，5100Ω，符合 5.1k±10%；CC2 经 R9 下拉到 GND，5100Ω，符合 5.1k±10%。
- [R5] BAT_P 10.2uF（C5=10uF/C6=0.1uF/C7=0.1uF）≥ 1uF；VBUS 10.1uF（C3=10uF/C4=0.1uF）≥ 1uF。
- [R6] usb_c_in 的 VBUS 上有 TVS（D4）。
