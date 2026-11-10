from datetime import timedelta

import django_filters
from django.db.models import Q
from django.utils import timezone

from apps.core.dates import day_end_exclusive, day_start

from .models import Region, Shop, SubscriptionPayment
from .serializers import EXPIRING_DAYS


class ShopFilter(django_filters.FilterSet):
    is_active = django_filters.BooleanFilter()
    region = django_filters.ChoiceFilter(choices=Region.choices)
    subscription = django_filters.ChoiceFilter(
        choices=[
            ("active", "active"),
            ("expiring", "expiring"),
            ("expired", "expired"),
            ("unlimited", "unlimited"),
        ],
        method="filter_subscription",
    )

    class Meta:
        model = Shop
        fields = ["is_active", "region"]

    def filter_subscription(self, queryset, name, value):
        now = timezone.now()
        soon = now + timedelta(days=EXPIRING_DAYS)
        if value == "unlimited":
            return queryset.filter(plan_expires_at__isnull=True)
        if value == "expired":
            return queryset.filter(plan_expires_at__lte=now)
        if value == "expiring":
            return queryset.filter(plan_expires_at__gt=now, plan_expires_at__lte=soon)
        return queryset.filter(Q(plan_expires_at__gt=soon))


class SubscriptionPaymentFilter(django_filters.FilterSet):
    shop = django_filters.UUIDFilter(field_name="shop_id")
    date_from = django_filters.DateFilter(method="filter_date_from")
    date_to = django_filters.DateFilter(method="filter_date_to")

    class Meta:
        model = SubscriptionPayment
        fields = ["shop"]

    def filter_date_from(self, queryset, name, value):
        return queryset.filter(paid_at__gte=day_start(value))

    def filter_date_to(self, queryset, name, value):
        return queryset.filter(paid_at__lt=day_end_exclusive(value))
