# LEARN.md: how every part of MacroOps AI works

Read it in order: data → KPIs → exceptions → model → RAG → copilot → evaluation → UI → tests.

## backend/data_loader.py

**Purpose.** One place that reads, cleans and joins the five CSVs.

**How it works.** `load_table` reads a CSV and parses dates, `clean_table` drops duplicate keys and clips impossible negative values, `add_order_features` adds hour, weekday and promised minutes, and `build_fulfillment` joins orders, picking and delivery. `filter_data` applies date and store filters to all tables.

**Key lines.**
- `pd.to_datetime(..., format="mixed")`: some timestamps have nanoseconds and some do not, so one fixed format would fail.
- `@lru_cache(maxsize=1)`: the files are read once per process.
- `is_delivered = ~status.isin(["Cancelled", "Failed"])`: an undelivered order cannot be on time or late.
- Picking and delivery are filtered through `order_id`, because they have no store column.

**Interview Q&A.**
1. *Did the data need much cleaning?* No nulls or duplicate keys were found. The real issues are in `docs/DATA_VALIDATION.md`: very high breach rate, and delivery timestamps that disagree between two files.
2. *Why an inner join for the fulfillment table?* Only 25,000 of 100,000 orders have picking and delivery rows; cause analysis needs both.
3. *Why do date filters not change inventory?* The inventory file has no date. It is a snapshot, and pretending otherwise would mislead.

## backend/kpi.py

**Purpose.** A single definition for every metric, shared by the dashboard, copilot and tests.

**How it works.** `compute_kpis` returns a dict; the other functions return grouped tables.

**Key lines.**
- `done = delivered(orders)`: breach rate = breached ÷ delivered orders.
- `avg_delay_minutes` uses late orders only, so zeros from on-time orders do not dilute it.
- Items per hour = total items ÷ total hours, not the mean of per-order ratios (short picks would distort that).
- `safe_div` / `safe_mean`: an empty filter shows 0 instead of crashing.
- `root_cause_summary` compares how often a problem appears in late vs on-time orders.

**Interview Q&A.**
1. *Why compare with on-time orders for root cause?* "13% of late orders had a rider delay" sounds important, but 13% of on-time orders had it too, so it explains nothing.
2. *Is that causal?* No. It is association only. Proving cause needs an experiment or a controlled analysis.
3. *Why `min_picks=10` for picker ranking?* A picker with one lucky pick would otherwise top the list.

## backend/exceptions.py

**Purpose.** Turn raw rows into a prioritised to-do list with a human approval workflow.

**How it works.** Six rules (SLA breach, long pick, assignment delay, stockout, stock variance, pending tasks) each return rows in one shape. Severity comes from two cut-offs per rule. Actions are logged to `data/exception_log.csv`.

**Key lines.**
- `np.select(conditions, causes, ...)`: the first true condition wins, so list order is the priority of causes.
- `exception_id = type|entity`: the same problem gets the same id on every run, so its status is remembered.
- `advance_status` allows exactly one step forward and needs a name to approve and a note to resolve.
- `mode="a"`: the log is append-only, which gives an audit trail.

**Interview Q&A.**
1. *Why rules and not ML here?* Managers must understand and tune why something was flagged, and there are no labelled "exception" examples.
2. *How were thresholds chosen?* Near the 90th, 95th and 99th percentiles of the data, and matched to the SOP documents.
3. *Weakness of a CSV log?* No locking, so two users writing at once could clash, and it is lost on a cloud restart. A database would fix both.

## backend/sla_model.py

**Purpose.** Estimate breach risk before it happens.

**How it works.** Builds one feature row per order, trains a baseline, logistic regression and random forest, keeps the better of the last two by ROC-AUC, and saves the bundle with joblib. Two models: `pre_order` and `in_flight` (adds picking and rider data).

**Avoiding target leakage.** Leakage means giving the model information that only exists after the answer is known.
- Never used: `sla_breached` (the target), `delivery_delay_minutes`, `actual_delivery_time`, `status`, `delivery_time`.
- `store_load_last_hour` counts only earlier orders (backward rolling window).
- No store historical breach rate, which would be built from the target.
- The split is by time: train on earlier orders, test on later ones.
- Caveat: `store_stockout_rate` and `store_pending_tasks` come from undated snapshots, so we cannot prove they were known at order time. `status` is used only to remove undelivered orders from training.

