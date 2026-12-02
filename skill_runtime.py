"""Persist a Skill invocation's input, output and final status."""
import json
from uuid import uuid4

from task_runtime import now
from skills.versions import skill_version


CLI_SKILLS = {
    'jev-review-icp': '01-market-icp',
    'icp-create': '01-market-icp', 'icp-approve': '01-market-icp',
    'discover': '02-prospect-discovery', 'candidate-add': '02-prospect-discovery',
    'candidate-list': '02-prospect-discovery', 'candidate-promote': '02-prospect-discovery',
    'search': '02-prospect-discovery',
    'discover-sources': '02-prospect-discovery',
    'jev-review-company': '02-prospect-discovery',
    'jev-review-batch': '02-prospect-discovery',
    'fetch': '03-prospect-research', 'evidence-add': '03-prospect-research',
    'evidence-list': '03-prospect-research', 'evidence-verify': '03-prospect-research',
    'assess': '03-prospect-research', 'qualify': '03-prospect-research',
    'research-site': '03-prospect-research',
    'cross-validate': '03-prospect-research',
    'research-report': '03-prospect-research',
    'evidence-review-negative': '03-prospect-research',
    'report': '03-prospect-research',
    'contact-add': '04-outreach-followup', 'contact-verify': '04-outreach-followup',
    'contact-delivery-record': '04-outreach-followup',
    'sales-state': '04-outreach-followup',
    'send-stop': '04-outreach-followup', 'send-resume': '04-outreach-followup',
    'bounce-record': '04-outreach-followup',
    'send-result': '04-outreach-followup',
    'mailbox-sync': '04-outreach-followup',
    'reply-evidence': '04-outreach-followup',
    'followup-list': '04-outreach-followup',
    'followup-schedule': '04-outreach-followup', 'followup-due': '04-outreach-followup',
    'followup-confirm': '04-outreach-followup', 'followup-complete': '04-outreach-followup',
    'opportunity-create': '04-outreach-followup', 'opportunity-update': '04-outreach-followup',
    'opportunity-list': '04-outreach-followup',
    'contact-enrich': '04-outreach-followup',
    'draft': '04-outreach-followup', 'draft-approve': '04-outreach-followup',
    'draft-generate': '04-outreach-followup',
    'send': '04-outreach-followup',
    'reply-import': '04-outreach-followup',
    'jev-review-reply': '04-outreach-followup',
    'jev-review-feedback': '05-acquisition-intelligence',
    'feedback': '05-acquisition-intelligence', 'enrich-authorize': '05-acquisition-intelligence',
    'stats': '05-acquisition-intelligence',
    'report-acquisition': '05-acquisition-intelligence',
    'report-acquisition-period': '05-acquisition-intelligence',
    'task-cost': '05-acquisition-intelligence',
}

STAGE_SKILLS = {
    'supplier': '01-market-icp', 'product': '01-market-icp',
    'application': '01-market-icp', 'countries': '01-market-icp',
    'industries': '01-market-icp', 'roles': '01-market-icp',
    'icp_approval': '01-market-icp', 'profile': '01-market-icp',
    'approval': '01-market-icp',
    'candidate_choice': '02-prospect-discovery',
    'candidate_import': '02-prospect-discovery', 'discovery': '02-prospect-discovery',
    'evidence_choice': '03-prospect-research',
    'evidence_review': '03-prospect-research',
    'qualification_review': '03-prospect-research',
    'next_company': '03-prospect-research', 'research': '03-prospect-research',
    'draft_choice': '04-outreach-followup', 'draft_input': '04-outreach-followup',
    'outreach': '04-outreach-followup',
    'export': '05-acquisition-intelligence',
}


def begin_skill(db, task_id, skill_name, skill_input):
    skill_run_id = str(uuid4())
    version = skill_version(skill_name)
    with db:
        db.execute('''INSERT INTO skill_runs(
            skill_run_id,task_id,skill_name,skill_version,input_json,status,created_at)
            VALUES(?,?,?,?,?,'running',?)''',
            (skill_run_id, task_id, skill_name, version,
             json.dumps(skill_input, ensure_ascii=False, default=str), now()))
    return skill_run_id


def finish_skill(db, skill_run_id, status, output=None):
    if status not in ('completed', 'failed'):
        raise ValueError('无效 Skill 状态')
    with db:
        db.execute('''UPDATE skill_runs SET status=?,output_json=?,finished_at=?
            WHERE skill_run_id=? AND status='running' ''',
            (status, json.dumps(output, ensure_ascii=False, default=str)
             if output is not None else None, now(), skill_run_id))
