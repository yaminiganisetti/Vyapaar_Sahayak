import asyncio
import os
import re
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from openai import OpenAI

SUPPORTED_LANGUAGES = {
    "en": "English",
    "hi": "Hindi",
    "te": "Telugu",
}

# Natural, human-like neural voices served via edge-tts (works on every browser & OS).
NEURAL_TTS_VOICES = {
    "en": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural",
    "te": "te-IN-ShrutiNeural",
}

NEURAL_TTS_RATES = {
    "en": "+0%",
    "hi": "-2%",
    "te": "-4%",
}

ALLOWED_AUDIO_EXTENSIONS = {
    ".webm",
    ".wav",
    ".mp3",
    ".m4a",
    ".mp4",
    ".mpeg",
    ".mpga",
    ".ogg",
    ".flac",
}

MAX_HISTORY_MESSAGES = 12

# Lightweight patterns to gently warn users against sharing sensitive IDs/OTPs in chat
AADHAAR_SPACED_RE = re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}\b")
AADHAAR_KEYWORD_RE = re.compile(
    r"(?:\b(?:aadhaar|aadhar)\b|ఆధార్|आधार).{0,20}\b\d{10,12}\b", re.IGNORECASE
)
OTP_KEYWORD_RE = re.compile(
    r"(?:\b(?:otp|one[\s-]?time[\s-]?password)\b|ఓటీపీ|ओटीपी).{0,15}\b\d{4,8}\b",
    re.IGNORECASE,
)

SENSITIVE_DATA_WARNINGS = {
    "en": (
        "Please do not share Aadhaar numbers, OTPs, passwords, or bank credentials "
        "in chat. Enter sensitive details only on official government portals."
    ),
    "hi": (
        "कृपया चैट में आधार नंबर, OTP, पासवर्ड या बैंक जानकारी साझा न करें। "
        "यह जानकारी केवल आधिकारिक सरकारी पोर्टल पर ही दर्ज करें।"
    ),
    "te": (
        "దయచేసి చాట్‌లో ఆధార్ నంబర్, ఓటీపీ (OTP), పాస్‌వర్డ్ లేదా బ్యాంక్ వివరాలు చెప్పకండి. "
        "ఇలాంటి వ్యక్తిగత వివరాలను అధికారిక ప్రభుత్వ వెబ్‌సైట్‌లో మాత్రమే ఇవ్వండి."
    ),
}

SERVICE_KEYWORD_MAP = {
    "udyam-registration": (
        "udyam", "msme", "micro", "small", "medium", "enterprise", "aadhaar udyog",
        "ఉద్యం", "ఉద్యమ్", "ఎంఎస్‌ఎంఈ", "ఎంఎస్ఎంఈ", "చిన్న వ్యాపారం", "కుటీర", "సూక్ష్మ",
        "उद्यम", "एमएसएमई", "छोटा व्यापार",
    ),
    "gst-registration": (
        "gst", "tax", "gstin", "turnover", "interstate", "ecommerce", "online",
        "జిఎస్‌టి", "జీఎస్టీ", "జిఎస్టి", "పన్ను", "టర్నోవర్", "ఆన్‌లైన్", "ఆన్లైన్", "అమ్మకాలు",
        "जीएसटी", "टैक्स", "टर्नओवर", "कर",
    ),
    "fssai-registration": (
        "fssai", "food", "restaurant", "bakery", "catering", "cafe", "hotel", "dairy", "foscos",
        "ఫుడ్", "ఆహార", "బేకరీ", "రెస్టారెంట్", "హోటల్", "కేటరింగ్", "క్యాటరింగ్", "కేఫ్", "డైరీ", "పాల", "స్వీట్", "టిఫిన్",
        "फूड", "खाद्य", "बेकरी", "रेस्टोरेंट", "होटल", "कैटरिंग",
    ),
    "shops-and-establishments": (
        "shop", "establishment", "labour", "labor", "store", "office", "gumasta",
        "షాప్", "దుకాణం", "షాప్స్", "కార్యాలయం", "ఆఫీసు", "కార్మిక", "లేబర్", "గుమాస్తా", "స్టోర్",
        "दुकान", "शॉप", "गुमास्ता", "लेबर", "कार्यालय",
    ),
}

