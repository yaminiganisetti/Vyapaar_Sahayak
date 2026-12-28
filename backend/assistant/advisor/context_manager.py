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
