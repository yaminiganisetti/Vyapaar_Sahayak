import re

GREETING_WORDS = {
    "hi", "hello", "hey", "namaste", "namaskaram", "vanakkam", "good morning",
    "good afternoon", "good evening", "thanks", "thank you", "ok", "okay",
    "నమస్కారం", "హలో", "ధన్యవాదాలు", "సరే",
    "नमस्ते", "नमस्कार", "धन्यवाद", "शुक्रिया", "ठीक है",
}

# Strong business-domain vocabulary (English + Hindi/Hinglish + Telugu/Tenglish)
BUSINESS_TERMS = {
    "business", "startup", "company", "enterprise", "msme", "udyam", "shop", "store",
    "factory", "unit", "manufacturing", "trade", "trading", "service", "services",
    "retail", "wholesale", "distribution", "bakery", "restaurant", "catering", "food",
    "fssai", "gst", "gstin", "tax", "tds", "itr", "income tax", "invoice", "invoicing",
    "accounting", "bookkeeping", "profit", "loss", "margin", "pricing", "price",
    "cash flow", "working capital", "seed capital", "limited capital", "startup capital",
    "capital investment", "investment", "budget", "cost",
    "inventory", "stock", "vendor", "supplier", "customer", "sales", "marketing",
    "branding", "advertising", "digital marketing", "ecommerce", "e-commerce", "online",
    "license", "licence", "registration", "register", "permit", "approval", "compliance",
    "proprietorship", "partnership", "llp", "pvt ltd", "private limited", "structure",
    "loan", "mudra", "pmegp", "cgtmse", "scheme", "subsidy", "grant", "funding",
    "bank loan", "business loan", "credit", "turnover", "revenue", "employee", "hiring",
    "staff", "labour", "labor", "epfo", "esic", "iec", "import", "export", "dgft",
    "pollution", "trade license", "professional tax", "shops and establishments",
    "gumasta", "pan", "incorporation", "expand", "expansion", "growth", "franchise",
    "agriculture", "dairy", "healthcare", "clinic", "pharmacy", "education", "coaching",
    "construction", "freelance", "consultant", "paper bag", "paper bags",
    # Telugu / Tenglish
    "వ్యాపారం", "బిజినెస్", "ఉద్యం", "ఉద్యమ్", "జిఎస్టి", "జీఎస్టీ", "ఫుడ్", "లైసెన్స్",
    "రిజిస్ట్రేషన్", "లోన్", "రుణం", "పథకం", "సబ్సిడీ", "లాభం", "నష్టం", "అమ్మకాలు",
    "షాప్", "దుకాణం", "బేకరీ", "రెస్టారెంట్", "పన్ను", "టర్నోవర్", "పెట్టుబడి",
    "vyaparam", "pettali", "kavali", "vyaparamlo",
    # Hindi / Hinglish
    "व्यापार", "बिजनेस", "उद्यम", "जीएसटी", "लाइसेंस", "रजिस्ट्रेशन", "लोन", "ऋण",
    "योजना", "सब्सिडी", "मुनाफा", "नुकसान", "बिक्री", "दुकान", "निवेश", "पूंजी",
    "vyapar", "dukan", "karobar", "munafa", "udhyog",
}

OFF_TOPIC_PATTERNS = (
    re.compile(r"\bcapital of\b", re.IGNORECASE),
    re.compile(r"\bwho is the (?:president|prime minister|actor|actress|captain)\b", re.IGNORECASE),
    re.compile(r"\b(?:cricket|football|ipl|world cup|movie|song|lyrics|joke|poem|horoscope|astrology|weather|recipe)\b", re.IGNORECASE),
    re.compile(r"\bwrite (?:a )?(?:poem|story|essay|song|code)\b", re.IGNORECASE),
    re.compile(r"\bwhat is (?:python|java|javascript|c\+\+|html|css|photosynthesis|gravity)\b", re.IGNORECASE),
)

