from django.db.models import Count
from apps.locations.models import City

print("TOTAL CITIES:", City.objects.count())
print("CITIES WITHOUT CODE:", City.objects.filter(code__isnull=True).count())
print(
    "DUPLICATE NONEMPTY CODES:",
    list(
        City.objects.exclude(code__isnull=True)
        .exclude(code="")
        .values("code")
        .annotate(total=Count("id"))
        .filter(total__gt=1)
    ),
)
print(
    "SAMPLE RECORDS:",
    list(City.objects.values("name", "code", "county__name")[:10]),
)
