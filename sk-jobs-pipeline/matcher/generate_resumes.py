"""Generate synthetic resumes for the Saskatchewan job-matcher project.

Design notes:
- Resumes are built from persona banks per job family and level. They do NOT use
  any job postings, so the test set stays independent of the postings.
- All names, contact details, employers and schools are fictional. Contact
  details use reserved example domains and 555 numbers.
- Output: one .txt per resume plus metadata.csv holding the intended family and
  level. Metadata is for stratified sampling only; it must not be shown to raters.
"""
import csv
import os
import random
import sys

SEED = 613
PER_CELL = 4  # resumes per (family, level) cell -> 7 families x 3 levels x 4 = 84
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "data", "resumes")  # gitignored

FIRST = ["Amara", "Brandon", "Chloe", "Darren", "Elena", "Farid", "Grace", "Hamid",
         "Ingrid", "Jordan", "Kayla", "Liam", "Meera", "Nolan", "Olivia", "Priya",
         "Quinn", "Ravi", "Sofia", "Tyler", "Uma", "Victor", "Wren", "Xavier",
         "Yasmin", "Zachary", "Megan", "Dylan", "Aisha", "Kofi", "Leah", "Samuel"]
LAST = ["Anderson", "Bauer", "Chen", "Dubois", "Eze", "Fraser", "Gill", "Haddad",
        "Iqbal", "Johnson", "Kowalski", "Lindqvist", "Mahmoud", "Nguyen", "Okafor",
        "Patel", "Quintero", "Reid", "Singh", "Thompson", "Ulrich", "Vasquez",
        "Walker", "Young", "Zielinski", "Morrow", "Tremblay", "Berg", "Kaur", "Ortiz"]
CITIES = ["Saskatoon, SK", "Regina, SK", "Moose Jaw, SK", "Prince Albert, SK",
          "Swift Current, SK", "Yorkton, SK", "North Battleford, SK"]
SCHOOLS = {
    "health": ["Saskatchewan Polytechnic (Practical Nursing)", "University of Regina (BSc Kinesiology)",
               "University of Saskatchewan (BSc Nursing)", "Saskatchewan Polytechnic (Health Information Management)"],
    "gov_admin": ["University of Regina (BA Public Administration)", "Saskatchewan Polytechnic (Office Administration)",
                  "University of Saskatchewan (BComm)", "Saskatchewan Polytechnic (Business Administration)"],
    "it": ["Saskatchewan Polytechnic (Computer Systems Technology)", "University of Regina (BSc Computer Science)",
           "Saskatchewan Polytechnic (Network Engineering Technology)", "University of Saskatchewan (BSc Computer Science)"],
    "finance": ["University of Regina (BComm Accounting)", "Saskatchewan Polytechnic (Accounting Diploma)",
                "University of Saskatchewan (BComm Finance)", "Canadian Securities Course (CSC)"],
    "trades": ["Saskatchewan Polytechnic (Electrical Engineering Technology)", "SIAST Millwright Apprenticeship",
               "Saskatchewan Polytechnic (Heavy Equipment Technician)", "Red Seal Automotive Service Technician"],
    "social": ["Saskatchewan Polytechnic (Social Work Diploma)", "University of Regina (BA Sociology)",
               "Saskatchewan Polytechnic (Addictions Counselling)", "University of Regina (BSW)"],
    "other": ["University of Regina (BA English)", "Saskatchewan Polytechnic (Culinary Arts)",
              "University of Saskatchewan (BSc Environmental Science)", "Saskatchewan Polytechnic (Early Learning and Child Care)"],
}

