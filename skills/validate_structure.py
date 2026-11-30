"""CLI validator for the portable business skill directory contract."""

import argparse
import json
from pathlib import Path

from skills.skill_structure import validate_skill_tree


def main() -> int:
    parser = argparse.ArgumentParser(description='Validate TradePilot business skill structure')
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    errors = validate_skill_tree(args.root)
    print(json.dumps({'valid': not errors, 'errors': errors}, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
