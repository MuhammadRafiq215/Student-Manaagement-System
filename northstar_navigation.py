"""Pure navigation rules shared by Northstar's sidebar and regression tests."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

MODULE_NAMES = (
    "Overview",
    "Admissions",
    "Students",
    "Parents & Guardians",
    "Family Portal",
    "Staff & Teachers",
    "Classes & Subjects",
    "Timetable",
    "Attendance",
    "Exams & Gradebook",
    "Report Cards",
    "Learning Space",
    "Assignments & Homework",
    "Fees & Finance",
    "Library",
    "Transport",
    "Communications",
    "Community Learning Hub",
    "Events & Calendar",
    "Reports & Analytics",
    "HR & Payroll",
    "Facilities",
    "Inventory",
    "Procurement",
    "Visitor Management",
    "Settings",
)

NAVIGATION_GROUPS = (
    ("Get started", ("Overview", "Sign in", "Register School")),
    ("Admissions & people", ("Admissions", "Students", "Parents & Guardians", "Staff & Teachers")),
    ("Teaching & learning", ("Classes & Subjects", "Timetable", "Attendance", "Exams & Gradebook", "Report Cards", "Learning Space", "Assignments & Homework")),
    ("School operations", ("Fees & Finance", "Library", "Transport", "Inventory", "Procurement", "Visitor Management", "Events & Calendar")),
    ("Family & community", ("Family Portal", "Communications", "Community Learning Hub")),
    ("Administration", ("Reports & Analytics", "HR & Payroll", "Facilities", "Settings")),
)

ROLE_PAGE_ACCESS = {
    "department_head": (
        "Overview", "Staff & Teachers", "Classes & Subjects", "Timetable",
        "Attendance", "Exams & Gradebook", "Assignments & Homework", "Events & Calendar",
    ),
    "teacher": (
        "Overview", "Parents & Guardians", "Classes & Subjects", "Timetable",
        "Attendance", "Exams & Gradebook", "Report Cards", "Assignments & Homework",
        "Communications", "Community Learning Hub", "Events & Calendar",
    ),
    "guardian": (
        "Overview", "Family Portal", "Report Cards", "Communications",
        "Community Learning Hub", "Events & Calendar",
    ),
    "student": (
        "Overview", "Learning Space", "Assignments & Homework", "Communications",
        "Community Learning Hub", "Events & Calendar",
    ),
}


def role_workspace_pages(role: str, module_names: Sequence[str]) -> list[str]:
    """Return a stable, role-scoped menu; server-side API permissions remain authoritative."""
    all_pages = list(module_names)
    if role in {"owner", "admin", "principal"}:
        return [page for page in all_pages if page not in {"Family Portal", "Learning Space"}]
    return list(ROLE_PAGE_ACCESS.get(role, ("Overview",)))


def normalize_active_page(
    active_page: str | None,
    available_pages: Sequence[str],
    fallback: str = "Overview",
) -> str:
    """Keep the selected route valid after sign-in, sign-out, or role changes."""
    if active_page == "Sign in / Create school":
        active_page = fallback
    allowed = set(available_pages)
    if active_page in allowed:
        return active_page
    if fallback in allowed:
        return fallback
    return next(iter(available_pages), fallback)


def filter_navigation_groups(
    groups: Iterable[tuple[str, Sequence[str]]],
    available_pages: Iterable[str],
    query: str = "",
    descriptions: Mapping[str, str] | None = None,
) -> list[tuple[str, list[str]]]:
    """Filter groups by allowed pages and match a search against labels or descriptions."""
    allowed = set(available_pages)
    terms = (query or "").strip().casefold()
    descriptions = descriptions or {}
    visible_groups: list[tuple[str, list[str]]] = []
    for group_name, group_pages in groups:
        visible = [
            page
            for page in group_pages
            if page in allowed
            and (
                not terms
                or terms in page.casefold()
                or terms in str(descriptions.get(page, "")).casefold()
            )
        ]
        if visible:
            visible_groups.append((group_name, visible))
    return visible_groups