# Persona banks. Each family has titles per level, a skill pool, and bullet templates.
BANKS = {
    "health": {
        "entry": ["Licensed Practical Nurse", "Health Care Aide", "Medical Office Assistant", "Dietary Aide"],
        "mid": ["Registered Nurse", "Occupational Therapist Assistant", "Pharmacy Technician", "Health Records Coordinator"],
        "senior": ["Nurse Manager", "Clinical Team Lead", "Health Services Manager", "Program Director, Continuing Care"],
        "skills": ["patient assessment", "medication administration", "charting in EHR", "infection control",
                   "wound care", "care planning", "WHMIS", "BLS/CPR", "IV therapy", "palliative care",
                   "patient education", "interdisciplinary teamwork"],
        "bullets": ["Delivered {n} patient care shifts per month across {u} units",
                    "Documented assessments and care plans in the electronic health record",
                    "Supported infection prevention audits, reducing reported incidents by {p}%",
                    "Trained {n} new staff on policies and care procedures",
                    "Coordinated discharge plans with physicians, therapists and families"],
    },
    "gov_admin": {
        "entry": ["Administrative Assistant", "Clerk Typist", "Customer Service Representative", "Receptionist"],
        "mid": ["Program Coordinator", "Policy Analyst", "Human Resources Advisor", "Procurement Officer"],
        "senior": ["Director of Operations", "Senior Policy Advisor", "Manager, Corporate Services", "Executive Director"],
        "skills": ["records management", "government correspondence", "budget tracking", "Microsoft 365",
                   "stakeholder engagement", "FOIP compliance", "policy writing", "procurement",
                   "minute-taking", "Freedom of Information requests", "project coordination", "SharePoint"],
        "bullets": ["Managed correspondence and files for a team of {n} staff",
                    "Prepared briefing notes for executive decision-makers",
                    "Tracked a budget of ${m}K and reported variances monthly",
                    "Coordinated consultations with {n} stakeholder groups",
                    "Updated departmental policies and procedures in line with legislation"],
    },
    "it": {
        "entry": ["Help Desk Technician", "IT Support Specialist", "Junior Systems Administrator", "Desktop Support Technician"],
        "mid": ["Network Administrator", "Systems Analyst", "Cloud Engineer", "Database Administrator"],
        "senior": ["IT Manager", "Senior Cloud Architect", "Principal Systems Engineer", "Director of Information Technology"],
        "skills": ["Windows Server", "Active Directory", "Linux", "Python", "SQL", "Azure", "VMware",
                   "Cisco networking", "PowerShell", "ITIL", "Docker", "Git"],
        "bullets": ["Resolved an average of {n} tickets per week with a {p}% first-contact rate",
                    "Administered {n} servers and {u} user accounts",
                    "Automated routine tasks with PowerShell, saving about {n} hours per month",
                    "Deployed and maintained cloud infrastructure across {u} environments",
                    "Led a migration of {n} applications to a new platform"],
    },
    "finance": {
        "entry": ["Accounts Payable Clerk", "Bookkeeper", "Payroll Clerk", "Teller"],
        "mid": ["Accountant", "Financial Analyst", "Accounts Receivable Supervisor", "Tax Preparer"],
        "senior": ["Finance Manager", "Controller", "Senior Financial Analyst", "Director of Finance"],
        "skills": ["QuickBooks", "Excel (pivot tables, VLOOKUP)", "reconciliation", "month-end close",
                   "financial reporting", "GAAP", "payroll", "budgeting and forecasting", "CanTax",
                   "variance analysis", "SAP", "audit support"],
        "bullets": ["Processed {n} invoices per month with a {p}% on-time payment rate",
                    "Completed monthly bank and general ledger reconciliations",
                    "Prepared financial statements for a portfolio of ${m}M",
                    "Built variance reports that supported budget decisions",
                    "Supervised {n} staff during month-end and year-end close"],
    },
    "trades": {
        "entry": ["Apprentice Electrician", "Labourer", "Maintenance Helper", "Automotive Service Apprentice"],
        "mid": ["Journeyperson Electrician", "Millwright", "Heavy Equipment Technician", "Maintenance Technician"],
        "senior": ["Maintenance Supervisor", "Lead Electrician", "Facilities Manager", "Shop Foreman"],
        "skills": ["preventive maintenance", "PLC troubleshooting", "CSA safety standards", "welding (MIG/TIG)",
                   "hydraulics", "blueprint reading", "lockout/tagout", "forklift certified", "SCBA",
                   "electrical troubleshooting", "fleet maintenance", "work orders in CMMS"],
        "bullets": ["Completed {n} preventive maintenance work orders per month",
                    "Troubleshot faults on {u} production lines with minimal downtime",
                    "Maintained safety records with zero lost-time incidents over {n} months",
                    "Trained {n} apprentices on tools and safe work practices",
                    "Repaired and inspected equipment to manufacturer and CSA specifications"],
    },
    "social": {
        "entry": ["Youth Worker", "Community Support Worker", "Family Support Worker", "Outreach Worker"],
        "mid": ["Case Worker", "Addictions Counsellor", "Settlement Counsellor", "Employment Facilitator"],
        "senior": ["Program Manager, Community Services", "Clinical Supervisor", "Director of Client Services", "Manager, Housing Support"],
        "skills": ["crisis intervention", "case management", "motivational interviewing", "trauma-informed practice",
                   "group facilitation", "Indigenous cultural safety", "documentation", "harm reduction",
                   "employment counselling", "de-escalation", "referral networks", "community outreach"],
        "bullets": ["Supported {n} clients per month through individual case plans",
                    "Facilitated {n} group sessions on life skills and recovery",
                    "Connected clients to housing, income and health services across {u} agencies",
                    "Completed crisis and de-escalation training and applied it on shift",
                    "Maintained accurate case notes meeting agency and privacy standards"],
    },
    "other": {
        "entry": ["Cook", "Retail Sales Associate", "Childcare Assistant", "Library Assistant"],
        "mid": ["Chef de Partie", "Environmental Technician", "Early Childhood Educator", "Communications Officer"],
        "senior": ["Executive Chef", "Manager, Environmental Programs", "Centre Director", "Communications Manager"],
        "skills": ["food safety (FoodSafe)", "menu planning", "inventory control", "lesson planning",
                   "water sampling", "GIS basics", "copywriting", "social media", "cash handling",
                   "customer service", "scheduling", "first aid"],
        "bullets": ["Prepared meals for up to {n} covers per service",
                    "Supervised a team of {n} staff across two shifts",
                    "Planned and delivered programs for {n} children or participants weekly",
                    "Collected and analysed samples at {u} monitoring sites",
                    "Wrote newsletters and social media content reaching {n} followers"],
    },
}

