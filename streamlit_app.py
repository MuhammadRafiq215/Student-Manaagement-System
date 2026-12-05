from __future__ import annotations

import os
from datetime import date, datetime, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

st.set_page_config(
    page_title="Northstar | School OS",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Northstar is a fictional-data showcase unless a Django API URL and credentials
# are configured. Only the student directory is currently persisted by the API.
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
    ("Overview","◈","Command centre","blue"),
    ("Admissions","✧","Applications & enrolment","violet"),
    ("Students","♧","Student information system","blue"),
    ("Parents & Guardians","♡","Family relationships","pink"),
    ("Staff & Teachers","♙","People & departments","teal"),
    ("Classes & Subjects","▦","Academic structure","amber"),
    ("Timetable","▤","Schedules & rooms","violet"),
    ("Attendance","◷","Daily registers","teal"),
    ("Exams & Gradebook","✎","Assessment & results","pink"),
    ("Fees & Finance","＄","Billing & collections","amber"),
    ("Library","▤","Books & circulation","blue"),
    ("Transport","⌁","Routes & vehicles","teal"),
    ("Communications","✉","Messages & notices","violet"),
    ("Events & Calendar","▣","School life","pink"),
    ("Reports & Analytics","⌁","Insights & exports","amber"),
    ("HR & Payroll","♧","Staff operations","blue"),
    ("Facilities","⌂","Campus operations","teal"),
    ("Settings","⚙","School configuration","violet"),
]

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
    if response.status_code == 401:
        st.session_state.api_token = ""
        raise RuntimeError("Your session expired. Please sign in again.")
    response.raise_for_status()
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


