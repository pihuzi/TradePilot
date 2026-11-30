"""Validated environment configuration for CLI and Providers."""
from dataclasses import dataclass, field
import math
import os


@dataclass(frozen=True)
class Settings:
    db_path: str
    model: str | None
    provider_api_key: str | None = field(repr=False)
    max_provider_budget: float | None
    smtp_host: str | None
    smtp_from: str | None
    smtp_port: int
    smtp_user: str | None
    smtp_password: str | None = field(repr=False)
    stop: bool


def load_settings(env=None):
    values = os.environ if env is None else env
    db_path = values.get('TRADEPILOT_DB', 'tradepilot.db')
    if not isinstance(db_path, str) or not db_path.strip():
        raise ValueError('TRADEPILOT_DB 不能为空')
    raw_budget = values.get('TRADEPILOT_MAX_PROVIDER_BUDGET')
    try:
        budget = float(raw_budget) if raw_budget not in (None, '') else None
    except (TypeError, ValueError) as exc:
        raise ValueError('Provider 预算必须是非负有限数字') from exc
    if budget is not None and (not math.isfinite(budget) or budget < 0):
        raise ValueError('Provider 预算必须是非负有限数字')
    try:
        smtp_port = int(values.get('SMTP_PORT', '465'))
    except (TypeError, ValueError) as exc:
        raise ValueError('SMTP_PORT 必须是有效端口') from exc
    if not 1 <= smtp_port <= 65535:
        raise ValueError('SMTP_PORT 必须是有效端口')
    stop = values.get('TRADEPILOT_STOP', '0')
    if stop not in ('0', '1'):
        raise ValueError('TRADEPILOT_STOP 必须是 0 或 1')
    return Settings(db_path=db_path.strip(), model=values.get('TRADEPILOT_MODEL'),
        provider_api_key=values.get('TRADEPILOT_PROVIDER_API_KEY'),
        max_provider_budget=budget, smtp_host=values.get('SMTP_HOST'),
        smtp_from=values.get('SMTP_FROM'), smtp_port=smtp_port,
        smtp_user=values.get('SMTP_USER'), smtp_password=values.get('SMTP_PASSWORD'),
        stop=stop == '1')
