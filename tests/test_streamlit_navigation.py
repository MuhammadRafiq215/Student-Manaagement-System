"""Functional regression tests for Northstar's real Streamlit sidebar."""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

from northstar_navigation import (
    MODULE_NAMES,
    NAVIGATION_GROUPS,
    filter_navigation_groups,
    normalize_active_page,
    role_workspace_pages,
)

ROOT = Path(__file__).resolve().parents[1]
APP_FILE = ROOT / "streamlit_app.py"


class NavigationRulesTests(unittest.TestCase):
    def test_every_product_workspace_is_in_exactly_one_sidebar_group(self):
        grouped = [
            page
            for _, pages in NAVIGATION_GROUPS
            for page in pages
            if page not in {"Sign in", "Register School"}
        ]
        self.assertEqual(set(grouped), set(MODULE_NAMES))
        self.assertEqual(len(grouped), len(set(grouped)))

    def test_every_role_menu_contains_only_known_product_workspaces(self):
        for role in ("owner", "admin", "principal", "department_head", "teacher", "guardian", "student", "unknown"):
            with self.subTest(role=role):
                self.assertTrue(set(role_workspace_pages(role, MODULE_NAMES)).issubset(set(MODULE_NAMES)))

    def test_administrator_menu_includes_school_operations_but_not_personal_portals(self):
        pages = role_workspace_pages("owner", MODULE_NAMES)
        self.assertIn("Admissions", pages)
        self.assertIn("Fees & Finance", pages)
        self.assertIn("Inventory", pages)
        self.assertNotIn("Family Portal", pages)
        self.assertNotIn("Learning Space", pages)

    def test_guardian_and_student_menus_are_separated(self):
        guardian = role_workspace_pages("guardian", MODULE_NAMES)
        student = role_workspace_pages("student", MODULE_NAMES)
        self.assertIn("Family Portal", guardian)
        self.assertNotIn("Learning Space", guardian)
        self.assertIn("Learning Space", student)
        self.assertNotIn("Family Portal", student)
        self.assertNotIn("Students", guardian)
        self.assertNotIn("Students", student)

    def test_search_matches_workspace_descriptions_and_preserves_group_order(self):
        result = filter_navigation_groups(
            NAVIGATION_GROUPS,
            ("Fees & Finance", "Attendance", "Library"),
            query="billing",
            descriptions={"Fees & Finance": "Billing & collections"},
        )
        self.assertEqual(result, [("School operations", ["Fees & Finance"])])

    def test_active_route_recovers_when_a_role_loses_access(self):
        self.assertEqual(normalize_active_page("Fees & Finance", ("Overview", "Attendance")), "Overview")
        self.assertEqual(normalize_active_page("Attendance", ("Overview", "Attendance")), "Attendance")
        self.assertEqual(normalize_active_page("Sign in / Create school", ("Overview", "Sign in")), "Overview")


