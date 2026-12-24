
from django.db import transaction

from apps.catalog.models import (
    Category,
    Service,
    Specialty,
    ServiceSpecialty,
)


CATALOG = [
    {
        "name": "منزل و ساختمان",
        "slug": "home-building",
        "description": "خدمات تعمیر، نگهداری و نظافت منزل و ساختمان",
        "services": [
            {
                "name": "تعمیر لوازم خانگی",
                "slug": "home-appliance-repair",
                "specialties": [
                    ("تعمیرکار ماشین لباسشویی", "washing-machine-repair"),
                    ("تعمیرکار یخچال", "refrigerator-repair"),
                    ("تعمیرکار ماشین ظرفشویی", "dishwasher-repair"),
                ],
            },
            {
                "name": "تأسیسات و لوله‌کشی",
                "slug": "plumbing",
                "specialties": [
                    ("لوله‌کش ساختمان", "building-plumber"),
                    ("تعمیرکار پکیج", "boiler-repair"),
                    ("تعمیرکار آبگرمکن", "water-heater-repair"),
                ],
            },
            {
                "name": "برق‌کاری ساختمان",
                "slug": "building-electricity",
                "specialties": [
                    ("برق‌کار ساختمان", "building-electrician"),
                ],
            },
            {
                "name": "تعمیرات عمومی ساختمان",
                "slug": "building-repairs",
                "specialties": [
                    ("تعمیرکار ساختمان", "building-maintenance"),
                    ("نقاش ساختمان", "building-painter"),
                ],
            },
            {
                "name": "نظافت منزل",
                "slug": "home-cleaning",
                "specialties": [
                    ("نیروی نظافت منزل", "home-cleaner"),
                ],
            },
        ],
    },
    {
        "name": "خدمات خودرو",
        "slug": "automotive",
        "description": "خدمات تعمیر، نگهداری و شست‌وشوی خودرو",
        "services": [
            {
                "name": "تعمیرات مکانیکی خودرو",
                "slug": "car-mechanic",
                "specialties": [
                    ("مکانیک خودرو", "car-mechanic-specialist"),
                ],
            },
            {
                "name": "برق خودرو",
                "slug": "car-electricity",
                "specialties": [
                    ("برق‌کار خودرو", "car-electrician"),
                ],
            },
            {
                "name": "صافکاری و نقاشی خودرو",
                "slug": "car-body-paint",
                "specialties": [
                    ("صافکار خودرو", "car-body-repair"),
                    ("نقاش خودرو", "car-painter"),
                ],
            },
            {
                "name": "شست‌وشوی خودرو",
                "slug": "car-wash",
                "specialties": [
                    ("کارشناس شست‌وشوی خودرو", "car-wash-specialist"),
                ],
            },
            {
                "name": "تأمین قطعات خودرو",
                "slug": "car-parts",
                "specialties": [
                    ("فروشنده قطعات خودرو", "car-parts-seller"),
                ],
            },
        ],
    },
    {
        "name": "چوب و دکوراسیون",
        "slug": "wood-decoration",
        "description": "خدمات ساخت، نصب و تعمیر محصولات چوبی",
        "services": [
            {
                "name": "ساخت و نصب کابینت",
                "slug": "cabinet-making",
                "specialties": [
                    ("کابینت‌ساز", "cabinet-maker"),
                ],
            },
            {
                "name": "نجاری و تعمیرات چوبی",
                "slug": "carpentry",
                "specialties": [
                    ("نجار", "carpenter"),
                ],
            },
            {
                "name": "تعمیر مبلمان",
                "slug": "furniture-repair",
                "specialties": [
                    ("تعمیرکار مبلمان", "furniture-repairer"),
                ],
            },
        ],
    },
    {
        "name": "زیبایی و آرایشی",
        "slug": "beauty",
        "description": "خدمات آرایش، زیبایی و مراقبت ظاهری",
        "services": [
            {
                "name": "آرایش و پیرایش",
                "slug": "hair-styling",
                "specialties": [
                    ("آرایشگر", "hair-stylist"),
                ],
            },
            {
                "name": "خدمات ناخن",
                "slug": "nail-services",
                "specialties": [
                    ("ناخن‌کار", "nail-technician"),
                ],
            },
            {
                "name": "خدمات پوست و زیبایی",
                "slug": "beauty-services",
                "specialties": [
                    ("متخصص خدمات زیبایی", "beauty-specialist"),
                ],
            },
        ],
    },
    {
        "name": "آموزشی",
        "slug": "education",
        "description": "آموزش خصوصی و مهارت‌آموزی",
        "services": [
            {
                "name": "تدریس خصوصی دروس",
                "slug": "private-tutoring",
                "specialties": [
                    ("معلم خصوصی", "private-tutor"),
                ],
            },
            {
                "name": "آموزش زبان",
                "slug": "language-teaching",
                "specialties": [
                    ("مدرس زبان", "language-teacher"),
                ],
            },
            {
                "name": "آموزش موسیقی",
                "slug": "music-teaching",
                "specialties": [
                    ("مدرس موسیقی", "music-teacher"),
                ],
            },
        ],
    },
    {
        "name": "کشاورزی و فضای سبز",
        "slug": "agriculture-gardening",
        "description": "خدمات باغبانی، نگهداری و آبیاری فضای سبز",
        "services": [
            {
                "name": "باغبانی و نگهداری فضای سبز",
                "slug": "gardening",
                "specialties": [
                    ("باغبان", "gardener"),
                ],
            },
            {
                "name": "هرس درختان",
                "slug": "tree-pruning",
                "specialties": [
                    ("متخصص هرس درختان", "tree-pruner"),
                ],
            },
            {
                "name": "نصب و تعمیر سیستم آبیاری",
                "slug": "irrigation",
                "specialties": [
                    ("متخصص سیستم آبیاری", "irrigation-specialist"),
                ],
            },
        ],
    },
    {
        "name": "دیجیتال و الکترونیک",
        "slug": "digital-electronics",
        "description": "خدمات تعمیر دستگاه‌های دیجیتال و الکترونیکی",
        "services": [
            {
                "name": "تعمیر موبایل",
                "slug": "mobile-repair",
                "specialties": [
                    ("تعمیرکار موبایل", "mobile-repairer"),
                ],
            },
            {
                "name": "تعمیر کامپیوتر و لپ‌تاپ",
                "slug": "computer-repair",
                "specialties": [
                    ("تعمیرکار کامپیوتر", "computer-repairer"),
                ],
            },
            {
                "name": "تعمیر کنسول بازی",
                "slug": "game-console-repair",
                "specialties": [
                    ("تعمیرکار کنسول بازی", "console-repairer"),
                ],
            },
        ],
    },
]


