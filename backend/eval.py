"""Automated evaluation of the copilot on 30 questions.

Why it exists: to measure answer quality with repeatable numbers instead of "it looks right".
Ground truth is recomputed here directly with pandas (not with backend.kpi), so a KPI bug would be caught.
Run `python -m backend.eval` to regenerate docs/GENAI_EVALUATION.md.
"""
from backend import copilot, llm, rag
from backend.data_loader import ROOT, load_data

REPORT = ROOT / "docs" / "GENAI_EVALUATION.md"


def data_questions(data):
    """15 data questions, each with the values a correct answer must contain."""
    o, p, d = data["orders"], data["picking"], data["delivery"]
    inv, wf = data["inventory"], data["workforce"]
    done = o[~o["status"].isin(["Cancelled", "Failed"])]
    by_store = done.groupby("store_id")["sla_breached"].mean()
    by_hour = done.groupby(done["order_time"].dt.hour)["sla_breached"].mean()
    big_var = inv[inv["stock_variance"].abs() > 10].groupby("store_id").size()
    pending = wf.groupby("store_id")["tasks_pending"].sum()
    accuracy = inv.groupby("store_id")["inventory_accuracy_pct"].mean()
    st9 = done[done["store_id"] == "ST009"]["sla_breached"].mean()

    def num(x, places=2):
        return str(round(float(x), places))

    return [
        ("How many orders are there?", [str(len(o))]),
        ("What is the overall SLA breach rate?", [num(100 * done["sla_breached"].mean())]),
        ("How late are late orders on average?", [num(done[done["sla_breached"] == 1]["delivery_delay_minutes"].mean())]),
        ("Which stores have the worst SLA breach rate?", [by_store.idxmax()]),
        ("Which hour has the highest SLA breach rate?", [f"{by_hour.idxmax():02d}:00"]),
        ("What is the average pick duration?", [num(p["pick_duration_minutes"].mean())]),
        ("What is picker productivity in items per hour?",
         [num(p["items_picked"].sum() / (p["pick_duration_minutes"].sum() / 60))]),
        ("What is the missing item rate?",
         [num(100 * p["items_missing"].sum() / (p["items_missing"] + p["items_picked"]).sum())]),
        ("What is the average assignment delay?", [num(d["assignment_delay_minutes"].mean())]),
        ("What is the average delivery distance?", [num(d["distance_km"].mean())]),
        ("How many stockouts do we have?", [str(int((inv["stockout"] == "Yes").sum()))]),
        ("Which stores have the most stock variance?", [big_var.idxmax()]),
        ("Which stores have the lowest inventory accuracy?", [accuracy.idxmin()]),
        ("Which stores have the biggest task backlog?", [pending.idxmax()]),
        ("How is store ST009 doing?", [num(100 * st9, 1)]),
    ]


# 15 procedure questions and the SOP file that should answer each. Several are reworded on purpose.
SOP_QUESTIONS = [
    ("What is the procedure for an inventory discrepancy above 10 units?", "inventory_discrepancy.md"),
    ("Who should be informed when the stock count is off by 14 units?", "inventory_discrepancy.md"),
    ("How do I handle delayed picking?", "delayed_picking.md"),
    ("What should I do if a picker is taking too long on a large basket?", "delayed_picking.md"),
    ("What is the SOP when no rider is assigned to an order?", "rider_allocation_delay.md"),
    ("How should we batch orders when riders are short?", "rider_allocation_delay.md"),
    ("What is the stockout handling procedure?", "stockout_handling.md"),
    ("What should I do when the shelf is empty but the system shows stock?", "stockout_handling.md"),
    ("What are the escalation levels for an SLA breach?", "sla_breach_escalation.md"),
    ("What should a picker do if an item cannot be found?", "missing_items.md"),
    ("What do we do when the shift is under-staffed?", "workforce_shortage.md"),
    ("When can an order be cancelled?", "order_cancellation.md"),
    ("Who approves a cancellation after dispatch?", "order_cancellation.md"),
    ("What should the rider do if the customer is not answering the door?", "failed_delivery.md"),
    ("How do we handle a vehicle breakdown during delivery?", "failed_delivery.md"),
]


def is_grounded(result, data_context):
    """Every number in the answer must also appear in what the answer was built from."""
    allowed = llm.numbers_in(data_context)
    return llm.numbers_in(result["text"]) <= allowed


def evidence(result):
    """The material an answer is allowed to quote from."""
    if result["retrieved"]:
        # For SOP answers: the whole retrieved SOP document.
        top = result["retrieved"][0]["source"]
        return (rag.SOP_DIR / top).read_text(encoding="utf-8")
    # For data answers: the numbers pandas produced, plus fixed labels such as "above 10 units".
    labels = "10 00 100 " + " ".join(result["numbers"].keys())
    # Brackets and commas are replaced so "[13.5, 6.2]" is read as two numbers.
    values = " ".join(str(v) for v in result["numbers"].values())
    return f"{labels} {values}".replace("[", " ").replace("]", " ").replace(",", " ")