**Key lines.**
- `threshold = y_train.mean()`: about 90% of orders breach, so a 0.5 cut-off flags almost everything.
- No `class_weight`: it keeps the probabilities close to real breach frequencies.
- `explain`: swaps one feature for its median and measures the change in risk.

**Results (honest).** ROC-AUC about 0.61 against 0.50 for the baseline. That is a weak signal. The baseline's recall of 1.0 comes from flagging every order (specificity 0).

**Interview Q&A.**
1. *Why is accuracy not reported?* Predicting "always late" is about 90% accurate and useless. ROC-AUC and specificity show real skill.
2. *Why is the model weak, and what would you do?* The features carry little information about lateness in this synthetic data. I would collect traffic, weather, rider supply and live queue length.
3. *Why a time-based split?* A random split lets the model learn from the same days it is tested on, which is easier than real use.

## backend/rag.py

**Purpose.** Find the SOP passage that answers a question, and show its source.

**How it works.** Each SOP is split at `##` headings. TF-IDF turns chunks and the question into weighted word vectors; cosine similarity ranks them; the top 3 above `MIN_SCORE` are returned.

**Key lines.**
- `ngram_range=(1, 2)`: single words and word pairs.
- `linear_kernel`: a dot product of normalised vectors, which equals cosine similarity.
- `STOP_WORDS`: words like "procedure" appear in every question and would only add noise.
- `MIN_SCORE = 0.08`: below this the app says it does not know.

**Interview Q&A.**
1. *TF-IDF vs embeddings?* TF-IDF is small, offline and explainable but matches words, not meaning. Embeddings handle synonyms better.
2. *Where does it fail?* "Stock count is off by 14 units" ranks the stockout SOP first, because the shared words outweigh the meaning. The right SOP is still in the top 3.
3. *Why chunk by section?* Smaller focused pieces score better and give a short, precise answer.

## backend/llm.py

**Purpose.** Optional rewording by Gemini when `GEMINI_API_KEY` is set.

**How it works.** Sends the question and context to the REST API. Any error, timeout or new number returns `None`, and the rule-based answer is shown.

**Key lines.**
- `"temperature": 0`: least creative output.
- `numbers_in(answer) - numbers_in(context + question)`: any leftover number means the reply is rejected.
- The key is sent in a header and read from the environment, never stored in code.

**Interview Q&A.**
1. *Can the LLM still be wrong?* Yes. The guard catches new numbers, not wrong wording or swapped labels.
2. *Why `urllib` instead of an SDK?* One request does not justify another dependency.
3. *What leaves your machine?* Only the question and the retrieved context, and only if a key is set.

## backend/copilot.py

**Purpose.** Answer plain-English questions from data or SOPs.

**How it works.** `route` checks SOP phrasing first, then a list of regex intents (first match wins). Data intents call pandas functions; SOP intents call RAG. The result carries text, numbers, sources, context and response time.

**Key lines.**
- `INTENTS` order: specific patterns sit above general ones.
- `SOP_PATTERN` first: "how do I handle a stockout" wants a procedure, not a stockout count.
- `listing` records exactly the rounded numbers shown in the text.

**Interview Q&A.**
1. *Why not let an LLM write pandas code?* It can invent columns or numbers and run unsafe code. A fixed router is predictable and testable.
2. *Main limitation?* Wording outside the patterns is not understood, and follow-up questions have no memory.
3. *How do you stop invented numbers?* Numbers only come from pandas or SOP text; the optional LLM is checked afterwards.

## backend/eval.py

**Purpose.** Repeatable scoring of the copilot on 30 questions.

**How it works.** 15 data questions have ground truth computed directly with pandas; 15 SOP questions have an expected file. It writes `docs/GENAI_EVALUATION.md`.

**Key lines.**
- Ground truth does not call `kpi.py`, so a KPI bug cannot agree with itself.
- Grounded = every number in the answer appears in its evidence.

**Interview Q&A.**
1. *Why "proxy" metrics?* They check numbers and sources automatically; no human judged helpfulness.
2. *Why is groundedness so high?* Rule-based answers copy from data and documents, so it is expected by design.
3. *How would you improve the test?* Questions written by real users, plus human rating.

## frontend/ (app.py, ui.py, pages/)

**Purpose.** The Streamlit interface. It only displays; all logic stays in `backend/`.

**How it works.** `app.py` sets up navigation and sidebar filters, then runs the chosen page. `ui.py` holds cached loaders and chart helpers.

