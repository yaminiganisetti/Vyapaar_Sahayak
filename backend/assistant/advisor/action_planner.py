"""Personalized Business Action Planner grounded in BusinessProfile and EligibilityEngine."""

from accounts.models import BusinessProfile
from eligibility.engine import evaluate_service_for_profile
from eligibility.models import EligibilityRule
from government_services.models import GovernmentService


def build_personalized_action_plan(user, business_goal=""):
    """
    Generate a structured, step-by-step action plan from the user's
    BusinessProfile, deterministic eligibility results, and verified services.
    """
    profile = BusinessProfile.objects.filter(user=user).first()
    goal_clean = " ".join((business_goal or "").strip().split())

    if profile:
        default_title = f"{profile.business_name} — Business Action Plan"
        if goal_clean:
            title = f"{goal_clean[:90]} ({profile.business_name})"
        else:
            title = default_title
    else:
        title = goal_clean[:120] if goal_clean else "MSME Business Action Plan"

    setup_considerations = [
        "Confirm your business structure (Sole Proprietorship, Partnership, LLP, or Private Limited) based on liability and funding needs.",
        "Open a dedicated business bank account and maintain separate records for sales, purchases, and expenses.",
    ]
    if profile and profile.business_type == "food":
        setup_considerations.append(
            "Verify food-grade kitchen/premises hygiene, water quality, and local municipal permissions before launch."
        )
    elif profile and profile.sector_classification == "manufacturing":
        setup_considerations.append(
            "Confirm industrial/commercial zoning, electricity load, machinery layout, and Pollution Control Board norms."
        )

    recommended_services = []
    missing_info = set()

    if profile:
        rules = list(
            EligibilityRule.objects.filter(
                is_active=True,
                service__availability_status="available",
            ).select_related("service")
        )
        for rule in rules:
            outcome = evaluate_service_for_profile(profile, rule.service, rule)
            for mf in outcome.get("missing_fields", []):
                missing_info.add(mf)
            if outcome["result_status"] in {
                "potentially_applicable",
                "official_verification_required",
                "more_information_required",
            }:
                recommended_services.append(
                    {
                        "slug": rule.service.slug,
                        "name": rule.service.name,
                        "eligibility_status": outcome["result_status"],
                        "classification": outcome.get("classification", ""),
                        "reason": outcome["reason"],
                        "official_portal_url": rule.service.official_portal_url,
                    }
                )
    else:
        for svc in GovernmentService.objects.filter(availability_status="available"):
            recommended_services.append(
                {
                    "slug": svc.slug,
                    "name": svc.name,
                    "eligibility_status": "more_information_required",
                    "classification": "",
                    "reason": svc.short_description,
                    "official_portal_url": svc.official_portal_url,
                }
            )
        missing_info.add("Complete your Business Profile")

    steps = []
    step_num = 1

    if missing_info:
        steps.append(
            {
                "step": step_num,
                "title": "Complete Missing Business & Eligibility Details",
                "description": "Provide: " + ", ".join(sorted(missing_info)) + ".",
                "category": "profile",
                "service_slug": "",
                "completed": False,
            }
        )
        step_num += 1

    steps.append(
        {
            "step": step_num,
            "title": "Finalize Business Structure & Bookkeeping Setup",
            "description": (
                "Choose Proprietorship, Partnership, LLP, or Pvt Ltd, set up invoicing, "
                "and separate business finances from personal accounts."
            ),
            "category": "setup",
            "service_slug": "",
            "completed": False,
        }
    )
    step_num += 1

    for svc in recommended_services:
        steps.append(
            {
                "step": step_num,
                "title": f"Prepare & Verify {svc['name']}",
                "description": (
                    f"Generate your document checklist, review eligibility, and complete filing "
                    f"directly on {svc['official_portal_url']}."
                ),
                "category": "registration",
                "service_slug": svc["slug"],
                "completed": False,
            }
        )
        step_num += 1

    steps.append(
        {
            "step": step_num,
            "title": "Set Up Customer Discovery, Pricing & Cash Flow Tracking",
            "description": (
                "Verify your unit profit margins, set up a Google Business Profile / WhatsApp "
                "Business catalog, and review monthly cash flow."
            ),
            "category": "growth",
            "service_slug": "",
            "completed": False,
        }
    )

    return {
        "title": title[:200],
        "business_goal": goal_clean[:300] or "Establish, register, and grow my business",
        "setup_considerations": setup_considerations,
        "recommended_services": recommended_services,
        "missing_eligibility_info": sorted(missing_info),
        "steps": steps,
    }
