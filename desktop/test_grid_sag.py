from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np

from grid_sag import export_corrected_sag, export_measurement_sag, write_grid_sag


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
            np.testing.assert_allclose(values[..., 0][mask], height[::-1][mask]*-5e-7)
            np.testing.assert_array_equal(values[..., 4], ~mask)
            self.assertFalse(values[..., 1:4].any())

    def test_original_path_is_protected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'source.dat'
            path.write_bytes(b'original')
            data = SimpleNamespace(path=path)
            with self.assertRaises(ValueError):
                export_measurement_sag(path, data, .2, (0,0))
            self.assertEqual(path.read_bytes(), b'original')

    def test_corrected_grid_uses_mirror_coordinates(self):
        row, col = np.indices((5, 6))
        x, y = col + 10, 24 - row
        height = x + 100*y
        result = SimpleNamespace(points=lambda:np.column_stack((x.ravel(), y.ravel(), height.ravel())),
            mask=np.ones((5,6), dtype=bool), center=np.array([10., 20.]), radius=10.,
            source=SimpleNamespace(path=Path('source.dat')), report={'mode':'grid'})
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'mirror.dat'
            export_corrected_sag(path, result, 1.)
            header, *rows = path.read_text(encoding='ascii').splitlines()
            self.assertEqual(header, '6 5 1 1 0 12.5 22')
            np.testing.assert_allclose(np.loadtxt(rows)[:, 0].reshape(5,6), height*1e-6)


if __name__ == '__main__':
    unittest.main()
