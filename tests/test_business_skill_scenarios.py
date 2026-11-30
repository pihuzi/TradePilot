"""Discover the executable scenario suite inside each business Skill."""

import importlib.util
from pathlib import Path

from skills.skill_structure import BUSINESS_SKILLS


def load_tests(loader, tests, pattern):
    root = Path(__file__).resolve().parents[1] / 'skills'
    for name in BUSINESS_SKILLS:
        path = root / name / 'tests' / 'test_scenarios.py'
        spec = importlib.util.spec_from_file_location(f'tradepilot_{name.replace("-", "_")}_scenarios', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tests.addTests(loader.loadTestsFromModule(module))
    return tests
