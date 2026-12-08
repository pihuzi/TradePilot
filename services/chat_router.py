"""Choose the chat action and business Skill from explicit intent and saved stage."""

from skill_runtime import STAGE_SKILLS


START = frozenset({'开始开发客户', '开始开发海外客户', '新建开发客户'})
CONTINUE = frozenset({'继续开发客户'})
STATUS = frozenset({'查看进度', '进度', '当前进度'})
INTEGRATION = frozenset({'配置外部服务', '配置供应商', '配置邮箱'})
APPROVAL_CHOICES = {
    'icp_approval': frozenset({'确认', '修改'}),
    'evidence_review': frozenset({'确认核验', '跳过'}),
    'qualification_review': frozenset({'通过', '拒绝'}),
}


def route_chat_input(payload, stage=None):
    if not isinstance(payload, dict):
        raise ValueError('输入必须为 JSON 对象')
    action = payload.get('action', 'status')
    normalized = payload
    if action == 'message':
        message = payload.get('value')
        if not isinstance(message, str) or not message.strip():
            raise ValueError('聊天消息不能为空')
        message = message.strip()
        if message in START:
            action, intent = 'start', 'start'
        elif stage in APPROVAL_CHOICES and message in {'继续', '继续开发客户'}:
            action, intent = 'status', 'clarify'
        elif message in CONTINUE:
            action, intent = 'status', 'continue'
        elif message in STATUS:
            action, intent = 'status', 'status'
        elif message in INTEGRATION:
            action, intent = 'integration-menu', 'integration_setup'
        elif stage in APPROVAL_CHOICES and message not in APPROVAL_CHOICES[stage]:
            action, intent = 'classify-intent', 'clarify'
        else:
            action, intent = 'reply', 'stage_reply'
        normalized = {'action': action, 'value': message}
        if intent == 'clarify':
            normalized = ({'action': 'status', 'clarify_approval': True}
                          if action == 'status' else
                          {'action': 'classify-intent', 'message': message,
                           'clarify_approval': True})
    elif action in ('start', 'status', 'reply', 'classify-intent', 'integration-menu', 'profile-update'):
        intent = {'start': 'start', 'status': 'status', 'reply': 'stage_reply',
                  'classify-intent': 'classify', 'integration-menu': 'integration_setup',
                  'profile-update': 'profile_update'}[action]
    else:
        raise ValueError('action 必须是 start/status/reply/message/classify-intent')
    skill = ('01-market-icp' if action in ('start', 'classify-intent', 'profile-update') else
             STAGE_SKILLS.get(stage) if action == 'reply' else None)
    return normalized, {'intent': intent, 'skill_name': skill,
                        'stage': stage, 'decision': 'clarify' if intent == 'clarify'
                        else 'execute' if action in ('start', 'reply', 'profile-update') else 'read_state'}
