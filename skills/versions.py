"""Read a business Skill's declared release version."""

import re
from pathlib import Path

from skills.skill_structure import BUSINESS_SKILLS

_VERSION = re.compile(r'^[0-9]+\.[0-9]+\.[0-9]+$')


def skill_version(name: str) -> str:
    if name not in BUSINESS_SKILLS:
        raise ValueError(f'Unknown business Skill: {name}')
    manifest = Path(__file__).resolve().parent / name / 'SKILL.md'
    lines = manifest.read_text(encoding='utf-8').splitlines()
    if not lines or lines[0].strip() != '---':
        raise ValueError(f'{name}: missing SKILL.md frontmatter')
    for line in lines[1:]:
        if line.strip() == '---':
            break
        if line.startswith('version:'):
            version = line.partition(':')[2].strip().strip('"\'')
            if _VERSION.fullmatch(version):
                return version
            break
    raise ValueError(f'{name}: invalid or missing Skill version')
