# Offner 1.5.0 · 通用逐像素追迹

在 MATLAB 中进入 offner_project 目录，关闭旧程序窗口，运行：

    app = launchOffnerIntegrated;

1. 打开测量 DAT 或标准 ZYGO XYZ，进入「坐标畸变校正」。
2. 在「追迹参数」填写当前顺序模型的主镜面、RET 面、光阑面、波长和配置。原案例为主镜 6、RET 11、光阑 6、波长序号 1 / 0.6328 μm、配置 1、轴上视场。其他模型按实际填写。
3. 点击「生成追迹请求 TXT」。默认给每个原文件有效且高度有限的像素写一行。选择「200 点预览」时使用相同归一化范围。
4. 在 OpticStudio 打开你要追迹的模型，运行本包 normalized_ret/OffnerPixelTrace.ZPL 并选择 pixel_requests.txt。
5. 点「导入 Zemax 结果」，选择任务目录下的 pixel_requests.txt.results.csv。结果、.pupil.csv、.reference.csv 及请求会话 MAT 放在一起。完整导出含每像素的原行列、RET 目标、实际主镜 XY、失败状态、原高度与诊断。标准 DAT/ZYGO XYZ 按指定间距落格。

## 模型与像素如何对应

程序采用相机归一化位置等于 RET 归一化位置的假设，忽略干涉仪内部畸变。MATLAB 从有效相机像素的 X/Y 最小值、最大值定义归一化坐标。TXT 只含身份和归一化位置，制作请求时只需要测量数据和追迹参数。

在这一批 Zemax 追迹中，宏扫当前光路的发射瞳边缘，按 360 个方位寻找有效边界，细分边界以估计 RET 瞳在选定坐标方向上的最小值和最大值。宏按用户指定的翻转、旋转，将每个归一化像素换成 RET 毫米目标。随后独立求对应的真实光线，从同一条光线读取主镜交点。越界、渐晕和未收敛的像素保留原编号和状态。MATLAB 回填不插值，原高度不变。

「方向与口径」中默认翻转相机 Y、X 不翻转、旋转为 0°。按实际坐标方向调整。限制直径 0 使用当前模型的通光范围。若测量有效外瞳对应 680 mm 主镜口径，把限制直径填为 680，宏按该口径求 RET 边缘。瞳边界匹配适用于测得外瞳完整、具二维展开且有可用对应光线的 RET。复杂遮挡或映射多解时应审查失败率及位置分布。

.pupil.csv 是这一次模型运算写出的瞳范围记录。.reference.csv 记录可获得的近轴和径向诊断。条件不支持近轴基准时，诊断项可为空，直接追迹结果仍按原像素输出。程序内不预置 ZMX 或瞳映射文件。

在 OpticStudio 中可用 Programming → Edit/Run 运行宏，详见 [OpticStudio 手册](https://ansyshelp.ansys.com/public/views/secured/zemax/v26103/en/opticstudio_user_guide/OpticStudio_Help/topics/Edit_Run.html)。

## 验证

MATLAB 已使用实测干涉图生成 200 点预览和全部 456,872 条请求。OpticStudio 命令行实际运行了 200 点预览，198 点命中，2 点未命中。真实预览结果已导回 MATLAB，DAT 和标准 ZYGO XYZ 回读通过。另用解析光路检查了口径限制、非线性、旋转、中心遮挡和不可达点。普通 MATLAB 会话可运行 runIntegratedPixelGuiValidation 验收主界面。

