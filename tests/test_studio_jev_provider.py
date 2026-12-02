"""JEV provider uses Studio's authenticated endpoint and validates answers."""

import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from tests.skill_scenario_fixture import SkillScenario


class _Handler(BaseHTTPRequestHandler):
    calls = []
    statuses = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        request = json.loads(body)
        type(self).calls.append((self.path, self.headers.get('Authorization'), request))
        status = type(self).statuses.pop(0) if type(self).statuses else 200
        result = {'model': 'jev-2026-11', 'answers': {
            'kind': {'type': 'choice', 'choice': 'manufacturer', 'confidence': 0.91,
                     'probabilities': {'manufacturer': 0.91, 'other': 0.09}},
            'relevant': {'type': 'noul', 'noul': 0.84}},
            'usage': {'input_tokens': 28, 'output_tokens': 3}}
        result['answers'] = {key: value for key, value in result['answers'].items()
                             if key in request['questions']}
        content = json.dumps(result).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):
        pass


class StudioJevProviderTests(SkillScenario):
    def setUp(self):
        super().setUp()
        _Handler.calls = []
        _Handler.statuses = []
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        super().tearDown()

    def provider(self, **kwargs):
        from providers.jev_provider import JevProvider
        return JevProvider(base_url=f'http://127.0.0.1:{self.server.server_port}',
                           token='studio-test-token', **kwargs)

    def test_batches_questions_once_and_records_studio_model(self):
        from services.model_gateway import ModelGateway
        questions = {'kind': {'type': 'choice', 'instructions': 'Company role?',
                              'criteria': {'manufacturer': 'Makes goods', 'other': 'Other'}},
                     'relevant': {'type': 'noul', 'instructions': 'Relevant?'}}
        result = ModelGateway(self.db, self.provider()).evaluate(
            {'company_name': 'Example GmbH'}, questions, operation='candidate_review',
            skill_name='02-prospect-discovery')
        self.assertEqual(result['answers']['kind']['choice'], 'manufacturer')
        self.assertEqual(result['usage']['input_tokens'], 28)
        self.assertEqual(len(_Handler.calls), 1)
        path, auth, body = _Handler.calls[0]
        self.assertEqual(path, '/api/studio/jev/evaluate')
        self.assertEqual(auth, 'Bearer studio-test-token')
        self.assertEqual(set(body['questions']), {'kind', 'relevant'})
        self.assertEqual(self.db.execute('SELECT model_version FROM llm_usage').fetchone()[0],
                         'jev-2026-11')

    def test_401_does_not_retry_or_expose_token(self):
        from providers.jev_provider import JevError
        _Handler.statuses = [401]
        with self.assertRaises(JevError) as raised:
            self.provider().evaluate({'name': 'Example'},
                {'relevant': {'type': 'noul', 'instructions': 'Relevant?'}})
        self.assertEqual(raised.exception.code, 'auth_failed')
        self.assertEqual(len(_Handler.calls), 1)
        self.assertNotIn('studio-test-token', str(raised.exception))

    def test_429_retries_with_same_request(self):
        _Handler.statuses = [429, 200]
        result = self.provider(max_retries=1, backoff_seconds=0).evaluate(
            {'name': 'Example'}, {'relevant': {'type': 'noul', 'instructions': 'Relevant?'}})
        self.assertEqual(result['answers']['relevant']['noul'], 0.84)
        self.assertEqual(len(_Handler.calls), 2)
        self.assertEqual(_Handler.calls[0][2], _Handler.calls[1][2])

    def test_invalid_questions_rejected_before_network(self):
        with self.assertRaises(ValueError):
            self.provider().evaluate({}, {'kind': {'type': 'choice', 'criteria': {'only': 'One'}}})
        self.assertEqual(_Handler.calls, [])

    def test_rejects_nonlocal_plain_http_and_url_credentials(self):
        from providers.jev_provider import JevProvider
        for url in ('http://example.org', 'http://name:secret@127.0.0.1:3030',
                    'https://studio.example.org/?token=secret'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                JevProvider(base_url=url, token='studio-test-token')

    def test_422_is_not_retried(self):
        from providers.jev_provider import JevError
        _Handler.statuses = [422]
        with self.assertRaises(JevError) as raised:
            self.provider(max_retries=2, backoff_seconds=0).evaluate({'name': 'Example'},
                {'relevant': {'type': 'noul', 'instructions': 'Relevant?'}})
        self.assertEqual(raised.exception.code, 'invalid_request')
        self.assertEqual(len(_Handler.calls), 1)

    def test_environment_factory_requires_studio_access_token(self):
        from providers.jev_provider import JevProvider, JevError
        with self.assertRaises(JevError) as raised:
            JevProvider.from_environment({'TRADEPILOT_STUDIO_URL':
                f'http://127.0.0.1:{self.server.server_port}'})
        self.assertEqual(raised.exception.code, 'auth_missing')

    def test_rejects_invalid_probabilities_and_usage(self):
        from providers.jev_provider import JevError, _valid_answers
        questions = {'kind': {'type': 'choice', 'criteria': {'a': 'A', 'b': 'B'}}}
        base = {'model': 'jev-version', 'answers': {'kind': {
            'type': 'choice', 'choice': 'a', 'confidence': 0.8,
            'probabilities': {'a': 0.8, 'b': 0.2}}}}
        for bad in ({'a': math.nan, 'b': 0.2}, {'a': 0.8, 'wrong': 0.2},
                    {'a': 0.8, 'b': 0.8}):
            with self.subTest(probabilities=bad), self.assertRaises(JevError):
                _valid_answers(questions, {**base, 'answers': {'kind': {
                    **base['answers']['kind'], 'probabilities': bad}}})
        for bad in ({'input_tokens': -1}, {'output_tokens': 1.5},
                    {'cached_tokens': True}, 'unknown'):
            with self.subTest(usage=bad), self.assertRaises(JevError):
                _valid_answers(questions, {**base, 'usage': bad})

    def test_uses_actual_model_version_when_studio_supplies_it(self):
        from providers.jev_provider import _valid_answers
        questions = {'relevant': {'type': 'noul'}}
        result = _valid_answers(questions, {'model': 'jev-latest',
            'model_version': 'jev-2026-11', 'answers': {
                'relevant': {'type': 'noul', 'noul': 0.7}},
            'usage': {'input_tokens': 1, 'output_tokens': 0}})
        self.assertEqual(result['model_version'], 'jev-2026-11')


if __name__ == '__main__':
    import unittest
    unittest.main()
