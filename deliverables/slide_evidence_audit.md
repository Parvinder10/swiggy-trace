# Slide-by-Slide Evidence Audit

| Slide | Core Claims & Visuals | Classification | Source / Verification |
| --- | --- | --- | --- |
| 1 | SWIGGY TRACE promise, 77 real commits (12,588 pairs) + 6-service synthetic demo, no Swiggy integration | **Measured / Verified** | `data/real_dataset/dataset_provenance.json`, `synthetic_repo/` |
| 2 | Changed-file-only missed 14/24 real failures; `click` 2,597 tests in ~5.8s; multi-service CI latency note | **Measured** (click & OSS) + **Estimated** (enterprise CI scale) | `ml_artifacts/real_evaluation_report.json`, pytest run on `click` |
| 3 | `restaurants-surge-threshold` diff (`+2/-2`), 5 groups impacted, 10/31 flagged, `assert 26 == 22` failure | **Measured (Synthetic Demo)** | `scenarios.py`, sandbox execution log |
| 4 | 9-stage state machine `INSPECT → REPORT` with `APPROVE` gate | **Implemented & Tested** | `backend/swiggy_trace/orchestrator.py`, `tests/test_sandbox_and_orchestrator.py` |
| 5 | 5-layer architecture separating AST core, experimental ML, and sandbox | **Implemented & Tested** (Vercel static fallback implemented) | `backend/swiggy_trace/`, `frontend/src/` |
| 6 | Live screenshots of `real-pluggy` `f75132c` (`14` flagged, `16` run, `7` failed, `71.4%` failure recall) | **Measured (Real OSS)** | `screenshots/01-overview-graph-and-diff.png`, `05-reports-and-audit.png` |
| 7 | Real LORO vs Synthetic temporal PR-AUC charts, Phase 8 Decision Gate, 5/5 leakage checks | **Measured** | `ml_artifacts/real_evaluation_report.json`, `evaluation_report.json` |
| 8 | 4 enterprise use cases mapped to verified synthetic & real capabilities | **Implemented (Prototype Scope)** | `synthetic_repo/`, `real_pluggy`, `real_click` |
| 9 | Planto.ai + HP Z architecture separated into public capabilities, proposed integration, gaps, and sizing assumptions | **Documented Sources + Proposed + Assumed** | `planto.ai`, `hp.com` search citations; zero live integration claimed |
| 10 | Security controls (allowlist, redaction, env scrub, quarantine) & gaps (containers, RBAC, Python-only) | **Implemented & Tested** / **Disclosed Gaps** | `security.py`, `sandbox_executor.py`, `tests/test_security_and_diff.py` |
| 11 | 6-week shadow pilot phases, `>=90%` recall, `>=40%` CI reduction, `<10s` triage, stop conditions | **Proposed Pilot Target** | Explicit pilot proposal; not measured |
| 12 | Recommendation to adopt deterministic AST core now & gather `>=100` failures across `>=10` repos | **Evidence-Grounded Recommendation** | Derived from Phase 8 Decision Gate |