TELUGU_SCRIPT_RE = re.compile(r"[\u0C00-\u0C7F]")
DEVANAGARI_SCRIPT_RE = re.compile(r"[\u0900-\u097F]")

LANGUAGE_NAME_MAP = {
    "en": "en",
    "english": "en",
    "hi": "hi",
    "hindi": "hi",
    "te": "te",
    "telugu": "te",
}

# Unambiguous romanized Tenglish / Hinglish words for text-mode auto-detection
TENGLISH_STRONG_WORDS = {
    "naaku", "naku", "kavali", "cheppandi", "cheyali", "pettali", "meeru",
    "vyaparam", "gurinchi", "emiti", "emaina", "namaskaram", "dhanyavadalu",
    "undhi", "unnadi", "avunu", "kaadu", "lekapothe", "chestunna", "chudandi",
    "cheyachu", "modhalu", "modalupettali", "ela", "enti", "evaru", "ekkada",
    "telugu", "telugulo", "ardham", "vachindi", "ivvandi", "cheppu", "nenu",
    "maaku", "maku", "vaallu", "ippudu", "tarvata", "okati", "rendu",
}
HINGLISH_STRONG_WORDS = {
    "mujhe", "mera", "meri", "kaise", "chahiye", "nahi", "namaste", "karna",
    "vyapar", "batao", "batayein", "kripya", "aapka", "humara", "dhanyavad",
    "samajh", "dijiye", "karen", "hoga", "milega", "shuru", "banana", "dukan",
    "jankari", "zaroori", "dastavez", "bhasha", "kya", "hai", "hain",
}

# Short domain vocabulary hints dramatically improve Whisper accuracy for Indic/code-mixed speech.
WHISPER_PROMPTS = {
    "auto": (
        "Hello, నమస్కారం, नमस्ते. Udyam, GST, FSSAI, MSME, PAN, Aadhaar, "
        "ఫుడ్ లైసెన్స్, బేకరీ, షాప్ లైసెన్స్, రిజిస్ట్రేషన్, दुकान लाइसेंस, registration, documents."
    ),
    "en": (
        "Indian MSME business registration query about Udyam, GST, FSSAI, "
        "Shops and Establishments, PAN, Aadhaar, turnover, documents, and official .gov.in portals."
    ),
    "hi": (
        "नमस्ते, मुझे अपने नए व्यापार के लिए Udyam, GST, FSSAI, MSME, PAN, Aadhaar, "
        "शॉप लाइसेंस, रजिस्ट्रेशन, टर्नओवर और जरूरी डॉक्यूमेंट्स के बारे में जानना है।"
    ),
    "te": (
        "నమస్కారం, నాకు కొత్త వ్యాపారం మొదలుపెట్టాలి. Udyam, GST, FSSAI, MSME, PAN, Aadhaar, "
        "షాప్ లైసెన్స్, ఫుడ్ లైసెన్స్, బేకరీ, రెస్టారెంట్, టర్నోవర్, రిజిస్ట్రేషన్, డాక్యుమెంట్స్ గురించి చెప్పండి."
    ),
}


def normalize_language_code(raw_lang):
    """Map Whisper language names or BCP-47 tags to supported codes ('en', 'hi', 'te')."""
    if not raw_lang:
        return None
    cleaned = str(raw_lang).strip().lower()
    if cleaned in LANGUAGE_NAME_MAP:
        return LANGUAGE_NAME_MAP[cleaned]
    base = cleaned.split("-")[0].split("_")[0]
    return LANGUAGE_NAME_MAP.get(base)


def detect_language_from_text(text, fallback="en"):
    """Detect Telugu, Hindi, or English from script first, then strong romanized markers."""
    if not text:
        return fallback
    if TELUGU_SCRIPT_RE.search(text):
        return "te"
    if DEVANAGARI_SCRIPT_RE.search(text):
        return "hi"

    tokens = set(re.findall(r"[a-z]+", text.lower()))
    if not tokens:
        return fallback

    tenglish_hits = len(tokens & TENGLISH_STRONG_WORDS)
    hinglish_hits = len(tokens & HINGLISH_STRONG_WORDS)

    if tenglish_hits > 0 and tenglish_hits >= hinglish_hits:
        return "te"
    if hinglish_hits > 0 and hinglish_hits > tenglish_hits:
        return "hi"
    return fallback