INTENT_RULES = [
    (
        "gov_registration",
        "gov_registration",
        (
            "udyam", "gst", "fssai", "foscos", "shops and establishments", "trade license",
            "professional tax", "iec", "import export", "startup india", "dpiit",
            "factory license", "pollution", "epfo", "esic", "labour", "labor", "gumasta",
            "register", "registration", "license", "licence", "permit", "documents",
            "portal", "రిజిస్ట్రేషన్", "లైసెన్స్", "पंजीकरण", "रजिस्ट्रेशन", "लाइसेंस",
        ),
        [
            {"label": "Check Eligibility", "path": "/eligibility"},
            {"label": "Document Checklist", "path": "/documents"},
            {"label": "Government Services", "path": "/government-services"},
        ],
    ),
    (
        "schemes_finance",
        "schemes_finance",
        (
            "scheme", "schemes", "subsidy", "subsidies", "mudra", "pmegp", "cgtmse",
            "business loan", "msme loan", "collateral", "credit guarantee", "grant",
            "funding", "loan", "పథకం", "సబ్సిడీ", "రుణం", "లోన్", "योजना", "सब्सिडी", "लोन",
        ),
        [
            {"label": "Check Udyam Eligibility", "path": "/eligibility"},
            {"label": "Create Action Plan", "path": "/action-plans"},
        ],
    ),
    (
        "tax_compliance",
        "tax_compliance",
        (
            "income tax", "tds", "itr", "tax filing", "gstr", "invoice", "invoicing",
            "bookkeeping", "financial record", "annual compliance", "renewal", "audit",
            "gst return", "పన్ను", "टैक्स",
        ),
        [
            {"label": "Check GST Eligibility", "path": "/eligibility"},
            {"label": "My Applications", "path": "/applications"},
        ],
    ),
    (
        "startup_structure",
        "startup_structure",
        (
            "start a business", "new business", "begin", "where to begin", "business idea",
            "business structure", "proprietorship", "partnership", "llp", "pvt ltd",
            "private limited", "limited capital", "business plan", "sequence",
            "which structure", "మొదలుపెట్టాలి", "వ్యాపారం", "शुरू करना",
        ),
        [
            {"label": "Create Action Plan", "path": "/action-plans"},
            {"label": "Complete Business Profile", "path": "/business-profile"},
        ],
    ),
    (
        "marketing_sales",
        "marketing_sales",
        (
            "marketing", "digital marketing", "social media", "sales", "increase sales",
            "customer acquisition", "customers", "branding", "advertising", "ecommerce",
            "e-commerce", "marketplace", "amazon", "flipkart", "retention", "అమ్మకాలు", "बिक्री",
        ),
        [
            {"label": "Create Action Plan", "path": "/action-plans"},
        ],
    ),
    (
        "finance_management",
        "finance_management",
        (
            "profit", "profitability", "loss", "margin", "cash flow", "working capital",
            "budget", "budgeting", "pricing", "cost reduction", "inventory", "stock",
            "hiring", "employees", "operations", "vendor", "expand", "expansion",
            "accounting", "automate", "లాభం", "మునాఫా", "मुनाफा",
        ),
        [
            {"label": "Create Action Plan", "path": "/action-plans"},
        ],
    ),
]

