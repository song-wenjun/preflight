# G1 判定 · lceda-555-min

生成时间：2026-12-16T18:15:56+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

## 失败项：6 条

**[R2] 有 9 个 IC 引脚悬空：U1 的 2；U1 的 4；U1 的 5；U1 的 6；U1 的 7；U2 的 1；U2 的 2；U2 的 6；U2 的 7。（引脚全集 37 − 网表成员 20 − NC 0 = 悬空 17；DRC 报 0）**（violation）

     位置：U1/2，U1/4，U1/5，U1/6，U1/7，U2/1，U2/2，U2/6，U2/7
     依据：spec.ics[*].required_pins ∩ (manifest 引脚全集 − 网表成员 − 生效 NC)（共检查 16 脚）
     改法：把这些脚接到对应网络，或在原理图里显式标 No-Connect

**[R1] Type-C 的 CC1 没有下拉电阻，主机不会给 5V，整条充电路径不上电。 Type-C 的 CC2 没有下拉电阻，主机不会给 5V，整条充电路径不上电。**（violation）

     位置：J1/CC1，J1/CC2
     依据：spec.interfaces[*].role=sink 要求 CC1/CC2 各一只 5.1k±10% 下拉
     改法：在 CC1/CC2 与 GND 之间各加一只 5.1k 电阻

**[R3] U1 的 TRIG/THRES/DISCH/CONT 全部悬空，没有时基网络，电路不会起振。**（violation）

     位置：floating=['U1.TRIG', 'U1.THRES', 'U1.DISCH', 'U1.CONT']
     依据：§5 R3 要求 RC 共网落在定时脚所在网络上
     改法：把定时脚接出来，并在这些网络上挂时基电阻与电容

**[R4] led_forward 的 path 里指定的 R4 在网表中不存在——设计缺件，这条链路根本没接通。**（violation）

     位置：name=led_forward
     依据：§5 R4：I_min=(V_drive_min−Vf_max)/R ≥ min_ma，I_max=(V_drive_max−Vf_min)/R ≤ max_ma
     改法：调整串联限流电阻或更换驱动方式，使电流落在 window 内

**[R5] BAT_P 到 GND 上一只电容都没有，应 ≥ 1uF——纹波与瞬态全靠电池硬扛。 VBUS 到 GND 上一只电容都没有，应 ≥ 1uF——纹波与瞬态全靠电池硬扛。**（violation）

     位置：net=BAT_P，net=VBUS
     依据：§5 R5：require_decoupling 指定网络上到 GND 的电容总量 ≥ min_uf
     改法：在该网络与 GND 之间补足电容

**[R6] usb_c_in 没有 TVS/ESD 保护：VBUS 直接暴露到连接器，静电会直打座子和芯片。**（violation）

     位置：nets=['VBUS']
     依据：§5 R6：protection.tvs=required 的接口，其电源网络上必须有 class=tvs 的器件
     改法：在接口电源网络与 GND 之间加一只 TVS/ESD

## 告警：1 条（不改变判定）

- [R2] manifest 判为悬空、DRC 未报（可能漏检）：J1-A5、J1-A6、J1-A7、J1-A8、J1-B5、J1-B6、J1-B7、J1-B8、U1-2、U1-4、U1-5、U1-6、U1-7、U2-1、U2-2、U2-6、U2-7

## 通过项：0 条

