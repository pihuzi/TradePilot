"""Compare stored JEV answers with human labels; never authorize a route."""

import json


THRESHOLDS = (0.5, 0.7, 0.9)


def _ratio(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def evaluate_labels(db, labels):
    """Read a JSON label array with evaluation_id, question and expected fields."""
    if not isinstance(labels, list) or not 1 <= len(labels) <= 1000:
        raise ValueError('人工标签必须是 1 至 1000 条的数组')
    grouped = {}
    seen = set()
    for label in labels:
        if not isinstance(label, dict) or set(label) != {'evaluation_id', 'question', 'expected'}:
            raise ValueError('人工标签字段无效')
        identifier, question, expected = (label['evaluation_id'], label['question'],
                                          label['expected'])
        if not isinstance(identifier, str) or not isinstance(question, str):
            raise ValueError('判断 ID 或问题名称无效')
        key = (identifier, question)
        if key in seen:
            raise ValueError('同一判断的问题不能重复标注')
        seen.add(key)
        row = db.execute("SELECT answers_json FROM jev_evaluations WHERE id=? AND status='completed'",
                         (identifier,)).fetchone()
        if row is None:
            raise ValueError('JEV 判断不存在或未完成')
        answer = json.loads(row['answers_json']).get(question)
        if not isinstance(answer, dict):
            raise ValueError('标注的问题不存在')
        kind = answer.get('type')
        if kind == 'noul':
            if type(expected) is not bool:
                raise ValueError('noul 标签必须为布尔值')
            prediction = answer.get('noul')
            if type(prediction) not in (int, float) or not 0 <= prediction <= 1:
                raise ValueError('保存的 JEV 答案无效')
        elif kind == 'choice':
            options = answer.get('probabilities')
            if not isinstance(expected, str) or (isinstance(options, dict) and
                                                    expected not in options):
                raise ValueError('choice 标签必须属于候选项')
            prediction = answer.get('choice')
            if not isinstance(prediction, str):
                raise ValueError('保存的 JEV 答案无效')
        elif kind == 'score':
            if type(expected) is not int or expected < 0:
                raise ValueError('score 标签必须是非负整数等级')
            raw = answer.get('score')
            if type(raw) not in (int, float) or raw < 0:
                raise ValueError('保存的 JEV 答案无效')
            prediction = round(raw)
        else:
            raise ValueError('不支持的 JEV 答案类型')
        item = grouped.setdefault(question, {'type': kind, 'pairs': []})
        if item['type'] != kind:
            raise ValueError('同名问题的类型不一致')
        item['pairs'].append((expected, prediction))
    report = {}
    for question, item in sorted(grouped.items()):
        pairs = item['pairs']
        if item['type'] == 'noul':
            thresholds = {}
            for threshold in THRESHOLDS:
                predicted = [(actual, value >= threshold) for actual, value in pairs]
                tp = sum(actual and value for actual, value in predicted)
                fp = sum(not actual and value for actual, value in predicted)
                fn = sum(actual and not value for actual, value in predicted)
                tn = sum(not actual and not value for actual, value in predicted)
                thresholds[str(threshold)] = {'true_positive': tp, 'false_positive': fp,
                    'false_negative': fn, 'true_negative': tn,
                    'precision': _ratio(tp, tp + fp), 'recall': _ratio(tp, tp + fn),
                    'coverage': _ratio(tp + fp, len(pairs))}
            report[question] = {'type': 'noul', 'samples': len(pairs),
                                'thresholds': thresholds}
        else:
            confusion = {}
            for actual, predicted in pairs:
                confusion.setdefault(str(actual), {})[str(predicted)] = (
                    confusion.setdefault(str(actual), {}).get(str(predicted), 0) + 1)
            report[question] = {'type': item['type'], 'samples': len(pairs),
                'accuracy': _ratio(sum(actual == predicted for actual, predicted in pairs),
                                   len(pairs)), 'confusion': confusion}
    return {'sample_count': len(labels), 'questions': report, 'routing_enabled': False,
            'note': '仅为人工标签评估；阈值需按业务误判成本审核后另行启用'}
