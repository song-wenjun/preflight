# 温湿度小夜灯（complex-1）

工程：`D:\preflight-repo\matrix\work\complex-1\complex-1.eprj3`
工具：嘉立创EDA专业版 lceda-pro 4.1.128，CLI 驱动，半离线模式。

## 功能与电源树

- USB-C 5V 输入，CC1/CC2 各 5.1k 下拉。
- TP4056 线性充电，R3=2kΩ，充电电流约 600mA。
- 1S 18650 电池座（BH-18650-B1BA002，C2988620）供电，电池座丝印 左“+”/右“−”；原理图按 **pin2=BAT_P、pin1=BAT_N** 连接。
- 电池保护：DW01A + FS8205A 低边保护，R9/R10=1kΩ，C3=100nF。
- ME6211C33 LDO，3.3V 给 ESP32-C3-MINI-1、OLED、SHT30、WS2812C。
- 两个轻触按键：IO4=亮度减、IO5=亮度加，按下接地，固件开内部上拉。
- 0.96 寸 128×64 I2C OLED（HS96L03W2C03，C5248080）与 SHT30-DIS-B（C77361）共用 I2C：IO6=SDA、IO7=SCL，R4/R5=4.7k 上拉。
- WS2812C-2020-V6 夜灯：IO3 → R8=330Ω → DI，3.3V 供电，C10=100nF。
- 调试/烧录：6-pin 2.54mm 排针（3V3、GND、TXD、RXD、EN、BOOT）；EN 10k 上拉 + 1uF，BOOT/IO9 10k 上拉。
- 3V3 电源与 GND 做顶层/底层覆铜，GND 在顶层和底层各一块实心覆铜。

## 器件与立创 C 号

| 位号 | 器件 | 立创 C 号 | 说明 |
|---|---|---|---|
| J1 | TYPE-C-31-M-12 | C165948 | USB-C 16P 母座，仅充电 |
| U1 | TP4056-42-ESOP8 | C16581 | 1A 线性锂电充电 |
| U2 | DW01A | C2927799 | 单节锂电保护 |
| Q1 | FS8205A | C16052 | 双 N 沟道低边保护 |
| U3 | ME6211C33M5G-N | C82942 | 3.3V/500mA LDO |
| U4 | ESP32-C3-MINI-1-N4 | C2838502 | 主控模组 |
| U5 | SHT30-DIS-B2.5KS | C77361 | 温湿度传感器 |
| U6 | HS96L03W2C03 | C5248080 | 0.96 寸 I2C OLED |
| D1 | WS2812C-2020-V6 | C55109522 | 3.3V 可寻址 RGB |
| BT1 | BH-18650-B1BA002 | C2988620 | 卧式 SMT 18650 电池座 |
| J2 | PZ254V-11-06P | C492405 | 6P 2.54mm 排针 |
| SW1/SW2 | TS-1187A-B-A-B | C318884 | 5.1×5.1 轻触开关 |
| R1/R2 | 0603WAF5101T5E | C23186 | 5.1kΩ，CC 下拉 |
| R3 | 0603WAF2001T5E | C22975 | 2kΩ，PROG |
| R4/R5 | 0603WAF4701T5E | C23162 | 4.7kΩ，I2C 上拉 |
| R6/R7/R11 | 0603WAF1002T5E | C25804 | 10kΩ，上拉 |
| R8 | 0603WAF3300T5E | C23138 | 330Ω，WS2812 DI 串联 |
| R9/R10 | 0603WAF1001T5E | C21190 | 1kΩ，DW01A VCC/CSI |
| C1/C2/C6 | CL21A106KAYNNNE | C15850 | 10uF/25V，0805 |
| C4/C5/C8 | CL10A105KB8NNNC | C15849 | 1uF/50V，0603 |
| C3/C7/C9/C10/C11 | CC0603KRX7R9BB104 | C14663 | 100nF/50V，0603 |

板上所有器件均来自立创商城系统库并带 C 号。18650 电芯由用户自备，不在板上。

## 连接要点（网表回读）

- TP4056：BAT→BAT_P；VCC/CE→VBUS；GND/EP→GND；TEMP→GND；PROG→R3→GND；CHRG#/STDBY# 明确 NC。
- DW01A：VDD 经 R9 到 BAT_P，CSI 经 R10 到 GND，VSS 接 BAT_N；OD→Q1 G1，OC→Q1 G2；Q1 S1→BAT_N，S2→GND，两个 D 脚共接。
- 电池座：pin1（−）→BAT_N，pin2（+）→BAT_P。
- SHT30：ADDR→GND，nRESET→3V3，ALERT 明确 NC，R/VSS/EPAD→GND。
- OLED：GND→GND，VCC→3V3，SCL→I2C_SCL，SDA→I2C_SDA。
- UART：IO20→程序口引脚 4（RXD），IO21→程序口引脚 3（TXD）；EN 接程序口 5，IO9 接程序口 6。

## 当前验证结果

- 原理图：35 个器件，网表回读通过；关键引脚网络与预期一致；未使用引脚用 NC 标记。
- PCB：35 个器件，顶层/底层 GND 覆铜 2 块；飞线 0。
- PCB 尺寸：4000×2800 mil（约 101.6×71.1 mm）。
- DRC：**未通过，剩余 7 条 Safe Spacing**。均为自动布线后走线与 OLED 排针/电池座封装槽区过近；飞线为 0，电气网表连通。没有继续手工改线，原因是 30 分钟时限已到；这版原理图/网表/封装已完成，但 PCB 需要先清理这 7 条间距违规再送厂。
- 未导出 Gerber、制造 BOM、贴装文件，未下单。

## 文件

- 工程：`complex-1.eprj3`
- 原理图源：`sch/Schematic1/P1.esch2`
- PCB 源：`pcb/PCB1.epcb2`
- 脚本与回读记录：`work/scripts/`、`work/*.json`
- 最新 PCB 截图：`work/shots/pcb-final.png`
