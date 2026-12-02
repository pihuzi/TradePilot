"""A preflight token budget is exact only with the selected provider's counter."""

import json


def check_budget(state, questions, *, provider, model=None, max_tokens=None):
    if max_tokens is not None and (type(max_tokens) is not int or max_tokens < 1):
        raise ValueError('Token 预算必须是正整数')
    payload = {'state': state, 'questions': questions}
    if model is not None:
        payload['model'] = model
    serialized = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    counter = getattr(provider, 'count_input_tokens', None)
    count = counter(state, questions, model=model) if callable(counter) else None
    if count is not None and (type(count) is not int or count < 0):
        raise ValueError('Provider 返回的 Token 计数无效')
    if max_tokens is not None:
        if count is None:
            raise ValueError('所选模型没有准确 Token 计数器；无法执行严格 Token 预算')
        if count > max_tokens:
            raise ValueError('请求超过 Token 预算；请缩小证据范围或人工复核')
    return {'input_tokens': count, 'exact': count is not None,
            'serialized_characters': len(serialized)}
