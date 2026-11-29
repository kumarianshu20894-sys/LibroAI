import os
from dotenv import load_dotenv

load_dotenv()

_client = None


def _get_client():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return _client


def generate_text(prompt):
    """Gemini se text. Koi bhi error aaye to None return karta hai (app crash nahi hoga)."""
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    try:
        resp = _get_client().models.generate_content(model=model, contents=prompt)
        return (resp.text or "").strip() or None
    except Exception as e:
        print(f"[AI] generate_text failed: {e}")
        return None


def suggest_summary_and_tags(title, author, description):
    """Book ke liye short summary aur tags. Dict ya None."""
    prompt = (
        "You are a library assistant. Based on the book info below, reply in exactly this format:\n"
        "SUMMARY: <2-3 sentence summary in simple English>\n"
        "TAGS: <5 comma-separated short tags>\n\n"
        f"Title: {title}\nAuthor: {author or 'unknown'}\n"
        f"Description: {description or 'not available'}"
    )
    text = generate_text(prompt)
    if not text:
        return None

    summary, tags = "", ""
    for line in text.splitlines():
        if line.upper().startswith("SUMMARY:"):
            summary = line.split(":", 1)[1].strip()
        elif line.upper().startswith("TAGS:"):
            tags = line.split(":", 1)[1].strip()
    if not summary:
        return None
    return {"summary": summary, "tags": tags}