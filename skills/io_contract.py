"""Shared JSON envelope for passing data between business skills."""

from datetime import datetime

from skills.skill_structure import BUSINESS_SKILLS

SCHEMA_VERSION = '1.0'
STATUSES = frozenset({'pending', 'completed', 'failed', 'pending_approval'})


def validate_envelope(value, direction: str) -> list[str]:
    """Validate the common envelope and return field-level errors."""
    if direction not in ('input', 'output'):
        raise ValueError('direction must be input or output')
    if not isinstance(value, dict):
        return ['envelope must be an object']
    errors = []
    required = {'schema_version', 'task_id', 'skill_name', 'data', 'references'}
    required |= ({'approval_required'} if direction == 'input' else
                 {'status', 'created_at', 'error'})
    errors.extend(f'{key} is required' for key in sorted(required - value.keys()))
    errors.extend(f'{key} is not allowed' for key in sorted(value.keys() - required))
    if value.get('schema_version') != SCHEMA_VERSION:
        errors.append('schema_version must be 1.0')
    if not isinstance(value.get('task_id'), str) or not value['task_id'].strip():
        errors.append('task_id must be a nonempty string')
    if value.get('skill_name') not in BUSINESS_SKILLS:
        errors.append('skill_name must identify a business skill')
    if not isinstance(value.get('data'), dict):
        errors.append('data must be an object')
    references = value.get('references')
    if not isinstance(references, list):
        errors.append('references must be an array')
    elif any(not isinstance(ref, dict) or
             not isinstance(ref.get('type'), str) or not ref['type'].strip() or
             not isinstance(ref.get('id'), str) or not ref['id'].strip()
             for ref in references):
        errors.append('references entries require nonempty type and id strings')
    if direction == 'input':
        if not isinstance(value.get('approval_required'), bool):
            errors.append('approval_required must be a boolean')
    else:
        if not isinstance(value.get('status'), str) or value['status'] not in STATUSES:
            errors.append('status must be pending, completed, failed, or pending_approval')
        try:
            timestamp = value['created_at']
            if not isinstance(timestamp, str) or not timestamp.endswith('Z'):
                raise ValueError
            datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        except (KeyError, TypeError, ValueError):
            errors.append('created_at must be a UTC ISO 8601 string')
        error = value.get('error')
        if error is not None and (not isinstance(error, dict) or
                                  not isinstance(error.get('code'), str) or
                                  not isinstance(error.get('message'), str)):
            errors.append('error must be null or contain code and message strings')
        if value.get('status') == 'failed' and error is None:
            errors.append('failed output requires error')
    return errors


def output_to_input(output: dict, skill_name: str) -> dict:
    """Carry a completed Skill's data and references into the next Skill."""
    errors = validate_envelope(output, 'output')
    if errors:
        raise ValueError('; '.join(errors))
    if output['status'] != 'completed':
        raise ValueError('only completed output can feed another skill')
    if skill_name not in BUSINESS_SKILLS:
        raise ValueError('unknown target skill')
    return {'schema_version': SCHEMA_VERSION, 'task_id': output['task_id'],
            'skill_name': skill_name, 'data': dict(output['data']),
            'references': [dict(ref) for ref in output['references']],
            'approval_required': True}
