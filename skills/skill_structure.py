"""Structural contract for the five TradePilot business skills."""

from pathlib import Path

BUSINESS_SKILLS = (
    '01-market-icp',
    '02-prospect-discovery',
    '03-prospect-research',
    '04-outreach-followup',
    '05-acquisition-intelligence',
)

REQUIRED_FILES = (
    'SKILL.md',
    'references/rules.md',
    'references/methodology.md',
    'references/quality-criteria.md',
    'scripts/validate.py',
    'scripts/process.py',
    'scripts/export.py',
    'templates/input.json',
    'templates/output.json',
    'tests/test_cases.json',
)

REQUIRED_DIRECTORIES = ('references', 'scripts', 'templates', 'tests')


def _frontmatter_name(path: Path) -> str | None:
    lines = path.read_text(encoding='utf-8').splitlines()
    if not lines or lines[0].strip() != '---':
        return None
    for line in lines[1:]:
        if line.strip() == '---':
            break
        if line.startswith('name:'):
            return line.partition(':')[2].strip().strip('"\'')
    return None


def validate_skill_tree(root: Path) -> list[str]:
    """Return actionable structural errors, without changing any skill files."""
    errors = []
    for name in BUSINESS_SKILLS:
        base = root / name
        if not base.is_dir():
            errors.append(f'{name}: missing skill directory')
            continue
        for relative in REQUIRED_DIRECTORIES:
            if not (base / relative).is_dir():
                errors.append(f'{name}: missing directory {relative}/')
        for relative in REQUIRED_FILES:
            if not (base / relative).is_file():
                errors.append(f'{name}: missing file {relative}')
        manifest = base / 'SKILL.md'
        if manifest.is_file() and _frontmatter_name(manifest) != name:
            errors.append(f'{name}: SKILL.md frontmatter name must be {name}')
    return errors
