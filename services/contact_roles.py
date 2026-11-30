"""Conservative job-title role hints with an explicit basis."""

import re


ROLE_TERMS = (
    ('procurement', ('procurement', 'purchasing', 'buyer', 'sourcing', '采购')),
    ('technical', ('engineer', 'engineering', 'technical', 'r&d', '研发', '技术', '工程')),
    ('sales', ('sales', 'account manager', 'business development', '销售')),
    ('management', ('managing director', 'director', 'president', 'owner',
                    'founder', 'ceo', 'chief executive', '总经理', '董事', '管理')),
)


def classify_contact_role(job_title: str) -> dict:
    title = job_title.strip()
    for role, terms in ROLE_TERMS:
        for term in terms:
            pattern = re.escape(term)
            if term.isascii():
                pattern = rf'(?<!\w){pattern}(?!\w)'
            if re.search(pattern, title, re.IGNORECASE):
                return {'role': role, 'role_basis': {'job_title': title,
                    'matched_term': term, 'method': 'title_keyword'}}
    return {'role': 'unknown', 'role_basis': {'job_title': title,
            'matched_term': None, 'method': 'title_keyword'}}
