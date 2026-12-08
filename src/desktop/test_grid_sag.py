import json
from pathlib import Path
import pickle
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from grid_sag import (
    ExportStats,
    _aperture_coverage,
    _build_grid_summary,
    _commit_pair,
    _stage_json_temp,
    export_corrected_sag,
    export_measurement_sag,
    write_grid_sag,
)
from tracing import camera_grid


class GridSagTests(unittest.TestCase):
    def test_layout_sign_scale_and_missing_data(self):
        height = np.arange(30, dtype=float).reshape(5, 6) + 1
        height[1, 2] = np.nan
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'sag.dat'
            self.assertEqual(write_grid_sag(path, height, .25, (1, -2), gain=-.5, flip_y=True), (6, 5, 29))
            header, *rows = path.read_text(encoding='ascii').splitlines()
            self.assertEqual(header, '6 5 0.25 0.25 0 1 -2')
            values = np.loadtxt(rows).reshape(5, 6, 5)
            mask = np.isfinite(height[::-1])
            np.testing.assert_allclose(values[..., 0][mask], height[::-1][mask] * -5e-7)
            np.testing.assert_array_equal(values[..., 4], ~mask)
            self.assertFalse(values[..., 1:4].any())

    def test_original_path_is_protected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'source.dat'
            path.write_bytes(b'original')
            data = SimpleNamespace(path=path)
            with self.assertRaises(ValueError):
                export_measurement_sag(path, data, .2, (0, 0))
            self.assertEqual(path.read_bytes(), b'original')

    def test_corrected_grid_uses_mirror_coordinates(self):
        row, col = np.indices((5, 6))
        x, y = col + 10, 24 - row
        height = x + 100 * y
        result = SimpleNamespace(
            points=lambda: np.column_stack((x.ravel(), y.ravel(), height.ravel())),
            mask=np.ones((5, 6), dtype=bool), center=np.array([10., 20.]), radius=10.,
            source=SimpleNamespace(path=Path('source.dat')), report={'mode': 'grid'},
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'mirror.dat'
            stats = export_corrected_sag(path, result, 1.)
            header, *rows = path.read_text(encoding='ascii').splitlines()
            self.assertEqual(header, '6 5 1 1 0 12.5 22')
            np.testing.assert_allclose(np.loadtxt(rows)[:, 0].reshape(5, 6), height * 1e-6)
            self.assertTrue(stats.metadata_path.is_file())

    def test_non_uniform_steps_and_processed_surface_metadata(self):
        raw_height = np.arange(35, dtype=float).reshape(5, 7) + 10
        processed = raw_height.copy() * 2.0
        processed[0, 0] = np.nan
        processed[4, 6] = np.nan
        with TemporaryDirectory() as directory:
            src = Path(directory) / 'input.dat'
            src.write_bytes(b'dummy')
            out = Path(directory) / 'proc_grid_sag.dat'
            data = SimpleNamespace(
                path=src, height=raw_height, mask=np.ones((5, 7), dtype=bool),
                wavelength=632.8, scale=0.5, obliquity=1.0, pitch=1.0, wrapped=0,
                meta={'format': 'MetroPro 1'}, sha256='cached_digest_123',
            )
            # Modify disk file after load to ensure cached sha256 is preserved
            src.write_bytes(b'modified_after_load')
            stats = export_measurement_sag(
                out, data, (0.5, 1.25), (1.0, -2.0),
                height_nm=processed, source_label='processed:处理后',
                extra_meta={'map': '处理后', 'opd': False, 'unwrap': True},
                gain=1.0,
            )
            self.assertEqual(tuple(stats), (7, 5, 33))
            header, *rows = out.read_text(encoding='ascii').splitlines()
            self.assertEqual(header, '7 5 0.5 1.25 0 1 -2')
            meta_file = out.with_name('proc_grid_sag.grid_sag.json')
            self.assertEqual(stats.metadata_path, meta_file)
            meta = json.loads(meta_file.read_text(encoding='utf-8'))
            self.assertEqual(meta['source_label'], 'processed:处理后')
            self.assertEqual(meta['analysis']['map'], '处理后')
            self.assertEqual(meta['grid']['delx_mm'], 0.5)
            self.assertEqual(meta['grid']['dely_mm'], 1.25)
            self.assertEqual(meta['grid']['nodata_count'], 2)
            self.assertEqual(meta['source']['sha256'], 'cached_digest_123')
            values = np.loadtxt(rows).reshape(5, 7, 5)
            self.assertGreaterEqual(len(meta['grid']['verification_samples']), 4)
            for sample in meta['grid']['verification_samples']:
                r, c = sample['row_0based'], sample['col_0based']
                self.assertAlmostEqual(sample['expected_delta_sag_mm'], values[r, c, 0], places=15)
                self.assertAlmostEqual(sample['x_mm'], 1.0 + (c - 3.0) * 0.5, places=12)
                self.assertAlmostEqual(sample['y_mm'], -2.0 + (2.0 - r) * 1.25, places=12)

    def test_weighted_collision_aggregation_and_coverage_warning(self):
        gy, gx = np.meshgrid(np.linspace(4., -4., 5), np.linspace(-4., 4., 5), indexing='ij')
        x = gx.ravel().tolist() + [0.1, -0.3]
        y = gy.ravel().tolist() + [0.0, 0.0]
        x.pop(12); y.pop(12)
        h = [100.0] * 24 + [200.0, 500.0]
        pts = np.column_stack((x, y, h))
        mask = np.zeros((6, 5), dtype=bool)
        mask.ravel()[:len(pts)] = True
        result = SimpleNamespace(
            points=lambda: pts,
            mask=mask, center=np.array([0., 0.]), radius=6.0,
            source=SimpleNamespace(path=Path('missing.dat'), scale=0.5, obliquity=1.0, wavelength=632.8, pitch=1.0, wrapped=0),
            report={'mode': 'grid'},
        )
        with TemporaryDirectory() as directory:
            out_w = Path(directory) / 'weighted.dat'
            out_n = Path(directory) / 'nearest.dat'
            stats_w = export_corrected_sag(out_w, result, 2.0, continuous=False, aggregate='weighted')
            export_corrected_sag(out_n, result, 2.0, continuous=False, aggregate='nearest')
            vals_w = np.loadtxt(out_w.read_text(encoding='ascii').splitlines()[1:]).reshape(5, 5, 5)
            vals_n = np.loadtxt(out_n.read_text(encoding='ascii').splitlines()[1:]).reshape(5, 5, 5)
            self.assertAlmostEqual(vals_n[2, 2, 0], 200e-6, places=12)
            self.assertAlmostEqual(vals_w[2, 2, 0], 275e-6, places=12)
            self.assertEqual(stats_w.meta['resampling']['aggregate'], 'weighted')
            self.assertEqual(stats_w.meta['resampling']['collisions'], 1)
            cov = stats_w.meta['aperture_coverage']
            self.assertFalse(cov['rect_covers_nominal_aperture'])
            self.assertAlmostEqual(cov['rect_shortfall_mm'], 2.0, places=9)
            self.assertIsNotNone(cov['warning'])

    def test_cross_shaped_sampling_triggers_aperture_and_sector_warning(self):
        # 7x7 grid on [-3, 3] with nominal radius 3.0, only center row & column populated (13 valid, 36 missing)
        coords = np.linspace(-3.0, 3.0, 7)
        xs, ys = [], []
        for xv in coords:
            xs.append(xv); ys.append(0.0)
        for yv in coords:
            if yv != 0.0:
                xs.append(0.0); ys.append(yv)
        pts = np.column_stack((xs, ys, np.full(len(xs), 50.0)))
        mask = np.zeros((4, 4), dtype=bool)
        mask.ravel()[:len(pts)] = True
        result = SimpleNamespace(
            points=lambda: pts, mask=mask, center=np.array([0., 0.]), radius=3.0,
            source=SimpleNamespace(path=Path('missing.dat')), report={'mode': 'grid'},
        )
        with TemporaryDirectory() as directory:
            out = Path(directory) / 'cross.dat'
            stats = export_corrected_sag(out, result, 1.0, continuous=False)
            cov = stats.meta['aperture_coverage']
            self.assertTrue(cov['rect_covers_nominal_aperture'])
            self.assertFalse(cov['sectors_cover_nominal_aperture'])
            self.assertEqual(cov['min_sector_outer_radius_mm'], 0.0)
            self.assertGreater(cov['aperture_nodata_nodes'], 0)
            self.assertIsNotNone(cov['warning'])

    def test_metadata_failure_preserves_existing_dat(self):
        height = np.arange(25, dtype=float).reshape(5, 5) + 1.0
        with TemporaryDirectory() as directory:
            src = Path(directory) / 'src.dat'
            src.write_bytes(b'source')
            out = Path(directory) / 'target.dat'
            out.write_bytes(b'old-dat-content')
            # Sabotage the sidecar metadata path by making it a directory
            out.with_name('target.grid_sag.json').mkdir()
            data = SimpleNamespace(path=src, height=height, mask=np.ones((5, 5), dtype=bool))
            with self.assertRaises(IsADirectoryError):
                export_measurement_sag(out, data, 1.0, (0.0, 0.0))
            self.assertEqual(out.read_bytes(), b'old-dat-content')

    def test_idw_exact_zero_distance_thin_grid_origin_and_pickle(self):
        # Exact zero-distance points should average only exact hits, ignoring near non-zero neighbors
        pts = np.array([[0., 0., 10.], [0., 0., 30.], [1e-7, 0., 90.]])
        res = SimpleNamespace(points=lambda: pts, mask=np.ones((1, 3), bool),
                              center=np.array([0., 0.]), radius=5., report={})
        z, origin, info = camera_grid(res, (1., 2.), False, camera_aligned=False, aggregate='weighted')
        # Single row y=0 padded to h=2 -> row 0 is NaN (y=2), row 1 is y=0
        self.assertTrue(np.isnan(z[0, 0]))
        self.assertAlmostEqual(z[1, 0], 20.0, places=12)
        y0 = info['grid_reference_mm'][1]
        self.assertAlmostEqual(y0 - origin[1] * 2.0, 2.0, places=12)
        self.assertAlmostEqual(y0 - (origin[1] + 1) * 2.0, 0.0, places=12)

        stats = ExportStats(5, 6, 30, meta={'k': 'v'}, metadata_path=Path('a.json'))
        restored = pickle.loads(pickle.dumps(stats))
        self.assertEqual(tuple(restored), (5, 6, 30))
        self.assertEqual(restored.meta, {'k': 'v'})
        self.assertEqual(restored.metadata_path, Path('a.json'))

    def test_rollback_failure_preserves_backup_and_staging_cleans_temp(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            # 1) Staging failure must not leave orphan temp files
            meta_target = root / 'bad.grid_sag.json'
            with self.assertRaises(TypeError):
                _stage_json_temp(meta_target, {'bad': object()})
            self.assertEqual(list(root.glob('.grid_sag_meta_*')), [])

            # 2) If JSON replace fails AND rollback replace fails, backup must be preserved
            dat_path = root / 'target.dat'
            json_path = root / 'target.grid_sag.json'
            dat_path.write_bytes(b'old-dat')
            json_path.write_bytes(b'old-json')
            dat_temp = root / '.dat_tmp'
            json_temp = root / '.json_tmp'
            dat_temp.write_bytes(b'new-dat')
            json_temp.write_bytes(b'new-json')

            real_replace = Path.replace
            def faulty_replace(self_path, target):
                if self_path == json_temp:
                    raise OSError('json replace blocked')
                if self_path.name.startswith('.grid_sag_bak_'):
                    raise OSError('rollback blocked')
                return real_replace(self_path, target)

            with patch.object(Path, 'replace', faulty_replace):
                with self.assertRaises(OSError) as ctx:
                    _commit_pair(dat_temp, dat_path, json_temp, json_path)
            self.assertIn('旧 DAT 备份已保留', str(ctx.exception))
            backups = list(root.glob('.grid_sag_bak_*'))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), b'old-dat')

    def test_coarse_resolution_tiny_radius_and_anisotropic_coverage_warnings(self):
        height = np.ones((7, 7), dtype=float) * 10.0
        valid = np.ones((7, 7), dtype=bool)
        # Case A: off-axis tiny circle between grid points -> 0 nodes inside aperture
        summary, xs, ys = _build_grid_summary(height, valid, 1.0, 1.0, (0.0, 0.0), 1.0, False, False)
        cov_zero = _aperture_coverage(summary, valid, xs, ys, (0.5, 0.5), 0.1)
        self.assertEqual(cov_zero['aperture_total_nodes'], 0)
        self.assertFalse(cov_zero['resolution_sufficient'])
        self.assertIsNotNone(cov_zero['warning'])

        # Case B: R=0.99 < step=1.0 -> only center point in circle, all 8 sectors empty
        cov_small = _aperture_coverage(summary, valid, xs, ys, (0.0, 0.0), 0.99)
        self.assertFalse(cov_small['resolution_sufficient'])
        self.assertFalse(cov_small['sectors_cover_nominal_aperture'])
        self.assertEqual(cov_small['empty_sectors'], 8)
        self.assertIsNotNone(cov_small['warning'])

        # Case C: anisotropic dx=1, dy=3, R=2 -> only 1 row inside circle, outside points must not spoof sectors
        summary_aniso, xs_a, ys_a = _build_grid_summary(height, valid, 1.0, 3.0, (0.0, 0.0), 1.0, False, False)
        cov_aniso = _aperture_coverage(summary_aniso, valid, xs_a, ys_a, (0.0, 0.0), 2.0)
        self.assertFalse(cov_aniso['resolution_sufficient'])
        self.assertFalse(cov_aniso['sectors_cover_nominal_aperture'])
        self.assertGreater(cov_aniso['empty_sectors'], 0)
        self.assertIsNotNone(cov_aniso['warning'])


if __name__ == '__main__':
    unittest.main()
