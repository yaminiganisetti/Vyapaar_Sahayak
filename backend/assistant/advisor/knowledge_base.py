"""
Structured, verified Indian MSME Business Knowledge Base.
Covers Startup & Structures, Expanded Registrations, Taxation/Compliance,
Government Schemes & Loans, Business Finance/Management, Marketing/Sales,
and Industry-Specific Playbooks.
"""

KNOWLEDGE_SECTIONS = {
    "startup_structure": {
        "title": "Startup Planning & Business Structures in India",
        "guidance": (
            "- Common Indian business structures:\n"
            "  1) Sole Proprietorship: Lowest cost and simplest setup for solo founders; unlimited personal liability.\n"
            "  2) Partnership Firm: 2+ partners via a Partnership Deed; shared liability; optional registration with Registrar of Firms.\n"
            "  3) LLP (Limited Liability Partnership): Separate legal entity with limited liability and moderate MCA compliance.\n"
            "  4) Private Limited Company: Best for raising equity investment/scaling; higher MCA & audit compliance.\n"
            "- Typical sequence: Validate demand & unit economics -> Choose structure & business name -> "
            "Open dedicated business bank account -> Complete applicable registrations (Udyam, Shops & Establishments/Trade License, FSSAI/GST if applicable) -> Set up invoicing & bookkeeping.\n"
            "- Official portal for MCA company/LLP filings: https://www.mca.gov.in/"
        ),
    },
    "gov_registration": {
        "title": "Expanded Indian Business Registrations & Licenses",
        "guidance": (
            "- Beyond Udyam (https://udyamregistration.gov.in/), GST (https://www.gst.gov.in/), "
            "FSSAI (https://foscos.fssai.gov.in/), and Shops & Establishments (state labour portal via https://www.india.gov.in/), "
            "other registrations depend on activity, location, and headcount:\n"
            "  * Trade License: Issued by local Municipal Corporation / Panchayat before operating commercial premises.\n"
            "  * Professional Tax: State-specific registration for employers/professionals in applicable states.\n"
            "  * Import Export Code (IEC): Issued by DGFT (https://www.dgft.gov.in/) for importing/exporting goods or services.\n"
            "  * Startup India (DPIIT Recognition): https://www.startupindia.gov.in/ for eligible innovative entities (Pvt Ltd/LLP/Registered Partnership).\n"
            "  * EPFO (https://www.epfindia.gov.in/) & ESIC (https://www.esic.gov.in/): Applicable when employee thresholds under labour laws are crossed.\n"
            "  * Pollution Control (SPCB Consent to Establish/Operate) & Factory License: Required for notified manufacturing/industrial units.\n"
            "- Always verify exact state/municipal fees, thresholds, and deadlines on the relevant .gov.in portal."
        ),
    },
    "schemes_finance": {
        "title": "Government Schemes & MSME Credit Assistance",
        "guidance": (
            "- Major MSME & Entrepreneurship Programs (verify latest guidelines; approval is never guaranteed):\n"
            "  * PMMY (MUDRA Loans): Micro-enterprise credit categories (Shishu, Kishore, Tarun) via participating banks/NBFCs — check https://www.udyamimitra.in/ or https://www.mudra.org.in/.\n"
            "  * PMEGP (Prime Minister's Employment Generation Programme): Credit-linked subsidy for new micro-enterprises in manufacturing/services — official portal https://www.kviconline.gov.in/pmegpeportal/.\n"
            "  * CGTMSE: Credit Guarantee Fund Trust for Micro and Small Enterprises (collateral-free guarantee support through member lending institutions) — https://www.cgtmse.in/.\n"
            "  * Startup India Seed / Tax benefits: For DPIIT-recognized startups — https://www.startupindia.gov.in/.\n"
            "- Having Udyam Registration, a clear project report/business plan, and clean bank/financial records improves readiness. Never pay unauthorized agents."
        ),
    },
    "tax_compliance": {
        "title": "Taxation, Invoicing & Compliance Basics",
        "guidance": (
            "- Key compliance habits for Indian MSMEs:\n"
            "  * Keep business and personal bank transactions separate from day one.\n"
            "  * Issue proper invoices (with GSTIN & HSN/SAC codes if GST-registered).\n"
            "  * Track sales, purchase bills, expenses, and cash/UPI receipts monthly.\n"
            "  * Income Tax (ITR) applies based on entity type and income; presumptive taxation schemes may apply for eligible small businesses — verify on https://www.incometax.gov.in/.\n"
            "  * If GST-registered, file periodic GSTR returns on time even for nil-sales months to avoid late fees.\n"
            "- For exact tax computation, TDS applicability, or audit thresholds, advise consulting a Chartered Accountant (CA)."
        ),
    },
    "finance_management": {
        "title": "Business Finance, Pricing & Operations Management",
        "guidance": (
            "- Practical MSME management fundamentals:\n"
            "  * Profit Calculation: Gross Profit = Revenue - Direct Cost of Goods; Net Profit = Gross Profit - Operating Expenses (rent, salaries, utilities, marketing).\n"
            "  * Cash Flow vs. Profit: A profitable business can still face cash crunch if customer credit cycles are long — track receivables and maintain a working capital buffer.\n"
            "  * Pricing: Cover direct costs + overhead allocation + target margin while benchmarking local competitors.\n"
            "  * Inventory: Track fast-moving vs. slow-moving SKUs, set reorder levels, and avoid over-blocking cash in dead stock.\n"
            "  * Expansion: Standardize quality/SOPs and confirm unit profitability before opening new branches or adding product lines."
        ),
    },
    "marketing_sales": {
        "title": "MSME Marketing, Sales & Customer Growth",
        "guidance": (
            "- Practical, low-cost growth levers for Indian small businesses:\n"
            "  * Local Discovery: Set up and verify a free Google Business Profile with accurate hours, photos, and customer reviews.\n"
            "  * WhatsApp Business: Use product catalogs, quick replies, and broadcast updates for repeat orders.\n"
            "  * Social Media & Reels: Share short behind-the-scenes, product quality, and customer testimonial clips in local language.\n"
            "  * E-commerce / ONDC / Marketplaces: Compare commission, packaging, and return costs before listing (note: marketplace selling often requires GST registration).\n"
            "  * Retention: Simple loyalty offers or referral discounts often cost far less than acquiring brand-new customers."
        ),
    },
}