def heading(kicker: str, title: str, subtitle: str):
    st.markdown(
        f'<div class="hero"><div class="kicker">{kicker}</div>'
        f'<div class="hero-title">{title}</div><div class="hero-sub">{subtitle}</div></div>',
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
        payload = api_request("GET", "/api/students/")
        rows = payload.get("results", payload) if isinstance(payload, dict) else payload
        frame = pd.DataFrame(rows)
        if not frame.empty:
            frame["name"] = (frame.get("first_name", "").fillna("") + " " + frame.get("last_name", "").fillna("")).str.strip()
            frame["id"] = frame.get("admission_number", frame.get("id", ""))
        return frame, True
    return st.session_state.demo_students.copy(), False


def render_login():
    heading("SECURE ACCESS • NORTHSTAR IDENTITY", "Welcome to Northstar", "Sign in to your school workspace. Your account only sees schools where it has an active membership.")
    if not API_BASE:
        st.warning("The Django API URL is not configured. Set NORTHSTAR_API_URL in the Streamlit deployment secrets to enable real sign-in and persistent student records.")
        st.code('NORTHSTAR_API_URL = "https://your-django-api.example.com"', language="toml")
    left, right = st.columns([1.1, .9], gap="large")
    with left:
        st.markdown("""
        <div class="panel">
        <div class="kicker">ONE PLATFORM • EVERY SCHOOL</div>
        <h2>Everything your school needs, in one organised place.</h2>
        <p style="color:#748198">A connected workspace for school leaders, teachers, families and learners — designed to scale from one campus to a multi-school group.</p>
        <div style="display:flex;gap:9px;flex-wrap:wrap;margin-top:1.1rem">
          <span class="tag tag-blue">Student lifecycle</span><span class="tag tag-violet">Academic operations</span>
          <span class="tag tag-teal">School finance</span><span class="tag tag-pink">Family engagement</span>
        </div></div>
        """, unsafe_allow_html=True)
        st.markdown("")
        st.markdown("#### Built around clear school operations")
        for label, desc in [
            ("01 · One secure identity","Django authentication and school membership permissions."),
            ("02 · School-level data","Student records are scoped to the selected school."),
            ("03 · Expandable modules","Admissions, academics, finance, transport and more."),
        ]:
            st.markdown(f"**{label}**  \n<small style='color:#7b879c'>{desc}</small>", unsafe_allow_html=True)
    with right:
        with st.form("northstar_login"):
            st.markdown("### Sign in")
            username = st.text_input("Username", placeholder="Your school username")
            password = st.text_input("Password", type="password", placeholder="Your password")
            submit = st.form_submit_button("Sign in securely", type="primary", use_container_width=True)
            if submit:
                if not API_BASE:
                    st.error("The API is not configured yet. Ask the administrator to configure NORTHSTAR_API_URL.")
                elif not username.strip() or not password:
                    st.error("Enter both username and password.")
                else:
                    try:
                        response = requests.post(f"{API_BASE}/api/token/", json={"username": username.strip(), "password": password}, timeout=12)
                        response.raise_for_status()
                        st.session_state.api_token = response.json()["token"]
                        st.session_state.api_user = username.strip()
                        st.session_state.api_schools = requests.get(
                            f"{API_BASE}/api/schools/",
                            headers={"Authorization": f"Token {st.session_state.api_token}"},
                            timeout=12,
                        ).json()
                        if not st.session_state.api_schools:
                            st.session_state.api_token = ""
                            st.error("This account has no active school membership. Ask your school administrator for access.")
                        else:
                            st.session_state.active_school = st.session_state.api_schools[0]
                            st.success("Signed in. Your school workspace is ready.")
                            st.rerun()
                    except requests.RequestException:
                        st.error("Could not reach the school API. Check the API URL and try again.")
                    except (KeyError, ValueError):
                        st.error("The API returned an unexpected sign-in response.")
        st.caption("Passwords are sent directly to your configured Django API over HTTPS. Northstar does not store them in the Streamlit session.")


def overview_page():
    frame, live = students_frame()
    total = len(frame)
    avg_att = float(frame["attendance"].mean()) if total and "attendance" in frame else 0
    avg_score = float(frame["average"].mean()) if total and "average" in frame else 0
    at_risk = int((frame["attendance"] < 85).sum()) if total and "attendance" in frame else 0
    heading("COMMAND CENTRE • SCHOOL OVERVIEW", "Good day. Here's your school at a glance.", "A live operational snapshot for leadership, with quick access to the work that matters.")
    cols = st.columns(4)
    with cols[0]: metric_card("Enrolled students", f"{total:,}", "Current selected-school directory", "♧")
    with cols[1]: metric_card("Attendance average", f"{avg_att:.1f}%", "Illustrative cohort indicator", "◷")
    with cols[2]: metric_card("Academic average", f"{avg_score:.1f}%", "Sample performance indicator", "✎")
    with cols[3]: metric_card("Follow-up flags", str(at_risk), "Students below 85% attendance", "♡")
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
        panel_title("Today's priorities", "A practical queue for the school office")
        priorities = [
            ("Admissions","Review 6 applications awaiting documents","tag-violet"),
            ("Attendance","Follow up on students with low attendance","tag-teal"),
            ("Finance","Reconcile outstanding fee instalments","tag-amber"),
            ("Academics","Publish the upcoming assessment plan","tag-pink"),
        ]
        for title, desc, tag in priorities:
            st.markdown(f'<div class="panel" style="margin-bottom:9px"><span class="tag {tag}">{title}</span><div style="font-weight:750;margin-top:8px">{desc}</div></div>',unsafe_allow_html=True)
    st.markdown("")
    panel_title("Explore your platform", "18 connected workspaces — choose a module from the sidebar")
    cols = st.columns(6)
    for i,(name,icon,desc,color) in enumerate(MODULES):
        with cols[i%6]:
            st.markdown(f'<div class="module-card"><div class="module-icon">{icon}</div><div class="module-title">{name}</div><div class="module-sub">{desc}</div></div>',unsafe_allow_html=True)
            if i%6==5: st.markdown("")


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
    heading("STUDENT LIFECYCLE • ADMISSIONS","Admissions & applications","Track the journey from first enquiry to an enrolled learner.")
    a,b,c,d=st.columns(4)
    for col,label,value,note,icon in zip([a,b,c,d],["New enquiries","Applications","Awaiting documents","Offers accepted"],["28","16","6","9"],["This month","Current cycle","Needs follow-up","Ready for enrolment"],["✧","▤","◷","✓"]):
        with col: metric_card(label,value,note,icon)
    st.markdown("")
    panel_title("Admissions pipeline","Illustrative admissions workflow — not yet connected to the Django database")
    stages=pd.DataFrame({"Stage":["Enquiry","Application started","Documents review","Assessment","Offer made","Enrolled"],"Applicants":[28,22,16,12,10,9]})
    fig=px.funnel(stages,x="Applicants",y="Stage",color="Stage",color_discrete_sequence=["#536cf2","#8a63e8","#dc6b9c","#e0a13e","#20a994","#54a7d8"])
    fig.update_layout(height=370,showlegend=False,paper_bgcolor="white",margin=dict(l=10,r=10,t=20,b=10))
    st.plotly_chart(fig,use_container_width=True)
    with st.expander("Create an enquiry (preview)"):
        with st.form("admission_enquiry"):
            name=st.text_input("Applicant name"); guardian=st.text_input("Parent / guardian"); desired=st.selectbox("Applying for",["Grade 1","Grade 2","Grade 3","Grade 6","Grade 9","Grade 11"])
            if st.form_submit_button("Add enquiry"):
                if name.strip(): st.success(f"Preview enquiry prepared for {name}. Database workflow is on the roadmap.")
                else: st.error("Enter the applicant name.")


def people_page(kind):
    is_guardian=kind=="Parents & Guardians"
    heading("COMMUNITY • FAMILY RELATIONSHIPS" if is_guardian else "PEOPLE • FACULTY & STAFF",kind,"A structured view of the people who make the school community work.")
    if is_guardian:
        a,b,c=st.columns(3)
        with a: metric_card("Guardian accounts","642","Across the demo school","♡")
        with b: metric_card("Linked learners","518","Family relationships","♧")
        with c: metric_card("Unread messages","23","Illustrative inbox count","✉")
        st.info("Guardian accounts, consent and learner relationships are planned backend modules. No real family records are stored here.")
        st.dataframe(pd.DataFrame([{"Guardian":"Samina Khan","Learner":"Aisha Khan","Relationship":"Mother","Portal":"Invited"},{"Guardian":"Imran Ahmed","Learner":"Hamza Ahmed","Relationship":"Father","Portal":"Active"},{"Guardian":"Nadia Malik","Learner":"Zara Malik","Relationship":"Mother","Portal":"Active"}]),use_container_width=True,hide_index=True)
    else:
        a,b,c=st.columns(3)
        with a: metric_card("Teaching staff","24","Across academic departments","♙")
        with b: metric_card("Departments","7","Academic and operations","▦")
        with c: metric_card("On leave today","2","Illustrative HR indicator","◷")
        st.dataframe(pd.DataFrame(SEED_STAFF),use_container_width=True,hide_index=True)
        st.caption("Staff directory is illustrative and not yet connected to payroll or identity records.")


def academics_page():
    heading("ACADEMICS • CURRICULUM & LEARNING","Classes, subjects & academic progress","Organise year groups, class sections, subjects and learner performance.")
    tabs=st.tabs(["Classes & subjects","Gradebook preview","Learning support"])
    with tabs[0]:
        st.dataframe(pd.DataFrame([
            {"Class":"Grade 10 A","Class teacher":"Dr. Sana Farooq","Students":28,"Room":"B-204","Subjects":8},
            {"Class":"Grade 10 B","Class teacher":"Mr. Bilal Raza","Students":26,"Room":"B-205","Subjects":8},
            {"Class":"Grade 11 A","Class teacher":"Ms. Hira Noor","Students":24,"Room":"C-301","Subjects":6},
            {"Class":"Grade 9 A","Class teacher":"Mr. Usman Tariq","Students":30,"Room":"A-108","Subjects":9},
        ]),use_container_width=True,hide_index=True)
    with tabs[1]:
        frame,_=students_frame()
        if not frame.empty and "average" in frame:
            fig=px.histogram(frame,x="average",nbins=8,color_discrete_sequence=["#8064e8"])
            fig.update_layout(height=300,paper_bgcolor="white",plot_bgcolor="white",xaxis_title="Average score (%)",yaxis_title="Students")
            st.plotly_chart(fig,use_container_width=True)
        st.info("Assessment creation, marking workflows and saved gradebooks are planned for the next backend release.")
    with tabs[2]:
        st.markdown("**Student support watchlist**")
        frame,_=students_frame()
        if not frame.empty and "attendance" in frame:
            st.dataframe(frame.loc[frame["attendance"]<85,[c for c in ["name","grade","attendance"] if c in frame.columns]],use_container_width=True,hide_index=True)
        st.caption("Support indicators are examples, not diagnoses or automated decisions.")


def timetable_page():
    heading("ACADEMIC OPERATIONS • SCHEDULING","Timetable & room planner","A weekly view of lessons, rooms and teacher allocations.")
    days=["Monday","Tuesday","Wednesday","Thursday","Friday"]
    slots=["08:00–08:45","08:50–09:35","09:50–10:35","10:40–11:25","11:45–12:30","12:35–13:20"]
    subjects=["Mathematics","Physics","English","Computer Science","Chemistry","History"]
    timetable=[]
    for i,slot in enumerate(slots):
        row={"Period":slot}
        for j,day in enumerate(days): row[day]=subjects[(i+j)%len(subjects)]
        timetable.append(row)
    st.dataframe(pd.DataFrame(timetable),use_container_width=True,hide_index=True)
    st.info("Timetable shown is a sample. Conflict detection, room allocation and teacher availability require the scheduling backend.")


def attendance_page():
    heading("DAILY OPERATIONS • ATTENDANCE","Attendance centre","Review attendance patterns and prepare a class register.")
    frame,_=students_frame()
    if frame.empty: st.info("Add students to begin."); return
    date_value=st.date_input("Register date",value=date.today())
    class_options=sorted(frame["grade"].dropna().astype(str).unique()) if "grade" in frame else []
    selected=st.selectbox("Class / grade",class_options) if class_options else None
    subset=frame[frame["grade"]==selected].copy() if selected else frame.copy()
    if "name" not in subset: subset["name"]=subset["first_name"].astype(str)+" "+subset["last_name"].astype(str)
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
            st.success("Register saved to this session. Persistent attendance API is not yet implemented.")
    statuses=list(st.session_state[key].values())
    a,b,c,d=st.columns(4)
    for col,label,count,icon in zip([a,b,c,d],["Present","Absent","Late","Excused"],[statuses.count(x) for x in ["Present","Absent","Late","Excused"]],["✓","!","◷","＋"]):
        with col: metric_card(label,str(count),"Current register",icon)


def finance_page():
    heading("FINANCE • FEE MANAGEMENT","Fees & finance","A clear operational view of billing, instalments and collections.")
    a,b,c,d=st.columns(4)
    for col,label,value,note,icon in zip([a,b,c,d],["Billed this term","Collected","Outstanding","Scholarships"],["PKR 8.4M","PKR 6.9M","PKR 1.5M","PKR 420K"],["Illustrative totals","82% collection rate","Pending instalments","Awarded support"],["＄","✓","◷","✧"]):
        with col: metric_card(label,value,note,icon)
    left,right=st.columns([1.2,1])
    with left:
        panel_title("Monthly collections")
        months=["Aug","Sep","Oct","Nov","Dec","Jan"]
        values=[920,1080,1120,980,1320,1480]
        fig=px.area(x=months,y=values,markers=True)
        fig.update_traces(line_color="#20a994",fillcolor="rgba(32,169,148,.12)")
        fig.update_layout(height=300,paper_bgcolor="white",plot_bgcolor="white",xaxis_title="",yaxis_title="PKR thousands")
        st.plotly_chart(fig,use_container_width=True)
    with right:
        panel_title("Fee collection status")
        fig=go.Figure(data=[go.Pie(labels=["Collected","Outstanding","Scholarship"],values=[69,15,16],hole=.68,marker=dict(colors=["#20a994","#e0a13e","#8a63e8"]))])
        fig.update_layout(height=300,showlegend=True,paper_bgcolor="white",margin=dict(l=5,r=5,t=10,b=5))
        st.plotly_chart(fig,use_container_width=True)
    st.info("Finance figures are fictional placeholders. Payment processing, invoices and student balances are not connected to a live ledger.")


def communications_page():
    heading("COMMUNITY • COMMUNICATIONS","Announcements & messaging","Draft school-wide updates and keep communication organised.")
    with st.form("new_notice"):
        title=st.text_input("Announcement title")
        category=st.selectbox("Audience / category",["All school","Parents & guardians","Students","Teachers","Academics","Events"])
        body=st.text_area("Message",height=100)
        submit=st.form_submit_button("Publish to demo feed",type="primary")
        if submit:
            if title.strip() and body.strip():
                st.session_state.demo_notices.insert(0,{"title":title.strip(),"body":body.strip(),"category":category,"date":"Just now"})
                st.success("Announcement added to this demo session.")
            else: st.error("Add a title and message.")
    st.markdown("")
    for notice in st.session_state.demo_notices:
        st.markdown(f'<div class="panel" style="margin-bottom:10px"><span class="tag tag-violet">{notice["category"]}</span><h3 style="margin:.6rem 0 .25rem">{notice["title"]}</h3><div style="color:#748198">{notice["body"]}</div><div class="small-muted" style="margin-top:.7rem">{notice["date"]}</div></div>',unsafe_allow_html=True)


def events_page():
    heading("SCHOOL LIFE • EVENTS & CALENDAR","Events & school calendar","Bring academic dates, activities and community events into one shared view.")
    events=pd.DataFrame([
        {"Date":"08 Dec 2026","Event":"Inter-house debate","Audience":"Senior school","Venue":"Auditorium","Status":"Scheduled"},
        {"Date":"12 Dec 2026","Event":"Science showcase","Audience":"Grades 8–11","Venue":"Innovation Lab","Status":"Registration open"},
        {"Date":"16 Dec 2026","Event":"Family–teacher meetings","Audience":"Families","Venue":"Classrooms","Status":"Planning"},
        {"Date":"21 Dec 2026","Event":"Winter break begins","Audience":"Whole school","Venue":"—","Status":"Confirmed"},
    ])
    st.dataframe(events,use_container_width=True,hide_index=True)
    with st.expander("Add an event (preview)"):
        with st.form("add_event"):
            name=st.text_input("Event name"); event_date=st.date_input("Event date",value=date.today()+timedelta(days=7)); audience=st.selectbox("Audience",["Whole school","Students","Families","Staff"])
            if st.form_submit_button("Create event"):
                if name.strip(): st.success(f"{name} is ready for the events backend.")
                else: st.error("Enter an event name.")


def reports_page():
    heading("INTELLIGENCE • REPORTS & ANALYTICS","Reports & analytics","Turn school operations into clear, useful information for decision-makers.")
    frame,_=students_frame()
    a,b,c=st.columns(3)
    with a: metric_card("Student records",str(len(frame)),"Current selected school","♧")
    with b: metric_card("Average attendance",f'{frame["attendance"].mean():.1f}%' if len(frame) and "attendance" in frame else "—","Illustrative","◷")
    with c: metric_card("Average score",f'{frame["average"].mean():.1f}%' if len(frame) and "average" in frame else "—","Illustrative","✎")
    if len(frame) and "grade" in frame:
        summary=frame.groupby("grade",as_index=False).agg(Students=("grade","size"))
        st.dataframe(summary,use_container_width=True,hide_index=True)
        st.download_button("Export grade summary",summary.to_csv(index=False).encode("utf-8"),"northstar-grade-summary.csv","text/csv")
    st.caption("Live reports will expand as attendance, assessment, finance and admissions records become persistent backend modules.")


def generic_module(name):
    descriptions={
        "Library":("Library & resources","Manage the school collection, lending activity, returns and reading resources.",["Catalogue","Loans & returns","Overdue items","Reading lists"]),
        "Transport":("Transport & routes","Organise routes, vehicles, stops and transport assignments.",["Route planner","Vehicle register","Driver assignments","Student route lists"]),
        "HR & Payroll":("People operations","A central workspace for staff records, leave and payroll administration.",["Staff profiles","Leave requests","Payroll periods","Contracts & documents"]),
        "Facilities":("Campus & facilities","Keep track of rooms, assets, maintenance and campus operations.",["Room directory","Maintenance requests","Asset register","Safety inspections"]),
        "Settings":("School configuration","Configure the school identity, academic year, roles and workspace preferences.",["School profile","Academic calendar","User access & roles","Notifications & integrations"]),
    }
    title,subtitle,items=descriptions.get(name,(name,"A dedicated workspace for this school-management function.",["Overview","Records","Workflows","Reports"]))
    heading("NORTHSTAR WORKSPACE • "+name.upper(),title,subtitle)
    cols=st.columns(4)
    colors=["tag-blue","tag-violet","tag-teal","tag-amber"]
    icons=["◈","▦","✧","⌁"]
    for i,(col,item) in enumerate(zip(cols,items)):
        with col:
            st.markdown(f'<div class="module-card"><div class="module-icon">{icons[i]}</div><div class="module-title">{item}</div><div class="module-sub">Dedicated workspace</div></div>',unsafe_allow_html=True)
    st.markdown("")
    st.info(f"{name} is part of the Northstar product structure. Its dedicated database models, permissions, workflows and automated tests are planned; this screen is currently a design preview.")
    with st.expander("Module readiness"):
        st.write("**Available now:** visual workspace, navigation and product structure.")
        st.write("**Still required:** persistent Django models, tenant-scoped API endpoints, role permissions, validation, audit history and workflow tests.")


def main():
    if not st.session_state.api_token:
        render_login()
        st.divider()
        st.markdown("#### Explore the public product preview")
        preview=st.selectbox("Open a preview workspace",["Overview","Students","Admissions","Academics","Timetable","Attendance","Fees & Finance","Communications","Reports & Analytics"])
        if preview=="Overview": overview_page()
        elif preview=="Students": students_page()
        elif preview=="Admissions": admissions_page()
        elif preview=="Academics": academics_page()
        elif preview=="Timetable": timetable_page()
        elif preview=="Attendance": attendance_page()
        elif preview=="Fees & Finance": finance_page()
        elif preview=="Communications": communications_page()
        elif preview=="Reports & Analytics": reports_page()
        return

    school_names=[f'{s["name"]} · {s["role"].replace("_"," ").title()}' for s in st.session_state.api_schools]
    with st.sidebar:
        st.markdown("# ✦ NORTHSTAR")
        st.caption("SCHOOL MANAGEMENT OS")
        st.divider()
        selected=st.selectbox("ACTIVE SCHOOL",school_names,index=max(0,next((i for i,s in enumerate(st.session_state.api_schools) if s["id"]==st.session_state.active_school["id"]),0)))
        st.session_state.active_school=st.session_state.api_schools[school_names.index(selected)]
        st.markdown(f"**{st.session_state.active_school['name']}**")
        st.caption(f"Signed in as {st.session_state.api_user}")
        st.divider()
        st.caption("NAVIGATION")
        module_names=[m[0] for m in MODULES]
        current=st.radio("Workspace",module_names,label_visibility="collapsed")
        st.divider()
        st.caption("CONNECTED SERVICES")
        st.markdown("🟢 Django identity")
        st.markdown("🟢 School membership")
        st.markdown("🟢 Student records API")
        st.markdown("🟡 Other modules in preview")
        if st.button("Sign out",use_container_width=True):
            st.session_state.api_token=""
            st.session_state.api_user=""
            st.session_state.api_schools=[]
            st.session_state.active_school=None
            st.rerun()
        st.caption("Northstar · Multi-school platform")
    pages={
        "Overview":overview_page,
        "Admissions":admissions_page,
        "Students":students_page,
        "Parents & Guardians":lambda:people_page("Parents & Guardians"),
        "Staff & Teachers":lambda:people_page("Staff & Teachers"),
        "Classes & Subjects":academics_page,
        "Timetable":timetable_page,
        "Attendance":attendance_page,
        "Exams & Gradebook":academics_page,
        "Fees & Finance":finance_page,
        "Library":lambda:generic_module("Library"),
        "Transport":lambda:generic_module("Transport"),
        "Communications":communications_page,
        "Events & Calendar":events_page,
        "Reports & Analytics":reports_page,
        "HR & Payroll":lambda:generic_module("HR & Payroll"),
        "Facilities":lambda:generic_module("Facilities"),
        "Settings":lambda:generic_module("Settings"),
    }
    try:
        pages[current]()
    except requests.RequestException:
        st.error("The school API could not be reached. Check the Django service and try refreshing.")


if __name__=="__main__":
    main()