class StreamlitSidebarIntegrationTests(unittest.TestCase):
    def test_app_workspace_registry_and_page_dispatch_match_navigation_contract(self):
        tree = ast.parse(APP_FILE.read_text(encoding="utf-8"))
        module_assignment = next(
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "MODULES" for target in node.targets)
        )
        app_module_names = tuple(ast.literal_eval(item.elts[0]) for item in module_assignment.value.elts)
        self.assertEqual(app_module_names, MODULE_NAMES)

        main_function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        pages_assignment = next(
            node
            for node in ast.walk(main_function)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "pages" for target in node.targets)
        )
        route_names = {ast.literal_eval(key) for key in pages_assignment.value.keys}
        self.assertTrue(set(MODULE_NAMES).issubset(route_names))
        self.assertTrue({"Sign in", "Register School"}.issubset(route_names))

    def test_sidebar_is_rendered_and_every_public_workspace_route_opens(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
        self.assertEqual(len(app.exception), 0, "\n".join(str(item) for item in app.exception))

        expected_pages = [
            page
            for _, pages in NAVIGATION_GROUPS
            for page in pages
        ]
        rendered_keys = {
            button.key
            for button in app.sidebar.button
            if button.key and button.key.startswith("northstar_nav_")
        }
        expected_keys = {
            "northstar_nav_" + re.sub(r"[^a-z0-9]+", "_", page.lower()).strip("_")
            for page in expected_pages
        }
        self.assertEqual(rendered_keys, expected_keys)

        for page in expected_pages:
            key = "northstar_nav_" + re.sub(r"[^a-z0-9]+", "_", page.lower()).strip("_")
            button = next(item for item in app.sidebar.button if item.key == key)
            button.click().run()
            self.assertEqual(
                app.session_state["active_page"],
                page,
                f"Sidebar button {page!r} did not select its route.",
            )
            self.assertEqual(
                len(app.exception),
                0,
                f"Opening {page!r} raised: " + "\n".join(str(item) for item in app.exception),
            )

    def test_workspace_search_filters_the_sidebar_without_breaking_navigation(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
        search = next(
            item for item in app.sidebar.text_input
            if item.key == "northstar_workspace_search"
        )
        search.set_value("billing").run()
        visible_keys = {
            button.key
            for button in app.sidebar.button
            if button.key and button.key.startswith("northstar_nav_")
        }
        self.assertEqual(visible_keys, {"northstar_nav_fees_finance"})
        next(item for item in app.sidebar.button if item.key == "northstar_nav_fees_finance").click().run()
        self.assertEqual(app.session_state["active_page"], "Fees & Finance")
        self.assertEqual(len(app.exception), 0, "\n".join(str(item) for item in app.exception))


class LibraryWorkflowUiTests(unittest.TestCase):
    def test_reservation_collection_and_cancellation_call_typed_api_actions(self):
        from northstar_operations_ui import transition_workspace_record

        calls = []

        def fake_api_request(method, url, **kwargs):
            calls.append((method, url, kwargs))
            return {"ok": True}

        record = {"id": "reservation-123", "record_type": "reservation"}
        transition_workspace_record("library", record, "issue", fake_api_request)
        transition_workspace_record("library", record, "cancel", fake_api_request)
        transition_workspace_record("library", record, "expire", fake_api_request)

        self.assertEqual(
            calls,
            [
                ("POST", "/api/institute-operations/library-reservations/reservation-123/issue/", {"json": {}}),
                ("POST", "/api/institute-operations/library-reservations/reservation-123/cancel/", {"json": {}}),
                ("POST", "/api/institute-operations/library-reservations/reservation-123/expire/", {"json": {}}),
            ],
        )


class SidebarConfigurationTests(unittest.TestCase):
    def test_role_photography_uses_a_two_column_grid(self):
        source = APP_FILE.read_text(encoding="utf-8")
        self.assertIn(
            ".ns-role-gallery{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))",
            source,
        )

    def test_sign_out_is_visible_above_the_long_menu_and_returns_to_sign_in(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
        app.session_state["api_token"] = "test-session-token"
        app.session_state["api_user"] = "operator@example.test"
        school = {"id": "school-1", "name": "Example School", "role": "owner"}
        app.session_state["active_school"] = school
        app.session_state["api_schools"] = [school]
        app.session_state["active_page"] = "Library"
        app.run()

        keys = [button.key for button in app.sidebar.button]
        self.assertIn("northstar_signout", keys)
        self.assertIn("northstar_nav_overview", keys)
        self.assertLess(keys.index("northstar_signout"), keys.index("northstar_nav_overview"))

        next(button for button in app.sidebar.button if button.key == "northstar_signout").click().run()
        self.assertEqual(app.session_state["api_token"], "")
        self.assertEqual(app.session_state["active_page"], "Sign in")
        self.assertEqual(len(app.exception), 0, "\\n".join(str(item) for item in app.exception))

    def test_native_sidebar_is_locked_open_on_desktop_and_controls_are_not_hidden(self):
        app_source = APP_FILE.read_text(encoding="utf-8")
        config_source = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn('initial_sidebar_state="locked"', app_source)
        self.assertIn('initial_sidebar_state = "locked"', config_source)
        self.assertRegex(requirements, r"(?m)^streamlit>=1\.59(?:,|$)")
        self.assertNotRegex(
            app_source,
            r'div\[data-testid="stToolbar"\][^{]*\{[^}]*display\s*:\s*none',
        )
        self.assertNotRegex(
            app_source,
            r'div\[data-testid="stSidebarNav"\][^{]*\{[^}]*display\s*:\s*none',
        )


if __name__ == "__main__":
    unittest.main()
