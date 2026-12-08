"""ASCII OpticStudio Sequential Grid Sag writer with validation metadata. All XY coordinates are in mm."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from tracing import camera_grid


class ExportStats(tuple):
    """Tuple ``(nx, ny, valid_count)`` carrying structured export metadata."""

    def __new__(cls, nx, ny, valid_count, meta=None, metadata_path=None):
        obj = super().__new__(cls, (int(nx), int(ny), int(valid_count)))
        obj.meta = meta or {}
        obj.metadata_path = metadata_path
        return obj

    def __getnewargs_ex__(self):
        return (self[0], self[1], self[2], self.meta, self.metadata_path), {}


def _parse_steps(step_mm, step_y_mm=None):
    if step_y_mm is not None:
        delx, dely = float(step_mm), float(step_y_mm)
    elif np.ndim(step_mm) == 0:
        delx = dely = float(step_mm)
    else:
        pair = np.asarray(step_mm, dtype=float).ravel()
        if pair.size != 2:
            raise ValueError('物方采样间距必须为单个正数或 (delx, dely) 二元组。')
        delx, dely = float(pair[0]), float(pair[1])
    if not np.isfinite([delx, dely]).all() or delx <= 0 or dely <= 0:
        raise ValueError('请确认物方采样间距大于零，网格中心和高度系数有效。')
    return delx, dely


def _file_sha256(path):
    try:
        p = Path(path)
        if not p.is_file():
            return None
        with p.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    except OSError:
        return None


def _preflight_target(path):
    path = Path(path)
    if path.is_dir():
        raise IsADirectoryError(f'输出目标路径是目录而非文件：{path}')
    if path.exists():
        # Verify target file is writable/unlocked before replacing any sibling file.
        with path.open('r+b'):
            pass


def _stage_json_temp(path, payload):
    path = Path(path)
    _preflight_target(path)
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', dir=path.parent,
                                prefix='.grid_sag_meta_', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        return temporary
    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def _commit_pair(dat_temp, dat_path, json_temp=None, json_path=None):
    """Commit staged DAT and optional JSON files while preventing partial mismatch."""
    dat_path = Path(dat_path)
    _preflight_target(dat_path)
    if json_temp is not None and json_path is not None:
        json_path = Path(json_path)
        _preflight_target(json_path)

    backup = None
    dat_existed = dat_path.exists()
    if dat_existed and json_temp is not None:
        backup = dat_path.with_name(f'.grid_sag_bak_{dat_temp.name}')
        dat_path.replace(backup)
    try:
        dat_temp.replace(dat_path)
        if json_temp is not None and json_path is not None:
            json_temp.replace(json_path)
    except Exception as commit_error:
        if backup is not None and backup.exists():
            try:
                backup.replace(dat_path)
            except OSError as rollback_error:
                raise OSError(
                    f'导出提交失败（{commit_error}），且自动恢复旧 DAT 失败（{rollback_error}）；'
                    f'旧 DAT 备份已保留在：{backup}'
                ) from commit_error
        elif not dat_existed and dat_path.exists():
            dat_path.unlink(missing_ok=True)
        raise
    if backup is not None:
        backup.unlink(missing_ok=True)


def _pick_verification_samples(sag_mm, valid, xs, ys, center):
    """Select representative valid nodes (4 quadrants + near-center) for Zemax SSAG checks."""
    rows, cols = np.where(valid)
    if not len(rows):
        return []
    vx = xs[cols]
    vy = ys[rows]
    dx = vx - center[0]
    dy = vy - center[1]
    r = np.hypot(dx, dy)
    target_r = float(np.percentile(r, 65)) if len(r) > 4 else float(r.max())

    chosen = []
    used = set()
    quadrants = (
        ('+X/+Y', (dx > 0) & (dy > 0)),
        ('-X/+Y', (dx < 0) & (dy > 0)),
        ('-X/-Y', (dx < 0) & (dy < 0)),
        ('+X/-Y', (dx > 0) & (dy < 0)),
    )
    for label, cond in quadrants:
        idx = np.flatnonzero(cond)
        if not len(idx):
            continue
        pick = int(idx[np.argmin(np.abs(r[idx] - target_r))])
        key = (int(rows[pick]), int(cols[pick]))
        if key not in used:
            used.add(key)
            chosen.append((label, key[0], key[1]))

    center_pick = int(np.argmin(r))
    key = (int(rows[center_pick]), int(cols[center_pick]))
    if key not in used:
        used.add(key)
        chosen.append(('near_center', key[0], key[1]))

    samples = []
    for label, row, col in chosen:
        samples.append({
            'label': label,
            'row_0based': row,
            'col_0based': col,
            'x_mm': float(xs[col]),
            'y_mm': float(ys[row]),
            'expected_delta_sag_mm': float(sag_mm[row, col]),
        })
    return samples


def _build_grid_summary(height, valid, delx, dely, center, gain, flip_x, flip_y):
    ny, nx = height.shape
    xs = center[0] + (np.arange(nx) - (nx - 1) / 2.0) * delx
    ys = center[1] + ((ny - 1) / 2.0 - np.arange(ny)) * dely
    sag_mm = np.where(valid, height * (gain * 1e-6), np.nan)
    vals_mm = sag_mm[valid]
    vals_nm = height[valid] * gain
    rows, cols = np.where(valid)
    vx = xs[cols]
    vy = ys[rows]
    rad = np.hypot(vx - center[0], vy - center[1])

    valid_count = int(valid.sum())
    total = int(nx * ny)
    summary = {
        'nx': int(nx),
        'ny': int(ny),
        'delx_mm': float(delx),
        'dely_mm': float(dely),
        'unitflag': 0,
        'unit': 'mm',
        'xdec_mm': float(center[0]),
        'ydec_mm': float(center[1]),
        'gain': float(gain),
        'flip_x': bool(flip_x),
        'flip_y': bool(flip_y),
        'derivatives_written': False,
        'valid_count': valid_count,
        'nodata_count': total - valid_count,
        'valid_ratio': float(valid_count / total) if total else 0.0,
        'rect_x_range_mm': [float(xs[0]), float(xs[-1])],
        'rect_y_range_mm': [float(ys[-1]), float(ys[0])],
        'valid_x_range_mm': [float(vx.min()), float(vx.max())],
        'valid_y_range_mm': [float(vy.min()), float(vy.max())],
        'valid_max_radius_mm': float(rad.max()),
        'sag_min_mm': float(vals_mm.min()),
        'sag_max_mm': float(vals_mm.max()),
        'sag_pv_nm': float(vals_nm.max() - vals_nm.min()),
        'sag_rms_nm': float(np.std(vals_nm)),
        'verification_samples': _pick_verification_samples(sag_mm, valid, xs, ys, center),
    }
    return summary, xs, ys


def _sector_outer_radii(dx, dy, sectors=8):
    """Max valid radius in each equal azimuth sector centered on 0, 45, ..., 315 deg."""
    r = np.hypot(dx, dy)
    nonzero = r > 1e-9
    radii = [0.0] * sectors
    if not nonzero.any():
        return radii
    ang = np.mod(np.arctan2(dy[nonzero], dx[nonzero]), 2.0 * np.pi)
    step = 2.0 * np.pi / sectors
    bins = np.floor((ang + step / 2.0) / step).astype(int) % sectors
    for k in range(sectors):
        in_bin = bins == k
        if in_bin.any():
            radii[k] = float(r[nonzero][in_bin].max())
    return radii


def _aperture_coverage(summary, valid, xs, ys, mirror_center, mirror_radius):
    cx, cy = float(mirror_center[0]), float(mirror_center[1])
    radius = float(mirror_radius)
    delx, dely = float(summary['delx_mm']), float(summary['dely_mm'])
    max_step = max(delx, dely)
    scale_tol = max(1e-9, 1e-12 * max(radius, abs(cx), abs(cy), max_step))

    rx0, rx1 = summary['rect_x_range_mm']
    ry0, ry1 = summary['rect_y_range_mm']
    margins = {
        'neg_x_mm': float((cx - radius) - rx0),
        'pos_x_mm': float(rx1 - (cx + radius)),
        'neg_y_mm': float((cy - radius) - ry0),
        'pos_y_mm': float(ry1 - (cy + radius)),
    }
    rect_shortfall = float(max(0.0, -min(margins.values())))
    rect_covers = rect_shortfall <= scale_tol

    # Evaluate true 2D coverage strictly inside the nominal circular aperture
    grid_x, grid_y = np.meshgrid(xs, ys)
    dx_all = grid_x - cx
    dy_all = grid_y - cy
    in_aperture = (dx_all * dx_all + dy_all * dy_all) <= (radius + scale_tol) ** 2
    ap_total = int(in_aperture.sum())
    ap_valid = int((in_aperture & valid).sum())
    ap_nodata = ap_total - ap_valid
    ap_ratio = float(ap_valid / ap_total) if ap_total else 0.0

    # Check 8-sector (45-deg) outer reach using nodes inside the nominal aperture
    # so far-outside points cannot mask missing interior/edge aperture coverage.
    in_valid = valid & in_aperture
    vrows, vcols = np.where(in_valid)
    sector_radii = _sector_outer_radii(xs[vcols] - cx, ys[vrows] - cy, sectors=8)
    empty_sectors = sum(1 for r_val in sector_radii if r_val <= scale_tol)
    min_sector_r = float(min(sector_radii))
    resolution_sufficient = (ap_total > 0) and (radius > max_step)
    sector_tol = min(radius * 0.5, max_step * 1.05)
    sector_shortfall = float(max(0.0, radius - min_sector_r))
    sectors_cover = resolution_sufficient and (empty_sectors == 0) and (min_sector_r >= radius - sector_tol)

    warnings = []
    if ap_total == 0:
        warnings.append(
            f"名义口径圆（圆心 ({cx:.2f}, {cy:.2f})、半径 {radius:.2f} mm）内没有落入任何网格节点，"
            f"当前步长 ({delx:g}, {dely:g}) mm 过粗或网格未覆盖口径。"
        )
    elif not resolution_sufficient:
        warnings.append(
            f"采样步长（最大 {max_step:g} mm）大于或接近主镜名义半口径 {radius:.2f} mm，"
            "口径圆内分辨率不足，无法可靠评价各方位覆盖。"
        )
    if not rect_covers:
        warnings.append(
            f"网格矩形范围 X [{rx0:.2f}, {rx1:.2f}]、Y [{ry0:.2f}, {ry1:.2f}] mm "
            f"未完全覆盖主镜名义半口径 {radius:.2f} mm（最大缺口 {rect_shortfall:.2f} mm），"
            "边缘光线可能超出网格范围。"
        )
    if empty_sectors > 0:
        warnings.append(
            f"名义口径圆内 8 个方位扇区中有 {empty_sectors} 个扇区完全无有效节点，"
            "存在整片象限缺测或仅单轴/十字采样风险。"
        )
    elif resolution_sufficient and not sectors_cover:
        warnings.append(
            f"名义口径圆内 8 方位扇区存在外缘覆盖不足（最小扇区外缘有效半径 {min_sector_r:.2f} mm，"
            f"名义半口径 {radius:.2f} mm），外缘缺测点在 Zemax 中将回退到名义基底。"
        )
    if ap_nodata > 0:
        warnings.append(
            f"名义口径圆内共有 {ap_nodata:,}/{ap_total:,} 个节点缺测（有效率 {ap_ratio:.1%}），"
            "缺测节点在 Zemax 中回退到名义基底，请核对是否仅为真实中心遮挡或允许缺测区。"
        )

    return {
        'mirror_center_mm': [cx, cy],
        'mirror_nominal_radius_mm': radius,
        'rect_covers_nominal_aperture': rect_covers,
        'rect_shortfall_mm': rect_shortfall,
        'resolution_sufficient': resolution_sufficient,
        'aperture_total_nodes': ap_total,
        'aperture_valid_nodes': ap_valid,
        'aperture_nodata_nodes': ap_nodata,
        'aperture_valid_ratio': ap_ratio,
        'sector_outer_radii_mm': sector_radii,
        'empty_sectors': int(empty_sectors),
        'min_sector_outer_radius_mm': min_sector_r,
        'sectors_cover_nominal_aperture': sectors_cover,
        'sector_shortfall_mm': sector_shortfall,
        'warning': ' '.join(warnings) if warnings else None,
    }


def preview_corrected_coverage(result):
    """Quick summary of corrected mirror XY extent & 8-sector reach vs nominal radius for UI preview."""
    pts = result.points()
    xy = pts[:, :2]
    cx, cy = float(result.center[0]), float(result.center[1])
    radius = float(result.radius)
    rx0, ry0 = float(xy[:, 0].min()), float(xy[:, 1].min())
    rx1, ry1 = float(xy[:, 0].max()), float(xy[:, 1].max())
    rect_shortfall = max(0.0, (cx - radius) - rx0, (cx + radius) - rx1, (cy - radius) - ry0, (cy + radius) - ry1)
    sector_radii = _sector_outer_radii(xy[:, 0] - cx, xy[:, 1] - cy, sectors=8)
    min_sector_r = float(min(sector_radii))
    sector_shortfall = max(0.0, radius - min_sector_r)
    return {
        'x_range_mm': (rx0, rx1),
        'y_range_mm': (ry0, ry1),
        'nominal_radius_mm': radius,
        'rect_shortfall_mm': float(rect_shortfall),
        'min_sector_outer_radius_mm': min_sector_r,
        'sector_shortfall_mm': float(sector_shortfall),
        'shortfall_mm': float(max(rect_shortfall, sector_shortfall)),
    }


def _stage_grid_sag_temp(path, height_nm, step_mm, center=(0., 0.), *, gain=1., flip_x=False, flip_y=False, step_y_mm=None):
    path = Path(path)
    if path.suffix.lower() != '.dat':
        raise ValueError('Zemax 顺序模式 Grid Sag 文件必须使用 .dat 扩展名。')
    _preflight_target(path)
    height = np.asarray(height_nm, dtype=float)
    if height.ndim != 2 or min(height.shape) < 5:
        raise ValueError('Grid Sag 的 X、Y 两个方向均至少需要 5 个采样点。')
    delx, dely = _parse_steps(step_mm, step_y_mm)
    if not np.isfinite([*center, gain]).all() or gain == 0:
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
            stream.write(f'{nx} {ny} {delx:.17g} {dely:.17g} 0 {center[0]:.17g} {center[1]:.17g}\n')
            for row, mask in zip(height, valid):
                sag = row[mask] * (gain * 1e-6)
                if not np.isfinite(sag).all():
                    raise ValueError('单位换算后的矢高超出数值范围。')
                values = iter(sag)
                stream.writelines(f'{next(values):.16e} 0 0 0 0\n' if good else '0 0 0 0 1\n' for good in mask)
        summary, xs, ys = _build_grid_summary(height, valid, delx, dely, center, gain, flip_x, flip_y)
        return temporary, (nx, ny, int(valid.sum())), summary, valid, xs, ys
    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def write_grid_sag(path, height_nm, step_mm, center=(0., 0.), *, gain=1., flip_x=False, flip_y=False, step_y_mm=None):
    path = Path(path)
    dat_temp = None
    try:
        dat_temp, sizes, _, _, _, _ = _stage_grid_sag_temp(
            path, height_nm, step_mm, center,
            gain=gain, flip_x=flip_x, flip_y=flip_y, step_y_mm=step_y_mm,
        )
        _commit_pair(dat_temp, path)
        return sizes
    finally:
        if dat_temp is not None:
            dat_temp.unlink(missing_ok=True)


def _source_header_info(data):
    cached_sha = getattr(data, 'sha256', None)
    info = {'file': str(data.path), 'sha256': cached_sha if cached_sha is not None else _file_sha256(data.path)}
    for attr in ('wavelength', 'scale', 'obliquity', 'pitch', 'wrapped'):
        if hasattr(data, attr):
            val = getattr(data, attr)
            info[attr] = int(val) if attr == 'wrapped' else float(val)
    if hasattr(data, 'meta') and isinstance(data.meta, dict) and 'format' in data.meta:
        info['format'] = data.meta['format']
    return info


def export_measurement_sag(
    path,
    data,
    step_mm,
    center,
    *,
    height_nm=None,
    source_label='raw',
    step_y_mm=None,
    write_metadata=True,
    extra_meta=None,
    **options,
):
    path = Path(path)
    if path.resolve() == data.path.resolve():
        raise ValueError('请选择不同于原始测量文件的导出路径。')
    meta_path = path.with_name(path.stem + '.grid_sag.json') if write_metadata else None
    if meta_path is not None:
        _preflight_target(meta_path)
    array = np.where(data.mask, data.height, np.nan) if height_nm is None else np.asarray(height_nm, dtype=float)
    dat_temp = None
    json_temp = None
    try:
        dat_temp, sizes, summary, _, _, _ = _stage_grid_sag_temp(
            path, array, step_mm, center, step_y_mm=step_y_mm, **options,
        )
        meta = {
            'exported_at': datetime.now().isoformat(timespec='seconds'),
            'export_mode': 'measurement',
            'source_label': source_label,
            'output_file': str(path),
            'source': _source_header_info(data),
            'grid': summary,
        }
        if extra_meta:
            meta['analysis'] = extra_meta
        if meta_path is not None:
            json_temp = _stage_json_temp(meta_path, meta)
        _commit_pair(dat_temp, path, json_temp, meta_path)
        return ExportStats(*sizes, meta=meta, metadata_path=meta_path)
    finally:
        if dat_temp is not None:
            dat_temp.unlink(missing_ok=True)
        if json_temp is not None:
            json_temp.unlink(missing_ok=True)


def export_corrected_sag(
    path,
    result,
    step_mm,
    continuous=False,
    *,
    aggregate='nearest',
    step_y_mm=None,
    write_metadata=True,
    **options,
):
    path = Path(path)
    if result.report['mode'] == 'preview':
        raise ValueError('请使用全像素或映射网格结果导出主镜 Grid Sag。')
    if path.resolve() == result.source.path.resolve():
        raise ValueError('请选择不同于原始测量文件的导出路径。')
    meta_path = path.with_name(path.stem + '.grid_sag.json') if write_metadata else None
    if meta_path is not None:
        _preflight_target(meta_path)
    delx, dely = _parse_steps(step_mm, step_y_mm)
    height, origin, info = camera_grid(result, (delx, dely), continuous, camera_aligned=False, aggregate=aggregate)
    ny, nx = height.shape
    x0, y0 = info['grid_reference_mm']
    center = (x0 + (origin[0] + (nx - 1) / 2.0) * delx, y0 - (origin[1] + (ny - 1) / 2.0) * dely)
    dat_temp = None
    json_temp = None
    try:
        dat_temp, sizes, summary, valid, xs, ys = _stage_grid_sag_temp(
            path, height, (delx, dely), center, **options,
        )
        coverage = _aperture_coverage(summary, valid, xs, ys, result.center, result.radius)
        meta = {
            'exported_at': datetime.now().isoformat(timespec='seconds'),
            'export_mode': 'corrected',
            'output_file': str(path),
            'source': _source_header_info(result.source),
            'grid': summary,
            'aperture_coverage': coverage,
            'resampling': {
                'sampling': info['sampling'],
                'aggregate': info['aggregate'],
                'preserved_cells': info['preserved_cells'],
                'filled_cells': info['filled_cells'],
                'collisions': info['collisions'],
                'rounding_rms_mm': info['rounding_rms_mm'],
            },
            'mapping': result.report,
        }
        if meta_path is not None:
            json_temp = _stage_json_temp(meta_path, meta)
        _commit_pair(dat_temp, path, json_temp, meta_path)
        return ExportStats(*sizes, meta=meta, metadata_path=meta_path)
    finally:
        if dat_temp is not None:
            dat_temp.unlink(missing_ok=True)
        if json_temp is not None:
            json_temp.unlink(missing_ok=True)
