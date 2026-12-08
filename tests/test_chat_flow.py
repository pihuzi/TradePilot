import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import chat_flow
import tradepilot as tp


class ChatFlow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.db = tp.connect(str(self.folder / 'chat.db'))
        self.conversation = 'studio-user-session-A'

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def call(self, action='reply', value=None):
        return chat_flow.step(self.db, self.conversation, {'action': action, 'value': value}, self.folder / 'outputs')

    def profile(self):
        self.call('start')
        for value in ('Factory', 'Industrial belt', 'Conveying', 'Germany', 'Machinery', 'Procurement'):
            result = self.call(value=value)
        self.assertEqual(result['stage'], 'icp_approval')
        self.call(value='确认')

    def test_full_conversation_with_evidence_and_report(self):
        self.profile()
        self.assertEqual(self.call('status')['stage'], 'candidate_choice')
        candidate = {'name': 'Example GmbH', 'website': 'https://example.org',
                     'source_url': 'https://example.org/about', 'country': 'Germany', 'industry': 'Machinery'}
        result = self.call(value=candidate)
        self.assertEqual(result['stage'], 'candidate_import')
        self.call(value='完成')
        self.assertEqual(self.call('status')['stage'], 'evidence_choice')
        self.call(value={'claim': 'Conveyor manufacturing',
                         'excerpt': 'We manufacture industrial belts for conveying',
                         'source_url': 'https://example.org/products',
                         'source_type': 'official_website', 'related_icp_criteria': [
                             {'key': 'product', 'value': 'Industrial belt'},
                             {'key': 'application', 'value': 'Conveying'},
                             {'key': 'company_types', 'value': 'manufacturer'}]})
        self.call(value='确认核验')
        result = self.call(value='评估')
        self.assertEqual(result['stage'], 'qualification_review')
        self.call(value='通过')
        self.call(value='完成')
        result = self.call(value='跳过')
        self.assertTrue(result['done'])
        folder = Path(result['output_dir'])
        for name in ('report.md', 'result.json', 'prospects.csv'):
            self.assertTrue((folder / name).exists())
        self.assertIn('Conveyor manufacturing', (folder / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(tp.stats(self.db)['qualified'], 1)
        self.assertEqual(tp.stats(self.db)['sent'], 0)
        self.assertEqual(self.call('status')['stage'], 'done')
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM skill_runs WHERE skill_name='05-acquisition-intelligence' AND status='completed'").fetchone()[0], 1)

    def test_pause_is_stable_and_restarts_with_new_run(self):
        self.profile()
        before = self.call('status')
        self.assertEqual(self.call(value='暂停')['stage'], before['stage'])
        self.assertEqual(self.call('start')['run_id'], before['run_id'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM icp_profiles').fetchone()[0], 1)

    def test_status_exposes_compact_confirmed_state_and_pending_approval(self):
        started = self.call('start')
        self.assertIn('supplier', started['missing_fields'])
        self.assertEqual(started['pending_approval'], None)
        for value in ('Factory', 'Industrial belt', 'Conveying', 'Germany', 'Machinery', 'Buyer'):
            result = self.call(value=value)
        self.assertEqual(result['pending_approval'], 'icp')
        self.assertEqual(result['missing_fields'], [])
        self.assertEqual(result['confirmed_parameters']['product'], 'Industrial belt')
        self.assertLess(len(result['summary']), 400)
        self.assertNotIn('body', result['summary'])
        resumed = self.call('status')
        self.assertEqual(resumed['summary'], result['summary'])

    def test_one_profile_update_keeps_multi_field_user_message_in_correct_fields(self):
        self.call('start')
        result = self.call('profile-update', {
            'supplier_website': 'www.example.org', 'product': 'PU belt',
            'countries': ['Indonesia'], 'company_types': ['distributor']})
        self.assertEqual(result['stage'], 'supplier')
        self.assertEqual(result['confirmed_parameters']['company_types'], ['distributor'])
        self.assertEqual(result['confirmed_parameters']['supplier_website'], 'https://www.example.org')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM icp_profiles').fetchone()[0], 0)
        self.assertEqual(self.call(value='Factory')['stage'], 'application')
        self.assertEqual(self.call(value='Conveying')['stage'], 'industries')
        self.assertEqual(self.call(value='Packaging')['stage'], 'roles')
        completed = self.call(value='Buyer')
        self.assertEqual(completed['stage'], 'icp_approval')
        self.assertEqual(completed['confirmed_parameters']['countries'], ['Indonesia'])

    def test_profile_revision_creates_new_draft_without_approving_or_resetting_fields(self):
        self.call('start')
        for value in ('Factory', 'PU belt', 'Conveying', 'Indonesia', 'Packaging', 'Buyer'):
            self.call(value=value)
        first = chat_flow.get(self.db, self.conversation)['state']['icp_id']
        result = self.call('profile-update', {
            'company_types': ['distributor'],
            'product_capabilities': ['官网显示 PU belt；https://example.org/product']})
        second = chat_flow.get(self.db, self.conversation)['state']['icp_id']
        self.assertNotEqual(first, second)
        self.assertEqual(result['stage'], 'icp_approval')
        self.assertEqual(result['confirmed_parameters']['company_types'], ['distributor'])
        self.assertEqual(result['confirmed_parameters']['product'], 'PU belt')
        self.assertEqual(result['pending_approval'], 'icp')
        self.assertEqual(self.db.execute('SELECT status FROM icp_profiles WHERE id=?', (second,)).fetchone()[0], 'draft')
        self.assertEqual(json.loads(self.db.execute('SELECT data FROM icp_profiles WHERE id=?', (second,)).fetchone()[0])['company_types'], ['distributor'])

    def test_profile_update_rejects_unknown_or_invalid_fields_without_mutating_state(self):
        self.call('start')
        for value in ({'company_types': 'distributor'}, {'status': 'approved'}):
            with self.assertRaises(ValueError):
                self.call('profile-update', value)
        self.assertEqual(chat_flow.get(self.db, self.conversation)['state'], {})

    def test_invalid_input_does_not_advance(self):
        self.call('start')
        with self.assertRaises(ValueError):
            self.call(value='')
        self.assertEqual(self.call('status')['stage'], 'supplier')
        self.profile()
        with self.assertRaises(ValueError):
            self.call(value='完成')
        self.assertEqual(self.call('status')['stage'], 'candidate_choice')
        self.call(value='准备录入')
        with self.assertRaises(ValueError):
            self.call(value='完成')
        self.assertEqual(self.call('status')['stage'], 'candidate_import')

    def test_unverified_prospect_is_not_qualified(self):
        self.profile()
        self.call(value={'name': 'Example', 'website': 'https://example.org',
                         'source_url': 'https://example.org/about', 'country': 'Germany', 'industry': 'Machinery'})
        self.call(value='完成')
        result = self.call(value='评估')
        self.assertEqual(result['stage'], 'next_company')
        self.call(value='完成')
        self.assertEqual(self.call('status')['stage'], 'draft_choice')
        self.assertEqual(self.call(value='草稿')['stage'], 'draft_choice')
        result = self.call(value='跳过')
        self.assertTrue(result['done'])
        self.assertEqual(tp.stats(self.db)['qualified'], 0)

    def test_conversation_isolation(self):
        self.call('start')
        self.call(value='Factory A')
        self.conversation = 'studio-user-session-B'
        self.assertEqual(self.call('start')['stage'], 'supplier')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM chat_runs').fetchone()[0], 2)

    def test_message_entry_routes_explicit_commands_and_stage_answers(self):
        result = self.call('message', '开始开发客户')
        self.assertEqual(result['stage'], 'supplier')
        self.assertEqual(result['chat_route']['skill_name'], '01-market-icp')
        result = self.call('message', 'Factory')
        self.assertEqual(result['stage'], 'product')
        self.assertEqual(result['chat_route']['skill_name'], '01-market-icp')
        status = self.call('message', '查看进度')
        self.assertEqual(status['stage'], 'product')
        self.assertIsNone(status['chat_route']['skill_name'])
        self.assertEqual(self.call('message', '继续开发客户')['stage'], 'product')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM chat_runs').fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM model_route_decisions WHERE operation='chat.step' AND engine='rules' AND status='completed'").fetchone()[0], 4)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM skill_runs').fetchone()[0], 2)
        self.assertNotIn('Factory', self.db.execute(
            'SELECT input_json FROM skill_runs ORDER BY created_at DESC LIMIT 1').fetchone()[0])

    def test_overseas_start_phrase_enters_first_question(self):
        result = self.call('message', '开始开发海外客户')
        self.assertEqual(result['stage'], 'supplier')
        self.assertIn('名称', result['question'])

    def test_continue_does_not_approve_pending_icp(self):
        self.call('start')
        for value in ('Factory', 'PU belt', 'Conveying', 'Indonesia', 'Packaging', 'Buyer'):
            self.call(value=value)
        with patch('services.jev_structured.review_structured',
                   side_effect=AssertionError('generic continue must not invoke intent model')):
            result = self.call('message', '继续')
        self.assertEqual(result['stage'], 'icp_approval')
        self.assertEqual(result['pending_approval'], 'icp')
        self.assertIn('明确', result['notice'])
        self.assertIsNone(result['chat_route']['skill_name'])
        self.assertEqual(self.db.execute("SELECT count(*) FROM approval_records WHERE object_type='icp'").fetchone()[0], 0)

    def test_resuming_qualification_review_shows_candidate_evidence_without_approving(self):
        self.profile()
        self.call(value={'name': 'Example GmbH', 'website': 'https://example.org',
                         'source_url': 'https://example.org/about', 'country': 'Germany',
                         'industry': 'Machinery'})
        self.call(value='完成')
        self.call(value={'claim': 'Conveyor manufacturing',
                         'excerpt': 'We manufacture industrial belts for conveying',
                         'source_url': 'https://example.org/products',
                         'source_type': 'official_website', 'related_icp_criteria': [
                             {'key': 'product', 'value': 'Industrial belt'},
                             {'key': 'application', 'value': 'Conveying'},
                             {'key': 'company_types', 'value': 'manufacturer'}]})
        self.call(value='确认核验')
        self.assertEqual(self.call(value='评估')['stage'], 'qualification_review')
        resumed = self.call('message', '继续')
        self.assertEqual(resumed['stage'], 'qualification_review')
        self.assertIn('Example GmbH', resumed['question'])
        candidate = resumed['qualification_candidate']
        self.assertEqual(candidate['name'], 'Example GmbH')
        self.assertEqual(candidate['website'], 'https://example.org')
        self.assertGreater(candidate['score'], 0)
        self.assertIn('ICP 匹配度', candidate['rationale'])
        self.assertIsInstance(candidate['unverified_dimensions'], list)
        self.assertEqual(candidate['evidence'][0]['source_url'], 'https://example.org/products')
        self.assertEqual(self.db.execute("SELECT count(*) FROM approval_records WHERE object_type='qualification'").fetchone()[0], 0)

    def test_reconfirmed_icp_resumes_existing_pending_qualification(self):
        self.profile()
        self.call(value={'name': 'Example GmbH', 'website': 'https://example.org',
                         'source_url': 'https://example.org/about', 'country': 'Germany',
                         'industry': 'Machinery'})
        self.call(value='完成')
        self.call(value={'claim': 'Conveyor manufacturing',
                         'excerpt': 'We manufacture industrial belts for conveying',
                         'source_url': 'https://example.org/products',
                         'source_type': 'official_website', 'related_icp_criteria': [
                             {'key': 'product', 'value': 'Industrial belt'},
                             {'key': 'application', 'value': 'Conveying'},
                             {'key': 'company_types', 'value': 'manufacturer'}]})
        self.call(value='确认核验')
        self.assertEqual(self.call(value='评估')['stage'], 'qualification_review')
        run = chat_flow.get(self.db, self.conversation)
        icp_id = run['state']['icp_id']
        run['stage'] = 'icp_approval'
        run['state']['resume_after_icp_approval'] = {'icp_id': icp_id,
                                                     'stage': 'qualification_review'}
        chat_flow.store(self.db, run)
        self.db.execute("UPDATE icp_profiles SET status='draft' WHERE id=?", (icp_id,))
        self.db.commit()
        self.assertEqual(self.call('message', '继续')['stage'], 'icp_approval')
        resumed = self.call('message', '确认')
        self.assertEqual(resumed['stage'], 'qualification_review')
        self.assertEqual(resumed['qualification_candidate']['name'], 'Example GmbH')
        self.assertEqual(self.db.execute("SELECT count(*) FROM approval_records WHERE object_type='qualification'").fetchone()[0], 0)

    def test_chat_approval_audit_does_not_claim_authenticated_human(self):
        self.profile()
        reviewer = self.db.execute("SELECT reviewer FROM approval_records WHERE object_type='icp' ORDER BY id DESC LIMIT 1").fetchone()['reviewer']
        self.assertIn('来源未验真', reviewer)

    def test_agent_evidence_review_is_attributed_to_agent(self):
        self.profile()
        self.call(value={'name': 'Example', 'website': 'https://example.org',
                         'source_url': 'https://example.org/about', 'country': 'Germany',
                         'industry': 'Machinery'})
        self.call(value='完成')
        self.call(value={'claim': 'Conveyor business', 'excerpt': 'We make conveyor belts',
                         'source_url': 'https://example.org/products',
                         'source_type': 'official_website'})
        self.assertIsNone(self.call('status')['pending_approval'])
        result = self.call(value='确认核验')
        row = self.db.execute("SELECT reviewer FROM approval_records WHERE object_type='evidence' ORDER BY id DESC LIMIT 1").fetchone()
        self.assertIn('Agent', row['reviewer'])
        self.assertIn('助手', result['notice'])

    def test_unclear_message_keeps_approval_stage(self):
        from providers.jev_provider import JevError
        self.call('start')
        for value in ('Factory', 'Industrial belt', 'Conveying', 'Germany', 'Machinery', 'Buyer'):
            self.call(value=value)
        with patch('services.jev_structured.JevProvider.from_environment',
                   side_effect=JevError('studio_unavailable')):
            result = self.call('message', '请帮我判断是否应该确认')
        self.assertEqual(result['stage'], 'icp_approval')
        self.assertIsNotNone(result.get('intent_advice'))
        self.assertEqual(result['chat_route']['intent'], 'clarify')
        self.assertEqual(result['chat_route']['skill_name'], '01-market-icp')
        self.assertEqual(self.call('status')['stage'], 'icp_approval')

    def test_message_dispatches_to_stage_skill_across_business_flow(self):
        self.profile()
        candidate = self.call('message', '暂停')
        self.assertEqual(candidate['chat_route']['skill_name'], '02-prospect-discovery')
        self.assertEqual(candidate['stage'], 'candidate_choice')
        self.assertEqual(candidate['chat_route']['intent'], 'stage_reply')


if __name__ == '__main__':
    unittest.main()
