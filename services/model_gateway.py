"""One audited entry point for TradePilot-owned model requests."""

from time import monotonic
from uuid import uuid4

from task_runtime import current_task_id, now


class ModelCallError(RuntimeError):
    """Safe failure surfaced to callers without a provider response body."""


def _nonnegative_integer(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


class ModelGateway:
    def __init__(self, db, provider):
        self.db = db
        self.provider = provider

    def evaluate(self, state, questions, *, operation, skill_name, company_id=None,
                 task_id=None, model=None):
        if not operation or not skill_name:
            raise ValueError('operation 和 skill_name 必填')
        started = monotonic()
        result = None
        error = None
        try:
            result = self.provider.evaluate(state, questions, model=model)
            if not isinstance(result, dict) or not isinstance(result.get('answers'), dict):
                raise ValueError('模型返回缺少 answers')
            return result
        except Exception as exc:
            error = exc
            raise ModelCallError('模型调用失败；请检查模型服务状态和调用审计') from None
        finally:
            usage = result.get('usage', {}) if isinstance(result, dict) else {}
            if not isinstance(usage, dict):
                usage = {}
            cost = result.get('cost') if isinstance(result, dict) else None
            cost = cost if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0 else None
            with self.db:
                self.db.execute('''INSERT INTO llm_usage(id,task_id,company_id,skill_name,
                    operation,provider,model,model_version,input_tokens,output_tokens,
                    cached_tokens,estimated_cost,latency_ms,status,error_code,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (str(uuid4()), task_id or current_task_id(), company_id, skill_name,
                     operation, self.provider.name, result.get('model', model) if result else model,
                     result.get('model_version') if result else None,
                     _nonnegative_integer(usage.get('input_tokens')),
                     _nonnegative_integer(usage.get('output_tokens')),
                     _nonnegative_integer(usage.get('cached_tokens')), cost,
                     max(0, int((monotonic() - started) * 1000)),
                     'failed' if error else 'completed',
                     type(error).__name__ if error else None, now()))
