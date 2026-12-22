"""Page-number pagination used by every list endpoint.

``?page=`` (default 1) and ``?page_size=`` (default 25, max 100) →
``{"count", "next", "previous", "results"}``. A page past the end returns 404.
"""

from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100
    invalid_page_message = "Cette page n'existe pas."