INDUSTRY_PLAYBOOKS = {
    "food": (
        "Industry Focus (Food / Bakery / Restaurant / Catering): Prioritize hygiene & FSSAI compliance "
        "(https://foscos.fssai.gov.in/), local municipal trade/health license, accurate food-costing (target 28–35% raw material cost), "
        "shelf-life/packaging labels if selling packaged items, and waste control."
    ),
    "manufacturing": (
        "Industry Focus (Manufacturing / Small Unit): Check industrial zoning/local NOC, Udyam registration, "
        "State Pollution Control Board consent if applicable, machinery investment & power load planning, "
        "raw material vendor terms, and unit-costing before scaling."
    ),
    "retail": (
        "Industry Focus (Retail / Shop / Trading): Verify Shops & Establishments registration in your state, "
        "local Trade License, barcode/billing discipline, fast-moving stock rotation, and UPI/digital payment tracking."
    ),
    "services": (
        "Industry Focus (Services / Freelance / Consultancy): Focus on clear client proposals, milestone-based "
        "invoicing, contract/payment terms, Udyam registration for MSME benefits, and GST check if crossing ₹20L turnover or exporting services."
    ),
}


def retrieve_business_knowledge(intent_result, profile=None, user_message=""):
    """Retrieve relevant verified advisory knowledge blocks for the current query."""
    category = intent_result.get("category", "startup_structure")
    lines = []

    section = KNOWLEDGE_SECTIONS.get(category)
    if section:
        lines.append(f"Advisory Knowledge ({section['title']}):")
        lines.append(section["guidance"])

    # Also include registration context if startup/schemes question touches registrations
    if category in {"startup_structure", "schemes_finance"} and "gov_registration" != category:
        reg_section = KNOWLEDGE_SECTIONS["gov_registration"]
        lines.append(f"\nRelated Registrations ({reg_section['title']}):")
        lines.append(reg_section["guidance"])

    # Industry-specific tailoring
    btype = getattr(profile, "business_type", "") if profile else ""
    activity = (getattr(profile, "business_activity", "") or "").lower()
    msg_lower = (user_message or "").lower()

    if btype == "food" or any(w in activity or w in msg_lower for w in ("food", "bakery", "restaurant", "catering", "cafe")):
        lines.append(f"\n{INDUSTRY_PLAYBOOKS['food']}")
    elif btype == "manufacturing" or any(w in activity or w in msg_lower for w in ("manufactur", "factory", "paper bag", "unit")):
        lines.append(f"\n{INDUSTRY_PLAYBOOKS['manufacturing']}")
    elif btype in {"retail", "trading"} or any(w in activity or w in msg_lower for w in ("shop", "retail", "store", "kirana", "wholesale")):
        lines.append(f"\n{INDUSTRY_PLAYBOOKS['retail']}")
    elif btype == "services" or any(w in activity or w in msg_lower for w in ("service", "consult", "freelance", "agency")):
        lines.append(f"\n{INDUSTRY_PLAYBOOKS['services']}")

    return lines
