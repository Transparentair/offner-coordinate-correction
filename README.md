# Offner 坐标校正

MATLAB 与 Zemax OpticStudio 的逐像素坐标校正工具。MATLAB 从干涉图提取有效像素并生成追迹请求，ZPL 在当前顺序模型中求对应的主镜交点。校正结果保留源像素身份和原测量高度。

在 MATLAB 中进入仓库目录，运行：

    app = launchOffnerIntegrated;

打开测量 DAT 或标准 ZYGO XYZ，进入「坐标畸变校正」，按当前模型设置主镜面、RET 面、光阑、配置和波长。生成 pixel_requests.txt 后，在 OpticStudio 用 normalized_ret/OffnerPixelTrace.ZPL 追迹。回到 MATLAB 导入 .results.csv。同一任务的 .pupil.csv、.reference.csv 和会话 MAT 随结果一起保存在本机。

本流程将相机和 RET 的归一化瞳位置对应，忽略干涉仪内部畸变。主镜及 RET 面号由用户按光路指定。DAT 和标准 XYZ 输出为规则像素格式，落格与碰撞信息单独记录。

详见[操作说明](README_坐标校正精简版.md)和[版本记录](CHANGELOG.md)。MATLAB R2026a 和 OpticStudio 2026 R1 用于工程验证。运行时使用自己的测量文件和光学模型。

## 版本管理

main 跟踪当前代码。v1.5.x 标签对应从现有交付包恢复的源码快照。历史包中的实测数据、模型、追迹结果和验收日志保存在本机。

后续从 main 建分支，按变更提交，更新 CHANGELOG.md，并在验证通过后为该提交添加带说明的 vX.Y.Z 标签。提交前检查暂存区，确保只有本次的代码和文档。
