import inspect
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp


class CoreLayout(unittest.TestCase):
    def test_public_entry_points_delegate_to_separate_layers(self):
        self.assertEqual(inspect.getmodule(tp.connect).__name__, 'database')
        self.assertEqual(inspect.getmodule(tp.icp_create).__name__, 'services.core')
        self.assertEqual(inspect.getmodule(tp.main).__name__, 'cli.main')


if __name__ == '__main__':
    unittest.main()
