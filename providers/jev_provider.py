"""Authenticated bridge to Ekko Studio's configured JEV service."""

import json
import math
import os
import socket
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class JevError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(f'JEV 服务调用失败：{code}')


def _valid_questions(questions):
    if not isinstance(questions, dict) or not questions:
        raise ValueError('JEV 至少需要一个问题')
    for key, question in questions.items():
        if not isinstance(key, str) or not key or not isinstance(question, dict):
            raise ValueError('JEV 问题格式无效')
        kind = question.get('type')
        criteria = question.get('criteria')
        if kind == 'choice':
            if not isinstance(criteria, dict) or not 2 <= len(criteria) <= 255:
                raise ValueError('choice 需要 2 至 255 个选项')
        elif kind == 'score':
            if not isinstance(criteria, list) or len(criteria) < 2:
                raise ValueError('score 需要至少两个等级')
        elif kind == 'noul':
            if criteria is not None and (not isinstance(criteria, dict) or
                                         set(criteria) - {'true', 'false'}):
                raise ValueError('noul 标准无效')
        else:
            raise ValueError('JEV 问题类型无效')
        if not isinstance(question.get('instructions'), str) or not question['instructions'].strip():
            raise ValueError('JEV 问题缺少 instructions')


def _valid_answers(questions, result):
    answers = result.get('answers') if isinstance(result, dict) else None
    if not isinstance(answers, dict) or set(answers) != set(questions):
        raise JevError('invalid_response')
    for key, question in questions.items():
        answer = answers[key]
        if not isinstance(answer, dict) or answer.get('type') != question['type']:
            raise JevError('invalid_response')
        kind = question['type']
        def probability(value):
            return (isinstance(value, (float, int)) and not isinstance(value, bool)
                    and math.isfinite(value) and 0 <= value <= 1)
        if kind == 'noul':
            value = answer.get('noul')
            if not probability(value):
                raise JevError('invalid_response')
        else:
            confidence = answer.get('confidence')
            if not probability(confidence):
                raise JevError('invalid_response')
            if kind == 'choice' and answer.get('choice') not in question['criteria']:
                raise JevError('invalid_response')
            if kind == 'score' and (not isinstance(answer.get('score'), (float, int)) or
                                    isinstance(answer['score'], bool) or
                                    not math.isfinite(answer['score']) or
                                    not 0 <= answer['score'] <= len(question['criteria']) - 1):
                raise JevError('invalid_response')
        if 'probabilities' in answer:
            values = answer['probabilities']
            if (not isinstance(values, dict) or not values or
                    any(not probability(item) for item in values.values()) or
                    not math.isclose(sum(values.values()), 1, abs_tol=0.01)):
                raise JevError('invalid_response')
            if kind == 'choice' and set(values) != set(question['criteria']):
                raise JevError('invalid_response')
        if 'confidence' in answer and not probability(answer['confidence']):
            raise JevError('invalid_response')
    if not isinstance(result.get('model'), str) or not result['model'].strip():
        raise JevError('invalid_response')
    if 'model_version' in result and (not isinstance(result['model_version'], str) or
                                      not result['model_version'].strip()):
        raise JevError('invalid_response')
    usage = result.get('usage', {})
    if not isinstance(usage, dict) or any(
            key in usage and (type(usage[key]) is not int or usage[key] < 0)
            for key in ('input_tokens', 'output_tokens', 'cached_tokens')):
        raise JevError('invalid_response')
    return result


class JevProvider:
    name = 'studio_jev'

    @classmethod
    def from_environment(cls, env=None):
        values = os.environ if env is None else env
        url = values.get('TRADEPILOT_STUDIO_URL')
        if not url:
            raise JevError('studio_url_missing')
        return cls(base_url=url, token=values.get('TRADEPILOT_STUDIO_TOKEN', ''))

    def __init__(self, *, base_url, token, timeout=15, max_retries=2,
                 backoff_seconds=0.25, opener=urlopen):
        parsed = urlsplit(base_url)
        if (parsed.scheme not in ('http', 'https') or not parsed.netloc or
                parsed.path not in ('', '/') or parsed.username or parsed.password or
                parsed.query or parsed.fragment):
            raise ValueError('Studio 地址无效')
        if parsed.scheme == 'http' and parsed.hostname not in ('localhost', '127.0.0.1', '::1'):
            raise ValueError('HTTP Studio 地址仅允许本机')
        if not isinstance(token, str) or not token.strip():
            raise JevError('auth_missing')
        if not 0 <= max_retries <= 5 or timeout <= 0 or backoff_seconds < 0:
            raise ValueError('JEV 超时或重试配置无效')
        self.endpoint = base_url.rstrip('/') + '/api/studio/jev/evaluate'
        self.token = token.strip()
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.opener = opener

    def evaluate(self, state, questions, *, model=None):
        _valid_questions(questions)
        payload = {'state': state, 'questions': questions}
        if model is not None:
            if not isinstance(model, str) or not model.strip():
                raise ValueError('JEV model 无效')
            payload['model'] = model
        try:
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
        except (TypeError, ValueError) as error:
            raise ValueError('JEV state 必须是可序列化的 JSON') from error
        request = Request(self.endpoint, data=body,
                          headers={'Content-Type': 'application/json',
                                   'Authorization': 'Bearer ' + self.token}, method='POST')
        for attempt in range(self.max_retries + 1):
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    result = json.loads(response.read(1024 * 1024))
                validated = _valid_answers(questions, result)
                return {'model': validated['model'],
                        'model_version': validated.get('model_version', validated['model']),
                        'answers': validated['answers'], 'usage': validated.get('usage', {}),
                        'cost': None}
            except HTTPError as error:
                error.close()
                code = ('auth_failed' if error.code in (401, 403) else
                        'payment_required' if error.code == 402 else
                        'invalid_request' if error.code in (400, 422) else
                        'rate_limited' if error.code == 429 else
                        'server_error' if error.code >= 500 else 'http_error')
                if (error.code != 429 and error.code < 500) or attempt == self.max_retries:
                    raise JevError(code) from None
            except (URLError, socket.timeout, TimeoutError):
                if attempt == self.max_retries:
                    raise JevError('network_error') from None
            except (ValueError, UnicodeDecodeError):
                raise JevError('invalid_response') from None
            sleep(self.backoff_seconds * (2 ** attempt))
        raise JevError('unavailable')
