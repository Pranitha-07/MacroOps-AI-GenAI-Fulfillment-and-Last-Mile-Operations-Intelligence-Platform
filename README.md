# MacroOps AI

GenAI-powered fulfillment and last-mile operations intelligence for quick-commerce and e-commerce teams. MVP built on synthetic data.

**Live app:** https://macroops-ai-pranitha.streamlit.app/

## Business problem
Operations teams find out about late orders, stock mismatches and staff backlogs after the damage is done, and spend time digging through separate files and SOP documents. MacroOps AI puts detection, explanation, risk estimation and recommended actions in one place, with a person approving every action.

**Users:** operations, fulfillment, delivery and regional managers, and frontline associates.

## Features
| Priority | Feature | What it does |
|---|---|---|
| P0 | Operations Dashboard | 11 KPIs, daily trend, store ranking |
| P0 | SLA Monitoring | Breach rate by store, hour, weekday; late orders |
| P0 | Exception Management | Six rules, severity, root cause, action, approval workflow |
| P0 | SOP Assistant (RAG) | TF-IDF search over 9 SOPs with sources |
| P0 | AI Operations Copilot | Plain-English questions on data and SOPs; optional Gemini rewording |
| P1 | Predictive Intelligence | SLA breach risk at order time and during fulfilment |
| P1 | Frontline Assistant | Pending tasks by store and role, SOP help |

## Architecture
```mermaid
flowchart LR
  CSV["data/*.csv"] --> DL["data_loader"]
  DL --> KPI["kpi"]
  DL --> EX["exceptions"]
  DL --> ML["sla_model"]
  SOP["docs/sops/*.md"] --> RAG["rag TF-IDF"]
  KPI --> CP["copilot"]
  EX --> CP
  RAG --> CP
  CP -->|"optional, if key set"| LLM["Gemini"]
  KPI --> UI["Streamlit frontend"]
  EX --> LOG["exception_log.csv"]
  LOG --> EX
  EX --> UI
  ML --> UI
  CP --> UI
```

## Folder structure
```
backend/    logic (no Streamlit code)
frontend/   app.py, ui.py, pages/
data/       synthetic CSVs
docs/       reports and sops/
models/     trained models and metrics
tests/      pytest
LEARN.md    explanation of every module and interview Q&A
```

## Setup and run
Python 3.11 or newer.
```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run frontend/app.py
```
Other commands:
```bash
python -m pytest                # tests
python -m backend.sla_model     # retrain models
python -m backend.eval          # regenerate the GenAI evaluation
```
Optional Gemini rewording: set the `GEMINI_API_KEY` environment variable before starting (see `.env.example`). When set, your question and the retrieved context are sent to Google.

## Screenshots
All screenshots show synthetic data. Some are taken with a store filter applied.

### Operations Dashboard
![All KPI cards with the sidebar filters](docs/screenshots/Main_Dashboard.png)
*KPI cards for all 100,000 orders, with page navigation and filters.*

![KPI cards and daily charts for a filtered view](docs/screenshots/Dashboard.png)
*KPI cards and daily charts for a filtered selection of 2,023 orders.*

![Daily trends and store ranking](docs/screenshots/Dashboard2.png)
*Daily order volume, daily breach rate and store ranking for the filtered stores.*

### SLA Monitoring
![Breach rate by hour, weekday and store](docs/screenshots/SLA.png)
*Breach rate by order hour, weekday and store.*

![Late orders table](docs/screenshots/SLA2.png)
*Late orders above a chosen minimum delay.*

### Exception Management
![Exception list filtered to high severity](docs/screenshots/Exceptions.png)
*Severity counts and the high-severity list with root cause and recommended action.*

![Approval buttons and action history](docs/screenshots/Exceptions2.png)
*Approval workflow and the logged history from Recommended to Resolved.*

### Predictive Intelligence
![SLA risk form and result](docs/screenshots/Predictive.png)
*Risk estimate for a new order, with the model-weakness warning.*

![Top factors and highest-risk orders](docs/screenshots/Predictive2.png)
*Top factors for the estimate and the highest-risk recent orders.*

### AI Operations Copilot
![Suggested questions and an SOP answer](docs/screenshots/Copilot.png)
*Suggested questions and the start of an SOP answer in rule-based mode.*

![SOP procedure, escalation and sources](docs/screenshots/Copilot2.png)
*Procedure, escalation steps, response time and sources.*

### Frontline Assistant
![Pending tasks for a store and role](docs/screenshots/Frontline.png)
*Pending and completed tasks for pickers at one store.*

![SOP question and answer](docs/screenshots/Frontline2.png)
*A procedure question answered from the missing items SOP.*

## Results summary
| Area | Result |
|---|---|
| Orders analysed | 100,000 (September 2026, 100 stores) |
| SLA breach rate (delivered orders) | 89.7% |
| SLA model, at order time | ROC-AUC 0.61 (baseline 0.50): weak |
| SLA model, during fulfilment | ROC-AUC 0.62 (baseline 0.50): weak |
| Copilot accuracy (30 questions) | 96.7% |
| Groundedness / hallucination rate | 100% / 0% (rule-based mode) |
| Retrieval relevance (top-3) | 100% |
| Tests | 30 passing |
| UAT on the live app (single tester, the developer) | 8 of 8 scenarios passed; overall satisfaction 5 out of 5 |
| Independent UAT with other users | Pending |

Copilot figures are automated proxy metrics on questions written by the project author. See [evaluation](docs/GENAI_EVALUATION.md), [data validation](docs/DATA_VALIDATION.md), [testing](docs/TESTING_UAT.md), [business impact](docs/BUSINESS_IMPACT.md) and [deployment](docs/DEPLOYMENT.md).

## Limitations
- Data is synthetic; the 90% breach rate is not realistic.
- The SLA models have little predictive power and should not drive decisions.
- Root causes are threshold rules and associations, not proven causes.
- The copilot understands a fixed set of intents and has no conversation memory.
- No login or roles; approver names are not verified.
- The exception log is a local CSV: not safe for concurrent writers and reset when a cloud app restarts.
- Inventory and workforce data are undated snapshots.

## Future work (P2)
Multilingual support, voice assistant, image or vision checks (shelf and damage), embedding-based retrieval, database-backed workflow with authentication, live data feeds, and traffic and weather features for the model.
