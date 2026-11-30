# Testing and UAT

## Test plan
| Level | What is tested | Where |
|---|---|---|
| Unit | Cleaning, filters, every KPI against hand-computed values on 4 orders | `tests/test_data_kpi.py` |
| Unit | Exception rules, normal records not flagged, workflow order and required fields | `tests/test_exceptions.py` |
| Unit / integration | No leaky features, model output shape, SOP retrieval, copilot routing and answers, LLM number guard (faked reply) | `tests/test_model_rag_copilot.py` |
| UI smoke | All six pages load; form, chat and question box run | `tests/test_app_smoke.py` |
| GenAI | 30 questions | `docs/GENAI_EVALUATION.md` |

Run with `python -m pytest`.

## Results (30 November 2026)
- `pytest`: **30 passed, 0 failed**.
- `streamlit run frontend/app.py`: server started, health check `ok`, home page HTTP 200.
- GenAI evaluation: accuracy 96.7%, groundedness 100%, hallucination rate 0%, retrieval relevance 100% (one wrong top-ranked SOP).

Defect found and fixed during testing: the inventory discrepancy question showed only the "Scope and trigger" section, without the procedure. The answer now includes the procedure and escalation sections.

Not tested: a live Gemini call (no key was available), visual layout in a browser, many users at once.

## UAT scenarios
Tester: Pranitha (developer), tested on the [live app](https://macroops-ai-pranitha.streamlit.app/) on 30 November 2026.

"Automated check" is a scripted check run during development, and "Observed" describes that check. "Tester result" and "User rating" are the tester's own.

| # | Scenario | Expected | Observed | Automated check | Tester result (live app) | User rating (1-5) |
|---|---|---|---|---|---|---|
| 1 | Ask: "What is the procedure for an inventory discrepancy above 10 units?" | Steps and escalation from the inventory SOP, with source | Inventory SOP with procedure and escalation, source shown, under 1 s | Pass | Pass: procedure and escalation shown with source | 3 |
| 2 | Ask: "Which stores have the worst SLA breach rate?" | Ranked stores with rates | Top 5, ST012 first (93.1%) | Pass | Pass: ST012 first at 93.1% | 4 |
| 3 | Ask: "Why are orders late?" | Factors compared with on-time orders | Slow picking 13.5% of late vs 6.2% of on-time listed first | Pass | Pass: slow picking listed first; rider delay and distance show almost no gap | 5 |
| 4 | Frontline: "What do I do if an item cannot be found?" | Missing items SOP | Missing items SOP, immediate actions | Pass | Pass: Missing Items SOP immediate actions and escalation shown | 3 |
| 5 | Filter the dashboard to store ST001 | KPIs change to that store | 997 orders, 91.4% breach rate | Pass | Pass: ST001 filter changed KPIs to that store | 4 |
| 6 | Estimate risk for an order on Predictive Intelligence | Probability, comparison with average, top factors | 91.7%, "Above average risk" | Pass | Pass: risk probability with comparison to average shown | 5 |
| 7 | Take a High exception through approve and resolve | Status moves one step at a time and is logged | Open to Resolved, 3 log rows (tested on a temporary log) | Pass | Pass: High exception moved Open to Resolved, logged | 4 |
| 8 | Try to skip approval or resolve without a note | Blocked with an error | Blocked (automated test) | Pass | Pass: skipping approval or resolving without a note was blocked | 3 |

Independent UAT with other users: pending. These ratings come from one tester, the developer.

Overall user satisfaction (single tester): 5
