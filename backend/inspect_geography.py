import csv
from collections import Counter

path = "data/geography/iran-1404.csv"

with open(path, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

types = {
    "0": "کشور",
    "1": "استان",
    "2": "شهرستان",
    "3": "بخش",
    "4": "دهستان",
    "5": "شهر",
    "6": "آبادی",
    "7": "منطقه شهری",
}

by_type = Counter(r["DivisionType"] for r in rows)
by_id = {r["Id"]: r for r in rows}

print("TOTAL:", len(rows))
print("\nCOUNTS:")
for key, name in types.items():
    print(f"{name}: {by_type[key]}")

expected_parent = {
    "1": "0", "2": "1", "3": "2",
    "4": "3", "5": "3", "6": "4", "7": "5",
}

errors = []
for r in rows:
    t = r["DivisionType"]
    if t == "0":
        continue
    parent = by_id.get(r["ParentCountryDivisionId"])
    if parent is None or parent["DivisionType"] != expected_parent.get(t):
        errors.append((r["Id"], r["Name"], t, r["ParentCountryDivisionId"]))

print("\nINVALID PARENT LINKS:", len(errors))
print(errors[:10])

print("\nMISSING CODES:")
for t, name in types.items():
    missing = sum(1 for r in rows if r["DivisionType"] == t and not r["Code"].strip())
    print(f"{name}: {missing}")

for t, name in [("5", "شهر"), ("6", "آبادی"), ("7", "منطقه شهری")]:
    codes = [r["Code"] for r in rows if r["DivisionType"] == t and r["Code"].strip()]
    duplicates = [c for c, n in Counter(codes).items() if n > 1]
    print(f"\nDUPLICATE CODES - {name}: {len(duplicates)}")
    print(duplicates[:10])

print("\nURBAN AREA SAMPLES:")
for r in [r for r in rows if r["DivisionType"] == "7"][:15]:
    parent = by_id.get(r["ParentCountryDivisionId"])
    print(r["Name"], "|", r["Code"], "| parent:", parent["Name"] if parent else None)

from collections import defaultdict

def find_county_id(row):
    current = row

    while current and current["DivisionType"] not in ("0", "2"):
        current = by_id.get(current["ParentCountryDivisionId"])

    return current["Id"] if current and current["DivisionType"] == "2" else None


names_by_county = defaultdict(list)

for r in rows:
    if r["DivisionType"] in ("5", "6"):
        county_id = find_county_id(r)
        names_by_county[(county_id, r["Name"])].append(r)

conflicts = {
    key: items
    for key, items in names_by_county.items()
    if len(items) > 1
}

print("\nDUPLICATE CITY/VILLAGE NAMES IN SAME COUNTY:", len(conflicts))

for (county_id, name), items in list(conflicts.items())[:30]:
    print(
        name,
        "| County:", by_id[county_id]["Name"] if county_id else None,
        "| Types:", [item["DivisionType"] for item in items],
        "| Codes:", [item["Code"] for item in items],
    )

print("\nUNRESOLVED COUNTY LINKS:")
print(sum(1 for r in rows if r["DivisionType"] in ("5", "6") and not find_county_id(r)))

from collections import Counter

mixed = 0
same_type = Counter()
extra_records = Counter()

for (county_id, name), items in conflicts.items():
    item_types = {item["DivisionType"] for item in items}

    if len(item_types) > 1:
        mixed += 1
    else:
        t = items[0]["DivisionType"]
        same_type[t] += 1

    for t in item_types:
        count = sum(1 for item in items if item["DivisionType"] == t)
        if count > 1:
            extra_records[t] += count - 1

print("\nDUPLICATE GROUP ANALYSIS")
print("Mixed city/village groups:", mixed)
print("Same-city groups:", same_type["5"])
print("Same-village groups:", same_type["6"])
print("Extra city records:", extra_records["5"])
print("Extra village records:", extra_records["6"])

from collections import Counter, defaultdict

geo_records = [
    r for r in rows
    if r["DivisionType"] in ("5", "6")
]

codes = defaultdict(list)
source_ids = Counter()

for r in geo_records:
    codes[r["Code"]].append(r)
    source_ids[r["Id"]] += 1

duplicate_codes = {
    code: items
    for code, items in codes.items()
    if len(items) > 1
}

duplicate_source_ids = {
    source_id: count
    for source_id, count in source_ids.items()
    if count > 1
}

print("\nCITY/VILLAGE CODE UNIQUENESS")
print("Duplicate codes across both types:", len(duplicate_codes))

for code, items in list(duplicate_codes.items())[:20]:
    print(
        code,
        [
            (item["Name"], item["DivisionType"], item["Id"])
            for item in items
        ]
    )

print("Duplicate source IDs:", len(duplicate_source_ids))
print(list(duplicate_source_ids.items())[:20])