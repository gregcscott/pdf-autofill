"""Deterministic synthetic patients, in a clinic-neutral shape.

Each clinic definition (clinics.py) converts these into its own record shape. Values are already
form-ready (dates as MM/DD/YYYY, phones as "(512) 555-0147") because v1 does no transforms.
All phone numbers use the fictional 555-01XX range.
"""

import random
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from faker import Faker

from app.seed.codes import ALLERGIES, DIAGNOSES, MEDICATIONS, PAYERS, SPECIALTIES

# Hand-picked names that stress PDF filling: long, accented, non-Latin diacritics, punctuation.
EDGE_CASE_NAMES: list[tuple[str, str | None, str, str]] = [
    ("Maximiliana", "Josephine Anastasia", "Bartholomew-Featherstonehaugh", "Female"),
    ("José", "Ángel", "Núñez Peña", "Male"),
    ("Hương", "Thị", "Nguyễn", "Female"),
    ("Siobhán", None, "O'Brien-Smythe", "Female"),
    ("Zoë", None, "Ångström", "Female"),
]


@dataclass(frozen=True)
class Practice:
    name: str
    line1: str
    city: str
    state: str
    postal_code: str
    phone: str
    fax: str


@dataclass(frozen=True)
class Prescriber:
    given: str
    family: str
    npi: str
    specialty: str
    practice: Practice

    @property
    def full_name(self) -> str:
        return f"{self.given} {self.family}"


@dataclass(frozen=True)
class Coverage:
    payer_name: str
    plan_name: str
    member_id: str
    group_number: str | None
    rx_bin: str
    rx_pcn: str


@dataclass(frozen=True)
class Person:
    mrn: str
    given: str
    middle: str | None
    family: str
    sex: str
    birth_date: str
    line1: str
    line2: str | None
    city: str
    state: str
    postal_code: str
    phone: str
    email: str | None
    allergies: str
    current_medications: str
    prescriber: Prescriber
    coverages: list[Coverage] = field(default_factory=list)
    diagnoses: list[tuple[str, str]] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        return f"{self.given} {self.family}"


def npi_check_digit(first9: str) -> str:
    """Luhn check digit for an NPI, computed over the "80840" prefix plus the first nine digits."""
    digits = [int(d) for d in "80840" + first9]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:  # double every other digit, starting from the rightmost of the payload
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def is_valid_npi(npi: str) -> bool:
    return len(npi) == 10 and npi.isdigit() and npi_check_digit(npi[:9]) == npi[9]


def _npi(rng: random.Random) -> str:
    first9 = "1" + "".join(str(rng.randint(0, 9)) for _ in range(8))
    return first9 + npi_check_digit(first9)


def _phone(rng: random.Random, area: str) -> str:
    return f"({area}) 555-01{rng.randint(0, 99):02d}"


def _date(rng: random.Random, start: date, end: date) -> str:
    day = start + timedelta(days=rng.randint(0, (end - start).days))
    return day.strftime("%m/%d/%Y")


def _coverage(rng: random.Random, i: int, exclude: str | None = None) -> Coverage:
    choices = [p for p in PAYERS if p[0] != exclude]
    payer, plans, prefix, rx_bin, rx_pcn = rng.choice(choices)
    is_medicaid = "Medicaid" in payer
    member_id = prefix + "".join(str(rng.randint(0, 9)) for _ in range(11 - len(prefix)))
    group = None if (is_medicaid or i % 6 == 3) else f"{rng.randint(100000, 999999)}"
    return Coverage(payer, rng.choice(plans), member_id, group, rx_bin, rx_pcn)


def make_practice_and_prescribers(
    rng: random.Random, faker: Faker, name: str, specialties: list[str], count: int = 4
) -> tuple[Practice, list[Prescriber]]:
    practice = Practice(
        name=name,
        line1=faker.street_address(),
        city="Austin",
        state="TX",
        postal_code=f"787{rng.randint(1, 59):02d}",
        phone=_phone(rng, "512"),
        fax=_phone(rng, "512"),
    )
    prescribers = [
        Prescriber(
            given=faker.first_name(),
            family=faker.last_name(),
            npi=_npi(rng),
            specialty=specialties[n % len(specialties)],
            practice=practice,
        )
        for n in range(count)
    ]
    return practice, prescribers


def make_people(seed: int, count: int, practice_name: str, specialties: list[str] | None = None) -> list[Person]:
    """Generate `count` patients. The same seed always gives the same patients."""
    rng = random.Random(seed)
    faker = Faker("en_US")
    faker.seed_instance(seed)
    _, prescribers = make_practice_and_prescribers(rng, faker, practice_name, specialties or SPECIALTIES)

    people: list[Person] = []
    for i in range(count):
        if i < len(EDGE_CASE_NAMES):
            given, middle, family, sex = EDGE_CASE_NAMES[i]
        else:
            sex = rng.choice(["Female", "Male"])
            given = faker.first_name_female() if sex == "Female" else faker.first_name_male()
            middle = None if i % 3 == 0 else faker.first_name()
            family = faker.last_name()

        coverages = [_coverage(rng, i)]
        if i % 4 == 0:
            coverages.append(_coverage(rng, i, exclude=coverages[0].payer_name))

        diagnoses = rng.sample(DIAGNOSES, 2 if i % 2 == 0 else 1)
        allergies = (
            "No known drug allergies" if i % 3 == 1 else "; ".join(rng.sample(ALLERGIES, rng.randint(1, 2)))
        )
        ascii_name = unicodedata.normalize("NFKD", f"{given}.{family}").encode("ascii", "ignore").decode()
        email_name = "".join(c for c in ascii_name.lower() if c.isalnum() or c == ".")

        people.append(
            Person(
                mrn=f"{seed % 100:02d}{i + 1:06d}",
                given=given,
                middle=middle,
                family=family,
                sex=sex,
                birth_date=_date(rng, date(1938, 1, 1), date(2019, 12, 31)),
                line1=faker.street_address(),
                line2=f"Apt {rng.randint(1, 40)}{rng.choice('ABCD')}" if i % 4 == 1 else None,
                city=faker.city(),
                state="TX",
                postal_code=f"7{rng.randint(5000, 9999):04d}",
                phone=_phone(rng, rng.choice(["512", "737", "254"])),
                email=None if i % 5 == 2 else f"{email_name}@example.com",
                allergies=allergies,
                current_medications=", ".join(rng.sample(MEDICATIONS, rng.randint(1, 4))),
                prescriber=prescribers[i % len(prescribers)],
                coverages=coverages,
                diagnoses=diagnoses,
            )
        )
    return people
