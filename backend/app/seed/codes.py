"""Small curated code lists for synthetic patients. Codes are real; patients are not."""

# (ICD-10-CM code, description)
DIAGNOSES: list[tuple[str, str]] = [
    ("E11.9", "Type 2 diabetes mellitus without complications"),
    ("E11.65", "Type 2 diabetes mellitus with hyperglycemia"),
    ("I10", "Essential (primary) hypertension"),
    ("E78.5", "Hyperlipidemia, unspecified"),
    ("J45.40", "Moderate persistent asthma, uncomplicated"),
    ("M05.79", "Rheumatoid arthritis with rheumatoid factor of multiple sites"),
    ("L40.0", "Psoriasis vulgaris"),
    ("K50.90", "Crohn's disease, unspecified, without complications"),
    ("G43.909", "Migraine, unspecified, not intractable, without status migrainosus"),
    ("F32.1", "Major depressive disorder, single episode, moderate"),
    ("E66.9", "Obesity, unspecified"),
    ("G35", "Multiple sclerosis"),
    ("M17.11", "Unilateral primary osteoarthritis, right knee"),
    ("L20.9", "Atopic dermatitis, unspecified"),
    ("B18.2", "Chronic viral hepatitis C"),
]

# Current medication list entries (name and strength).
MEDICATIONS: list[str] = [
    "Metformin 500 mg",
    "Lisinopril 10 mg",
    "Atorvastatin 20 mg",
    "Albuterol HFA 90 mcg",
    "Methotrexate 2.5 mg",
    "Levothyroxine 50 mcg",
    "Sertraline 50 mg",
    "Omeprazole 20 mg",
    "Amlodipine 5 mg",
    "Sumatriptan 50 mg",
    "Fluticasone 110 mcg",
    "Gabapentin 300 mg",
]

ALLERGIES: list[str] = ["Penicillin", "Sulfa drugs", "Latex", "Codeine", "Peanuts", "Shellfish", "Aspirin"]

# (payer name, plan names, member ID prefix, Rx BIN, Rx PCN)
PAYERS: list[tuple[str, list[str], str, str, str]] = [
    ("Aetna", ["Aetna Choice POS II", "Aetna Open Access Managed Choice"], "W", "610502", "MEDDAET"),
    ("Cigna", ["Cigna Open Access Plus", "Cigna LocalPlus"], "U", "017010", "02IGBP"),
    ("UnitedHealthcare", ["UHC Choice Plus", "UHC Navigate"], "9", "610279", "9999"),
    ("Humana", ["Humana Gold Plus HMO", "Humana Choice PPO"], "H", "610649", "03200000"),
    ("Blue Cross Blue Shield of Texas", ["BlueChoice PPO", "Blue Advantage HMO"], "XOJ", "004336", "ADV"),
    ("Texas Medicaid", ["STAR", "STAR Kids"], "5", "610084", "DRTXPROD"),
]

SPECIALTIES: list[str] = [
    "Family Medicine",
    "Internal Medicine",
    "Rheumatology",
    "Dermatology",
    "Gastroenterology",
    "Neurology",
    "Endocrinology",
]
