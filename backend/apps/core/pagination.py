from rest_framework.pagination import CursorPagination, PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


class LedgerCursorPagination(CursorPagination):
    """For high-volume append-only tables (ledgers, audit log, locations). UUIDv7 ids are time-ordered."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100
    ordering = "-id"
