"""Tests for the Streamlit-to-Django API boundary helpers."""
import unittest

from northstar_api import collect_paginated_records


class CollectPaginatedRecordsTests(unittest.TestCase):
    def test_collects_all_pages_in_order(self):
        pages = {
            1: {"count": 3, "next": "?page=2", "results": [{"id": 1}, {"id": 2}]},
            2: {"count": 3, "next": None, "results": [{"id": 3}]},
        }
        requested = []

        def fetch(path, page):
            requested.append((path, page))
            return pages[page]

        result = collect_paginated_records(fetch, "/api/students/")
        self.assertEqual([row["id"] for row in result], [1, 2, 3])
        self.assertEqual(requested, [("/api/students/", 1), ("/api/students/", 2)])

    def test_accepts_unpaginated_list_response(self):
        rows = [{"id": "fictional-1"}]
        self.assertEqual(collect_paginated_records(lambda _path, _page: rows, "/api/schools/"), rows)

    def test_rejects_malformed_response(self):
        with self.assertRaisesRegex(ValueError, "containing results"):
            collect_paginated_records(lambda _path, _page: {"count": 0}, "/api/students/")

    def test_does_not_silently_truncate_at_page_limit(self):
        response = {"next": "?page=2", "results": [{"id": 1}]}
        with self.assertRaisesRegex(RuntimeError, "safety limit"):
            collect_paginated_records(lambda _path, _page: response, "/api/students/", max_pages=1)

    def test_requires_positive_page_limit(self):
        with self.assertRaises(ValueError):
            collect_paginated_records(lambda _path, _page: [], "/api/students/", max_pages=0)


if __name__ == "__main__":
    unittest.main()