EMPLOYERS = {
    "health": ["Saskatoon Health Region", "Regina Qu'Appelle Health Region", "Long-term care home", "Community clinic"],
    "gov_admin": ["Government of Saskatchewan", "City of Regina", "Crown corporation", "Municipal government"],
    "it": ["Managed services provider", "Government of Saskatchewan", "Credit union IT department", "Software company"],
    "finance": ["Accounting firm", "Credit union", "Manufacturing company", "Municipal finance department"],
    "trades": ["Potash mine", "Manufacturing plant", "Municipal public works", "Agricultural equipment dealer"],
    "social": ["Community-based organization", "Family services agency", "Housing support agency", "Addictions treatment centre"],
    "other": ["Restaurant", "Retail store", "Childcare centre", "Public library"],
}

LEVEL_YEARS = {"entry": (0, 2), "mid": (3, 7), "senior": (9, 15)}


def pick_skills(rng, pool, k):
    return rng.sample(pool, k)


def make_resume(rng, family, level):
    bank = BANKS[family]
    name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    city = rng.choice(CITIES)
    title = rng.choice(bank[level])
    years_lo, years_hi = LEVEL_YEARS[level]
    years = rng.randint(years_lo, years_hi)
    skills = pick_skills(rng, bank["skills"], rng.randint(5, 8))
    school = rng.choice(SCHOOLS[family])
    grad_year = 2026 - years - rng.randint(1, 3)
    if years == 0:
        experience_text = "under one year"
        duration = "under 1 yr"
    else:
        experience_text = f"{years} year{'s' if years != 1 else ''}"
        duration = f"{years} yr{'s' if years != 1 else ''}"

    def fill(s):
        return s.format(n=rng.randint(4, 60), u=rng.randint(2, 9),
                        p=rng.randint(5, 35), m=rng.randint(1, 9))

    bullets = [fill(b) for b in rng.sample(bank["bullets"], 3)]
    lines = [
        name,
        f"{city}  |  555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}  |  "
        f"{name.split()[0].lower()}.{name.split()[1].lower()}@example.com",
        "",
        "SUMMARY",
        f"{title} with {experience_text} of experience. Skilled in {', '.join(skills[:3])}.",
        "",
        "EXPERIENCE",
        f"{title}, {rng.choice(EMPLOYERS[family])}  ({duration})",
    ]
    lines += [f"- {b}" for b in bullets]
    lines += ["", "EDUCATION", f"{school}, {grad_year}", "", "SKILLS", ", ".join(skills)]
    return "\n".join(lines) + "\n"


def main():
    rng = random.Random(SEED)
    os.makedirs(OUT_DIR, exist_ok=True)
    rows = []
    idx = 0
    for family in BANKS:
        for level in ("entry", "mid", "senior"):
            for _ in range(PER_CELL):
                idx += 1
                rid = f"R{idx:03d}"
                text = make_resume(rng, family, level)
                with open(os.path.join(OUT_DIR, f"{rid}.txt"), "w", encoding="utf-8") as fh:
                    fh.write(text)
                rows.append({"resume_id": rid, "family": family, "level": level})
    with open(os.path.join(OUT_DIR, "metadata.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["resume_id", "family", "level"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} resumes to {OUT_DIR}")


if __name__ == "__main__":
    main()
