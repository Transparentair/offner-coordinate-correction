# Offner 项目交接

整理日期 2026-12-07。独立工作目录 `C:\DEV\Offner`。

## 当前基线

以 **Offner Desktop v2.0.4** 的已交付源码包为基线。v2.0.2 是原独立桌面路线，v2.0.3 加入 Zemax Grid Sag 导出，v2.0.4 将截线十字线隔离在截线页。Offner Studio v2.1.1 已废弃。

## 从这里开始

| 路径 | 用途 |
|---|---|
| `src/desktop/app.py` | Windows 桌面应用入口。在 `src` 安装 `desktop/requirements.txt` 的依赖后运行 `python desktop/app.py`。 |
| `src/desktop/使用说明.md` | 操作、构建、Grid Sag 导入及数据含义。 |
| `src/desktop/tracing.py`、`formats.py`、`grid_sag.py` | 坐标映射、测量文件解析、Zemax 网格矢高导出。后两个文件也位于 `src/desktop/`。 |
| `src/normalized_ret/OffnerPixelTrace.ZPL` | Zemax 顺序模式追迹宏。 |
| `src/launchOffnerIntegrated.m` | MATLAB 版入口。 |
| `releases/` | 已验收的 v2.0.4 Windows x64 ZIP 和 SHA-256 文件。整包解压，运行 `Offner.exe`。 |
| `cases/261201/` | 球面波工况完整输入副本，包含 ZMX、DAT、截图和玻璃目录。 |
| `docs/` | 261201 诊断、S10 图解、追迹对照和 Grid Sag 精度验收。 |

## 最近工程结论

`cases/261201/1米dat/33333.dat` 的 107 mm 缩径可用 S10 回焦面作为 RET 重现。回焦落点对主镜位置多值，原任务的 100% 覆盖率不足以证明坐标正确。S5 主镜兼 STOP，S9 作 RET 的模型对照恢复到约 1016 mm。S9 正式使用前需验证实机相机瞳像、方向和口径。原任务的 Zemax 结果 CSV 未随案例提供。详见 `docs/Offner_261201_球面波坐标校正诊断.md`。

Grid Sag 导出前须区分表面矢高与 OPD，并核对 mm、局部 XY、正号、名义基底和通光区。详见 `docs/Offner_Grid_Sag_导入与精度验收报告.md`。

## 验证与维护

从 `src` 运行 `python -m unittest discover -s desktop -p test_grid_sag.py` 和 `python test_normalized_ret_macro.py`。完整 GUI 回归用 `desktop/app.py --self-test`，参数依次为原测量 DAT、配套正向网格结果 CSV 及输出 JSON。261201 副本没有原任务 CSV，需重新追迹后才能用该案例运行完整回归。

本目录是从发行源码整理的独立项目。项目旧位置的历史和工作文件仍可回查。接手时按文件内容核对版本，特别是现场模型中的 MUT、STOP、RET 面号。

## 建议技能

- Zemax OpticStudio 2026 R1 用于顺序双程、ZPL 和 ZOS-API 核查。
- diagnosing-bugs 用于用真实 DAT 和追迹记录重放坐标或界面问题。

## Git 同步恢复（2026-12-08）

Git 根目录为 C:\DEV\Offner，origin 指向 https://github.com/Transparentair/offner-coordinate-correction.git，默认分支 main。源码继续位于 src，GitHub 已有提交历史已接续。此前 src/desktop 下未提交的嵌套 Git 已备份至 C:\DEV\optic\tmp\offner_sync_20261208\desktop.git。

此次同步纳入当前文件版本。desktop/app.py 当前版本号为 2.0.5，具体新增行为参见 src/CHANGELOG.md 与源码。此前 UI 审核和修正以 2.0.4 为基线，本次操作只验证同步及文件完整性。

在本项目根目录执行 git status、git pull --ff-only 和 git push。cases、releases、docs 是本地目录，由根 .gitignore 排除；本项目根目录 README 和 HANDOFF 随源码同步。
