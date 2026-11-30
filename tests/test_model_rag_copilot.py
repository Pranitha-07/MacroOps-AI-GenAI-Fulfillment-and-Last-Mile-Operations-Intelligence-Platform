"""SLA model, SOP retrieval and copilot answers."""
import pytest

from backend import copilot, llm, rag, sla_model

DISCREPANCY = "What is the procedure for an inventory discrepancy above 10 units?"


@pytest.fixture(scope="module")
def models():
    return sla_model.load_models()


def test_no_leaky_features():
    for features in sla_model.FEATURE_SETS.values():
        assert not set(features) & set(sla_model.LEAKY)


def test_store_load_counts_only_earlier_orders(tiny_data):
    orders = tiny_data["orders"].copy()
    orders["order_time"] = orders["order_time"] + orders.index.map(lambda i: i * 10 * 60 * 1_000_000_000).astype(
        "timedelta64[ns]")
    # Store ST001 has orders at +0 and +10 minutes: the first has 0 earlier ones, the second has 1.
    assert sla_model.store_load_last_hour(orders).tolist() == [0, 1, 0, 1]


def test_model_output_shape(models, real_data):
    bundles, report = models
    rows = sla_model.build_features(real_data).dropna(subset=sla_model.IN_FLIGHT).head(20)
    for key, bundle in bundles.items():
        proba = sla_model.predict_proba(bundle, rows)
        assert proba.shape == (20,)
        assert ((proba >= 0) & (proba <= 1)).all()
        assert report[key]["scores"][bundle["name"]]["roc_auc"] > 0.55  # better than a coin toss
    risk, factors = sla_model.explain(bundles["pre_order"], rows.iloc[0].to_dict())
    assert 0 <= risk <= 1
    assert len(factors) == len(sla_model.PRE_ORDER)


def test_rag_finds_discrepancy_sop():
    hits = rag.retrieve(DISCREPANCY)
    assert hits[0]["source"] == "inventory_discrepancy.md"
    assert len(hits) <= 3


def test_rag_rejects_unrelated_question():
    assert rag.retrieve("weather tomorrow in Paris") == []


def test_copilot_sop_answer(real_data):
    answer = copilot.ask(DISCREPANCY, real_data, use_llm=False)
    assert "Recount" in answer["text"]
    assert "Escalation steps" in answer["text"]
    assert "inventory_discrepancy.md" in answer["sources"][0]
    assert answer["response_time"] < 5


def test_copilot_data_answer_matches_pandas(real_data):
    answer = copilot.ask("How many orders are there?", real_data, use_llm=False)
    assert answer["numbers"]["order_volume"] == len(real_data["orders"])
    assert "100000" in answer["text"]


@pytest.mark.parametrize("question, intent", [
    ("Which stores have the worst SLA breach rate?", "store_sla"),
    ("Why are orders late?", "late_causes"),
    ("Which stores are at risk?", "risk_stores"),
    ("Which pickers are slowest?", "pickers"),
    ("How is store ST009 doing?", "store_summary"),
    ("How do I handle a stockout?", "sop"),
])
def test_copilot_routing(question, intent):
    assert copilot.route(question)[0] == intent


def test_copilot_admits_it_does_not_know(real_data):
    answer = copilot.ask("Tell me a joke about penguins", real_data, use_llm=False)
    assert "could not match" in answer["text"]


def test_llm_guard_rejects_new_numbers(monkeypatch):
    """The Gemini reply is faked, so no network call is made."""
    import io
    import json

    def fake_reply(text):
        body = json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()
        return lambda *args, **kwargs: io.BytesIO(body)

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_reply("There were 99 stockouts."))
    assert llm.rephrase("How many stockouts?", "There are 3 stockout records.") is None
    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_reply("We have 3 stockouts."))
    assert llm.rephrase("How many stockouts?", "There are 3 stockout records.") == "We have 3 stockouts."
