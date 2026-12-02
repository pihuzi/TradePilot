"""Command line parsing and JSON output."""
import argparse
import json
import sqlite3
import sys
import xml.etree.ElementTree as ET
from database import connect
from domain.common import fail
from services.core import *
from task_runtime import begin_task, finish_task
from skill_runtime import CLI_SKILLS, begin_skill, finish_skill
from skills.invoke import invoke_skill, SkillInvocationError
from call_costs import task_cost
from config.settings import load_settings


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def dump(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main():
    try:
        default_db = load_settings().db_path
    except ValueError as exc:
        print(f'错误: {exc}', file=sys.stderr)
        sys.exit(1)
    parser = argparse.ArgumentParser(description='TradePilot 证据驱动海外 B2B 客户开发（无独立 Web UI）')
    parser.add_argument('--db', default=default_db, help='SQLite 路径')
    parser.add_argument('--retry-of', help='将本次执行关联到同类型失败任务的 task_id')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('开始开发客户', aliases=['start'], help='启动/恢复交互式引导')
    p.add_argument('--new', action='store_true', help='新建一轮（默认恢复上次未完成轮次）')
    p.add_argument('--run-id', type=int, help='恢复指定轮次')
    p.add_argument('--output', default='outputs', help='报告输出目录')
    p = sub.add_parser('icp-create'); p.add_argument('file')
    p = sub.add_parser('icp-approve'); p.add_argument('id', type=int); p.add_argument('--reviewer', required=True)
    p = sub.add_parser('discover'); p.add_argument('icp_id', type=int); p.add_argument('file')
    p = sub.add_parser('candidate-add'); p.add_argument('icp_id', type=int); p.add_argument('file')
    p = sub.add_parser('candidate-list'); p.add_argument('icp_id', type=int)
    p = sub.add_parser('candidate-promote'); p.add_argument('candidate_id', type=int); p.add_argument('file'); p.add_argument('--reviewer', required=True)
    p = sub.add_parser('search'); p.add_argument('icp_id', type=int); p.add_argument('--limit', type=int, default=10)
    p = sub.add_parser('fetch'); p.add_argument('company_id', type=int)
    p = sub.add_parser('evidence-add'); p.add_argument('company_id', type=int); p.add_argument('file')
    p = sub.add_parser('evidence-list'); p.add_argument('company_id', type=int); p.add_argument('--category')
    p = sub.add_parser('evidence-verify'); p.add_argument('id', type=int); p.add_argument('--reviewer', required=True)
    p = sub.add_parser('assess'); p.add_argument('company_id', type=int)
    p = sub.add_parser('qualify'); p.add_argument('company_id', type=int); p.add_argument('decision', choices=['qualified', 'rejected']); p.add_argument('--reviewer', required=True)
    p = sub.add_parser('contact-add'); p.add_argument('company_id', type=int); p.add_argument('file')
    p = sub.add_parser('contact-verify'); p.add_argument('id', type=int); p.add_argument('--reviewer', required=True)
    p = sub.add_parser('draft'); p.add_argument('company_id', type=int); p.add_argument('contact_id', type=int); p.add_argument('file')
    p = sub.add_parser('draft-approve'); p.add_argument('id', type=int); p.add_argument('--reviewer', required=True)
    p = sub.add_parser('send'); p.add_argument('id', type=int); p.add_argument('--daily-limit', type=int, default=20)
    p = sub.add_parser('feedback'); p.add_argument('company_id', type=int); p.add_argument('event'); p.add_argument('--note', default='')
    p = sub.add_parser('enrich-authorize'); p.add_argument('company_id', type=int); p.add_argument('provider'); p.add_argument('operation'); p.add_argument('--cost', type=float, required=True); p.add_argument('--budget', type=float, required=True); p.add_argument('--reviewer', required=True)
    p = sub.add_parser('report'); p.add_argument('company_id', type=int)
    sub.add_parser('stats')
    p = sub.add_parser('task-cost'); p.add_argument('task_id')
    p = sub.add_parser('token-usage', help='汇总 TradePilot 主动模型调用')
    p.add_argument('--task-id'); p.add_argument('--company-id', type=int)
    p.add_argument('--skill-name')
    p = sub.add_parser('token-baseline', help='查看指定 ICP 的模型用量基线')
    p.add_argument('icp_id', type=int)
    p = sub.add_parser('jev-evaluate', help='以人工标签评估已保存的 JEV 判断')
    p.add_argument('file')
    p = sub.add_parser('skill-invoke', help='执行统一 JSON Skill 调用'); p.add_argument('file')
    args = parser.parse_args()
    task_id = None
    skill_run_id = None
    try:
        with connect(args.db) as db:
            cmd = args.command
            if cmd in ('开始开发客户', 'start'):
                if args.retry_of:
                    fail('交互引导请使用原轮次恢复，不使用任务重试参数')
                from wizard import run
                run(db, new=args.new, run_id=args.run_id, output=args.output)
                return
            if cmd == 'skill-invoke':
                try:
                    result = invoke_skill(db, load(args.file))
                except SkillInvocationError as exc:
                    result = {'status': 'failed', 'error': {'code': exc.code, 'message': str(exc)}}
                except (ValueError, OSError) as exc:
                    result = {'status': 'failed', 'error': {'code': 'INVALID_INPUT', 'message': str(exc)}}
                dump(result)
                if result['status'] == 'failed':
                    sys.exit(1)
                return
            if cmd == 'token-usage':
                from services.token_monitor import usage_summary
                dump(usage_summary(db, task_id=args.task_id, company_id=args.company_id,
                                   skill_name=args.skill_name))
                return
            if cmd == 'token-baseline':
                from services.token_baseline import baseline_report
                dump(baseline_report(db, args.icp_id))
                return
            if cmd == 'jev-evaluate':
                from services.jev_quality import evaluate_labels
                dump(evaluate_labels(db, load(args.file)))
                return
            if cmd == 'send' and args.retry_of:
                fail('邮件发送重试需要先确认投递状态和幂等键')
            task_id = begin_task(db, f'cli.{cmd}', retry_of_task_id=args.retry_of)
            skill_run_id = begin_skill(db, task_id, CLI_SKILLS[cmd],
                                       {key: value for key, value in vars(args).items() if key != 'db'})
            if cmd == 'icp-create': result = icp_create(db, load(args.file))
            elif cmd == 'icp-approve': result = approve_icp(db, args.id, args.reviewer)
            elif cmd == 'discover': result = discover(db, args.icp_id, load(args.file))
            elif cmd == 'candidate-add': result = candidate_add(db, args.icp_id, load(args.file))
            elif cmd == 'candidate-list':
                row(db, 'SELECT id FROM icp_profiles WHERE id=?', (args.icp_id,))
                result = [dict(item) for item in db.execute('SELECT * FROM prospect_candidates WHERE icp_id=? ORDER BY id', (args.icp_id,))]
            elif cmd == 'candidate-promote': result = candidate_promote(db, args.candidate_id, load(args.file), args.reviewer)
            elif cmd == 'search': result = search_candidates(db, args.icp_id, args.limit)
            elif cmd == 'fetch': result = fetch_company(db, args.company_id)
            elif cmd == 'evidence-add':
                row(db, 'SELECT id FROM companies WHERE id=?', (args.company_id,))
                with db: evidence = add_evidence(db, args.company_id, load(args.file))
                result = {'company_id': args.company_id, 'status': 'recorded', 'evidence': evidence}
            elif cmd == 'evidence-list': result = list_evidence(db, args.company_id, args.category)
            elif cmd == 'evidence-verify':
                result = verify_evidence(db, args.id, args.reviewer)
            elif cmd == 'assess': result = assess(db, args.company_id)
            elif cmd == 'qualify': result = qualify(db, args.company_id, args.reviewer, args.decision)
            elif cmd == 'contact-add': result = contact(db, args.company_id, load(args.file))
            elif cmd == 'contact-verify': result = verify_contact(db, args.id, args.reviewer)
            elif cmd == 'draft':
                data = load(args.file)
                result = draft(db, args.company_id, args.contact_id, data.get('subject'), data.get('body'))
            elif cmd == 'draft-approve': result = approve_draft(db, args.id, args.reviewer)
            elif cmd == 'send': result = send(db, args.id, args.daily_limit)
            elif cmd == 'feedback': result = feedback(db, args.company_id, args.event, args.note)
            elif cmd == 'enrich-authorize': result = enrichment(db, args.company_id, args.provider, args.operation, args.cost, args.budget, args.reviewer)
            elif cmd == 'report': result = report(db, args.company_id)
            elif cmd == 'task-cost': result = task_cost(db, args.task_id)
            else: result = stats(db)
            finish_skill(db, skill_run_id, 'completed', result)
            finish_task(db, task_id, 'completed')
            dump(result)
    except (ValueError, KeyError, OSError, sqlite3.Error, ET.ParseError) as exc:
        if skill_run_id is not None:
            finish_skill(db, skill_run_id, 'failed', {'error': str(exc)})
        if task_id is not None:
            finish_task(db, task_id, 'failed', exc)
        print(f'错误: {exc}', file=sys.stderr)
        sys.exit(1)
