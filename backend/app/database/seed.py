"""Idempotent database and RAG knowledge base seeding with synthetic demonstration data."""

import sys
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.config.logging_config import get_logger
from app.config.settings import Settings, get_settings
from app.models.entities import ApprovalRequest, Conversation, Customer, MemoryItem, Message, Product
from app.rag.vector_store import PolicyVectorStore, get_vector_store
from app.services.document_service import index_document_file

logger = get_logger(__name__)

# Ensure scripts module is importable
_BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

SYNTHETIC_PRODUCTS = [
    {
        "id": "health_shield_plus",
        "name": "DemoCare Shield Plus",
        "insurer_name": "DemoCare General Insurance (Fictional)",
        "category": "health",
        "summary": "Comprehensive family floater health plan with no room rent limit, 0% co-pay, and 36-month PED waiting period.",
        "sum_insured_options_inr": [500000, 1000000, 1500000, 2500000],
        "base_annual_premium_inr": 11500.0,
        "premium_formula_description": "Illustrative formula starting from INR 11,500/yr for 5L SI, age 30, single adult, tier-2 city.",
        "waiting_period_ped_months": 36,
        "waiting_period_initial_days": 30,
        "room_rent_limit": "No room rent limit (single private AC / deluxe eligible)",
        "copay_percent": 0.0,
        "entry_age_min": 18,
        "entry_age_max": 65,
        "key_benefits": [
            "60 days pre- and 90 days post-hospitalization cover",
            "100% restoration benefit once per policy year",
            "Day-care procedures covered",
            "Cashless network pre-authorization",
        ],
        "key_exclusions": [
            "Cosmetic or aesthetic surgery",
            "Routine dental treatment",
            "Alcohol/substance abuse hospitalization",
            "Hazardous adventure sports injuries",
        ],
        "claim_process_summary": "Cashless at network hospitals (48h planned / 24h emergency); reimbursement within 30 days.",
        "riders_available": ["Critical Illness Rider", "Consumables Cover", "Maternity Cover (24m wait)"],
        "missing_fields": [],
        "source_document": "shield_plus_health_policy.pdf",
    },
    {
        "id": "health_care_essential",
        "name": "DemoBharat Care Essential",
        "insurer_name": "DemoBharat Health Assurance (Fictional)",
        "category": "health",
        "summary": "Budget-friendly health policy with 24-month PED waiting period, 1% room rent cap, and 10% mandatory co-pay.",
        "sum_insured_options_inr": [300000, 500000, 1000000],
        "base_annual_premium_inr": 7200.0,
        "premium_formula_description": "Illustrative formula starting from INR 7,200/yr for 5L SI, age 30, single adult, tier-2 city.",
        "waiting_period_ped_months": 24,
        "waiting_period_initial_days": 30,
        "room_rent_limit": "1% of sum insured/day (2% ICU)",
        "copay_percent": 10.0,
        "entry_age_min": 18,
        "entry_age_max": 60,
        "key_benefits": [
            "Shorter 24-month PED waiting period",
            "30 days pre- and 60 days post-hospitalization",
            "Lower starting premium",
        ],
        "key_exclusions": [
            "Maternity expenses",
            "Cosmetic procedures",
            "Proportionate deductions above room rent cap",
            "Weight-loss surgery",
        ],
        "claim_process_summary": "Cashless network or reimbursement within 15 days of discharge.",
        "riders_available": ["Hospital Cash Rider"],
        "missing_fields": [],
        "source_document": "care_essential_health_policy.pdf",
    },
    {
        "id": "health_family_prime",
        "name": "DemoShield Family Prime",
        "insurer_name": "DemoShield Mutual (Fictional)",
        "category": "health",
        "summary": "Extended family health plan record intentionally containing missing catalog fields to demonstrate non-fabrication.",
        "sum_insured_options_inr": [1000000, 2000000],
        "base_annual_premium_inr": None,  # Intentionally missing
        "premium_formula_description": None,
        "waiting_period_ped_months": 36,
        "waiting_period_initial_days": 30,
        "room_rent_limit": "Single private AC room",
        "copay_percent": None,  # Intentionally missing
        "entry_age_min": 18,
        "entry_age_max": 65,
        "key_benefits": ["Annual preventive health check-up", "Cashless hospitalization"],
        "key_exclusions": ["Cosmetic surgery", "Unproven experimental treatments"],
        "claim_process_summary": "Contact insurer desk; full claim SLA not yet imported.",
        "riders_available": [],
        "missing_fields": ["base_annual_premium_inr", "copay_percent", "riders_available"],
        "source_document": "claims_and_waiting_periods_guide.txt",
    },
    {
        "id": "term_pure_protect",
        "name": "DemoLife Pure Protect",
        "insurer_name": "DemoLife Assurance (Fictional)",
        "category": "term",
        "summary": "Pure-risk level term plan with lump-sum death benefit, optional riders, and 12-month suicide clause.",
        "sum_insured_options_inr": [5000000, 10000000, 20000000],
        "base_annual_premium_inr": 9800.0,
        "premium_formula_description": "Illustrative formula starting from INR 9,800/yr for 1 Cr sum assured, age 28, non-smoker.",
        "waiting_period_ped_months": None,
        "waiting_period_initial_days": None,
        "room_rent_limit": None,
        "copay_percent": None,
        "entry_age_min": 18,
        "entry_age_max": 60,
        "key_benefits": [
            "High life cover up to INR 2 Crore",
            "Flexible policy term 10–40 years",
            "No maturity component (lower cost)",
        ],
        "key_exclusions": [
            "Suicide within 12 months (80% premiums paid only)",
            "Non-disclosure or fraudulent misrepresentation",
        ],
        "claim_process_summary": "Claimant form, policy bond, death certificate, KYC, and cancelled cheque.",
        "riders_available": ["Accidental Death Benefit", "Critical Illness Rider", "Waiver of Premium"],
        "missing_fields": [],
        "source_document": "pure_protect_term_policy.pdf",
    },
    {
        "id": "term_income_guard",
        "name": "DemoRaksha Income Guard",
        "insurer_name": "DemoRaksha Life (Fictional)",
        "category": "term",
        "summary": "Term plan offering staggered monthly income payout option for dependents; co-pay/room rent N/A.",
        "sum_insured_options_inr": [5000000, 10000000, 15000000],
        "base_annual_premium_inr": 11200.0,
        "premium_formula_description": "Illustrative formula starting from INR 11,200/yr for 1 Cr cover, age 28, non-smoker.",
        "waiting_period_ped_months": None,
        "waiting_period_initial_days": None,
        "room_rent_limit": None,
        "copay_percent": None,
        "entry_age_min": 21,
        "entry_age_max": 55,
        "key_benefits": [
            "Lump-sum or monthly income payout choice",
            "Terminal illness accelerated benefit (subject to policy terms)",
        ],
        "key_exclusions": [
            "Suicide within 12 months",
            "Material non-disclosure",
        ],
        "claim_process_summary": "Dedicated claim desk verification; exact SLA pending underwriting document import.",
        "riders_available": ["Accidental Disability Rider"],
        "missing_fields": ["detailed_brochure_not_yet_uploaded"],
        "source_document": "pure_protect_term_policy.pdf",
    },
    {
        "id": "motor_drive_comprehensive",
        "name": "DemoAuto Drive Comprehensive",
        "insurer_name": "DemoAuto General (Fictional)",
        "category": "motor",
        "summary": "Comprehensive private car policy covering Third-Party Liability and Own Damage with optional Zero-Dep add-on.",
        "sum_insured_options_inr": [400000, 700000, 1200000, 2000000],
        "base_annual_premium_inr": 12400.0,
        "premium_formula_description": "Illustrative IDV-based formula: 1.8% OD base adjusted by vehicle age & tier + INR 3,416 demo TP.",
        "waiting_period_ped_months": None,
        "waiting_period_initial_days": 0,
        "room_rent_limit": None,
        "copay_percent": None,
        "entry_age_min": 18,
        "entry_age_max": 80,
        "key_benefits": [
            "Third-Party + Own Damage coverage",
            "NCB discounts up to 50% after 5 claim-free years",
            "Optional Zero-Dep for vehicles up to 5 years",
        ],
        "key_exclusions": [
            "Driving under alcohol/drugs influence",
            "Invalid or expired driving licence",
            "Normal wear and tear / mechanical breakdown",
        ],
        "claim_process_summary": "Report within 24 hours; cashless repair at network garages post surveyor approval.",
        "riders_available": ["Zero Depreciation (<=5 yrs)", "Engine Protection", "24x7 Roadside Assistance"],
        "missing_fields": [],
        "source_document": "motor_comprehensive_policy.pdf",
    },
    {
        "id": "motor_zero_dep_elite",
        "name": "DemoAuto Zero-Dep Elite",
        "insurer_name": "DemoAuto General (Fictional)",
        "category": "motor",
        "summary": "Enhanced comprehensive motor plan bundling zero depreciation for cars up to 7 years and engine protection.",
        "sum_insured_options_inr": [600000, 1000000, 1500000, 2500000],
        "base_annual_premium_inr": 15900.0,
        "premium_formula_description": "Illustrative IDV-based formula plus bundled add-on tier starting at INR 15,900/yr.",
        "waiting_period_ped_months": None,
        "waiting_period_initial_days": 0,
        "room_rent_limit": None,
        "copay_percent": None,
        "entry_age_min": 18,
        "entry_age_max": 80,
        "key_benefits": [
            "Zero depreciation included up to 7 years vehicle age",
            "Engine Protection (hydrostatic lock) included",
            "Return to Invoice optional rider",
        ],
        "key_exclusions": [
            "Drunk driving / invalid licence",
            "Commercial usage of private vehicle",
            "Consequential wear and tear",
        ],
        "claim_process_summary": "Cashless garage network with 24-hour intimation window.",
        "riders_available": ["Return to Invoice", "Consumables Protect", "Key Replacement"],
        "missing_fields": [],
        "source_document": "motor_comprehensive_policy.pdf",
    },
]

