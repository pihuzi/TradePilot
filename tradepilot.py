#!/usr/bin/env python3
"""Compatibility facade for TradePilot's CLI and chat integrations."""
import urllib.request
from database import SCHEMA, connect
from domain.common import now, fail, require, url, domain, public_url
from cli.main import load, dump, main
from services.core import (row, icp_create, approve_icp, add_evidence, list_evidence,
    verify_evidence, discover, candidate_add, candidate_promote, PageText, NoRedirect,
    fetch_company, search_candidates, assess, qualify, contact, verify_contact,
    draft, approve_draft, send, feedback, enrichment, report, stats)


if __name__ == '__main__':
    main()
