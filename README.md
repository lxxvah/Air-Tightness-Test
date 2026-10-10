# Air Tightness Test

气密性测试上位机 — 兼容 **JJG692-2010 气密性测试仪**（串口）与 **WhaleTeq BPA700**（USB / SDK）两种设备。

## 功能

- **单次测试** — 设置目标压力、稳压时间、合格阈值，一键执行完整流程
- **批量测试** — 多压力档循环，自动统计合格率，跨轮次连续曲线
- **数据记录** — 结果 CSV + 日志 LOG 自动保存，实时写盘不丢数据
- **设备管理** — 自动识别（BPA700 优先 / 串口回退）、手动连接、模拟模式
- **BPA700 专属** — BPA 校准补偿、量测时间独立控制、内部自动稳压提示

## 支持的设备

| 设备 | 连接方式 | 泄漏测试 API | 备注 |
|---|---|---|---|
| 原气密性测试仪 | 串口 (CH340 等) | 6 字节命令帧 | 保留原协议 |
| WhaleTeq BPA700 | USB (官方 DLL) | `BPARunLeakageTest` | 需官方 SDK |

程序启动后点击 **「设备 → 自动识别并连接」**：

- 探测到 BPA700 → 加载 BPA700 界面（BPA校准 / 目标压力 / 量测时间 / 稳压时间 / 合格阈值）
- 探测不到 BPA700 → 走串口扫描（目标压力 / 稳压时间 / 合格阈值 / 袖带类型）

两种界面互不干涉，自动切换。

## 运行

    pip install -r requirements.txt
    python main.py

## 使用

1. **连接设备** — 菜单「设备 → 自动识别并连接」
2. **单次测试** — 设置参数 → 点击「开始测试」
3. **批量测试** — 点击「批量测试」→ 添加压力档 → 开始批量
4. **查看记录** — 菜单「文件 → 打开测试结果 / 打开测试日志」

## 目录结构

    nibp_tester/
    ├── main.py                  入口
    ├── core/                    业务核心
    │   ├── config.py            全局配置
    │   ├── serial_worker.py     串口协议
    │   ├── bpa700_worker.py     BPA700 适配
    │   ├── device_manager.py    设备自动识别
    │   ├── simulator.py         模拟设备
    │   └── report_manager.py    CSV / LOG 输出
    ├── ui/                      界面
    │   ├── main_window.py       主窗口
    │   ├── pressure_chart.py    实时曲线
    │   ├── batch_test_dialog.py 批量测试
    │   ├── batch_runner.py      批量执行器
    │   ├── serial_dialog.py     串口对话框
    │   └── about_dialog.py      关于
    ├── sdk/BPA700/              官方 SDK（DLL + 封装）
    └── tools/                   打包 / 自检脚本

## 输出

程序目录下自动创建：

- `Test_Results/` — 测试结果 CSV（utf-8-sig，Excel 无乱码）
- `Test_Logs/` — 运行日志 LOG

## 配置

### 串口设备

修改 `core/config.py`：

    SERIAL_DEFAULTS = {
        "port": "COM19",       # 改成实际串口号
        "baudrate": 115200,    # 改成实际波特率
    }

    DEVICE_IDENTIFICATION = {
        "SIMULATOR_VID": 0x1A86,
        "SIMULATOR_PID": 0x7523,
        ...
    }

### BPA700

1. 把官方 SDK 的 `BPA700x64.dll`（64 位）放到 `sdk/BPA700/`
2. 确认 `sdk/BPA700/BPA700.py` 存在（官方 SDK 提供）
3. 首次运行前建议跑一次自检：

       python tools/check_bpa700.py

### BPA700 参数说明

| 界面字段 | 传给 SDK | 说明 |
|---|---|---|
| BPA校准 | `calibrationRate` | 勾选后用于扣除 BPA700 自身泄漏率；不勾则传 0.0 |
| 目标压力 | `pressure` | 20 ~ 400 mmHg |
| 量测时间 | `time` | 1 ~ 999 秒 |
| 稳压时间 | — | BPA700 内部自动稳压，界面显示为只读提示 |
| 合格阈值 | 软件侧判定 | 漏气率 < 阈值 → 合格 |

其他可调参数（配色、协议、超时、日志 flush 间隔、停止命令）也在 `core/config.py` 集中管理。

## 依赖

- Python 3.10+
- PySide6
- pyserial
- WhaleTeq BPA700 SDK（仅 BPA700 模式需要）

## 作者

得鹿梦鱼 · [项目地址](https://github.com/LXXVAH/Air-Tightness-Test)
