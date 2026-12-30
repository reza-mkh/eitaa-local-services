import csv
from collections import Counter, defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.locations.models import Country, Province, County, City


EXPECTED_COUNTS = {
    0: 1,
    1: 31,
    2: 484,
    3: 1193,
    4: 2777,
    5: 1481,
    6: 99317,
    7: 191,
}

TYPE_NAMES = {
    0: "کشور",
    1: "استان",
    2: "شهرستان",
    3: "بخش",
    4: "دهستان",
    5: "شهر",
    6: "آبادی",
    7: "منطقه شهری",
}


class Command(BaseCommand):
    help = "Import Iran geographical divisions from the official CSV file."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            type=str,
            default=str(
                Path(settings.BASE_DIR)
                / "data"
                / "geography"
                / "iran-1404.csv"
            ),
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate import without changing the database.",
        )

    def handle(self, *args, **options):
        file_path = Path(options["file"])
        dry_run = options["dry_run"]

        if not file_path.is_file():
            raise CommandError(f"CSV file not found: {file_path}")

        self.stdout.write("Reading CSV file...")

        rows = self._read_csv(file_path)
        self._validate_csv(rows)

        self.stdout.write(
            self.style.SUCCESS("CSV validation completed.")
        )

        with transaction.atomic():
            country = self._get_iran()

            provinces = self._build_provinces(rows, country)

            if not dry_run:
                self._sync(
                    Province,
                    provinces,
                    [
                        "country",
                        "name",
                        "code",
                        "is_active",
                        "display_order",
                    ],
                )

            province_map = {
                obj.source_id: obj
                for obj in (
                    provinces
                    if dry_run
                    else Province.objects.filter(
                        source_id__in=[
                            item.source_id for item in provinces
                        ]
                    )
                )
            }

            counties = self._build_counties(rows, province_map)

            if not dry_run:
                self._sync(
                    County,
                    counties,
                    [
                        "province",
                        "name",
                        "code",
                        "is_active",
                        "display_order",
                    ],
                )

            county_map = {
                obj.source_id: obj
                for obj in (
                    counties
                    if dry_run
                    else County.objects.filter(
                        source_id__in=[
                            item.source_id for item in counties
                        ]
                    )
                )
            }

            cities = self._build_cities(rows, county_map)

            if dry_run:
                self.stdout.write(
                    self.style.SUCCESS(
                        "Dry run completed. No database changes were made."
                    )
                )
                self.stdout.write(
                    f"  Provinces validated: {len(provinces)}"
                )
                self.stdout.write(
                    f"  Counties validated: {len(counties)}"
                )
                self.stdout.write(
                    f"  Cities and villages validated: {len(cities)}"
                )
            else:
                self._sync(
                    City,
                    cities,
                    [
                        "county",
                        "name",
                        "display_name",
                        "code",
                        "type",
                        "is_active",
                        "display_order",
                    ],
                )

                self.stdout.write(
                    self.style.SUCCESS(
                        "Geographical import completed successfully."
                    )
                )

        if not dry_run:
            self._print_summary()

    def _read_csv(self, file_path):
        try:
            with file_path.open(
                "r",
                encoding="utf-8-sig",
                newline="",
            ) as file:
                reader = csv.DictReader(file)

                required_headers = {
                    "Id",
                    "ParentCountryDivisionId",
                    "Name",
                    "Code",
                    "DivisionType",
                }

                if not required_headers.issubset(reader.fieldnames or []):
                    raise CommandError(
                        "CSV file does not contain the required columns."
                    )

                rows = []

                for line_number, row in enumerate(reader, start=2):
                    try:
                        source_id = int(row["Id"])
                        parent_value = row["ParentCountryDivisionId"].strip()
                        parent_id = (
                            int(parent_value) if parent_value else None
                        )
                        division_type = int(row["DivisionType"])
                    except (ValueError, TypeError):
                        raise CommandError(
                            f"Invalid numeric value at CSV line {line_number}."
                        )

                    name = row["Name"].strip()
                    code = row["Code"].strip()

                    if not name or not code:
                        raise CommandError(
                            f"Missing name or code at CSV line {line_number}."
                        )

                    rows.append({
                        "id": source_id,
                        "parent_id": parent_id,
                        "name": name,
                        "code": code,
                        "type": division_type,
                        "order": len(rows),
                    })

                return rows

        except UnicodeDecodeError as exc:
            raise CommandError(f"CSV encoding error: {exc}") from exc

    def _validate_csv(self, rows):
        if not rows:
            raise CommandError("CSV file is empty.")

        ids = [row["id"] for row in rows]
        if len(ids) != len(set(ids)):
            raise CommandError("Duplicate source IDs found.")

        row_map = {row["id"]: row for row in rows}

        counts = Counter(row["type"] for row in rows)

        for division_type, expected in EXPECTED_COUNTS.items():
            actual = counts.get(division_type, 0)

            if actual != expected:
                raise CommandError(
                    f"Unexpected count for {TYPE_NAMES[division_type]}: "
                    f"expected {expected}, found {actual}."
                )

        invalid_types = set(counts) - set(EXPECTED_COUNTS)
        if invalid_types:
            raise CommandError(
                f"Unknown division types found: {sorted(invalid_types)}"
            )

        for row in rows:
            parent_id = row["parent_id"]

            if row["type"] == 0:
                if parent_id is not None:
                    raise CommandError("Country must not have a parent.")
                continue

            if parent_id not in row_map:
                raise CommandError(
                    f"Missing parent for source ID {row['id']}."
                )

        country_rows = [
            row for row in rows if row["type"] == 0
        ]

        if (
            len(country_rows) != 1
            or country_rows[0]["name"] != "ایران"
        ):
            raise CommandError(
                "CSV must contain exactly one country named ایران."
            )

        self.stdout.write("Source record counts:")

        for division_type in sorted(EXPECTED_COUNTS):
            self.stdout.write(
                f"  {TYPE_NAMES[division_type]}: "
                f"{counts.get(division_type, 0)}"
            )

    def _get_iran(self):
        matches = list(
            Country.objects.filter(code__iexact="ir")
            | Country.objects.filter(name="ایران")
        )

        matches = list({obj.id: obj for obj in matches}.values())

        if len(matches) != 1:
            raise CommandError(
                "Expected exactly one existing Iran country record. "
                "No country record was created."
            )

        country = matches[0]

        if not country.is_active:
            raise CommandError("Iran country record is inactive.")

        return country

    def _build_provinces(self, rows, country):
        return [
            Province(
                source_id=row["id"],
                country=country,
                name=row["name"],
                code=row["code"],
                is_active=True,
                display_order=row["order"],
            )
            for row in rows
            if row["type"] == 1
        ]

    def _build_counties(self, rows, province_map):
        province_rows = {
            row["id"]: row
            for row in rows
            if row["type"] == 1
        }

        result = []

        for row in rows:
            if row["type"] != 2:
                continue

            parent = province_map.get(row["parent_id"])

            if parent is None:
                raise CommandError(
                    f"Province not found for county {row['name']}."
                )

            result.append(
                County(
                    source_id=row["id"],
                    province=parent,
                    name=row["name"],
                    code=row["code"],
                    is_active=True,
                    display_order=row["order"],
                )
            )

        return result


    def _build_cities(self, rows, county_map):
        row_map = {row["id"]: row for row in rows}
        locations = []

        for row in rows:
            if row["type"] not in (5, 6):
                continue

            parent_id = row["parent_id"]
            visited = set()
            county_id = None
            section_name = None
            rural_district_name = None

            while parent_id is not None:
                if parent_id in visited:
                    raise CommandError(
                        f"Parent cycle detected for source ID {row['id']}."
                    )

                visited.add(parent_id)
                parent = row_map.get(parent_id)

                if parent is None:
                    break

                if parent["type"] == 4 and rural_district_name is None:
                    rural_district_name = parent["name"]

                elif parent["type"] == 3 and section_name is None:
                    section_name = parent["name"]

                elif parent["type"] == 2:
                    county_id = parent["id"]
                    break

                parent_id = parent["parent_id"]

            if county_id is None or county_id not in county_map:
                raise CommandError(
                    f"County could not be resolved for "
                    f"{row['name']} (source ID {row['id']})."
                )

            locations.append({
                "row": row,
                "county_id": county_id,
                "section_name": section_name,
                "rural_district_name": rural_district_name,
            })

        self._assign_display_names(locations, county_map)

        result = []

        for item in locations:
            row = item["row"]

            result.append(
                City(
                    source_id=row["id"],
                    county=county_map[item["county_id"]],
                    name=row["name"],
                    display_name=item["display_name"],
                    code=row["code"],
                    type=(
                        City.Type.CITY
                        if row["type"] == 5
                        else City.Type.VILLAGE
                    ),
                    is_active=True,
                    display_order=row["order"],
                )
            )

        return result

    def _assign_display_names(self, locations, county_map):
        groups = defaultdict(list)

        for item in locations:
            row = item["row"]
            key = (item["county_id"], row["name"])
            groups[key].append(item)

        for group in groups.values():
            if len(group) == 1:
                group[0]["display_name"] = group[0]["row"]["name"]
                continue

            candidates = [
                "rural_district",
                "section",
                "combined",
            ]

            selected_labels = None

            for candidate in candidates:
                labels = []

                for item in group:
                    name = item["row"]["name"]
                    rural = item["rural_district_name"]
                    section = item["section_name"]

                    if candidate == "rural_district":
                        label = (
                            f"{name} (دهستان {rural})"
                            if rural
                            else None
                        )

                    elif candidate == "section":
                        label = (
                            f"{name} (بخش {section})"
                            if section
                            else None
                        )

                    else:
                        parts = []

                        if rural:
                            parts.append(f"دهستان {rural}")

                        if section:
                            parts.append(f"بخش {section}")

                        label = (
                            f"{name} ({'، '.join(parts)})"
                            if parts
                            else None
                        )

                    labels.append(label)

                if (
                    all(labels)
                    and len(labels) == len(set(labels))
                ):
                    selected_labels = labels
                    break

            if selected_labels is not None:
                for item, label in zip(group, selected_labels):
                    item["display_name"] = label
            else:
                for item in group:
                    row = item["row"]
                    item["display_name"] = (
                        f"{row['name']} (کد {row['code']})"
                    )

        # بررسی برخورد نام‌های نمایشی در کل هر شهرستان
        display_groups = defaultdict(list)

        for item in locations:
            display_groups[
                (item["county_id"], item["display_name"])
            ].append(item)

        for group in display_groups.values():
            if len(group) > 1:
                for item in group:
                    row = item["row"]
                    item["display_name"] = (
                        f"{item['display_name']} (کد {row['code']})"
                    )

        final_names = [
            (item["county_id"], item["display_name"])
            for item in locations
        ]

        if len(final_names) != len(set(final_names)):
            raise CommandError(
                "Display names are not unique within their counties."
            )
        self.stdout.write("\nDisplay name samples:")

        sample_names = {
            "علی‌آباد",
            "خرامه",
            "امیرکلا",
            "ورزقان",
        }

        samples = defaultdict(list)
        totals = Counter()

        for item in locations:
            row = item["row"]
            name = row["name"]

            if name not in sample_names:
                continue

            totals[name] += 1

            if len(samples[name]) < 5:
                county = item["county_id"]

                samples[name].append({
                    "display_name": item["display_name"],
                    "county_name": county_map[county].name,
                    "section": item["section_name"],
                    "rural_district": item["rural_district_name"],
                    "type": "شهر" if row["type"] == 5 else "آبادی",
                    "code": row["code"],
                })

        for name in sorted(sample_names):
            self.stdout.write(
                f"\n{name} - تعداد کل: {totals[name]}"
            )

            for sample in samples[name]:
                self.stdout.write(
                    f"  شهرستان: {sample['county_name']} | "
                    f"بخش: {sample['section'] or '-'} | "
                    f"دهستان: {sample['rural_district'] or '-'}"
                )
                self.stdout.write(
                    f"    {sample['type']} | "
                    f"{sample['display_name']} | "
                    f"کد: {sample['code']}"
                )

    def _sync(self, model, incoming_objects, update_fields):
        source_ids = [
            obj.source_id
            for obj in incoming_objects
        ]

        existing_by_source_id = {
            obj.source_id: obj
            for obj in model.objects.filter(
                source_id__in=source_ids
            )
        }

        to_create = []
        to_update = []

        for incoming in incoming_objects:
            existing = existing_by_source_id.get(
                incoming.source_id
            )

            if existing is None:
                to_create.append(incoming)
                continue

            for field in update_fields:
                setattr(
                    existing,
                    field,
                    getattr(incoming, field),
                )

            to_update.append(existing)

        if to_create:
            model.objects.bulk_create(
                to_create,
                batch_size=1000,
            )

        if to_update:
            model.objects.bulk_update(
                to_update,
                fields=update_fields,
                batch_size=1000,
            )

        self.stdout.write(
            f"{model.__name__}: "
            f"{len(to_create)} created, "
            f"{len(to_update)} updated."
        )

    def _print_summary(self):
        self.stdout.write("\nDatabase summary:")
        self.stdout.write(
            f"  Provinces: {Province.objects.count()}"
        )
        self.stdout.write(
            f"  Counties: {County.objects.count()}"
        )
        self.stdout.write(
            f"  Cities: {City.objects.filter(type='CITY').count()}"
        )
        self.stdout.write(
            f"  Villages: {City.objects.filter(type='VILLAGE').count()}"
        )
        self.stdout.write(
            f"  Total locations: {City.objects.count()}"
        )