"""AI Operations Copilot: routes a question to data functions or to the SOP documents.

Why it exists: managers can ask in plain English. Numbers always come from pandas, never from an LLM.
Flow: question -> intent (regex) -> handler -> answer text + numbers + sources -> optional rewording.
"""
import re
import time

from backend import exceptions, kpi, llm, rag

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HELP = ("I could not match that to the data or the SOPs. Try: 'Which stores have the worst SLA breach rate?', "
        "'Why are orders late?' or 'What is the procedure for a stockout?'")


def pct(value):
    """Format a percentage the same way everywhere."""
    return f"{value:.1f}%"


def reply(text, numbers=None, sources=None):
    """Standard shape returned by every handler."""
    return {"text": text, "numbers": numbers or {}, "sources": sources or []}


def listing(frame, label, value, fmt, n=5):
    """Turn the top rows of a table into text lines plus a dict of the numbers used."""
    top = frame.head(n)
    # Rounded to 1 decimal, exactly what the text shows, so shown and recorded numbers always agree.
    numbers = {str(r[label]): round(float(r[value]), 1) for _, r in top.iterrows()}
    lines = "\n".join(f"- {key}: {fmt.format(v)}" for key, v in numbers.items())
    return lines, numbers


def wants_lowest(question):
    """Did the user ask for the best or lowest end of a ranking?"""
    return bool(re.search(r"\b(best|lowest|least|fewest|bottom|slowest)\b", question))


# ---------- data handlers: each takes (question, data) ----------

def store_summary(question, data):
    """Key numbers for one named store."""
    store = re.search(r"st\d{3}", question).group().upper()
    one = {name: table[table["store_id"] == store]
           for name, table in data.items() if "store_id" in table.columns}
    if one["orders"].empty:
        return reply(f"No orders found for {store} with the current filters.", sources=["orders.csv"])
    ids = one["orders"]["order_id"]
    one["picking"] = data["picking"][data["picking"]["order_id"].isin(ids)]
    one["delivery"] = data["delivery"][data["delivery"]["order_id"].isin(ids)]
    k = kpi.compute_kpis(one)
    numbers = {"store": store, "orders": k["order_volume"], "sla_breach_rate": round(k["sla_breach_rate"], 1),
               "avg_pick_minutes": round(k["avg_pick_duration"], 1),
               "inventory_accuracy": round(k["inventory_accuracy"], 1),
               "task_completion_rate": round(k["task_completion_rate"], 1)}
    text = (f"{store}: {numbers['orders']} orders, SLA breach rate {pct(numbers['sla_breach_rate'])}, "
            f"average pick {numbers['avg_pick_minutes']} min, inventory accuracy "
            f"{pct(numbers['inventory_accuracy'])}, task completion {pct(numbers['task_completion_rate'])}.")
    return reply(text, numbers, ["orders.csv", "picking.csv", "inventory.csv", "workforce.csv"])


def store_sla(question, data):
    """Best or worst stores by breach rate."""
    table = kpi.store_ranking(data)
    best = wants_lowest(question)
    if best:
        table = table.iloc[::-1]
    lines, numbers = listing(table, "store_id", "breach_rate", "{:.1f}% breach rate")
    word = "lowest" if best else "highest"
    return reply(f"Stores with the {word} SLA breach rate:\n{lines}", numbers, ["orders.csv"])


def hour_sla(question, data):
    """Hours of the day with the most breaches."""
    table = kpi.breach_rate_by(data, "hour").sort_values("breach_rate", ascending=wants_lowest(question))
    table["label"] = table["hour"].map("{:02d}:00".format)
    lines, numbers = listing(table, "label", "breach_rate", "{:.1f}% breach rate")
    return reply(f"SLA breach rate by order hour:\n{lines}", numbers, ["orders.csv"])


def weekday_sla(question, data):
    """Breach rate per day of week."""
    table = kpi.breach_rate_by(data, "weekday").sort_values("breach_rate", ascending=wants_lowest(question))
    table["label"] = table["weekday"].map(lambda d: WEEKDAYS[d])
    lines, numbers = listing(table, "label", "breach_rate", "{:.1f}% breach rate", n=7)
    return reply(f"SLA breach rate by weekday:\n{lines}", numbers, ["orders.csv"])


def kpi_answer(key, template):
    """Build a handler that reports one headline KPI."""
    def handler(question, data):
        value = round(kpi.compute_kpis(data)[key], 2)
        return reply(template.format(value), {key: value}, ["orders.csv, picking.csv, delivery.csv, "
                                                            "inventory.csv, workforce.csv"])
    return handler


