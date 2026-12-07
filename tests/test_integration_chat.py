"""User opt-in and credential isolation for chat configured integrations."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import chat_flow
import tradepilot as tp


class IntegrationChatTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = tp.connect(str(self.root / 'tradepilot.db'))
        self.conversation = 'studio-user-A'
        self.env = patch.dict(os.environ, {'TRADEPILOT_SECRETS_DIR': str(self.root / 'secrets')})
        self.env.start()
        chat_flow.step(self.db, self.conversation, {'action': 'start'})

    def tearDown(self):
        self.env.stop()
        self.db.close()
        self.temp.cleanup()

    def message(self, value):
        return chat_flow.step(self.db, self.conversation, {'action': 'message', 'value': value})

    def test_skip_keeps_business_stage_and_does_not_create_credentials(self):
        self.message('配置外部服务')
        result = self.message('跳过')
        self.assertEqual(result['stage'], 'supplier')
        self.assertNotIn('integration_setup', chat_flow.get(self.db, self.conversation)['state'])
        self.assertFalse((self.root / 'secrets').exists())

    def test_declining_paid_service_after_icp_keeps_public_discovery_available(self):
        for value in ('Factory', 'Belt', 'Conveyor', 'Germany', 'Machinery', 'Buyer', '确认'):
            self.message(value)
        result = self.message('不使用')
        self.assertEqual(result['stage'], 'candidate_choice')
        self.assertEqual(result['integrations'], {})
        self.assertIn('搜索', result['question'])

    def test_apollo_configuration_requires_confirm_and_never_enters_database(self):
        self.message('配置外部服务')
        self.message('Apollo')
        self.message('max_calls=3')
        secret = 'apollo-secret-example-123'
        self.message(secret)
        pending = self.message('查看进度')
        self.assertEqual(pending['integration_status'], 'awaiting_confirmation')
        self.assertNotIn(secret, json.dumps(pending))
        result = self.message('确认启用')
        self.assertEqual(result['stage'], 'supplier')
        self.assertEqual(result['integrations']['apollo']['max_calls'], 3)
        self.assertNotIn(secret, json.dumps(result))
        for table in ('chat_runs', 'skill_runs', 'task_runs'):
            rows = self.db.execute(f'SELECT * FROM {table}').fetchall()
            self.assertNotIn(secret, repr([tuple(row) for row in rows]))
        files = list((self.root / 'secrets').iterdir())
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].stat().st_mode & 0o777, 0o600)

    def test_mailbox_requires_account_and_authorization_before_activation(self):
        self.message('配置外部服务')
        self.message('IMAP')
        with self.assertRaises(ValueError):
            self.message('host=imap.example.com;mailbox=sales@example.com')
        self.assertEqual(self.message('查看进度')['integration_status'], 'awaiting_details')
        self.message('host=imap.example.com;port=993;mailbox=sales@example.com;user=sales@example.com;authorized_by=Owner')
        self.message('app-password-123')
        result = self.message('确认启用')
        self.assertEqual(result['integrations']['imap']['mailbox'], 'sales@example.com')
        self.assertNotIn('app-password-123', json.dumps(result))

    def test_smtp_details_can_be_answered_one_field_at_a_time(self):
        self.message('配置外部服务')
        result = self.message('SMTP')
        self.assertIn('服务器', result['question'])
        self.assertIn('端口', self.message('smtp.example.org')['question'])
        self.assertIn('发件地址', self.message('465')['question'])
        self.message('sales@example.org')
        self.message('sales@example.org')
        result = self.message('Owner')
        self.assertEqual(result['integration_status'], 'awaiting_secret')
        self.message('app-password')
        result = self.message('确认启用')
        self.assertEqual(result['integrations']['smtp']['host'], 'smtp.example.org')

    def test_cancel_pending_secret_removes_it_and_does_not_enable_vendor(self):
        self.message('配置外部服务')
        self.message('Hunter')
        self.message('max_calls=1')
        self.message('hunter-secret-example')
        self.message('取消')
        self.assertFalse(list((self.root / 'secrets').iterdir()))
        self.assertNotIn('hunter', self.message('查看进度')['integrations'])

    def test_cancel_reconfiguration_preserves_previous_enabled_secret(self):
        for value in ('配置外部服务', 'Hunter', 'max_calls=2',
                      'original-secret', '确认启用'):
            self.message(value)
        from services.integration_config import read_secret
        self.message('配置外部服务')
        self.message('Hunter')
        self.message('max_calls=3')
        self.message('replacement-secret')
        self.message('取消')
        self.assertEqual(read_secret(self.conversation, 'hunter'), 'original-secret')
        self.assertEqual(self.message('查看进度')['integrations']['hunter']['max_calls'], 2)

    def test_confirmed_config_survives_starting_next_business_run(self):
        for value in ('配置外部服务', 'Hunter', 'max_calls=2',
                      'hunter-key', '确认启用'):
            self.message(value)
        run = chat_flow.get(self.db, self.conversation)
        run['stage'] = 'done'
        chat_flow.store(self.db, run)
        restarted = self.message('开始开发客户')
        self.assertEqual(restarted['integrations']['hunter']['max_calls'], 2)

    def test_explicit_disable_revokes_secret_and_future_use(self):
        for value in ('配置外部服务', 'Hunter', 'max_calls=2',
                      'hunter-key', '确认启用'):
            self.message(value)
        self.message('配置外部服务')
        result = self.message('停用Hunter')
        self.assertEqual(result['integration_status'], 'awaiting_disable_confirmation')
        result = self.message('确认停用')
        self.assertNotIn('hunter', result['integrations'])
        from services.integration_config import read_secret
        with self.assertRaises(ValueError):
            read_secret(self.conversation, 'hunter')


if __name__ == '__main__':
    unittest.main()
