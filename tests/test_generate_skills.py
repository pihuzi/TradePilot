import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / 'generate_skills.py'


class GenerateSkills(unittest.TestCase):
    def test_repeated_initialization_preserves_human_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'skills'
            first = subprocess.run([sys.executable, str(GENERATOR), '--root', str(root)],
                                   capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            manifest = root / '01-market-icp' / 'SKILL.md'
            manifest.write_text('human edit\n', encoding='utf-8')
            second = subprocess.run([sys.executable, str(GENERATOR), '--root', str(root)],
                                    capture_output=True, text=True)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(manifest.read_text(encoding='utf-8'), 'human edit\n')

    def test_explicit_overwrite_replaces_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'skills'
            subprocess.run([sys.executable, str(GENERATOR), '--root', str(root)], check=True,
                           capture_output=True, text=True)
            manifest = root / '01-market-icp' / 'SKILL.md'
            manifest.write_text('human edit\n', encoding='utf-8')
            result = subprocess.run([sys.executable, str(GENERATOR), '--root', str(root),
                                     '--overwrite'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('name: 01-market-icp', manifest.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
