from __future__ import annotations

import os
import re
from html import escape as html_escape
from datetime import date, datetime, timedelta
from uuid import uuid4

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

from northstar_navigation import (
    NAVIGATION_GROUPS,
    filter_navigation_groups,
    normalize_active_page,
    role_workspace_pages,
)
from northstar_api import collect_paginated_records, handle_api_status
from northstar_operations_ui import (
    create_workspace_record,
    load_workspace_history,
    load_workspace_records,
    transition_workspace_record,
)

st.set_page_config(
    page_title="Northstar | School OS",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="locked",
)

# Public visitors see fictional preview data; signed-in school workflows use
# the Django API where the corresponding backend feature is implemented.
API_BASE = os.environ.get("NORTHSTAR_API_URL", "").strip().rstrip("/")
try:
    API_BASE = API_BASE or str(st.secrets.get("NORTHSTAR_API_URL", "")).strip().rstrip("/")
except Exception:
    pass

SEED_STUDENTS = [
    {"id":"ST-2401","first_name":"Aisha","last_name":"Khan","grade":"Grade 10","section":"A","email":"aisha@example.edu","attendance":96,"average":91,"status":"active"},
    {"id":"ST-2402","first_name":"Hamza","last_name":"Ahmed","grade":"Grade 9","section":"B","email":"hamza@example.edu","attendance":89,"average":84,"status":"active"},
    {"id":"ST-2403","first_name":"Zara","last_name":"Malik","grade":"Grade 11","section":"A","email":"zara@example.edu","attendance":98,"average":95,"status":"active"},
    {"id":"ST-2404","first_name":"Omar","last_name":"Siddiqui","grade":"Grade 10","section":"C","email":"omar@example.edu","attendance":82,"average":76,"status":"active"},
    {"id":"ST-2405","first_name":"Mariam","last_name":"Ali","grade":"Grade 8","section":"A","email":"mariam@example.edu","attendance":94,"average":88,"status":"active"},
    {"id":"ST-2406","first_name":"Rayyan","last_name":"Shah","grade":"Grade 11","section":"B","email":"rayyan@example.edu","attendance":91,"average":86,"status":"active"},
    {"id":"ST-2407","first_name":"Noor","last_name":"Hussain","grade":"Grade 9","section":"A","email":"noor@example.edu","attendance":79,"average":73,"status":"active"},
    {"id":"ST-2408","first_name":"Ibrahim","last_name":"Qureshi","grade":"Grade 8","section":"B","email":"ibrahim@example.edu","attendance":97,"average":93,"status":"active"},
]
SEED_STAFF = [
    {"Name":"Dr. Sana Farooq","Role":"Head of Mathematics","Department":"Academics","Email":"sana@example.edu","Status":"Active"},
    {"Name":"Mr. Bilal Raza","Role":"Physics Teacher","Department":"Science","Email":"bilal@example.edu","Status":"Active"},
    {"Name":"Ms. Hira Noor","Role":"English Teacher","Department":"Languages","Email":"hira@example.edu","Status":"Active"},
    {"Name":"Mr. Usman Tariq","Role":"Computer Science Teacher","Department":"Technology","Email":"usman@example.edu","Status":"Active"},
    {"Name":"Ms. Areeba Shah","Role":"School Counsellor","Department":"Student Support","Email":"areeba@example.edu","Status":"Active"},
]
MODULES = [
    ("Overview","🧭","Command centre","blue"),
    ("Admissions","📝","Applications & enrolment","violet"),
    ("Students","🎓","Student information system","blue"),
    ("Parents & Guardians","👨‍👩‍👧","Family relationships","pink"),
    ("Family Portal","🏡","Your linked children & school updates","teal"),
    ("Staff & Teachers","👩‍🏫","People & departments","teal"),
    ("Classes & Subjects","📚","Academic structure","amber"),
    ("Timetable","🗓️","Schedules & rooms","violet"),
    ("Attendance","✓","Daily registers","teal"),
    ("Exams & Gradebook","✏️","Assessment & results","pink"),
    ("Report Cards","📄","Learner progress summaries","blue"),
    ("Learning Space","✦","Student learning dashboard","violet"),
    ("Assignments & Homework","✎","Tasks, submissions & feedback","teal"),
    ("Fees & Finance","💳","Billing & collections","amber"),
    ("Library","📖","Books & circulation","blue"),
    ("Transport","🚌","Routes & vehicles","teal"),
    ("Communications","✉️","Messages & notices","violet"),
    ("Community Learning Hub","🌱","Free learning & family resources","teal"),
    ("Events & Calendar","🎉","School life","pink"),
    ("Reports & Analytics","📊","Insights & exports","amber"),
    ("HR & Payroll","🧑‍💼","Staff operations","blue"),
    ("Facilities","🏫","Campus operations","teal"),
    ("Inventory","📦","Stock & supplies","amber"),
    ("Procurement","🧾","Purchasing & suppliers","violet"),
    ("Visitor Management","🪪","Reception & visitor log","blue"),
    ("Settings","⚙️","School configuration","violet"),
]

# Small, topic-specific thumbnails keep the sidebar visual without making it noisy.
NAV_PHOTOS = {
    "Overview": "photo-1580582932707-520aed937b7b",
    "Admissions": "photo-1509062522246-3755977927d7",
    "Students": "photo-1427504494785-3a9ca7044f45",
    "Parents & Guardians": "photo-1472162072942-cd5147eb3902",
    "Family Portal": "photo-1511895426328-dc8714191300",
    "Staff & Teachers": "photo-1503676260728-1c00da094a0b",
    "Classes & Subjects": "photo-1498243691581-b145c3f54a5a",
    "Timetable": "photo-1506784983877-45594efa4cbe",
    "Attendance": "photo-1509062522246-3755977927d7",
    "Exams & Gradebook": "photo-1434030216411-0b793f4b4173",
    "Report Cards": "photo-1523050854058-8df90110c9f1",
    "Learning Space": "photo-1509062522246-3755977927d7",
    "Assignments & Homework": "photo-1434030216411-0b793f4b4173",
    "Fees & Finance": "photo-1554224155-6726b3ff858f",
    "Library": "photo-1507842217343-583bb7270b66",
    "Transport": "photo-1544620347-c4fd4a3d5957",
    "Communications": "photo-1529390079861-591de354faf5",
    "Community Learning Hub": "photo-1529390079861-591de354faf5",
    "Events & Calendar": "photo-1461896836934-ffe607ba8211",
    "Reports & Analytics": "photo-1460925895917-afdab827c52f",
    "HR & Payroll": "photo-1521737711867-e3b97375f902",
    "Facilities": "photo-1562774053-701939374585",
    "Inventory": "photo-1587654780291-39c9404d746b",
    "Procurement": "photo-1454165804606-c3d57bc86b40",
    "Visitor Management": "photo-1497366754035-f200968a6e72",
    "Settings": "photo-1497366811353-6870744d04b2",
    "Sign in": "photo-1562774053-701939374585",
    "Register School": "photo-1580582932707-520aed937b7b",
}

MODULE_HEROES = [
    (("admission", "enrolment"), "photo-1509062522246-3755977927d7", "A welcoming start to every learner journey"),
    (("student", "learner"), "photo-1427504494785-3a9ca7044f45", "Every learner, supported to thrive"),
    (("parent", "guardian", "family"), "photo-1472162072942-cd5147eb3902", "Stronger school and family partnerships"),
    (("staff", "teacher", "people", "hr"), "photo-1503676260728-1c00da094a0b", "The people who make learning possible"),
    (("class", "subject", "academic"), "photo-1498243691581-b145c3f54a5a", "Bright spaces for deeper learning"),
    (("timetable", "schedule"), "photo-1506784983877-45594efa4cbe", "A well-organised day for every class"),
    (("attendance",), "photo-1509062522246-3755977927d7", "Every school day counts"),
    (("exam", "gradebook", "assessment", "report"), "photo-1434030216411-0b793f4b4173", "Recognising progress and achievement"),
    (("learning", "assignment", "homework"), "photo-1509062522246-3755977927d7", "Curiosity turns into lifelong learning"),
    (("fee", "finance", "payroll"), "photo-1554224155-6726b3ff858f", "Clear, accountable school operations"),
    (("library",), "photo-1507842217343-583bb7270b66", "A world of ideas, ready to explore"),
    (("transport",), "photo-1544620347-c4fd4a3d5957", "Safer, more coordinated journeys"),
    (("communication", "message"), "photo-1529390079861-591de354faf5", "Keeping the whole school connected"),
    (("community", "event", "calendar"), "photo-1461896836934-ffe607ba8211", "Making room for school life"),
    (("analytics",), "photo-1460925895917-afdab827c52f", "Turning school information into insight"),
    (("facility", "campus", "school"), "photo-1562774053-701939374585", "A campus where everyone belongs"),
    (("inventory", "procurement"), "photo-1587654780291-39c9404d746b", "Every resource in the right place"),
    (("visitor", "setting", "register"), "photo-1497366754035-f200968a6e72", "A thoughtful welcome at every door"),
]


MODULE_SUPPORTING_PHOTOS = {
    "Overview": (("photo-1562774053-701939374585", "A welcoming campus"), ("photo-1507842217343-583bb7270b66", "A place to discover")),
    "Admissions": (("photo-1523050854058-8df90110c9f1", "New beginnings"), ("photo-1517486808906-6ca8b3f04846", "Every learner welcomed")),
    "Students": (("photo-1427504494785-3a9ca7044f45", "Learners in action"), ("photo-1523240795612-9a054b0db644", "Student life")),
    "Parents & Guardians": (("photo-1511895426328-dc8714191300", "Family connections"), ("photo-1511632765486-a01980e01a18", "Growing together")),
    "Family Portal": (("photo-1529390079861-591de354faf5", "Family partnership"), ("photo-1511988617509-a57c8a288659", "Shared milestones")),
    "Staff & Teachers": (("photo-1503676260728-1c00da094a0b", "Teaching in action"), ("photo-1521737711867-e3b97375f902", "The people behind learning")),
    "Classes & Subjects": (("photo-1498243691581-b145c3f54a5a", "Explore new ideas"), ("photo-1588072432836-e10032774350", "Focused study")),
    "Timetable": (("photo-1506784983877-45594efa4cbe", "A well-planned day"), ("photo-1434626881859-194d67b2b86f", "Time for every class")),
    "Attendance": (("photo-1509062522246-3755977927d7", "Every day matters"), ("photo-1560785496-3c9d27877182", "Ready to learn")),
    "Exams & Gradebook": (("photo-1434030216411-0b793f4b4173", "Progress and achievement"), ("photo-1453738773917-9c3eff1db985", "Assessment with purpose")),
    "Report Cards": (("photo-1523050854058-8df90110c9f1", "Celebrating progress"), ("photo-1509062522246-3755977927d7", "Learning milestones")),
    "Learning Space": (("photo-1516321318423-f06f85e504b3", "Digital discovery"), ("photo-1497633762265-9d179a990aa6", "Ideas take shape")),
    "Assignments & Homework": (("photo-1513258496099-48168024aec0", "Independent learning"), ("photo-1516321318423-f06f85e504b3", "Work and feedback")),
    "Fees & Finance": (("photo-1554224155-6726b3ff858f", "Clear school finances"), ("photo-1454165804606-c3d57bc86b40", "Planning with confidence")),
    "Library": (("photo-1507842217343-583bb7270b66", "Stories and discovery"), ("photo-1497633762265-9d179a990aa6", "A world of knowledge")),
    "Transport": (("photo-1544620347-c4fd4a3d5957", "Journeys to school"), ("photo-1570125909232-eb263c188f7e", "Safer school travel")),
    "Communications": (("photo-1553877522-43269d4ea984", "Keeping everyone connected"), ("photo-1521791136064-7986c2920216", "Clear conversations")),
    "Community Learning Hub": (("photo-1529390079861-591de354faf5", "Learning beyond class"), ("photo-1517486808906-6ca8b3f04846", "Community in action")),
    "Events & Calendar": (("photo-1461896836934-ffe607ba8211", "Moments worth sharing"), ("photo-1492684223066-81342ee5ff30", "A calendar full of life")),
    "Reports & Analytics": (("photo-1460925895917-afdab827c52f", "Insight at a glance"), ("photo-1551288049-bebda4e38f71", "Data for decisions")),
    "HR & Payroll": (("photo-1521737711867-e3b97375f902", "People operations"), ("photo-1551836022-d5d88e9218df", "Teams that thrive")),
    "Facilities": (("photo-1562774053-701939374585", "Campus spaces"), ("photo-1497366811353-6870744d04b2", "Places that work")),
    "Inventory": (("photo-1587654780291-39c9404d746b", "Resources in order"), ("photo-1581091226825-a6a2a5aee158", "Ready for every lesson")),
    "Procurement": (("photo-1454165804606-c3d57bc86b40", "Thoughtful purchasing"), ("photo-1556761175-b413da4baf72", "Working with suppliers")),
    "Visitor Management": (("photo-1497366754035-f200968a6e72", "A warm welcome"), ("photo-1560250097-0b93528c311a", "A secure front office")),
    "Settings": (("photo-1497366811353-6870744d04b2", "Your school workspace"), ("photo-1521737711867-e3b97375f902", "Built around your team")),
}

if "demo_students" not in st.session_state:
    st.session_state.demo_students = pd.DataFrame(SEED_STUDENTS)
if "demo_attendance" not in st.session_state:
    st.session_state.demo_attendance = {}
if "demo_notices" not in st.session_state:
    st.session_state.demo_notices = [
        {"title":"Mid-year assessment window","body":"Assessment schedules are being finalised by the academic office.","category":"Academics","date":"Today"},
        {"title":"Inter-house science showcase","body":"Project registration is open for middle and senior school.","category":"Events","date":"Yesterday"},
        {"title":"Family–teacher conferences","body":"Families will be able to select meeting slots from the parent portal.","category":"Community","date":"2 days ago"},
    ]
if "api_token" not in st.session_state:
    st.session_state.api_token = ""
if "api_user" not in st.session_state:
    st.session_state.api_user = ""
if "api_schools" not in st.session_state:
    st.session_state.api_schools = []