**Key lines.**
- `sys.path.insert(0, ...)`: lets pages import `backend`.
- `@st.cache_data`: Streamlit reruns the script on every click, so heavy work must be cached.
- `st.session_state`: keeps filters, chat history and the success message between reruns.
- `st.rerun()` after an action refreshes the status table.
- Workflow buttons are `disabled` unless they are the next step.

**Interview Q&A.**
1. *Why Streamlit?* Fast to build in pure Python. For many users or fine-grained permissions I would use an API plus a web front end.
2. *Is there authentication?* No. The approver's name is typed, not verified. That is a real limitation.
3. *Why one colour in charts?* Each chart shows one series, so extra colours would carry no meaning.

## tests/

**Purpose.** Prove the logic works and stays working.

**How it works.** `conftest.py` builds a tiny four-order dataset whose KPIs can be checked by hand. Other files test rules, workflow, model output, retrieval, routing and every page.

**Key lines.**
- `tmp_path`: workflow tests write to a temporary log, never the real one.
- `monkeypatch` replaces the network call, so the LLM guard is tested without a key.
- `AppTest` runs a Streamlit page without a browser.

**Interview Q&A.**
1. *Why tiny hand-made data?* You know the right answer independently of the code.
2. *What is not covered?* Visual layout, load, concurrent writes and a live Gemini call.
3. *Did testing find a real bug?* Yes: the discrepancy question showed the scope section without the procedure steps.

## Top 25 interview Q&A

### Product and KPIs
1. **What problem does it solve?** Operations teams see issues late and investigate by hand. It detects, explains, estimates risk and suggests actions in one place.
2. **Define SLA breach rate.** Late delivered orders ÷ delivered orders. Cancelled and failed orders are excluded.
3. **Why is it 89.7%?** The data is synthetic. In a real business I would check the promised-time logic first.
4. **Which KPI would you act on first?** Slow picking and large baskets are the factors that differ most between late and on-time orders.
5. **Why does average delay use only late orders?** Including zeros would hide how late the late ones are.

### Data
6. **What data-quality issues did you find?** Heavy class imbalance, delivery times that disagree between two files, only 3 stockouts, repeated employee ids, undated inventory and workforce.
7. **How did you handle imbalance?** Reported ROC-AUC and specificity, and set the flag threshold at the base rate.
8. **Why synthetic data is a limitation?** Patterns may be artificial, so results say nothing about a real business.

### Machine learning
9. **What is target leakage and how did you prevent it?** Using information only known after the outcome. I excluded delivery time, delay, status and the target, and used only past orders for workload.
10. **Why two models?** They answer different moments: when the order arrives, and while it is being fulfilled.
11. **Which algorithms?** Dummy baseline, logistic regression, random forest; the better ROC-AUC is kept (forest at order time, logistic in flight, by tiny margins).
12. **What does ROC-AUC 0.61 mean?** Given one late and one on-time order, the model ranks the late one higher 61% of the time.
13. **Precision is 93%. Is that good?** Not much: about 90% of orders are late anyway.
14. **Is the probability reliable?** I did not use class weights, but I also did not run a calibration check, so I would not claim it.
15. **What do feature importances show?** Basket size, promised window and order value matter most in the forest. Impurity importance favours numeric features with many values, so it is only a guide.

### RAG and GenAI
16. **Explain RAG.** Retrieve relevant text first, then answer from it, with the source shown.
17. **Where is the "generation"?** In rule-based mode the answer is the retrieved text or a template. Gemini rewording is the optional generative step. I say this openly.
18. **Why TF-IDF?** Offline, small, fast and explainable; weak with synonyms.
19. **How do you limit hallucination?** Numbers come from pandas or SOPs, temperature 0, context-only prompt, and replies with new numbers are rejected.
20. **How did you evaluate?** 30 questions with pandas ground truth and expected sources: 96.7% accuracy, 100% retrieval in top-3. They are proxy metrics on my own questions.

### Design and trade-offs
21. **Why regex routing rather than an LLM agent?** Predictable, testable, free and offline, at the cost of flexibility.
22. **Why keep a human in the loop?** Recommendations come from simple rules and can be wrong; a person must approve.
23. **Why CSV for the workflow log?** Enough for a demo. Production needs a database, locking and authentication.
24. **How would you scale it?** Database or warehouse, scheduled scoring, an API layer, embeddings in a vector store, and monitoring for data drift.
25. **What would you do next?** Collect traffic, weather and rider supply data, test with real users, and add authentication.