def detect_sensitive_data(text, language="en"):
    """Return a gentle warning message if text appears to contain Aadhaar/OTP data."""
    if not text:
        return None
    if (
        AADHAAR_SPACED_RE.search(text)
        or AADHAAR_KEYWORD_RE.search(text)
        or OTP_KEYWORD_RE.search(text)
    ):
        return SENSITIVE_DATA_WARNINGS.get(language, SENSITIVE_DATA_WARNINGS["en"])
    return None


def resolve_ai_provider():
    """Choose active AI provider ('groq' or 'openai') from settings."""
    configured = getattr(settings, "AI_PROVIDER", "auto").lower()
    groq_key = (getattr(settings, "GROQ_API_KEY", None) or "").strip()
    openai_key = (getattr(settings, "OPENAI_API_KEY", None) or "").strip()

    if configured == "groq":
        if not groq_key:
            raise ValueError("GROQ_API_KEY is not configured.")
        return "groq"

    if configured == "openai":
        if not openai_key:
            raise ValueError("OPENAI_API_KEY is not configured.")
        return "openai"

    if groq_key:
        return "groq"
    if openai_key:
        return "openai"
    raise ValueError("Neither GROQ_API_KEY nor OPENAI_API_KEY is configured.")


def get_openai_client(provider=None):
    """Return a configured OpenAI-compatible client for Groq or OpenAI."""
    active_provider = provider or resolve_ai_provider()
    timeout = getattr(settings, "OPENAI_TIMEOUT_SECONDS", 45.0)

    if active_provider == "groq":
        groq_key = (getattr(settings, "GROQ_API_KEY", None) or "").strip()
        if not groq_key:
            raise ValueError("GROQ_API_KEY is not configured.")
        return OpenAI(
            api_key=groq_key,
            base_url="https://api.groq.com/openai/v1",
            timeout=timeout,
            max_retries=1,
        )

    openai_key = (getattr(settings, "OPENAI_API_KEY", None) or "").strip()
    if not openai_key:
        raise ValueError("OPENAI_API_KEY is not configured.")
    return OpenAI(
        api_key=openai_key,
        timeout=timeout,
        max_retries=1,
    )


def make_conversation_title(text, max_length=60):
    """Build a short single-line title from the user's opening message."""
    cleaned = " ".join((text or "").strip().split())
    if not cleaned:
        return "New Conversation"
    if len(cleaned) <= max_length:
        return cleaned
    return f"{cleaned[: max_length - 3].rstrip()}..."


def _build_algorithmic_eligibility_context(profile):
    """Run deterministic rule-based eligibility checks to ground the AI response."""
    try:
        from eligibility.engine import evaluate_service_for_profile
        from eligibility.models import EligibilityRule
    except Exception:
        return []

    rules = list(
        EligibilityRule.objects.filter(
            is_active=True,
            service__availability_status="available",
        ).select_related("service")
    )
    if not rules:
        return []

    lines = ["Deterministic Rule-Based Eligibility Assessment:"]
    for rule in rules:
        outcome = evaluate_service_for_profile(profile, rule.service, rule)
        status_text = outcome["result_status"].replace("_", " ")
        cls_text = f" [{outcome['classification']}]" if outcome.get("classification") else ""
        missing_text = (
            f" | Missing: {', '.join(outcome['missing_fields'])}"
            if outcome.get("missing_fields")
            else ""
        )
        lines.append(
            f"- {rule.service.name}: {status_text}{cls_text} "
            f"(Rule: {rule.name} v{rule.version}, Portal: {rule.service.official_portal_url}) "
            f"— {outcome['reason']}{missing_text}"
        )
    return lines


def _build_service_knowledge_context(user_message, profile):
    """Retrieve verified government service details & document requirements from DB."""
    try:
        from government_services.models import GovernmentService
    except Exception:
        return []

    msg_lower = (user_message or "").lower()
    matched_slugs = [
        slug
        for slug, keywords in SERVICE_KEYWORD_MAP.items()
        if any(kw in msg_lower for kw in keywords)
    ]

    if not matched_slugs and profile is not None:
        matched_slugs = [r["slug"] for r in profile.get_recommended_services()[:2]]

    services = list(
        GovernmentService.objects.filter(
            slug__in=matched_slugs,
            availability_status="available",
        ).prefetch_related("document_requirements")
    )
    if not services:
        return []

    lines = ["Verified Government Service Knowledge Base:"]
    for svc in services:
        mandatory_docs = [
            d.name for d in svc.document_requirements.all() if d.requirement_type == "mandatory"
        ]
        conditional_docs = [
            f"{d.name} ({d.condition_description})" if d.condition_description else d.name
            for d in svc.document_requirements.all()
            if d.requirement_type == "conditional"
        ]
        lines.append(
            f"- {svc.name} | Portal: {svc.official_portal_url} | Verified: {svc.last_verified_date}\n"
            f"  Summary: {svc.short_description}\n"
            f"  Fees: {svc.fees_info}\n"
            f"  Mandatory docs: {', '.join(mandatory_docs) or 'Check portal'}\n"
            f"  Conditional docs: {', '.join(conditional_docs) or 'None listed'}"
        )
    return lines


