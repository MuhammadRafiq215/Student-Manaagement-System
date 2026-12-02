from __future__ import annotations

from datetime import date, timedelta
from io import StringIO

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(
    page_title="Northstar • School OS",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Demo data. This showcase deliberately uses fictional records only.
# Replace the data layer with an authenticated database before real deployment.
# ---------------------------------------------------------------------------
SEED_STUDENTS = [
    {"id": "ST-2401", "name": "Aisha Khan", "grade": "Grade 10", "section": "A", "email": "aisha@example.edu", "attendance": 96, "average": 91, "status": "Active"},
    {"id": "ST-2402", "name": "Hamza Ahmed", "grade": "Grade 9", "section": "B", "email": "hamza@example.edu", "attendance": 89, "average": 84, "status": "Active"},
    {"id": "ST-2403", "name": "Zara Malik", "grade": "Grade 11", "section": "A", "email": "zara@example.edu", "attendance": 98, "average": 95, "status": "Active"},
    {"id": "ST-2404", "name": "Omar Siddiqui", "grade": "Grade 10", "section": "C", "email": "omar@example.edu", "attendance": 82, "average": 76, "status": "At risk"},
    {"id": "ST-2405", "name": "Mariam Ali", "grade": "Grade 8", "section": "A", "email": "mariam@example.edu", "attendance": 94, "average": 88, "status": "Active"},
    {"id": "ST-2406", "name": "Rayyan Shah", "grade": "Grade 11", "section": "B", "email": "rayyan@example.edu", "attendance": 91, "average": 86, "status": "Active"},
    {"id": "ST-2407", "name": "Noor Hussain", "grade": "Grade 9", "section": "A", "email": "noor@example.edu", "attendance": 79, "average": 73, "status": "At risk"},
    {"id": "ST-2408", "name": "Ibrahim Qureshi", "grade": "Grade 8", "section": "B", "email": "ibrahim@example.edu", "attendance": 97, "average": 93, "status": "Active"},
]
TEACHERS = [
    {"name": "Dr. Sana Farooq", "subject": "Mathematics", "classes": 4, "email": "sana@example.edu"},
    {"name": "Mr. Bilal Raza", "subject": "Physics", "classes": 3, "email": "bilal@example.edu"},
    {"name": "Ms. Hira Noor", "subject": "English", "classes": 5, "email": "hira@example.edu"},
    {"name": "Mr. Usman Tariq", "subject": "Computer Science", "classes": 3, "email": "usman@example.edu"},
]

if "students" not in st.session_state:
    st.session_state.students = pd.DataFrame(SEED_STUDENTS)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');
:root { --ink:#18243a; --muted:#748198; --blue:#4967e8; --line:#e8edf5; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
.stApp { background:linear-gradient(135deg,#f7f9ff 0%,#f5f7fc 55%,#f8f7ff 100%); color:var(--ink); }
[data-testid="stSidebar"] { background:#17243b; }
[data-testid="stSidebar"] * { color:#eef3ff !important; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color:#aebbd2 !important; }
.block-container { padding-top:2.1rem; max-width:1500px; }
h1,h2,h3 { font-family:'Manrope',sans-serif; letter-spacing:-.035em; color:#18243a; }
.hero { padding:1.35rem 1.55rem; border:1px solid #e8ecf7; border-radius:20px;
        background:linear-gradient(115deg,#ffffff 0%,#f0f4ff 70%,#f7f1ff 100%);
        box-shadow:0 12px 36px rgba(33,54,105,.055); margin-bottom:1.2rem; }
.hero-kicker { color:#6174c9; font-size:.75rem; font-weight:700; letter-spacing:.13em; text-transform:uppercase; }
.hero-title { font-family:'Manrope',sans-serif; font-size:2rem; font-weight:800; color:#192640; margin:.25rem 0; }
.hero-sub { color:#748198; font-size:.95rem; }
.metric-card { background:white; border:1px solid #e8edf5; border-radius:17px; padding:1rem 1.1rem;
               box-shadow:0 8px 26px rgba(32,50,91,.045); min-height:116px; }
.metric-label { color:#78859b; font-size:.82rem; font-weight:600; }
.metric-value { color:#1c2a44; font-family:'Manrope',sans-serif; font-size:1.8rem; font-weight:800; margin:.18rem 0; }
.metric-note { color:#7d8ba2; font-size:.76rem; }
.panel { background:#fff; border:1px solid #e8edf5; border-radius:17px; padding:1rem 1.15rem; }
.pill { display:inline-block; padding:.25rem .6rem; border-radius:99px; font-size:.73rem; font-weight:700; background:#edf1ff; color:#4d62c8; }
div[data-testid="stDataFrame"] { border:1px solid #e8edf5; border-radius:13px; overflow:hidden; }
.stButton>button, .stDownloadButton>button { border-radius:10px; font-weight:700; }
hr { border-color:#e8edf5; }
</style>
""", unsafe_allow_html=True)


def heading(kicker: str, title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="hero"><div class="hero-kicker">{kicker}</div>'
        f'<div class="hero-title">{title}</div><div class="hero-sub">{subtitle}</div></div>',
        unsafe_allow_html=True,
    )


def metric(label: str, value: str, note: str) -> None:
    st.markdown(
        f'<div class="metric-card"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div><div class="metric-note">{note}</div></div>',
        unsafe_allow_html=True,
    )


def student_page() -> None:
    heading("PEOPLE • STUDENT DIRECTORY", "Students", "A single, searchable view of enrolment, progress and student wellbeing.")
    df = st.session_state.students.copy()
    c1, c2, c3 = st.columns([2, 1, 1])
    search = c1.text_input("Search students", placeholder="Search by name, ID or email…")
    grade = c2.selectbox("Grade", ["All grades"] + sorted(df["grade"].unique().tolist()))
    status = c3.selectbox("Status", ["All statuses", "Active", "At risk"])
    if search:
        df = df[df.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)]
    if grade != "All grades":
        df = df[df["grade"] == grade]
    if status != "All statuses":
        df = df[df["status"] == status]
    st.caption(f"Showing {len(df)} of {len(st.session_state.students)} students")
    st.dataframe(df, use_container_width=True, hide_index=True,
                 column_config={"attendance": st.column_config.ProgressColumn("Attendance", min_value=0, max_value=100, format="%d%%"),
                                "average": st.column_config.ProgressColumn("Academic average", min_value=0, max_value=100, format="%d%%")})
    st.download_button("↓ Export filtered students (CSV)", df.to_csv(index=False).encode("utf-8"),
                       file_name="northstar-students.csv", mime="text/csv")
    with st.expander("＋ Add a student", expanded=False):
        with st.form("add_student_form", clear_on_submit=True):
            a, b = st.columns(2)
            name = a.text_input("Full name")
            email = b.text_input("School email")
            grade_new = a.selectbox("Grade", [f"Grade {n}" for n in range(6, 13)])
            section = b.selectbox("Section", ["A", "B", "C", "D"])
            submitted = st.form_submit_button("Add student", type="primary")
            if submitted:
                if not name.strip() or "@" not in email:
                    st.error("Enter a name and a valid email address.")
                elif email.lower() in st.session_state.students["email"].str.lower().values:
                    st.error("That email is already in the directory.")
                else:
                    next_id = f"ST-{2401 + len(st.session_state.students):04d}"
                    new = {"id": next_id, "name": name.strip(), "grade": grade_new, "section": section,
                           "email": email.lower(), "attendance": 100, "average": 0, "status": "Active"}
                    st.session_state.students = pd.concat([st.session_state.students, pd.DataFrame([new])], ignore_index=True)
                    st.success(f"{name.strip()} added to this demo session.")
                    st.rerun()


def attendance_page() -> None:
    heading("ACADEMICS • DAILY OPERATIONS", "Attendance", "Monitor attendance patterns and identify students who may need support.")
    df = st.session_state.students.copy()
    avg = df["attendance"].mean()
    a, b, c = st.columns(3)
    metric("Average attendance", f"{avg:.1f}%", "Across the demo student cohort")
    metric("Below 85%", str(int((df["attendance"] < 85).sum())), "Students to follow up with")
    metric("Above 95%", str(int((df["attendance"] > 95).sum())), "Consistent attendance")
    st.markdown("### Attendance by student")
    chart = px.bar(df.sort_values("attendance"), x="attendance", y="name", orientation="h",
                   color="attendance", color_continuous_scale=["#f0a36b", "#7c91ef", "#35b89a"],
                   range_color=(60, 100), labels={"attendance": "Attendance (%)", "name": ""})
    chart.update_layout(height=420, plot_bgcolor="white", paper_bgcolor="white", coloraxis_showscale=False,
                        margin=dict(l=10,r=10,t=20,b=10), xaxis=dict(range=[0,100], gridcolor="#edf0f6"))
    st.plotly_chart(chart, use_container_width=True)
    st.info("Demo view: attendance values are illustrative. Connect a verified attendance register before operational use.")


def academics_page() -> None:
    heading("LEARNING • PERFORMANCE", "Academic performance", "Understand progress across the cohort and spot opportunities for early support.")
    df = st.session_state.students.copy()
    a, b, c = st.columns(3)
    metric("Cohort average", f"{df['average'].mean():.1f}%", "Illustrative academic average")
    metric("High performers", str(int((df["average"] >= 90).sum())), "Average score of 90% or higher")
    metric("Needs attention", str(int((df["average"] < 80).sum())), "Average score below 80%")
    left, right = st.columns([1.2, 1])
    with left:
        st.markdown("### Average by grade")
        by_grade = df.groupby("grade", as_index=False)["average"].mean()
        fig = px.bar(by_grade, x="grade", y="average", color="average",
                     color_continuous_scale=["#b7c4ff", "#4967e8"], range_color=(60,100))
        fig.update_layout(height=340, plot_bgcolor="white", paper_bgcolor="white", coloraxis_showscale=False,
                          margin=dict(l=5,r=5,t=15,b=5), yaxis=dict(range=[0,100], gridcolor="#edf0f6"))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        st.markdown("### Student progress")
        st.dataframe(df[["name", "grade", "average"]].sort_values("average", ascending=False),
                     use_container_width=True, hide_index=True,
                     column_config={"average": st.column_config.ProgressColumn("Average", min_value=0, max_value=100, format="%d%%")})


def teachers_page() -> None:
    heading("PEOPLE • FACULTY", "Teaching team", "A clear overview of faculty, teaching areas and class allocations.")
    st.dataframe(pd.DataFrame(TEACHERS), use_container_width=True, hide_index=True)
    st.caption("Faculty records are fictional examples for the product preview.")


def announcements_page() -> None:
    heading("COMMUNITY • UPDATES", "Announcements", "Keep students, families and staff aligned with school-wide updates.")
    announcements = [
        ("📅", "Mid-year assessments", "Assessment timetable will be shared by the academic office.", "Academic office", "Today"),
        ("🏆", "Science fair registrations", "Project proposals are open for Grades 8–11.", "Student affairs", "Yesterday"),
        ("🤝", "Family–teacher meetings", "Meeting slots will be published in the parent portal.", "School leadership", "2 days ago"),
    ]
    for icon, title, body, author, when in announcements:
        st.markdown(f'<div class="panel" style="margin-bottom:12px"><div style="font-size:1.3rem">{icon}</div>'
                    f'<h3 style="margin:.3rem 0">{title}</h3><div style="color:#748198">{body}</div>'
                    f'<div style="color:#98a3b5;font-size:.78rem;margin-top:.8rem">{author} · {when}</div></div>',
                    unsafe_allow_html=True)


def dashboard_page() -> None:
    heading("OVERVIEW • WEDNESDAY, 02 DECEMBER", "Good evening 👋", "Your school at a glance. Here’s what needs attention today.")
    df = st.session_state.students.copy()
    a, b, c, d = st.columns(4)
    with a: metric("Total students", f"{len(df):,}", "Across all grade levels")
    with b: metric("Teaching staff", "24", "Demo school directory")
    with c: metric("Attendance today", f"{df['attendance'].mean():.1f}%", "Illustrative cohort average")
    with d: metric("Students at risk", str(int((df["status"] == "At risk").sum())), "Attendance or progress follow-up")
    st.markdown("")
    left, right = st.columns([1.5, 1])
    with left:
        st.markdown("### Enrolment by grade")
        counts = df.groupby("grade", as_index=False).size().rename(columns={"size":"students"})
        fig = px.bar(counts, x="grade", y="students", color="grade",
                     color_discrete_sequence=["#4967e8", "#7e8ff0", "#42bba2", "#f0b56d", "#9b82db"])
        fig.update_layout(showlegend=False, height=310, plot_bgcolor="white", paper_bgcolor="white",
                          margin=dict(l=5,r=5,t=15,b=5), yaxis=dict(gridcolor="#edf0f6"))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        st.markdown("### Attention needed")
        at_risk = df[df["status"] == "At risk"]
        if at_risk.empty:
            st.success("No students currently flagged.")
        else:
            for _, student in at_risk.iterrows():
                st.markdown(f'<div class="panel" style="margin-bottom:9px"><b>{student["name"]}</b>'
                            f'<div style="color:#748198;font-size:.82rem">{student["grade"]} · {student["attendance"]}% attendance</div>'
                            f'<span class="pill">Follow-up suggested</span></div>', unsafe_allow_html=True)
    st.markdown("### Recent school activity")
    activity = pd.DataFrame([
        {"Activity": "New student record created", "Area": "Admissions", "When": "09:42"},
        {"Activity": "Grade 10 timetable updated", "Area": "Academics", "When": "10:18"},
        {"Activity": "Science fair announcement drafted", "Area": "Communications", "When": "11:05"},
    ])
    st.dataframe(activity, use_container_width=True, hide_index=True)


def main() -> None:
    with st.sidebar:
        st.markdown("## 🎓 NORTHSTAR")
        st.caption("SCHOOL MANAGEMENT PLATFORM")
        st.divider()
        role = st.selectbox("Preview workspace", ["Administrator", "Teacher", "Student"])
        st.markdown("---")
        st.caption("WORKSPACE")
        st.markdown("**Northstar International School**")
        st.caption("Academic year 2026–27")
        st.markdown("---")
        st.caption("Signed in as")
        st.markdown("**Demo User**")
        st.caption(f"{role} preview · Demo environment")
        st.markdown("---")
        st.caption("Northstar School OS · v0.1.0")

    if role == "Administrator":
        pages = [
            st.Page(dashboard_page, title="Overview", icon=":material/dashboard:", default=True),
            st.Page(student_page, title="Students", icon=":material/groups:"),
            st.Page(teachers_page, title="Teachers", icon=":material/co_present:"),
            st.Page(attendance_page, title="Attendance", icon=":material/event_available:"),
            st.Page(academics_page, title="Academics", icon=":material/auto_graph:"),
            st.Page(announcements_page, title="Announcements", icon=":material/campaign:"),
        ]
    elif role == "Teacher":
        pages = [
            st.Page(attendance_page, title="My attendance", icon=":material/event_available:", default=True),
            st.Page(academics_page, title="Class performance", icon=":material/auto_graph:"),
            st.Page(student_page, title="My students", icon=":material/groups:"),
            st.Page(announcements_page, title="Announcements", icon=":material/campaign:"),
        ]
    else:
        pages = [
            st.Page(dashboard_page, title="My overview", icon=":material/dashboard:", default=True),
            st.Page(academics_page, title="My progress", icon=":material/auto_graph:"),
            st.Page(attendance_page, title="My attendance", icon=":material/event_available:"),
            st.Page(announcements_page, title="School updates", icon=":material/campaign:"),
        ]
    page = st.navigation(pages, position="sidebar")
    page.run()


if __name__ == "__main__":
    main()