SYNTHETIC_CUSTOMERS = [
    {
        "id": "cust_ananya_sharma",
        "full_name": "Ananya Sharma (Demo)",
        "email": "ananya.demo@example.invalid",
        "phone": "+91-90000-00101",
        "age": 32,
        "city": "Bengaluru",
        "preferred_category": "health",
        "annual_budget_inr": 25000.0,
        "desired_coverage_inr": 1000000.0,
        "existing_policies": ["Employer/corporate group policy (INR 3L)"],
        "family_size": 3,
        "notes": "Synthetic demo persona looking for independent family floater cover with no room rent cap.",
        "memory": [
            ("preferred_features", "No room rent cap, Cashless hospitals", "preference"),
            ("communication_channel", "Email preferred for policy comparisons", "preference"),
        ],
    },
    {
        "id": "cust_rohan_verma",
        "full_name": "Rohan Verma (Demo)",
        "email": "rohan.demo@example.invalid",
        "phone": "+91-90000-00102",
        "age": 29,
        "city": "Delhi",
        "preferred_category": "term",
        "annual_budget_inr": 18000.0,
        "desired_coverage_inr": 10000000.0,
        "existing_policies": [],
        "family_size": 2,
        "notes": "Synthetic demo persona evaluating INR 1 Crore level term protection.",
        "memory": [
            ("smoker_status", "Non-smoker", "underwriting_note"),
            ("preferred_rider", "Accidental Death Benefit", "preference"),
        ],
    },
    {
        "id": "cust_meera_nair",
        "full_name": "Meera Nair (Demo)",
        "email": "meera.demo@example.invalid",
        "phone": "+91-90000-00103",
        "age": 38,
        "city": "Mumbai",
        "preferred_category": "motor",
        "annual_budget_inr": 20000.0,
        "desired_coverage_inr": 850000.0,
        "existing_policies": ["Comprehensive motor renewal due next month"],
        "family_size": 1,
        "notes": "Synthetic demo persona with a 3-year-old hatchback interested in Zero-Dep cover.",
        "memory": [
            ("vehicle_profile", "3-year-old private hatchback, no claims in last 2 years (25% NCB)", "asset"),
        ],
    },
    {
        "id": "cust_vikram_patel",
        "full_name": "Vikram Patel (Demo)",
        "email": "vikram.demo@example.invalid",
        "phone": "+91-90000-00104",
        "age": None,
        "city": "Pune",
        "preferred_category": "health",
        "annual_budget_inr": None,
        "desired_coverage_inr": None,
        "existing_policies": [],
        "family_size": None,
        "notes": "Incomplete synthetic lead used to demonstrate missing-information handling.",
        "memory": [],
    },
]


