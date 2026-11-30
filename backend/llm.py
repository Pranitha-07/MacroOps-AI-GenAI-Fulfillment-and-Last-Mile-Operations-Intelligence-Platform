"""Optional Gemini call that only rewords an answer already built from data or SOPs.

Why it exists: nicer wording when a key is available, with a guard so the model cannot add numbers.
With no key, or on any error, the app simply uses the rule-based answer.
"""
import json
import os
import re
import urllib.request

DEFAULT_MODEL = "gemini-2.5-flash"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def numbers_in(text):
    """All numbers written in a text, as floats, so 7 and 7.0 compare as equal."""
    # Remove list markers like "1. " first: they are formatting, not facts.
    text = re.sub(r"(?m)^\s*\d+\.\s", "", text)
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def available():
    """True only if the user supplied a key."""
    return bool(os.getenv("GEMINI_API_KEY"))


def rephrase(question, context):
    """Ask Gemini to answer from the context only. Returns None if anything goes wrong."""
    if not available():
        return None
    prompt = ("You are an operations assistant. Answer the question using ONLY the context. "
              "Do not add facts or numbers. If the context is not enough, say so.\n\n"
              f"Question: {question}\n\nContext:\n{context}")
    request = urllib.request.Request(
        URL.format(model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL)),
        data=json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                         "generationConfig": {"temperature": 0}}).encode(),
        # The key goes in a header, not the URL, so it does not end up in logs.
        headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]},
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            body = json.load(response)
        answer = body["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None
    # Guardrail: reject the reply if it contains any number that was not in the context or question.
    if numbers_in(answer) - numbers_in(context + " " + question):
        return None
    return answer
