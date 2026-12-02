"""Google Gemini REST integration via httpx for grounded chat and structured lead qualification."""

import json
from typing import Any

import httpx

from app.config import settings

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def _is_key_configured() -> bool:
    """Return True when a real Gemini API key is present in settings."""
    key = settings.GEMINI_API_KEY
    return bool(key and key != "your_gemini_api_key_here")


def _call_gemini(
    system_instruction: str,
    user_prompt: str,
    temperature: float = 0.4,
    max_output_tokens: int = 500,
    json_mode: bool = False,
) -> str:
    """Call Google Gemini generateContent REST API using httpx."""
    url = f"{GEMINI_BASE_URL}/{settings.GEMINI_MODEL}:generateContent"
    generation_config: dict[str, Any] = {
        "temperature": temperature,
        "maxOutputTokens": max_output_tokens,
    }
    if json_mode:
        generation_config["responseMimeType"] = "application/json"

    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": generation_config,
    }

    response = httpx.post(
        url,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": settings.GEMINI_API_KEY,
        },
        json=payload,
        timeout=25.0,
    )
    response.raise_for_status()
    data = response.json()

    parts = data["candidates"][0]["content"]["parts"]
    text_chunks = [p["text"] for p in parts if "text" in p and not p.get("thought")]
    return "\n".join(text_chunks).strip()


def _detect_lead_intent(user_message: str) -> bool:
    """Detect whether the user is likely ready to enroll, book a demo, or submit a form."""
    triggers = (
        "enroll", "apply", "join", "register", "fee", "fees", "cost", "price",
        "pricing", "contact", "call", "demo", "book", "schedule", "quote", "hire", "form", "submit",
    )
    lowered = user_message.lower()
    return any(word in lowered for word in triggers)


def _recommend_interest(user_message: str) -> str:
    """Infer the best-matching Codenixia track to pre-fill lead forms."""
    text = user_message.lower()
    if any(w in text for w in ("45", "free")):
        return "45-Day Free Internship (Cloud / Web / Marketing)"
    if "devops" in text or "kubernetes" in text or "docker" in text or "jenkins" in text:
        return "Master in DevOps Engineering (6-Month)"
    if "aws" in text or "cloud" in text or "linux" in text:
        return "Linux & AWS Cloud Foundations"
    if "business" in text or "corporate" in text or "company" in text or "services" in text:
        return "Corporate AI Automation Services"
    return "AI / LLM / Automation Internship"