if "active_school" not in st.session_state:
    st.session_state.active_school = None

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');
:root{--ink:#17233c;--muted:#71809a;--line:#e8edf5;--blue:#526cf2;--violet:#8a63e8;--teal:#20a994;--pink:#dc6b9c;--amber:#d99a37;}
html,body,[class*="css"]{font-family:'DM Sans',sans-serif}
.stApp{background:linear-gradient(135deg,#f6f8ff 0%,#f8f7fc 54%,#f4faf9 100%);color:var(--ink)}
.block-container{max-width:1580px;padding-top:1.5rem;padding-bottom:3rem}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#17233d 0%,#202e4b 100%);border-right:1px solid #2b3a5a}
[data-testid="stSidebar"] *{color:#edf2ff}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#aebbd2}
[data-testid="stSidebar"] hr{border-color:#354563}
h1,h2,h3{font-family:'Manrope',sans-serif;letter-spacing:-.035em;color:#17233c}
h1{font-size:2rem!important;font-weight:800!important}
h2{font-size:1.35rem!important;font-weight:800!important}
h3{font-size:1.05rem!important;font-weight:750!important}
.hero{padding:1.45rem 1.65rem;border-radius:22px;background:linear-gradient(115deg,#fff 0%,#eef2ff 55%,#f7efff 100%);border:1px solid #e7eafa;box-shadow:0 14px 38px rgba(35,51,95,.06);margin-bottom:1.25rem}
.kicker{font-size:.72rem;letter-spacing:.15em;text-transform:uppercase;font-weight:800;color:#6475d8}
.hero-title{font:800 2rem 'Manrope',sans-serif;letter-spacing:-.05em;color:#17233c;margin:.25rem 0}
.hero-sub{color:#71809a;font-size:.92rem}
.metric{border:1px solid #e9edf5;border-radius:18px;padding:1rem 1.05rem;background:#fff;box-shadow:0 8px 25px rgba(32,49,91,.045);min-height:122px}
.metric-label{font-size:.78rem;font-weight:700;color:#7b879c}
.metric-value{font:800 1.85rem 'Manrope',sans-serif;color:#1a2945;margin:.22rem 0}
.metric-note{font-size:.75rem;color:#8b97aa}
.metric-icon{font-size:1.2rem;margin-bottom:.25rem}
.panel{background:#fff;border:1px solid #e8edf5;border-radius:18px;padding:1.05rem 1.15rem;box-shadow:0 7px 22px rgba(32,49,91,.035)}
.module-card{background:#fff;border:1px solid #e8edf5;border-radius:17px;padding:1rem;min-height:122px;box-shadow:0 7px 20px rgba(32,49,91,.035)}
.module-icon{font-size:1.45rem;margin-bottom:.45rem}
.module-title{font:750 .96rem 'Manrope',sans-serif;color:#1b2943}
.module-sub{font-size:.75rem;color:#8390a5;margin-top:.2rem}
.tag{display:inline-block;padding:.25rem .6rem;border-radius:99px;font-size:.7rem;font-weight:800}
.tag-blue{background:#edf0ff;color:#5368df}.tag-violet{background:#f2edff;color:#8059d5}.tag-teal{background:#e7f8f4;color:#168c7c}.tag-pink{background:#fff0f5;color:#c45182}.tag-amber{background:#fff6e6;color:#a8751d}
.stButton>button,.stDownloadButton>button{border-radius:11px;font-weight:700;border:1px solid #e2e8f2}
.stButton>button[kind="primary"]{background:linear-gradient(100deg,#526cf2,#8061e8);border:0}
div[data-testid="stDataFrame"]{border:1px solid #e8edf5;border-radius:14px;overflow:hidden}
div[data-testid="stMetric"]{background:#fff;border:1px solid #e8edf5;border-radius:15px;padding:1rem}
.stTabs [data-baseweb="tab-list"]{gap:8px}
.stTabs [data-baseweb="tab"]{border-radius:10px;padding:.55rem .9rem;background:#f0f3fa}
.stTabs [aria-selected="true"]{background:#e9edff!important;color:#4d62db!important}
input,textarea,[data-baseweb="select"]{border-radius:10px!important}
.small-muted{font-size:.78rem;color:#8290a5}
[data-testid="stSidebar"]{min-width:285px}
[data-testid="stSidebar"] .block-container{padding-top:1.1rem}
[data-testid="stSidebar"] .stButton{margin:.18rem 0}
[data-testid="stSidebar"] .stButton>button{min-height:3rem;padding:.62rem .85rem;border-radius:12px;text-align:left;font-weight:650;letter-spacing:.005em;transition:all .18s ease}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]{background:rgba(255,255,255,.055);border:1px solid rgba(220,230,255,.10);color:#eaf0ff}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]:hover{background:rgba(255,255,255,.13);border-color:rgba(190,205,255,.34);color:#fff}
[data-testid="stSidebar"] .stButton>button[kind="primary"]{background:linear-gradient(105deg,#6278ff,#8b68ed);border:1px solid rgba(255,255,255,.2);color:#fff;box-shadow:0 7px 18px rgba(74,92,210,.26)}
.sidebar-section{font-size:.68rem;font-weight:850;letter-spacing:.14em;text-transform:uppercase;color:#91a4c7;margin:1.15rem .25rem .42rem}
.sidebar-brand{font:800 1.38rem 'Manrope',sans-serif;letter-spacing:-.045em;color:#fff}
.sidebar-sub{font-size:.66rem;letter-spacing:.16em;font-weight:800;color:#9badd0;margin-top:.15rem}
.topline{display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:.35rem 0 .8rem;color:#7887a0;font-size:.8rem}
.role-pill{display:inline-block;border-radius:99px;padding:.3rem .7rem;background:#edf0ff;color:#5266dc;font-size:.7rem;font-weight:800;letter-spacing:.04em;text-transform:uppercase}
.hero{padding:1.7rem 1.9rem;border-radius:24px;background:linear-gradient(115deg,#fff 0%,#edf1ff 52%,#f8efff 100%);border:1px solid #e5eafa;box-shadow:0 15px 42px rgba(35,51,95,.07);margin-bottom:1.35rem}
.metric{min-height:142px;padding:1.15rem 1.2rem;border-radius:20px;transition:transform .18s ease,box-shadow .18s ease}
.metric:hover,.module-card:hover{transform:translateY(-2px);box-shadow:0 14px 30px rgba(32,49,91,.09)}
.module-card{min-height:148px;padding:1.15rem;border-radius:19px;transition:transform .18s ease,box-shadow .18s ease}
.panel{border-radius:20px}
.stButton>button,.stDownloadButton>button{min-height:2.7rem}
@media(max-width:800px){.block-container{padding-left:1rem;padding-right:1rem}.hero{padding:1.2rem}.hero-title{font-size:1.55rem}}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stMainBlockContainer"]{background-color:#f6f8fc!important}
header[data-testid="stHeader"]{background:rgba(246,248,252,.94)!important}
[data-testid="stSidebar"],[data-testid="stSidebar"]>div:first-child{background:linear-gradient(180deg,#17233d 0%,#202e4b 100%)!important}
[data-testid="stSidebarCollapsedControl"],[data-testid="stSidebarCollapseButton"]{background:#202e4b!important;color:#fff!important;border:1px solid #52658b!important;border-radius:0 12px 12px 0!important}
[data-testid="stSidebarCollapsedControl"] svg,[data-testid="stSidebarCollapseButton"] svg{fill:#fff!important;color:#fff!important}
[data-testid="stMainBlockContainer"]{max-width:1640px!important;padding-top:1.05rem!important}
.northstar-masthead{display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:.8rem 1.1rem;margin:.15rem 0 1rem;border:1px solid #e5eaf3;border-radius:17px;background:linear-gradient(105deg,#fff 0%,#f0f3ff 68%,#f4efff 100%);box-shadow:0 8px 24px rgba(32,49,91,.045)}
.northstar-wordmark{font:800 1.12rem 'Manrope',sans-serif;letter-spacing:-.045em;color:#1d2c4a}
.northstar-wordmark span{display:inline-flex;align-items:center;justify-content:center;width:2rem;height:2rem;margin-right:.55rem;border-radius:10px;background:linear-gradient(135deg,#536cf2,#8a63e8);color:#fff}
.northstar-tagline{font-size:.72rem;color:#7a879c;margin-left:.2rem}
.northstar-school{font-size:.78rem;font-weight:700;color:#596780;text-align:right}
[data-testid="stMain"] .stForm{padding:1rem;border:1px solid #e8edf5;border-radius:16px;background:#fff}
[data-testid="stMain"] .stExpander{border:1px solid #e8edf5;border-radius:14px;background:#fff}

/* Northstar school-friendly colour system and action-first surfaces */
:root{--ns-indigo:#5865e8;--ns-violet:#8b5cf6;--ns-teal:#0f9f91;--ns-coral:#ed7185;--ns-amber:#d99728;--ns-sky:#3998d5;--ns-ink:#1b2945;--ns-muted:#74819a;}
.stApp{background:radial-gradient(circle at 8% 0%,rgba(88,101,232,.09),transparent 28%),radial-gradient(circle at 92% 12%,rgba(15,159,145,.08),transparent 25%),linear-gradient(135deg,#f7f8ff 0%,#fbf8ff 52%,#f3fbf9 100%);}
.hero{background:linear-gradient(112deg,#fff 0%,#edf1ff 38%,#f5edff 70%,#e9fbf6 100%);border-color:#e2e8fa;}
.metric{border-top:3px solid var(--ns-indigo);}
.module-card{position:relative;overflow:hidden;border-top:4px solid transparent;background:linear-gradient(145deg,#fff 0%,#fbfcff 100%);}
.module-card.module-blue{border-top-color:var(--ns-indigo);background:linear-gradient(145deg,#fff 0%,#f0f2ff 100%);}
.module-card.module-violet{border-top-color:var(--ns-violet);background:linear-gradient(145deg,#fff 0%,#f6f0ff 100%);}
.module-card.module-teal{border-top-color:var(--ns-teal);background:linear-gradient(145deg,#fff 0%,#edfbf8 100%);}
.module-card.module-pink{border-top-color:var(--ns-coral);background:linear-gradient(145deg,#fff 0%,#fff1f4 100%);}
.module-card.module-amber{border-top-color:var(--ns-amber);background:linear-gradient(145deg,#fff 0%,#fff8e9 100%);}
.action-panel{height:100%;padding:1rem 1.05rem;border:1px solid #e5eaf5;border-radius:17px;background:linear-gradient(145deg,#fff 0%,#f7f8ff 100%);box-shadow:0 7px 20px rgba(32,49,91,.04);}
.action-panel .action-kicker{font-size:.68rem;font-weight:850;letter-spacing:.12em;text-transform:uppercase;color:#7784a0;}
.action-panel .action-title{font:750 1rem 'Manrope',sans-serif;color:#1b2945;margin:.35rem 0;}
.next-step-panel{padding:1.15rem 1.25rem;border:1px solid #e3e8f4;border-radius:18px;background:linear-gradient(110deg,#fff 0%,#f0f3ff 52%,#eefaf7 100%);box-shadow:0 8px 24px rgba(32,49,91,.04);}
.next-step-panel p{color:#6f7d96;margin:.4rem 0 0;line-height:1.65;}
.stButton>button[kind="primary"]{background:linear-gradient(105deg,var(--ns-indigo),var(--ns-violet));}
.stTabs [aria-selected="true"]{background:#ecefff!important;color:#4d5fd5!important;}


/* Northstar interface refresh */
:root{--ns-ink:#1d2b45;--ns-muted:#718099;--ns-line:#e5eaf2;--ns-primary:#5364df;--ns-canvas:#f5f7fb;}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:var(--ns-canvas)!important;color:var(--ns-ink)!important;}
[data-testid="stMainBlockContainer"]{max-width:1500px!important;padding-top:1.35rem!important;}
[data-testid="stSidebar"],[data-testid="stSidebar"]>div:first-child{background:#fff!important;border-right:1px solid #e6eaf2!important;}
[data-testid="stSidebar"] *{color:#293750;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#738099;}
[data-testid="stSidebar"] hr{border-color:#e9edf4;}
[data-testid="stSidebar"] .sidebar-brand{color:#1d2b45;font-size:1.3rem;letter-spacing:-.05em;}
[data-testid="stSidebar"] .sidebar-sub{color:#8792a7;font-size:.62rem;letter-spacing:.15em;}
[data-testid="stSidebar"] .sidebar-section{color:#8a95a9;margin:1.05rem .3rem .35rem;font-size:.64rem;letter-spacing:.12em;}
[data-testid="stSidebar"] .stButton>button{min-height:2.55rem;padding:.48rem .72rem;border-radius:10px;text-align:left;font-size:.84rem;font-weight:650;box-shadow:none;}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]{background:transparent;border:1px solid transparent;color:#4e5d75;}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]:hover{background:#f5f7fc;border-color:#e8ecf5;color:#273650;}
[data-testid="stSidebar"] .stButton>button[kind="primary"]{background:#eef1ff;border:1px solid #e0e5ff;border-left:3px solid #5364df;color:#394bc2;box-shadow:none;}
[data-testid="stSidebarCollapsedControl"],[data-testid="stSidebarCollapseButton"]{background:#fff!important;color:#42516a!important;border:1px solid #e3e8f1!important;border-radius:0 10px 10px 0!important;}
[data-testid="stSidebarCollapsedControl"] svg,[data-testid="stSidebarCollapseButton"] svg{fill:#42516a!important;color:#42516a!important;}
.northstar-masthead{padding:.75rem 1.05rem;margin:.1rem 0 1.15rem;border:1px solid #e5eaf2;border-radius:14px;background:#fff;box-shadow:0 2px 8px rgba(26,42,72,.025);}
.northstar-wordmark{font-size:1.05rem;color:#1d2b45;}
.northstar-wordmark span{width:1.85rem;height:1.85rem;border-radius:8px;background:#5364df;}
.northstar-tagline{font-size:.69rem;color:#8792a7;}
.northstar-school{font-size:.76rem;color:#56647b;}
.topline{font-size:.74rem;color:#8490a4;padding:.1rem 0 .55rem;}
.hero{padding:1.35rem 1.55rem;border-radius:16px;background:#fff;border:1px solid #e5eaf2;box-shadow:0 3px 12px rgba(26,42,72,.025);}
.hero-title{font-size:1.8rem;color:#1d2b45;}
.hero-sub{color:#748198;}
.metric{min-height:118px;padding:1rem 1.05rem;border:1px solid #e5eaf2;border-top:2px solid #dce2fb;border-radius:14px;box-shadow:none;background:#fff;}
.metric:hover,.module-card:hover{transform:translateY(-1px);box-shadow:0 7px 18px rgba(26,42,72,.06);}
.metric-value{font-size:1.65rem;}
.panel,.module-card,.action-panel,.next-step-panel{border:1px solid #e5eaf2;border-radius:14px;box-shadow:none;background:#fff;}
.module-card{min-height:120px;padding:1rem;}
.next-step-panel{background:#fff;}
.stButton>button,.stDownloadButton>button{border-radius:9px;min-height:2.55rem;}
.stButton>button[kind="primary"]{background:#5364df;border:1px solid #5364df;box-shadow:none;}
.stButton>button[kind="primary"]:hover{background:#4454ce;border-color:#4454ce;}
.stTabs [data-baseweb="tab-list"]{gap:5px;border-bottom:1px solid #e7ebf3;}
.stTabs [data-baseweb="tab"]{background:transparent;border-radius:8px 8px 0 0;color:#65728a;}
.stTabs [aria-selected="true"]{background:#eef1ff!important;color:#4354c8!important;}
[data-testid="stDataFrame"]{border:1px solid #e5eaf2;border-radius:12px;overflow:hidden;}
[data-testid="stMain"] .stForm{border:1px solid #e5eaf2;border-radius:13px;box-shadow:none;}
[data-testid="stMain"] .stExpander{border:1px solid #e5eaf2;border-radius:12px;background:#fff;}
@media(max-width:800px){[data-testid="stMainBlockContainer"]{padding-left:.85rem;padding-right:.85rem}.northstar-masthead{align-items:flex-start}.northstar-school{text-align:left}.hero{padding:1rem}.hero-title{font-size:1.45rem!important}}


/* Northstar institutional workspace refinement */
:root{--ns-ink:#202d46;--ns-muted:#71809a;--ns-line:#e5eaf2;--ns-primary:#4f63d9;--ns-accent:#159b8b;--ns-surface:#fff;--ns-canvas:#f4f6fb;}
[data-testid="stSidebar"]{width:304px!important;min-width:304px!important;border-right:1px solid #e4e9f1!important;box-shadow:5px 0 24px rgba(26,42,75,.025);}
[data-testid="stSidebar"]>div:first-child{padding-top:1rem!important;}
[data-testid="stSidebar"] .sidebar-brand{font-size:1.38rem!important;color:#202d46!important;}
[data-testid="stSidebar"] .sidebar-sub{font-size:.61rem!important;letter-spacing:.18em!important;color:#8994a8!important;}
[data-testid="stSidebar"] .sidebar-section{margin:1.18rem .45rem .38rem!important;color:#8792a6!important;font-size:.62rem!important;letter-spacing:.14em!important;}
[data-testid="stSidebar"] .stButton>button{min-height:2.45rem!important;padding:.48rem .78rem!important;border-radius:11px!important;font-size:.83rem!important;transition:background .16s ease,border-color .16s ease,transform .16s ease!important;}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]{background:transparent!important;border:1px solid transparent!important;color:#4b5b75!important;}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]:hover{background:#f3f6fc!important;border-color:#e7ecf5!important;transform:translateX(2px);}
[data-testid="stSidebar"] .stButton>button[kind="primary"]{background:#edf1ff!important;border:1px solid #e0e6ff!important;border-left:3px solid var(--ns-primary)!important;color:#3c4fbd!important;font-weight:750!important;box-shadow:none!important;}
[data-testid="stSidebar"] [data-testid="stTextInput"] input{background:#f7f9fc!important;border:1px solid #e7ebf2!important;font-size:.84rem!important;}
[data-testid="stMainBlockContainer"]{max-width:1540px!important;padding-top:1.2rem!important;}
.northstar-masthead{border-radius:18px!important;padding:.9rem 1.2rem!important;background:#fff!important;border:1px solid #e7ebf2!important;box-shadow:0 5px 20px rgba(25,43,76,.035)!important;}
.hero{border-radius:22px!important;box-shadow:0 8px 26px rgba(30,48,82,.045)!important;}
.metric,.panel,.module-card{box-shadow:0 5px 18px rgba(30,48,82,.035)!important;border-color:#e7ebf2!important;}
.metric{border-top:3px solid #5368df!important;}
.stTabs [data-baseweb="tab-list"]{gap:7px!important;border-bottom:1px solid #e6eaf2!important;padding-bottom:.25rem!important;}
.stTabs [data-baseweb="tab"]{background:transparent!important;border-radius:10px 10px 0 0!important;padding:.65rem .9rem!important;color:#66748b!important;font-weight:650!important;}
.stTabs [aria-selected="true"]{background:#edf1ff!important;color:#4257c7!important;border-bottom:2px solid #5368df!important;}
[data-testid="stMain"] .stForm{border-radius:16px!important;border:1px solid #e5eaf2!important;box-shadow:0 4px 16px rgba(30,48,82,.025)!important;}
[data-testid="stDataFrame"]{border-radius:13px!important;border:1px solid #e5eaf2!important;}
.stButton>button,.stDownloadButton>button{border-radius:10px!important;font-weight:700!important;}
.stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{background:linear-gradient(105deg,#5368df,#6f63d9)!important;border:0!important;color:#fff!important;}
@media(max-width:800px){[data-testid="stSidebar"]{width:100%!important;min-width:0!important}.northstar-masthead{align-items:flex-start!important;flex-direction:column!important}.northstar-school{text-align:left!important}.hero{padding:1.2rem!important}.hero-title{font-size:1.55rem!important}}


/* Northstar colour-forward identity: restrained, accessible colour with clear hierarchy */
:root{
  --ns-navy:#182544;
  --ns-indigo:#5368e8;
  --ns-violet:#8759d9;
  --ns-teal:#0e9f91;
  --ns-coral:#e86d86;
  --ns-amber:#d7962b;
  --ns-sky:#3298ce;
  --ns-canvas:#f3f6fc;
}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{
  background:
    radial-gradient(ellipse at 8% 0%,rgba(83,104,232,.11),transparent 30%),
    radial-gradient(ellipse at 94% 10%,rgba(14,159,145,.10),transparent 26%),
    linear-gradient(135deg,#f4f7ff 0%,#f8f5ff 52%,#effaf7 100%)!important;
}
[data-testid="stSidebar"],[data-testid="stSidebar"]>div:first-child{
  background:linear-gradient(165deg,#172440 0%,#202f55 54%,#283c68 100%)!important;
  border-right:1px solid #33466e!important;
}
[data-testid="stSidebar"] *{color:#edf2ff!important}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#b6c3dc!important}
[data-testid="stSidebar"] .sidebar-brand{color:#fff!important}
[data-testid="stSidebar"] .sidebar-sub{color:#a9b9d8!important}
[data-testid="stSidebar"] .sidebar-section{color:#91a8d2!important}
[data-testid="stSidebar"] hr{border-color:rgba(208,220,255,.18)!important}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]{
  background:rgba(255,255,255,.055)!important;
  border:1px solid rgba(220,231,255,.08)!important;
  color:#e8efff!important;
}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]:hover{
  background:rgba(255,255,255,.13)!important;
  border-color:rgba(198,214,255,.28)!important;
}
[data-testid="stSidebar"] .stButton>button[kind="primary"]{
  background:linear-gradient(100deg,#586fe9,#8660db)!important;
  border:1px solid rgba(255,255,255,.18)!important;
  border-left:3px solid #72e0ce!important;
  color:#fff!important;
  box-shadow:0 8px 20px rgba(9,17,44,.22)!important;
}
[data-testid="stSidebar"] [data-testid="stTextInput"] input{
  background:rgba(255,255,255,.10)!important;
  border:1px solid rgba(220,231,255,.16)!important;
  color:#fff!important;
}
[data-testid="stSidebar"] [data-testid="stTextInput"] input::placeholder{color:#b4c0d8!important}
.northstar-masthead{
  background:linear-gradient(105deg,#fff 0%,#eef1ff 48%,#f4edff 76%,#e9f9f5 100%)!important;
  border:1px solid #e0e6f4!important;
  box-shadow:0 9px 26px rgba(39,54,99,.055)!important;
}
.northstar-wordmark span{background:linear-gradient(135deg,#5368e8,#8759d9)!important}
.hero{
  background:linear-gradient(112deg,#fff 0%,#edf1ff 40%,#f5efff 72%,#e9faf6 100%)!important;
  border:1px solid #e1e7f5!important;
  box-shadow:0 12px 32px rgba(43,58,103,.065)!important;
}
.kicker{color:#5868d8!important}
.metric{
  border:1px solid #e4e9f4!important;
  border-top:4px solid var(--ns-indigo)!important;
  background:linear-gradient(145deg,#fff 0%,#f6f7ff 100%)!important;
  box-shadow:0 8px 22px rgba(35,51,92,.055)!important;
}
[data-testid="stHorizontalBlock"]>[data-testid="column"]:nth-child(2) .metric{
  border-top-color:var(--ns-violet)!important;
  background:linear-gradient(145deg,#fff 0%,#f8f3ff 100%)!important;
}
[data-testid="stHorizontalBlock"]>[data-testid="column"]:nth-child(3) .metric{
  border-top-color:var(--ns-teal)!important;
  background:linear-gradient(145deg,#fff 0%,#effbf8 100%)!important;
}
[data-testid="stHorizontalBlock"]>[data-testid="column"]:nth-child(4) .metric{
  border-top-color:var(--ns-amber)!important;
  background:linear-gradient(145deg,#fff 0%,#fff8eb 100%)!important;
}
.module-card.module-blue{border-top:4px solid var(--ns-indigo)!important;background:linear-gradient(145deg,#fff,#eff2ff)!important}
.module-card.module-violet{border-top:4px solid var(--ns-violet)!important;background:linear-gradient(145deg,#fff,#f6efff)!important}
.module-card.module-teal{border-top:4px solid var(--ns-teal)!important;background:linear-gradient(145deg,#fff,#eaf9f5)!important}
.module-card.module-pink{border-top:4px solid var(--ns-coral)!important;background:linear-gradient(145deg,#fff,#fff0f3)!important}
.module-card.module-amber{border-top:4px solid var(--ns-amber)!important;background:linear-gradient(145deg,#fff,#fff7e8)!important}
.action-panel{background:linear-gradient(145deg,#fff,#f1f4ff)!important;border-color:#e2e8f5!important}
.next-step-panel{background:linear-gradient(110deg,#fff,#eef1ff 55%,#eaf9f5)!important;border-color:#dfe7f4!important}
.stTabs [data-baseweb="tab"]{background:#edf0f8!important}
.stTabs [aria-selected="true"]{background:linear-gradient(100deg,#e9edff,#f3eaff)!important;color:#4659d1!important;border-bottom:2px solid #586de5!important}
.stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{
  background:linear-gradient(105deg,#5368e8,#8759d9)!important;
  border:0!important;color:#fff!important;
  box-shadow:0 6px 15px rgba(83,104,232,.18)!important;
}
[data-testid="stMain"] .stForm{
  background:linear-gradient(145deg,#fff 0%,#f8f9ff 100%)!important;
  border:1px solid #e1e7f3!important;
  box-shadow:0 8px 22px rgba(35,51,92,.04)!important;
}
[data-testid="stMain"] .stExpander{
  border:1px solid #e2e8f4!important;
  background:linear-gradient(145deg,#fff,#fafbff)!important;
}
@media(max-width:800px){
  [data-testid="stSidebar"]{width:100%!important;min-width:0!important}
  .northstar-masthead{flex-direction:column!important;align-items:flex-start!important}
  .northstar-school{text-align:left!important}
}


/* Northstar readability and accessible contrast patch */
:root{
  --text-color:#202d46;
  --background-color:#f4f6fb;
  --secondary-background-color:#ffffff;
  --primary-color:#5368e8;
}
[data-testid="stMain"],
[data-testid="stMain"] [data-testid="stMainBlockContainer"]{
  color:#202d46!important;
}
[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3,
[data-testid="stMain"] h4,
[data-testid="stMain"] h5,
[data-testid="stMain"] h6{
  color:#1c2942!important;
}
[data-testid="stMain"] p,
[data-testid="stMain"] li,
[data-testid="stMain"] blockquote,
[data-testid="stMain"] .stCaption,
[data-testid="stMain"] [data-testid="stMarkdownContainer"]{
  color:#34435d;
}
[data-testid="stMain"] label,
[data-testid="stMain"] [data-testid="stWidgetLabel"],
[data-testid="stMain"] [data-testid="stWidgetLabel"] p,
[data-testid="stMain"] [data-testid="stCheckbox"] label,
[data-testid="stMain"] [data-testid="stRadio"] label{
  color:#293750!important;
  opacity:1!important;
}
[data-testid="stMain"] input,
[data-testid="stMain"] textarea,
[data-testid="stMain"] [data-baseweb="select"] input,
[data-testid="stMain"] [data-baseweb="select"] div,
[data-testid="stMain"] [data-baseweb="input"] input{
  color:#202d46!important;
  -webkit-text-fill-color:#202d46!important;
  background-color:#fff!important;
}
[data-testid="stMain"] input::placeholder,
[data-testid="stMain"] textarea::placeholder{
  color:#78859a!important;
  -webkit-text-fill-color:#78859a!important;
  opacity:1!important;
}
[data-testid="stMain"] [data-baseweb="select"] > div,
[data-testid="stMain"] [data-baseweb="input"] > div{
  background:#fff!important;
  border-color:#cbd4e2!important;
}
[data-baseweb="popover"] [role="option"],
[data-baseweb="popover"] [role="option"] *,
[data-baseweb="menu"] *,
[role="listbox"] *{
  color:#263650!important;
}
[data-testid="stMain"] [data-testid="stMetric"],
[data-testid="stMain"] [data-testid="stMetricLabel"],
[data-testid="stMain"] [data-testid="stMetricValue"],
[data-testid="stMain"] [data-testid="stMetricDelta"]{
  color:#202d46!important;
}
[data-testid="stMain"] [data-testid="stExpander"],
[data-testid="stMain"] [data-testid="stExpander"] summary,
[data-testid="stMain"] [data-testid="stExpander"] summary span{
  color:#293750!important;
}
[data-testid="stMain"] [data-testid="stAlert"]{
  border:1px solid #d9e1ee!important;
}
[data-testid="stMain"] [data-testid="stAlert"] p,
[data-testid="stMain"] [data-testid="stAlert"] span{
  color:#263650!important;
}
[data-testid="stMain"] [data-testid="stDataFrame"],
[data-testid="stMain"] [data-testid="stTable"]{
  color:#263650!important;
  background:#fff!important;
  border-color:#dce3ee!important;
}
[data-testid="stMain"] .stTabs [data-baseweb="tab"]{
  color:#46536b!important;
}
[data-testid="stMain"] .stTabs [data-baseweb="tab"][aria-selected="true"]{
  color:#3549bd!important;
}
[data-testid="stMain"] .stButton > button,
[data-testid="stMain"] .stDownloadButton > button,
[data-testid="stMain"] .stFormSubmitButton > button{
  color:#34435d!important;
  border-color:#cbd4e2!important;
}
[data-testid="stMain"] .stButton > button[kind="primary"],
[data-testid="stMain"] .stDownloadButton > button[kind="primary"],
[data-testid="stMain"] .stFormSubmitButton > button[kind="primary"]{
  color:#fff!important;
}
[data-testid="stMain"] a{color:#4058c9!important;text-decoration-thickness:1px;text-underline-offset:2px;}
[data-testid="stMain"] a:hover{color:#293fae!important;}
[data-testid="stMain"] :focus-visible,
[data-testid="stSidebar"] :focus-visible{
  outline:3px solid #f0a83a!important;
  outline-offset:2px!important;
}
[data-testid="stSidebar"]{
  color:#edf2ff!important;
}
[data-testid="stSidebar"] .stButton > button[kind="secondary"]{color:#e8efff!important;}
[data-testid="stSidebar"] .stButton > button[kind="primary"]{color:#fff!important;}
.small-muted,.hero-sub,.metric-note,.module-sub{color:#687791!important;}
.kicker,.action-panel .action-kicker{color:#4e60c9!important;}
@media(prefers-reduced-motion:reduce){
  *,*::before,*::after{scroll-behavior:auto!important;animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important;}
}


.preview-banner{display:flex;align-items:center;gap:.75rem;padding:.85rem .9rem;margin:.65rem 0 .9rem;border:1px solid rgba(132,150,191,.24);border-radius:13px;background:linear-gradient(115deg,#f1f4ff,#f4efff 70%,#eaf9f5);color:#263654}
.preview-banner b{display:block;font-size:.83rem;color:#263654}
.preview-banner small{display:block;margin-top:.12rem;font-size:.7rem;color:#65738d}
.preview-dot{width:.62rem;height:.62rem;flex:0 0 .62rem;border-radius:50%;background:#8a63e8;box-shadow:0 0 0 4px rgba(138,99,232,.13)}
[data-testid="stSidebar"] .stTextInput input{min-height:2.55rem;font-size:.82rem;background:#f7f8fc;border-color:#e4e9f2}
[data-testid="stSidebar"] .sidebar-section{margin:.85rem .25rem .28rem}
[data-testid="stSidebar"] .stButton>button{min-height:2.42rem;padding:.42rem .65rem;font-size:.81rem}

.preview-banner{display:flex;align-items:center;gap:.75rem;padding:.85rem .9rem;margin:.65rem 0 .9rem;border:1px solid #dfe5f2;border-radius:13px;background:linear-gradient(115deg,#f1f4ff,#f4efff 70%,#eaf9f5);color:#263654}.preview-banner b{display:block;font-size:.83rem;color:#263654}.preview-banner small{display:block;margin-top:.12rem;font-size:.7rem;color:#65738d}.preview-dot{width:.62rem;height:.62rem;flex:0 0 .62rem;border-radius:50%;background:#8a63e8;box-shadow:0 0 0 4px rgba(138,99,232,.13)}.workspace-identity{padding:.8rem .85rem;margin:.55rem 0 .85rem;border:1px solid #e7ebf3;border-radius:12px;background:#f8f9fd}.identity-kicker{font-size:.62rem;font-weight:850;letter-spacing:.12em;color:#8a95a9}.identity-name{font-weight:800;color:#263550;margin-top:.25rem;overflow-wrap:anywhere}.identity-meta{font-size:.69rem;color:#75829a;margin-top:.22rem}[data-testid="stSidebar"] .stTextInput input{min-height:2.55rem;font-size:.82rem;background:#f7f8fc;border-color:#e4e9f2}[data-testid="stSidebar"] .sidebar-section{margin:.85rem .25rem .28rem}[data-testid="stSidebar"] .stButton>button{min-height:2.42rem;padding:.42rem .65rem;font-size:.81rem}

.workspace-identity{padding:.8rem .85rem;margin:.55rem 0 .85rem;border:1px solid #e7ebf3;border-radius:12px;background:#f8f9fd}
.identity-kicker{font-size:.62rem;font-weight:850;letter-spacing:.12em;color:#8a95a9}
.identity-name{font-weight:800;color:#263550;margin-top:.25rem;overflow-wrap:anywhere}
.identity-meta{font-size:.69rem;color:#75829a;margin-top:.22rem}
[data-testid="stSidebar"] .stTextInput input{min-height:2.55rem;font-size:.82rem;background:#f7f8fc;border-color:#e4e9f2}
[data-testid="stSidebar"] .sidebar-section{margin:.85rem .25rem .28rem}
[data-testid="stSidebar"] .stButton>button{min-height:2.42rem;padding:.42rem .65rem;font-size:.81rem}

/* High-contrast school identity and navigation */
[data-testid="stSidebar"] .preview-banner{display:flex!important;align-items:center!important;gap:.8rem!important;padding:1rem!important;margin:.7rem 0 1rem!important;border-radius:14px!important;background:linear-gradient(115deg,#344b83 0%,#405a9a 52%,#176f78 100%)!important;border:1px solid rgba(220,235,255,.28)!important;box-shadow:0 8px 22px rgba(9,24,55,.2)!important;color:#fff!important}
[data-testid="stSidebar"] .preview-banner *{color:#fff!important;opacity:1!important}
[data-testid="stSidebar"] .preview-banner b{display:block!important;font-size:.88rem!important;font-weight:800!important;line-height:1.35!important}
[data-testid="stSidebar"] .preview-banner small{display:block!important;margin-top:.22rem!important;font-size:.73rem!important;line-height:1.45!important;color:#e4edff!important}
[data-testid="stSidebar"] .preview-dot{width:.65rem!important;height:.65rem!important;flex:0 0 .65rem!important;border-radius:50%!important;background:#79e0c7!important;box-shadow:0 0 0 5px rgba(121,224,199,.16)!important}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{color:#d2dcef!important;font-size:.74rem!important}
[data-testid="stSidebar"] [data-testid="stTextInput"] input{background:#eaf0fb!important;color:#243653!important;border:1px solid #cbd7ec!important;border-radius:11px!important;min-height:2.75rem!important;font-weight:600!important}
[data-testid="stSidebar"] [data-testid="stTextInput"] input::placeholder{color:#64738f!important;opacity:1!important}
[data-testid="stSidebar"] [data-testid="stTextInput"] label{color:#dce6fa!important}
.northstar-masthead{background:linear-gradient(110deg,#eaf0ff 0%,#f1edff 48%,#e4f7f2 100%)!important;border:1px solid #d9e3f2!important}
.northstar-tagline{color:#52627e!important;font-weight:600!important}.northstar-school{color:#34445f!important}.role-pill{background:#e1eaff!important;color:#3d54b5!important}
/* Responsive polish, keyboard visibility and consistent operational spacing */
.stApp{min-height:100vh}
.block-container{padding-left:clamp(1rem,3vw,2.8rem)!important;padding-right:clamp(1rem,3vw,2.8rem)!important}
.hero{position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;width:230px;height:230px;right:-90px;top:-125px;border-radius:50%;background:linear-gradient(135deg,rgba(82,108,242,.12),rgba(32,169,148,.10));pointer-events:none}
.metric,.panel,.module-card{transition:transform .18s ease,box-shadow .18s ease,border-color .18s ease}
.metric:hover,.module-card:hover{transform:translateY(-2px);box-shadow:0 13px 30px rgba(32,49,91,.09);border-color:#d7e0f2}
.stButton>button:focus-visible,.stDownloadButton>button:focus-visible,input:focus-visible,textarea:focus-visible{outline:3px solid #8a63e8!important;outline-offset:2px!important}
[data-testid="stSidebar"] .stButton>button{white-space:normal!important;line-height:1.3!important}
[data-testid="stSidebar"] .stButton>button[kind="primary"]{background:linear-gradient(100deg,#526cf2,#8061e8)!important;border:1px solid rgba(255,255,255,.24)!important;color:#fff!important;box-shadow:0 5px 15px rgba(82,108,242,.25)!important}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]:hover{transform:translateX(2px)}
[data-testid="stDataFrame"]{max-width:100%}
@media(max-width:760px){
 .block-container{padding-top:1rem!important;padding-bottom:2rem!important}
 .hero{padding:1.15rem!important;border-radius:17px!important}
 .hero-title{font-size:1.55rem!important;line-height:1.2!important}
 .hero-sub{font-size:.84rem!important;line-height:1.55!important}
 .northstar-masthead{gap:.7rem!important;padding:.8rem!important;flex-wrap:wrap!important}
 .northstar-school{text-align:left!important}
 .metric{min-height:104px!important;padding:.8rem!important}
 .metric-value{font-size:1.45rem!important}
}
@media(prefers-reduced-motion:reduce){
 *,*::before,*::after{scroll-behavior:auto!important;transition:none!important;animation:none!important}
}


/* Northstar public experience — school-first visual storytelling */
.ns-public-hero{position:relative;display:grid;grid-template-columns:1.08fr .92fr;gap:1.2rem;align-items:stretch;padding:clamp(1.25rem,3vw,2.5rem);border:1px solid #dce3f4;border-radius:28px;background:linear-gradient(125deg,#fff 0%,#eef0ff 43%,#f5edff 72%,#e6f8f2 100%);box-shadow:0 18px 48px rgba(44,57,112,.09);overflow:hidden;animation:ns-enter .55s ease both}
.ns-public-hero:before{content:"";position:absolute;width:340px;height:340px;border-radius:50%;right:33%;top:-250px;background:rgba(134,103,238,.12);pointer-events:none}
.ns-public-copy{position:relative;z-index:1;display:flex;flex-direction:column;justify-content:center;align-items:flex-start}
.ns-eyebrow{display:inline-flex;align-items:center;gap:.45rem;padding:.38rem .7rem;border:1px solid #d9defc;border-radius:99px;background:rgba(255,255,255,.78);color:#5965d8;font-size:.68rem;font-weight:850;letter-spacing:.12em;text-transform:uppercase}
.ns-public-title{font:850 clamp(2.1rem,4.6vw,4.15rem)/1.03 'Manrope',sans-serif;letter-spacing:-.065em;color:#182645;margin:1rem 0 .85rem}
.ns-public-title span{background:linear-gradient(100deg,#5865e8 0%,#8957e8 55%,#0b9f91 100%);-webkit-background-clip:text;background-clip:text;color:transparent}
.ns-public-lede{max-width:650px;color:#61708c;font-size:1rem;line-height:1.8}
.ns-public-chips{display:flex;gap:.5rem;flex-wrap:wrap;margin-top:1.15rem}
.ns-public-chip{padding:.4rem .7rem;border:1px solid #e0e5f1;border-radius:99px;background:rgba(255,255,255,.74);font-size:.72rem;font-weight:750;color:#53617d}
.ns-public-photo{position:relative;min-height:360px;border-radius:22px;overflow:hidden;box-shadow:0 15px 38px rgba(28,42,80,.18);background:#dfe8f3}
.ns-public-photo>img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transition:transform .8s cubic-bezier(.2,.75,.25,1)}
.ns-public-photo:hover>img{transform:scale(1.055)}
.ns-photo-overlay{position:absolute;inset:0;background:linear-gradient(180deg,rgba(15,28,57,.03) 35%,rgba(15,28,57,.72) 100%)}
.ns-photo-caption{position:absolute;left:1.15rem;right:1.15rem;bottom:1.05rem;color:#fff}
.ns-photo-caption b{font-size:1.02rem}.ns-photo-caption small{display:block;color:#e2e8f7;margin-top:.2rem}
.ns-floating-card{position:absolute;z-index:2;top:1.1rem;left:-.65rem;padding:.75rem .95rem;border:1px solid rgba(255,255,255,.8);border-radius:15px;background:rgba(255,255,255,.92);box-shadow:0 10px 30px rgba(24,38,77,.15);backdrop-filter:blur(12px);animation:ns-float 5s ease-in-out infinite}
.ns-floating-card b{display:block;color:#1b2945;font-size:.86rem}.ns-floating-card small{color:#71809a;font-size:.69rem}
.ns-section-heading{font:800 1.45rem 'Manrope',sans-serif;color:#1b2945;letter-spacing:-.04em;margin:.3rem 0}
.ns-section-sub{color:#78869e;font-size:.85rem;line-height:1.7}
.ns-feature-tile{height:100%;padding:1.05rem;border:1px solid #e4e9f3;border-radius:18px;background:linear-gradient(145deg,#fff,#f8f9ff);transition:transform .2s ease,box-shadow .2s ease,border-color .2s ease}
.ns-feature-tile:hover{transform:translateY(-4px);box-shadow:0 14px 30px rgba(44,57,112,.1);border-color:#cbd4f4}
.ns-feature-icon{display:inline-flex;width:2.35rem;height:2.35rem;align-items:center;justify-content:center;border-radius:12px;background:linear-gradient(135deg,#e9edff,#f1eaff);font-size:1.15rem}
.ns-feature-tile b{display:block;color:#1c2a46;margin:.7rem 0 .25rem}.ns-feature-tile p{color:#76839b;font-size:.78rem;line-height:1.65;margin:0}
.ns-image-strip{display:grid;grid-template-columns:1.2fr 1fr;gap:.8rem}
.ns-image-strip figure{position:relative;height:170px;margin:0;overflow:hidden;border-radius:16px;background:#e5eaf4}
.ns-image-strip img{width:100%;height:100%;object-fit:cover;transition:transform .55s ease}
.ns-image-strip figure:hover img{transform:scale(1.05)}
.ns-image-strip figcaption{position:absolute;left:.8rem;bottom:.7rem;color:#fff;font-size:.74rem;font-weight:800;text-shadow:0 2px 9px rgba(0,0,0,.5)}
@keyframes ns-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
@media(max-width:850px){.ns-public-hero{grid-template-columns:1fr}.ns-public-photo{min-height:270px}.ns-floating-card{left:.7rem}.ns-public-title{font-size:2.5rem}.ns-image-strip{grid-template-columns:1fr 1fr}}
@media(prefers-reduced-motion:reduce){.ns-public-hero,.ns-floating-card,.ns-public-photo>img,.ns-feature-tile,.ns-image-strip img{animation:none!important;transition:none!important}}

/* Keep Streamlit's host/developer toolbar out of the product interface. */
/* Keep Streamlit's native toolbar and sidebar controls available.
   The toolbar's viewer mode is configured in .streamlit/config.toml; do not
   hide stToolbar or stSidebarNav with CSS. */
div[data-testid="stDecoration"]{display:none!important;}
/* Keep Streamlit's header action container available: it hosts the
   sidebar reopen control when the navigation rail is collapsed. */
header [data-testid="stHeaderActionElements"]{
 display:flex!important;
 visibility:visible!important;
 opacity:1!important;
 pointer-events:auto!important;
}
/* Northstar 2.1 — coherent colour, accessible contrast and restrained motion */
:root{--ns-indigo:#5965e8;--ns-violet:#8957e8;--ns-teal:#0b9f91;--ns-coral:#e86d88;--ns-amber:#d9942d;--ns-sky:#319bd0;--ns-ink:#1b2945;--ns-muted:#6d7b95;--ns-line:#e5eaf4;}
html{scroll-behavior:smooth}
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:radial-gradient(ellipse at 7% 2%,rgba(89,101,232,.13),transparent 30%),radial-gradient(ellipse at 95% 8%,rgba(11,159,145,.11),transparent 27%),radial-gradient(ellipse at 68% 96%,rgba(232,109,136,.07),transparent 30%),#f5f7fc!important;}
[data-testid="stSidebar"],[data-testid="stSidebar"]>div:first-child{background:linear-gradient(165deg,#171d3b 0%,#202951 52%,#263b68 100%)!important;border-right:1px solid rgba(166,184,255,.2)!important;}
[data-testid="stSidebar"] *{color:#eef2ff}
[data-testid="stSidebar"] .sidebar-brand{color:#fff!important;font-size:1.35rem;letter-spacing:-.05em}
[data-testid="stSidebar"] .sidebar-sub{color:#aab8e7!important}
[data-testid="stSidebar"] .sidebar-section{color:#aab8ef!important;font-size:.66rem;letter-spacing:.14em;margin-top:1rem}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{color:#c0cbed!important}
[data-testid="stSidebar"] hr{border-color:rgba(204,215,255,.18)!important}
[data-testid="stSidebar"] .workspace-identity{background:linear-gradient(135deg,rgba(111,130,255,.2),rgba(19,179,161,.13))!important;border:1px solid rgba(198,211,255,.2)!important;border-radius:15px!important;}
[data-testid="stSidebar"] .identity-kicker{color:#b9c6f1!important}
[data-testid="stSidebar"] .identity-name{color:#fff!important}
[data-testid="stSidebar"] .identity-meta{color:#d0d9f4!important}
[data-testid="stSidebar"] .stButton>button{color:#e9eeff!important;background:rgba(255,255,255,.045)!important;border:1px solid rgba(220,230,255,.09)!important;border-radius:11px!important;min-height:2.55rem;transition:transform .18s ease,background .18s ease,border-color .18s ease,box-shadow .18s ease;}
[data-testid="stSidebar"] .stButton>button:hover{color:#fff!important;background:rgba(130,151,255,.17)!important;border-color:rgba(184,198,255,.32)!important;transform:translateX(3px);}
[data-testid="stSidebar"] .stButton>button[kind="primary"]{color:#fff!important;background:linear-gradient(105deg,#5968ef,#925be9)!important;border:1px solid rgba(255,255,255,.24)!important;box-shadow:0 7px 20px rgba(20,24,74,.28)!important;}
[data-testid="stMainBlockContainer"]{max-width:1560px!important}
.northstar-masthead{background:linear-gradient(110deg,#fff 0%,#eef0ff 37%,#f4edff 68%,#e7f8f3 100%)!important;background-size:180% 180%!important;animation:ns-gradient-drift 16s ease-in-out infinite alternate;border:1px solid #dfe5f4!important;box-shadow:0 8px 26px rgba(42,57,111,.055)!important;}
.northstar-wordmark span{background:linear-gradient(135deg,var(--ns-indigo),var(--ns-violet),var(--ns-teal))!important}
.hero{position:relative;overflow:hidden;background:linear-gradient(112deg,#fff 0%,#edf0ff 36%,#f5edff 70%,#e8faf5 100%)!important;border:1px solid #dfe5f5!important;box-shadow:0 12px 34px rgba(49,63,125,.07)!important;animation:ns-enter .42s ease both;}
.hero:after{content:"";position:absolute;width:260px;height:260px;right:-110px;top:-155px;border-radius:50%;background:linear-gradient(135deg,rgba(89,101,232,.2),rgba(137,87,232,.12),rgba(11,159,145,.13));pointer-events:none;animation:ns-orbit 13s ease-in-out infinite alternate;}
.metric,.module-card,.panel,.action-panel,.next-step-panel{transition:transform .2s ease,box-shadow .2s ease,border-color .2s ease!important;}
.metric{border-top:3px solid var(--ns-indigo)!important;background:linear-gradient(145deg,#fff,#f7f8ff)!important}
.metric:hover,.module-card:hover,.panel:hover,.action-panel:hover,.next-step-panel:hover{transform:translateY(-3px);box-shadow:0 13px 28px rgba(43,58,119,.105)!important;border-color:#cbd5f4!important;}
.stButton>button,.stDownloadButton>button,.stFormSubmitButton>button{transition:transform .16s ease,box-shadow .16s ease,filter .16s ease!important;}
.stButton>button:hover,.stDownloadButton>button:hover,.stFormSubmitButton>button:hover{transform:translateY(-1px);box-shadow:0 7px 17px rgba(64,78,157,.13)!important;filter:saturate(1.08);}
.stButton>button:active,.stDownloadButton>button:active,.stFormSubmitButton>button:active{transform:scale(.985)}
[data-testid="stMain"] .stButton>button[kind="primary"],[data-testid="stMain"] .stFormSubmitButton>button[kind="primary"]{background:linear-gradient(105deg,#5368e8 0%,#8759dc 58%,#0c9f91 130%)!important;border:0!important;color:#fff!important;box-shadow:0 6px 16px rgba(83,104,232,.2)!important;}
.stTabs [data-baseweb="tab"][aria-selected="true"]{background:#eceeff!important;color:#4c59d3!important}
[data-testid="stProgress"]>div>div>div{background:linear-gradient(90deg,var(--ns-indigo),var(--ns-violet),var(--ns-teal))!important}
[data-testid="stDataFrame"],[data-testid="stTable"]{border:1px solid #e1e7f2!important;border-radius:13px!important;overflow:hidden}
@keyframes ns-enter{from{opacity:0;transform:translateY(9px)}to{opacity:1;transform:translateY(0)}}
@keyframes ns-gradient-drift{0%{background-position:0% 45%}100%{background-position:100% 55%}}
@keyframes ns-orbit{0%{transform:translate(0,0) scale(.92)}100%{transform:translate(-18px,14px) scale(1.08)}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto!important}*,*::before,*::after{animation:none!important;transition:none!important}}


.module-card{overflow:hidden;padding:0 0 1rem!important}
.module-photo{height:104px;overflow:hidden;border-radius:13px 13px 0 0;margin:-1px -1px .8rem}
.module-photo img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .65s cubic-bezier(.2,.7,.2,1),filter .45s ease}
.module-card:hover .module-photo img{transform:scale(1.07);filter:saturate(1.12)}
.module-card .module-icon,.module-card .module-title,.module-card .module-sub{margin-left:1rem;margin-right:1rem}

.ns-service-ribbon{display:flex;flex-wrap:wrap;gap:.55rem 1.1rem;align-items:center;padding:.65rem .9rem;margin:-.2rem 0 1rem;border:1px solid #dfe6f2;border-radius:13px;background:linear-gradient(100deg,#fff,#f0f3ff 55%,#edf9f6);color:#50617e;font-size:.75rem}
.ns-service-ribbon span{white-space:nowrap}.ns-service-ribbon b{color:#273958;margin-right:.2rem}
/* Photo-led module headers, gentle movement and accessible motion controls */
.ns-module-hero{position:relative;isolation:isolate;overflow:hidden;min-height:238px;margin:0 0 1.25rem;border-radius:24px;background:#24345b;box-shadow:0 15px 38px rgba(27,42,79,.13);animation:ns-rise-in .55s ease both}
.ns-module-hero-image{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center 46%;z-index:-2;transform:scale(1.015);transition:transform .8s cubic-bezier(.2,.7,.2,1)}
.ns-module-hero:hover .ns-module-hero-image{transform:scale(1.055)}
.ns-module-hero-shade{position:absolute;inset:0;z-index:-1;background:linear-gradient(90deg,rgba(17,29,58,.91) 0%,rgba(24,38,75,.78) 47%,rgba(31,43,76,.18) 100%),linear-gradient(0deg,rgba(20,30,55,.22),transparent 70%)}
.ns-module-hero-copy{position:relative;max-width:780px;padding:2rem 2.15rem 2.1rem}
.ns-module-kicker{font-size:.69rem;font-weight:850;letter-spacing:.17em;text-transform:uppercase;color:#c6d3ff;margin-bottom:.5rem}
.ns-module-title{font:800 clamp(1.65rem,3.2vw,2.45rem) 'Manrope',sans-serif;letter-spacing:-.045em;line-height:1.12;color:#fff!important;margin-bottom:.6rem;text-shadow:0 2px 14px rgba(0,0,0,.14)}
.ns-module-subtitle{max-width:650px;font-size:.91rem;line-height:1.65;color:#f0f4ff!important}
.ns-module-orbit{position:absolute;right:7%;top:16%;width:145px;height:145px;border:1px solid rgba(255,255,255,.34);border-radius:50%;pointer-events:none;animation:ns-orbit 18s linear infinite}
.ns-orbit-two{right:11%;top:28%;width:82px;height:82px;border-color:rgba(255,255,255,.2);animation-direction:reverse;animation-duration:13s}
.ns-public-photo img,.ns-image-strip img{transition:transform .7s cubic-bezier(.2,.7,.2,1),filter .5s ease}
.ns-public-photo:hover img,.ns-image-strip figure:hover img{transform:scale(1.045);filter:saturate(1.08)}
.ns-feature-tile,.action-panel,.module-card,.metric{transition:transform .22s ease,box-shadow .22s ease,border-color .22s ease}
.ns-feature-tile:hover,.action-panel:hover,.module-card:hover,.metric:hover{transform:translateY(-4px);box-shadow:0 16px 34px rgba(36,52,94,.10)!important}
[data-testid="stSidebar"] .stButton>button{display:flex!important;align-items:center!important;gap:.15rem!important}
[data-testid="stSidebar"] .stButton>button::before{transition:transform .2s ease,filter .2s ease}
[data-testid="stSidebar"] .stButton>button:hover::before{transform:scale(1.08) rotate(-2deg);filter:saturate(1.15)}
.ns-public-hero{animation:ns-rise-in .65s ease both}
.ns-floating-card{animation:ns-float 5s ease-in-out infinite}
@keyframes ns-rise-in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:translateY(0)}}
@keyframes ns-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
@keyframes ns-orbit{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}
@media(max-width:800px){.ns-module-hero{min-height:220px;border-radius:18px}.ns-module-hero-copy{padding:1.45rem}.ns-module-orbit{right:-3%;opacity:.45}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{scroll-behavior:auto!important;animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}.ns-module-hero-image{transform:none!important}}


/* Northstar interaction refresh — vivid, responsive, and accessible */
.ns-public-copy{animation:ns-copy-arrive .72s cubic-bezier(.2,.75,.25,1) both}
.ns-public-photo{isolation:isolate}
.ns-public-photo>img{animation:ns-photo-breathe 18s ease-in-out infinite alternate;will-change:transform}
.ns-public-photo:hover>img{animation-play-state:paused;transform:scale(1.075) rotate(.35deg);filter:saturate(1.12) contrast(1.02)}
.ns-public-photo:after{content:"";position:absolute;inset:0;border:1px solid rgba(255,255,255,.25);border-radius:inherit;pointer-events:none;box-shadow:inset 0 0 0 1px rgba(255,255,255,.08)}
.ns-eyebrow{animation:ns-chip-arrive .6s .12s both}
.ns-public-chip{transition:transform .22s ease,background .22s ease,box-shadow .22s ease}
.ns-public-chip:hover{transform:translateY(-3px);background:#fff;box-shadow:0 8px 18px rgba(65,78,151,.12)}
.ns-feature-tile{position:relative;overflow:hidden;transform:translateZ(0);animation:ns-card-arrive .6s both}
.ns-feature-tile:nth-child(2){animation-delay:.07s}.ns-feature-tile:nth-child(3){animation-delay:.14s}.ns-feature-tile:nth-child(4){animation-delay:.21s}
.ns-feature-tile:after{content:"";position:absolute;inset:-1px;background:linear-gradient(115deg,transparent 15%,rgba(255,255,255,.72) 48%,transparent 75%);transform:translateX(-130%);transition:transform .75s ease;pointer-events:none}
.ns-feature-tile:hover:after{transform:translateX(130%)}
.ns-feature-icon{transition:transform .25s cubic-bezier(.2,.8,.2,1),box-shadow .25s ease}
.ns-feature-tile:hover .ns-feature-icon{transform:translateY(-3px) rotate(-6deg) scale(1.08);box-shadow:0 8px 18px rgba(89,101,232,.17)}
.ns-image-strip figure{transform:translateZ(0);box-shadow:0 8px 22px rgba(29,43,81,.08);transition:transform .3s ease,box-shadow .3s ease}
.ns-image-strip figure:hover{transform:translateY(-5px);box-shadow:0 16px 30px rgba(29,43,81,.15)}
.ns-image-strip figure:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,transparent 35%,rgba(14,24,48,.2));pointer-events:none}
.ns-role-gallery{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.85rem;margin:.95rem 0 1.2rem}
.ns-role-card{position:relative;min-height:190px;overflow:hidden;border:1px solid #e2e8f3;border-radius:18px;background:#25365c;box-shadow:0 8px 22px rgba(34,49,91,.08);isolation:isolate;animation:ns-card-arrive .62s both;transition:transform .28s ease,box-shadow .28s ease}
.ns-role-card:nth-child(2){animation-delay:.08s}.ns-role-card:nth-child(3){animation-delay:.16s}.ns-role-card:nth-child(4){animation-delay:.24s}
.ns-role-card img{position:absolute;inset:0;z-index:-2;width:100%;height:100%;object-fit:cover;transition:transform .75s cubic-bezier(.2,.7,.2,1),filter .45s ease}
.ns-role-card:before{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(180deg,rgba(15,26,52,.02) 20%,rgba(15,26,52,.82) 100%)}
.ns-role-card:hover{transform:translateY(-6px);box-shadow:0 18px 34px rgba(31,46,88,.18)}
.ns-role-card:hover img{transform:scale(1.09);filter:saturate(1.16)}
.ns-role-copy{position:absolute;left:1rem;right:1rem;bottom:.9rem;color:#fff}
.ns-role-copy b{display:block;font:800 .9rem 'Manrope',sans-serif;letter-spacing:-.02em}
.ns-role-copy span{display:block;margin-top:.2rem;color:#e4eaff;font-size:.7rem;line-height:1.45}
.ns-module-hero{animation:ns-card-arrive .65s cubic-bezier(.2,.75,.25,1) both}
.ns-module-hero-image{animation:ns-hero-pan 22s ease-in-out infinite alternate}
.ns-module-hero:hover .ns-module-hero-image{animation-play-state:paused;transform:scale(1.075)}
.ns-module-hero-copy{animation:ns-copy-arrive .72s .08s both}
.ns-module-kicker{display:inline-block;animation:ns-kicker-glow 4.5s ease-in-out infinite}
.metric,.panel,.module-card,.action-panel,.next-step-panel{transform:translateZ(0);will-change:transform}
.metric:hover .metric-icon{display:inline-block;animation:ns-icon-bob .55s ease}
.stButton>button,.stDownloadButton>button,.stFormSubmitButton>button{position:relative;overflow:hidden;isolation:isolate}
.stButton>button:before,.stDownloadButton>button:before,.stFormSubmitButton>button:before{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(110deg,transparent 20%,rgba(255,255,255,.22) 48%,transparent 75%);transform:translateX(-130%);transition:transform .65s ease}
.stButton>button:hover:before,.stDownloadButton>button:hover:before,.stFormSubmitButton>button:hover:before{transform:translateX(130%)}
.stButton>button:focus-visible,.stDownloadButton>button:focus-visible,.stFormSubmitButton>button:focus-visible{outline:3px solid rgba(89,101,232,.42)!important;outline-offset:3px}
.stTextInput input:focus,.stTextArea textarea:focus,.stNumberInput input:focus,[data-baseweb="select"]:focus-within{border-color:#7884ef!important;box-shadow:0 0 0 3px rgba(89,101,232,.13)!important;transition:box-shadow .2s ease,border-color .2s ease}
.stTabs [data-baseweb="tab"]{position:relative;transition:transform .2s ease,background .2s ease}
.stTabs [data-baseweb="tab"]:hover{transform:translateY(-2px)}
.stTabs [data-baseweb="tab"][aria-selected="true"]{box-shadow:inset 0 -2px 0 #6573ed}
[data-testid="stExpander"]{border:1px solid #e5eaf4!important;border-radius:14px!important;transition:border-color .22s ease,box-shadow .22s ease,transform .22s ease}
[data-testid="stExpander"]:hover{border-color:#cbd4f5!important;box-shadow:0 8px 20px rgba(38,53,105,.07)}
[data-testid="stExpander"] details[open] summary{color:#5364d9}
[data-testid="stAlert"]{animation:ns-card-arrive .35s ease both;border-radius:13px}
[data-testid="stProgress"]>div>div>div{background-size:200% 100%!important;animation:ns-progress-flow 2.8s linear infinite}
[data-testid="stDataFrame"],[data-testid="stTable"]{transition:box-shadow .22s ease,border-color .22s ease}
[data-testid="stDataFrame"]:hover,[data-testid="stTable"]:hover{border-color:#cbd5f1!important;box-shadow:0 9px 24px rgba(36,52,94,.07)}
[data-testid="stSidebar"] .stButton>button{position:relative;overflow:hidden}
[data-testid="stSidebar"] .stButton>button:after{content:"";position:absolute;left:0;top:20%;bottom:20%;width:3px;border-radius:0 5px 5px 0;background:linear-gradient(180deg,#8e9cff,#41c6b0);opacity:0;transform:scaleY(.4);transition:opacity .2s ease,transform .2s ease}
[data-testid="stSidebar"] .stButton>button[kind="primary"]:after{opacity:1;transform:scaleY(1)}
[data-testid="stSidebar"] .stButton>button:hover:after{opacity:.7;transform:scaleY(1)}
@keyframes ns-chip-arrive{from{opacity:0;transform:translateY(7px) scale(.96)}to{opacity:1;transform:translateY(0) scale(1)}}
@keyframes ns-copy-arrive{from{opacity:0;transform:translateY(17px)}to{opacity:1;transform:translateY(0)}}
@keyframes ns-card-arrive{from{opacity:0;transform:translateY(13px) scale(.985)}to{opacity:1;transform:translateY(0) scale(1)}}
@keyframes ns-photo-breathe{from{transform:scale(1.015)}to{transform:scale(1.07)}}
@keyframes ns-hero-pan{from{transform:scale(1.015) translateX(-.4%)}to{transform:scale(1.065) translateX(.4%)}}
@keyframes ns-kicker-glow{0%,100%{text-shadow:0 0 0 rgba(198,211,255,0)}50%{text-shadow:0 0 14px rgba(198,211,255,.6)}}
@keyframes ns-icon-bob{0%,100%{transform:translateY(0) rotate(0)}45%{transform:translateY(-4px) rotate(-7deg)}}
@keyframes ns-progress-flow{from{background-position:100% 0}to{background-position:-100% 0}}
@media(max-width:1050px){.ns-role-gallery{grid-template-columns:repeat(2,minmax(0,1fr))}.ns-role-card{min-height:175px}}
@media(max-width:560px){.ns-role-gallery{grid-template-columns:1fr 1fr;gap:.55rem}.ns-role-card{min-height:145px}.ns-role-copy{left:.7rem;right:.7rem;bottom:.65rem}.ns-role-copy b{font-size:.8rem}.ns-role-copy span{font-size:.65rem}}
@media(prefers-reduced-motion:reduce){
 .ns-public-copy,.ns-public-photo>img,.ns-eyebrow,.ns-feature-tile,.ns-image-strip figure,.ns-role-card,.ns-module-hero,.ns-module-hero-copy,.ns-module-hero-image,.ns-module-kicker,.metric:hover .metric-icon{animation:none!important}
 .ns-public-photo>img,.ns-module-hero-image{transform:none!important}
 .ns-role-card,.ns-image-strip figure,.ns-feature-tile,.ns-public-chip{transition:none!important}
}


/* Northstar immersive school environment — slow photo motion, depth and touch feedback */
html,body{background:#f5f7fb!important}
body{position:relative}
.stApp{position:relative;z-index:1}
body:before{
 content:"";position:fixed;inset:-3%;z-index:0;pointer-events:none;opacity:.72;
 background-image:
  linear-gradient(115deg,rgba(246,248,255,.82),rgba(250,248,255,.84) 52%,rgba(241,250,248,.80)),
  url("https://images.unsplash.com/photo-1562774053-701939374585?auto=format&fit=crop&w=2200&q=82"),
  url("https://images.unsplash.com/photo-1507842217343-583bb7270b66?auto=format&fit=crop&w=1500&q=78");
 background-size:cover,115% auto,560px auto;
 background-position:center,48% 48%,right 12% bottom 8%;
 background-repeat:no-repeat;
 animation:ns-campus-drift 42s ease-in-out infinite alternate;
}
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stMainBlockContainer"]{
 background:transparent!important;background-color:transparent!important;
}
header[data-testid="stHeader"]{background:rgba(247,249,253,.74)!important;backdrop-filter:blur(14px)}
[data-testid="stSidebar"],[data-testid="stSidebar"]>div:first-child{
 background-image:linear-gradient(180deg,rgba(255,255,255,.94),rgba(250,252,255,.96)),url("https://images.unsplash.com/photo-1498243691581-b145c3f54a5a?auto=format&fit=crop&w=900&q=72")!important;
 background-size:cover!important;background-position:center!important;
}
.ns-module-hero{min-height:258px;box-shadow:0 20px 48px rgba(26,40,82,.17);border:1px solid rgba(255,255,255,.22)}
.ns-module-hero:after{
 content:"";position:absolute;inset:0;z-index:0;pointer-events:none;
 background:linear-gradient(110deg,transparent 18%,rgba(255,255,255,.12) 47%,transparent 72%);
 transform:translateX(-120%);animation:ns-hero-sheen 9s ease-in-out infinite;
}
.ns-module-hero-copy{z-index:2;max-width:70%;padding-right:1rem}
.ns-module-hero-image{animation:ns-hero-cinema 28s ease-in-out infinite alternate;will-change:transform}
.ns-module-hero:hover .ns-module-hero-image{animation-play-state:paused;transform:scale(1.09)}
.ns-module-hero-shade{background:linear-gradient(90deg,rgba(13,25,54,.94) 0%,rgba(22,36,73,.83) 43%,rgba(31,43,76,.30) 100%),linear-gradient(0deg,rgba(12,23,49,.28),transparent 72%)}
.ns-hero-collage{position:absolute;z-index:2;right:5.5%;top:50%;width:290px;height:195px;transform:translateY(-50%);pointer-events:none}
.ns-hero-photo-card{position:absolute;margin:0;overflow:hidden;border:3px solid rgba(255,255,255,.88);border-radius:16px;background:#fff;box-shadow:0 16px 36px rgba(7,17,43,.28);width:166px;height:164px;transition:transform .45s ease,box-shadow .45s ease}
.ns-hero-photo-card img{width:100%;height:100%;object-fit:cover;display:block;filter:saturate(1.05)}
.ns-hero-photo-card figcaption{position:absolute;left:0;right:0;bottom:0;padding:.65rem .6rem .5rem;color:#fff;font-size:.63rem;font-weight:800;letter-spacing:.03em;background:linear-gradient(0deg,rgba(10,20,44,.78),transparent)}
.ns-hero-photo-card-1{left:0;top:18px;transform:rotate(-7deg);animation:ns-photo-float-a 7s ease-in-out infinite}
.ns-hero-photo-card-2{right:0;top:0;width:152px;height:145px;transform:rotate(7deg);animation:ns-photo-float-b 8s ease-in-out infinite}
.ns-hero-photo-card:hover{transform:translateY(-8px) rotate(0deg) scale(1.04);box-shadow:0 22px 44px rgba(7,17,43,.34)}
.ns-hero-glow{position:absolute;z-index:1;border-radius:50%;pointer-events:none;filter:blur(2px);border:1px solid rgba(255,255,255,.25)}
.ns-hero-glow-one{width:190px;height:190px;right:10%;top:-72px;animation:ns-orbit 28s linear infinite}
.ns-hero-glow-two{width:118px;height:118px;right:17%;bottom:-55px;animation:ns-orbit 19s linear infinite reverse}
.metric,.panel,.module-card,.action-panel,.next-step-panel,[data-testid="stForm"],[data-testid="stExpander"]{
 backdrop-filter:blur(8px);
}
.metric,.module-card,.action-panel,.next-step-panel{
 box-shadow:0 12px 30px rgba(36,52,94,.07);
 transition:transform .28s cubic-bezier(.2,.8,.2,1),box-shadow .28s ease,border-color .28s ease,background .28s ease;
}
.metric:hover,.module-card:hover,.action-panel:hover,.next-step-panel:hover{
 transform:translateY(-6px) scale(1.012);box-shadow:0 22px 42px rgba(36,52,94,.13)!important;border-color:#d7def8;
}
.panel:hover{box-shadow:0 15px 34px rgba(36,52,94,.09);transition:box-shadow .25s ease}
.stButton>button,.stDownloadButton>button,.stFormSubmitButton>button{
 transition:transform .22s cubic-bezier(.2,.8,.2,1),box-shadow .22s ease,filter .22s ease;
}
.stButton>button:hover,.stDownloadButton>button:hover,.stFormSubmitButton>button:hover{
 transform:translateY(-2px) scale(1.012);box-shadow:0 11px 24px rgba(73,88,180,.16);filter:saturate(1.12);
}
.stButton>button:active,.stDownloadButton>button:active,.stFormSubmitButton>button:active{transform:translateY(0) scale(.985)}
.stTabs [data-baseweb="tab"]{transition:transform .22s ease,box-shadow .22s ease}
.stTabs [data-baseweb="tab"]:hover{transform:translateY(-3px);box-shadow:0 7px 16px rgba(50,65,125,.10)}
.stTextInput input,.stTextArea textarea,.stNumberInput input,[data-baseweb="select"]{
 transition:border-color .2s ease,box-shadow .2s ease,background .2s ease;
}
[data-testid="stSidebar"] .stButton>button{transition:all .22s cubic-bezier(.2,.8,.2,1)}
[data-testid="stSidebar"] .stButton>button:hover{transform:translateX(4px);box-shadow:0 8px 20px rgba(49,65,126,.08)}
[data-testid="stDataFrame"],[data-testid="stTable"]{border-radius:16px;overflow:hidden;box-shadow:0 9px 24px rgba(36,52,94,.045)}
[data-testid="stDataFrame"]:hover,[data-testid="stTable"]:hover{box-shadow:0 16px 32px rgba(36,52,94,.09);transition:box-shadow .25s ease}
@keyframes ns-campus-drift{
 0%{background-position:center,46% 48%,right 8% bottom 5%;transform:scale(1)}
 100%{background-position:center,54% 54%,right 18% bottom 12%;transform:scale(1.035)}
}
@keyframes ns-hero-cinema{0%{transform:scale(1.015) translate3d(-.4%,0,0)}100%{transform:scale(1.105) translate3d(.6%,-.5%,0)}}
@keyframes ns-hero-sheen{0%,58%,100%{transform:translateX(-120%)}72%{transform:translateX(120%)}}
@keyframes ns-photo-float-a{0%,100%{transform:translateY(0) rotate(-7deg)}50%{transform:translateY(-10px) rotate(-4deg)}}
@keyframes ns-photo-float-b{0%,100%{transform:translateY(0) rotate(7deg)}50%{transform:translateY(9px) rotate(4deg)}}
@media(max-width:900px){
 .ns-module-hero-copy{max-width:100%;padding-right:1.4rem}
 .ns-hero-collage{right:2%;opacity:.32;transform:translateY(-50%) scale(.82)}
 .ns-module-hero-shade{background:linear-gradient(90deg,rgba(13,25,54,.95),rgba(22,36,73,.78) 68%,rgba(31,43,76,.50))}
}
@media(max-width:620px){
 body:before{opacity:.42;background-size:cover,auto 100%,360px auto}
 .ns-module-hero{min-height:232px}
 .ns-module-hero-copy{padding:1.4rem 1.2rem;max-width:100%}
 .ns-hero-collage{right:-26px;opacity:.17;transform:translateY(-50%) scale(.7)}
 .ns-module-hero-title{font-size:1.5rem}
}
@media(prefers-reduced-motion:reduce){
 body:before,.ns-module-hero-image,.ns-module-hero:after,.ns-hero-photo-card,.ns-hero-glow{animation:none!important}
 .ns-module-hero-image{transform:none!important}
 .metric,.module-card,.action-panel,.next-step-panel,.stButton>button,.stTabs [data-baseweb="tab"]{transition:none!important}
}


/* Northstar navigation recovery.
   Keep Streamlit in charge of sidebar geometry and open/closed state.
   Campus photography stays behind a dark, readable navigation surface. */
body:before{pointer-events:none!important;}
.stApp{position:relative;z-index:1;}
[data-testid="stSidebar"]{
  z-index:1001!important;
  background-color:#172b4d!important;
  background-image:
    linear-gradient(165deg,rgba(15,31,61,.965) 0%,rgba(20,48,82,.95) 55%,rgba(10,72,78,.955) 100%),
    url("https://images.unsplash.com/photo-1498243691581-b145c3f54a5a?auto=format&fit=crop&w=1100&q=82")!important;
  background-size:cover!important;
  background-position:center!important;
  background-repeat:no-repeat!important;
  border-right:1px solid rgba(196,216,255,.24)!important;
  box-shadow:8px 0 30px rgba(16,31,59,.16)!important;
}
/* The locked state keeps the desktop rail expanded. Explicitly preserve
   the sidebar's own content and scrolling surfaces across Streamlit releases. */
[data-testid="stSidebar"],
[data-testid="stSidebar"] > div,
[data-testid="stSidebar"] [data-testid="stSidebarContent"],
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{
  visibility:visible!important;
  opacity:1!important;
  pointer-events:auto!important;
}
[data-testid="stSidebar"] [data-testid="stSidebarContent"]{
  height:100%!important;
  overflow-y:auto!important;
  overscroll-behavior:contain;
}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{
  display:block!important;
}
/* The inner Streamlit canvas must not paint over the photographic rail. */
[data-testid="stSidebar"] > div:first-child{
  background:transparent!important;
  background-color:transparent!important;
}
[data-testid="stSidebar"][aria-expanded="true"]{min-width:285px!important;}
[data-testid="stSidebar"] *{color:#f1f5ff!important;opacity:1;}
[data-testid="stSidebar"] .sidebar-brand{
  color:#fff!important;text-shadow:0 2px 14px rgba(0,0,0,.2);
}
[data-testid="stSidebar"] .sidebar-sub,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{
  color:#c2d2ed!important;
}
[data-testid="stSidebar"] .sidebar-section{
  color:#82e2d2!important;border-left:3px solid #50cbb7;
  padding-left:.55rem;margin-left:0!important;
}
[data-testid="stSidebar"] .workspace-identity{
  background:linear-gradient(135deg,rgba(65,93,150,.58),rgba(14,112,111,.38))!important;
  border:1px solid rgba(211,228,255,.27)!important;
  box-shadow:0 9px 24px rgba(4,16,39,.18)!important;
  border-radius:14px!important;
}
[data-testid="stSidebar"] .identity-kicker{color:#9ce8dc!important;}
[data-testid="stSidebar"] .identity-name{color:#fff!important;}
[data-testid="stSidebar"] .identity-meta{color:#d3e1f7!important;}
[data-testid="stSidebar"] .stButton>button{
  display:flex!important;align-items:center!important;gap:.25rem!important;
  min-height:2.65rem!important;white-space:normal!important;line-height:1.3!important;
  border-radius:12px!important;
}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]{
  color:#f0f5ff!important;background:rgba(255,255,255,.075)!important;
  border:1px solid rgba(220,232,255,.15)!important;
}
[data-testid="stSidebar"] .stButton>button[kind="secondary"]:hover{
  background:rgba(103,143,206,.25)!important;border-color:rgba(126,225,208,.5)!important;
  transform:translateX(2px);
}
[data-testid="stSidebar"] .stButton>button[kind="primary"]{
  color:#fff!important;background:linear-gradient(105deg,#536fe9,#805fdf 58%,#118d91)!important;
  border:1px solid rgba(255,255,255,.28)!important;border-left:4px solid #73e0ce!important;
  box-shadow:0 8px 20px rgba(5,17,47,.3)!important;
}
[data-testid="stSidebar"] [data-testid="stTextInput"] input{
  background:#f3f6fc!important;color:#1e3151!important;
  -webkit-text-fill-color:#1e3151!important;border:1px solid #c7d5eb!important;
  border-radius:11px!important;min-height:2.7rem!important;
}
[data-testid="stSidebar"] [data-testid="stTextInput"] input::placeholder{
  color:#687a98!important;-webkit-text-fill-color:#687a98!important;opacity:1!important;
}
[data-testid="stSidebar"] [data-testid="stTextInput"] label{color:#e7efff!important;}
[data-testid="stSidebar"] hr{border-color:rgba(211,227,255,.22)!important;}
.ns-sidebar-hint{
  padding:.65rem .75rem;margin:.4rem 0 .7rem;border:1px solid rgba(213,229,255,.18);
  border-radius:11px;background:rgba(255,255,255,.065);color:#c9d8f1;
  font-size:.63rem;font-weight:850;letter-spacing:.13em;
}
.ns-explore-tile{min-height:132px;}
/* Keep Streamlit's native reopen affordance reachable when the rail is collapsed. */
[data-testid="stSidebarCollapsedControl"]{
  z-index:1003!important;visibility:visible!important;opacity:1!important;
  pointer-events:auto!important;
  border:1px solid rgba(255,255,255,.9)!important;border-radius:12px!important;
  background:linear-gradient(135deg,#536fe9,#805fdf 58%,#118d91)!important;
  box-shadow:0 5px 18px rgba(12,28,65,.32)!important;
}
[data-testid="stSidebarCollapsedControl"] button{
  color:#fff!important;background:transparent!important;border:0!important;
}
[data-testid="stSidebarCollapsedControl"] svg{
  color:#fff!important;fill:#fff!important;stroke:#fff!important;
}
header[data-testid="stHeader"]{
  z-index:1002!important;background:rgba(241,246,255,.9)!important;
  backdrop-filter:blur(14px);
}
@media(max-width:800px){
  [data-testid="stSidebar"][aria-expanded="true"]{width:min(88vw,340px)!important;min-width:min(88vw,340px)!important;}
  .ns-explore-tile{min-height:120px;}
}
@media(prefers-reduced-motion:reduce){
  [data-testid="stSidebar"] *,[data-testid="stSidebar"] *::before,
  [data-testid="stSidebar"] *::after{transition:none!important;}
}
.ns-role-gallery{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;margin:1rem 0 1.3rem}
.ns-role-card{min-height:205px}
@media(max-width:560px){.ns-role-gallery{grid-template-columns:repeat(2,minmax(0,1fr));gap:.6rem}.ns-role-card{min-height:155px}.ns-role-copy{left:.7rem;right:.7rem;bottom:.65rem}.ns-role-copy b{font-size:.8rem}.ns-role-copy span{font-size:.65rem}}
/* Keep the interactive rail above the app header; visual layers must never cover controls. */
[data-testid="stSidebar"]{z-index:1005!important;pointer-events:auto!important}
[data-testid="stSidebar"] [data-testid="stSidebarContent"],
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"],
[data-testid="stSidebar"] .stButton,
[data-testid="stSidebar"] .stButton>button{pointer-events:auto!important}
[data-testid="stSidebar"] .stButton>button::before,
[data-testid="stSidebar"] .stButton>button::after{pointer-events:none!important}
</style>
""", unsafe_allow_html=True)


def api_headers():
    headers = {"Authorization": f"Token {st.session_state.api_token}"}
    if st.session_state.active_school:
        headers["X-School-ID"] = st.session_state.active_school["id"]
    return headers


def api_request(method: str, path: str, **kwargs):
    if not API_BASE or not st.session_state.api_token:
        raise RuntimeError("Connect and sign in to the Django API first.")
    response = requests.request(
        method, f"{API_BASE}{path}", headers=api_headers(), timeout=12, **kwargs
    )
    status_message = handle_api_status(response.status_code, st.session_state)
    if response.status_code == 401:
        # Stop rendering the previous school's page immediately after identity expiry.
        st.session_state["auth_notice"] = status_message
        st.rerun()
        raise RuntimeError(status_message)
    if status_message:
        raise requests.HTTPError(status_message, response=response)
    response.raise_for_status()
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


def api_records(path: str):
    """Load every page from a DRF collection instead of silently truncating at PAGE_SIZE."""
    return collect_paginated_records(
        lambda endpoint, page: api_request("GET", endpoint, params={"page": page}),
        path,
    )


@st.cache_data(ttl=45, show_spinner=False)
def api_readiness():
    """Return a safe, short-lived status snapshot without exposing service details."""
    if not API_BASE:
        return {"configured": False, "ready": False}

    try:
        response = requests.get(f"{API_BASE}/ready/", timeout=8)
        response.raise_for_status()
        payload = response.json()
        return {
            "configured": True,
            "ready": (
                payload.get("status") == "ok"
                and payload.get("database") == "ok"
                and payload.get("cache", "ok") == "ok"
            ),
            "database": payload.get("database", "unknown"),
            "cache": payload.get("cache", "unknown"),
            "email_delivery": payload.get("email_delivery", "unknown"),
        }
    except (requests.RequestException, ValueError):
        return {
            "configured": True, "ready": False,
            "database": "unavailable", "cache": "unavailable",
            "email_delivery": "unknown",
        }


def heading(kicker: str, title: str, subtitle: str):
    """A distinct, photo-led banner for each school workflow."""
    context = f"{kicker} {title}".lower()
    photo_id = "photo-1580582932707-520aed937b7b"
    photo_caption = "A connected school community"
    for keywords, candidate, caption in MODULE_HEROES:
        if any(word in context for word in keywords):
            photo_id, photo_caption = candidate, caption
            break
    photo_url = f"https://images.unsplash.com/{photo_id}?auto=format&fit=crop&w=1800&q=85"
    # Each workspace receives its own two-photo story instead of repeating
    # the same generic learning/community pair throughout the application.
    feature_name = next(
        (name for name in MODULE_SUPPORTING_PHOTOS if name.casefold() in context),
        "Overview",
    )
    supporting_photos = MODULE_SUPPORTING_PHOTOS[feature_name]
    supporting_photos = tuple(
        (candidate, caption) for candidate, caption in supporting_photos
        if candidate != photo_id
    )
    if len(supporting_photos) < 2:
        existing_ids = {candidate for candidate, _ in supporting_photos}
        fallback_id = next(
            (
                candidate for candidate in NAV_PHOTOS.values()
                if candidate != photo_id and candidate not in existing_ids
            ),
            "photo-1517486808906-6ca8b3f04846",
        )
        supporting_photos = tuple(supporting_photos) + (
            (fallback_id, "Another view of school life"),
        )
    collage = "".join(
        f'<figure class="ns-hero-photo-card ns-hero-photo-card-{index + 1}">'
        f'<img src="https://images.unsplash.com/{candidate}?auto=format&fit=crop&w=560&q=82" '
        f'alt="{html_escape(caption)} — {html_escape(title)}" loading="lazy">'
        f'<figcaption>{html_escape(caption)}</figcaption>'
        f'</figure>'
        for index, (candidate, caption) in enumerate(supporting_photos[:2])
    )
    st.markdown(
        f'<section class="ns-module-hero">'
        f'<img class="ns-module-hero-image" src="{photo_url}" alt="{html_escape(photo_caption)}" loading="lazy">'
        f'<div class="ns-module-hero-shade"></div>'
        f'<div class="ns-module-hero-copy"><div class="ns-module-kicker">{html_escape(kicker)}</div>'
        f'<div class="ns-module-title">{html_escape(title)}</div>'
        f'<div class="ns-module-subtitle">{html_escape(subtitle)}</div></div>'
        f'<div class="ns-hero-collage" aria-label="More school photography">{collage}</div>'
        f'<span class="ns-module-orbit ns-orbit-one"></span><span class="ns-module-orbit ns-orbit-two"></span>'
        f'<span class="ns-hero-glow ns-hero-glow-one"></span><span class="ns-hero-glow ns-hero-glow-two"></span>'
        f'</section>',
        unsafe_allow_html=True,
    )


def metric_card(label: str, value: str, note: str, icon: str = "✦"):
    st.markdown(
        f'<div class="metric"><div class="metric-icon">{icon}</div>'
        f'<div class="metric-label">{label}</div><div class="metric-value">{value}</div>'
        f'<div class="metric-note">{note}</div></div>', unsafe_allow_html=True
    )


def panel_title(title: str, caption: str = ""):
    st.markdown(f"### {title}")
    if caption:
        st.caption(caption)


def students_frame():
    if st.session_state.api_token and st.session_state.active_school:
        rows = api_records("/api/students/")
        frame = pd.DataFrame(rows)
        if not frame.empty:
            frame["record_id"] = frame["id"].astype(str)
            frame["name"] = (frame.get("first_name", "").fillna("") + " " + frame.get("last_name", "").fillna("")).str.strip()
            frame["id"] = frame.get("admission_number", frame.get("id", ""))
        return frame, True
    return st.session_state.demo_students.copy(), False


def render_school_registration():
    heading(
        "NORTHSTAR IDENTITY • START YOUR INSTITUTION",
        "Register your school",
        "Create a secure school workspace. Your owner account is activated only after your official email address is verified.",
    )
    st.markdown("**For school owners and authorised institutional representatives.**")
    # School registration is deliberately placed before the sign-in area so it
    # remains obvious on narrow mobile screens and is never hidden in a tab.
    with st.container(border=True):
        st.markdown("### 🏫 Register your school")
        st.markdown("**Start your school's secure workspace.** The first verified account becomes its school owner.")
        with st.form("northstar_signup_mobile_first"):
            school_name = st.text_input("School or organisation name", placeholder="e.g. Northstar Academy")
            new_username = st.text_input("Choose a username", placeholder="At least 3 characters")
            email = st.text_input("Official email address", placeholder="you@school.edu")
            new_password = st.text_input("Create a password", type="password")
            confirm_password = st.text_input("Confirm password", type="password")
            create = st.form_submit_button("Register school securely", type="primary", use_container_width=True)
            if create:
                if not API_BASE:
                    st.error("School registration is not available yet because the Northstar identity service is not connected.")
                elif not all([school_name.strip(), new_username.strip(), email.strip(), new_password]):
                    st.error("Complete all fields to register your school.")
                elif len(new_username.strip()) < 3:
                    st.error("Choose a username with at least 3 characters.")
                elif new_password != confirm_password:
                    st.error("The passwords do not match.")
                else:
                    try:
                        response = requests.post(
                            f"{API_BASE}/api/signup/",
                            json={
                                "school_name": school_name.strip(),
                                "username": new_username.strip(),
                                "email": email.strip(),
                                "password": new_password,
                            },
                            timeout=20,
                        )
                        if response.status_code == 400:
                            errors = response.json()
                            messages = [
                                str(message)
                                for value in errors.values()
                                for message in (value if isinstance(value, list) else [value])
                            ]
                            st.error("Please review the registration details: " + " ".join(messages))
                        elif response.status_code == 202:
                            st.success(response.json().get(
                                "detail",
                                "Your school workspace is reserved. Check your email to verify the owner account.",
                            ))
                        else:
                            response.raise_for_status()
                            registration = response.json()
                            token = registration.get("token")
                            schools = registration.get("schools", [])
                            if not token or not schools:
                                st.error("Your registration was received. Verify your email, then sign in to continue.")
                            else:
                                st.session_state.api_token = token
                                st.session_state.api_user = registration.get("username", new_username.strip())
                                st.session_state.api_schools = schools
                                st.session_state.active_school = schools[0]
                                st.success("Your school workspace is ready. Let's configure its academic year.")
                                st.rerun()
                    except requests.RequestException:
                        st.error("We could not complete registration. Check the school's email service configuration and try again.")
                    except (KeyError, ValueError):
                        st.error("The registration service returned an unexpected response.")

    st.caption("Registration creates an inactive owner account until the email verification step is completed.")
    if st.button("Already have an account? Sign in", key="registration_go_to_signin"):
        set_active_page("Sign in")
        st.rerun()


def render_login():
    auth_notice = st.session_state.pop("auth_notice", None)
    if auth_notice:
        st.warning(auth_notice)
    heading(
        "NORTHSTAR IDENTITY • ONE PLATFORM, EVERY SCHOOL",
        "Sign in to Northstar",
        "A secure, multi-school workspace for school leaders, teachers, families and learners.",
    )
    st.caption("New to Northstar? Choose **Register School** in the sidebar to create your institution's workspace.")

    left, right = st.columns([1.08, .92], gap="large")
    with left:
        st.markdown("""
        <div class="panel" style="padding:1.5rem">
          <div class="kicker">THE SCHOOL OPERATING SYSTEM</div>
          <h2 style="font-size:1.65rem!important">Run your school community from one connected place.</h2>
          <p style="color:#748198;line-height:1.8">Admissions, learner records, academic operations, family engagement, finance and school intelligence — organised around each school's own secure workspace.</p>
          <div style="display:flex;gap:9px;flex-wrap:wrap;margin-top:1.1rem">
            <span class="tag tag-blue">Student lifecycle</span><span class="tag tag-violet">Academic operations</span>
            <span class="tag tag-teal">School finance</span><span class="tag tag-pink">Family engagement</span>
            <span class="tag tag-amber">People & culture</span>
          </div>
        </div>
        """, unsafe_allow_html=True)
        st.markdown("#### Designed for the whole school")
        feature_cols = st.columns(2)
        features = [
            ("01 · School leadership", "A clear command centre for day-to-day decisions."),
            ("02 · Teachers", "Classes, attendance, timetables and assessments."),
            ("03 · Families", "Connected guardian accounts and learner updates."),
            ("04 · Learners", "A consistent academic and school-life experience."),
        ]
        for i, (title, desc) in enumerate(features):
            with feature_cols[i % 2]:
                st.markdown(
                    f'<div class="panel" style="min-height:112px;margin-bottom:10px"><b>{title}</b><div class="small-muted" style="margin-top:7px">{desc}</div></div>',
                    unsafe_allow_html=True,
                )
    with right:
        st.markdown('<div class="panel" style="padding:1.25rem">', unsafe_allow_html=True)
        sign_in_tab, forgot_tab = st.tabs(["Sign in", "Account help"])
        with sign_in_tab:
            st.markdown("### Sign in to your workspace")
            with st.form("northstar_login"):
                username = st.text_input("Username", placeholder="Your school username")
                password = st.text_input("Password", type="password", placeholder="Your password")
                submit = st.form_submit_button("Sign in securely", type="primary", use_container_width=True)
                if submit:
                    if not API_BASE:
                        st.error("Account access is not online yet. The school identity service must be deployed and connected.")
                    elif not username.strip() or not password:
                        st.error("Enter both your username and password.")
                    else:
                        try:
                            response = requests.post(
                                f"{API_BASE}/api/token/",
                                json={"username": username.strip(), "password": password},
                                timeout=15,
                            )
                            response.raise_for_status()
                            st.session_state.api_token = response.json()["token"]
                            st.session_state.api_user = username.strip()
                            schools_response = requests.get(
                                f"{API_BASE}/api/schools/",
                                headers={"Authorization": f"Token {st.session_state.api_token}"},
                                timeout=15,
                            )
                            schools_response.raise_for_status()
                            st.session_state.api_schools = schools_response.json()
                            if not st.session_state.api_schools:
                                st.session_state.api_token = ""
                                st.error("This account has no active school membership. Contact your school administrator.")
                            else:
                                st.session_state.active_school = st.session_state.api_schools[0]
                                st.success("Welcome back. Your school workspace is ready.")
                                st.rerun()
                        except requests.RequestException:
                            st.error("We could not sign you in. Check your details or try again shortly.")
                        except (KeyError, ValueError):
                            st.error("The account service returned an unexpected response.")
        with forgot_tab:
            st.markdown("### Reset your password")
            st.caption("Enter the email address associated with your Northstar account.")
            with st.form("northstar_password_reset_request"):
                reset_email = st.text_input("Account email address", placeholder="you@school.edu")
                request_reset = st.form_submit_button("Send password reset link", type="primary", use_container_width=True)
                if request_reset:
                    if not API_BASE or not reset_email.strip():
                        st.error("Enter your account email and make sure the school service is connected.")
                    else:
                        try:
                            result = requests.post(
                                f"{API_BASE}/api/account/password-reset/request/",
                                json={"email": reset_email.strip()},
                                timeout=15,
                            )
                            result.raise_for_status()
                            st.success(result.json().get("detail", "If an active account matches that email, instructions will be sent."))
                        except requests.RequestException:
                            st.error("We could not process the request right now. Please try again shortly.")
            st.markdown("#### Resend school-account verification")
            with st.form("northstar_verification_resend"):
                verify_email = st.text_input("Unverified account email", placeholder="you@school.edu")
                resend = st.form_submit_button("Resend verification link", use_container_width=True)
                if resend:
                    if not API_BASE or not verify_email.strip():
                        st.error("Enter your account email and make sure the school service is connected.")
                    else:
                        try:
                            result = requests.post(
                                f"{API_BASE}/api/account/verification/resend/",
                                json={"email": verify_email.strip()},
                                timeout=15,
                            )
                            result.raise_for_status()
                            st.success(result.json().get("detail", "If an unverified account matches that email, a new verification link will be sent."))
                        except requests.RequestException:
                            st.error("We could not process the request right now. Please try again shortly.")
        st.markdown('</div>', unsafe_allow_html=True)
    st.caption("Your password is sent to the school identity service over HTTPS and is not stored in the Streamlit session.")


def public_landing_page():
    """Public, school-focused introduction for institutions evaluating Northstar."""
    st.markdown("""
    <section class="ns-public-hero">
      <div class="ns-public-copy">
        <span class="ns-eyebrow">✦ THE SCHOOL OPERATING SYSTEM</span>
        <div class="ns-public-title">Every part of your school.<br><span>Moving forward together.</span></div>
        <p class="ns-public-lede">One connected platform for school leadership, teachers, families and learners. Bring admissions, academics, attendance, communication and school operations into one secure institutional workspace.</p>
        <div class="ns-public-chips">
          <span class="ns-public-chip">🏫 Multi-school ready</span>
          <span class="ns-public-chip">🔐 Role-based access</span>
          <span class="ns-public-chip">📚 Learning focused</span>
        </div>
      </div>
      <div class="ns-public-photo">
        <img src="https://images.unsplash.com/photo-1759643740737-9ba5a2e62332?auto=format&fit=crop&w=1500&q=85" alt="Welcoming school campus with outdoor learning and recreation spaces">
        <div class="ns-photo-overlay"></div>
        <div class="ns-floating-card"><b>One school. One connected view.</b><small>People · Learning · Operations</small></div>
        <div class="ns-photo-caption"><b>Built around the life of a school</b><small>From the first enquiry to every learner's next achievement</small></div>
      </div>
    </section>
    """, unsafe_allow_html=True)
    st.markdown("")
    cta_left, cta_right, spacer = st.columns([1.15, 1.15, 3.7])
    with cta_left:
        if st.button("＋  Register your school", type="primary", use_container_width=True, key="landing_register_school"):
            set_active_page("Register School")
            st.rerun()
    with cta_right:
        if st.button("Sign in to your school", use_container_width=True, key="landing_signin"):
            set_active_page("Sign in")
            st.rerun()
    st.markdown("")
    st.markdown('<div class="ns-section-heading">A better-connected school starts here.</div><div class="ns-section-sub">Replace disconnected processes with clear, coordinated workflows — while each institution keeps control of its own people and records.</div>', unsafe_allow_html=True)
    feature_data = [
        ("🎓", "Student lifecycle", "Admissions, enrolment, student profiles, attendance and progress in one joined-up journey."),
        ("🧑‍🏫", "Teaching & learning", "Classes, timetables, assignments, assessments and report cards for everyday teaching."),
        ("👨‍👩‍👧", "Family partnership", "A dedicated family experience for school updates, linked learners and published progress."),
        ("📊", "Leadership insight", "Operational dashboards and reports that help school teams understand what needs attention."),
    ]
    feature_cols = st.columns(4, gap="medium")
    for col, (symbol, title, description) in zip(feature_cols, feature_data):
        with col:
            st.markdown(f'<div class="ns-feature-tile"><span class="ns-feature-icon">{symbol}</span><b>{title}</b><p>{description}</p></div>', unsafe_allow_html=True)
    st.markdown("")
    st.markdown(
        '<div class="ns-section-heading">Explore the Northstar workspaces.</div>'
        '<div class="ns-section-sub">Choose a part of school life to explore. Each workspace is organised around the people, records and learning activities it supports.</div>',
        unsafe_allow_html=True,
    )
    explore_workspaces = [
        ("🎓", "Students", "Student records and the learner journey"),
        ("🗓️", "Attendance", "Daily registers and attendance insights"),
        ("📚", "Classes & Subjects", "Curriculum, classes and academic structure"),
        ("✦", "Learning Space", "A dedicated learner experience"),
        ("🏡", "Family Portal", "Connect families with school life"),
        ("📊", "Reports & Analytics", "Understand school-wide progress"),
    ]
    explore_cols = st.columns(3, gap="medium")
    for index, (symbol, page, description) in enumerate(explore_workspaces):
        with explore_cols[index % 3]:
            st.markdown(
                f'<div class="ns-feature-tile ns-explore-tile">'
                f'<span class="ns-feature-icon">{symbol}</span>'
                f'<b>{html_escape(page)}</b><p>{html_escape(description)}</p></div>',
                unsafe_allow_html=True,
            )
            page_key = re.sub("[^a-z0-9]+", "_", page.lower()).strip("_")
            if st.button(
                f"Explore {page}  →",
                key=f"landing_explore_{page_key}",
                use_container_width=True,
            ):
                set_active_page(page)
                st.rerun()

    st.markdown("")
    st.markdown('<div class="ns-section-heading">Spaces that inspire learning.</div><div class="ns-section-sub">A school platform should feel connected to the real places where learning happens.</div>', unsafe_allow_html=True)
    st.markdown("""
    <div class="ns-image-strip">
      <figure><img src="https://images.unsplash.com/photo-1741707596397-efaae09503b5?auto=format&fit=crop&w=1200&q=80" alt="Students studying in a beautiful university library"><figcaption>Spaces for curiosity and discovery</figcaption></figure>
      <figure><img src="https://images.unsplash.com/photo-1769284008279-46e4c97959db?auto=format&fit=crop&w=1000&q=80" alt="Modern university campus architecture"><figcaption>Institutions built for the future</figcaption></figure>
    </div>
    <p style="font-size:.68rem;color:#8792a7;margin:.45rem 0 0">Photography: <a href="https://unsplash.com/photos/school-building-with-modern-skyscrapers-in-background-IY6X1u6kAow" target="_blank" rel="noopener">Tsuyoshi Kozu</a>, <a href="https://unsplash.com/photos/students-study-in-a-beautiful-old-library-JcPr4irSk34" target="_blank" rel="noopener">Zoshua Colah</a> and <a href="https://unsplash.com/photos/modern-university-building-with-large-windows-n6jOSG-IYNg" target="_blank" rel="noopener">Julia Taubitz</a> via Unsplash. Images are illustrative and do not represent a Northstar customer institution.</p>
    """, unsafe_allow_html=True)
    st.markdown('<div class="ns-section-heading">Designed around every school role.</div><div class="ns-section-sub">Purposeful spaces for the people who make a school work — from the classroom to the leadership office.</div>', unsafe_allow_html=True)
    st.markdown("""
    <div class="ns-role-gallery">
      <article class="ns-role-card"><img src="https://images.unsplash.com/photo-1427504494785-3a9ca7044f45?auto=format&fit=crop&w=850&q=82" alt="Learners collaborating in a classroom" loading="lazy"><div class="ns-role-copy"><b>Student experience</b><span>Learning, attendance and progress</span></div></article>
      <article class="ns-role-card"><img src="https://images.unsplash.com/photo-1503676260728-1c00da094a0b?auto=format&fit=crop&w=850&q=82" alt="Teacher supporting students in a classroom" loading="lazy"><div class="ns-role-copy"><b>Teacher workspace</b><span>Classes, planning and feedback</span></div></article>
      <article class="ns-role-card"><img src="https://images.unsplash.com/photo-1511895426328-dc8714191300?auto=format&fit=crop&w=850&q=82" alt="Family spending time together" loading="lazy"><div class="ns-role-copy"><b>Family partnership</b><span>Updates and learner connection</span></div></article>
      <article class="ns-role-card"><img src="https://images.unsplash.com/photo-1460925895917-afdab827c52f?auto=format&fit=crop&w=850&q=82" alt="Digital analytics dashboard on a computer" loading="lazy"><div class="ns-role-copy"><b>Leadership insight</b><span>Clear school-wide visibility</span></div></article>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("")
    st.markdown('<div class="panel" style="background:linear-gradient(110deg,#202a57,#394c91 58%,#167f7a);border:0;color:white;padding:1.35rem 1.5rem"><div style="font-size:.68rem;font-weight:850;letter-spacing:.14em;color:#cbd4ff">YOUR INSTITUTION. YOUR WORKSPACE.</div><div style="font:800 1.45rem Manrope,sans-serif;color:white;margin:.35rem 0">Give your school one place to move forward.</div><div style="color:#e0e8ff;font-size:.84rem">Register your institution to begin a verified school-owner onboarding journey.</div></div>', unsafe_allow_html=True)
    if st.button("Start school registration  →", type="primary", key="landing_bottom_register"):
        set_active_page("Register School")
        st.rerun()


def overview_page():
    frame, live = students_frame()
    total = len(frame)
    has_sample_metrics = not live and total and "attendance" in frame and "average" in frame
    avg_att = float(frame["attendance"].mean()) if has_sample_metrics else None
    avg_score = float(frame["average"].mean()) if has_sample_metrics else None
    at_risk = int((frame["attendance"] < 85).sum()) if has_sample_metrics else None
    heading("SCHOOL LEADERSHIP • OVERVIEW", "A clearer view of your school.", "Your school workspace, with the latest records available to your account." if live else "Explore Northstar with sample school records. Connect a school account to work with live information.")
    if live and st.session_state.active_school.get("role") in {"owner", "admin"}:
        try:
            setup_years = api_records("/api/academic-years/")
            setup_classes = api_records("/api/classes/")
            setup_subjects = api_records("/api/subjects/")
            setup_campuses = api_records("/api/campuses/")
            setup_departments = api_records("/api/departments/")
            setup_staff = api_records("/api/staff/")
        except (requests.RequestException, RuntimeError) as exc:
            setup_years = setup_classes = setup_subjects = None
            setup_campuses = setup_departments = setup_staff = None
            st.warning(f"The school launch checklist could not load every record. Refresh after checking the school service. ({exc})")

        if setup_years is not None:
            if not setup_years:
                with st.container(border=True):
                    st.markdown("### Start your school's academic year")
                    st.write("Set the calendar first. Northstar will then help you organise classes, subjects and staff around it.")
                    with st.form("northstar_first_academic_year"):
                        st.text_input("Academic year name", value=f"{date.today().year}–{date.today().year + 1}", key="first_year_name")
                        start_col, end_col = st.columns(2)
                        first_start = start_col.date_input("Academic year begins", value=date(date.today().year, 8, 1), key="first_year_start")
                        first_end = end_col.date_input("Academic year ends", value=date(date.today().year + 1, 6, 30), key="first_year_end")
                        make_current = st.checkbox("Set as current academic year", value=True, key="first_year_current")
                        create_year = st.form_submit_button("Create academic year and continue", type="primary", use_container_width=True)
                    if create_year:
                        year_name = st.session_state.get("first_year_name", "").strip()
                        if not year_name or first_end <= first_start:
                            st.error("Enter an academic year name and make sure its end date is after its start date.")
                        else:
                            try:
                                api_request("POST", "/api/academic-years/", json={"name": year_name, "starts_on": first_start.isoformat(), "ends_on": first_end.isoformat(), "is_current": make_current})
                                st.success("Academic year created. Your school's launch checklist has been updated.")
                                st.rerun()
                            except requests.RequestException as exc:
                                st.error(f"Could not create the academic year: {exc}")

            checklist = [
                ("Academic year", bool(setup_years), "Classes & Subjects", "🗓️", "Set the dates and current teaching year"),
                ("Main campus", bool(setup_campuses), "Staff & Teachers", "🏫", "Register the school's physical location"),
                ("Departments", bool(setup_departments), "Staff & Teachers", "🏢", "Organise teams and responsibilities"),
                ("Class sections", bool(setup_classes), "Classes & Subjects", "📚", "Create year groups and class sections"),
                ("Subject catalogue", bool(setup_subjects), "Classes & Subjects", "✏️", "Add the subjects your school teaches"),
                ("Staff directory", bool(setup_staff), "Staff & Teachers", "🧑‍🏫", "Add staff and prepare verified invitations"),
            ]
            completed = sum(1 for _, ready, _, _, _ in checklist if ready)
            progress = completed / len(checklist)
            with st.container(border=True):
                st.markdown("### Your school's launchpad")
                st.caption("A guided foundation checklist for setting up a new institutional workspace.")
                st.progress(progress, text=f"{completed} of {len(checklist)} foundations completed")
                launch_cols = st.columns(3, gap="medium")
                for index, (label, ready, destination, symbol, description) in enumerate(checklist):
                    with launch_cols[index % 3]:
                        status_label = "READY" if ready else "NEXT STEP"
                        status_class = "tag-teal" if ready else "tag-violet"
                        st.markdown(
                            f'<div class="action-panel" style="min-height:148px"><div class="action-kicker">{symbol} · {status_label}</div><div class="action-title">{label}</div><div class="small-muted">{description}</div><span class="tag {status_class}">{"Configured" if ready else "Set up now"}</span></div>',
                            unsafe_allow_html=True,
                        )
                        if st.button("Review setup →" if ready else "Set up →", key=f"northstar_launch_{label}", use_container_width=True):
                            set_active_page(destination)
                            st.rerun()
                if completed == len(checklist):
                    st.success("Your school's core foundation is in place. You can now invite your team and begin daily operations.")
                else:
                    st.caption("You can complete these steps in any order. Each change is saved to the selected school's own records.")

    cols = st.columns(4)
    with cols[0]: metric_card("Enrolled students" if live else "Sample student records", f"{total:,}", "Live school directory" if live else "Fictional preview data", "♧")
    with cols[1]: metric_card("Attendance", f"{avg_att:.1f}%" if live and avg_att is not None else "Connect data", "From recorded registers" if live and avg_att is not None else "Available with live attendance records", "◷")
    with cols[2]: metric_card("Academic results", f"{avg_score:.1f}%" if live and avg_score is not None else "Connect data", "From published grade records" if live and avg_score is not None else "Available with published assessments", "✎")
    with cols[3]: metric_card("Student follow-ups", str(at_risk) if live and at_risk is not None else "Connect data", "Based on attendance indicators" if live and at_risk is not None else "Available with live student records", "♡")
    st.markdown("")
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        panel_title("Enrolment by grade", "Student distribution across year groups")
        if total and "grade" in frame:
            counts = frame.groupby("grade", as_index=False).size().rename(columns={"size":"Students"})
            fig = px.bar(counts, x="grade", y="Students", color="grade",
                         color_discrete_sequence=["#536cf2","#8a63e8","#20a994","#e0a13e","#dc6b9c","#54a7d8"])
            fig.update_layout(showlegend=False,height=310,plot_bgcolor="white",paper_bgcolor="white",margin=dict(l=5,r=5,t=15,b=5),xaxis_title="",yaxis_title="Students")
            st.plotly_chart(fig,use_container_width=True)
        else:
            st.info("No student records yet.")
    with right:
        panel_title("Quick actions", "Jump straight into a real school task")
        actions = [
            ("01 · STUDENTS", "Add or update a learner", "Students", "tag-blue"),
            ("02 · ATTENDANCE", "Open today's class register", "Attendance", "tag-teal"),
            ("03 · ADMISSIONS", "Review applications", "Admissions", "tag-violet"),
            ("04 · ACADEMICS", "Manage classes and subjects", "Classes & Subjects", "tag-amber"),
        ]
        for i in range(0, len(actions), 2):
            action_cols = st.columns(2)
            for col, (kicker, label, page, tag) in zip(action_cols, actions[i:i+2]):
                with col:
                    st.markdown(f'<div class="action-panel"><div class="action-kicker">{kicker}</div><div class="action-title">{label}</div><span class="tag {tag}">Open workflow</span></div>', unsafe_allow_html=True)
                    if st.button("Go to workspace →", key=f"overview_action_{page}", use_container_width=True):
                        set_active_page(page)
                        st.rerun()
    st.markdown("")
    panel_title("Explore your platform", "Choose a workspace to jump directly into the work")
    cols = st.columns(3, gap="large")
    for i,(name,icon,desc,color) in enumerate(MODULES):
        with cols[i%3]:
            photo_id = NAV_PHOTOS.get(name, NAV_PHOTOS["Overview"])
            photo_url = f"https://images.unsplash.com/{photo_id}?auto=format&fit=crop&w=760&h=360&q=80"
            st.markdown(
                f'<div class="module-card module-{color}">'
                f'<div class="module-photo"><img src="{photo_url}" alt="{html_escape(name)} workspace illustration" loading="lazy"></div>'
                f'<div class="module-icon">{icon}</div><div class="module-title">{html_escape(name)}</div>'
                f'<div class="module-sub">{html_escape(desc)}</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("Open workspace  →", key=f"overview_open_{name}", use_container_width=True):
                set_active_page(name)
                st.rerun()


def students_page():
    heading("PEOPLE • STUDENT INFORMATION SYSTEM","Students & enrolment","Search student records, review school placement and add new students to the selected school.")
    try:
        df, live = students_frame()
    except (requests.RequestException, RuntimeError) as exc:
        st.error(f"Student records could not be loaded: {exc}")
        return
    st.markdown(f'<span class="tag {"tag-teal" if live else "tag-amber"}">{"LIVE DJANGO RECORDS" if live else "DEMO DATA · SESSION ONLY"}</span>',unsafe_allow_html=True)
    if not live:
        st.caption("Demo changes are temporary. Sign in through the Django API to use persistent, school-specific student records.")
    search_col, grade_col, status_col = st.columns([2,1,1])
    search = search_col.text_input("Search directory",placeholder="Name, admission number, email…")
    grades = ["All grades"] + sorted(df["grade"].dropna().astype(str).unique().tolist()) if not df.empty and "grade" in df else ["All grades"]
    grade = grade_col.selectbox("Grade",grades)
    status = status_col.selectbox("Status",["All statuses","active","inactive","withdrawn"])
    filtered = df.copy()
    if search and not filtered.empty:
        filtered = filtered[filtered.astype(str).apply(lambda col:col.str.contains(search,case=False,na=False)).any(axis=1)]
    if grade!="All grades" and "grade" in filtered: filtered=filtered[filtered["grade"]==grade]
    if status!="All statuses" and "status" in filtered: filtered=filtered[filtered["status"]==status]
    st.caption(f"{len(filtered)} records shown")
    if filtered.empty: st.info("No students match those filters.")
    else:
        visible=[c for c in ["id","name","admission_number","grade","section","email","status","attendance","average"] if c in filtered.columns]
        st.dataframe(filtered[visible],use_container_width=True,hide_index=True)
    st.download_button("Download filtered CSV",filtered.to_csv(index=False).encode("utf-8"),"northstar-students.csv","text/csv")
    if live and not df.empty and "record_id" in df.columns:
        with st.expander("✉ Invite a student to create a secure Northstar account", expanded=False):
            invite_rows = df[df["record_id"].notna()].copy()
            invite_options = {
                f'{row.get("first_name", "")} {row.get("last_name", "")} · {row.get("admission_number", "")}': str(row["record_id"])
                for _, row in invite_rows.iterrows()
            }
            if invite_options:
                chosen_student = st.selectbox("Student record", list(invite_options), key="student_invite_choice")
                st.caption("The invitation is sent only to the email already recorded on the selected student profile. The student creates their own username and password through a one-time link.")
                if st.button("Send student invitation", type="primary", key="send_student_invitation"):
                    try:
                        result = api_request("POST", f'/api/students/{invite_options[chosen_student]}/invite/', json={})
                        st.success(result.get("detail", "Invitation sent."))
                    except requests.HTTPError as exc:
                        st.error(f"Invitation was not sent. Check the student's email and school email configuration. ({exc.response.status_code})")
                    except (requests.RequestException, RuntimeError) as exc:
                        st.error(str(exc))
            else:
                st.info("No student records are available to invite.")

    with st.expander("＋ Register a student",expanded=False):
        with st.form("register_student"):
            a,b,c=st.columns(3)
            first=a.text_input("First name")
            last=b.text_input("Last name")
            admission=c.text_input("Admission number",placeholder="e.g. NS-2026-001")
            d,e,f=st.columns(3)
            email=d.text_input("Email (optional)")
            new_grade=e.selectbox("Grade",[f"Grade {n}" for n in range(1,13)])
            section=f.selectbox("Section",["A","B","C","D"])
            save=st.form_submit_button("Save student record",type="primary")
            if save:
                if not first.strip() or not last.strip() or not admission.strip():
                    st.error("First name, last name and admission number are required.")
                elif live:
                    try:
                        api_request("POST","/api/students/",json={"first_name":first.strip(),"last_name":last.strip(),"admission_number":admission.strip(),"email":email.strip(),"grade":new_grade,"section":section})
                        st.success("Student saved to the selected school's database.")
                        st.rerun()
                    except requests.HTTPError as exc:
                        st.error(f"The API rejected this record. Check the admission number and your school permissions. ({exc.response.status_code})")
                    except (requests.RequestException,RuntimeError) as exc: st.error(str(exc))
                else:
                    new={"id":admission.strip(),"first_name":first.strip(),"last_name":last.strip(),"grade":new_grade,"section":section,"email":email.strip(),"attendance":100,"average":0,"status":"active"}
                    st.session_state.demo_students=pd.concat([st.session_state.demo_students,pd.DataFrame([new])],ignore_index=True)
                    st.success("Added to this browser session only. Sign in to save to a school database.")
                    st.rerun()


def admissions_page():
    heading("STUDENT LIFECYCLE • ADMISSIONS", "Admissions & enrolment",
            "Manage applications from first enquiry through review, offer and enrolment.")
    if API_BASE and st.session_state.api_token:
        try:
            records = api_records("/api/admissions/")
            a,b,c1,d=st.columns(4)
            stages = ["submitted","under_review","offered","accepted"]
            labels = ["Submitted","Under review","Offers made","Accepted"]
            for col,label,status_value in zip([a,b,c1,d],labels,stages):
                with col:
                    metric_card(label,str(sum(1 for row in records if row.get("status")==status_value)),
                                "Live school records","✦")
            st.markdown("")
            with st.expander("＋ Register a new application", expanded=not records):
                with st.form("live_admission_form"):
                    left,right=st.columns(2)
                    with left:
                        number=st.text_input("Application number")
                        first=st.text_input("Applicant first name")
                        last=st.text_input("Applicant last name")
                        grade=st.selectbox("Applying for grade",["Early Years","Grade 1","Grade 2","Grade 3","Grade 4","Grade 5","Grade 6","Grade 7","Grade 8","Grade 9","Grade 10","Grade 11","Grade 12"])
                    with right:
                        guardian=st.text_input("Parent / guardian name")
                        email=st.text_input("Guardian email")
                        phone=st.text_input("Guardian phone")
                        status=st.selectbox("Application status",["draft","submitted","under_review"])
                    submitted=st.form_submit_button("Save application",type="primary")
                    if submitted:
                        payload={"application_number":number.strip(),"applicant_first_name":first.strip(),"applicant_last_name":last.strip(),"applying_for_grade":grade,"guardian_name":guardian.strip(),"guardian_email":email.strip(),"guardian_phone":phone.strip(),"status":status}
                        if not all([number.strip(),first.strip(),last.strip(),guardian.strip(),email.strip()]):
                            st.error("Complete the application number, applicant name and guardian contact details.")
                        else:
                            try:
                                api_request("POST","/api/admissions/",json=payload)
                                st.success("Application saved to this school's database.")
                                st.rerun()
                            except requests.HTTPError as exc:
                                st.error(f"Could not save application: {exc.response.text[:300]}")
            if records:
                frame=pd.DataFrame(records)
                columns=[x for x in ["application_number","applicant_first_name","applicant_last_name","applying_for_grade","guardian_name","status","created_at"] if x in frame]
                st.dataframe(frame[columns],use_container_width=True,hide_index=True)
                st.markdown("#### Application review & enrolment")
                for application in records:
                    applicant = str(application.get("applicant_first_name", "")) + " " + str(application.get("applicant_last_name", ""))
                    with st.expander(str(application.get("application_number", "Application")) + " · " + applicant.strip() + " · " + str(application.get("status", "draft")).replace("_", " ").title()):
                        st.caption("Applying for " + str(application.get("applying_for_grade", "a place")) + " · Guardian: " + str(application.get("guardian_name", "")) + " · " + str(application.get("guardian_email", "")))
                        current_status = application.get("status", "draft")
                        next_steps = {
                            "draft": [("Submit application", "submitted")],
                            "submitted": [("Begin review", "under_review")],
                            "under_review": [("Make offer", "offered"), ("Reject application", "rejected")],
                            "offered": [("Accept offer", "accepted"), ("Reject application", "rejected")],
                        }
                        actions = next_steps.get(current_status, [])
                        if current_status == "accepted" and not application.get("student"):
                            if st.button("Complete enrolment & create student record", key="enrol_application_" + str(application["id"]), type="primary"):
                                try:
                                    result = api_request("POST", "/api/admissions/" + str(application["id"]) + "/enroll/", json={})
                                    st.success("Enrolment complete. Admission number: " + str(result.get("admission_number", "")))
                                    st.rerun()
                                except requests.HTTPError as exc:
                                    st.error("Enrolment could not be completed: " + exc.response.text[:300])
                        elif actions:
                            action_cols = st.columns(len(actions))
                            for index, action in enumerate(actions):
                                label, next_status = action
                                if action_cols[index].button(label, key="admission_" + str(application["id"]) + "_" + next_status, type="primary" if next_status != "rejected" else "secondary"):
                                    try:
                                        api_request("PATCH", "/api/admissions/" + str(application["id"]) + "/", json={"status": next_status})
                                        st.success("Application moved to " + next_status.replace("_", " ") + ".")
                                        st.rerun()
                                    except requests.HTTPError as exc:
                                        st.error("Status was not changed: " + exc.response.text[:300])
                        elif current_status == "enrolled":
                            st.success("Enrolled · Student record " + str(application.get("student", "created")))
                        else:
                            st.caption("This application is in a closed state.")
            else:
                st.info("No applications have been recorded for this school yet.")
            return
        except requests.RequestException as exc:
            st.error(f"Admissions service is temporarily unavailable: {exc}")
            return
    a,b,c1,d=st.columns(4)
    for col,label,value,note,icon in zip([a,b,c1,d],["New enquiries","Applications","Awaiting documents","Offers accepted"],["28","16","6","9"],["Demo only","Demo only","Demo only","Demo only"],["✧","▤","◷","✓"]):
        with col: metric_card(label,value,note,icon)
    panel_title("Admissions pipeline","Preview data only — connect the Django API to save school applications.")
    stages=pd.DataFrame({"Stage":["Enquiry","Application started","Documents review","Assessment","Offer made","Enrolled"],"Applicants":[28,22,16,12,10,9]})
    fig=px.funnel(stages,x="Applicants",y="Stage",color="Stage",color_discrete_sequence=["#536cf2","#8a63e8","#dc6b9c","#e0a13e","#20a994","#54a7d8"])
    fig.update_layout(height=340,showlegend=False,paper_bgcolor="white",margin=dict(l=10,r=10,t=20,b=10))
    st.plotly_chart(fig,use_container_width=True)
    st.info("Sign in to a connected school workspace to create and manage persistent applications.")

def people_page(kind):
    is_guardian = kind == "Parents & Guardians"
    heading(
        "COMMUNITY • FAMILY RELATIONSHIPS" if is_guardian else "PEOPLE • FACULTY & STAFF",
        kind,
        "Keep family relationships, campus assignments and staff records organised in one secure school workspace.",
    )
    if API_BASE and st.session_state.api_token:
        endpoint = "/api/guardians/" if is_guardian else "/api/staff/"
        try:
            records = api_records(endpoint)
            campuses = [] if is_guardian else api_records("/api/campuses/")
            departments = [] if is_guardian else api_records("/api/departments/")
            students = api_records("/api/students/") if is_guardian else []
            guardian_links = api_records("/api/student-guardians/") if is_guardian else []
            a, b, c = st.columns(3)
            with a:
                metric_card("Records", str(len(records)), "Active school records", "♡" if is_guardian else "♙")
            with b:
                metric_card("Campuses", "—" if is_guardian else str(len(campuses)), "Physical school sites", "⌂")
            with c:
                metric_card("Workspace", st.session_state.active_school["name"], "Selected institution", "✦")

            if not is_guardian and st.session_state.active_school.get("role") in {"owner", "admin"}:
                with st.expander("＋ Create a department", expanded=False):
                    with st.form("northstar_create_department"):
                        department_name = st.text_input("Department name")
                        department_code = st.text_input("Department code")
                        department_description = st.text_input("Department purpose (optional)")
                        save_department = st.form_submit_button("Create department", type="primary")
                        if save_department:
                            if not department_name.strip() or not department_code.strip():
                                st.error("Department name and code are required.")
                            else:
                                try:
                                    api_request("POST", "/api/departments/", json={
                                        "name": department_name.strip(),
                                        "code": department_code.strip().upper(),
                                        "description": department_description.strip(),
                                    })
                                    st.success("Department created.")
                                    st.rerun()
                                except requests.HTTPError as exc:
                                    st.error(f"Department was not created: {exc.response.text[:300]}")

                with st.expander("＋ Register a campus", expanded=not campuses):
                    with st.form("northstar_create_campus"):
                        campus_name = st.text_input("Campus name")
                        campus_code = st.text_input("Campus code", help="A short unique code within this school.")
                        campus_address = st.text_input("Street address")
                        campus_city = st.text_input("City")
                        campus_region = st.text_input("State / province")
                        campus_country = st.text_input("Country")
                        campus_phone = st.text_input("Campus phone")
                        campus_email = st.text_input("Campus email")
                        campus_main = st.checkbox("Set as the school's main campus", value=not campuses)
                        save_campus = st.form_submit_button("Create campus", type="primary")
                        payload = {
                            "name": campus_name.strip(), "code": campus_code.strip().upper(),
                            "address": campus_address.strip(), "city": campus_city.strip(),
                            "region": campus_region.strip(), "country": campus_country.strip(),
                            "phone": campus_phone.strip(), "email": campus_email.strip(),
                            "is_main": campus_main,
                        }
                        if save_campus:
                            if not payload["name"] or not payload["code"]:
                                st.error("Campus name and campus code are required.")
                            else:
                                try:
                                    api_request("POST", "/api/campuses/", json=payload)
                                    st.success("Campus created and saved to the school's database.")
                                    st.rerun()
                                except requests.HTTPError as exc:
                                    st.error(f"Campus was not created: {exc.response.text[:300]}")

            with st.expander("＋ Add guardian" if is_guardian else "＋ Add staff member"):
                with st.form("live_people_" + ("guardian" if is_guardian else "staff")):
                    if is_guardian:
                        full_name = st.text_input("Guardian full name")
                        email = st.text_input("Email address")
                        phone = st.text_input("Phone number")
                        relationship = st.selectbox("Relationship", ["Parent", "Mother", "Father", "Guardian", "Other"])
                        student_options = {
                            f'{item.get("first_name", "")} {item.get("last_name", "")} · {item.get("admission_number", "")} · {item.get("grade", "")}': str(item["id"])
                            for item in students
                        }
                        teacher_mode = st.session_state.active_school.get("role") == "teacher"
                        student_labels = list(student_options)
                        if teacher_mode:
                            selected_student = st.selectbox("Student this guardian belongs to", student_labels) if student_labels else None
                            if not student_labels:
                                st.warning("No students are currently assigned to your teaching classes. Ask the school office to confirm your class assignments.")
                        else:
                            selected_student = st.selectbox("Link to a student (optional)", ["Link later"] + student_labels)
                        save = st.form_submit_button("Save guardian and link student", type="primary")
                        payload = {"full_name": full_name.strip(), "email": email.strip(), "phone": phone.strip(), "relationship": relationship}
                        if selected_student and selected_student != "Link later":
                            payload["student_id"] = student_options[selected_student]
                        valid = bool(full_name.strip() and (not teacher_mode or selected_student))
                    else:
                        employee_number = st.text_input("Employee number")
                        full_name = st.text_input("Full name")
                        email = st.text_input("Work email")
                        department_options = {"Select a department": None}
                        department_options.update({item["name"]: item["id"] for item in departments})
                        department_label = st.selectbox("Department", list(department_options))
                        job_title = st.text_input("Job title")
                        campus_options = {"Unassigned": None}
                        campus_options.update({
                            f'{item["name"]} · {item["code"]}': item["id"]
                            for item in campuses
                        })
                        campus_label = st.selectbox("Assigned campus", list(campus_options))
                        joined_on = st.date_input("Employment start date", value=None)
                        save = st.form_submit_button("Save staff record", type="primary")
                        payload = {
                            "employee_number": employee_number.strip(), "full_name": full_name.strip(),
                            "email": email.strip(),
                            "department": next((item["name"] for item in departments if item["id"] == department_options[department_label]), ""),
                            "department_record": department_options[department_label],
                            "job_title": job_title.strip(), "campus": campus_options[campus_label],
                            "joined_on": joined_on.isoformat() if joined_on else None,
                        }
                        valid = bool(employee_number.strip() and full_name.strip() and job_title.strip())
                    if save:
                        if not valid:
                            st.error("Complete the required fields.")
                        else:
                            try:
                                api_request("POST", endpoint, json=payload)
                                st.success("Guardian record saved" + (" and linked to the selected student." if is_guardian and payload.get("student_id") else " to the active school's database."))
                                st.rerun()
                            except requests.HTTPError as exc:
                                st.error(f"Could not save record: {exc.response.text[:300]}")
            if not is_guardian:
                st.markdown("#### Campus directory")
                if campuses:
                    campus_frame = pd.DataFrame(campuses)
                    preferred = [column for column in ["name", "code", "city", "region", "country", "phone", "email", "is_main"] if column in campus_frame.columns]
                    st.dataframe(campus_frame[preferred], use_container_width=True, hide_index=True)
                else:
                    st.info("Register your first campus to establish the school's physical locations.")
            if not is_guardian and st.session_state.active_school.get("role") in {"owner", "admin"}:
                invite_candidates = [item for item in records if not item.get("user") and str(item.get("email", "")).strip()]
                if invite_candidates:
                    with st.expander("✉ Invite a staff member to activate their account"):
                        candidate_options = {
                            f'{item.get("full_name", "Staff member")} · {item.get("email", "")}': item
                            for item in invite_candidates
                        }
                        with st.form("northstar_staff_invitation"):
                            selected_staff_label = st.selectbox("Staff member", list(candidate_options))
                            invitation_role = st.selectbox(
                                "Account role",
                                ["teacher", "department_head", "principal", "admin"] if st.session_state.active_school.get("role") == "owner" else ["teacher", "department_head"],
                                format_func=lambda value: {"teacher": "Teacher", "department_head": "Department head", "principal": "Principal", "admin": "Administrator"}[value],
                            )
                            send_invitation = st.form_submit_button("Send secure invitation", type="primary")
                            if send_invitation:
                                try:
                                    result = api_request(
                                        "POST",
                                        f'/api/staff/{candidate_options[selected_staff_label]["id"]}/invite/',
                                        json={"role": invitation_role},
                                    )
                                    st.success(result.get("detail", "Invitation sent to the staff member's recorded work email."))
                                except requests.HTTPError as exc:
                                    st.error(f"Invitation was not sent: {exc.response.text[:300]}")

            if not is_guardian and st.session_state.active_school.get("role") in {"owner", "admin", "principal"}:
                st.markdown("#### Account activation & onboarding")
                activation_rows = [{
                    "Staff member": item.get("full_name", ""),
                    "Work email": item.get("email", ""),
                    "Department": next((d.get("name", "") for d in departments if str(d.get("id")) == str(item.get("department_record"))), "Unassigned"),
                    "Campus": next((c.get("name", "") for c in campuses if str(c.get("id")) == str(item.get("campus"))), "Unassigned"),
                    "Account": item.get("account_status", "Not activated"),
                    "Invitation": item.get("invitation_status", "Not invited"),
                    "Profile": item.get("profile_status", "Needs completion"),
                    "Profile complete": str(item.get("profile_completion", 0)) + "%",
                    "Invitation expires": item.get("invitation_expires_at") or "—",
                } for item in records]
                if activation_rows:
                    activation_frame = pd.DataFrame(activation_rows)
                    st.dataframe(activation_frame, use_container_width=True, hide_index=True)
                    active_count = sum(1 for item in records if item.get("account_status") == "Active")
                    pending_count = sum(1 for item in records if item.get("invitation_status") == "Pending")
                    st.caption(f"{active_count} activated accounts · {pending_count} invitations awaiting activation · {len(records) - active_count} profiles still to onboard")
                else:
                    st.info("Add staff profiles to begin account onboarding.")
                if st.session_state.active_school.get("role") in {"owner", "admin", "principal"}:
                    try:
                        audit_rows = api_records("/api/audit-events/")[:8]
                        if audit_rows:
                            st.markdown("#### Recent administrative activity")
                            audit_frame = pd.DataFrame([{
                                "Action": row.get("action", "").replace("_", " ").title(),
                                "Record": row.get("object_type", ""),
                                "When": row.get("created_at", ""),
                                "Actor": row.get("actor", "System"),
                            } for row in audit_rows])
                            st.dataframe(audit_frame, use_container_width=True, hide_index=True)
                    except requests.RequestException:
                        st.caption("Administrative activity history is temporarily unavailable.")

            st.markdown("#### " + ("Guardian directory" if is_guardian else "Staff directory"))
            if records:
                frame = pd.DataFrame(records)
                if is_guardian:
                    student_names = {
                        str(item.get("id")): f'{item.get("first_name", "")} {item.get("last_name", "")} · {item.get("admission_number", "")}'
                        for item in students
                    }
                    linked_rows = []
                    for link in guardian_links:
                        guardian_record = next((item for item in records if str(item.get("id")) == str(link.get("guardian"))), None)
                        if guardian_record:
                            linked_rows.append({
                                "Guardian": guardian_record.get("full_name", ""),
                                "Student": student_names.get(str(link.get("student")), "Assigned student"),
                                "Relationship": guardian_record.get("relationship", ""),
                                "Primary contact": "Yes" if link.get("is_primary") else "No",
                                "Academic updates": "On" if link.get("receives_academic_updates", True) else "Off",
                                "Fee updates": "On" if link.get("receives_billing_updates", True) else "Off",
                            })
                    st.markdown("#### Student–guardian relationships")
                    if linked_rows:
                        st.dataframe(pd.DataFrame(linked_rows), use_container_width=True, hide_index=True)
                    else:
                        st.info("No student–guardian relationships have been recorded yet.")
                    if students and records:
                        with st.expander("＋ Link an existing guardian to another student"):
                            guardian_options = {
                                f'{item.get("full_name", "Guardian")} · {item.get("email", "")}': str(item["id"])
                                for item in records
                            }
                            student_options_for_link = {
                                f'{item.get("first_name", "")} {item.get("last_name", "")} · {item.get("admission_number", "")} · {item.get("grade", "")}': str(item["id"])
                                for item in students
                            }
                            with st.form("northstar_link_existing_guardian"):
                                chosen_guardian_label = st.selectbox("Guardian", list(guardian_options))
                                chosen_student_label = st.selectbox("Student", list(student_options_for_link))
                                primary_link = st.checkbox("Set as primary guardian for this student")
                                link_existing = st.form_submit_button("Create student–guardian link", type="primary")
                                if link_existing:
                                    try:
                                        api_request("POST", "/api/student-guardians/", json={
                                            "guardian": guardian_options[chosen_guardian_label],
                                            "student": student_options_for_link[chosen_student_label],
                                            "is_primary": primary_link,
                                        })
                                        st.success("Guardian linked to the selected student.")
                                        st.rerun()
                                    except requests.HTTPError as exc:
                                        st.error(f"Relationship was not created: {exc.response.text[:300]}")
                if not is_guardian and "department_record" in frame.columns:
                    department_names = {str(item["id"]): item["name"] for item in departments}
                    frame["department_record"] = frame["department_record"].map(lambda value: department_names.get(str(value), "Unassigned") if value else "Unassigned")
                if not is_guardian and "campus" in frame.columns:
                    campus_names = {str(item["id"]): item["name"] for item in campuses}
                    frame["campus"] = frame["campus"].map(lambda value: campus_names.get(str(value), "Unassigned") if value else "Unassigned")
                st.dataframe(frame, use_container_width=True, hide_index=True)
            else:
                st.info("No records have been added to this school's workspace yet.")

            if is_guardian and st.session_state.active_school.get("role") in {"owner", "admin"}:
                linkable = [item for item in records if not item.get("user") and str(item.get("email", "")).strip()]
                if linkable:
                    options = {f'{item.get("full_name", "Guardian")} · {item.get("email", "")}': item for item in linkable}
                    with st.expander("🔐 Link an existing guardian login"):
                        st.caption("The guardian must already have a Northstar account using the exact email stored on this school record.")
                        with st.form("northstar_guardian_account_link"):
                            chosen_guardian = st.selectbox("Guardian record", list(options))
                            confirmed = st.checkbox("I have independently verified this guardian's identity and control of the recorded email using the school's approved process.")
                            link_account = st.form_submit_button("Verify and link account", type="primary")
                            if link_account:
                                if not confirmed:
                                    st.error("Confirm the school's identity-verification step before linking.")
                                else:
                                    try:
                                        api_request("POST", f'/api/guardians/{options[chosen_guardian]["id"]}/link-account/', json={"confirm_identity": True})
                                        st.success("Guardian account linked. The guardian can now access their permitted family portal.")
                                        st.rerun()
                                    except requests.HTTPError as exc:
                                        st.error(f"Account was not linked: {exc.response.text[:300]}")
            return
        except requests.RequestException as exc:
            st.error(f"Could not load records: {exc}")
            return
    st.info("This is a fictional-data preview. Sign in after the Django service is connected to save real school records.")
    if is_guardian:
        st.dataframe(pd.DataFrame([{"Guardian":"Samina Khan","Learner":"Aisha Khan","Relationship":"Mother","Portal":"Preview"},{"Guardian":"Imran Ahmed","Learner":"Hamza Ahmed","Relationship":"Father","Portal":"Preview"}]),use_container_width=True,hide_index=True)
    else:
        st.dataframe(pd.DataFrame(SEED_STAFF),use_container_width=True,hide_index=True)

def family_portal_page():
    heading(
        "NORTHSTAR • FAMILY CONNECTION",
        "Your Family Portal",
        "A private view of the children linked to your guardian account and the updates your school has shared.",
    )
    if not (API_BASE and st.session_state.api_token and st.session_state.active_school):
        st.info("Sign in through your school's connected Northstar account to access your private family information.")
        return
    if st.session_state.active_school.get("role") != "guardian":
        st.warning("The Family Portal is available to guardian accounts only.")
        return

    try:
        payload = api_request("GET", "/api/guardian-portal/")
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 403:
            st.info("Your account is not linked to a guardian record yet. Please contact your school's administration to complete identity verification and account linking.")
        else:
            st.error("Your family information could not be loaded. Please contact the school if this continues.")
        return
    except requests.RequestException:
        st.error("The family service is temporarily unavailable. Please try again shortly.")
        return

    children = payload.get("children", [])
    announcements = payload.get("announcements", [])
    panel_title("Your linked children", "Only children connected to your verified guardian record appear here.")
    if not children:
        st.info("No active child records are currently linked to this account. Contact the school office if you believe this is incorrect.")
    for child in children:
        with st.container(border=True):
            name = f'{child.get("first_name", "")} {child.get("last_name", "")}'.strip()
            left, right = st.columns([3, 1])
            with left:
                st.markdown(f"**{html_escape(name)}**")
                st.caption(
                    f'{html_escape(str(child.get("grade") or "Grade not set"))} · '
                    f'Section {html_escape(str(child.get("section") or "—"))} · '
                    f'{html_escape(str(child.get("relationship") or "Guardian"))}'
                )
            with right:
                st.caption("Primary contact" if child.get("is_primary_contact") else "Linked guardian")
            attendance = child.get("attendance")
            if not child.get("academic_updates_enabled"):
                st.info("The school has not enabled academic updates for this guardian relationship.")
            elif attendance is None or not attendance.get("total_sessions"):
                st.caption("No attendance records are available yet.")
            else:
                cols = st.columns(4)
                with cols[0]:
                    metric_card("Attendance", f'{attendance.get("attendance_rate", 0):.1f}%', "Present or late", "✓")
                with cols[1]:
                    metric_card("Present", str(attendance.get("present", 0)), "Recorded sessions", "✓")
                with cols[2]:
                    metric_card("Absent", str(attendance.get("absent", 0)), "Recorded sessions", "!")
                with cols[3]:
                    metric_card("Late", str(attendance.get("late", 0)), "Recorded sessions", "◷")

    if children:
        panel_title("Attendance statements", "Download a concise attendance summary for each linked child.")
        for child in children:
            attendance = child.get("attendance") or {}
            if not child.get("academic_updates_enabled") or not attendance.get("total_sessions"):
                continue
            child_name = f'{child.get("first_name", "")} {child.get("last_name", "")}'.strip() or "Learner"
            from io import BytesIO
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import mm
            from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=18*mm, bottomMargin=18*mm)
            styles = getSampleStyleSheet()
            story = [
                Paragraph("STUDENT ATTENDANCE STATEMENT", styles["Title"]),
                Paragraph(html_escape(st.session_state.active_school.get("name", "School")), styles["Heading2"]),
                Spacer(1, 8*mm),
                Paragraph(f"Learner: {html_escape(child_name)}", styles["BodyText"]),
                Paragraph(f"Grade: {html_escape(str(child.get('grade') or 'Not set'))} · Section: {html_escape(str(child.get('section') or '—'))}", styles["BodyText"]),
                Spacer(1, 6*mm),
            ]
            rows = [
                ["Attendance measure", "Recorded total"],
                ["Attendance rate", f"{attendance.get('attendance_rate', 0):.1f}%"],
                ["Present", str(attendance.get("present", 0))],
                ["Absent", str(attendance.get("absent", 0))],
                ["Late", str(attendance.get("late", 0))],
                ["Total sessions", str(attendance.get("total_sessions", 0))],
            ]
            table = Table(rows, colWidths=[85*mm, 75*mm])
            table.setStyle(TableStyle([
                ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#26375a")),
                ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                ("GRID", (0,0), (-1,-1), .5, colors.HexColor("#dce3ef")),
                ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f4f7fb")]),
                ("PADDING", (0,0), (-1,-1), 8),
            ]))
            story.extend([table, Spacer(1, 8*mm), Paragraph("This statement reflects the attendance summary currently shared by the school. Contact the school office if a correction is required.", styles["BodyText"])])
            doc.build(story)
            st.download_button(
                f"Download {child_name}'s attendance PDF",
                data=buffer.getvalue(),
                file_name=f"northstar-attendance-{child.get('admission_number', str(child.get('id', 'learner')))}.pdf",
                mime="application/pdf",
                key=f"family_attendance_pdf_{child.get('id')}",
            )

    fee_children = [child for child in children if child.get("fee_invoices")]
    panel_title("Fee statements & receipts", "View invoices and confirmed payments for children linked to your guardian account.")
    if not fee_children:
        st.info("There are no fee invoices available for your linked children.")
    for child in fee_children:
        child_name = f'{child.get("first_name", "")} {child.get("last_name", "")}'.strip() or "Learner"
        invoices = child.get("fee_invoices", [])
        with st.expander(f"{child_name} · {len(invoices)} invoice(s)", expanded=True):
            fee_rows = [{
                "Invoice": item.get("invoice_number", ""),
                "Description": item.get("description", ""),
                "Due date": item.get("due_date", ""),
                "Amount (PKR)": float(item.get("amount_due", 0)),
                "Paid (PKR)": float(item.get("amount_paid", 0)),
                "Balance (PKR)": float(item.get("balance", 0)),
                "Status": item.get("status", "").replace("_", " ").title(),
            } for item in invoices]
            st.dataframe(pd.DataFrame(fee_rows), use_container_width=True, hide_index=True)
            for invoice in invoices:
                if invoice.get("payments"):
                    st.caption(f'Receipts · {invoice.get("invoice_number", "Invoice")}')
                    receipt_rows = [{
                        "Date": payment.get("paid_on", ""),
                        "Amount (PKR)": float(payment.get("amount", 0)),
                        "Method": str(payment.get("method", "")).replace("_", " ").title(),
                        "Reference": payment.get("reference", ""),
                    } for payment in invoice["payments"]]
                    st.dataframe(pd.DataFrame(receipt_rows), use_container_width=True, hide_index=True)
            from io import BytesIO
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import mm
            from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=15*mm, leftMargin=15*mm, topMargin=16*mm, bottomMargin=16*mm)
            styles = getSampleStyleSheet()
            rows = [["Invoice", "Due date", "Billed", "Paid", "Balance", "Status"]]
            rows.extend([[str(item.get("invoice_number", "")), str(item.get("due_date", "")), f'{float(item.get("amount_due", 0)):,.2f}', f'{float(item.get("amount_paid", 0)):,.2f}', f'{float(item.get("balance", 0)):,.2f}', str(item.get("status", "")).replace("_", " ").title()] for item in invoices])
            table = Table(rows, repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#26375a")),
                ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                ("GRID", (0,0), (-1,-1), .4, colors.HexColor("#dce3ef")),
                ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f4f7fb")]),
                ("FONTSIZE", (0,0), (-1,-1), 8),
                ("PADDING", (0,0), (-1,-1), 6),
            ]))
            doc.build([
                Paragraph("FAMILY FEE STATEMENT", styles["Title"]),
                Paragraph(html_escape(st.session_state.active_school.get("name", "School")), styles["Heading2"]),
                Paragraph(f"Learner: {html_escape(child_name)}", styles["BodyText"]),
                Spacer(1, 7*mm), table,
                Spacer(1, 6*mm),
                Paragraph("This statement reflects invoices and payments currently recorded by the school. It is not a payment confirmation from a bank or payment gateway.", styles["BodyText"]),
            ])
            st.download_button(
                f"Download {child_name}'s fee statement · PDF",
                data=buffer.getvalue(),
                file_name=f'northstar-fees-{child.get("admission_number", child.get("id", "learner"))}.pdf',
                mime="application/pdf",
                key=f'family_fee_pdf_{child.get("id")}',
            )

    st.markdown("")
    panel_title("Published report cards", "Official results released by your school for children linked to this guardian account.")
    try:
        report_payload = api_request("GET", "/api/official-report-cards/")
        published_cards = [
            card for card in report_payload.get("cards", [])
            if card.get("status") == "published"
            and any(str(child.get("id")) == str(card.get("student", {}).get("id")) for child in children)
        ]
    except requests.RequestException:
        published_cards = []
        st.warning("Official report cards are temporarily unavailable. Your attendance and announcements remain available.")

    if not published_cards:
        st.info("No published report cards are available for your linked children yet.")
    else:
        for card in published_cards:
            student = card.get("student", {})
            period = card.get("academic_period", {})
            report_title = f'{student.get("name", "Learner")} · {period.get("name", "Reporting period")}'
            with st.expander(report_title, expanded=False):
                result_cols = st.columns(3)
                with result_cols[0]:
                    metric_card("Overall result", f'{card.get("overall_percentage") if card.get("overall_percentage") is not None else "—"}%', "Official published result", "↗")
                with result_cols[1]:
                    metric_card("Final grade", card.get("overall_grade") or "—", card.get("grading_scale", "School grading scale"), "A")
                with result_cols[2]:
                    metric_card("Subjects", str(len(card.get("subjects", []))), "Included in this report", "▤")
                subject_rows = [{
                    "Subject": item.get("subject", ""),
                    "Percentage": f'{item.get("percentage") if item.get("percentage") is not None else "—"}%',
                    "Grade": item.get("grade") or "—",
                    "Assessments": item.get("assessments_recorded", 0),
                    "Teacher feedback": item.get("teacher_comment") or "—",
                } for item in card.get("subjects", [])]
                if subject_rows:
                    st.dataframe(pd.DataFrame(subject_rows), use_container_width=True, hide_index=True)
                if card.get("teacher_comment"):
                    st.markdown("**Teacher's comment**")
                    st.write(card["teacher_comment"])
                if card.get("principal_comment"):
                    st.markdown("**Principal's comment**")
                    st.write(card["principal_comment"])
                pdf = _build_official_report_card_pdf(
                    card,
                    st.session_state.active_school.get("name", "School"),
                )
                st.download_button(
                    "Download official report card · PDF",
                    data=pdf,
                    file_name=f'northstar-report-{student.get("admission_number", card.get("id", "learner"))}.pdf',
                    mime="application/pdf",
                    key=f'family_report_pdf_{card.get("id")}',
                    use_container_width=True,
                )

    st.markdown("")
    panel_title("School announcements", "Published updates intended for all school members or parents and guardians.")
    if not announcements:
        st.info("There are no current family announcements.")
    for notice in announcements:
        with st.container(border=True):
            st.markdown(f'**{html_escape(str(notice.get("title", "School update")))}**')
            if notice.get("category"):
                st.caption(html_escape(str(notice["category"])))
            st.write(notice.get("message", ""))
            if notice.get("published_at"):
                st.caption(f'Published {str(notice["published_at"])[:10]}')


def academics_page():
    heading("ACADEMICS • CURRICULUM & LEARNING", "Classes & subjects",
            "Set up academic years, organise class sections and maintain the subject catalogue.")
    if not (API_BASE and st.session_state.api_token and st.session_state.active_school):
        st.info("Academic structure preview: sign in to create persistent academic years, classes and subjects for your school.")
        st.dataframe(pd.DataFrame([
            {"Class": "Grade 10 A", "Room": "B-204", "Subjects": "Mathematics · Physics · English"},
            {"Class": "Grade 10 B", "Room": "B-205", "Subjects": "Mathematics · Chemistry · English"},
            {"Class": "Grade 11 A", "Room": "C-301", "Subjects": "Mathematics · Physics · Computer Science"},
        ]), use_container_width=True, hide_index=True)
        return
    try:
        years = api_records("/api/academic-years/")
        classes = api_records("/api/classes/")
        subjects = api_records("/api/subjects/")
        campuses = api_records("/api/campuses/")
    except requests.RequestException as exc:
        st.error(f"Academic records could not be loaded: {exc}")
        return
    a1, a2, a3 = st.columns(3)
    with a1: metric_card("Academic years", str(len(years)), "Configured school years", "📅")
    with a2: metric_card("Classes", str(len(classes)), "Year groups and sections", "▦")
    with a3: metric_card("Subjects", str(len(subjects)), "School subject catalogue", "📚")
    year_tab, class_tab, subject_tab = st.tabs(["Academic years", "Classes", "Subjects"])
    with year_tab:
        if years:
            st.dataframe(pd.DataFrame(years), use_container_width=True, hide_index=True)
        with st.expander("＋ Add academic year"):
            with st.form("northstar_academic_year"):
                name = st.text_input("Academic year name", placeholder="2026–2027")
                x, y = st.columns(2)
                starts = x.date_input("Starts on", value=date(date.today().year, 8, 1))
                ends = y.date_input("Ends on", value=date(date.today().year + 1, 6, 30))
                current = st.checkbox("Set as current academic year")
                save = st.form_submit_button("Save academic year", type="primary")
                if save:
                    if not name.strip() or ends <= starts:
                        st.error("Enter a name and make sure the end date is after the start date.")
                    else:
                        try:
                            if current:
                                for year in years:
                                    if year.get("is_current"):
                                        api_request("PATCH", f'/api/academic-years/{year["id"]}/', json={"is_current": False})
                            api_request("POST", "/api/academic-years/", json={"name": name.strip(), "starts_on": starts.isoformat(), "ends_on": ends.isoformat(), "is_current": current})
                            st.success("Academic year saved.")
                            st.rerun()
                        except requests.RequestException as exc:
                            st.error(f"Could not save academic year: {exc}")
    with class_tab:
        if classes:
            st.dataframe(pd.DataFrame(classes), use_container_width=True, hide_index=True)
        else:
            st.info("Create an academic year before adding classes.")
        with st.expander("＋ Add class or section"):
            if not years:
                st.warning("Add an academic year first.")
            else:
                year_options = {f'{item.get("name", "Academic year")} · {item.get("starts_on", "")}': item for item in years}
                with st.form("northstar_add_class"):
                    name = st.text_input("Class name", placeholder="Grade 10 A")
                    x, y = st.columns(2)
                    grade = x.text_input("Grade level", placeholder="10")
                    section = y.text_input("Section", placeholder="A")
                    room = st.text_input("Room", placeholder="B-204")
                    year_label = st.selectbox("Academic year", list(year_options))
                    campus_options = {"School-wide / not assigned": None}
                    campus_options.update({f'{item["name"]} · {item["code"]}': item["id"] for item in campuses})
                    campus_label = st.selectbox("Campus", list(campus_options))
                    save = st.form_submit_button("Create class", type="primary")
                    if save:
                        if not name.strip() or not grade.strip():
                            st.error("Class name and grade level are required.")
                        else:
                            try:
                                api_request("POST", "/api/classes/", json={"name": name.strip(), "grade_level": grade.strip(), "section": section.strip(), "room": room.strip(), "academic_year": str(year_options[year_label]["id"]), "campus": campus_options[campus_label]})
                                st.success("Class created.")
                                st.rerun()
                            except requests.RequestException as exc:
                                st.error(f"Could not create class: {exc}")
    with subject_tab:
        if subjects:
            st.dataframe(pd.DataFrame(subjects), use_container_width=True, hide_index=True)
        else:
            st.info("No subjects have been added yet.")
        if classes and subjects:
            with st.expander("＋ Assign a subject to a class"):
                class_options = {f'{item.get("name", "Class")} · {item.get("grade_level", "")} {item.get("section", "")}': item for item in classes}
                subject_options = {f'{item.get("name", "Subject")} · {item.get("code", "")}': item for item in subjects}
                with st.form("northstar_class_subject"):
                    chosen_class = st.selectbox("Class", list(class_options))
                    chosen_subject = st.selectbox("Subject", list(subject_options))
                    periods = st.number_input("Periods per week", min_value=1, max_value=20, value=4)
                    save_assignment = st.form_submit_button("Assign subject", type="primary")
                    if save_assignment:
                        try:
                            api_request("POST", "/api/class-subjects/", json={"school_class": str(class_options[chosen_class]["id"]), "subject": str(subject_options[chosen_subject]["id"]), "weekly_periods": int(periods)})
                            st.success("Subject assigned to the selected class.")
                            st.rerun()
                        except requests.RequestException as exc:
                            st.error(f"Could not assign subject: {exc}")
        with st.expander("＋ Add subject"):
            with st.form("northstar_add_subject"):
                subject_name = st.text_input("Subject name", placeholder="Mathematics")
                code = st.text_input("Subject code", placeholder="MATH")
                save = st.form_submit_button("Save subject", type="primary")
                if save:
                    if not subject_name.strip():
                        st.error("Enter a subject name.")
                    else:
                        try:
                            api_request("POST", "/api/subjects/", json={"name": subject_name.strip(), "code": code.strip()})
                            st.success("Subject added to the school catalogue.")
                            st.rerun()
                        except requests.RequestException as exc:
                            st.error(f"Could not save subject: {exc}")

def timetable_page():
    heading("ACADEMIC OPERATIONS • SCHEDULING", "Timetable & room planner",
            "Review lesson allocations and schedule class subjects into the school week.")
    if not (API_BASE and st.session_state.api_token and st.session_state.active_school):
        st.info("Timetable preview: connect a school workspace to save lesson slots and room allocations.")
        days=["Monday","Tuesday","Wednesday","Thursday","Friday"]
        slots=["08:00–08:45","08:50–09:35","09:50–10:35","10:40–11:25","11:45–12:30","12:35–13:20"]
        subjects=["Mathematics","Physics","English","Computer Science","Chemistry","History"]
        timetable=[]
        for i,slot in enumerate(slots):
            row={"Period":slot}
            for j,day in enumerate(days):
                row[day]=subjects[(i+j)%len(subjects)]
            timetable.append(row)
        st.dataframe(pd.DataFrame(timetable),use_container_width=True,hide_index=True)
        return
    try:
        assignments=api_records("/api/class-subjects/")
        slots=api_records("/api/timetable/")
        classes={str(item.get("id")):item for item in api_records("/api/classes/")}
        subjects={str(item.get("id")):item for item in api_records("/api/subjects/")}
    except requests.RequestException as exc:
        st.error(f"Timetable records could not be loaded: {exc}")
        return
    assignment_lookup={}
    assignment_options={}
    for item in assignments:
        school_class=classes.get(str(item.get("school_class")), {})
        subject=subjects.get(str(item.get("subject")), {})
        label=f'{school_class.get("name","Class")} · {subject.get("name","Subject")}'
        assignment_lookup[str(item.get("id"))]=label
        assignment_options[label]=item
    if slots:
        rows=[]
        weekdays=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
        for item in slots:
            day_index=int(item.get("weekday",0))
            rows.append({"Class & subject":assignment_lookup.get(str(item.get("class_subject")),"Unassigned class subject"),"Day":weekdays[day_index] if 0<=day_index<7 else "—","Starts":item.get("starts_at",""),"Ends":item.get("ends_at",""),"Room":item.get("room","")})
        st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
    else:
        st.info("No lesson slots have been scheduled yet.")
    if not assignment_options:
        st.warning("Assign subjects to classes before scheduling lessons.")
        return
    with st.expander("＋ Add timetable slot"):
        with st.form("northstar_timetable_slot"):
            chosen=st.selectbox("Class · subject",list(assignment_options))
            weekday=st.selectbox("Day",["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"])
            x,y=st.columns(2)
            starts=x.time_input("Starts at",value=datetime.strptime("08:00","%H:%M").time())
            ends=y.time_input("Ends at",value=datetime.strptime("08:45","%H:%M").time())
            room=st.text_input("Room",placeholder="B-204")
            save=st.form_submit_button("Save lesson slot",type="primary")
            if save:
                if ends<=starts:
                    st.error("The end time must be later than the start time.")
                else:
                    try:
                        api_request("POST","/api/timetable/",json={"class_subject":str(assignment_options[chosen]["id"]),"weekday":["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"].index(weekday),"starts_at":starts.strftime("%H:%M:%S"),"ends_at":ends.strftime("%H:%M:%S"),"room":room.strip()})
                        st.success("Lesson slot saved to the school timetable.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Could not save timetable slot: {exc}")

def attendance_page():
    heading("DAILY OPERATIONS • ATTENDANCE","Attendance centre","Take a class register, review the day's attendance and keep a reliable record.")

    try:
        frame, live = students_frame()
    except (requests.RequestException, RuntimeError) as exc:
        st.error(f"Student records could not be loaded: {exc}")
        return

    if live:
        try:
            classes = api_records("/api/classes/")
            if not classes:
                st.info("No classes are configured for this school yet. Add an academic year and class before taking attendance.")
                return
            class_labels = [
                f'{item.get("name", "Unnamed class")} · {item.get("grade_level", "")} {item.get("section", "")}'.strip()
                for item in classes
            ]
            selected_label = st.selectbox("Class register", class_labels)
            selected_class = classes[class_labels.index(selected_label)]
            register_date = st.date_input("Register date", value=date.today())
            grade_value = str(selected_class.get("grade_level", "")).replace("Grade", "").strip().casefold()
            section_value = str(selected_class.get("section", "")).strip().casefold()

            if "grade" in frame:
                student_grades = frame["grade"].fillna("").astype(str).str.replace("Grade", "", regex=False).str.strip().str.casefold()
                subset = frame[student_grades == grade_value].copy()
            else:
                subset = frame.iloc[0:0].copy()
            if section_value and "section" in subset:
                subset = subset[subset["section"].fillna("").astype(str).str.strip().str.casefold() == section_value]
            if subset.empty:
                st.info("No students match this class's grade and section. Check the class setup and student placement.")
                return

            attendance_records = api_records("/api/attendance/")
            existing = {
                str(record.get("student")): record
                for record in attendance_records
                if str(record.get("school_class")) == str(selected_class.get("id"))
                and str(record.get("attendance_date")) == register_date.isoformat()
            }
            status_values = ["present", "absent", "late", "excused"]
            status_labels = ["Present", "Absent", "Late", "Excused"]
            role = st.session_state.active_school.get("role", "")
            can_mark = role in {"owner", "admin", "teacher"}
            st.caption(f'{len(subset)} learners · {selected_class.get("name", selected_label)} · {register_date.strftime("%d %b %Y")}')
            if not can_mark:
                st.info("This is a read-only attendance view for your school role.")

            selections = {}
            with st.form("live_attendance_register"):
                for _, student in subset.iterrows():
                    student_id = str(student.get("record_id", student.get("id", "")))
                    saved = existing.get(student_id, {})
                    saved_status = saved.get("status", "present")
                    default_index = status_values.index(saved_status) if saved_status in status_values else 0
                    student_name = f'{student.get("first_name", "")} {student.get("last_name", "")}'.strip()
                    chosen = st.selectbox(
                        student_name or "Student",
                        status_labels,
                        index=default_index,
                        key=f"live_att_{register_date}_{selected_class.get('id')}_{student_id}",
                        disabled=not can_mark,
                    )
                    selections[student_id] = chosen
                save = st.form_submit_button("Save attendance register", type="primary", disabled=not can_mark)

            if save:
                payload = {
                    "school_class": str(selected_class.get("id")),
                    "attendance_date": register_date.isoformat(),
                    "records": [
                        {
                            "student": student_id,
                            "status": status_values[status_labels.index(chosen)],
                        }
                        for student_id, chosen in selections.items()
                    ],
                }
                try:
                    result = api_request("POST", "/api/attendance/bulk/", json=payload)
                    st.success(
                        f'Saved the complete register: {result.get("saved_count", 0)} learner(s).'
                    )
                    st.rerun()
                except (requests.RequestException, RuntimeError) as exc:
                    st.error(f"The register was not saved. No partial attendance changes were applied. Details: {exc}")

            counts = [list(selections.values()).count(label) for label in status_labels]
            cols = st.columns(4)
            for col, label, count, icon in zip(cols, status_labels, counts, ["✓", "!", "◷", "＋"]):
                with col:
                    metric_card(label, str(count), "Current register", icon)
            st.caption("Attendance is saved to the selected school's Django database. Each learner can have one attendance record per day.")
            return
        except requests.RequestException as exc:
            st.error(f"Attendance records could not be loaded: {exc}")
            return

    if frame.empty:
        st.info("Add students to begin the attendance preview.")
        return
    st.caption("DEMO MODE · Attendance changes below are stored only in this session.")
    date_value=st.date_input("Register date",value=date.today())
    class_options=sorted(frame["grade"].dropna().astype(str).unique()) if "grade" in frame else []
    selected=st.selectbox("Class / grade",class_options) if class_options else None
    subset=frame[frame["grade"]==selected].copy() if selected else frame.copy()
    if "name" not in subset:
        subset["name"]=subset["first_name"].astype(str)+" "+subset["last_name"].astype(str)
    key=f"attendance_{date_value}_{selected}"
    if key not in st.session_state:
        st.session_state[key]={str(row.get("id",i)):"Present" for i,(_,row) in enumerate(subset.iterrows())}
    with st.form("attendance_register"):
        st.markdown(f"**{selected or 'All students'} · {len(subset)} learners**")
        for i,(_,row) in enumerate(subset.iterrows()):
            sid=str(row.get("id",i))
            st.session_state[key][sid]=st.selectbox(str(row["name"]),["Present","Absent","Late","Excused"],index=["Present","Absent","Late","Excused"].index(st.session_state[key].get(sid,"Present")),key=f"att_{key}_{sid}")
        save=st.form_submit_button("Save register (demo)",type="primary")
        if save:
            st.session_state.demo_attendance[key]=st.session_state[key].copy()
            st.success("Register saved to this session only.")
    statuses=list(st.session_state[key].values())
    a,b,c,d=st.columns(4)
    for col,label,count,icon in zip([a,b,c,d],["Present","Absent","Late","Excused"],[statuses.count(x) for x in ["Present","Absent","Late","Excused"]],["✓","!","◷","＋"]):
        with col:
            metric_card(label,str(count),"Current register",icon)

def gradebook_page():
    heading(
        "TEACHING & LEARNING • ASSESSMENT",
        "Exams & gradebook",
        "Create assessments, enter class results in one validated register and review saved marks.",
    )
    if not (API_BASE and st.session_state.api_token and st.session_state.active_school):
        st.info("The gradebook requires a connected school account. Preview mode does not create or store academic results.")
        return

    role = st.session_state.active_school.get("role", "")
    can_write = role in {"owner", "admin", "teacher"}
    try:
        assessments = api_records("/api/assessments/")
        assignments = api_records("/api/class-subjects/")
        classes = api_records("/api/classes/")
        subjects = api_records("/api/subjects/")
        students = api_records("/api/students/")
        enrollments = api_records("/api/enrollments/")
        grades = api_records("/api/grades/")
    except requests.RequestException as exc:
        st.error(f"Academic records could not be loaded: {exc}")
        return

    class_lookup = {str(item.get("id")): item for item in classes}
    subject_lookup = {str(item.get("id")): item for item in subjects}
    assignment_lookup = {str(item.get("id")): item for item in assignments}
    assignment_labels = {}
    for item in assignments:
        school_class = class_lookup.get(str(item.get("school_class")), {})
        subject = subject_lookup.get(str(item.get("subject")), {})
        label = f'{school_class.get("name", "Class")} · {subject.get("name", "Subject")}'
        assignment_labels[label] = item

    a, b, c = st.columns(3)
    with a: metric_card("Assessments", str(len(assessments)), "Saved in this school", "✎")
    with b: metric_card("Grade entries", str(len(grades)), "Recorded marks", "▤")
    with c: metric_card("Class subjects", str(len(assignments)), "Available assignments", "📚")

    if can_write and assignment_labels:
        with st.expander("＋ Create an assessment", expanded=not assessments):
            with st.form("northstar_create_assessment"):
                title = st.text_input("Assessment title", placeholder="Unit 1 · Mathematics")
                assignment_label = st.selectbox("Class and subject", list(assignment_labels))
                left, right = st.columns(2)
                assessment_date = left.date_input("Assessment date", value=date.today())
                maximum_score = right.number_input("Maximum score", min_value=0.5, max_value=10000.0, value=100.0, step=1.0)
                weight = st.slider("Weight in subject progress", min_value=0, max_value=100, value=100, step=5)
                create = st.form_submit_button("Create assessment", type="primary")
                if create:
                    if not title.strip():
                        st.error("Enter an assessment title.")
                    else:
                        try:
                            api_request("POST", "/api/assessments/", json={
                                "title": title.strip(),
                                "class_subject": str(assignment_labels[assignment_label]["id"]),
                                "assessment_date": assessment_date.isoformat(),
                                "maximum_score": f"{maximum_score:.2f}",
                                "weight_percent": f"{weight:.2f}",
                            })
                            st.success("Assessment created. You can now enter the class results below.")
                            st.rerun()
                        except requests.HTTPError as exc:
                            st.error(f"Assessment was not created. Check the selected class subject and permissions. ({exc.response.status_code})")
                        except requests.RequestException as exc:
                            st.error(f"Academic service error: {exc}")
    elif can_write:
        st.info("Create a class, subject and class-subject assignment before adding assessments.")

    if not assessments:
        st.info("No assessments have been created for this school yet.")
        return

    assessment_labels = {}
    for item in assessments:
        assignment = assignment_lookup.get(str(item.get("class_subject")), {})
        school_class = class_lookup.get(str(assignment.get("school_class")), {})
        subject = subject_lookup.get(str(assignment.get("subject")), {})
        label = f'{item.get("title", "Assessment")} · {school_class.get("name", "Class")} · {subject.get("name", "Subject")} · {item.get("assessment_date", "")}'
        assessment_labels[label] = item

    selected_label = st.selectbox("Assessment workspace", list(assessment_labels), key="northstar_gradebook_assessment")
    selected = assessment_labels[selected_label]
    assignment = assignment_lookup.get(str(selected.get("class_subject")), {})
    school_class = class_lookup.get(str(assignment.get("school_class")), {})
    subject = subject_lookup.get(str(assignment.get("subject")), {})
    st.caption(
        f'{school_class.get("name", "Class")} · {subject.get("name", "Subject")} · '
        f'Maximum score: {selected.get("maximum_score", "—")} · '
        f'Weight: {selected.get("weight_percent", "—")}%'
    )

    class_id = str(assignment.get("school_class", ""))
    class_enrollments = [
        item for item in enrollments
        if str(item.get("school_class")) == class_id and item.get("is_active", True)
    ]
    if class_enrollments:
        roster_ids = {str(item.get("student")) for item in class_enrollments}
        roster = [item for item in students if str(item.get("id")) in roster_ids and item.get("status") == "active"]
    else:
        grade_level = str(school_class.get("grade_level", "")).replace("Grade", "").strip().casefold()
        section = str(school_class.get("section", "")).strip().casefold()
        roster = [
            item for item in students
            if item.get("status") == "active"
            and str(item.get("grade", "")).replace("Grade", "").strip().casefold() == grade_level
            and (not section or str(item.get("section", "")).strip().casefold() == section)
        ]

    existing = {
        str(item.get("student")): item
        for item in grades if str(item.get("assessment")) == str(selected.get("id"))
    }
    if not roster:
        st.warning("There are no active students in this class roster. Check class enrolments or grade and section values.")
        return

    rows = []
    for student in roster:
        student_id = str(student.get("id"))
        grade_entry = existing.get(student_id, {})
        rows.append({
            "Student": f'{student.get("first_name", "")} {student.get("last_name", "")}'.strip(),
            "Admission number": student.get("admission_number", ""),
            "Score": float(grade_entry["score"]) if grade_entry.get("score") not in (None, "") else None,
            "Feedback": grade_entry.get("feedback", ""),
            "student_id": student_id,
        })

    if can_write:
        st.markdown("#### Enter or update marks")
        st.caption("Leave a score blank to leave that learner ungraded. Saving replaces only the submitted learners' entries.")
        edited = st.data_editor(
            pd.DataFrame(rows),
            hide_index=True,
            use_container_width=True,
            num_rows="fixed",
            column_order=["Student", "Admission number", "Score", "Feedback"],
            disabled=["Student", "Admission number", "student_id"],
            column_config={
                "Score": st.column_config.NumberColumn(
                    "Score", min_value=0.0,
                    max_value=float(selected.get("maximum_score") or 100),
                    step=0.5, format="%.2f",
                ),
                "Feedback": st.column_config.TextColumn("Feedback", max_chars=500),
                "student_id": None,
            },
            key=f'northstar_gradebook_editor_{selected["id"]}',
        )
        if st.button("Save gradebook", type="primary", key=f'northstar_save_gradebook_{selected["id"]}'):
            payload = []
            for index, row in edited.iterrows():
                score = row.get("Score")
                if pd.isna(score):
                    continue
                payload.append({
                    "student": str(rows[index]["student_id"]),
                    "score": f"{float(score):.2f}",
                    "feedback": str(row.get("Feedback") or "")[:500],
                })
            if not payload:
                st.error("Enter at least one score before saving.")
            else:
                try:
                    result = api_request("POST", "/api/grades/bulk/", json={
                        "assessment": str(selected["id"]),
                        "records": payload,
                    })
                    st.success(f'Saved {result.get("saved_count", len(payload))} grade entries.')
                    st.rerun()
                except requests.HTTPError as exc:
                    st.error(f"Gradebook was not saved. Check scores and class membership. ({exc.response.status_code})")
                except requests.RequestException as exc:
                    st.error(f"Academic service error: {exc}")
    else:
        st.info("This account can review academic results but cannot change marks.")
        st.dataframe(pd.DataFrame(rows).drop(columns=["student_id"]), use_container_width=True, hide_index=True)


def _build_official_report_card_pdf(card, school_name):
    from io import BytesIO
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=16 * mm, leftMargin=16 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
        title=f'Official report card - {card["student"]["name"]}',
        author="Northstar School OS",
    )
    base = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "NorthstarTitle", parent=base["Title"], fontName="Helvetica-Bold",
        fontSize=19, leading=23, textColor=colors.HexColor("#26375a"),
        alignment=TA_CENTER, spaceAfter=3 * mm,
    )
    school_style = ParagraphStyle(
        "NorthstarSchool", parent=base["Normal"], fontSize=10,
        leading=14, textColor=colors.HexColor("#65738b"), alignment=TA_CENTER,
    )
    body_style = ParagraphStyle(
        "NorthstarBody", parent=base["BodyText"], fontSize=9,
        leading=13, textColor=colors.HexColor("#273650"),
    )
    small_style = ParagraphStyle(
        "NorthstarSmall", parent=body_style, fontSize=8, leading=11,
    )
    story = [
        Paragraph("OFFICIAL ACADEMIC REPORT", title_style),
        Paragraph(html_escape(school_name), school_style),
        Spacer(1, 7 * mm),
    ]
    student = card["student"]
    details = [
        ["Learner", student["name"], "Admission no.", student.get("admission_number", "")],
        ["Class", card.get("school_class", ""), "Academic year", card.get("academic_year", "")],
        ["Reporting period", card["academic_period"]["name"], "Grading scale", card.get("grading_scale", "")],
        ["Overall result", f'{card.get("overall_percentage") if card.get("overall_percentage") is not None else "—"}%', "Final grade", card.get("overall_grade") or "—"],
    ]
    details_table = Table(details, colWidths=[27*mm, 62*mm, 30*mm, 55*mm])
    details_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#f0f3fa")),
        ("BACKGROUND", (2,0), (2,-1), colors.HexColor("#f0f3fa")),
        ("TEXTCOLOR", (0,0), (0,-1), colors.HexColor("#65738b")),
        ("TEXTCOLOR", (2,0), (2,-1), colors.HexColor("#65738b")),
        ("FONTNAME", (0,0), (-1,-1), "Helvetica"),
        ("FONTNAME", (0,0), (0,-1), "Helvetica-Bold"),
        ("FONTNAME", (2,0), (2,-1), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("GRID", (0,0), (-1,-1), .4, colors.HexColor("#e2e7f0")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING", (0,0), (-1,-1), 7),
        ("RIGHTPADDING", (0,0), (-1,-1), 7),
        ("TOPPADDING", (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
    ]))
    story.extend([details_table, Spacer(1, 8 * mm), Paragraph("Subject performance", base["Heading2"])])
    rows = [["Subject", "Progress", "Grade", "Assessments", "Teacher feedback"]]
    for item in card.get("subjects", []):
        rows.append([
            Paragraph(html_escape(item.get("subject", "")), small_style),
            f'{item.get("percentage") if item.get("percentage") is not None else "—"}%',
            item.get("grade") or "—",
            str(item.get("assessments_recorded", 0)),
            Paragraph(html_escape(item.get("teacher_comment", "") or "—"), small_style),
        ])
    subject_table = Table(rows, repeatRows=1, colWidths=[38*mm, 22*mm, 17*mm, 22*mm, 75*mm])
    subject_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#26375a")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,0), 8),
        ("FONTSIZE", (1,1), (3,-1), 8),
        ("GRID", (0,0), (-1,-1), .45, colors.HexColor("#e1e7f0")),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f7f9fc")]),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 6),
        ("RIGHTPADDING", (0,0), (-1,-1), 6),
        ("TOPPADDING", (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
    ]))
    story.extend([subject_table, Spacer(1, 8 * mm)])
    story.append(Paragraph("<b>Teacher's comment</b>", body_style))
    story.append(Paragraph(html_escape(card.get("teacher_comment") or "No general teacher comment recorded."), body_style))
    story.extend([Spacer(1, 4 * mm), Paragraph("<b>Principal's comment</b>", body_style)])
    story.append(Paragraph(html_escape(card.get("principal_comment") or "No principal comment recorded."), body_style))
    story.extend([
        Spacer(1, 12 * mm),
        Paragraph("This report card was approved and published through the school's Northstar workflow.", small_style),
        Spacer(1, 10 * mm),
        Table(
            [["____________________________", "____________________________"],
             ["Class teacher", "Principal / authorised reviewer"]],
            colWidths=[85*mm, 85*mm],
            style=TableStyle([
                ("ALIGN", (0,0), (-1,-1), "CENTER"),
                ("FONTNAME", (0,1), (-1,1), "Helvetica"),
                ("FONTSIZE", (0,1), (-1,1), 8),
                ("TEXTCOLOR", (0,1), (-1,1), colors.HexColor("#65738b")),
            ]),
        ),
    ])
    document.build(story)
    return buffer.getvalue()


def report_cards_page():
    role = st.session_state.active_school.get("role", "") if st.session_state.active_school else ""
    is_admin = role in {"owner", "admin"}
    school_name = st.session_state.active_school.get("name", "School") if st.session_state.active_school else "School"
    heading(
        "ACADEMIC EXCELLENCE • SCHOOL & FAMILY",
        "Academic reports",
        "Create, review and publish trusted report cards — with school-defined grading rules and a clear approval trail.",
    )
    if not (API_BASE and st.session_state.api_token and st.session_state.active_school):
        st.info("Connect a school account to configure grading policies, generate report cards and view approved family reports. No fictional marks are presented as real results.")
        return

    try:
        official = api_request("GET", "/api/official-report-cards/")
        cards = official.get("cards", [])
        progress = api_request("GET", "/api/report-cards/")
        if is_admin or role == "teacher":
            periods = api_records("/api/academic-periods/")
            scales = api_records("/api/grading-scales/")
            assignments = api_records("/api/class-subjects/")
        else:
            periods, scales, assignments = [], [], []
        if is_admin:
            years = api_records("/api/academic-years/")
            classes = api_records("/api/classes/")
        else:
            years, classes = [], []
    except requests.RequestException as exc:
        st.error(f"Academic reporting could not be loaded: {exc}")
        return

    status_counts = {
        state: sum(1 for card in cards if card.get("status") == state)
        for state in ("draft", "submitted", "approved", "published")
    }
    metric_columns = st.columns(4)
    metrics = [
        ("Drafts", status_counts["draft"], "Awaiting school review", "✎"),
        ("In review", status_counts["submitted"], "Submitted for approval", "◷"),
        ("Approved", status_counts["approved"], "Ready to publish", "✓"),
        ("Published", status_counts["published"], "Visible to eligible families", "▤"),
    ]
    for column, (label, value, note, icon) in zip(metric_columns, metrics):
        with column:
            metric_card(label, str(value), note, icon)

    tabs = ["Official report cards", "Academic insights"]
    if is_admin:
        tabs.extend(["Academic setup", "Generate class reports"])
    tab_views = st.tabs(tabs)

    with tab_views[0]:
        if not cards:
            st.info("No official report cards are available to this account yet.")
        else:
            cards = sorted(
                cards,
                key=lambda item: (
                    item.get("academic_period", {}).get("name", ""),
                    item.get("student", {}).get("name", ""),
                ),
            )
            labels = {
                f'{item["student"]["name"]} · {item["academic_period"]["name"]} · {item["status"].replace("_", " ").title()}': item
                for item in cards
            }
            selected_label = st.selectbox("Report card", list(labels), key="northstar_official_card_picker")
            card = labels[selected_label]
            state_labels = {
                "draft": "Draft — internal only",
                "submitted": "Submitted — awaiting independent approval",
                "approved": "Approved — ready to publish",
                "published": "Published — family access enabled",
            }
            st.markdown(f'### {html_escape(card["student"]["name"])}')
            st.caption(
                f'{html_escape(card.get("school_class", ""))} · '
                f'{html_escape(card["academic_period"]["name"])} · '
                f'{html_escape(card.get("academic_year", ""))}'
            )
            st.info(state_labels.get(card["status"], card["status"].title()))
            a, b, c = st.columns(3)
            with a: metric_card("Overall result", f'{card.get("overall_percentage") or "—"}%', "Mean of graded subjects", "↗")
            with b: metric_card("Final grade", card.get("overall_grade") or "—", card.get("grading_scale", "School grading scale"), "A")
            with c: metric_card("Subjects", str(len(card.get("subjects", []))), "Captured in this report", "▤")

            subject_rows = [{
                "Subject": item.get("subject", ""),
                "Progress": f'{item.get("percentage") or "—"}%',
                "Grade": item.get("grade") or "—",
                "Assessments": item.get("assessments_recorded", 0),
                "Teacher feedback": item.get("teacher_comment", ""),
            } for item in card.get("subjects", [])]
            st.dataframe(pd.DataFrame(subject_rows), use_container_width=True, hide_index=True)

            if role in {"owner", "admin", "teacher"} and card["status"] == "draft":
                assigned_ids = {str(item.get("id")) for item in assignments}
                editable_subjects = [
                    item for item in card.get("subjects", [])
                    if is_admin or str(item.get("class_subject")) in assigned_ids
                ]
                if editable_subjects:
                    with st.expander("Add subject feedback", expanded=role == "teacher"):
                        for item in editable_subjects:
                            st.markdown(f'**{html_escape(item.get("subject", ""))}**')
                            comment = st.text_area(
                                "Teacher feedback",
                                value=item.get("teacher_comment", ""),
                                max_chars=500,
                                key=f'northstar_subject_comment_{card["id"]}_{item["id"]}',
                                label_visibility="collapsed",
                                placeholder="Record concise, constructive feedback for this subject…",
                            )
                            if st.button("Save feedback", key=f'northstar_subject_comment_save_{item["id"]}'):
                                try:
                                    api_request(
                                        "PATCH",
                                        f'/api/official-report-cards/{card["id"]}/subjects/{item["id"]}/comment/',
                                        json={"teacher_comment": comment},
                                    )
                                    st.success("Subject feedback saved.")
                                    st.rerun()
                                except requests.RequestException as exc:
                                    st.error(f"Feedback could not be saved: {exc}")

            if is_admin:
                st.markdown("#### Approval workflow")
                if card["status"] == "draft":
                    st.caption("Check every subject result and teacher comment before submitting.")
                    if st.button("Submit for independent review", type="primary", key=f'northstar_submit_{card["id"]}'):
                        try:
                            api_request("POST", f'/api/official-report-cards/{card["id"]}/transition/', json={"action": "submit"})
                            st.success("Report card submitted for review.")
                            st.rerun()
                        except requests.HTTPError as exc:
                            detail = exc.response.json().get("detail", "The report card could not be submitted.")
                            st.error(detail)
                        except requests.RequestException as exc:
                            st.error(f"Submission failed: {exc}")
                elif card["status"] == "submitted":
                    st.caption("A different school owner or administrator must approve this report card.")
                    principal_comment = st.text_area(
                        "Principal / reviewer comment",
                        max_chars=3000,
                        key=f'northstar_principal_comment_{card["id"]}',
                        placeholder="Record the review decision and any required context…",
                    )
                    if not card.get("can_approve", True):
                        st.warning("The account that submitted this report cannot approve its own report card. Sign in with a second authorised administrator.")
                    else:
                        if st.button("Approve report card", type="primary", key=f'northstar_approve_{card["id"]}'):
                            try:
                                api_request("POST", f'/api/official-report-cards/{card["id"]}/transition/', json={
                                    "action": "approve", "principal_comment": principal_comment,
                                })
                                st.success("Report card approved.")
                                st.rerun()
                            except requests.HTTPError as exc:
                                st.error(exc.response.json().get("detail", "Approval was not accepted."))
                            except requests.RequestException as exc:
                                st.error(f"Approval failed: {exc}")
                elif card["status"] == "approved":
                    if st.button("Publish to eligible families", type="primary", key=f'northstar_publish_{card["id"]}'):
                        try:
                            api_request("POST", f'/api/official-report-cards/{card["id"]}/transition/', json={"action": "publish"})
                            st.success("Report card published.")
                            st.rerun()
                        except requests.RequestException as exc:
                            st.error(f"Publication failed: {exc}")

            if card["status"] == "published":
                pdf = _build_official_report_card_pdf(card, school_name)
                safe_name = "".join(ch.lower() if ch.isalnum() else "-" for ch in card["student"]["name"]).strip("-")
                st.download_button(
                    "Download official report card (PDF)",
                    data=pdf,
                    file_name=f'northstar-report-card-{safe_name}.pdf',
                    mime="application/pdf",
                    type="primary",
                )
            else:
                st.caption("PDF issue is enabled only after approval and publication. Drafts and review copies remain internal.")

    with tab_views[1]:
        reports = progress.get("reports", [])
        if not reports:
            st.info("Academic insights will appear when assessment results have been recorded for this school and reporting year.")
        else:
            subject_values = []
            learner_values = []
            for item in reports:
                learner = item["student"]["name"]
                learner_values.append({
                    "Learner": learner,
                    "Overall progress (%)": float(item.get("overall_percentage") or 0),
                    "Assessments": int(item.get("assessments_recorded") or 0),
                })
                for subject in item.get("subjects", []):
                    subject_values.append({
                        "Subject": subject.get("subject", ""),
                        "Progress (%)": float(subject.get("percentage") or 0),
                        "Learner": learner,
                    })
            learner_frame = pd.DataFrame(learner_values)
            subject_frame = pd.DataFrame(subject_values)
            avg = learner_frame["Overall progress (%)"].mean()
            l, r = st.columns(2)
            with l: metric_card("Learners with results", str(len(learner_frame)), "Visible to this account", "🎓")
            with r: metric_card("Average progress", f"{avg:.1f}%", "Across visible learner summaries", "↗")
            if not subject_frame.empty:
                subject_average = subject_frame.groupby("Subject", as_index=False)["Progress (%)"].mean().sort_values("Progress (%)", ascending=False)
                st.markdown("#### Average progress by subject")
                st.plotly_chart(
                    px.bar(
                        subject_average, x="Subject", y="Progress (%)",
                        color="Progress (%)", color_continuous_scale=["#e9eefc", "#5b6ee1", "#169d91"],
                        range_y=[0, 100], text_auto=".1f",
                    ).update_layout(
                        plot_bgcolor="white", paper_bgcolor="white",
                        margin=dict(l=10, r=10, t=25, b=10),
                        coloraxis_showscale=False,
                    ),
                    use_container_width=True,
                )
            st.markdown("#### Learner progress overview")
            st.dataframe(
                learner_frame.sort_values("Overall progress (%)", ascending=False),
                use_container_width=True, hide_index=True,
            )

    if is_admin:
        with tab_views[2]:
            st.markdown("#### Reporting periods")
            st.caption("Define the school's terms or reporting windows inside an academic year.")
            if years:
                year_labels = {f'{item["name"]}': item for item in years}
                with st.form("northstar_academic_period_form"):
                    year_label = st.selectbox("Academic year", list(year_labels))
                    period_name = st.text_input("Period name", placeholder="Term 1")
                    p1, p2 = st.columns(2)
                    period_start = p1.date_input("Starts on", value=date.today())
                    period_end = p2.date_input("Ends on", value=date.today() + timedelta(days=90))
                    current_period = st.checkbox("Set as current reporting period")
                    save_period = st.form_submit_button("Create reporting period", type="primary")
                    if save_period:
                        try:
                            created = api_request("POST", "/api/academic-periods/", json={
                                "name": period_name,
                                "academic_year": str(year_labels[year_label]["id"]),
                                "starts_on": period_start.isoformat(),
                                "ends_on": period_end.isoformat(),
                                "is_current": current_period,
                            })
                            st.success(f'Reporting period "{created["name"]}" created.')
                            st.rerun()
                        except requests.HTTPError as exc:
                            st.error(exc.response.json().get("detail", "Reporting period could not be created."))
                        except requests.RequestException as exc:
                            st.error(f"Reporting period could not be created: {exc}")
            else:
                st.info("Create an academic year before defining reporting periods.")
            if periods:
                st.dataframe(pd.DataFrame([{
                    "Period": item["name"], "Academic year": item["academic_year_name"],
                    "Starts": item["starts_on"], "Ends": item["ends_on"],
                    "Current": "Yes" if item["is_current"] else "No",
                } for item in periods]), use_container_width=True, hide_index=True)

            st.divider()
            st.markdown("#### School grading policy")
            st.caption("Grade bands must cover 0–100% continuously, without gaps or overlaps.")
            with st.form("northstar_grading_scale_form"):
                scale_name = st.text_input("Grading scale name", placeholder="Secondary school standard")
                default_scale = st.checkbox("Use as the school's default grading scale")
                default_bands = pd.DataFrame([
                    {"Grade": "F", "Minimum %": 0.0, "Maximum %": 50.0, "Descriptor": "Needs improvement", "Grade point": 0.0},
                    {"Grade": "D", "Minimum %": 50.0, "Maximum %": 60.0, "Descriptor": "Developing", "Grade point": 1.0},
                    {"Grade": "C", "Minimum %": 60.0, "Maximum %": 70.0, "Descriptor": "Satisfactory", "Grade point": 2.0},
                    {"Grade": "B", "Minimum %": 70.0, "Maximum %": 80.0, "Descriptor": "Good", "Grade point": 3.0},
                    {"Grade": "A", "Minimum %": 80.0, "Maximum %": 100.0, "Descriptor": "Excellent", "Grade point": 4.0},
                ])
                edited_bands = st.data_editor(
                    default_bands, hide_index=True, use_container_width=True,
                    num_rows="dynamic",
                    column_config={
                        "Grade": st.column_config.TextColumn(required=True),
                        "Minimum %": st.column_config.NumberColumn(min_value=0, max_value=100, step=1, required=True),
                        "Maximum %": st.column_config.NumberColumn(min_value=0, max_value=100, step=1, required=True),
                        "Descriptor": st.column_config.TextColumn(),
                        "Grade point": st.column_config.NumberColumn(min_value=0, max_value=5, step=0.25),
                    },
                    key="northstar_grading_bands_editor",
                )
                save_scale = st.form_submit_button("Save grading policy", type="primary")
                if save_scale:
                    band_payload = []
                    for _, row in edited_bands.iterrows():
                        if pd.isna(row["Grade"]) or pd.isna(row["Minimum %"]) or pd.isna(row["Maximum %"]):
                            continue
                        band_payload.append({
                            "grade": str(row["Grade"]).strip(),
                            "minimum_percent": float(row["Minimum %"]),
                            "maximum_percent": float(row["Maximum %"]),
                            "descriptor": ("" if pd.isna(row.get("Descriptor", "")) else str(row.get("Descriptor", ""))),
                            "grade_point": None if pd.isna(row.get("Grade point")) else float(row["Grade point"]),
                        })
                    try:
                        created = api_request("POST", "/api/grading-scales/", json={
                            "name": scale_name,
                            "is_default": default_scale,
                            "bands": band_payload,
                        })
                        st.success(f'Grading scale "{created["name"]}" saved with {created["bands"]} bands.')
                        st.rerun()
                    except requests.HTTPError as exc:
                        st.error(exc.response.json().get("detail", "Grading policy could not be saved."))
                    except requests.RequestException as exc:
                        st.error(f"Grading policy could not be saved: {exc}")
            if scales:
                st.markdown("#### Existing grading scales")
                st.dataframe(pd.DataFrame([{
                    "Scale": item["name"], "Default": "Yes" if item["is_default"] else "No",
                    "Grade bands": len(item.get("bands", [])),
                } for item in scales]), use_container_width=True, hide_index=True)

        with tab_views[3]:
            st.markdown("#### Generate a class set")
            st.caption("Northstar creates one draft per active learner. Existing cards for the same learner and period are preserved rather than overwritten.")
            if classes and periods and scales:
                class_labels = {f'{item["name"]} · {item.get("academic_year_name", item.get("academic_year", ""))}': item for item in classes}
                period_labels = {f'{item["name"]} · {item["academic_year_name"]}': item for item in periods}
                scale_labels = {item["name"]: item for item in scales}
                with st.form("northstar_generate_report_cards"):
                    class_label = st.selectbox("Class", list(class_labels))
                    period_label = st.selectbox("Reporting period", list(period_labels))
                    scale_label = st.selectbox(
                        "Grading scale", list(scale_labels),
                        index=next((i for i, item in enumerate(scale_labels.values()) if item["is_default"]), 0),
                    )
                    generate = st.form_submit_button("Generate draft report cards", type="primary")
                    if generate:
                        selected_class = class_labels[class_label]
                        selected_period = period_labels[period_label]
                        if str(selected_class.get("academic_year")) != str(selected_period.get("academic_year")):
                            st.error("The selected class and reporting period must belong to the same academic year.")
                        else:
                            try:
                                result = api_request("POST", "/api/official-report-cards/", json={
                                    "school_class": str(selected_class["id"]),
                                    "academic_period": str(selected_period["id"]),
                                    "grading_scale": str(scale_labels[scale_label]["id"]),
                                })
                                st.success(
                                    f'Created {result["created_count"]} draft report cards. '
                                    f'{result["existing_count"]} existing cards were preserved.'
                                )
                                st.rerun()
                            except requests.HTTPError as exc:
                                st.error(exc.response.json().get("detail", "Report cards could not be generated."))
                            except requests.RequestException as exc:
                                st.error(f"Report cards could not be generated: {exc}")
            else:
                st.info("Create an academic year, reporting period, class subjects and grading scale before generating reports.")


def finance_page():
    heading("FINANCE • ACCOUNTS RECEIVABLE", "Fees & finance",
            "Create fee invoices, record payments received by the school and reconcile each learner's outstanding balance.")
    if not (API_BASE and st.session_state.api_token and st.session_state.active_school):
        st.info("Finance preview: connect a school account to manage real invoices and receipts. No sample money figures are presented as actual collections.")
        st.markdown('<div class="panel"><div class="kicker">FEE COLLECTION WORKFLOW</div><h3>From invoice to confirmed receipt</h3><p class="small-muted">Create an invoice, share its reference with the family, record funds received and review the remaining balance and receipt history.</p></div>', unsafe_allow_html=True)
        return
    try:
        students = api_records("/api/students/")
        invoices = api_records("/api/fee-invoices/")
        payments = api_records("/api/fee-payments/")
    except requests.RequestException as exc:
        st.error(f"Finance records could not be loaded: {exc}")
        return
    payments_by_invoice = {}
    for payment in payments:
        payments_by_invoice.setdefault(str(payment.get("invoice")), []).append(payment)
    def amount(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0
    invoice_rows = []
    billed = collected = outstanding = 0.0
    for invoice in invoices:
        due = amount(invoice.get("amount_due"))
        received = sum(amount(item.get("amount")) for item in payments_by_invoice.get(str(invoice.get("id")), []))
        balance = max(due - received, 0)
        billed += due
        collected += received
        outstanding += balance
        label = "Paid" if balance <= 0 and due > 0 else ("Overdue" if invoice.get("due_date") and invoice.get("due_date") < date.today().isoformat() and invoice.get("status") not in {"draft", "void"} else ("Part paid" if received > 0 else invoice.get("status", "issued").replace("_", " ").title()))
        invoice_rows.append({"Invoice": invoice.get("invoice_number", ""), "Student ID": str(invoice.get("student", "")), "Description": invoice.get("description", ""), "Due date": invoice.get("due_date", ""), "Billed (PKR)": due, "Paid (PKR)": received, "Balance (PKR)": balance, "Status": label, "_id": str(invoice.get("id", ""))})
    cols = st.columns(4)
    metrics = [("Total billed", f"PKR {billed:,.0f}", f"{len(invoices)} invoices", "🧾"), ("Payments received", f"PKR {collected:,.0f}", f"{len(payments)} receipts recorded", "✓"), ("Outstanding balance", f"PKR {outstanding:,.0f}", "Across current invoices", "◷"), ("Collection rate", f"{(collected / billed * 100):.1f}%" if billed else "—", "Received ÷ billed", "📊")]
    for col, metric in zip(cols, metrics):
        with col:
            metric_card(*metric)
    create_tab, record_tab, ledger_tab = st.tabs(["＋ Create invoice", "＋ Record a payment", "Invoice ledger"])
    with create_tab:
        st.caption("Issue a fee invoice against a learner's school record.")
        if not students:
            st.info("Add a student record before creating an invoice.")
        else:
            options = {f'{item.get("admission_number", str(item.get("id", "")))} · {item.get("first_name", "")} {item.get("last_name", "")}'.strip(): item for item in students}
            with st.form("northstar_create_invoice"):
                chosen = st.selectbox("Student", list(options))
                x, y = st.columns(2)
                invoice_number = x.text_input("Invoice number", placeholder="INV-2026-001")
                due_date = y.date_input("Payment due date", value=date.today() + timedelta(days=14))
                description = st.text_input("Fee description", placeholder="Tuition fee · Term 2")
                amount_due = st.number_input("Amount due (PKR)", min_value=1.0, step=500.0)
                issue = st.form_submit_button("Create invoice", type="primary", use_container_width=True)
                if issue:
                    if not invoice_number.strip() or not description.strip():
                        st.error("Enter an invoice number and fee description.")
                    else:
                        try:
                            api_request("POST", "/api/fee-invoices/", json={"student": str(options[chosen]["id"]), "invoice_number": invoice_number.strip(), "description": description.strip(), "amount_due": f"{amount_due:.2f}", "due_date": due_date.isoformat(), "status": "issued"})
                            st.success("Invoice created in the selected school's finance ledger.")
                            st.rerun()
                        except requests.HTTPError as exc:
                            st.error(f"Invoice was not created. Check the invoice number and permissions. ({exc.response.status_code})")
                        except requests.RequestException as exc:
                            st.error(f"Finance service error: {exc}")
    with record_tab:
        payable = []
        for invoice in invoices:
            due = amount(invoice.get("amount_due"))
            received = sum(amount(item.get("amount")) for item in payments_by_invoice.get(str(invoice.get("id")), []))
            if due > received and invoice.get("status") != "void":
                payable.append((invoice, due - received))
        if not payable:
            st.info("There are no unpaid invoices available to receive a payment against.")
        else:
            labels = [f'{item.get("invoice_number", "Invoice")} · {item.get("description", "")} · Balance PKR {balance:,.2f}' for item, balance in payable]
            with st.form("northstar_record_payment"):
                selected_label = st.selectbox("Invoice", labels)
                selected_invoice, remaining = payable[labels.index(selected_label)]
                st.caption(f"Outstanding balance: PKR {remaining:,.2f}")
                paid_amount = st.number_input("Amount received (PKR)", min_value=1.0, max_value=float(remaining), step=500.0)
                x, y = st.columns(2)
                paid_on = x.date_input("Date received", value=date.today())
                method = y.selectbox("Payment method", ["cash", "bank", "online", "other"], format_func=lambda value: value.replace("_", " ").title())
                reference = st.text_input("Receipt / transaction reference", placeholder="Optional reference")
                record = st.form_submit_button("Save payment receipt", type="primary", use_container_width=True)
                if record:
                    try:
                        api_request("POST", "/api/fee-payments/", json={"invoice": str(selected_invoice["id"]), "amount": f"{paid_amount:.2f}", "paid_on": paid_on.isoformat(), "method": method, "reference": reference.strip()})
                        st.success("Payment receipt recorded. The invoice balance and status were updated atomically.")
                        st.rerun()
                    except requests.HTTPError as exc:
                        st.error(f"Payment could not be recorded. Please verify the invoice and receipt details. ({exc.response.status_code})")
                    except requests.RequestException as exc:
                        st.error(f"Finance service error: {exc}")
    with ledger_tab:
        if invoice_rows:
            ledger = pd.DataFrame(invoice_rows)
            status_filter = st.selectbox("Filter invoices", ["All", "Unpaid", "Part paid", "Paid", "Overdue", "Draft"], key="finance_status_filter")
            if status_filter == "Unpaid":
                ledger = ledger[(ledger["Paid (PKR)"] == 0) & (ledger["Balance (PKR)"] > 0)]
            elif status_filter != "All":
                ledger = ledger[ledger["Status"].str.casefold() == status_filter.casefold()]
            st.dataframe(ledger.drop(columns=["_id"]), use_container_width=True, hide_index=True)
            st.download_button("Export invoice ledger", ledger.drop(columns=["_id"]).to_csv(index=False).encode("utf-8"), "northstar-fee-ledger.csv", "text/csv")
        else:
            st.info("No fee invoices have been issued yet.")
    with st.expander("Payment history"):
        if payments:
            invoice_lookup = {str(item.get("id")): item for item in invoices}
            rows = [{"Invoice": invoice_lookup.get(str(payment.get("invoice")), {}).get("invoice_number", str(payment.get("invoice", ""))), "Amount (PKR)": amount(payment.get("amount")), "Date": payment.get("paid_on", ""), "Method": str(payment.get("method", "")).replace("_", " ").title(), "Reference": payment.get("reference", "")} for payment in payments]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No payment receipts have been recorded yet.")

def communications_page():
    heading(
        "COMMUNITY • SCHOOL COMMUNICATIONS",
        "Announcements & messaging",
        "Publish clear school updates and make sure each notice reaches the right audience.",
    )
    if not (API_BASE and st.session_state.api_token and st.session_state.active_school):
        st.info("Sign in to a connected school workspace to access private, persistent announcements. Public preview does not expose school notices.")
        return

    role = st.session_state.active_school.get("role", "")
    can_draft = role in {"owner", "admin", "teacher"}
    can_publish = role in {"owner", "admin"}
    if can_draft:
        with st.expander("＋ Create a school announcement", expanded=False):
            with st.form("persistent_school_announcement"):
                title = st.text_input("Announcement title", max_chars=180)
                category = st.selectbox(
                    "Category",
                    ["General", "Academics", "Examinations", "Events", "Operations", "Urgent"],
                )
                audience = st.selectbox(
                    "Audience",
                    ["all_school", "students", "parents_guardians", "teachers"],
                    format_func=lambda value: {
                        "all_school": "Everyone in the school",
                        "students": "Students",
                        "parents_guardians": "Parents and guardians",
                        "teachers": "Teachers",
                    }[value],
                )
                message = st.text_area("Message", height=150, max_chars=10000)
                publish_now = st.checkbox("Publish immediately", value=False, disabled=not can_publish)
                save = st.form_submit_button(
                    "Publish announcement" if publish_now else "Save draft",
                    type="primary",
                )
                if save:
                    if not title.strip() or not message.strip():
                        st.error("Add both a title and a message before saving.")
                    else:
                        payload = {
                            "title": title.strip(),
                            "message": message.strip(),
                            "category": category,
                            "audience": audience,
                            "status": "published" if publish_now and can_publish else "draft",
                        }
                        try:
                            api_request("POST", "/api/announcements/", json=payload)
                            st.success(
                                "Announcement published to the selected audience."
                                if payload["status"] == "published"
                                else "Draft saved securely to this school's database."
                            )
                            st.rerun()
                        except requests.HTTPError as exc:
                            st.error(f"Could not save announcement ({exc.response.status_code}). Check your school permissions and try again.")
                        except (requests.RequestException, RuntimeError):
                            st.error("The announcements service is temporarily unavailable. Your message has not been confirmed as saved.")

    try:
        records = api_records("/api/announcements/")
    except requests.RequestException:
        st.error("School announcements could not be loaded. Please retry when the API is available.")
        return

    try:
        notifications = api_records("/api/notifications/")
    except requests.RequestException:
        notifications = []
        st.caption("Your notification feed is temporarily unavailable.")
    panel_title("Your notification centre", "School updates and account notices addressed to you or shared with your school.")
    if not notifications:
        st.caption("You are all caught up. There are no notifications to display.")
    else:
        for notice in notifications[:12]:
            with st.container(border=True):
                left, right = st.columns([4, 1])
                with left:
                    st.markdown(f'**{html_escape(str(notice.get("title", "School notification")))}**')
                    st.write(notice.get("message", ""))
                    st.caption(f'{html_escape(str(notice.get("category") or "General"))} · {str(notice.get("created_at", ""))[:16]}')
                with right:
                    st.caption("Read" if notice.get("read_at") else "New")

    st.markdown("")
    st.caption(f"{len(records)} announcement(s) available in this school workspace")
    if not records:
        st.info("There are no announcements available for your role yet.")

    audience_labels = {
        "all_school": "Everyone",
        "students": "Students",
        "parents_guardians": "Parents & guardians",
        "teachers": "Teachers",
    }
    for notice in records:
        state = notice.get("status", "published")
        if state == "draft" and role not in {"owner", "admin", "teacher"}:
            continue
        with st.container(border=True):
            left, right = st.columns([4, 1])
            with left:
                st.markdown(f"**{html_escape(str(notice.get('title', 'Untitled announcement')))}**")
                st.caption(
                    f"{html_escape(str(notice.get('category') or 'General'))} · "
                    f"For {audience_labels.get(notice.get('audience'), 'school members')} · "
                    f"{state.replace('_', ' ').title()}"
                )
            with right:
                if notice.get("published_at"):
                    st.caption(str(notice["published_at"])[:10])
            st.write(notice.get("message", ""))
            if notice.get("expires_at"):
                st.caption(f"Available until {str(notice['expires_at'])[:10]}")


    if role in {"teacher", "guardian"}:
        st.markdown("")
        panel_title("Private parent–teacher messages", "Only linked guardians and teachers assigned to the child's enrolled classes can message each other.")
        try:
            message_data = api_request("GET", "/api/family-messages/")
            contacts = message_data.get("contacts", [])
        except (requests.RequestException, RuntimeError) as exc:
            contacts = []
            st.warning(f"Private messages are temporarily unavailable: {exc}")
        if not contacts:
            st.info("No verified parent–teacher messaging relationships are available for this account yet.")
        else:
            student_options = {
                f'{item.get("student_name", "Student")} · {item.get("student_id", "")[:8]}': item
                for item in contacts
            }
            selected_student_label = st.selectbox("Student", list(student_options), key="family_message_student")
            selected_contact = student_options[selected_student_label]
            counterpart_options = {
                f'{person.get("name", "School contact")} · {person.get("role", "").title()} · {person.get("id", "")[:8]}': person
                for person in selected_contact.get("counterparts", [])
            }
            if not counterpart_options:
                st.info("There is no eligible linked contact for this student yet.")
            else:
                try:
                    thread = api_request("GET", f'/api/family-messages/?student_id={selected_contact["student_id"]}')
                    for message in thread.get("messages", []):
                        sender = message.get("sender_name", "School contact")
                        st.markdown(f'**{html_escape(sender)}** · {str(message.get("created_at", ""))[:16]}')
                        st.write(message.get("message", ""))
                        st.divider()
                except (requests.RequestException, RuntimeError):
                    st.caption("The message thread could not be loaded.")
                with st.form("send_private_family_message"):
                    recipient_label = st.selectbox("Send to", list(counterpart_options))
                    body = st.text_area("Message", max_chars=5000, height=120)
                    send_message = st.form_submit_button("Send private message", type="primary")
                    if send_message:
                        try:
                            result = api_request("POST", "/api/family-messages/", json={
                                "student_id": selected_contact["student_id"],
                                "recipient_id": counterpart_options[recipient_label]["id"],
                                "message": body,
                            })
                            st.success("Your message has been sent.")
                            st.rerun()
                        except requests.HTTPError as exc:
                            st.error(f"The message was not sent. Check the verified family and teacher relationship. ({exc.response.status_code})")
                        except (requests.RequestException, RuntimeError) as exc:
                            st.error(str(exc))


def community_hub_page():
    """Public directory of trusted learning, family and digital-wellbeing resources."""
    heading(
        "OPEN TO EVERYONE • LEARN, CONNECT & THRIVE",
        "Community Learning Hub",
        "A welcoming public space for learners, families and educators to discover free learning and practical wellbeing resources.",
    )
    st.markdown(
        '<div class="next-step-panel"><div class="kicker">A COMMUNITY RESOURCE, NOT A SCHOOL RECORD</div>'
        '<div class="module-title" style="font-size:1.08rem;margin-top:.35rem">Learning should be easier to reach.</div>'
        '<p>Explore resources from established education and child-focused organisations. You can browse without signing in. Northstar does not collect personal information through this directory.</p></div>',
        unsafe_allow_html=True,
    )

    resources = [
        {
            "title": "Khan Academy",
            "category": "Learning",
            "audience": "Learners · Families · Teachers",
            "summary": "Free lessons and practice across mathematics, science, computing and other school subjects.",
            "url": "https://www.khanacademy.org/",
            "source": "Khan Academy",
        },
        {
            "title": "LearnEnglish Teens",
            "category": "Learning",
            "audience": "Teen learners",
            "summary": "Reading, writing, listening, grammar, vocabulary and exam-practice activities from the British Council.",
            "url": "https://learnenglishteens.britishcouncil.org/",
            "source": "British Council",
        },
        {
            "title": "UNESCO Open Learning",
            "category": "Learning",
            "audience": "Learners · Educators · Public",
            "summary": "Open courses covering education, sciences, culture, communication and information.",
            "url": "https://openlearning.unesco.org/",
            "source": "UNESCO",
        },
        {
            "title": "UNICEF Agora",
            "category": "Learning",
            "audience": "Educators · Community members",
            "summary": "A free learning hub with courses and learning pathways for people working to support children and communities.",
            "url": "https://agora.unicef.org/",
            "source": "UNICEF",
        },
        {
            "title": "UNICEF Parenting",
            "category": "Family & wellbeing",
            "audience": "Parents · Caregivers",
            "summary": "Practical, expert-informed information to support children's development, family relationships and wellbeing.",
            "url": "https://www.unicef.org/parenting",
            "source": "UNICEF",
        },
        {
            "title": "UNICEF Digital Learning Resource Hub",
            "category": "Family & wellbeing",
            "audience": "Families · Educators · Education organisations",
            "summary": "A curated collection of digital-learning tools and resources, including material relevant to diverse learning contexts.",
            "url": "https://www.unicef.org/digitaleducation/digital-learning-resource-hub",
            "source": "UNICEF",
        },
        {
            "title": "Online Media Literacy Resources",
            "category": "Digital safety",
            "audience": "Learners · Families · Educators",
            "summary": "Guidance and learning resources for navigating online information thoughtfully and building safer digital habits.",
            "url": "https://www.gov.uk/guidance/online-media-literacy-resources",
            "source": "GOV.UK",
        },
        {
            "title": "Keeping Children Safe Online",
            "category": "Digital safety",
            "audience": "Parents · Caregivers · Educators",
            "summary": "Practical guidance about privacy, safer technology use and supporting children in their online experiences.",
            "url": "https://www.unicef.org/lac/en/parenting-lac/security-protection/digital-world-how-keep-your-child-safe-online",
            "source": "UNICEF",
        },
    ]

    categories = ["All topics", "Learning", "Family & wellbeing", "Digital safety"]
    selected = st.selectbox("Explore by topic", categories, key="community_hub_topic")
    search = st.text_input("Search resources", placeholder="Try English, family, digital safety…", key="community_hub_search")
    visible = [
        item for item in resources
        if (selected == "All topics" or item["category"] == selected)
        and (not search.strip() or search.casefold() in " ".join(item.values()).casefold())
    ]
    st.caption(f"{len(visible)} resources · External websites open in a new tab")
    if not visible:
        st.info("No resources match that search. Try a broader keyword or choose All topics.")
    else:
        for start in range(0, len(visible), 2):
            cols = st.columns(2, gap="large")
            for col, item in zip(cols, visible[start:start + 2]):
                with col:
                    title = html_escape(item["title"])
                    category = html_escape(item["category"])
                    audience = html_escape(item["audience"])
                    summary = html_escape(item["summary"])
                    source = html_escape(item["source"])
                    url = item["url"]
                    st.markdown(
                        f'<div class="module-card module-teal" style="min-height:190px;margin-bottom:12px">'
                        f'<span class="tag tag-teal">{category}</span>'
                        f'<div class="module-title" style="margin-top:.65rem">{title}</div>'
                        f'<div class="module-sub" style="min-height:48px">{summary}</div>'
                        f'<div class="small-muted" style="margin:.55rem 0">For: {audience} · Source: {source}</div>'
                        f'<a href="{url}" target="_blank" rel="noopener noreferrer" '
                        f'style="font-weight:800;color:#5264d8;text-decoration:none">Explore resource ↗</a></div>',
                        unsafe_allow_html=True,
                    )
    st.markdown("")
    st.markdown(
        '<div class="panel"><div class="kicker">A NOTE FOR FAMILIES & LEARNERS</div>'
        '<p style="color:#71809a;line-height:1.75;margin:.45rem 0 0">Online resources are a starting point, not a substitute for personal support. If a learning, safety or wellbeing concern is affecting you, consider speaking with a trusted adult, teacher or qualified professional. Check each provider\'s age guidance, privacy terms and access requirements before creating an account.</p></div>',
        unsafe_allow_html=True,
    )


def events_page():
    heading("SCHOOL LIFE • EVENTS & CALENDAR", "Events & school calendar",
            "Plan school dates, invite the right audiences and keep the community informed.")
    live = bool(API_BASE and st.session_state.api_token and st.session_state.active_school)
    if live:
        try:
            events = api_records("/api/operations/?module=events&record_type=event")
            calendar_records = api_records("/api/announcements/")
        except requests.RequestException:
            events, calendar_records = [], []
    else:
        events = st.session_state.setdefault("demo_events", [])
        calendar_records = []
        st.info("Connect a school account to publish and retain calendar events.")
    role = st.session_state.active_school.get("role", "visitor") if st.session_state.active_school else "visitor"
    can_manage = role in {"owner", "admin"}
    if can_manage:
        with st.expander("＋ Add a school event", expanded=False):
            with st.form("northstar_add_event"):
                event_name = st.text_input("Event name", max_chars=180)
                event_date = st.date_input("Event date", value=date.today() + timedelta(days=7))
                audience = st.selectbox("Audience", ["Whole school", "Students", "Families", "Staff"])
                venue = st.text_input("Venue or meeting link")
                details = st.text_area("Event details", max_chars=3000)
                save = st.form_submit_button("Save event", type="primary")
            if save:
                if not event_name.strip():
                    st.error("Enter an event name.")
                else:
                    body = {"module": "events", "record_type": "event", "reference": f"EVT-{uuid4().hex[:8].upper()}",
                            "title": event_name.strip(), "status": "scheduled",
                            "payload": {"event_date": event_date.isoformat(), "audience": audience, "venue": venue.strip(), "details": details.strip(), "kind": "school_event"}}
                    try:
                        if live:
                            api_request("POST", "/api/operations/", json=body)
                        else:
                            events.append({"id": uuid4().hex, **body})
                        st.success("Event saved." if live else "Event added to this temporary preview session.")
                        st.rerun()
                    except (requests.RequestException, RuntimeError) as exc:
                        st.error(f"Event was not saved: {exc}")
    rows = []
    for item in events:
        payload = item.get("payload") or {}
        if payload.get("kind") != "school_event":
            continue
        rows.append({"Date": payload.get("event_date", ""), "Event": item.get("title", ""), "Audience": payload.get("audience", ""), "Venue": payload.get("venue", ""), "Status": item.get("status", "").replace("_", " ").title()})
    if rows:
        frame = pd.DataFrame(rows).sort_values("Date")
        st.dataframe(frame, use_container_width=True, hide_index=True)
        st.download_button("Export school calendar (CSV)", frame.to_csv(index=False).encode("utf-8"), "northstar-school-calendar.csv", "text/csv")
    else:
        st.info("No school events have been scheduled in this workspace yet.")
    if calendar_records:
        panel_title("School announcements", "Published notices from the school communications team.")
        for notice in calendar_records:
            if notice.get("status") == "published":
                with st.container(border=True):
                    st.markdown(f"**{html_escape(notice.get('title', 'School update'))}**")
                    st.caption(f"{html_escape(notice.get('category', 'General'))} · {str(notice.get('published_at') or '')[:10]}")
                    st.write(notice.get("message", ""))


def reports_page():
    heading(
        "INTELLIGENCE • SCHOOL PERFORMANCE",
        "Reports & analytics",
        "A connected view of enrolment, attendance, fees and school operations for authorised leaders.",
    )
    live = bool(API_BASE and st.session_state.api_token and st.session_state.active_school)
    if not live:
        st.info("Sign in to a connected school account to build reports from its operational records. Preview figures are not presented as real school statistics.")
        return
    role = st.session_state.active_school.get("role", "")
    if role not in {"owner", "admin"}:
        st.warning("School-wide analytics are available to school owners and administrators.")
        return
    try:
        students = api_records("/api/students/")
        attendance = api_records("/api/attendance/")
        invoices = api_records("/api/fee-invoices/")
        payments = api_records("/api/fee-payments/")
        admissions = api_records("/api/admissions/")
        operations = api_records("/api/operations/")
    except requests.RequestException as exc:
        st.error(f"Reports could not load all school records: {exc}")
        return
    def number(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0
    paid_by_invoice = {}
    for payment in payments:
        paid_by_invoice[str(payment.get("invoice"))] = paid_by_invoice.get(str(payment.get("invoice")), 0.0) + number(payment.get("amount"))
    billed = sum(number(row.get("amount_due")) for row in invoices if row.get("status") != "void")
    collected = sum(paid_by_invoice.values())
    present = sum(1 for row in attendance if row.get("status") in {"present", "late"})
    attendance_rate = present / len(attendance) * 100 if attendance else None
    metrics = [
        ("Active students", str(sum(1 for row in students if row.get("status", "active") == "active")), "Current school directory", "♧"),
        ("Attendance rate", f"{attendance_rate:.1f}%" if attendance_rate is not None else "—", f"{len(attendance)} recorded sessions", "◷"),
        ("Fees collected", f"PKR {collected:,.0f}", f"Of PKR {billed:,.0f} billed", "✓"),
        ("Open admissions", str(sum(1 for row in admissions if str(row.get("status", "")).lower() not in {"accepted", "rejected", "withdrawn"})), "Applications awaiting outcome", "✉"),
    ]
    cols = st.columns(4)
    for col, metric in zip(cols, metrics):
        with col:
            metric_card(*metric)
    st.markdown("### Enrolment by grade")
    grade_rows = {}
    for student in students:
        grade = student.get("grade") or "Unassigned"
        grade_rows[grade] = grade_rows.get(grade, 0) + 1
    if grade_rows:
        grade_frame = pd.DataFrame([{"Grade": key, "Students": value} for key, value in sorted(grade_rows.items())])
        st.dataframe(grade_frame, use_container_width=True, hide_index=True)
        st.download_button("Download enrolment report · CSV", grade_frame.to_csv(index=False).encode("utf-8"), "northstar-enrolment-report.csv", "text/csv")
    else:
        st.info("No student records are available for this school.")
    st.markdown("### Attendance breakdown")
    attendance_counts = {}
    for row in attendance:
        status = str(row.get("status", "unknown")).replace("_", " ").title()
        attendance_counts[status] = attendance_counts.get(status, 0) + 1
    if attendance_counts:
        attendance_frame = pd.DataFrame([{"Attendance status": key, "Sessions": value} for key, value in sorted(attendance_counts.items())])
        st.dataframe(attendance_frame, use_container_width=True, hide_index=True)
        st.download_button("Download attendance report · CSV", attendance_frame.to_csv(index=False).encode("utf-8"), "northstar-attendance-report.csv", "text/csv")
    st.markdown("### Finance reconciliation")
    finance_rows = []
    for invoice in invoices:
        if invoice.get("status") == "void":
            continue
        received = paid_by_invoice.get(str(invoice.get("id")), 0.0)
        due = number(invoice.get("amount_due"))
        finance_rows.append({
            "Invoice": invoice.get("invoice_number", ""),
            "Student": str(invoice.get("student", "")),
            "Due date": invoice.get("due_date", ""),
            "Billed (PKR)": due,
            "Paid (PKR)": received,
            "Outstanding (PKR)": max(due - received, 0),
        })
    if finance_rows:
        finance_frame = pd.DataFrame(finance_rows)
        st.dataframe(finance_frame, use_container_width=True, hide_index=True)
        st.download_button("Download fee reconciliation · CSV", finance_frame.to_csv(index=False).encode("utf-8"), "northstar-fee-reconciliation.csv", "text/csv")
    st.markdown("### Operational workload")
    operation_counts = {}
    for record in operations:
        if record.get("status") == "archived":
            continue
        key = f'{str(record.get("module", "")).replace("_", " ").title()} · {str(record.get("record_type", "")).replace("_", " ").title()}'
        operation_counts[key] = operation_counts.get(key, 0) + 1
    if operation_counts:
        operation_frame = pd.DataFrame([{"Workspace / record type": key, "Records": value} for key, value in sorted(operation_counts.items())])
        st.dataframe(operation_frame, use_container_width=True, hide_index=True)
        st.download_button("Download operations summary · CSV", operation_frame.to_csv(index=False).encode("utf-8"), "northstar-operations-summary.csv", "text/csv")
    else:
        st.info("No operational records have been entered yet.")
    st.caption("These summaries are calculated from records currently returned by the selected school's API. They are operational summaries, not audited financial statements.")


def operational_workspace(name, module, definitions):
    titles = {
        "Library": ("A library that keeps learning moving", "Catalogue, circulation, reservations and returns in one place."),
        "Transport": ("Every journey, organised", "Coordinate the fleet, drivers, routes, inspections and learner allocations."),
        "Facilities": ("A campus that runs smoothly", "Manage buildings, learning spaces, assets and maintenance work orders."),
        "HR & Payroll": ("People operations, thoughtfully managed", "Bring staff records, attendance, leave decisions and payroll cycles together."),
        "Inventory": ("Know what the school has", "Track stock receipts, issues, balances and reorder needs."),
        "Procurement": ("Purchasing with clear oversight", "Manage suppliers, purchase requests and approval stages."),
        "Visitor Management": ("A welcoming and secure front desk", "Keep a clear record of visitors, hosts and campus check-in and check-out."),
        "Settings": ("Your school's control centre", "Manage campus spaces and operational configuration."),
    }
    title, subtitle = titles.get(name, (f"{name} workspace", f"Manage {name.lower()} records for this school."))
    heading("SCHOOL OPERATIONS • " + name.upper(), title, subtitle)
    live = bool(st.session_state.api_token and st.session_state.active_school)
    role = (st.session_state.active_school or {}).get("role", "visitor")
    if live and role not in {"owner", "admin", "principal"}:
        st.warning("This operational register is restricted to school owners and administrators. Ask your school administrator if you need access.")
        return
    if live:
        try:
            records = load_workspace_records(module, api_request)
        except (requests.RequestException, RuntimeError) as exc:
            st.error(f"Could not load this school's {name.lower()} records: {exc}")
            return
    else:
        records = st.session_state.setdefault("demo_operations", {}).setdefault(module, [])
        st.info("Explore the workflow with temporary sample entries. Sign in as a school administrator to save official records.")

    active = [row for row in records if row.get("status") != "archived"]
    known_kinds = {kind for kind, _, _ in definitions}
    known_kinds.update(row.get("record_type") for row in active)
    by_type = {kind: [row for row in active if row.get("record_type") == kind] for kind in known_kinds}
    def fields_of(row):
        return (row.get("payload") or {}).get("source_fields") or {}
    def count_status(rows, statuses):
        return sum(1 for row in rows if row.get("status") in statuses)
    def safe_number(value, default=0.0):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return default

    if module == "library":
        books = by_type.get("book", [])
        loans = by_type.get("loan", [])
        issued = [row for row in loans if row.get("status") in {"on_loan", "overdue"}]
        overdue = [row for row in issued if fields_of(row).get("due_on") and str(fields_of(row).get("due_on")) < date.today().isoformat()]
        stats = [("Catalogue titles", len(books), "Registered book records", "📚"), ("Copies on loan", len(issued), "Active circulation", "↗"), ("Overdue loans", len(overdue), "Past recorded due date", "⏰"), ("Reservations", len(by_type.get("reservation", [])), "Requests on file", "🔖")]
    elif module == "transport":
        routes = by_type.get("route", [])
        allocations = [row for row in by_type.get("allocation", []) if row.get("status") == "active"]
        vehicles = by_type.get("vehicle", [])
        stats = [("Vehicles", len(vehicles), "Fleet register", "🚌"), ("Active routes", len(routes), "Published route records", "🗺️"), ("Learner allocations", len(allocations), "Active route assignments", "🎓"), ("Drivers", len(by_type.get("driver", [])), "Driver register", "🧑‍✈️")]
    elif module == "facilities":
        work = by_type.get("maintenance", [])
        stats = [("Buildings", len(by_type.get("building", [])), "Campus buildings", "🏫"), ("Learning spaces", len(by_type.get("space", [])), "Rooms and shared spaces", "🧪"), ("Assets", len(by_type.get("asset", [])), "Tracked campus assets", "🖥️"), ("Open work orders", sum(1 for row in work if row.get("status") not in {"completed", "archived"}), "Awaiting completion", "🛠️")]
    elif module == "hr":
        leave = by_type.get("leave", [])
        stats = [("Staff records", len(by_type.get("employee", [])), "People register", "👥"), ("Attendance entries", len(by_type.get("attendance", [])), "Recorded staff sessions", "🕘"), ("Leave awaiting review", count_status(leave, {"pending_approval", "active"}), "Administrator decision required", "🗓️"), ("Payroll cycles", len(by_type.get("payroll", [])), "Draft and approved cycles", "💼")]
    elif module == "inventory":
        movements = by_type.get("movement", [])
        balances = {}
        for movement in movements:
            source = fields_of(movement)
            code = source.get("item_code", "")
            try:
                qty = float(source.get("quantity", 0) or 0)
            except (TypeError, ValueError):
                qty = 0
            kind = str(source.get("movement_type", "")).lower()
            direction = str(source.get("adjustment_direction", "increase")).lower()
            delta = qty if kind == "received" or (kind == "adjustment" and direction == "increase") else -qty if kind == "issued" or (kind == "adjustment" and direction == "decrease") else 0
            balances[code] = balances.get(code, 0) + delta
        stats = [("Stock items", len(by_type.get("item", [])), "Registered catalogue", "📦"), ("Movement entries", len(movements), "Receipts and issues", "↕️"), ("Units on hand", f"{sum(max(0, v) for v in balances.values()):,.0f}", "Calculated from movement ledger", "📊"), ("Below reorder level", sum(1 for item in by_type.get("item", []) if balances.get(fields_of(item).get("code"), 0) <= safe_number(fields_of(item).get("reorder_level"))), "Review purchasing needs", "⚠️")]
    elif module == "procurement":
        requests_pending = [row for row in by_type.get("request", []) if row.get("status") == "pending_approval"]
        stats = [("Suppliers", len(by_type.get("supplier", [])), "Approved supplier register", "🏢"), ("Purchase requests", len(by_type.get("request", [])), "Department requests", "🧾"), ("Awaiting approval", len(requests_pending), "Decision required", "⏳"), ("Purchase orders", len(by_type.get("purchase_order", [])), "Order register", "📑")]
    elif module == "visitors":
        visits = by_type.get("visit", [])
        stats = [("Visitor profiles", len(by_type.get("visitor", [])), "Registered visitors", "🪪"), ("Currently on site", count_status(visits, {"checked_in"}), "Remember to check visitors out", "🏫"), ("Visits completed", count_status(visits, {"checked_out"}), "Recorded check-outs", "✓"), ("Visit log", len(visits), "All visit records", "📋")]
    else:
        stats = [("Campus records", len(active), "Active configuration entries", "⚙️")]
    cols = st.columns(min(4, len(stats)))
    for col, item in zip(cols, stats):
        with col:
            metric_card(str(item[0]), str(item[1]), str(item[2]), str(item[3]))

    # Highlight operational exceptions before the data-entry workflow.
    attention = []
    if module == "library":
        attention = [f'{row.get("reference")} · {row.get("title")} is past its due date' for row in overdue]
    elif module == "transport":
        for row in by_type.get("inspection", []):
            due_on = str(fields_of(row).get("next_due") or "")
            if due_on and due_on <= (date.today() + timedelta(days=30)).isoformat():
                attention.append(f'{row.get("title")} · vehicle inspection due {due_on}')
            if str(fields_of(row).get("outcome", "")).lower() in {"repair", "fail"}:
                attention.append(f'{row.get("title")} · inspection requires follow-up')
    elif module == "facilities":
        for row in by_type.get("inspection", []):
            due_on = str(fields_of(row).get("scheduled_on") or "")
            if due_on and due_on <= (date.today() + timedelta(days=30)).isoformat() and fields_of(row).get("outcome") == "pending":
                attention.append(f'{row.get("title")} · facility inspection scheduled {due_on}')
        for row in by_type.get("maintenance", []):
            if row.get("status") in {"open", "blocked"} and fields_of(row).get("priority") in {"high", "urgent"}:
                attention.append(f'{row.get("reference")} · {fields_of(row).get("priority")} priority work order')
    elif module == "hr":
        attention = [f'{row.get("reference")} · {row.get("title")} needs a leave decision' for row in by_type.get("leave", []) if row.get("status") in {"pending_approval", "active"}]
    elif module == "procurement":
        attention = [f'{row.get("reference")} · {row.get("title")} is awaiting approval' for row in by_type.get("request", []) if row.get("status") == "pending_approval"]
    elif module == "visitors":
        attention = [f'{row.get("reference")} · {row.get("title")} is still checked in' for row in by_type.get("visit", []) if row.get("status") == "checked_in"]
    if attention:
        with st.container(border=True):
            st.markdown("**Needs attention**")
            for item in attention[:5]:
                st.markdown(f"- {html_escape(item)}")
            if len(attention) > 5:
                st.caption(f"And {len(attention) - 5} more item(s).")

    st.markdown("### Workspace actions")
    st.caption("Choose a register below to add a record. Required fields are checked before saving.")
    tabs = st.tabs([label for _, label, _ in definitions])
    for tab, (kind, label, fields) in zip(tabs, definitions):
        with tab:
            st.caption(f"Add a {label.lower()} record to this school's {name.lower()} workspace.")
            with st.form(f"operation_{module}_{kind}_form", clear_on_submit=True):
                values = {}
                field_cols = st.columns(2) if len(fields) > 3 else [st.container()]
                for index, field in enumerate(fields):
                    field_key, field_label, placeholder = field[:3]
                    optional = len(field) > 3 and bool(field[3])
                    with field_cols[index % len(field_cols)]:
                        label_text = field_label + (" · optional" if optional else "")
                        values[field_key] = st.text_input(label_text, placeholder=placeholder)
                submitted = st.form_submit_button(f"Save {label.lower()}", type="primary", use_container_width=True)
            if submitted:
                required = [
                    field[1] for field in fields
                    if not (len(field) > 3 and bool(field[3])) and not values[field[0]].strip()
                ]
                if required:
                    st.warning("Please complete: " + ", ".join(required))
                else:
                    reference = values.get("reference") or values.get("code") or values.get("employee_number") or values.get("registration") or values.get("ticket") or values.get("accession") or values.get("route_code") or values.get("staff_code") or f"{module[:3].upper()}-{uuid4().hex[:8].upper()}"
                    record_title = values.get("title") or values.get("name") or values.get("full_name") or values.get("description") or label
                    payload = {"source_fields": {key: value.strip() for key, value in values.items()}}
                    initial_status = {
                        ("library", "loan"): "on_loan",
                        ("hr", "leave"): "pending_approval",
                        ("hr", "payroll"): "draft",
                        ("procurement", "request"): "pending_approval",
                        ("procurement", "purchase_order"): "draft",
                        ("facilities", "maintenance"): "open",
                        ("visitors", "visit"): "scheduled",
                    }.get((module, kind), "active")
                    body = {"module": module, "record_type": kind, "reference": reference.strip(), "title": record_title.strip(), "status": initial_status, "payload": payload}
                    try:
                        if live:
                            create_workspace_record(module, kind, values, api_request)
                            st.success(f"{label} saved to the school's dedicated workflow records.")
                        else:
                            records.append({"id": uuid4().hex, **body})
                            st.success(f"{label} added to this temporary demonstration session.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Record was not saved: {exc}")
                    except RuntimeError as exc:
                        st.error(str(exc))

    st.markdown("### Registers & activity")
    search = st.text_input("Search records", placeholder="Search by reference, name, type or status", key=f"{module}_register_search")
    status_filter = st.selectbox("Filter by status", ["All statuses"] + sorted({str(row.get("status", "")) for row in active}), key=f"{module}_register_status")
    visible = [row for row in active if (not search or search.casefold() in " ".join([str(row.get("reference", "")), str(row.get("title", "")), str(row.get("record_type", "")), str(row.get("status", "")), str(fields_of(row))]).casefold()) and (status_filter == "All statuses" or row.get("status") == status_filter)]
    if visible:
        rows = []
        for row in visible:
            source = fields_of(row)
            rows.append({"Reference": row.get("reference", ""), "Record": row.get("title", ""), "Type": row.get("record_type", "").replace("_", " ").title(), "Status": row.get("status", "").replace("_", " ").title(), "Details": " · ".join(str(value) for value in source.values() if value)})
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        if live:
            with st.expander("Workflow actions & approvals"):
                options = {f'{row.get("reference")} · {row.get("title")} · {row.get("record_type")}': row for row in visible}
                if options:
                    selected_label = st.selectbox("Select a record", list(options), key=f"{module}_status_record")
                    selected_row = options[selected_label]
                    kind = selected_row.get("record_type")
                    state = selected_row.get("status")
                    actions = []
                    if module == "library":
                        if kind == "loan" and state in {"on_loan", "overdue"}:
                            renewals = int(fields_of(selected_row).get("renewal_count") or 0)
                            actions = [("Return copy", "return", "")]
                            if renewals < 2:
                                actions.insert(0, ("Renew for 14 days", "renew", ""))
                        elif kind == "reservation" and state == "pending":
                            actions = [
                                ("Allocate the next available copy", "fulfil", ""),
                                ("Cancel reservation", "cancel", ""),
                            ]
                            expiry = fields_of(selected_row).get("expires_on")
                            if expiry and str(expiry) < date.today().isoformat():
                                actions.append(("Expire reservation", "expire", ""))
                        elif kind == "reservation" and state == "ready":
                            actions = [
                                ("Issue allocated copy to student", "issue", ""),
                                ("Cancel reservation and release copy", "cancel", ""),
                            ]
                            expiry = fields_of(selected_row).get("expires_on")
                            if expiry and str(expiry) < date.today().isoformat():
                                actions.append(("Expire reservation and reassign copy", "expire", ""))
                        elif kind == "copy" and state == "available":
                            actions = [
                                ("Verify physical copy", "verify", ""),
                                ("Send copy to repair", "send_to_repair", ""),
                                ("Mark copy lost", "mark_lost", ""),
                            ]
                        elif kind == "copy" and state == "repair":
                            actions = [
                                ("Verify physical copy", "verify", ""),
                                ("Restore copy to available", "restore_available", ""),
                                ("Mark copy lost", "mark_lost", ""),
                            ]
                    elif module == "transport" and kind == "allocation":
                        if state == "active":
                            actions = [("Suspend allocation", "suspended", ""), ("End allocation", "ended", "")]
                        elif state == "suspended":
                            actions = [("Reactivate allocation", "active", ""), ("End allocation", "ended", "")]
                    elif module == "facilities" and kind == "maintenance":
                        if state == "open":
                            actions = [("Start work", "in_progress", ""), ("Cancel work order", "cancelled", "")]
                        elif state in {"in_progress", "blocked"}:
                            actions = [("Mark completed", "completed", ""), ("Mark blocked", "blocked", "")]
                    elif module == "facilities" and kind == "inspection" and state == "pending":
                        actions = [("Mark inspection passed", "complete", "passed"), ("Record follow-up required", "complete", "action_required")]
                    elif module == "hr":
                        if kind == "leave" and state == "pending_approval":
                            actions = [("Approve leave", "review", "approved"), ("Reject leave", "review", "rejected")]
                        elif kind == "payroll":
                            if state == "draft":
                                actions = [("Submit payroll for review", "submit", "")]
                            elif state == "submitted":
                                actions = [("Approve payroll", "approve", "")]
                            elif state == "approved":
                                actions = [("Mark payroll paid", "mark_paid", "")]
                        elif kind == "attendance" and fields_of(selected_row).get("check_in") and not fields_of(selected_row).get("check_out"):
                            actions = [("Clock out", "clock_out", "")]
                    elif module == "procurement":
                        if kind == "request" and state == "draft":
                            actions = [("Submit request", "submit", "")]
                        elif kind == "request" and state == "pending_approval":
                            actions = [("Approve request", "review", "approved"), ("Reject request", "review", "rejected")]
                        elif kind == "purchase_order" and state == "draft":
                            actions = [("Issue purchase order", "issue", "")]
                    elif module == "visitors":
                        if kind == "visit" and state == "scheduled":
                            actions = [("Check visitor in", "check_in", "")]
                        elif kind == "visit" and state == "checked_in":
                            actions = [("Check visitor out", "check_out", "")]
                        elif kind == "visitor" and not fields_of(selected_row).get("anonymised"):
                            actions = [("Anonymise after retention", "anonymise", "")]
                    if actions:
                        action_labels = [item[0] for item in actions]
                        selected_action = st.selectbox("Available action", action_labels, key=f"{module}_action_value")
                        action_tuple = next(item for item in actions if item[0] == selected_action)
                        if st.button("Confirm workflow action", key=f"{module}_update_status", type="primary"):
                            try:
                                transition_workspace_record(
                                    module, selected_row, action_tuple[1], api_request,
                                    decision=action_tuple[2],
                                )
                                st.success(f"{selected_action} completed.")
                                st.rerun()
                            except (requests.RequestException, RuntimeError) as exc:
                                st.error(f"Workflow action failed: {exc}")
                    else:
                        st.info("No lifecycle action is available for this record in its current state.")
                    with st.expander("Audit history for this record"):
                        try:
                            history = load_workspace_history(module, selected_row, api_request)
                            if history:
                                history_rows = [{
                                    "When": item.get("created_at", ""),
                                    "Action": str(item.get("action", "")).replace("_", " ").title(),
                                    "By": item.get("actor", "System"),
                                    "Details": str(item.get("details", {})),
                                } for item in history]
                                st.dataframe(pd.DataFrame(history_rows), use_container_width=True, hide_index=True)
                            else:
                                st.caption("No audit events have been recorded for this item yet.")
                        except (requests.RequestException, RuntimeError) as exc:
                            st.warning(f"Audit history is temporarily unavailable: {exc}")
    else:
        st.info("No records match this search. Add a record above or adjust the filters.")
    if visible:
        st.download_button("Export filtered register · CSV", pd.DataFrame(rows).to_csv(index=False).encode("utf-8"), f"northstar-{module}-register.csv", "text/csv")
    if module == "inventory" and balances:
        st.markdown("### Stock on hand")
        item_lookup = {fields_of(item).get("code"): fields_of(item).get("name", item.get("title", "")) for item in by_type.get("item", [])}
        stock_rows = [{"Item": item_lookup.get(code, ""), "Item code": code, "Available quantity": max(value, 0)} for code, value in sorted(balances.items())]
        st.dataframe(pd.DataFrame(stock_rows), use_container_width=True, hide_index=True)
    if module == "transport":
        route_rows = []
        for route in by_type.get("route", []):
            source = fields_of(route)
            capacity = int(safe_number(source.get("capacity")))
            used = sum(1 for row in by_type.get("allocation", []) if row.get("status") == "active" and fields_of(row).get("route_code") == source.get("route_code"))
            route_rows.append({"Route": route.get("title"), "Route code": source.get("route_code"), "Seats used": used, "Capacity": capacity, "Seats available": max(capacity - used, 0)})
        if route_rows:
            st.markdown("### Route capacity")
            st.dataframe(pd.DataFrame(route_rows), use_container_width=True, hide_index=True)
    if not live:
        st.caption("Demonstration entries are held only in this browser session. They are not school records and will not be shared with other users.")


def generic_module(name):
    definitions = {
        "Library": ("library", [
            ("book", "Books", [
                ("accession", "Accession number", "LIB-0001"),
                ("title", "Book title", "Title"),
                ("author", "Author", "Author", True),
                ("isbn", "ISBN", "ISBN", True),
                ("category", "Category", "Fiction / Science", True),
                ("copies", "Number of physical copies", "Defaults to 1", True),
            ]),
            ("loan", "Book loans", [
                ("reference", "Loan reference", "LOAN-001", True),
                ("book_reference", "Book accession number", "LIB-0001"),
                ("borrower_id", "Student admission number or borrower name", "STU-001"),
                ("issued_on", "Issue date", "YYYY-MM-DD", True),
                ("due_on", "Due date", "YYYY-MM-DD"),
            ]),
            ("reservation", "Reservations", [
                ("reference", "Reservation reference", "RES-001", True),
                ("book_reference", "Book accession number", "LIB-0001"),
                ("borrower_id", "Student admission number", "STU-001"),
                ("reserved_on", "Reservation date", "YYYY-MM-DD", True),
                ("expires_on", "Expiry date (optional)", "YYYY-MM-DD", True),
            ]),
        ]),
        "Transport": ("transport", [
            ("vehicle", "Vehicles", [
                ("registration", "Registration number", "ABC-123"),
                ("name", "Vehicle make / model", "School bus 01", True),
                ("vehicle_type", "Vehicle type", "bus / van"),
                ("capacity", "Seat capacity", "e.g. 30"),
                ("inspection_due", "Inspection due date", "YYYY-MM-DD", True),
            ]),
            ("driver", "Drivers", [
                ("staff_code", "Existing employee number", "EMP-001"),
                ("licence_reference", "Licence reference", "Reference only"),
                ("licence_expires_on", "Licence expiry date", "YYYY-MM-DD", True),
                ("phone", "Contact number", "School contact", True),
            ]),
            ("route", "Routes & stops", [
                ("route_code", "Route code", "R-001"),
                ("name", "Route name", "North route"),
                ("stops", "Stops in travel order", "Stop A, Stop B, Stop C"),
                ("departure", "Departure time", "07:15", True),
                ("capacity", "Route seat limit", "Optional override", True),
                ("vehicle_registration", "Assigned vehicle registration", "ABC-123"),
                ("driver_employee_number", "Assigned driver employee number", "EMP-001"),
            ]),
            ("allocation", "Student allocations", [
                ("reference", "Allocation reference", "AL-001", True),
                ("student_id", "Student admission number", "STU-001"),
                ("route_code", "Route code", "R-001"),
                ("pickup_stop", "Pickup stop name", "Stop A"),
                ("starts_on", "Allocation start date", "YYYY-MM-DD", True),
            ]),
            ("inspection", "Vehicle inspections", [
                ("registration", "Vehicle registration", "ABC-123"),
                ("inspected_on", "Inspection date", "YYYY-MM-DD"),
                ("next_due", "Next inspection due", "YYYY-MM-DD", True),
                ("outcome", "Inspection outcome", "pass / repair / fail"),
                ("inspector_employee_number", "Inspector employee number", "EMP-001", True),
                ("notes", "Inspection notes", "Findings and follow-up", True),
            ]),
        ]),
        "Facilities": ("facilities", [
            ("building", "Buildings", [
                ("code", "Building code", "BLK-A"),
                ("name", "Building name", "Main building"),
                ("address", "Campus location", "Campus address", True),
            ]),
            ("space", "Campus spaces", [
                ("code", "Room / space code", "ROOM-101"),
                ("name", "Space name", "Science laboratory"),
                ("building", "Building name", "Main building"),
                ("space_type", "Space type", "classroom / lab / hall"),
                ("capacity", "Capacity", "e.g. 30", True),
            ]),
            ("asset", "Facilities assets", [
                ("code", "Asset tag", "AST-001"),
                ("name", "Asset name", "Projector"),
                ("location", "Space name", "Science laboratory"),
                ("condition", "Condition", "good / fair / needs_repair / retired"),
            ]),
            ("maintenance", "Maintenance work orders", [
                ("ticket", "Work order number", "FM-001", True),
                ("location", "Space name", "Science laboratory"),
                ("description", "Issue / work description", "What needs attention?"),
                ("priority", "Priority", "low / normal / high / urgent"),
                ("assigned_to_employee_number", "Assigned employee number", "EMP-001"),
                ("due_on", "Target completion date", "YYYY-MM-DD", True),
            ]),
            ("inspection", "Facility inspections", [
                ("location", "Space name", "Science laboratory"),
                ("scheduled_on", "Scheduled inspection date", "YYYY-MM-DD"),
                ("inspector_employee_number", "Inspector employee number", "EMP-001"),
                ("notes", "Inspection notes", "Findings", True),
            ]),
        ]),
        "HR & Payroll": ("hr", [
            ("employee", "Staff records", [
                ("employee_number", "Employee number", "EMP-001"),
                ("full_name", "Full name", "Staff member"),
                ("job_title", "Job title", "Teacher / Administrator"),
                ("department", "Department name", "Academics", True),
                ("email", "Work email", "name@school.edu", True),
            ]),
            ("attendance", "Staff attendance", [
                ("reference", "Attendance reference", "ATT-001", True),
                ("employee_number", "Employee number", "EMP-001"),
                ("attendance_date", "Date", "YYYY-MM-DD"),
                ("check_in", "Check-in time", "07:45", True),
                ("check_out", "Check-out time", "15:00", True),
                ("attendance_status", "Status", "present / late / absent / excused / remote"),
            ]),
            ("leave", "Leave requests", [
                ("reference", "Request reference", "LV-001", True),
                ("employee_number", "Employee number", "EMP-001"),
                ("leave_type", "Leave type", "annual / sick / personal"),
                ("start_date", "Start date", "YYYY-MM-DD"),
                ("end_date", "End date", "YYYY-MM-DD"),
                ("reason", "Reason", "Reason for leave", True),
            ]),
            ("payroll", "Payroll cycles", [
                ("reference", "Payroll reference", "PAY-2026-12"),
                ("period_starts_on", "Period start", "YYYY-MM-DD"),
                ("period_ends_on", "Period end", "YYYY-MM-DD"),
            ]),
            ("payslip", "Payslips", [
                ("reference", "Payslip reference", "PS-001", True),
                ("payroll_reference", "Payroll reference", "PAY-2026-12"),
                ("employee_number", "Employee number", "EMP-001"),
                ("base_pay", "Base pay", "100000.00"),
                ("allowances", "Allowances", "0.00", True),
                ("deductions", "Deductions", "0.00", True),
            ]),
        ]),
        "Inventory": ("inventory", [
            ("item", "Stock items", [
                ("code", "Item SKU", "INV-001"),
                ("name", "Item name", "Exercise books"),
                ("category", "Category", "Stationery / Lab / Sports", True),
                ("unit", "Unit of measure", "each / box / pack", True),
                ("reorder_level", "Reorder level", "e.g. 20", True),
            ]),
            ("movement", "Stock movements", [
                ("reference", "Movement reference", "MOV-001", True),
                ("item_code", "Item SKU", "INV-001"),
                ("movement_type", "Movement", "received / issued / adjustment"),
                ("quantity", "Quantity", "e.g. 50"),
                ("adjustment_direction", "Adjustment direction", "increase / decrease", True),
                ("destination", "Issued to / received from", "Department or supplier", True),
            ]),
        ]),
        "Procurement": ("procurement", [
            ("supplier", "Suppliers", [
                ("code", "Supplier code", "SUP-001"),
                ("name", "Supplier name", "Supplier organisation"),
                ("contact", "Contact person", "Name", True),
                ("email", "Business email", "contact@example.com", True),
            ]),
            ("request", "Purchase requests", [
                ("reference", "Request reference", "PR-001", True),
                ("requested_by", "Requesting employee number", "EMP-001"),
                ("title", "Requested items", "Laboratory equipment"),
                ("department", "Department name or code", "Science", True),
                ("justification", "Business justification", "Why is it needed?"),
                ("needed_by", "Needed by date", "YYYY-MM-DD", True),
            ]),
            ("purchase_order", "Purchase orders", [
                ("reference", "Purchase order number", "PO-001"),
                ("purchase_request_reference", "Approved purchase request reference", "PR-001"),
                ("supplier_code", "Supplier code", "SUP-001"),
                ("description", "Order line description", "Items ordered"),
                ("order_date", "Order date", "YYYY-MM-DD", True),
                ("item_code", "Inventory item SKU", "INV-001", True),
                ("quantity", "Ordered quantity", "e.g. 10"),
                ("unit_price", "Unit price", "e.g. 250.00"),
            ]),
            ("goods_receipt", "Goods receipts", [
                ("reference", "Goods receipt reference", "GR-001"),
                ("purchase_order_reference", "Issued purchase order reference", "PO-001"),
                ("line_description", "Exact purchase-order line description", "Exercise books"),
                ("item_code", "Inventory SKU (if linked)", "INV-001", True),
                ("quantity_received", "Quantity received", "e.g. 25"),
                ("received_on", "Date received", "YYYY-MM-DD", True),
                ("delivery_note", "Delivery note reference", "Supplier delivery note", True),
            ]),
        ]),
        "Visitor Management": ("visitors", [
            ("visitor", "Visitor register", [
                ("reference", "Visitor reference", "VIS-001", True),
                ("full_name", "Visitor name", "Full name"),
                ("organisation", "Organisation", "Organisation", True),
                ("contact", "Contact number", "Reception contact", True),
            ]),
            ("visit", "Visit log", [
                ("reference", "Visit reference", "VST-001", True),
                ("visitor_reference", "Visitor reference", "VIS-001"),
                ("host", "Staff host employee number", "EMP-001"),
                ("purpose", "Visit purpose", "Meeting / Delivery"),
                ("scheduled_for", "Scheduled visit time", "2026-12-08T09:00:00+05:00", True),
                ("retention_until", "Record retention end date", "YYYY-MM-DD"),
            ]),
        ]),
        "Settings": ("facilities", [
            ("building", "Buildings", [
                ("code", "Building code", "BLK-A"),
                ("name", "Building name", "Main building"),
                ("address", "Campus location", "Campus address", True),
            ]),
            ("space", "School spaces", [
                ("code", "Space code", "ROOM-101"),
                ("name", "Space name", "Classroom"),
                ("building", "Building", "Main block", True),
                ("space_type", "Space type", "classroom / lab"),
                ("capacity", "Capacity", "e.g. 30", True),
            ]),
        ]),
    }
    module, definitions = definitions.get(name, ("facilities", [
        ("space", "Records", [
            ("reference", "Reference", "REC-001", True),
            ("title", "Title", "Record title"),
        ]),
    ]))
    operational_workspace(name, module, definitions)

def student_learning_page():
    heading("STUDENT EXPERIENCE • LEARNING SPACE", "Your learning, all in one place",
            "A private view of your enrolled classes, attendance, published results and homework.")
    try:
        data = api_request("GET", "/api/student-portal/")
    except (requests.RequestException, RuntimeError) as exc:
        st.error(f"Your student workspace could not be loaded: {exc}")
        return
    student = data.get("student", {})
    attendance = data.get("attendance", {})
    classes = data.get("classes", [])
    assignments = data.get("assignments", [])
    reports = data.get("report_cards", [])
    st.markdown(f'**{html_escape(student.get("name", "Student"))}** · {html_escape(student.get("admission_number", ""))} · {html_escape(student.get("grade", ""))} {html_escape(student.get("section", ""))}')
    cols = st.columns(4)
    with cols[0]: metric_card("My classes", str(len(classes)), "Active enrolments", "▦")
    with cols[1]: metric_card("Attendance", f'{attendance.get("attendance_rate"):.1f}%' if attendance.get("attendance_rate") is not None else "—", "Present or late", "◷")
    with cols[2]: metric_card("Assignments", str(len(assignments)), "Published learning tasks", "✎")
    with cols[3]: metric_card("Report cards", str(len(reports)), "Official published results", "▤")
    st.markdown("")
    left, right = st.columns([1, 1], gap="large")
    with left:
        panel_title("My classes")
        if classes:
            for item in classes:
                st.markdown(f'<div class="module-card module-violet" style="margin-bottom:9px"><b>{html_escape(item.get("name", "Class"))}</b><div class="small-muted">Active enrolment</div></div>', unsafe_allow_html=True)
        else:
            st.info("Your school has not added an active class enrolment yet.")
        panel_title("Recent attendance")
        recent = attendance.get("recent", [])
        if recent:
            st.dataframe(pd.DataFrame([{"Date": row.get("date"), "Status": str(row.get("status", "")).title()} for row in recent]), use_container_width=True, hide_index=True)
        else:
            st.caption("No attendance entries have been recorded yet.")
    with right:
        panel_title("Upcoming and recent homework")
        if assignments:
            for item in assignments[:6]:
                submission = item.get("submission") or {}
                st.markdown(f'**{html_escape(item.get("title", "Assignment"))}** · {html_escape(item.get("subject", ""))}')
                st.caption(f'{item.get("class_name", "")} · Due: {item.get("due_at") or "Not specified"} · Submission: {submission.get("status", "Not submitted")}')
                if submission.get("feedback"):
                    st.info(f'Teacher feedback: {submission["feedback"]}')
        else:
            st.info("Your teachers have not published any assignments yet.")
    st.markdown("")
    panel_title("Published report cards")
    if reports:
        for report in reports:
            with st.expander(f'{report.get("period", "Academic period")} · {report.get("class_name", "Class")}', expanded=False):
                a, b = st.columns(2)
                with a: metric_card("Overall percentage", f'{report.get("overall_percentage") or "—"}%', "Official published result", "↗")
                with b: metric_card("Overall grade", report.get("overall_grade") or "—", "School grading scale", "A")
                subjects = report.get("subjects", [])
                if subjects:
                    st.dataframe(pd.DataFrame([{"Subject": x.get("subject"), "Percentage": x.get("percentage"), "Grade": x.get("grade"), "Teacher feedback": x.get("teacher_comment")} for x in subjects]), use_container_width=True, hide_index=True)
                if report.get("teacher_comment"): st.write("Teacher:", report["teacher_comment"])
                if report.get("principal_comment"): st.write("Principal:", report["principal_comment"])
    else:
        st.info("Your official report cards will appear here after the school publishes them.")


    st.markdown("")
    panel_title("My learning portfolio", "A private collection of completed work, reflections and goals")
    try:
        portfolio = api_request("GET", "/api/student-portfolio/")
    except (requests.RequestException, RuntimeError) as exc:
        st.error(f"Your learning portfolio could not be loaded: {exc}")
        return

    featured_ids = {str(item.get("submission_id")) for item in portfolio.get("entries", [])}
    completed_work = [
        item for item in assignments
        if (item.get("submission") or {}).get("status") == "graded"
        and str((item.get("submission") or {}).get("id")) not in featured_ids
    ]
    with st.expander("＋ Feature a completed assignment", expanded=bool(completed_work and not portfolio.get("entries"))):
        if not completed_work:
            st.caption("Graded written assignments will appear here when they are ready to feature.")
        else:
            work_options = {
                f'{item.get("title", "Assignment")} · {item.get("subject", "Subject")} · {(item.get("submission") or {}).get("submitted_at", "")[:10]}':
                    (item, item.get("submission") or {})
                for item in completed_work
            }
            with st.form("student_portfolio_feature_work"):
                selected_work = st.selectbox("Completed work", list(work_options))
                caption = st.text_input("Why are you featuring this work? (optional)", max_chars=500)
                feature = st.form_submit_button("Add to my portfolio", type="primary")
                if feature:
                    _, chosen_submission = work_options[selected_work]
                    try:
                        api_request("POST", "/api/student-portfolio/", json={
                            "kind": "entry", "submission_id": chosen_submission["id"], "caption": caption.strip(),
                        })
                        st.success("Completed work added to your portfolio.")
                        st.rerun()
                    except requests.HTTPError as exc:
                        st.error(f"Work could not be added. ({exc.response.status_code})")
                    except (requests.RequestException, RuntimeError) as exc:
                        st.error(str(exc))

    work_col, reflection_col = st.columns(2, gap="large")
    with work_col:
        st.markdown("**Featured work**")
        entries = portfolio.get("entries", [])
        if entries:
            for item in entries:
                with st.container(border=True):
                    st.markdown(f'**{html_escape(item.get("assignment", "Completed assignment"))}**')
                    st.caption(f'{html_escape(item.get("subject", ""))} · {html_escape(item.get("class_name", ""))}')
                    if item.get("caption"):
                        st.write(item["caption"])
                    if item.get("score") is not None:
                        st.metric("Score", f'{item["score"]} / {item.get("maximum_score", "—")}')
                    st.write(item.get("response_text", ""))
                    if item.get("teacher_feedback"):
                        st.info(f'Teacher feedback: {item["teacher_feedback"]}')
                    for mark in item.get("rubric_scores", []):
                        st.caption(f'{mark.get("criterion")}: {mark.get("score")} / {mark.get("maximum_points")}')
                        if mark.get("feedback"):
                            st.write(mark["feedback"])
        else:
            st.caption("Choose a graded assignment to start your portfolio.")

    with reflection_col:
        st.markdown("**Learning reflections**")
        with st.form("student_portfolio_reflection"):
            reflection_title = st.text_input("Reflection title", max_chars=120)
            reflection_body = st.text_area("What did you learn? What would you improve next time?", max_chars=3000, height=120)
            save_reflection = st.form_submit_button("Save reflection")
            if save_reflection:
                try:
                    api_request("POST", "/api/student-portfolio/", json={
                        "kind": "reflection", "title": reflection_title, "body": reflection_body,
                    })
                    st.success("Reflection saved.")
                    st.rerun()
                except requests.HTTPError as exc:
                    st.error(f"Reflection could not be saved. ({exc.response.status_code})")
                except (requests.RequestException, RuntimeError) as exc:
                    st.error(str(exc))
        for item in portfolio.get("reflections", []):
            with st.container(border=True):
                st.markdown(f'**{html_escape(item.get("title", "Reflection"))}**')
                st.write(item.get("body", ""))

    st.markdown("**Learning goals**")
    with st.form("student_portfolio_goal"):
        goal_title = st.text_input("A goal you want to work towards", max_chars=120)
        goal_description = st.text_input("How will you work towards it? (optional)", max_chars=1000)
        goal_date = st.date_input("Target date", value=date.today() + timedelta(days=30))
        save_goal = st.form_submit_button("Add learning goal")
        if save_goal:
            try:
                api_request("POST", "/api/student-portfolio/", json={
                    "kind": "goal", "title": goal_title, "description": goal_description,
                    "target_date": goal_date.isoformat(),
                })
                st.success("Learning goal saved.")
                st.rerun()
            except requests.HTTPError as exc:
                st.error(f"Goal could not be saved. ({exc.response.status_code})")
            except (requests.RequestException, RuntimeError) as exc:
                st.error(str(exc))

    goals = portfolio.get("goals", [])
    if goals:
        for item in goals:
            goal_cols = st.columns([5, 1])
            with goal_cols[0]:
                status_label = "Completed" if item.get("status") == "completed" else "In progress"
                st.markdown(f'**{html_escape(item.get("title", "Learning goal"))}** · {status_label}')
                if item.get("description"):
                    st.caption(item["description"])
                if item.get("target_date"):
                    st.caption(f'Target date: {item["target_date"]}')
            with goal_cols[1]:
                if item.get("status") != "completed" and st.button("Complete", key=f'portfolio_goal_complete_{item["id"]}'):
                    try:
                        api_request("PATCH", f'/api/student-portfolio/goals/{item["id"]}/', json={"status": "completed"})
                        st.success("Goal marked as completed.")
                        st.rerun()
                    except (requests.RequestException, RuntimeError) as exc:
                        st.error(str(exc))
    else:
        st.caption("Your learning goals will appear here.")

    if portfolio.get("timeline"):
        with st.expander("Learning journey timeline"):
            for item in portfolio["timeline"]:
                st.caption(f'{str(item.get("date", ""))[:10]} · {item.get("kind", "").replace("_", " ").title()}')
                st.write(f'**{item.get("title", "")}** · {item.get("detail", "")}')


def assignments_page():
    role = st.session_state.active_school.get("role", "") if st.session_state.active_school else ""
    heading("ACADEMIC CENTRE • HOMEWORK", "Assignments & homework",
            "Publish learning tasks, collect student work and return meaningful teacher feedback.")
    if role == "student":
        try:
            assignments = api_records("/api/assignments/")
        except (requests.RequestException, RuntimeError) as exc:
            st.error(f"Assignments could not be loaded: {exc}")
            return
        if not assignments:
            st.info("No published assignments are available for your enrolled classes.")
            return
        for item in assignments:
            submission = item.get("submission") or {}
            with st.expander(f'{item.get("title", "Assignment")} · {item.get("subject", "")}', expanded=False):
                st.caption(f'{item.get("class_name", "")} · Due: {item.get("due_at") or "Not specified"} · Maximum score: {item.get("maximum_score", "100")}')
                st.write(item.get("instructions") or "No additional instructions.")
                if item.get("rubric"):
                    st.markdown("**How this work will be assessed**")
                    for criterion in item["rubric"]:
                        st.caption(f'{criterion["title"]} · {criterion["maximum_points"]} points')
                        if criterion.get("description"):
                            st.write(criterion["description"])
                if submission:
                    st.markdown(f'**Submission status:** {submission.get("status", "submitted").title()}')
                    if submission.get("score") is not None:
                        st.metric("Your score", f'{submission["score"]} / {item.get("maximum_score", "100")}')
                    if submission.get("is_late"):
                        st.warning("This work was submitted after the due date.")
                    if submission.get("feedback"):
                        st.info(f'Teacher feedback: {submission["feedback"]}')
                    for mark in submission.get("rubric_scores", []):
                        st.caption(f'{mark.get("criterion_title")}: {mark.get("score")} / {mark.get("maximum_points")}')
                        if mark.get("feedback"):
                            st.write(mark["feedback"])
                if item.get("status") == "published" and submission.get("status") != "graded":
                    with st.form(f'student_submission_{item["id"]}'):
                        response_text = st.text_area("Your written response", value=submission.get("response_text", ""), height=180, max_chars=20000)
                        submit_work = st.form_submit_button("Submit work", type="primary")
                        if submit_work:
                            try:
                                result = api_request("POST", f'/api/assignments/{item["id"]}/submissions/', json={"response_text": response_text})
                                st.success("Your work has been submitted.")
                                st.rerun()
                            except requests.HTTPError as exc:
                                st.error(f"Submission was not accepted. ({exc.response.status_code})")
                            except (requests.RequestException, RuntimeError) as exc:
                                st.error(str(exc))
        st.caption("Assignments support written responses and criterion-by-criterion marking. Secure file attachments are a separate future milestone.")
        return

    if role not in {"owner", "admin", "teacher"}:
        st.warning("Your account does not have assignment-management access.")
        return
    try:
        class_subjects = api_records("/api/class-subjects/")
        classes = {str(row["id"]): row.get("name", "Class") for row in api_records("/api/classes/")}
        subjects = {str(row["id"]): row.get("name", "Subject") for row in api_records("/api/subjects/")}
        assignments = api_records("/api/assignments/")
    except (requests.RequestException, RuntimeError) as exc:
        st.error(f"Academic setup could not be loaded: {exc}")
        return
    subject_options = {}
    for row in class_subjects:
        class_id = str(row.get("school_class", ""))
        subject_id = str(row.get("subject", ""))
        label = f'{classes.get(class_id, class_id[:8])} · {subjects.get(subject_id, subject_id[:8])}'
        subject_options[label] = str(row["id"])
    if role in {"owner", "admin", "teacher"}:
        with st.expander("＋ Create an assignment", expanded=not assignments):
            if not subject_options:
                st.info("Create a class and assign subjects before creating homework.")
            else:
                with st.form("create_assignment"):
                    chosen_subject = st.selectbox("Class and subject", list(subject_options))
                    title = st.text_input("Assignment title")
                    instructions = st.text_area("Instructions", height=110)
                    maximum = st.number_input("Maximum score", min_value=1.0, max_value=100000.0, value=100.0, step=1.0)
                    rubric_text = st.text_area(
                        "Optional marking rubric",
                        placeholder="Scientific understanding | 40\nEvidence and observations | 35\nClarity of explanation | 25",
                        help="One criterion per line: criterion title | maximum points. Points must add up to the assignment maximum.",
                        height=100,
                    )
                    due = st.date_input("Due date", value=date.today() + timedelta(days=7))
                    publish = st.checkbox("Publish immediately", value=True)
                    create = st.form_submit_button("Create assignment", type="primary")
                    if create:
                        try:
                            rubric = []
                            for line in rubric_text.splitlines():
                                if not line.strip():
                                    continue
                                if "|" not in line:
                                    raise ValueError("Use the format: criterion title | maximum points.")
                                criterion_title, points_text = line.rsplit("|", 1)
                                rubric.append({"title": criterion_title.strip(), "maximum_points": points_text.strip()})
                            result = api_request("POST", "/api/assignments/", json={
                                "class_subject": subject_options[chosen_subject],
                                "title": title, "instructions": instructions,
                                "maximum_score": str(maximum), "rubric": rubric,
                                "due_at": datetime.combine(due, datetime.max.time()).isoformat(),
                                "status": "published" if publish else "draft",
                            })
                            st.success("Assignment created.")
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))
                        except requests.HTTPError as exc:
                            st.error(f"The assignment could not be created. Check the rubric total and your subject permissions. ({exc.response.status_code})")
                        except (requests.RequestException, RuntimeError) as exc:
                            st.error(str(exc))
    panel_title("Assignments in this school workspace")
    if not assignments:
        st.info("No assignments have been created yet.")
    for item in assignments:
        with st.expander(f'{item.get("title", "Assignment")} · {item.get("class_name", "")} · {item.get("subject", "")}', expanded=False):
            st.caption(f'Status: {item.get("status", "draft")} · Due: {item.get("due_at") or "Not specified"} · Maximum: {item.get("maximum_score")}')
            st.write(item.get("instructions") or "No additional instructions.")
            if item.get("rubric"):
                st.markdown("**Marking rubric**")
                for criterion in item["rubric"]:
                    st.caption(f'{criterion["title"]} — {criterion["maximum_points"]} points')
                    if criterion.get("description"):
                        st.write(criterion["description"])
            if item.get("status") == "draft":
                if st.button("Publish assignment", key=f'publish_assignment_{item["id"]}'):
                    try:
                        api_request("PATCH", f'/api/assignments/{item["id"]}/', json={"status": "published"})
                        st.success("Assignment published.")
                        st.rerun()
                    except (requests.RequestException, RuntimeError) as exc:
                        st.error(str(exc))
            try:
                submissions = api_records(f'/api/assignments/{item["id"]}/submissions/')
            except (requests.RequestException, RuntimeError):
                submissions = []
            st.markdown(f'**Submissions received: {len(submissions)}**')
            for submission in submissions:
                with st.container(border=True):
                    st.write(submission.get("response_text", ""))
                    if submission.get("score") is not None:
                        st.metric("Score", f'{submission["score"]} / {item.get("maximum_score")}')
                    if submission.get("is_late"):
                        st.warning("Submitted after the due date.")
                    with st.form(f'grade_submission_{submission["id"]}'):
                        rubric_scores = []
                        if item.get("rubric"):
                            saved_marks = {str(row.get("criterion_id")): row for row in submission.get("rubric_scores", [])}
                            for criterion in item["rubric"]:
                                saved = saved_marks.get(str(criterion["id"]), {})
                                st.markdown(f'**{criterion["title"]}** · {criterion["maximum_points"]} points')
                                criterion_score = st.number_input(
                                    f'Score — {criterion["title"]}',
                                    min_value=0.0, max_value=float(criterion["maximum_points"]),
                                    value=min(float(saved.get("score") or 0), float(criterion["maximum_points"])),
                                    step=0.5, key=f'rubric_{submission["id"]}_{criterion["id"]}',
                                )
                                criterion_feedback = st.text_input(
                                    f'Feedback — {criterion["title"]}',
                                    value=saved.get("feedback", ""),
                                    key=f'rubric_feedback_{submission["id"]}_{criterion["id"]}',
                                )
                                rubric_scores.append({"criterion_id": criterion["id"], "score": str(criterion_score), "feedback": criterion_feedback})
                            score = sum(float(row["score"]) for row in rubric_scores)
                            st.metric("Calculated total", f'{score:g} / {item.get("maximum_score")}')
                        else:
                            score = st.number_input("Score", min_value=0.0, max_value=float(item.get("maximum_score") or 100), value=float(submission.get("score") or 0), step=1.0, key=f'score_{submission["id"]}')
                        feedback = st.text_area("Overall teacher feedback", value=submission.get("feedback", ""), key=f'feedback_{submission["id"]}')
                        grade = st.form_submit_button("Save feedback and grade", type="primary")
                        if grade:
                            try:
                                grade_payload = {"feedback": feedback}
                                if rubric_scores:
                                    grade_payload["rubric_scores"] = rubric_scores
                                else:
                                    grade_payload["score"] = str(score)
                                api_request("POST", f'/api/assignments/{item["id"]}/submissions/{submission["id"]}/grade/', json=grade_payload)
                                st.success("Rubric, grade and feedback saved.")
                                st.rerun()
                            except requests.HTTPError as exc:
                                st.error(f"The grade was not saved. ({exc.response.status_code})")
                            except (requests.RequestException, RuntimeError) as exc:
                                st.error(str(exc))



def set_active_page(page_name):
    st.session_state.active_page = page_name


def role_workspace(role):
    """Return the pages exposed to a membership role; API permissions remain authoritative."""
    return role_workspace_pages(role, [item[0] for item in MODULES])


def portal_overview_page(role):
    role_titles = {
        "teacher": ("Your teaching workspace", "A focused home for the classes, learning and daily work you support."),
        "guardian": ("Your family portal", "A clear place for school communication and community updates."),
        "student": ("Your learning space", "A focused home for school life, communication and learning."),
    }
    title, subtitle = role_titles.get(role, ("Your Northstar workspace", "Your school's learning, communication and progress workspace."))
    if role == "student":
        student_learning_page()
        return
    heading("NORTHSTAR • PERSONAL WORKSPACE", title, subtitle)
    if role == "teacher":
        try:
            classes = api_records("/api/classes/")
            attendance = api_records("/api/attendance/")
            today = date.today().isoformat()
            todays_records = [row for row in attendance if row.get("attendance_date") == today]
            a, b, c = st.columns(3)
            with a: metric_card("School classes", str(len(classes)), "Classes configured for this school", "▦")
            with b: metric_card("Registers today", str(len(todays_records)), "Attendance records recorded today", "◷")
            with c: metric_card("Your role", "Teacher", "Teaching and learning access", "✎")
            st.markdown("")
            panel_title("Teaching toolkit", "Your everyday teaching actions")
            shortcuts = [("Classes & Subjects", "Review the academic structure"), ("Timetable", "View the school timetable"), ("Attendance", "Open a class register"), ("Exams & Gradebook", "Work with assessments and grades")]
            cols = st.columns(2)
            for index, (page, desc) in enumerate(shortcuts):
                with cols[index % 2]:
                    with st.container():
                        st.markdown(f"**{page}**")
                        st.caption(desc)
                        if st.button("Open workspace →", key=f"teacher_shortcut_{page}", use_container_width=True):
                            set_active_page(page)
                            st.rerun()
        except requests.RequestException as exc:
            st.error(f"Teaching data could not be loaded: {exc}")
    else:
        a, b, c = st.columns(3)
        with a: metric_card("Your portal", "Ready", "Signed-in school workspace", "✦")
        with b: metric_card("School updates", "Explore", "Announcements and community information", "✉")
        with c: metric_card("School calendar", "Explore", "Events and important dates", "▣")
        st.markdown("")
        st.info("Your personal student/guardian records will appear here once the school enables the linked family and learner portal workflows. This preview does not expose the school's full student directory or financial records.")
        for page, desc in [("Communications", "Read school notices and community updates."), ("Events & Calendar", "Explore upcoming school activities and dates.")]:
            with st.container():
                st.markdown(f"**{page}**")
                st.caption(desc)
                if st.button("Open workspace →", key=f"{role}_shortcut_{page}", use_container_width=True):
                    set_active_page(page)
                    st.rerun()


def sidebar_navigation(available_pages):
    groups = NAVIGATION_GROUPS
    st.session_state.setdefault("active_page", "Overview")
    current = normalize_active_page(
        st.session_state.get("active_page"),
        available_pages,
    )
    st.session_state.active_page = current

    # A compact workspace finder makes a large school platform easier to scan.
    search_query = st.text_input(
        "Find a workspace",
        key="northstar_workspace_search",
        placeholder="Search students, attendance, fees…",
        label_visibility="collapsed",
    ).strip().casefold()
    if search_query:
        st.caption("Showing matching school workspaces")
    else:
        st.markdown(
            '<div class="ns-sidebar-hint">YOUR SCHOOL, IN ONE PLACE</div>',
            unsafe_allow_html=True,
        )

    descriptions = {item[0]: item[2] for item in MODULES}
    visible_count = 0
    for group_name, visible in filter_navigation_groups(
        groups,
        available_pages,
        search_query,
        descriptions,
    ):
        st.markdown(f'<div class="sidebar-section">{group_name}</div>', unsafe_allow_html=True)
        for name in visible:
            module = next((item for item in MODULES if item[0] == name), None)
            icon = module[1] if module else {"Sign in": "🔐", "Register School": "🏫"}.get(name, "•")
            nav_key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
            photo_id = NAV_PHOTOS.get(name)
            if photo_id:
                thumb_url = f"https://images.unsplash.com/{photo_id}?auto=format&fit=crop&w=96&h=96&q=72"
                st.markdown(
                    f'<style>div[class*="st-key-northstar_nav_{nav_key}"] button::before{{'
                    f'content:"";display:inline-block;width:29px;height:29px;flex:0 0 29px;'
                    f'margin-right:10px;vertical-align:middle;border-radius:9px;'
                    f'background-image:url("{thumb_url}");background-size:cover;background-position:center;'
                    f'box-shadow:0 2px 8px rgba(0,0,0,.22);}}</style>',
                    unsafe_allow_html=True,
                )
            st.button(
                f"{icon}   {name}",
                key=f"northstar_nav_{nav_key}",
                type="primary" if current == name else "secondary",
                use_container_width=True,
                on_click=set_active_page,
                args=(name,),
            )
            visible_count += 1
    if search_query and not visible_count:
        st.info("No matching workspace. Try a subject such as students, learning, finance or attendance.")
    return st.session_state.active_page


def main():
    role = st.session_state.active_school.get("role", "visitor") if st.session_state.active_school else "visitor"
    available_pages = (
        role_workspace(role)
        if st.session_state.api_token
        else ["Overview", "Sign in", "Register School"] + [item[0] for item in MODULES if item[0] != "Overview"]
    )
    pages = {
        "Sign in": render_login,
        "Register School": render_school_registration,
        "Overview": public_landing_page if role == "visitor" else (overview_page if role in {"owner", "admin", "principal"} else lambda: portal_overview_page(role)),
        "Admissions": admissions_page,
        "Students": students_page,
        "Parents & Guardians": lambda: people_page("Parents & Guardians"),
        "Family Portal": family_portal_page,
        "Staff & Teachers": lambda: people_page("Staff & Teachers"),
        "Classes & Subjects": academics_page,
        "Timetable": timetable_page,
        "Attendance": attendance_page,
        "Exams & Gradebook": gradebook_page,
        "Report Cards": report_cards_page,
        "Learning Space": student_learning_page,
        "Assignments & Homework": assignments_page,
        "Fees & Finance": finance_page,
        "Library": lambda: generic_module("Library"),
        "Transport": lambda: generic_module("Transport"),
        "Communications": communications_page,
        "Community Learning Hub": community_hub_page,
        "Events & Calendar": events_page,
        "Reports & Analytics": reports_page,
        "HR & Payroll": lambda: generic_module("HR & Payroll"),
        "Facilities": lambda: generic_module("Facilities"),
        "Inventory": lambda: generic_module("Inventory"),
        "Procurement": lambda: generic_module("Procurement"),
        "Visitor Management": lambda: generic_module("Visitor Management"),
        "Settings": lambda: generic_module("Settings"),
    }

    with st.sidebar:
        st.markdown('<div class="sidebar-brand">✦ NORTHSTAR</div><div class="sidebar-sub">SCHOOL MANAGEMENT OS</div>', unsafe_allow_html=True)
        st.markdown("")
        if st.session_state.api_token and st.session_state.active_school:
            school = st.session_state.active_school
            school_name = html_escape(school.get("name", "School workspace"))
            st.markdown(f'<div class="workspace-identity"><div class="identity-kicker">YOUR SCHOOL</div><div class="identity-name">{school_name}</div><div class="identity-meta">{html_escape(st.session_state.api_user)} · {role.replace("_"," ").title()}</div></div>', unsafe_allow_html=True)
            if len(st.session_state.api_schools) > 1:
                school_names = [f'{s["name"]} · {s["role"].replace("_", " ").title()}' for s in st.session_state.api_schools]
                selected = st.selectbox("Switch institution", school_names, index=next((i for i,s in enumerate(st.session_state.api_schools) if s["id"] == school["id"]), 0), key=f"active_school_picker_{st.session_state.get('auth_session_version', 0)}")
                st.session_state.active_school = st.session_state.api_schools[school_names.index(selected)]
                role = st.session_state.active_school.get("role", "visitor")
                available_pages = role_workspace(role)
        else:
            st.markdown('<div class="workspace-identity"><div class="identity-kicker">NORTHSTAR FOR SCHOOLS</div><div class="identity-name">One connected school</div><div class="identity-meta">People · Learning · Operations</div></div>', unsafe_allow_html=True)
            st.caption("Explore the school workspaces and see how each team can work together.")
        st.divider()
        # Keep account actions above the long workspace list so they are easy to find.
        if st.session_state.api_token:
            st.markdown('<div class="sidebar-section">Account</div>', unsafe_allow_html=True)
            if st.button("↪  Sign out securely", key="northstar_signout", use_container_width=True):
                signout_error = None
                try:
                    api_request("POST", "/api/logout/")
                except (requests.RequestException, RuntimeError) as exc:
                    signout_error = exc
                st.session_state.api_token = ""
                st.session_state.api_user = ""
                st.session_state.api_schools = []
                st.session_state.active_school = None
                st.session_state.active_page = "Sign in"
                if signout_error:
                    st.session_state["signout_warning"] = "You have been signed out of this browser, but server-side token revocation could not be confirmed."
                st.rerun()
        current = sidebar_navigation(available_pages)

    if st.session_state.api_token:
        role = st.session_state.active_school.get("role", role)
        available_pages = role_workspace(role)
        if current not in available_pages:
            current = "Overview"
            st.session_state.active_page = current
    else:
        current = st.session_state.active_page
    if current == "Overview" and role in {"teacher", "guardian", "student", "department_head"}:
        pages[current] = lambda: portal_overview_page(role)
    signout_warning = st.session_state.pop("signout_warning", None)
    if signout_warning:
        st.warning(signout_warning)
    school_label = html_escape(st.session_state.active_school.get("name", "School workspace")) if st.session_state.active_school else "Your school, connected"
    st.markdown(f'<div class="topline"><span>WORKSPACE / {current}</span><span>{role.replace("_"," ").title() if role != "visitor" else "School community"}</span></div><div class="northstar-masthead"><div><div class="northstar-wordmark"><span>✦</span>NORTHSTAR</div><div class="northstar-tagline">A connected workspace for the whole school</div></div><div class="northstar-school">{school_label}<br><span class="role-pill">{role.replace("_"," ").title() if role != "visitor" else "Product preview"}</span></div></div>', unsafe_allow_html=True)
    if st.session_state.api_token and role in {"owner", "admin", "principal"}:
        service = api_readiness()
        api_label = "Connected" if service.get("ready") else "Unavailable"
        db_label = service.get("database", "not checked").replace("_", " ").title()
        cache_label = service.get("cache", "not checked").replace("_", " ").title()
        email_label = service.get("email_delivery", "not checked").replace("_", " ").title()
        st.markdown(
            f'<div class="ns-service-ribbon"><span><b>API</b> {html_escape(api_label)}</span>'
            f'<span><b>Database</b> {html_escape(db_label)}</span>'
            f'<span><b>Shared cache</b> {html_escape(cache_label)}</span>'
            f'<span><b>Email</b> {html_escape(email_label)}</span></div>',
            unsafe_allow_html=True,
        )
        if service.get("email_delivery") == "not_configured":
            st.info("Email delivery is not configured. School verification, password recovery and staff/student invitations will remain unavailable until the institution configures its SMTP provider.")
        if not service.get("ready"):
            st.warning("The API is not fully ready. Check the deployment's database and shared-cache services before entering school records.")
    try:
        pages[current]()
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "unknown"
        if status == 403:
            st.error(str(exc))
        else:
            st.error(f"The service returned an error ({status}). Check your school permissions or contact the administrator.")
    except (requests.RequestException, RuntimeError) as exc:
        st.error(f"The school service could not complete this action: {exc}")


if __name__=="__main__":
    main()