OFF_TOPIC_REDIRECTS = {
    "en": (
        "I'm Vyapaar Sahayak, your AI business advisor. I can help with starting, "
        "registering, managing, financing, and growing your business in India. "
        "Please ask me a business-related question."
    ),
    "hi": (
        "मैं व्यापार सहायक हूँ, आपका AI बिजनेस सलाहकार। मैं भारत में नया व्यापार शुरू करने, "
        "रजिस्ट्रेशन, लाइसेंस, टैक्स, सरकारी योजनाओं, वित्त और व्यापार बढ़ाने में मदद कर सकता हूँ। "
        "कृपया व्यापार से जुड़ा कोई सवाल पूछें।"
    ),
    "te": (
        "నేను వ్యాపార సహాయక్‌ను, మీ AI బిజినెస్ అడ్వైజర్‌ను. భారతదేశంలో కొత్త వ్యాపారం ప్రారంభించడం, "
        "రిజిస్ట్రేషన్లు, లైసెన్సులు, ప్రభుత్వ పథకాలు, ఫైనాన్స్ మరియు వ్యాపార అభివృద్ధిలో నేను సహాయం చేయగలను. "
        "దయచేసి వ్యాపారానికి సంబంధించిన ప్రశ్న అడగండి."
    ),
}


def get_off_topic_redirect(language="en"):
    return OFF_TOPIC_REDIRECTS.get(language, OFF_TOPIC_REDIRECTS["en"])


def _has_business_signal(text_lower):
    return any(term in text_lower for term in BUSINESS_TERMS)


def classify_business_intent(message, history=None):
    """
    Context-aware business-domain classifier.
    Distinguishes greetings, legitimate business questions (including follow-ups),
    and unrelated off-topic trivia.
    """
    cleaned = " ".join((message or "").strip().split())
    lower = cleaned.lower()
    stripped_punct = re.sub(r"[?!.,।]+$", "", lower).strip()

    if stripped_punct in GREETING_WORDS or (len(lower) <= 18 and any(lower.startswith(g) for g in ("hi", "hello", "hey", "namaste", "namaskaram"))):
        if not _has_business_signal(lower):
            return {
                "is_business_related": True,
                "intent": "greeting",
                "category": "greeting",
                "matched_topics": [],
                "suggested_actions": [
                    {"label": "Check Eligibility", "path": "/eligibility"},
                    {"label": "Create Action Plan", "path": "/action-plans"},
                ],
            }

    has_business = _has_business_signal(lower)
    is_explicit_off_topic = any(pat.search(lower) for pat in OFF_TOPIC_PATTERNS)

    # Context-aware check: "Can I use Python to automate my accounting?" has business signal -> ALLOW!
    if is_explicit_off_topic and not has_business:
        return {
            "is_business_related": False,
            "intent": "off_topic",
            "category": "off_topic",
            "matched_topics": [],
            "suggested_actions": [],
        }

    matched_topics = []
    chosen_intent = "general_business_advice"
    chosen_category = "startup_structure"
    suggested_actions = [{"label": "Create Action Plan", "path": "/action-plans"}]

    for intent_name, category_name, keywords, actions in INTENT_RULES:
        hits = [kw for kw in keywords if kw in lower]
        if hits:
            if not matched_topics:
                chosen_intent = intent_name
                chosen_category = category_name
                suggested_actions = actions
            matched_topics.extend(hits[:3])

    word_count = len(cleaned.split())
    has_history = bool(history)

    # Strictly reject non-business questions when there is no business signal
    if not has_business and not matched_topics:
        # Allow only short conversational follow-up answers in an active business thread
        # (e.g., "paper bags", "small unit", "5 lakhs", "Andhra Pradesh", "yes")
        is_question_like = "?" in cleaned or any(
            lower.startswith(prefix)
            for prefix in (
                "who ", "what ", "where ", "when ", "why ", "how ",
                "explain ", "define ", "tell me ", "write ", "solve ", "calculate ",
                "give me ", "can you ", "do you ",
            )
        )
        if not has_history or is_question_like or word_count > 6:
            return {
                "is_business_related": False,
                "intent": "off_topic",
                "category": "off_topic",
                "matched_topics": [],
                "suggested_actions": [],
            }

    if not matched_topics and has_history:
        chosen_intent = "follow_up"
        chosen_category = "follow_up"

    return {
        "is_business_related": True,
        "intent": chosen_intent,
        "category": chosen_category,
        "matched_topics": matched_topics[:6],
        "suggested_actions": suggested_actions,
    }