def run():
    """Ask all 30 questions and collect one result row per question."""
    data = load_data()
    rag.build_index()
    rows = []
    for question, expected in data_questions(data):
        r = copilot.ask(question, data, use_llm=False)
        # Compare as numbers/words so "7.0" and "7" count as the same value.
        correct = all(v in r["text"] or (v.replace(".", "").isdigit() and float(v) in llm.numbers_in(r["text"]))
                      for v in expected)
        rows.append({"kind": "data", "q": question, "expected": ", ".join(expected), "intent": r["intent"],
                     "correct": correct, "grounded": is_grounded(r, evidence(r)),
                     "relevant": None, "time": r["response_time"]})
    for question, source in SOP_QUESTIONS:
        r = copilot.ask(question, data, use_llm=False)
        found = [h["source"] for h in r["retrieved"]]
        rows.append({"kind": "sop", "q": question, "expected": source, "intent": r["intent"],
                     # Correct = the right SOP is ranked first; relevant = it is anywhere in the top 3.
                     "correct": bool(found) and found[0] == source,
                     "grounded": bool(found) and is_grounded(r, evidence(r)),
                     "relevant": source in found, "time": r["response_time"]})
    return rows


def metrics(rows):
    """Turn result rows into the five headline metrics."""
    sop = [r for r in rows if r["kind"] == "sop"]
    answered = len(rows)
    return {
        "answer_accuracy": 100 * sum(r["correct"] for r in rows) / answered,
        "groundedness": 100 * sum(r["grounded"] for r in rows) / answered,
        # Proxy: an answer counts as hallucinated if it is not grounded.
        "hallucination_rate": 100 * sum(not r["grounded"] for r in rows) / answered,
        "retrieval_relevance": 100 * sum(r["relevant"] for r in sop) / len(sop),
        "max_response_time": max(r["time"] for r in rows),
        "avg_response_time": sum(r["time"] for r in rows) / answered,
    }


def write_report(rows, m):
    """Write the markdown report."""
    def status(ok):
        return "Met" if ok else "NOT met"

    lines = [
        "# GenAI Evaluation", "",
        "Generated by `python -m backend.eval` (rule-based mode, no LLM). These are **automated proxy "
        "metrics**, not human judgement.", "",
        "| Metric | Result | Target | Status |", "|---|---|---|---|",
        f"| Answer accuracy | {m['answer_accuracy']:.1f}% | > 90% | {status(m['answer_accuracy'] > 90)} |",
        f"| Groundedness | {m['groundedness']:.1f}% | > 95% | {status(m['groundedness'] > 95)} |",
        f"| Hallucination rate | {m['hallucination_rate']:.1f}% | < 5% | {status(m['hallucination_rate'] < 5)} |",
        f"| Retrieval relevance (top-3) | {m['retrieval_relevance']:.1f}% | > 90% | "
        f"{status(m['retrieval_relevance'] > 90)} |",
        f"| Slowest response | {m['max_response_time']:.2f} s | < 5 s | {status(m['max_response_time'] < 5)} |",
        f"| Average response | {m['avg_response_time']:.2f} s | - | - |", "",
        "## How each metric is measured",
        "- **Accuracy**: data answers must contain the value recomputed directly with pandas (for rankings, the "
        "first-place item must appear in the top-5 list); SOP answers must rank the expected file first.",
        "- **Groundedness**: every number in the answer must appear in the computed values or the retrieved SOP.",
        "- **Hallucination rate**: share of answers that fail the groundedness check.",
        "- **Retrieval relevance**: expected SOP file is among the top-3 retrieved chunks.", "",
        "## Limitations",
        "- Rule-based answers copy their text from data and documents, so high groundedness is expected by "
        "design and says little about how an LLM would behave.",
        "- The questions were written by the same author as the router and SOPs, so accuracy on real user "
        "wording will very likely be lower.",
        "- Gemini mode is not scored here; its only automatic safeguard is rejecting replies with new numbers.",
        "- Number matching does not check that a number is attached to the right label.", "",
        "## Per-question results", "",
        "| # | Type | Question | Expected | Intent | Correct | Grounded | Time (s) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(rows, 1):
        lines.append(f"| {i} | {r['kind']} | {r['q']} | {r['expected']} | {r['intent']} | "
                     f"{'yes' if r['correct'] else 'NO'} | {'yes' if r['grounded'] else 'NO'} | {r['time']} |")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    results = run()
    summary = metrics(results)
    write_report(results, summary)
    print({k: round(v, 2) for k, v in summary.items()})
    for row in results:
        if not (row["correct"] and row["grounded"]):
            print("FAIL", row["q"], row["intent"], row["expected"], row["correct"], row["grounded"])