def late_causes(question, data):
    """Which operational problems show up more often in late orders."""
    table = kpi.root_cause_summary(data)
    numbers, lines = {}, []
    for _, r in table.iterrows():
        late, ok = round(r["pct_of_late_orders"], 1), round(r["pct_of_on_time_orders"], 1)
        numbers[r["cause"]] = [late, ok]
        lines.append(f"- {r['cause']}: {late}% of late orders vs {ok}% of on-time orders")
    text = ("Factors in orders with picking and delivery data (largest gap first; this shows association, "
            "not proof of cause):\n" + "\n".join(lines))
    return reply(text, numbers, ["orders.csv", "picking.csv", "delivery.csv"])


def stockout_answer(question, data):
    """How many stockouts and where."""
    inv = data["inventory"]
    out = inv[inv["stockout"] == "Yes"]
    items = ", ".join(f"{r.store_id}/{r.sku_id}" for r in out.head(10).itertuples()) or "none"
    return reply(f"There are {len(out)} stockout records. Store/SKU: {items}.",
                 {"stockout_records": int(len(out)), "items": items}, ["inventory.csv"])


def variance_stores(question, data):
    """Stores with the most large stock differences."""
    table = kpi.inventory_by_store(data).sort_values("big_variances", ascending=wants_lowest(question))
    lines, numbers = listing(table, "store_id", "big_variances", "{:.0f} SKUs with variance above 10 units")
    return reply(f"Stores by large stock variances:\n{lines}", numbers, ["inventory.csv"])


def accuracy_stores(question, data):
    """Stores with the weakest (or strongest) inventory accuracy."""
    best = bool(re.search(r"\b(best|highest|top)\b", question))
    table = kpi.inventory_by_store(data).sort_values("accuracy", ascending=not best)
    lines, numbers = listing(table, "store_id", "accuracy", "{:.1f}% inventory accuracy")
    return reply(f"Stores by inventory accuracy:\n{lines}", numbers, ["inventory.csv"])


def pickers(question, data):
    """Top or bottom pickers by items per hour."""
    table = kpi.picker_productivity(data)
    if table.empty:
        return reply("Not enough picks per picker in this filter to rank them (minimum 10).",
                     sources=["picking.csv"])
    slow = wants_lowest(question) or "worst" in question
    if slow:
        table = table.iloc[::-1]
    lines, numbers = listing(table, "picker_id", "items_per_hour", "{:.1f} items/hour")
    word = "Slowest" if slow else "Most productive"
    return reply(f"{word} pickers (at least 10 picks):\n{lines}", numbers, ["picking.csv"])


def pending_stores(question, data):
    """Stores with the largest task backlog."""
    table = kpi.workforce_by_store(data)
    if wants_lowest(question):
        table = table.iloc[::-1]
    lines, numbers = listing(table, "store_id", "pending", "{:.0f} pending tasks")
    return reply(f"Stores by pending tasks:\n{lines}", numbers, ["workforce.csv"])


def risk_stores(question, data):
    """Stores needing attention now: most High-severity exceptions."""
    found = exceptions.detect_exceptions(data)
    high = found[found["severity"] == "High"]
    table = high.groupby("store_id").size().sort_values(ascending=False).reset_index(name="high")
    lines, numbers = listing(table, "store_id", "high", "{:.0f} High-severity exceptions")
    return reply(f"Stores most at risk (by High-severity exceptions):\n{lines}", numbers,
                 ["orders.csv", "picking.csv", "delivery.csv", "inventory.csv", "workforce.csv"])


def exception_summary(question, data):
    """Count of exceptions by type."""
    found = exceptions.detect_exceptions(data)
    numbers = {k: int(v) for k, v in found["type"].value_counts().items()}
    numbers["High severity"] = int((found["severity"] == "High").sum())
    lines = "\n".join(f"- {k}: {v}" for k, v in numbers.items())
    return reply(f"Current exceptions:\n{lines}", numbers, ["exception rules (backend/exceptions.py)"])


# ---------- intent router ----------

