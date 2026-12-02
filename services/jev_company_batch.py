"""Bounded company review that preserves per-company outcomes and cache keys."""

from services.jev_company_review import review_company


MAX_BATCH_COMPANIES = 20


def review_company_batch(db, company_ids, *, provider=None, model=None, batch_size=10):
    if (not isinstance(company_ids, list) or not 1 <= len(company_ids) <= MAX_BATCH_COMPANIES
            or any(type(identifier) is not int or identifier < 1 for identifier in company_ids)
            or len(set(company_ids)) != len(company_ids)):
        raise ValueError('company_ids 必须是 1 至 20 个不重复的企业 ID')
    if type(batch_size) is not int or not 1 <= batch_size <= MAX_BATCH_COMPANIES:
        raise ValueError('batch_size 必须在 1 至 20 之间')
    if not isinstance(model, str) or not model.strip():
        raise ValueError('批量判断需固定 model，才能安全复用已成功项')
    results = []
    for offset in range(0, len(company_ids), batch_size):
        for company_id in company_ids[offset:offset + batch_size]:
            try:
                result = review_company(db, company_id, provider=provider, model=model)
            except ValueError:
                result = {'company_id': company_id, 'status': 'manual_review_required',
                          'cached': False, 'answers': None, 'error_code': 'INVALID_CONTEXT'}
            results.append(result)
    return {'processed': len(results),
            'cached': sum(bool(item['cached']) for item in results),
            'manual_review_required': sum(item['status'] == 'manual_review_required'
                                          for item in results),
            'results': results}
