"""Generates realistic synthetic insurance policy brochures (PDF via PyMuPDF + TXT).

All documents are clearly labelled as fictional demonstration data.
"""

from pathlib import Path
from typing import Dict, List

import fitz  # PyMuPDF

DISCLAIMER = "FICTIONAL DEMONSTRATION DATA — NOT A REAL INSURER POLICY OR INSURANCE DEKHO DOCUMENT"

PDF_SPECS: List[Dict[str, object]] = [
    {
        "filename": "shield_plus_health_policy.pdf",
        "title": "DemoCare Shield Plus Health Policy Brochure",
        "pages": [
            [
                ("DEMOCARE SHIELD PLUS — FAMILY FLOATER HEALTH INSURANCE", 16, True),
                (DISCLAIMER, 9, False),
                ("1. PRODUCT OVERVIEW", 12, True),
                (
                    "Shield Plus is a fictional family floater health insurance policy designed for "
                    "individuals and families seeking comprehensive inpatient hospitalization cover. "
                    "Available sum insured options: INR 5,00,000, INR 10,00,000, INR 15,00,000, and INR 25,00,000. "
                    "Entry age: 18 to 65 years for adults; dependent children from 91 days to 25 years.",
                    10,
                    False,
                ),
                ("2. KEY COVERAGE DETAILS", 12, True),
                (
                    "Room Rent Limit: No room rent limit (any standard single private AC room or deluxe room eligible "
                    "without proportionate deduction). Pre-hospitalization expenses are covered for 60 days prior to "
                    "admission, and post-hospitalization expenses for 90 days after discharge. Day-care procedures "
                    "requiring less than 24 hours of hospitalization are covered as listed in the synthetic schedule. "
                    "Restoration benefit restores 100% of the base sum insured once per policy year for unrelated illnesses. "
                    "Co-payment: 0% co-pay across all network hospitals for entry ages up to 60 years.",
                    10,
                    False,
                ),
                ("3. OPTIONAL RIDERS", 12, True),
                (
                    "Critical Illness Rider provides a lump-sum payout on first diagnosis of 12 listed illnesses after "
                    "a 90-day survival/waiting clause. Consumables Cover removes deductions for eligible non-medical "
                    "hospital consumables. Maternity Cover add-on is available after a 24 months waiting period.",
                    10,
                    False,
                ),
            ],
            [
                ("4. WAITING PERIODS", 12, True),
                (
                    "Initial Waiting Period: 30 days from policy inception for all illnesses except accidental injuries. "
                    "Pre-existing Diseases (PED) Waiting Period: 36 months of continuous coverage from the date of "
                    "inception before pre-existing conditions become payable. Specific Illness Waiting Period: 24 months "
                    "for cataract, hernia, joint replacement, sinus surgery, and kidney stones.",
                    10,
                    False,
                ),
                ("5. POLICY EXCLUSIONS", 12, True),
                (
                    "Shield Plus excludes: cosmetic or aesthetic surgery (unless medically required after an accident), "
                    "routine dental treatment, injuries from hazardous adventure sports, self-inflicted injuries, "
                    "war or nuclear perils, unproven experimental therapies, and outpatient consultations unless "
                    "an OPD rider is added. Alcohol or substance abuse related hospitalizations are strictly excluded.",
                    10,
                    False,
                ),
                ("6. CLAIMS PROCESS AND FREE-LOOK PERIOD", 12, True),
                (
                    "Cashless Claim: Present the synthetic e-card at any network hospital desk at least 48 hours prior "
                    "to planned admission or within 24 hours of emergency hospitalization. Pre-authorization decisions "
                    "in this demo schedule target 2 to 4 hours. Reimbursement Claim: Submit original hospital bills, "
                    "discharge summary, diagnostic reports, and claim form within 30 days of discharge. "
                    "Free-look period: 30 days from receipt of policy documents. Grace period for renewal: 30 days.",
                    10,
                    False,
                ),
            ],
        ],
    },
    {
        "filename": "care_essential_health_policy.pdf",
        "title": "DemoBharat Care Essential Health Policy",
        "pages": [
            [
                ("DEMOBHARAT CARE ESSENTIAL — AFFORDABLE HEALTH POLICY", 16, True),
                (DISCLAIMER, 9, False),
                ("1. PRODUCT OVERVIEW AND COVERAGE LIMITS", 12, True),
                (
                    "Care Essential is a fictional value-tier health policy for budget-conscious individuals and families. "
                    "Sum insured options: INR 3,00,000, INR 5,00,000, and INR 10,00,000. Entry age: 18 to 60 years. "
                    "Room Rent Limit: Capped at 1% of sum insured per day for standard rooms (2% for ICU). "
                    "Choosing a room above the cap triggers proportionate deduction on associated medical charges. "
                    "Pre-hospitalization is covered for 30 days and post-hospitalization for 60 days. "
                    "Co-payment: 10% mandatory co-pay applies to all claims.",
                    10,
                    False,
                ),
                ("2. WAITING PERIODS", 12, True),
                (
                    "Initial Waiting Period: 30 days (accidents covered from day one). "
                    "Pre-existing Diseases (PED) Waiting Period: 24 months under the Care Essential standard plan. "
                    "Note for relationship managers: Compare carefully against Shield Plus (36 months PED) because "
                    "different health plans in the synthetic catalog have different PED waiting periods. "
                    "Specific Disease Waiting Period: 24 months for cataract, ENT procedures, and hernia.",
                    10,
                    False,
                ),
                ("3. EXCLUSIONS AND CLAIMS", 12, True),
                (
                    "Exclusions include maternity expenses, cosmetic procedures, weight-loss surgery, non-prescribed "
                    "vitamins/supplements, and outpatient dental care. Claims can be submitted via cashless network "
                    "pre-authorization or reimbursement within 15 days of hospital discharge. "
                    "Grace period: 15 days. Free-look period: 15 days from policy receipt.",
                    10,
                    False,
                ),
            ]
        ],
    },
    {
        "filename": "pure_protect_term_policy.pdf",
        "title": "DemoLife Pure Protect Term Insurance Policy",
        "pages": [
            [
                ("DEMOLIFE PURE PROTECT — LEVEL TERM LIFE INSURANCE", 16, True),
                (DISCLAIMER, 9, False),
                ("1. COVERAGE AND DEATH BENEFIT", 12, True),
                (
                    "Pure Protect is a fictional pure-risk level term insurance plan providing financial protection "
                    "to the nominee upon the insured's death during the policy term. It carries no maturity or savings "
                    "payout. Sum assured options: INR 50,00,000, INR 1,00,00,000 (1 Crore), and INR 2,00,00,000 (2 Crore). "
                    "Entry age: 18 to 60 years; maximum coverage age: 75 years. Policy term: 10 to 40 years.",
                    10,
                    False,
                ),
                ("2. OPTIONAL RIDERS", 12, True),
                (
                    "Accidental Death Benefit Rider pays an additional lump sum if death results directly from an accident. "
                    "Critical Illness Rider offers accelerated payout upon diagnosis of covered conditions. "
                    "Waiver of Premium Rider waives future premiums upon permanent total disability.",
                    10,
                    False,
                ),
                ("3. SUICIDE CLAUSE AND EXCLUSIONS", 12, True),
                (
                    "Suicide Clause: If the life assured dies by suicide within 12 months from the date of commencement "
                    "of risk or revival of the policy, the nominee is eligible only for 80% of total premiums paid "
                    "(minus taxes and rider charges), and the full sum assured is not payable. "
                    "Non-disclosure or fraudulent misrepresentation of smoking status, income, or medical history "
                    "may result in claim repudiation subject to applicable statutory rules. "
                    "Grace Period: 30 days for annual/half-yearly mode; 15 days for monthly mode. Free-look period: 30 days.",
                    10,
                    False,
                ),
                ("4. TERM CLAIM DOCUMENTS REQUIRED", 12, True),
                (
                    "Nominee must submit: claimant statement form, original policy bond, official death certificate, "
                    "hospital/medical records for illness claims (or FIR and post-mortem report for accidental deaths), "
                    "nominee KYC documents, and cancelled cheque for bank payout.",
                    10,
                    False,
                ),
            ]
        ],
    },
    {
        "filename": "motor_comprehensive_policy.pdf",
        "title": "DemoAuto Comprehensive and Zero-Dep Motor Policy",
        "pages": [
            [
                ("DEMOAUTO COMPREHENSIVE & ZERO-DEPRECIATION MOTOR INSURANCE", 16, True),
                (DISCLAIMER, 9, False),
                ("1. OWN DAMAGE AND THIRD-PARTY LIABILITY", 12, True),
                (
                    "DemoAuto Comprehensive covers both Third-Party Liability (injuries/property damage caused to "
                    "third parties) and Own Damage (loss or damage to the insured car due to accident, fire, theft, "
                    "flood, cyclone, or riots). Insured Declared Value (IDV) represents the maximum payable sum in case "
                    "of total loss or theft, adjusted annually for vehicle depreciation.",
                    10,
                    False,
                ),
                ("2. ZERO DEPRECIATION ADD-ON AND NO CLAIM BONUS (NCB)", 12, True),
                (
                    "Zero Depreciation (Bumper-to-Bumper) Add-on removes standard depreciation deductions on replaced "
                    "plastic, rubber, glass, nylon, and metal parts during approved claims. Available for vehicles up to "
                    "5 years old under the synthetic Drive Comprehensive plan (and up to 7 years under Zero-Dep Elite). "
                    "Other add-ons: Engine Protection (hydrostatic lock), Return to Invoice, and 24x7 Roadside Assistance. "
                    "No Claim Bonus (NCB) rewards claim-free years with discounts on own-damage premium: 20% after 1 year, "
                    "25% after 2 years, 35% after 3 years, 45% after 4 years, and 50% after 5 consecutive claim-free years.",
                    10,
                    False,
                ),
                ("3. MOTOR EXCLUSIONS AND CLAIMS", 12, True),
                (
                    "Exclusions: driving under the influence of alcohol or drugs, driving without a valid driving licence, "
                    "mechanical/electrical breakdown, normal wear and tear, commercial use of a private car, and "
                    "consequential engine damage from starting a flooded engine without Engine Protection cover. "
                    "Cashless Claim: Take the vehicle to a network garage, inform the claims desk within 24 hours, "
                    "and await surveyor approval before repairs start.",
                    10,
                    False,
                ),
            ]
        ],
    },
]

