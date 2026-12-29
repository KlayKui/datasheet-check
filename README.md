# datasheet-check ｜ 芯片手册核对助手

换一块传感器，手册写的是 7 位地址，驱动接口接收的可能是左移后的值。把 PDF、PCB 网表和读 ID 的 C 函数放在一起核对，能直接看到哪条网络、哪一行代码和哪一页手册需要回看。

可以单独使用命令行工具，也可以让 Codex 调用仓库中的 [Skill](.agents/skills/datasheet-check/SKILL.md)。脚本在本机运行，不需要 API 密钥。核对结果来自明确规则，AI 适合整理问题和解释证据。接入外部 AI 前请确认资料的可共享范围。

## 一分钟复现地址冲突

安装 Node.js 18 或更高版本，在仓库根目录运行以下命令。演示使用合成网表、两份 C 文件和内置 BME280 参数卡，无需联网、PDF 或开发板。

```sh
node demo.cjs
```

| 输入 | 核对结果 |
|---|---|
| [接线.net](示例工程/接线.net) | U3 的 SDO 接地，7 位地址为 0x76 |
| [错址.c](示例工程/错址.c) | 第 8 行调用传入 0xEE，接线对应的 STM32F1 HAL 参数为 0xEC |
| [正确.c](示例工程/正确.c) | 第 8 行传入 0xEC，所查静态项相符 |

这里的 HAL 调用要求将 7 位地址左移一位。请逐个确认自己使用的 API。示例同时验证错误和正确分支，两者都符合预期才返回 0。

## 核对自己的文件

在仓库根目录执行。准备与参数卡匹配的原厂 PDF，例如 [Bosch BME280](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf)。原厂链接可能已更新，版本不符时仍可搜索，自动核对会停止。

```sh
node .agents/skills/datasheet-check/scripts/verify.cjs bst-bme280-ds002.pdf U3 示例工程/接线.net 示例工程/错址.c
```

把位号、网表和 C 文件换成自己的，末尾可再加实际读到的十六进制字节或 NACK。支持 Protel2 括号网表和含 ref,pin,net 的简单 CSV。退出码 0 表示所查静态项相符，1 表示输入或版本错误，2 表示发现冲突，3 表示需要人工核对。

自动读 ID 核对限于 [参数卡](.agents/skills/datasheet-check/scripts/profiles.json) 对应版本的 BME280、BMP280 和 LIS3DH，以及能解析的 STM32F1 HAL I²C 读法。复杂宏、不同封装、重映射、上拉电阻和实物焊接需要另行确认。

## 建立可搜索的本地手册库

安装 Python 3.10+，将自己的 PDF 放入工作目录下的 `原厂手册` 文件夹。扫描件可能需要 OCR。

```sh
python -m pip install -r requirements.txt
python .agents/skills/datasheet-check/scripts/library.py --root . --open
```

浏览器打开本地 HTML，可按关键词翻查原页。PDF 版本变化时，旧笔记会被隔离。生成的 HTML、缓存和核对报告可能带有全文与路径，请留在本机。单独查询时也可运行以下命令。

```sh
python .agents/skills/datasheet-check/scripts/lookup.py search bst-bme280-ds002.pdf -k "chip identification"
```

## 可选的 PCB 与固件复核

支持部分嘉立创专业版 SQLite 工程和 Keil STM32F1 标准外设库工程。先关闭工程并保留备份。按自己的网络名和源码创建 project.json。板文件和工程相对清单定位，C 文件与头文件相对 Keil 工程目录定位。多目标或多 PCB 时另填 target、pcb_title。

```json
{
  "board": "board.eprj",
  "controller": "U1",
  "projects": ["fw/app.uvprojx"],
  "groups": {"src/i2c.c": ["CLOCK", "DATA"]},
  "inspect": ["inc/i2c.h"],
  "signals": [["inc/i2c.h","SCL","CLOCK"],["inc/i2c.h","SDA","DATA"]],
  "watch_returns": ["IIC_Wait_Ack"]
}
```

```sh
python .agents/skills/datasheet-check/scripts/project_check.py project.json --out 输出
```

读报告时先看 GPIO 集合，再逐线检查信号方向。未处理返回值等提示是回看源码的线索。脚本不会执行工程、烧录固件或测量真实波形。清单仅示意格式，仓库不含私人 PCB 和固件。

## 回归测试

```sh
node tests/check.cjs
python -B tests/project_test.py
python -B tests/library_test.py
python -B tests/compile.py
```

最后一项另需 GCC，使用主机上的模拟 HAL 验证三个型号各两档地址的 C 探测函数。