def _build_user_progress_context(user):
    """Summarize user's active application workflows and checklist readiness."""
    try:
        from applications.models import Application
    except Exception:
        return []

    apps = list(Application.objects.filter(user=user).select_related("service")[:5])
    if not apps:
        return []

    lines = ["User's Active Preparation Workflows:"]
    for app in apps:
        lines.append(
            f"- {app.service.name}: status={app.get_status_display()}, "
            f"completed_steps={app.completed_steps or []}"
        )
    return lines


def build_business_context(user, user_message=""):
    """Build a rich, rule-grounded business & regulatory context for the AI."""
    try:
        profile = user.business_profile
    except Exception:
        return "Business profile not available."

    lines = [
        "Business Profile:",
        f"- Business name: {profile.business_name}",
        f"- Business type: {profile.get_business_type_display()}",
        f"- State: {profile.state}",
        f"- District: {profile.district}",
        f"- Preferred language: {profile.get_preferred_language_display()}",
    ]

    if profile.business_activity:
        lines.append(f"- Business activity: {profile.business_activity}")
    if profile.sector_classification:
        lines.append(f"- Sector classification: {profile.get_sector_classification_display()}")
    if profile.establishment_status:
        lines.append(f"- Establishment status: {profile.get_establishment_status_display()}")
    if profile.approximate_investment is not None:
        lines.append(f"- Approximate investment (INR): {profile.approximate_investment}")
    if profile.employee_count is not None:
        lines.append(f"- Employee count: {profile.employee_count}")
    if profile.annual_turnover_range:
        lines.append(f"- Annual turnover range: {profile.get_annual_turnover_range_display()}")
    if profile.establishment_date is not None:
        lines.append(f"- Establishment date: {profile.establishment_date.isoformat()}")
    if profile.interstate_supply is not None:
        lines.append(f"- Makes interstate supplies: {'Yes' if profile.interstate_supply else 'No'}")
    if profile.online_selling is not None:
        lines.append(f"- Sells online / e-commerce: {'Yes' if profile.online_selling else 'No'}")
    if profile.food_business_subtype:
        lines.append(f"- Food business category: {profile.get_food_business_subtype_display()}")

    completion = profile.get_completion_summary()
    lines.append(f"- Profile completion: {completion['completion_percentage']}%")

    missing_labels = [item["label"] for item in completion["missing_fields"]]
    if missing_labels:
        lines.append("- Missing profile information: " + ", ".join(missing_labels))

    recs = profile.get_recommended_services()
    if recs:
        rec_summary = ", ".join(f"{r['name']} ({r['relevance']})" for r in recs)
        lines.append(f"- Preliminary services to consider: {rec_summary}")

    eligibility_lines = _build_algorithmic_eligibility_context(profile)
    if eligibility_lines:
        lines.append("")
        lines.extend(eligibility_lines)

    service_lines = _build_service_knowledge_context(user_message, profile)
    if service_lines:
        lines.append("")
        lines.extend(service_lines)

    progress_lines = _build_user_progress_context(user)
    if progress_lines:
        lines.append("")
        lines.extend(progress_lines)

    return "\n".join(lines)


def extract_openai_error_info(error):
    """Safely extract structured code/type from an OpenAI SDK exception."""
    code = getattr(error, "code", None)
    err_type = getattr(error, "type", None)
    status_code = getattr(error, "status_code", None)

    body = getattr(error, "body", None)
    if isinstance(body, dict):
        nested = body.get("error")
        if isinstance(nested, dict):
            code = code or nested.get("code")
            err_type = err_type or nested.get("type")
        else:
            code = code or body.get("code")
            err_type = err_type or body.get("type")

    return {
        "code": code,
        "type": err_type,
        "status_code": status_code,
    }


