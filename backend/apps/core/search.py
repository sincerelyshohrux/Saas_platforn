"""Text search that treats every Uzbek apostrophe form as the same letter.

People type "G'ayrat", "G‘ayrat", "Gʻayrat" or "G`ayrat" for the same name, so a plain icontains misses.
"""

import re

from django.db.models import Q
from rest_framework import filters

APOSTROPHES = "'ʻʼ‘’`´"
_APOSTROPHE_RE = re.compile(f"[{APOSTROPHES}]")
_CLASS = f"[{APOSTROPHES}]"
CONTAINS = "__icontains"


def text_contains(field: str, text: str) -> Q:
    """`field` contains `text` case-insensitively, any apostrophe form matching any other."""
    if not _APOSTROPHE_RE.search(text):
        return Q(**{f"{field}__icontains": text})
    pattern = _CLASS.join(re.escape(part) for part in _APOSTROPHE_RE.split(text))
    return Q(**{f"{field}__iregex": pattern})


class SearchFilter(filters.SearchFilter):
    """DRF `?search=` where plain-contains fields ignore which apostrophe form was typed."""

    def filter_queryset(self, request, queryset, view):
        fields = self.get_search_fields(view, request)
        terms = self.get_search_terms(request)
        if not fields or not terms:
            return queryset
        lookups = [self.construct_search(str(field), queryset) for field in fields]
        for term in terms:
            condition = Q()
            for lookup in lookups:
                if lookup.endswith(CONTAINS):
                    condition |= text_contains(lookup.removesuffix(CONTAINS), term)
                else:
                    condition |= Q(**{lookup: term})
            queryset = queryset.filter(condition)
        if self.must_call_distinct(queryset, fields):
            queryset = queryset.distinct()
        return queryset
