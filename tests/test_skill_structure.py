import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skills.skill_structure import BUSINESS_SKILLS, validate_skill_tree


class SkillStructure(unittest.TestCase):
    def test_all_business_skills_share_the_declared_structure(self):
        root = Path(__file__).resolve().parents[1] / 'skills'
        errors = validate_skill_tree(root)
        self.assertEqual(errors, [])
        self.assertEqual(len(BUSINESS_SKILLS), 5)

    def test_validator_reports_missing_required_artifact(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'skills'
            source = Path(__file__).resolve().parents[1] / 'skills' / BUSINESS_SKILLS[0]
            target = root / BUSINESS_SKILLS[0]
            for relative in ('SKILL.md', 'references', 'scripts', 'templates', 'tests'):
                source_path = source / relative
                target_path = target / relative
                if source_path.is_dir():
                    target_path.mkdir(parents=True)
                else:
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    target_path.write_text(source_path.read_text(encoding='utf-8'), encoding='utf-8')
            errors = validate_skill_tree(root)
            self.assertTrue(any('02-prospect-discovery' in error for error in errors))

    def test_structure_command_emits_json_and_nonzero_on_invalid_tree(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, '-m', 'skills.validate_structure',
                                     '--root', folder], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            payload = json.loads(result.stdout)
            self.assertFalse(payload['valid'])
            self.assertTrue(payload['errors'])


if __name__ == '__main__':
    unittest.main()