def generate_chat_response(
    user_message: str,
    history: list[dict[str, Any]],
    retrieved_docs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate a grounded business/course assistant reply using Gemini + RAG context."""
    matched_topics = [doc["topic"] for doc in retrieved_docs]
    suggest_lead = _detect_lead_intent(user_message)
    recommended_interest = _recommend_interest(user_message)

    context_block = "\n\n".join(
        f"[{doc['topic']}]\n{doc['content']}" for doc in retrieved_docs
    )

    history_lines = []
    for turn in history[-6:]:
        speaker = "User" if turn["role"] == "user" else "Assistant"
        history_lines.append(f"{speaker}: {turn['content']}")
    history_block = "\n".join(history_lines) if history_lines else "None"

    system_prompt = (
        "You are Codenixia's helpful AI Business & Admissions Assistant.\n"
        "Answer clearly, concisely, and professionally using ONLY the verified Codenixia "
        "knowledge context below when stating facts about programs, pricing, services, or location.\n"
        "If the user wants to enroll, apply, or submit details, encourage them to use the "
        "'Quick Apply in Chat' button below your reply or switch to the 'Apply & Contact' tab.\n"
        "Do not invent unverified claims.\n\n"
        f"VERIFIED KNOWLEDGE CONTEXT:\n{context_block}\n\n"
        f"RECENT CONVERSATION:\n{history_block}"
    )

    if not _is_key_configured():
        fallback_reply = (
            f"*(Demo Fallback Mode — add `GEMINI_API_KEY` in `.env` for live AI generation)*\n\n"
            f"Based on our knowledge base ({', '.join(matched_topics)}):\n\n"
            f"{retrieved_docs[0]['content']}"
        )
        return {
            "reply": fallback_reply,
            "matched_topics": matched_topics,
            "suggest_lead_capture": suggest_lead,
            "recommended_interest": recommended_interest,
            "model_used": "knowledge-base-fallback",
        }

    try:
        reply_text = _call_gemini(
            system_instruction=system_prompt,
            user_prompt=user_message,
            temperature=0.4,
            max_output_tokens=450,
            json_mode=False,
        )
        if not reply_text:
            reply_text = retrieved_docs[0]["content"]
        return {
            "reply": reply_text,
            "matched_topics": matched_topics,
            "suggest_lead_capture": suggest_lead,
            "recommended_interest": recommended_interest,
            "model_used": settings.GEMINI_MODEL,
        }
    except Exception as exc:
        return {
            "reply": (
                f"I couldn't reach Gemini right now ({type(exc).__name__}), "
                f"but here is what our knowledge base says:\n\n{retrieved_docs[0]['content']}"
            ),
            "matched_topics": matched_topics,
            "suggest_lead_capture": suggest_lead,
            "recommended_interest": recommended_interest,
            "model_used": "fallback-on-error",
        }


def qualify_lead_and_draft_email(lead: dict[str, Any]) -> dict[str, str]:
    """Use Gemini structured JSON output to qualify a lead and draft a personalized reply."""
    if _is_key_configured():
        system_prompt = (
            "You are a CRM lead qualification AI for Codenixia (an AI/LLM training and "
            "business automation company in Pune). Always respond with valid JSON."
        )
        prompt = (
            "Analyze this incoming business/student lead and return a JSON object with exact keys:\n"
            '- "priority": one of "HOT", "WARM", or "COLD"\n'
            '- "intent": short 2-4 word label (e.g. "Program Enrollment", "Custom AI Project", "General Inquiry")\n'
            '- "summary": concise 1-sentence summary for the admin dashboard\n'
            '- "email_subject": friendly professional email subject line\n'
            '- "email_body": personalized 4-6 line follow-up email addressed to the lead by first name\n\n'
            f"Lead Name: {lead['name']}\n"
            f"Organization/College: {lead.get('organization') or 'Not provided'}\n"
            f"Interest Area: {lead['interest']}\n"
            f"Message: {lead['message']}\n"
        )
        try:
            raw_json = _call_gemini(
                system_instruction=system_prompt,
                user_prompt=prompt,
                temperature=0.3,
                max_output_tokens=500,
                json_mode=True,
            )
            parsed = json.loads(raw_json)
            priority = str(parsed.get("priority", "WARM")).upper()
            if priority not in {"HOT", "WARM", "COLD"}:
                priority = "WARM"
            return {
                "priority": priority,
                "intent": str(parsed.get("intent", "Program Inquiry"))[:60],
                "summary": str(parsed.get("summary", ""))[:300],
                "email_subject": str(
                    parsed.get("email_subject", f"Thank you for contacting Codenixia, {lead['name']}")
                ),
                "email_body": str(parsed.get("email_body", "")),
                "ai_mode": f"gemini ({settings.GEMINI_MODEL})",
            }
        except Exception:
            pass

    msg_lower = lead["message"].lower()
    if any(w in msg_lower for w in ("fee", "join", "enroll", "urgent", "demo", "quote", "hire", "buy")):
        priority = "HOT"
    elif len(lead["message"].strip()) > 20:
        priority = "WARM"
    else:
        priority = "COLD"

    first_name = lead["name"].split()[0] if lead["name"].strip() else "there"
    return {
        "priority": priority,
        "intent": f"{lead['interest']} Inquiry",
        "summary": f"{lead['name']} inquired about {lead['interest']}.",
        "email_subject": f"Next Steps for {lead['interest']} — Codenixia",
        "email_body": (
            f"Hi {first_name},\n\n"
            f"Thank you for reaching out to Codenixia regarding {lead['interest']}. "
            "We have received your message and logged your request with our team.\n\n"
            "One of our mentors will connect with you shortly with details and next steps.\n\n"
            "Best regards,\nCodenixia Team | Pune"
        ),
        "ai_mode": "rule-based-fallback",
    }
