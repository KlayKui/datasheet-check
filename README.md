# datasheet-check · 用 Codex Skill 查芯片手册、核对接线和驱动

## 我为什么做这个工具

调试新板子时，我最常翻的就是供电、引脚、通信地址和寄存器这几页。刚查完时记得很清楚，过一阵子换块板，又得从几十页 PDF 里找一遍。碰到 BME280 和 BMP280 这样只差一个字母的型号，还得弄清上次记下的参数究竟属于哪一颗。

直接问 Codex 时，我的要求总是那几条，**按完整型号查原厂手册，把页码附上，把芯片规定的值和驱动接口要传的值分开写**。既然每次都要交代一遍，就可以把这套要求保存成一个 Skill。

现在我把常用 PDF 收进**本地手册库**，查过的结论可以连同原页和版本存成笔记。遇到新问题，我调用 **`$datasheet-check`**，让 Codex 按写好的步骤查。需要检查板子时，还能用脚本对照 PCB 网表和驱动代码，找出移植时忘改的地址。

## 试着问一个具体问题

在这个仓库里打开 Codex，提供两份原厂 PDF，再输入下面这句话。

> $datasheet-check 我在 I²C 地址 0x76 收到了应答。板上可能是 BME280，也可能是 BMP280。该读哪个寄存器区分它们？请分别列出原厂手册的页码。

两款芯片都可能在 `0x76` 应答。复位完成后，读取寄存器 `0xD0` 的一个字节，对照下面的预期值。

| 型号 | 预期读回 | 核对的原厂手册 |
|---|---|---|
| BME280 | **0x60** | [Bosch BME280 v1.24，第 27 页](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf#page=27) |
| BMP280 | **0x58** | [Bosch BMP280 v1.26，第 24 页](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf#page=24) |

这是按两份手册整理的回答示例。实际芯片的读值要上板测。若读取失败，先查通信，再判断型号。

## Skill、本地脚本和网页分别做什么？

| 使用场景 | 怎么用 | 能拿到什么 |
|---|---|---|
| 在 Codex 里提问 | [SKILL.md](.agents/skills/datasheet-check/SKILL.md) 告诉 Codex 先核型号和版本，再查原页、选脚本、说明不确定项 | 带页码和适用条件的答复，省去每次重写查阅要求 |
| 有一批 PDF 经常要翻 | [本地网页](.agents/skills/datasheet-check/scripts/library.py) 把手册建成离线索引 | 跨手册搜索、原页跳转、带版本的笔记，以及支持型号的参数卡 |
| 想复查板子和代码 | [核对脚本](.agents/skills/datasheet-check/scripts/verify.cjs) 按明确规则比较网表、芯片参数卡和 C 函数 | 具体网络、调用行、期望值和实际传参。无法判断的项单独列出 |

![本地手册库界面，选择 BME280 后，可以查到地址脚、HAL 参数、ID 寄存器、读回值和各项的原始页码](docs/workbench.png)

## 在自己的工程里使用 Skill

1. 克隆仓库并在 Codex 中打开仓库根目录。也可以将整个 [datasheet-check 文件夹](.agents/skills/datasheet-check) 复制到另一个项目的 `.agents/skills/` 下，保留 scripts 和 agents 子目录。若列表没有更新，重启 Codex。可参考 [Codex Skills 说明](https://developers.openai.com/codex/skills/)。
2. 用 Python 3.10+ 在本仓库执行 `python -m pip install -r requirements.txt` 安装 PDF 检索依赖。运行地址核对示例另需 Node.js 18+。
3. 输入 `$datasheet-check` 选择 Skill，附上允许使用的手册，或指明本地文件位置。要核对接线时，再提供位号、网表和对应的读函数。

也可以先不准备任何 PDF，在本仓库用下面的提示试跑样例。

> $datasheet-check 请运行 node demo.cjs。对照示例工程里的接线.net、错址.c 和正确.c，解释第 3 行的地址定义为什么会影响第 8 行的调用。不要改文件。

**使用范围**　Skill 描述的是查证方法，可以阅读不同型号的资料。本地自动核对只覆盖下文列出的器件、版本和代码写法。命令行和离线网页可以脱离 Codex 单独运行，不需要 API 密钥。使用 Codex 时，请先确认原理图、代码和资料允许共享的范围。

## 一分钟复现地址冲突

安装 Node.js 18 或更高版本，在仓库根目录运行以下命令。演示使用合成网表、两份 C 文件和内置 BME280 参数卡，无需联网、PDF 或开发板。

```sh
node demo.cjs
```

| 输入 | 核对结果 |
|---|---|
| [接线.net](示例工程/接线.net) | U3 的 SDO 接地，7 位地址为 0x76 |
| [错址.c](示例工程/错址.c) | 第 3 行定义 0x77，第 8 行左移后传入 0xEE，接线对应的 STM32F1 HAL 参数为 0xEC |
| [正确.c](示例工程/正确.c) | 第 3 行改为 0x76，第 8 行传入 0xEC，所查静态项相符 |

[STM32F1 HAL_I2C_Mem_Read](https://github.com/STMicroelectronics/stm32f1xx-hal-driver/blob/master/Src/stm32f1xx_hal_i2c.c) 要求将 7 位地址左移一位。请逐个确认自己使用的 API。示例同时验证错误和正确分支，两者都符合预期才返回 0。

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