@transaction.atomic
def seed_catalog():
    category_count = 0
    service_count = 0
    specialty_count = 0
    relation_count = 0

    for category_order, category_data in enumerate(CATALOG, start=1):
        category, created = Category.objects.update_or_create(
            slug=category_data["slug"],
            defaults={
                "name": category_data["name"],
                "description": category_data["description"],
                "is_active": True,
                "display_order": category_order,
            },
        )

        category_count += int(created)

        for service_order, service_data in enumerate(
            category_data["services"],
            start=1,
        ):
            service, created = Service.objects.update_or_create(
                category=category,
                slug=service_data["slug"],
                defaults={
                    "name": service_data["name"],
                    "is_active": True,
                    "display_order": service_order,
                },
            )

            service_count += int(created)

            for specialty_name, specialty_slug in service_data["specialties"]:
                specialty, created = Specialty.objects.update_or_create(
                    slug=specialty_slug,
                    defaults={
                        "name": specialty_name,
                        "is_active": True,
                    },
                )

                specialty_count += int(created)

                _, created = ServiceSpecialty.objects.get_or_create(
                    service=service,
                    specialty=specialty,
                )

                relation_count += int(created)

    print("Catalog seeding completed.")
    print(f"New categories: {category_count}")
    print(f"New services: {service_count}")
    print(f"New specialties: {specialty_count}")
    print(f"New service-specialty relations: {relation_count}")
    print(f"Total categories: {Category.objects.count()}")
    print(f"Total services: {Service.objects.count()}")
    print(f"Total specialties: {Specialty.objects.count()}")
    print(f"Total relations: {ServiceSpecialty.objects.count()}")


seed_catalog()