def seed_database_and_rag(
    db: Session,
    settings: Optional[Settings] = None,
    vector_store: Optional[PolicyVectorStore] = None,
) -> dict:
    """Seed synthetic products, customers, sample conversation, approval item, and policy PDFs."""
    cfg = settings or get_settings()
    store = vector_store or get_vector_store()
    summary = {"products_added": 0, "customers_added": 0, "documents_indexed": 0}

    # 1. Seed products
    for prod_data in SYNTHETIC_PRODUCTS:
        if not db.query(Product).filter(Product.id == prod_data["id"]).first():
            db.add(Product(**prod_data, is_synthetic=True))
            summary["products_added"] += 1
    db.commit()

    # 2. Seed customers & memory
    for cdata in SYNTHETIC_CUSTOMERS:
        if not db.query(Customer).filter(Customer.id == cdata["id"]).first():
            mem_list = cdata["memory"]
            fields = {k: v for k, v in cdata.items() if k != "memory"}
            cust = Customer(**fields, consent_to_store_memory=True, is_synthetic=True)
            db.add(cust)
            db.flush()
            for mkey, mval, mcat in mem_list:
                db.add(
                    MemoryItem(
                        customer_id=cust.id,
                        memory_key=mkey,
                        memory_value=mval,
                        category=mcat,
                        source="synthetic_seed",
                        customer_approved=True,
                    )
                )
            summary["customers_added"] += 1
    db.commit()

    # 3. Seed one starter conversation + pending approval item for immediate RM exploration
    if db.query(Conversation).count() == 0:
        convo = Conversation(
            id="conv_seed_ananya",
            customer_id="cust_ananya_sharma",
            title="Health Floater Shortlist — Ananya (Demo)",
            channel_mode="rm_copilot",
            extracted_context={
                "category": "health",
                "age": 32,
                "family_size": 3,
                "desired_coverage_inr": 1000000.0,
                "city": "Bengaluru",
            },
        )
        db.add(convo)
        db.flush()
        db.add(
            Message(
                conversation_id=convo.id,
                role="user",
                content="Can you confirm the pre-existing disease waiting period for DemoCare Shield Plus?",
                mode="demonstration",
            )
        )
        db.add(
            Message(
                conversation_id=convo.id,
                role="assistant",
                content=(
                    "According to `shield_plus_health_policy.pdf` (p.2, Waiting Periods), DemoCare Shield Plus "
                    "applies a **36 months** Pre-existing Diseases (PED) waiting period and a **30 days** initial "
                    "waiting period (accidents excluded)."
                ),
                citations=[
                    {
                        "document_name": "shield_plus_health_policy.pdf",
                        "title": "DemoCare Shield Plus Health Policy Brochure",
                        "page": 2,
                        "section": "4. WAITING PERIODS",
                        "score": 0.89,
                        "passage": "Pre-existing Diseases (PED) Waiting Period: 36 months of continuous coverage from the date of inception.",
                    }
                ],
                mode="demonstration",
                requires_human_approval=False,
            )
        )
        db.commit()

    if db.query(ApprovalRequest).count() == 0:
        db.add(
            ApprovalRequest(
                id="appr_seed_welcome",
                request_type="product_recommendation",
                priority="medium",
                status="pending",
                title="Seeded Demo Review: Family Floater Recommendation for Ananya",
                customer_id="cust_ananya_sharma",
                conversation_id="conv_seed_ananya",
                draft_content=(
                    "Hello Ananya,\n\nThank you for discussing health coverage for your family of 3. "
                    "We shortlisted DemoCare Shield Plus (no room rent cap, 36-month PED wait, 0% co-pay) "
                    "and DemoBharat Care Essential (1% room rent cap, 24-month PED wait, 10% co-pay) for your review. "
                    "Please confirm if you'd like to schedule a call to verify official insurer quotes.\n\n"
                    "Warm regards,\nRelationship Manager (Draft — Pending Approval)"
                ),
                agent_reasoning_summary=(
                    "Synthetic starter queue item demonstrating the Human Review Centre. "
                    "Requires RM approval before any communication is shared with the customer."
                ),
                supporting_evidence=[
                    {
                        "document_name": "shield_plus_health_policy.pdf",
                        "page": 1,
                        "section": "2. KEY COVERAGE DETAILS",
                        "passage": "Room Rent Limit: No room rent limit. Co-payment: 0% co-pay.",
                    }
                ],
                guardrail_flags=["sales_draft_requires_approval"],
            )
        )
        db.commit()

    # 4. Generate and index synthetic policy documents
    sample_dir = Path(cfg.sample_policies_dir)
    if not any(sample_dir.glob("*.pdf")):
        try:
            from scripts.generate_sample_pdfs import generate_all_sample_documents

            generate_all_sample_documents(sample_dir)
        except Exception as exc:
            logger.warning(f"Could not auto-generate sample PDFs: {exc}")

    doc_categories = {
        "shield_plus_health_policy.pdf": "health",
        "care_essential_health_policy.pdf": "health",
        "pure_protect_term_policy.pdf": "term",
        "motor_comprehensive_policy.pdf": "motor",
        "claims_and_waiting_periods_guide.txt": "general",
    }
    for file_path in sorted(sample_dir.glob("*")):
        if file_path.suffix.lower() not in {".pdf", ".txt"}:
            continue
        category = doc_categories.get(file_path.name, "general")
        try:
            index_document_file(
                db=db,
                file_path=file_path,
                category=category,
                is_synthetic=True,
                vector_store=store,
                settings=cfg,
            )
            summary["documents_indexed"] += 1
        except Exception as exc:
            logger.warning(f"Failed to index sample document {file_path.name}: {exc}")

    logger.info("Seed completed", extra={"extra_fields": summary})
    return summary
