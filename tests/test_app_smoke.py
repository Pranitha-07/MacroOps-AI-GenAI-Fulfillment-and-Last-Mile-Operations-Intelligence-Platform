"""Smoke test: every Streamlit page loads and its main interaction works without an error."""
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "frontend"))  # lets pages "import ui", as they do under streamlit run
APP = str(ROOT / "frontend" / "app.py")


def open_page(name=None):
    """Start the app and optionally switch to one page."""
    app = AppTest.from_file(APP, default_timeout=120).run()
    if name:
        app.switch_page(f"pages/{name}.py").run()
    assert not app.exception
    return app


def test_dashboard():
    assert len(open_page().metric) == 11


def test_sla_monitoring():
    assert open_page("sla_monitoring").dataframe


def test_exception_management():
    assert len(open_page("exception_management").button) == 3


def test_predictive_form_both_models():
    app = open_page("predictive")
    app.button[0].click().run()
    assert app.metric[0].label == "Breach probability"
    app.radio[0].set_value("During fulfilment").run()
    app.button[0].click().run()
    assert not app.exception


def test_copilot_chat():
    app = open_page("copilot_chat")
    app.chat_input[0].set_value("Which stores are at risk?").run()
    assert not app.exception
    assert len(app.chat_message) == 2


def test_frontline_question():
    app = open_page("frontline")
    app.text_input[0].set_value("item cannot be found").run()
    assert not app.exception
