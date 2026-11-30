"""NEXORA 列表参数与浏览器分页参数的双向约定。

引擎 service 普遍使用 ``limit`` / ``offset``，浏览器端沿用
``page`` / ``page_size``；适配层同时接受两套参数并输出统一信封。
"""
from rest_framework.response import Response

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200


def _positive_int(value, default):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number >= 0 else default


class NetopsPagination:
    def __init__(self, request, default_page_size=DEFAULT_PAGE_SIZE,
                 max_page_size=MAX_PAGE_SIZE):
        params = getattr(request, 'query_params', None) or getattr(request, 'GET', {})
        page_size = _positive_int(
            params.get('page_size'), _positive_int(params.get('limit'), default_page_size)
        )
        page_size = min(max(page_size, 1), max_page_size)
        page = max(_positive_int(params.get('page'), 1), 1)
        offset_param = params.get('offset')
        if offset_param is not None:
            offset = _positive_int(offset_param, (page - 1) * page_size)
            page = offset // page_size + 1
        else:
            offset = (page - 1) * page_size
        self.page = page
        self.page_size = page_size
        self.offset = offset
        self.limit = page_size

    def params(self):
        return {'limit': self.limit, 'offset': self.offset}

    def envelope(self, items, total):
        return {
            'items': list(items or []),
            'total': int(total or 0),
            'page': self.page,
            'page_size': self.page_size,
            'limit': self.limit,
            'offset': self.offset,
        }

    def response(self, items, total):
        return Response(self.envelope(items, total))