TXT_GUIDE = f"""{DISCLAIMER}

TITLE: Synthetic Claims, Waiting Periods & Relationship Manager Escalation Guide

1. QUICK COMPARISON OF WAITING PERIODS (SYNTHETIC)
- Shield Plus Health: Initial 30 days | Specific illness 24 months | Pre-existing disease (PED) 36 months.
- Care Essential Health: Initial 30 days | Specific illness 24 months | Pre-existing disease (PED) 24 months.
- Pure Protect Term: Suicide exclusion applies for 12 months from commencement or revival.
- Motor Comprehensive: Immediate accidental coverage once active; 30-day waiting rules do not apply to motor accidents.

2. MANDATORY HUMAN ESCALATION RULES
- Any question where the knowledge base lacks supporting policy wording must be escalated to a licensed employee.
- Never promise 100% claim approval, guaranteed investment returns, or binding coverage offers.
- Never store passwords, OTPs, CVVs, payment card numbers, Aadhaar numbers, or PAN numbers in customer memory.
- Every follow-up email, WhatsApp message, or call script draft must remain in draft status until approved by a relationship manager.

3. REIMBURSEMENT VS CASHLESS SUMMARY
- Cashless: Pre-authorization filed at network hospital or garage; insurer settles approved bill directly minus co-pay, consumables, or deductibles.
- Reimbursement: Customer pays hospital/garage first and submits itemized bills, prescriptions, reports, and claim form within policy deadline (15 to 30 days depending on plan).
"""


