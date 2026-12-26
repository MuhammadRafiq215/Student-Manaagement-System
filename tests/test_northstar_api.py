"""Tests for the Streamlit-to-Django API boundary helpers."""
import ast
from pathlib import Path
import unittest

from northstar_api import collect_paginated_records, handle_api_status


class StudentRegisterPaginationIntegrationTests(unittest.TestCase):
    def test_students_frame_uses_shared_paginated_collection_adapter(self):
        source = Path(__file__).resolve().parents[1] / "streamlit_app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "students_frame"
        )
        called_names = {
            node.func.id for node in ast.walk(function)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("api_records", called_names)
        self.assertNotIn("api_request", called_names)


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



class ApiAuthenticationStatusTests(unittest.TestCase):
    def test_unauthorized_response_clears_all_identity_and_school_context(self):
        state = {
            "api_token": "fictional-token",
            "api_user": "demo-user",
            "api_schools": [{"id": "school-a", "name": "Demo School"}],
            "active_school": {"id": "school-a", "name": "Demo School"},
            "active_page": "Students",
            "auth_session_version": 4,
            "active_school_picker_4": "Demo School · Admin",
        }

        message = handle_api_status(401, state)

        self.assertEqual(message, "Your session expired. Please sign in again.")
        self.assertEqual(state["api_token"], "")
        self.assertEqual(state["api_user"], "")
        self.assertEqual(state["api_schools"], [])
        self.assertIsNone(state["active_school"])
        self.assertEqual(state["active_page"], "Sign in")
        self.assertEqual(state["auth_session_version"], 5)
        self.assertEqual(state["active_school_picker_4"], "Demo School · Admin")

    def test_forbidden_response_preserves_valid_session_and_school(self):
        state = {
            "api_token": "fictional-token",
            "api_user": "demo-user",
            "api_schools": [{"id": "school-a"}],
            "active_school": {"id": "school-a"},
            "active_page": "Students",
        }

        message = handle_api_status(403, state)

        self.assertIn("does not have permission", message)
        self.assertEqual(state["api_token"], "fictional-token")
        self.assertEqual(state["active_school"]["id"], "school-a")
        self.assertEqual(state["active_page"], "Students")

    def test_successful_response_does_not_change_session(self):
        state = {"api_token": "fictional-token", "active_page": "Students"}
        self.assertIsNone(handle_api_status(200, state))
        self.assertEqual(state, {"api_token": "fictional-token", "active_page": "Students"})


class ApiRequestAuthenticationIntegrationTests(unittest.TestCase):
    def test_api_request_uses_central_status_handler(self):
        source = Path(__file__).resolve().parents[1] / "streamlit_app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "api_request"
        )
        called_names = {
            node.func.id for node in ast.walk(function)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("handle_api_status", called_names)


def _call_name(node):
    """Return a stable dotted name for an AST call target."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


class ExpiredSessionRerunIntegrationTests(unittest.TestCase):
    def test_401_api_request_stores_notice_and_stops_current_render(self):
        source = Path(__file__).resolve().parents[1] / "streamlit_app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "api_request"
        )
        assignments = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Subscript)
                and isinstance(target.value, ast.Attribute)
                and target.value.attr == "session_state"
                and isinstance(target.slice, ast.Constant)
                and target.slice.value == "auth_notice"
                for target in node.targets
            )
        ]
        calls = {
            _call_name(node.func) for node in ast.walk(function)
            if isinstance(node, ast.Call)
        }
        self.assertTrue(assignments, "api_request must store the one-time auth notice")
        self.assertIn("st.rerun", calls, "api_request must stop the expired-session render")

    def test_login_displays_expired_session_notice_once(self):
        source = Path(__file__).resolve().parents[1] / "streamlit_app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "render_login"
        )
        calls = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Call)
        ]
        consumes_notice = any(
            _call_name(node.func) == "st.session_state.pop"
            and len(node.args) >= 2
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == "auth_notice"
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value is None
            for node in calls
        )
        call_names = {_call_name(node.func) for node in calls}
        self.assertTrue(consumes_notice, "render_login must consume the notice exactly once")
        self.assertIn("st.warning", call_names)


if __name__ == "__main__":
    unittest.main()
