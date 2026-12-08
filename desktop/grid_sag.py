"""ASCII OpticStudio Sequential Grid Sag writer. All XY coordinates are in mm."""
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from tracing import camera_grid


def write_grid_sag(path, height_nm, step_mm, center=(0., 0.), *, gain=1., flip_x=False, flip_y=False):
    path = Path(path)
    if path.suffix.lower() != '.dat':
        raise ValueError('Zemax 顺序模式 Grid Sag 文件必须使用 .dat 扩展名。')
    height = np.asarray(height_nm, dtype=float)
    if height.ndim != 2 or min(height.shape) < 5:
        raise ValueError('Grid Sag 的 X、Y 两个方向均至少需要 5 个采样点。')
    if not np.isfinite([step_mm, *center, gain]).all() or step_mm <= 0 or gain == 0:
        raise ValueError('请确认物方采样间距大于零，网格中心和高度系数有效。')
    if flip_x:
        height = height[:, ::-1]
    if flip_y:
        height = height[::-1, :]
    valid = np.isfinite(height)
    if not valid.any():
        raise ValueError('没有可导出的有效矢高。')
    ny, nx = height.shape
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='ascii', newline='\n', dir=path.parent,
                                prefix='.grid_sag_', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(f'{nx} {ny} {step_mm:.17g} {step_mm:.17g} 0 {center[0]:.17g} {center[1]:.17g}\n')
            for row, mask in zip(height, valid):
                sag = row[mask] * (gain * 1e-6)
                if not np.isfinite(sag).all():
                    raise ValueError('单位换算后的矢高超出数值范围。')
                values = iter(sag)
                stream.writelines(f'{next(values):.16e} 0 0 0 0\n' if good else '0 0 0 0 1\n' for good in mask)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return nx, ny, int(valid.sum())


def export_measurement_sag(path, data, step_mm, center, **options):
    if Path(path).resolve() == data.path.resolve():
        raise ValueError('请选择不同于原始测量文件的导出路径。')
    return write_grid_sag(path, np.where(data.mask, data.height, np.nan), step_mm, center, **options)


def export_corrected_sag(path, result, step_mm, continuous=False, **options):
    if result.report['mode'] == 'preview':
        raise ValueError('请使用全像素或映射网格结果导出主镜 Grid Sag。')
    if Path(path).resolve() == result.source.path.resolve():
        raise ValueError('请选择不同于原始测量文件的导出路径。')
    height, origin, info = camera_grid(result, step_mm, continuous, camera_aligned=False)
    ny, nx = height.shape
    x0, y0 = info['grid_reference_mm']
    center = (x0 + (origin[0] + (nx-1)/2)*step_mm, y0 - (origin[1] + (ny-1)/2)*step_mm)
    return write_grid_sag(path, height, step_mm, center, **options)
