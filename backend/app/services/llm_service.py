"""Similarity explanation using LLM.

Configuration in project-root .env, never commit the key:
  GROQ_API_KEY=your-key
  LLM_MODEL=openai/gpt-oss-120b

If no key is set or the call fails, similarity checking still works.
"""
import json
import os
import re

import httpx

API_KEY = os.getenv("GROQ_API_KEY") or os.getenv("LLM_API_KEY") or ""
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "openai/gpt-oss-20b")
FREE_TIER_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]


def llm_enabled() -> bool:
    return bool(API_KEY.strip())


def _call_llm(messages, model):
    response = httpx.post(
        f"{BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}",
                 "Content-Type": "application/json"},
        json={"model": model, "messages": messages,
              "temperature": 0.1, "max_tokens": 700},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def _clean_text(value):
    text = str(value or "")
    replacements = {
        "TF-IDF": "similarity",
        "TF‑IDF": "similarity",
        "tf-idf": "similarity",
        "plagiarism": "copying",
        "Plagiarism": "Copying",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def _simple_result(parsed: dict) -> dict:
    return {
        "verdict": parsed.get("verdict", "UNCLEAR"),
        "confidence_percent": parsed.get("confidence_percent"),
        "summary": _clean_text(parsed.get("summary", "")),
        "reasons": [_clean_text(r) for r in parsed.get("reasons", [])],
        "recommendation": _clean_text(parsed.get("recommendation", "")),
    }


def _parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        return {"verdict": "UNCLEAR", "summary": (text or "")[:500],
                "reasons": [], "recommendation": "Reviewer checking recommended."}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"verdict": "UNCLEAR", "summary": (text or "")[:500],
                "reasons": [], "recommendation": "Reviewer checking recommended."}


def explain_similarity(new_text: str, result: dict) -> dict:
    """Ask LLM to judge top match. Never raises."""
    if not llm_enabled():
        return {"verdict": "NOT_CHECKED",
                "summary": "Similarity score is available. Detailed explanation is not configured.",
                "reasons": [], "recommendation": "Reviewer can check matched sentences."}
    top = result["matches"][0] if result.get("matches") else None
    matched_excerpt = ""
    if top and top.get("matched_sentences"):
        matched_excerpt = "\n".join(
            f"- {s['matched_sentence']}" for s in top["matched_sentences"])
    prompt = f"""You are an academic integrity reviewer assistant.
A similarity check compared a new student submission against all
other students' submissions.

Similarity score: {result.get('overall_score')}% ({result.get('category')})
Top matched student: {top['matched_learner_name'] if top else 'none'}
Matched sentences from that student:
{matched_excerpt or '(none)'}

New submission:
\"\"\"{(new_text or '')[:3000]}\"\"\"

Judge: is this copied, paraphrased from the matched work, or original?
Use simple school language. Do not use technical terms.
Reply with ONLY valid JSON, no markdown:
{{"verdict": "COPIED|PARAPHRASED|SUSPICIOUS|ORIGINAL",
  "confidence_percent": 0-100,
  "summary": "2-3 sentence simple explanation",
  "reasons": ["reason 1", "reason 2"],
  "recommendation": "what the reviewer should do next"}}"""
    messages = [
        {"role": "system", "content": "You output only valid JSON."},
        {"role": "user", "content": prompt},
    ]
    for model in dict.fromkeys([MODEL, FALLBACK_MODEL, *FREE_TIER_MODELS]):
        if not model:
            continue
        try:
            parsed = _parse_json(_call_llm(messages, model))
            return _simple_result(parsed)
        except Exception:
            continue
    return {"verdict": "NOT_CHECKED",
            "summary": "Similarity score is available. Detailed explanation could not be generated.",
            "reasons": [], "recommendation": "Reviewer can check matched sentences."}