# Order matters: the first pattern that matches wins, so specific patterns come before general ones.
INTENTS = [
    ("store_summary", r"\bst\d{3}\b", store_summary),
    ("late_causes", r"root cause|why .*(late|breach|delay)|reasons? .*(late|breach|delay)|causes? of", late_causes),
    ("risk_stores", r"at risk|\brisk|need.* attention", risk_stores),
    ("exception_summary", r"exceptions?", exception_summary),
    ("hour_sla", r"\bhours?\b.*(sla|breach|late)|(sla|breach|late).*\bhours?\b|time of day|peak", hour_sla),
    ("weekday_sla", r"weekday|day of (the )?week|which day", weekday_sla),
    ("pickers", r"pickers\b|which picker|picker (ranking|performance)", pickers),
    ("productivity", r"productivity|items (per|an) hour",
     kpi_answer("picker_items_per_hour", "Picker productivity is {} items per hour.")),
    ("pick_duration", r"pick(ing)? (duration|time)|how long .*pick",
     kpi_answer("avg_pick_duration", "Average pick duration is {} minutes.")),
    ("missing_rate", r"missing[- ]item|missing rate",
     kpi_answer("missing_item_rate", "The missing-item rate is {}% of requested items.")),
    ("assignment_delay", r"assignment delay|rider (assignment|wait)",
     kpi_answer("avg_assignment_delay", "Average rider assignment delay is {} minutes.")),
    ("distance", r"distance|how far",
     kpi_answer("avg_distance_km", "Average delivery distance is {} km.")),
    ("variance_stores", r"variance|discrepanc", variance_stores),
    ("stockout_rate", r"stock-?out rate", kpi_answer("stockout_rate", "The stockout rate is {}% of SKU records.")),
    ("stockouts", r"stock-?outs?|out of stock", stockout_answer),
    ("accuracy_stores", r"(which|worst|best|top|lowest|highest).*(accuracy)|accuracy.*(by|per) store", accuracy_stores),
    ("accuracy", r"inventory accuracy|stock accuracy",
     kpi_answer("inventory_accuracy", "Average inventory accuracy is {}%.")),
    ("completion", r"completion rate|tasks? completion",
     kpi_answer("task_completion_rate", "The workforce task completion rate is {}%.")),
    ("pending_stores", r"pending|backlog", pending_stores),
    ("store_sla", r"\bstores?\b.*(sla|breach|late|worst|best|perform)|(worst|best|top).*\bstores?\b", store_sla),
    ("avg_delay", r"average delay|avg delay|how late", kpi_answer("avg_delay_minutes",
                                                                  "Late orders are {} minutes late on average.")),
    ("volume", r"how many orders|order (volume|count)|number of orders|total orders",
     kpi_answer("order_volume", "There are {} orders in the selected data.")),
    ("breach_rate", r"breach rate|sla (rate|performance|compliance)|late orders|breached",
     kpi_answer("sla_breach_rate", "The SLA breach rate is {}% of delivered orders.")),
]
# Phrases that mean "tell me what to do" -> answer from SOPs, even if data words also appear.
SOP_PATTERN = (r"\bsop\b|procedure|how (do|should|can|to)\b|what (should|do|must)\b|escalat|steps|policy|"
               r"guideline|who (approves|should|do|must|is informed)|when (can|may|should)|what happens")


def route(question):
    """Decide which intent a question belongs to. Returns (intent_name, handler or None)."""
    q = question.lower()
    if re.search(SOP_PATTERN, q):
        return "sop", None
    for name, pattern, handler in INTENTS:
        if re.search(pattern, q):
            return name, handler
    return "sop", None


def sop_answer(question):
    """Answer from the best matching SOP section."""
    hits = rag.retrieve(question)
    if not hits:
        return dict(reply(HELP), retrieved=[])
    best = hits[0]
    # Show the matched section AND the same SOP's action and escalation sections, in document order:
    # a user asking about a procedure needs the steps even if the "trigger" text matched best.
    wanted = ("procedure", "action", "steps", "escalat")
    sections = [c for c in rag.load_chunks() if c["source"] == best["source"]
                and (c["section"] == best["section"] or any(w in c["section"].lower() for w in wanted))]
    text = f"From **{best['title']}** (best match: *{best['section']}*)\n\n"
    text += "\n\n".join(f"**{c['section']}**\n\n{c['text']}" for c in sections)
    sources = [f"{h['source']} > {h['section']} (score {h['score']})" for h in hits]
    return dict(reply(text, sources=sources), retrieved=hits)


def ask(question, data, use_llm=True):
    """Main entry point used by the UI and the evaluation."""
    start = time.perf_counter()
    intent, handler = route(question)
    if handler is None:
        result = sop_answer(question)
    else:
        result = handler(question.lower(), data)
    # The context is everything the answer is allowed to rely on.
    retrieved = result.get("retrieved", [])
    context = "\n\n".join(f"{h['title']} - {h['section']}\n{h['text']}" for h in retrieved) or result["text"]
    result.update(intent=intent, context=context, mode="rule-based", retrieved=retrieved)
    if use_llm and (handler or retrieved):
        reworded = llm.rephrase(question, context)
        if reworded:
            result.update(text=reworded, mode="gemini")
    result["response_time"] = round(time.perf_counter() - start, 3)
    return result
