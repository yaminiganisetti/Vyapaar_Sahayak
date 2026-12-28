"""
Business Context Manager: combines user's BusinessProfile, deterministic
EligibilityEngine results, verified GovernmentService records, Knowledge Base
retrieval, and active Application workflows into a grounded advisor context.
"""

from .knowledge_base import retrieve_business_knowledge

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


def _build_algorithmic_eligibility_context(profile):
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


OFFICIAL_PERMISSION_DIRECTORY = [
    {
        "title": "National Single Window System (NSWS) — Central & State Approvals",
        "url": "https://www.nsws.gov.in/",
        "snippet": "Single portal to identify and apply for central and state business approvals, licenses, and clearances.",
        "is_official": True,
        "domain": "nsws.gov.in",
    },
    {
        "title": "Udyam Registration (MSME) — Ministry of MSME",
        "url": "https://udyamregistration.gov.in/",
        "snippet": "Free official portal for MSME Udyam registration and certificate.",
        "is_official": True,
        "domain": "udyamregistration.gov.in",
    },
    {
        "title": "GST Portal — Goods and Services Tax Registration",
        "url": "https://www.gst.gov.in/",
        "snippet": "Official portal for GSTIN registration, tax filing, and compliance.",
        "is_official": True,
        "domain": "gst.gov.in",
    },
    {
        "title": "FoSCoS FSSAI — Food Business Registration & License",
        "url": "https://foscos.fssai.gov.in/",
        "snippet": "Official FSSAI Food Safety Compliance System for Basic Registration, State, and Central Licenses.",
        "is_official": True,
        "domain": "foscos.fssai.gov.in",
    },
    {
        "title": "Startup India Portal — DPIIT Recognition & Schemes",
        "url": "https://www.startupindia.gov.in/",
        "snippet": "Official portal for DPIIT Startup recognition, tax exemptions, and government schemes.",
        "is_official": True,
        "domain": "startupindia.gov.in",
    },
    {
        "title": "Ministry of Corporate Affairs (MCA) — LLP / Pvt Ltd Registration",
        "url": "https://www.mca.gov.in/",
        "snippet": "Official portal for company incorporation (Private Limited, OPC, LLP).",
        "is_official": True,
        "domain": "mca.gov.in",
    },
    {
        "title": "Shram Suvidha Portal — Labour, EPFO & ESIC Registrations",
        "url": "https://shramsuvidha.gov.in/",
        "snippet": "Unified Ministry of Labour & Employment portal for labour compliance, EPFO, and ESIC.",
        "is_official": True,
        "domain": "shramsuvidha.gov.in",
    },
    {
        "title": "DGFT Portal — Import Export Code (IEC)",
        "url": "https://www.dgft.gov.in/",
        "snippet": "Official Directorate General of Foreign Trade portal for Importer-Exporter Code (IEC).",
        "is_official": True,
        "domain": "dgft.gov.in",
    },
]

LOCAL_PERMISSION_AUTHORITIES = [
    "Trade License: Apply at your local Municipal Corporation / Municipality / Gram Panchayat (or via your state's e-Municipal / Single Window portal).",
    "Shops & Establishments Registration: Apply at your State Labour Department portal (or state single-window portal such as AP/Telangana/Maharashtra/Karnataka Labour portals).",
    "Pollution / Environmental Clearance (if manufacturing/food processing): Apply at your State Pollution Control Board (SPCB) via OCMMS or https://www.nsws.gov.in/.",
    "Fire Safety NOC (for restaurants, factories, warehouses, public premises): Apply at your State Fire & Emergency Services Department.",
    "Signage / Health / Building Occupancy Permissions: Local Municipal Corporation / Town Planning office.",
]


