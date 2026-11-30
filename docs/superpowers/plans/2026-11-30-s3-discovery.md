# S3 Discovery Implementation Plan

> **For agentic workers:** Execute inline in this session using the S3 task order. Write a failing test, implement the smallest change, run focused and full verification, then make one commit per numbered task.

**Goal:** Make customer discovery extensible, traceable and conservative about candidate identity.

**Architecture:** A common Provider contract accepts a query, filters and a limit and returns source bearing candidate records. The discovery service normalizes and merges these records, then records the run and all provenance in SQLite. The Skill invokes the service through its existing JSON entry point.

**Tech Stack:** Python standard library, SQLite versioned migrations, `unittest`.

**Spec:** `doc/TradePilot_V2_优化改造任务清单_V1.0.docx`, section 6.1, S3-01 through S3-09.

## Global Constraints

- Keep Skills driven CLI and chat entry points; add no Web page.
- Search results remain unverified candidates until a human confirms company identity and source.
- Preserve the original `tradepilot.db`; test migrations on temporary copies.
- Record source URL, Provider, query, timestamp and reason; reject missing provenance.
- One task number per commit. Run focused tests, all tests, compilation and `git diff --check` before each commit.

---

### S3-01 Provider contract

**Files:** `providers/discovery_contract.py` (new), `providers/discovery.py`, `skills/invoke.py`, `tests/test_discovery_contract.py` (new), `doc/S3-01-Provider接口.md` (new).

**Interface:** `DiscoveryProvider.search(query: str, filters: dict, limit: int) -> list[dict]`; `create_provider(source: dict) -> DiscoveryProvider`; `register_provider(kind: str, factory)`. Each result requires `name`, `source_type`, `source_url`, `discovery_reason` and may include website, country and industry.

- [x] Test a registered third party Provider through `discover-sources` and assert it creates a candidate without editing Skill dispatch.
- [x] Run the focused test and observe rejection because registration is absent.
- [x] Move Provider base and factories behind the contract; adapt the three current Providers to query, filters and limit; validate Provider result shape and errors.
- [x] Run focused and full tests, compile, diff check; document interface and commit S3-01.

### S3-02 Search Provider

**Files:** `providers/search.py` (new), `providers/discovery.py`, `tests/test_search_provider.py` (new), `doc/S3-02-搜索Provider.md` (new).

**Interface:** `build_search_queries(icp: dict) -> list[dict]`; `BingSearchProvider.search(query, filters, limit)` returns source bearing candidate records. Queries combine product, country, industry and company type; malformed RSS and empty items produce explicit outcomes.

- [x] Test deterministic strategy combinations and RSS parsing with a local fixture.
- [x] Confirm tests fail on the current single fixed query.
- [x] Implement strategy generation and filtered RSS conversion with bounded request handling.
- [x] Verify and commit S3-02.

### S3-03 Directory Provider

**Files:** `providers/directory.py` (new), `tests/test_directory_provider.py` (new), `doc/S3-03-目录Provider.md` (new).

**Interface:** `DirectoryProvider.search(query, filters, limit)` accepts imported directory, association and exhibition records with explicit source type and source URL.

- [x] Test valid records, invalid source URL and filter/limit behavior.
- [x] Confirm the test fails against the current unfiltered import adapter.
- [x] Implement import validation and bounded filtering; preserve original directory provenance.
- [x] Verify and commit S3-03.

### S3-04 Signal Provider

**Files:** `providers/signal.py` (new), `tests/test_signal_provider.py` (new), `doc/S3-04-信号Provider.md` (new).

**Interface:** `SignalProvider.search(query, filters, limit)` yields hiring, expansion, procurement notice and product change signals with company identity and source; signals are leads, never verified purchase intent.

- [ ] Test each supported signal type and reject a signal without company or URL.
- [ ] Confirm failure because the Provider is absent.
- [ ] Add the Provider and register it; keep signal text and observation time.
- [ ] Verify and commit S3-04.

### S3-05 Paid Data Provider

**Files:** `providers/paid_data.py` (new), `tests/test_paid_data_provider.py` (new), `doc/S3-05-付费数据Provider.md` (new).

**Interface:** `PaidDataProvider.search(query, filters, limit)` delegates to an injected adapter and records supplier identity, provenance and known or unknown cost. No supplier credential is bundled.

- [ ] Test adapter replacement, missing authorization and cost recording.
- [ ] Confirm failure because the interface is absent.
- [ ] Implement the authorization gate and adapter boundary without making a paid network call in tests.
- [ ] Verify and commit S3-05.

### S3-06 Candidate Normalizer

**Files:** `domain/candidate_identity.py` (new), `providers/discovery.py`, `tests/test_candidate_normalizer.py` (new), `doc/S3-06-候选归一化.md` (new).

**Interface:** `normalize_candidate(raw: dict) -> dict` returns normalized name, domain, country, source and reason while retaining raw values in provenance.

- [ ] Test Unicode names, `www` domains, country abbreviations and missing values.
- [ ] Observe the focused failure.
- [ ] Centralize normalization and use it for every Provider result.
- [ ] Verify and commit S3-06.

### S3-07 Candidate dedupe

**Files:** `services/candidate_dedupe.py` (new), `providers/discovery.py`, `tests/test_candidate_dedupe.py` (new), `doc/S3-07-候选去重.md` (new).

**Interface:** `resolve_candidate(db, icp_id, candidate) -> candidate_id`; domain is primary, normalized name plus country is a cautious fallback, and ambiguous matches remain separate.

- [ ] Test repeated domain, same name in different countries, and ambiguous no-domain results.
- [ ] Observe failure against the current ad hoc scan.
- [ ] Implement deterministic matching and retain every distinct source row.
- [ ] Verify and commit S3-07.

### S3-08 Discovery run audit

**Files:** `migrations/discovery_runs_v17.py` (new), `database.py`, `services/discovery_runs.py` (new), `providers/discovery.py`, `tests/test_discovery_runs.py` (new), `doc/S3-08-发现任务记录.md` (new).

**Interface:** `discovery_runs` stores ICP, strategy, Provider names, started/finished timestamps, status and result IDs. A failed run retains its error; successful run can be replayed from stored inputs.

- [ ] Test completed and failed run records plus migration of a v16 copy.
- [ ] Observe failure because the table is absent.
- [ ] Add migration and service audit calls with transaction boundaries.
- [ ] Verify and commit S3-08.

### S3-09 Source quality

**Files:** `services/source_quality.py` (new), `services/intelligence.py`, `tests/test_source_quality.py` (new), `doc/S3-09-来源质量.md` (new).

**Interface:** `source_quality(db, provider=None)` separates official company pages, curated directories and aggregation results; reports qualified yield and confidence with real source counts.

- [ ] Test official and aggregator sources with equal raw hits but different quality.
- [ ] Observe failure against the current count only report.
- [ ] Add transparent quality rules and surface them in acquisition reports without treating source quality as verified business fit.
- [ ] Verify and commit S3-09.