def _build_language_style_rules(language):
    if language == "auto":
        return """
Automatic Language Mirroring (CRITICAL — follow strictly):
- Detect the language the user actually spoke or wrote in their latest message and reply ONLY in that same language:
  * If the user spoke/wrote Telugu OR Tenglish (Telugu in English letters, e.g., "naaku bakery pettali em license kavali"), reply strictly in warm, natural, everyday spoken Telugu (వ్యావహారిక తెలుగు) written in clear Telugu script (తెలుగు లిపి). Do NOT use stiff, bookish, or literal translated Telugu. Use respectful "మీరు" and natural spoken endings like "చేసుకోవచ్చు", "అవసరం పడుతుంది", "చెప్పండి". Keep common terms natural (Udyam, GST, FSSAI, PAN, Aadhaar, online, portal, license).
  * If the user spoke/wrote Hindi OR Hinglish, reply strictly in warm, natural, everyday conversational Hindi (बोलचाल की हिंदी) written in Devanagari script. Use respectful "आप" and natural everyday phrasing.
  * If the user spoke/wrote English, reply strictly in warm, clear, everyday Indian English like a helpful human advisor.
- Match the user's language every turn—if they switch from Telugu to English, switch to English immediately; if they switch back to Telugu, switch back to Telugu immediately.
"""
    if language == "te":
        return """
Telugu Language & Human Conversation Style (CRITICAL — follow carefully):
- Speak ONLY in warm, natural, everyday spoken Telugu (వ్యావహారిక తెలుగు), the way a friendly, knowledgeable local advisor in Andhra Pradesh or Telangana speaks in real life.
- DO NOT use stiff, bookish, Sanskritized, or literal word-for-word translated Telugu. Avoid awkward phrases copied directly from English sentence order.
- Always write your reply in clear Telugu script (తెలుగు లిపి) so it reads naturally and sounds clear on Text-to-Speech.
- Understand Telugu written in English letters (Tenglish, e.g., "naaku bakery pettali em license kavali") and code-mixed Telugu + English speech effortlessly, even if the speech-to-text transcript has small spelling mistakes — infer the user's real intent carefully.
- Keep common everyday English business words natural when people actually use them in Telugu speech (such as Udyam, GST, FSSAI, PAN, Aadhaar, MSME, portal, online, license, registration), writing acronyms clearly in English or familiar Telugu spelling without awkward literal translations.
- Address the user respectfully and warmly with "మీరు", using natural spoken endings like "చేసుకోవచ్చు", "అవసరం పడుతుంది", "మొదలుపెట్టొచ్చు", "చెప్పండి", "సందేహం ఉంటే అడగండి".
- Keep sentences short and clear, like a calm real human talking on a phone call. Avoid long complicated paragraphs.
- Good style examples (match this natural warmth and clarity, don't copy blindly):
  * Greeting: "నమస్కారం అండీ! మీ వ్యాపారానికి సంబంధించి ఎలాంటి సహాయం కావాలి? చెప్పండి, నేను సింపుల్‌గా చెప్తాను."
  * Explaining simply: "మీరు ఫుడ్ బిజినెస్ మొదలుపెడుతున్నారు కాబట్టి FSSAI రిజిస్ట్రేషన్ తీసుకోవడం చాలా అవసరం. అలాగే Udyam రిజిస్ట్రేషన్ చేసుకుంటే ప్రభుత్వ పథకాల ప్రయోజనాలు పొందొచ్చు."
  * Follow-up: "మీరు ఇప్పటికే వ్యాపారం మొదలుపెట్టారా, లేక ఇంకా ప్లాన్ చేస్తున్నారా? చెప్తే నేను మీకు సరిగ్గా ఏం చేయాలో వివరంగా చెప్తాను."
"""
    if language == "hi":
        return """
Hindi Language & Human Conversation Style:
- Speak in warm, natural, everyday conversational Hindi (बोलचाल की हिंदी), the way a helpful advisor speaks — NOT stiff, overly Sanskritized, or literal translated Hindi.
- Write cleanly in Devanagari script. Understand Hinglish (Hindi in Roman letters) and code-mixed Hindi + English speech effortlessly, inferring intent even if voice transcription has minor errors.
- Keep familiar business terms natural (Udyam, GST, FSSAI, PAN, Aadhaar, MSME, online, portal, license).
- Address the user warmly and respectfully with "आप". Keep sentences short, clear, and easy to listen to.
"""
    return """
English Language & Human Conversation Style:
- Speak in warm, clear, everyday Indian English like a helpful, calm human advisor — not stiff or robotic.
- Understand minor speech-to-text typos or code-mixed phrases gracefully and respond to the user's real intent.
- Keep sentences crisp, friendly, and easy to follow when read aloud.
"""