def _write_pdf(path: Path, pages: List[List[tuple]]) -> None:
    doc = fitz.open()
    for page_blocks in pages:
        page = doc.new_page(width=595, height=842)
        y = 50.0
        for text, font_size, is_bold in page_blocks:
            rect = fitz.Rect(48, y, 547, 800)
            fontname = "hebo" if is_bold else "helv"
            rc = page.insert_textbox(rect, text, fontsize=font_size, fontname=fontname, lineheight=1.35)
            # Estimate consumed height cleanly
            approx_lines = max(1, len(text) // (95 if font_size <= 10 else 58) + text.count("\n") + 1)
            y += approx_lines * font_size * 1.45 + 10
            if rc < 0:
                break
    doc.save(str(path))
    doc.close()


def generate_all_sample_documents(output_dir: Path) -> List[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    created: List[Path] = []
    for spec in PDF_SPECS:
        target = output_dir / str(spec["filename"])
        _write_pdf(target, spec["pages"])  # type: ignore[arg-type]
        created.append(target)

    txt_path = output_dir / "claims_and_waiting_periods_guide.txt"
    txt_path.write_text(TXT_GUIDE, encoding="utf-8")
    created.append(txt_path)
    return created


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[2]
    out_dir = project_root / "data" / "sample_policies"
    files = generate_all_sample_documents(out_dir)
    print(f"Generated {len(files)} synthetic policy files in {out_dir}:")
    for f in files:
        print(f"  - {f.name} ({f.stat().st_size} bytes)")