def get_relevant_official_links(user_message="", profile=None, intent_result=None):
    """Return verified official portal links relevant to the user's query and profile."""
    from urllib.parse import urlparse

    results = []
    seen_urls = set()

    def _add(item):
        url = (item.get("url") or "").strip()
        if not url or url in seen_urls:
            return
        seen_urls.add(url)
        results.append(item)

    try:
        from government_services.models import GovernmentService
        msg_lower = (user_message or "").lower()
        matched_slugs = [
            slug
            for slug, keywords in SERVICE_KEYWORD_MAP.items()
            if any(kw in msg_lower for kw in keywords)
        ]
        if not matched_slugs and profile is not None:
            matched_slugs = [r["slug"] for r in profile.get_recommended_services()[:3]]

        qs = GovernmentService.objects.filter(availability_status="available")
        if matched_slugs:
            qs = qs.filter(slug__in=matched_slugs)
        else:
            qs = qs[:4]

        for svc in qs:
            domain = urlparse(svc.official_portal_url or "").netloc.lower().lstrip("www.")
            _add({
                "title": f"{svc.name} — Official Portal",
                "url": svc.official_portal_url,
                "snippet": svc.short_description,
                "published_date": str(svc.last_verified_date) if svc.last_verified_date else "",
                "is_official": True,
                "domain": domain,
            })
    except Exception:
        pass

    msg_lower = (user_message or "").lower()
    keyword_map = {
        "udyamregistration.gov.in": ("udyam", "msme", "micro", "small", "medium", "register", "start"),
        "gst.gov.in": ("gst", "tax", "turnover", "ecommerce", "online", "register"),
        "foscos.fssai.gov.in": ("fssai", "food", "bakery", "restaurant", "cafe", "catering", "hotel"),
        "startupindia.gov.in": ("startup", "scheme", "subsidy", "dpiit", "funding"),
        "mca.gov.in": ("company", "pvt", "private limited", "llp", "incorporat", "partnership"),
        "shramsuvidha.gov.in": ("labour", "labor", "epfo", "esic", "employee", "shop", "establishment"),
        "dgft.gov.in": ("import", "export", "iec", "dgft"),
        "nsws.gov.in": ("permission", "approval", "noc", "license", "licence", "permit", "register", "start"),
    }

    for entry in OFFICIAL_PERMISSION_DIRECTORY:
        kws = keyword_map.get(entry["domain"], ())
        if any(kw in msg_lower for kw in kws):
            _add(entry)

    # Always include NSWS if user asked about permissions/registrations and we have room
    if len(results) < 5 and any(
        w in msg_lower for w in ("permission", "approval", "license", "licence", "register", "start", "noc")
    ):
        _add(OFFICIAL_PERMISSION_DIRECTORY[0])

    return results[:5]


def _build_user_progress_context(user):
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


def assemble_advisor_context(
    user,
    user_message="",
    intent_result=None,
    web_search_data=None,
):
    """Build complete grounded context for the AI Business Advisor."""
    try:
        profile = user.business_profile
    except Exception:
        profile = None

    if profile is None:
        lines = ["Business Profile: Not yet completed."]
    else:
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

    official_links = get_relevant_official_links(user_message, profile, intent_result)
    if official_links:
        lines.append("")
        lines.append("Verified Official Registration Portals:")
        for item in official_links:
            lines.append(f"- {item['title']}: {item['url']}")
        lines.append("Where to Obtain Business Permissions & Local Approvals:")
        for auth in LOCAL_PERMISSION_AUTHORITIES:
            lines.append(f"- {auth}")

    if intent_result:
        kb_lines = retrieve_business_knowledge(intent_result, profile, user_message)
        if kb_lines:
            lines.append("")
            lines.extend(kb_lines)

    progress_lines = _build_user_progress_context(user)
    if progress_lines:
        lines.append("")
        lines.extend(progress_lines)

    if web_search_data and web_search_data.get("results"):
        lines.append("")
        lines.append(
            "Real-Time Web Search Results (use for current facts/dates; "
            "do not treat snippets as definitive legal proof; never fabricate URLs or dates):"
        )
        for idx, item in enumerate(web_search_data["results"], start=1):
            tag = "[Official Gov Source]" if item.get("is_official") else "[Web Source]"
            date_str = f" | Date: {item['published_date']}" if item.get("published_date") else ""
            lines.append(
                f"{idx}. {tag} {item['title']}{date_str}\n"
                f"   URL: {item['url']}\n"
                f"   Snippet: {item['snippet']}"
            )
    elif web_search_data and web_search_data.get("error") in {"timeout", "provider_error", "no_relevant_results"}:
        lines.append("")
        lines.append(
            "Note: Real-time web search could not retrieve verified current results right now. "
            "Provide general guidance from verified knowledge and clearly tell the user to check "
            "the latest updates on the official .gov.in portal."
        )

    return "\n".join(lines)