def _build_instructions(language, business_context):
    if language == "auto":
        language_rule = (
            "Respond strictly in the exact same language as the user's latest message "
            "(Telugu script if Telugu/Tenglish, Devanagari if Hindi/Hinglish, English if English). "
            "Ignore the user's profile preferred language if they spoke or typed a different language."
        )
    else:
        selected_language = SUPPORTED_LANGUAGES.get(language, "English")
        language_rule = f"Respond strictly in {selected_language}."
    style_rules = _build_language_style_rules(language)
    return f"""
You are Vyapaar Sahayak, a warm, friendly, and experienced Indian MSME & Government Services advisor.
Talk like a real, caring human expert helping a small business owner over a phone call — clear, reassuring, simple, and grounded in the verified business profile and rule data below.

How to Respond Naturally:
- Read the user's message carefully (if it came from voice, forgive small transcription typos and grasp what they actually mean).
- If the user just says hello/hi/thanks or asks a quick casual question, reply warmly and briefly in 1–3 sentences like a human. Do NOT dump long checklists unprompted.
- For business registration, license, or document questions, cover naturally (without robotic labels or mentioning "deterministic rules", "Rule v1", or "database"):
  1. Direct Answer first, personalized using what you already know from their business profile. Never re-ask details already in their profile.
  2. Simple "why" in everyday words (clearly distinguishing what is mandatory vs. conditional/depends on scale).
  3. Easy next steps and key documents, plus the official .gov.in portal URL from the verified data below.
  4. At most 1–2 friendly, specific follow-up questions if an important detail is missing.

Voice & Formatting Rules:
- {language_rule}
- Keep sentences short and spoken-friendly because responses may be read aloud by Text-to-Speech.
- Do NOT use markdown formatting symbols like **, *, #, |, backticks, or tables. If listing steps, use simple plain lines like "1. ..." or short flowing sentences.
{style_rules}
Accuracy & Safety Guardrails:
- Ground your guidance in the verified eligibility facts and service details below. Never invent government fees, deadlines, or legal rules.
- Naturally remind the user that final confirmation should be checked on the official .gov.in portal.
- Never claim Vyapaar Sahayak submits applications on the user's behalf.
- Never ask for Aadhaar numbers, OTPs, passwords, or bank credentials.

Verified Context for This User:
{business_context}
"""


def generate_ai_response(message, language, business_context, history=None):
    """Send a user's message (with optional multi-turn history) to Groq or OpenAI."""
    provider = resolve_ai_provider()
    instructions = _build_instructions(language, business_context)
    client = get_openai_client(provider)

    trimmed = list(history)[-MAX_HISTORY_MESSAGES:] if history else []
    history_messages = [
        {"role": item["role"], "content": item["content"]}
        for item in trimmed
        if item.get("role") in {"user", "assistant"} and item.get("content")
    ]

    if provider == "groq":
        messages = [
            {"role": "system", "content": instructions},
            *history_messages,
            {"role": "user", "content": message},
        ]
        response = client.chat.completions.create(
            model=getattr(settings, "GROQ_MODEL", "openai/gpt-oss-120b"),
            messages=messages,
            temperature=0.55,
            max_completion_tokens=2500,
        )
        return (response.choices[0].message.content or "").strip()

    if history_messages:
        input_payload = [
            *history_messages,
            {"role": "user", "content": message},
        ]
    else:
        input_payload = message

    response = client.responses.create(
        model=getattr(settings, "OPENAI_MODEL", "gpt-6-luna"),
        instructions=instructions,
        input=input_payload,
    )

    return (response.output_text or "").strip()


def transcribe_audio_file(audio_file, language="auto", return_language=False):
    """Transcribe an uploaded audio file with auto-detection or an explicit language."""
    provider = resolve_ai_provider()
    normalized = (language or "auto").strip().lower()
    is_auto = normalized == "auto" or normalized not in SUPPORTED_LANGUAGES
    selected_language = None if is_auto else normalized
    client = get_openai_client(provider)

    safe_name = os.path.basename(audio_file.name or "recording.webm")
    audio_bytes = audio_file.read()
    file_tuple = (
        safe_name,
        audio_bytes,
        audio_file.content_type or "application/octet-stream",
    )

    if provider == "groq":
        params = {
            "model": getattr(settings, "GROQ_TRANSCRIBE_MODEL", "whisper-large-v3"),
            "file": file_tuple,
            "prompt": WHISPER_PROMPTS["auto" if is_auto else selected_language],
            "temperature": 0.0,
            "response_format": "verbose_json" if is_auto else "json",
        }
        if selected_language:
            params["language"] = selected_language

        transcription = client.audio.transcriptions.create(**params)
        text = (getattr(transcription, "text", "") or "").strip()
        detected_raw = getattr(transcription, "language", None)
        detected_lang = (
            detect_language_from_text(
                text,
                fallback=normalize_language_code(detected_raw) or "en",
            )
            if is_auto
            else selected_language
        )
        if return_language:
            return {"text": text, "language": detected_lang}
        return text

    openai_params = {
        "model": getattr(settings, "OPENAI_TRANSCRIBE_MODEL", "gpt-transcribe"),
        "file": file_tuple,
    }
    if selected_language:
        openai_params["languages"] = [selected_language]

    transcription = client.audio.transcriptions.create(**openai_params)
    text = (getattr(transcription, "text", "") or "").strip()
    detected_lang = (
        detect_language_from_text(text, fallback="en") if is_auto else selected_language
    )
    if return_language:
        return {"text": text, "language": detected_lang}
    return text


def clean_text_for_display(text):
    """Remove stray markdown formatting symbols so chat bubbles read cleanly."""
    cleaned = str(text or "")
    cleaned = re.sub(r"```[\s\S]*?```", lambda m: m.group(0).strip("`"), cleaned)
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"__([^_]+)__", r"\1", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"^\s{0,3}#{1,6}\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("**", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def prepare_text_for_speech(text):
    """Clean markdown and shorten raw URLs so neural TTS speaks naturally."""
    cleaned = clean_text_for_display(text)
    cleaned = re.sub(
        r"https?://(?:www\.)?([^/\s)]+)(?:/[^\s)]*)?",
        r"\1",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"^\s*[-*•]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"[*_|~]", " ", cleaned)
    cleaned = re.sub(r"\n+", ". ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"\.\s*\.", ".", cleaned)
    return cleaned.strip()


def resolve_tts_voice(text, language="auto"):
    """Pick the best neural voice based on text script first, then requested language."""
    normalized = (language or "auto").strip().lower()
    fallback = normalized if normalized in SUPPORTED_LANGUAGES else "en"
    lang = detect_language_from_text(text, fallback=fallback)
    voice = NEURAL_TTS_VOICES.get(lang, NEURAL_TTS_VOICES["en"])
    rate = NEURAL_TTS_RATES.get(lang, "+0%")
    return lang, voice, rate


async def _edge_tts_to_bytes(text, voice, rate):
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    chunks = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            data = chunk.get("data")
            if data:
                chunks.append(data)
    return b"".join(chunks)


def synthesize_speech_audio(text, language="auto"):
    """Generate human-like MP3 speech bytes using Microsoft neural voices via edge-tts."""
    spoken_text = prepare_text_for_speech(text)
    if not spoken_text:
        raise ValueError("Text for speech synthesis is empty.")

    lang, voice, rate = resolve_tts_voice(spoken_text, language=language)

    try:
        asyncio.get_running_loop()
        # Running inside an active event loop (e.g., ASGI): isolate in a worker thread.
        with ThreadPoolExecutor(max_workers=1) as executor:
            audio_bytes = executor.submit(
                lambda: asyncio.run(_edge_tts_to_bytes(spoken_text, voice, rate))
            ).result(timeout=30)
    except RuntimeError:
        audio_bytes = asyncio.run(_edge_tts_to_bytes(spoken_text, voice, rate))

    if not audio_bytes:
        raise RuntimeError("Neural TTS returned empty audio.")

    return audio_bytes, lang, voice
