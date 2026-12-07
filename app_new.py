
import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import time

from pathlib import Path
from datetime import date, timedelta
from chapters import get_subjects, get_chapters, add_custom_chapter

# ==========================================
# 1. CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="WORK FLOW | Academic Planner",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded"
)

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data_new"
DATA_DIR.mkdir(exist_ok=True)

BACKLOG_FILE = DATA_DIR / "backlog.csv"
SETTINGS_FILE = DATA_DIR / "settings.csv"
STUDY_LOG_FILE = DATA_DIR / "study_logs.csv"
STREAK_SETTINGS_FILE = DATA_DIR / "streak_settings.csv"

COLUMNS = [
    "Subject",
    "Chapter",
    "Difficulty",
    "Total_Hours",
    "Completed_Hours",
    "Deadline"
]

# ==========================================
# 2. DATA FUNCTIONS
# ==========================================

def load_backlog():
    if BACKLOG_FILE.exists():
        try:
            df = pd.read_csv(BACKLOG_FILE)

            for column in COLUMNS:
                if column not in df.columns:
                    df[column] = 0 if "Hours" in column else ""

            return df[COLUMNS]

        except (pd.errors.EmptyDataError, pd.errors.ParserError):
            pass

    return pd.DataFrame(columns=COLUMNS)


def save_backlog(df):
    df.to_csv(BACKLOG_FILE, index=False)


def get_daily_hours():
    if SETTINGS_FILE.exists():
        try:
            settings = pd.read_csv(SETTINGS_FILE)
            if not settings.empty:
                return int(settings.iloc[0]["Daily_Hours"])
        except (pd.errors.EmptyDataError, pd.errors.ParserError, KeyError):
            pass

    return 5


def save_daily_hours(hours):
    pd.DataFrame([{"Daily_Hours": hours}]).to_csv(
        SETTINGS_FILE, index=False
    )


def load_study_logs():
    """Load actual study hours recorded by date."""
    columns = ["Date", "Study_Hours"]
    if STUDY_LOG_FILE.exists():
        try:
            logs = pd.read_csv(STUDY_LOG_FILE)
            if not all(column in logs.columns for column in columns):
                return pd.DataFrame(columns=columns)
            logs = logs[columns].copy()
            logs["Date"] = pd.to_datetime(logs["Date"], errors="coerce").dt.date
            logs["Study_Hours"] = pd.to_numeric(
                logs["Study_Hours"], errors="coerce"
            ).fillna(0.0).clip(lower=0)
            return logs.dropna(subset=["Date"])
        except (pd.errors.EmptyDataError, pd.errors.ParserError, ValueError):
            pass
    return pd.DataFrame(columns=columns)


def save_study_log(logs):
    logs.to_csv(STUDY_LOG_FILE, index=False)


def add_hours_to_today(hours):
    """Add completed focus time to today's existing study log."""
    if hours <= 0:
        return
    logs = load_study_logs()
    today = date.today()
    today_total = 0.0
    if not logs.empty:
        today_total = float(logs.loc[logs["Date"] == today, "Study_Hours"].sum())
        logs = logs[logs["Date"] != today]
    updated_total = today_total + float(hours)
    logs = pd.concat([
        logs,
        pd.DataFrame([{"Date": today.isoformat(), "Study_Hours": updated_total}])
    ], ignore_index=True)
    save_study_log(logs)


def get_streak_goal():
    if STREAK_SETTINGS_FILE.exists():
        try:
            settings = pd.read_csv(STREAK_SETTINGS_FILE)
            if not settings.empty and "Streak_Goal_Hours" in settings.columns:
                return max(0.5, float(settings.iloc[0]["Streak_Goal_Hours"]))
        except (pd.errors.EmptyDataError, pd.errors.ParserError, KeyError, ValueError):
            pass
    return 1.0


def save_streak_goal(hours):
    pd.DataFrame([{"Streak_Goal_Hours": float(hours)}]).to_csv(
        STREAK_SETTINGS_FILE, index=False
    )


def get_streak_stats(logs, goal_hours):
    """Return current and best streaks based on days meeting the goal."""
    if logs.empty:
        return 0, 0, 0

    daily = logs.groupby("Date")["Study_Hours"].sum()
    qualifying_days = set(daily[daily >= float(goal_hours)].index)
    today = date.today()

    # Today's streak remains active through today; otherwise check from yesterday.
    streak_end = today if today in qualifying_days else today - timedelta(days=1)
    current = 0
    cursor = streak_end
    while cursor in qualifying_days:
        current += 1
        cursor -= timedelta(days=1)

    best = 0
    run = 0
    previous = None
    for logged_day in sorted(qualifying_days):
        if previous is not None and logged_day == previous + timedelta(days=1):
            run += 1
        else:
            run = 1
        best = max(best, run)
        previous = logged_day

    return current, best, len(qualifying_days)


def calculate_progress(df):
    if df.empty:
        return 0

    total = pd.to_numeric(
        df["Total_Hours"], errors="coerce"
    ).fillna(0).sum()

    completed = pd.to_numeric(
        df["Completed_Hours"], errors="coerce"
    ).fillna(0).sum()

    if total <= 0:
        return 0

    return round(min(100, completed / total * 100))


def generate_daily_schedule(df, hours_per_day):
    """Create a day-wise plan from today through the latest backlog deadline."""
    if df.empty:
        return pd.DataFrame(columns=["Date", "Subject", "Chapter", "Hours", "Difficulty"]), []

    work = df.copy().reset_index(drop=True)
    work["Total_Hours"] = pd.to_numeric(work["Total_Hours"], errors="coerce").fillna(0.0)
    work["Completed_Hours"] = pd.to_numeric(work["Completed_Hours"], errors="coerce").fillna(0.0)
    work["Remaining"] = (work["Total_Hours"] - work["Completed_Hours"]).clip(lower=0)
    work["Due"] = pd.to_datetime(work["Deadline"], errors="coerce").dt.date
    today = date.today()

    overdue = work[(work["Remaining"] > 0) & work["Due"].notna() & (work["Due"] < today)]
    active = work[work["Remaining"] > 0].copy()
    if active.empty:
        return pd.DataFrame(columns=["Date", "Subject", "Chapter", "Hours", "Difficulty"]), []

    # Earlier deadlines come first; harder chapters win ties.
    difficulty_rank = {"Hard": 0, "Medium": 1, "Easy": 2}
    active["Difficulty_Rank"] = active["Difficulty"].map(difficulty_rank).fillna(1)
    active["Due_Sort"] = active["Due"].apply(lambda d: d if pd.notna(d) else date.max)
    active = active.sort_values(["Due_Sort", "Difficulty_Rank"], kind="stable")

    latest_due = active["Due"].dropna()
    total_pending = float(active["Remaining"].sum())
    days_needed = max(1, int((total_pending + float(hours_per_day) - 0.0001) // float(hours_per_day)))
    workload_end = today + timedelta(days=days_needed - 1)
    last_day = max(max(latest_due) if not latest_due.empty else workload_end, workload_end, today)
    schedule_rows = []
    remaining_by_row = {idx: float(row["Remaining"]) for idx, row in active.iterrows()}
    day = today
    while day <= last_day and any(value > 0.0001 for value in remaining_by_row.values()):
        capacity = float(hours_per_day)
        for idx, row in active.iterrows():
            if capacity <= 0.0001:
                break
            pending = remaining_by_row[idx]
            if pending <= 0.0001:
                continue
            allocated = min(pending, capacity)
            schedule_rows.append({
                "Date": day,
                "Subject": row["Subject"],
                "Chapter": row["Chapter"],
                "Hours": round(allocated, 2),
                "Difficulty": row["Difficulty"]
            })
            remaining_by_row[idx] -= allocated
            capacity -= allocated
        day += timedelta(days=1)

    unscheduled = []
    for idx, row in active.iterrows():
        left = remaining_by_row[idx]
        if left > 0.0001:
            unscheduled.append({
                "Subject": row["Subject"],
                "Chapter": row["Chapter"],
                "Remaining_Hours": round(left, 2),
                "Deadline": row["Due"]
            })

    return pd.DataFrame(schedule_rows), unscheduled


# ==========================================
# 3. CUSTOM DESIGN
# ==========================================

st.markdown("""
<style>
/* ---------- Main application ---------- */
.stApp {
    background: linear-gradient(135deg, #0B1020 0%, #17152F 52%, #20254A 100%);
    color: #F5F3FF;
}
[data-testid="stHeader"] {
    background: rgba(11, 16, 32, 0.82);
}
.block-container {
    padding-top: 2rem;
    padding-bottom: 2.5rem;
}
h1, h2, h3 {
    color: #E4DCFF !important;
    letter-spacing: -0.02em;
}
p, label, span {
    color: #E5E7EB;
}

/* ---------- Sidebar surface ---------- */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #11172D 0%, #171A36 55%, #11172D 100%);
    border-right: 1px solid rgba(167, 139, 250, 0.22);
}
section[data-testid="stSidebar"] > div {
    padding: 1.2rem 0.9rem 1.5rem 0.9rem;
}
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
    margin-bottom: 0.25rem;
}

/* Brand panel */
.wf-brand {
    padding: 18px 15px 17px 15px;
    margin: 2px 0 22px 0;
    border: 1px solid rgba(167, 139, 250, 0.28);
    border-radius: 18px;
    background: linear-gradient(135deg, rgba(104, 80, 180, 0.30), rgba(44, 54, 100, 0.24));
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.18);
}
.wf-brand-title {
    color: #F7F4FF;
    font-size: 1.38rem;
    font-weight: 800;
    letter-spacing: 0.035em;
    line-height: 1.3;
}
.wf-brand-subtitle {
    color: #B9B5D5;
    font-size: 0.68rem;
    font-weight: 650;
    letter-spacing: 0.12em;
    margin-top: 7px;
}
.wf-brand-tag {
    display: inline-block;
    margin-top: 13px;
    padding: 5px 9px;
    border-radius: 999px;
    color: #DDD6FE;
    background: rgba(167, 139, 250, 0.16);
    border: 1px solid rgba(196, 181, 253, 0.18);
    font-size: 0.68rem;
    font-weight: 650;
}

/* Navigation heading */
.wf-nav-heading {
    color: #AFA8D4;
    font-size: 0.68rem;
    font-weight: 750;
    letter-spacing: 0.16em;
    margin: 8px 0 10px 5px;
}

/* Turn the radio options into rounded navigation tiles */
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div[role="radiogroup"] {
    gap: 7px;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div[role="radiogroup"] > label {
    display: flex;
    align-items: center;
    padding: 10px 12px;
    margin: 0;
    border: 1px solid transparent;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.025);
    transition: background 0.18s ease, border-color 0.18s ease;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div[role="radiogroup"] > label:hover {
    background: rgba(167, 139, 250, 0.13);
    border-color: rgba(167, 139, 250, 0.22);
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div[role="radiogroup"] > label:has(input:checked) {
    background: linear-gradient(100deg, rgba(124, 92, 218, 0.42), rgba(91, 76, 158, 0.25));
    border-color: rgba(196, 181, 253, 0.42);
    box-shadow: inset 3px 0 0 #A78BFA, 0 5px 14px rgba(0, 0, 0, 0.12);
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div[role="radiogroup"] label p {
    color: #D9D7EA;
    font-size: 0.91rem;
    font-weight: 560;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div[role="radiogroup"] label:has(input:checked) p {
    color: #FFFFFF;
    font-weight: 750;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div[role="radiogroup"] label input {
    accent-color: #A78BFA;
}

/* Sidebar footer */
.wf-sidebar-footer {
    margin-top: 24px;
    padding: 15px 14px;
    border-radius: 15px;
    background: rgba(255, 255, 255, 0.045);
    border: 1px solid rgba(167, 139, 250, 0.17);
}
.wf-footer-title {
    color: #F3EEFF;
    font-weight: 750;
    font-size: 0.85rem;
    letter-spacing: 0.04em;
}
.wf-footer-sub {
    color: #AAA9C5;
    font-size: 0.76rem;
    line-height: 1.55;
    margin-top: 5px;
}
.wf-footer-note {
    color: #C4B5FD;
    font-size: 0.73rem;
    font-weight: 600;
    margin-top: 9px;
}

/* Main page cards, buttons and progress */
div[data-testid="stMetric"] {
    background: linear-gradient(145deg, #252B4A, #202541);
    padding: 18px;
    border-radius: 16px;
    border: 1px solid #44466F;
}
.stButton button, .stDownloadButton button {
    background: linear-gradient(110deg, #7255C7, #8B70E0);
    color: white;
    border-radius: 11px;
    border: 1px solid rgba(196, 181, 253, 0.25);
    font-weight: 650;
    transition: transform 0.15s ease, filter 0.15s ease;
}
.stButton button:hover, .stDownloadButton button:hover {
    background: linear-gradient(110deg, #876BE0, #A78BFA);
    color: white;
    transform: translateY(-1px);
}
div[data-testid="stProgressBar"] > div {
    background-color: #A78BFA;
}
div[data-testid="stExpander"] {
    border: 1px solid rgba(167, 139, 250, 0.22);
    border-radius: 13px;
}
hr {
    border-color: rgba(167, 139, 250, 0.22);
}
</style>
""", unsafe_allow_html=True)


# ==========================================
# 4. SIDEBAR
# ==========================================

st.sidebar.markdown(
    """
    <div class="wf-brand">
        <div class="wf-brand-title">🎯 WORK FLOW</div>
        <div class="wf-brand-subtitle">YOUR ACADEMIC COMMAND CENTRE</div>
        <div class="wf-brand-tag">✦ PLAN • FOCUS • ACHIEVE</div>
    </div>
    """,
    unsafe_allow_html=True
)

st.sidebar.markdown(
    '<div class="wf-nav-heading">YOUR WORKSPACE</div>',
    unsafe_allow_html=True
)

nav_icons = {
    "Dashboard": "🏠  Dashboard",
    "Add Backlog": "➕  Add Backlog",
    "My Backlog": "📚  My Backlog",
    "Daily Schedule": "🗓️  Daily Schedule",
    "Study Streaks": "🔥  Study Streaks",
    "Focus Zone": "⏱️  Focus Zone",
    "Chapter Library": "📖  Chapter Library",
    "Analytics": "📊  Analytics",
    "Settings": "⚙️  Settings"
}

page = st.sidebar.radio(
    "NAVIGATION",
    list(nav_icons.keys()),
    format_func=lambda option: nav_icons[option],
    label_visibility="collapsed"
)

st.sidebar.markdown(
    """
    <div class="wf-sidebar-footer">
        <div class="wf-footer-title">🎓 CLASS 12 PCM</div>
        <div class="wf-footer-sub">Physics&nbsp; • &nbsp;Chemistry&nbsp; • &nbsp;Mathematics</div>
        <div class="wf-footer-note">Plan smarter. Study better. 💜</div>
    </div>
    """,
    unsafe_allow_html=True
)



# ==========================================
# 5. LOAD DATA
# ==========================================

backlog = load_backlog()
subjects = get_subjects()
daily_hours = get_daily_hours()


# ==========================================
# 6. DASHBOARD
# ==========================================

if page == "Dashboard":

    st.title("Welcome to WORK FLOW ✨")
    st.caption("Your academic journey, organised in one place.")

    total = len(backlog)

    if total:
        completed = sum(
            pd.to_numeric(backlog["Completed_Hours"], errors="coerce").fillna(0)
            >= pd.to_numeric(backlog["Total_Hours"], errors="coerce").fillna(0)
        )

        total_hours = pd.to_numeric(
            backlog["Total_Hours"], errors="coerce"
        ).fillna(0).sum()

        done_hours = pd.to_numeric(
            backlog["Completed_Hours"], errors="coerce"
        ).fillna(0).sum()

        pending_hours = max(0, total_hours - done_hours)
    else:
        completed = 0
        total_hours = 0
        done_hours = 0
        pending_hours = 0

    progress = calculate_progress(backlog)

    st.divider()

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Total Chapters", total)
    c2.metric("Completed", completed)
    c3.metric("Pending Hours", f"{pending_hours:.1f}")
    c4.metric("Overall Progress", f"{progress}%")

    st.divider()

    left, right = st.columns([1.3, 1])

    with left:
        st.subheader("📈 Overall Progress")
        st.progress(progress / 100)
        st.write(f"{progress}% of your backlog completed.")

        st.subheader("📚 Subject Progress")

        for subject in subjects:
            data = backlog[backlog["Subject"] == subject]

            total_subject = pd.to_numeric(
                data["Total_Hours"], errors="coerce"
            ).fillna(0).sum()

            done_subject = pd.to_numeric(
                data["Completed_Hours"], errors="coerce"
            ).fillna(0).sum()

            subject_progress = (
                done_subject / total_subject
                if total_subject > 0 else 0
            )

            st.write(f"**{subject}**")
            st.progress(float(subject_progress))

    with right:
        st.subheader("🎯 Study Goals")
        st.metric("Daily Study Target", f"{daily_hours} hours")
        st.metric("Today's Date", date.today().strftime("%d %b %Y"))

        st.info(
            "Small consistent efforts create big results. "
            "Complete one chapter at a time!"
        )

    st.divider()
    st.subheader("📌 Recent Backlog")

    if backlog.empty:
        st.info("Your dashboard is waiting for your first chapter!")
    else:
        st.dataframe(
            backlog.tail(5),
            use_container_width=True,
            hide_index=True
        )


# ==========================================
# 7. ADD BACKLOG
# ==========================================

elif page == "Add Backlog":

    st.title("➕ Add Your Backlog")
    st.caption("Select chapters you want to complete.")

    subject = st.selectbox(
        "Choose Subject",
        subjects
    )

    chapter = st.selectbox(
        "Choose Chapter",
        get_chapters(subject)
    )

    difficulty = st.select_slider(
        "Chapter Difficulty",
        options=["Easy", "Medium", "Hard"],
        value="Medium"
    )

    hours = st.number_input(
        "Estimated Study Hours",
        min_value=0.5,
        max_value=100.0,
        value=3.0,
        step=0.5
    )

    deadline = st.date_input(
        "Completion Deadline",
        value=date.today()
    )

    if st.button("➕ Add Chapter", type="primary", use_container_width=True):

        exists = (
            (backlog["Subject"] == subject) &
            (backlog["Chapter"] == chapter)
        ).any()

        if exists:
            st.warning("This chapter is already in your backlog.")

        else:
            new_row = pd.DataFrame([{
                "Subject": subject,
                "Chapter": chapter,
                "Difficulty": difficulty,
                "Total_Hours": hours,
                "Completed_Hours": 0.0,
                "Deadline": str(deadline)
            }])

            backlog = pd.concat(
                [backlog, new_row],
                ignore_index=True
            )

            save_backlog(backlog)

            st.success("Chapter added successfully! 🎉")
            st.rerun()


# ==========================================
# 8. MY BACKLOG
# ==========================================

elif page == "My Backlog":

    st.title("📚 My Backlog")
    st.caption("Manage your pending chapters.")

    backlog = load_backlog()

    if backlog.empty:
        st.info("No chapters added yet.")
    else:

        selected_subject = st.selectbox(
            "Filter Subject",
            ["All Subjects"] + subjects
        )

        filtered = backlog.copy()

        if selected_subject != "All Subjects":
            filtered = filtered[
                filtered["Subject"] == selected_subject
            ]

        for index, row in filtered.iterrows():

            total = float(row["Total_Hours"])
            done = float(row["Completed_Hours"])
            done = min(total, max(0, done))
            remaining = max(0, total - done)

            with st.expander(
                f"{row['Subject']} | {row['Chapter']}"
            ):

                st.write(f"Difficulty: **{row['Difficulty']}**")
                st.write(f"Remaining: **{remaining:.1f} hours**")

                st.progress(
                    done / total if total > 0 else 0
                )

                updated_hours = st.number_input(
                    "Completed study hours",
                    min_value=float(0.0),
                    max_value=float(total),
                    value=float(done),
                    step=float(0.5),
                    key=f"progress_{index}"
                )

                if st.button(
                    "Save Progress",
                    key=f"save_{index}"
                ):

                    current = load_backlog()
                    current.at[index, "Completed_Hours"] = updated_hours

                    save_backlog(current)

                    st.success("Progress updated!")
                    st.rerun()


# ==========================================
# 9. DAILY SCHEDULE
# ==========================================

elif page == "Daily Schedule":

    st.title("🗓️ Your Daily Study Schedule")
    st.caption("A day-by-day plan generated from your pending chapters, deadlines and daily study target.")

    backlog = load_backlog()

    if backlog.empty:
        st.info("Add chapters in Add Backlog first. Your daily schedule will be created automatically.")
    else:
        schedule, unscheduled = generate_daily_schedule(backlog, daily_hours)

        if schedule.empty:
            st.success("🎉 Your backlog is complete. There are no pending study hours!")
        else:
            st.metric("Daily Study Capacity", f"{daily_hours} hours/day")
            st.write("Your plan starts today and prioritises the nearest deadlines. Harder chapters are prioritised when deadlines are the same.")

            today = date.today()
            today_plan = schedule[schedule["Date"] == today]
            st.subheader("📍 Today's Schedule")

            if today_plan.empty:
                st.success("No study tasks scheduled for today. Enjoy your free time or revise!")
            else:
                st.dataframe(
                    today_plan[["Subject", "Chapter", "Hours", "Difficulty"]],
                    use_container_width=True,
                    hide_index=True
                )
                st.metric("Today's Planned Study", f"{today_plan['Hours'].sum():.1f} hours")

            st.divider()
            st.subheader("📆 View another day")
            available_dates = sorted(schedule["Date"].unique())
            chosen_day = st.date_input("Choose a date", value=today, min_value=today)
            day_plan = schedule[schedule["Date"] == chosen_day]

            if day_plan.empty:
                st.info("No tasks are scheduled for this date.")
            else:
                st.dataframe(
                    day_plan[["Subject", "Chapter", "Hours", "Difficulty"]],
                    use_container_width=True,
                    hide_index=True
                )
                st.write(f"**Total planned:** {day_plan['Hours'].sum():.1f} hours")

            st.divider()
            st.subheader("🗂️ Complete upcoming plan")
            upcoming = schedule[schedule["Date"] <= today + timedelta(days=6)].copy()
            if not upcoming.empty:
                upcoming["Date"] = upcoming["Date"].apply(lambda d: d.strftime("%a, %d %b"))
                st.dataframe(upcoming, use_container_width=True, hide_index=True)

            if not backlog.empty:
                st.caption("When you finish a session, update its completed hours in My Backlog. The schedule recalculates automatically using the remaining hours.")

        if unscheduled:
            st.warning("Some work could not be placed into the schedule. Check your daily study hours and backlog entries.")
            st.dataframe(pd.DataFrame(unscheduled), use_container_width=True, hide_index=True)

        if not schedule.empty:
            deadline_lookup = backlog[["Subject", "Chapter", "Deadline"]].copy()
            deadline_lookup["Deadline"] = pd.to_datetime(deadline_lookup["Deadline"], errors="coerce").dt.date
            with_deadlines = schedule.merge(deadline_lookup, on=["Subject", "Chapter"], how="left")
            late_work = with_deadlines[
                with_deadlines["Deadline"].notna()
                & (with_deadlines["Date"] > with_deadlines["Deadline"])
            ]
            if not late_work.empty:
                st.warning("Your current daily study limit is not enough to finish every chapter by its deadline. The schedule still places the remaining work on the next available days.")

        overdue_rows = backlog[
            (pd.to_numeric(backlog["Completed_Hours"], errors="coerce").fillna(0)
             < pd.to_numeric(backlog["Total_Hours"], errors="coerce").fillna(0))
            & (pd.to_datetime(backlog["Deadline"], errors="coerce").dt.date < date.today())
        ]
        if not overdue_rows.empty:
            st.warning(f"You have {len(overdue_rows)} pending chapter(s) with a deadline that has already passed. They are placed into the plan starting today.")


# ==========================================
# 10. STUDY STREAKS
# ==========================================

elif page == "Study Streaks":

    st.title("🔥 Study Streaks")
    st.caption("Build consistency by recording the hours you actually study each day.")

    logs = load_study_logs()
    streak_goal = get_streak_goal()
    today = date.today()

    current_streak, best_streak, total_goal_days = get_streak_stats(
        logs, streak_goal
    )

    today_total = 0.0
    if not logs.empty:
        today_total = float(
            logs.loc[logs["Date"] == today, "Study_Hours"].sum()
        )

    m1, m2, m3 = st.columns(3)
    m1.metric("🔥 Current Streak", f"{current_streak} days")
    m2.metric("🏆 Longest Streak", f"{best_streak} days")
    m3.metric("✅ Goal Days", total_goal_days)

    st.divider()
    st.subheader("📝 Log today's study")
    st.write(
        f"Your daily streak goal is **{streak_goal:.1f} focused hours**. "
        "Enter the total time you actually studied today."
    )

    logged_hours = st.number_input(
        "Actual study hours completed today",
        min_value=0.0,
        max_value=24.0,
        value=float(min(today_total, 24.0)),
        step=0.5,
        key="today_study_log"
    )

    if st.button("Save Today's Study Log", type="primary"):
        updated_logs = load_study_logs()
        updated_logs = updated_logs[updated_logs["Date"] != today]
        new_log = pd.DataFrame([{
            "Date": today.isoformat(),
            "Study_Hours": float(logged_hours)
        }])
        updated_logs = pd.concat([updated_logs, new_log], ignore_index=True)
        save_study_log(updated_logs)
        st.success("Today's study hours have been saved!")
        st.rerun()

    if today_total >= streak_goal:
        st.success("Amazing! Today's streak goal is complete. Keep it going! 🎉")
    else:
        left_to_goal = max(0.0, streak_goal - today_total)
        st.info(f"You need {left_to_goal:.1f} more focused hour(s) to reach today's streak goal.")

    st.divider()
    st.subheader("📅 Your last 30 days")

    last_30 = [today - timedelta(days=offset) for offset in range(29, -1, -1)]
    history = pd.DataFrame({"Date": last_30})
    if not logs.empty:
        daily_logs = logs.groupby("Date", as_index=False)["Study_Hours"].sum()
        history = history.merge(daily_logs, on="Date", how="left")
    else:
        history["Study_Hours"] = 0.0
    history["Study_Hours"] = history["Study_Hours"].fillna(0.0)
    history["Goal Achieved"] = history["Study_Hours"] >= streak_goal
    history["Day"] = history["Date"].apply(lambda d: d.strftime("%a, %d %b"))

    chart_data = history.set_index("Day")[["Study_Hours"]]
    st.bar_chart(chart_data, use_container_width=True)

    display_history = history[["Day", "Study_Hours", "Goal Achieved"]].copy()
    display_history["Study_Hours"] = display_history["Study_Hours"].map(lambda h: f"{h:.1f}")
    st.dataframe(
        display_history.sort_index(ascending=False),
        use_container_width=True,
        hide_index=True
    )

    st.caption("A day counts toward your streak when its logged study hours meet or exceed your streak goal. You can update today's log at any time.")


# ==========================================
# 11. CHAPTER LIBRARY
# ==========================================

elif page == "Focus Zone":

    st.title("⏱️ Focus Zone")
    st.caption("Focus deeply, take mindful breaks, and record your completed study time.")

    # Timer state is kept in Streamlit's session so it survives normal reruns.
    defaults = {
        "focus_mode": "Pomodoro",
        "focus_active": False,
        "focus_end_time": None,
        "focus_duration_seconds": 25 * 60,
        "focus_pending_log_hours": 0.0,
        "stopwatch_running": False,
        "stopwatch_started_at": None,
        "stopwatch_elapsed": 0.0,
        "stopwatch_pending_log_hours": 0.0,
    }
    for state_key, default_value in defaults.items():
        if state_key not in st.session_state:
            st.session_state[state_key] = default_value

    focus_tab, stopwatch_tab, break_tab = st.tabs(["🍅 Pomodoro Focus", "⏱️ Stopwatch", "☕ Break Timer"])

    def format_clock(seconds):
        seconds = max(0, int(seconds))
        minutes, secs = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"

    with focus_tab:
        st.subheader("Choose your focus session")
        preset = st.radio(
            "Session length", ["25 min focus / 5 min break", "50 min focus / 10 min break", "Custom"],
            horizontal=True, key="focus_preset"
        )
        if preset == "25 min focus / 5 min break":
            selected_minutes = 25
        elif preset == "50 min focus / 10 min break":
            selected_minutes = 50
        else:
            selected_minutes = st.number_input(
                "Custom focus duration (minutes)", min_value=1, max_value=180,
                value=30, step=5, key="custom_focus_minutes"
            )

        if st.session_state.focus_active:
            st.info("A focus timer is already running. Let it finish or stop it before starting another.")
        elif st.session_state.focus_pending_log_hours > 0:
            st.info("Save your completed focus session below before starting another one.")
        else:
            if st.button("▶ Start Focus Session", type="primary", use_container_width=True, key="start_focus"):
                st.session_state.focus_duration_seconds = int(selected_minutes) * 60
                st.session_state.focus_end_time = time.time() + st.session_state.focus_duration_seconds
                st.session_state.focus_active = True
                st.rerun()

        @st.fragment(run_every="1s")
        def render_focus_countdown():
            if st.session_state.focus_active and st.session_state.focus_end_time is not None:
                remaining_seconds = max(0, st.session_state.focus_end_time - time.time())
                st.markdown(
                    f"<div style='text-align:center;padding:24px;border-radius:18px;"
                    f"background:linear-gradient(135deg,#252B4A,#302653);border:1px solid #66549D;'>"
                    f"<div style='color:#C4B5FD;font-size:0.9rem;font-weight:650;'>FOCUS COUNTDOWN</div>"
                    f"<div style='color:#FFFFFF;font-size:3.2rem;font-weight:800;letter-spacing:0.06em;'>{format_clock(remaining_seconds)}</div>"
                    f"<div style='color:#C9C4E3;'>Stay present. One task at a time.</div></div>",
                    unsafe_allow_html=True
                )
                if remaining_seconds <= 0:
                    st.session_state.focus_active = False
                    st.session_state.focus_pending_log_hours = st.session_state.focus_duration_seconds / 3600
                    st.session_state.focus_end_time = None
                    st.success("Focus session complete! Take a short break. 🎉")
                else:
                    st.caption("The timer updates every second while this page is open.")
            elif st.session_state.focus_pending_log_hours > 0:
                st.success("Your focus session is complete and ready to be added to your study log.")
            else:
                st.caption("Your focus timer will appear here after you start a session.")

        render_focus_countdown()

        if st.session_state.focus_active:
            if st.button("■ Stop Focus Session", key="stop_focus"):
                elapsed = max(0, st.session_state.focus_duration_seconds - max(0, st.session_state.focus_end_time - time.time()))
                st.session_state.focus_active = False
                st.session_state.focus_end_time = None
                if elapsed >= 60:
                    st.session_state.focus_pending_log_hours = elapsed / 3600
                st.rerun()

        if st.session_state.focus_pending_log_hours > 0:
            pending = st.session_state.focus_pending_log_hours
            st.write(f"Time completed: **{pending * 60:.0f} minutes**")
            if st.button("Save Focus Time to Study Streaks", type="primary", key="save_focus_log"):
                add_hours_to_today(pending)
                st.session_state.focus_pending_log_hours = 0.0
                st.success("Focus time added to today's Study Streaks log!")
                st.rerun()

    with stopwatch_tab:
        st.subheader("Open Stopwatch")
        @st.fragment(run_every="1s")
        def render_stopwatch():
            elapsed = st.session_state.stopwatch_elapsed
            if st.session_state.stopwatch_running and st.session_state.stopwatch_started_at is not None:
                elapsed += time.time() - st.session_state.stopwatch_started_at
            st.markdown(
                f"<div style='text-align:center;padding:24px;border-radius:18px;"
                f"background:linear-gradient(135deg,#252B4A,#302653);border:1px solid #66549D;'>"
                f"<div style='color:#C4B5FD;font-size:0.9rem;font-weight:650;'>ELAPSED TIME</div>"
                f"<div style='color:#FFFFFF;font-size:3rem;font-weight:800;letter-spacing:0.06em;'>{format_clock(elapsed)}</div></div>",
                unsafe_allow_html=True
            )
            if st.session_state.stopwatch_running:
                st.caption("Stopwatch is running.")
        render_stopwatch()

        sw1, sw2, sw3 = st.columns(3)
        with sw1:
            if not st.session_state.stopwatch_running and st.button("▶ Start", key="sw_start", use_container_width=True):
                st.session_state.stopwatch_started_at = time.time()
                st.session_state.stopwatch_running = True
                st.rerun()
        with sw2:
            if st.session_state.stopwatch_running and st.button("Ⅱ Stop", key="sw_stop", use_container_width=True):
                st.session_state.stopwatch_elapsed += time.time() - st.session_state.stopwatch_started_at
                st.session_state.stopwatch_started_at = None
                st.session_state.stopwatch_running = False
                st.rerun()
        with sw3:
            if not st.session_state.stopwatch_running and st.button("↻ Reset", key="sw_reset", use_container_width=True):
                st.session_state.stopwatch_elapsed = 0.0
                st.session_state.stopwatch_pending_log_hours = 0.0
                st.rerun()

        if not st.session_state.stopwatch_running and st.session_state.stopwatch_elapsed >= 60:
            st.write(f"Recorded time: **{st.session_state.stopwatch_elapsed / 60:.1f} minutes**")
            if st.button("Save Stopwatch Time to Study Streaks", type="primary", key="save_stopwatch_log"):
                add_hours_to_today(st.session_state.stopwatch_elapsed / 3600)
                st.session_state.stopwatch_elapsed = 0.0
                st.success("Stopwatch time added to today's study log!")
                st.rerun()

    with break_tab:
        st.subheader("Take a refreshing break")
        break_minutes = st.radio("Break duration", [5, 10, 15], horizontal=True, index=0, key="break_minutes")
        if "break_end_time" not in st.session_state:
            st.session_state.break_end_time = None
        if st.session_state.break_end_time is None:
            if st.button("☕ Start Break", use_container_width=True, key="start_break"):
                st.session_state.break_end_time = time.time() + int(break_minutes) * 60
                st.rerun()
        @st.fragment(run_every="1s")
        def render_break_timer():
            end_time = st.session_state.break_end_time
            if end_time is not None:
                remaining = max(0, end_time - time.time())
                st.markdown(
                    f"<div style='text-align:center;padding:24px;border-radius:18px;"
                    f"background:linear-gradient(135deg,#252B4A,#24445A);border:1px solid #4B7892;'>"
                    f"<div style='color:#A5D8F3;font-size:0.9rem;font-weight:650;'>BREAK TIMER</div>"
                    f"<div style='color:#FFFFFF;font-size:3rem;font-weight:800;'>{format_clock(remaining)}</div>"
                    f"<div style='color:#C9DCE8;'>Stretch, hydrate, and rest your eyes.</div></div>",
                    unsafe_allow_html=True
                )
                if remaining <= 0:
                    st.session_state.break_end_time = None
                    st.success("Break is over. Ready when you are! 🌟")
            else:
                st.caption("Choose a break length and start your timer.")
        render_break_timer()
        if st.session_state.break_end_time is not None:
            if st.button("End Break", key="end_break"):
                st.session_state.break_end_time = None
                st.rerun()

    st.divider()
    st.caption("Only completed focus or stopwatch time is added to Study Streaks, and you choose when to save it. Break time is never counted as study time.")


elif page == "Chapter Library":

    st.title("📖 Chapter Library")
    st.caption("Your complete PCM chapter collection.")

    for subject in subjects:

        chapters = get_chapters(subject)

        with st.expander(
            f"{subject} — {len(chapters)} Chapters"
        ):

            for number, chapter in enumerate(chapters, 1):
                st.write(f"{number}. {chapter}")

    st.divider()
    st.subheader("➕ Add Your Own Chapter")

    custom_subject = st.selectbox(
        "Select Subject",
        subjects,
        key="custom_subject"
    )

    custom_name = st.text_input(
        "Enter New Chapter Name"
    )

    if st.button("Save Custom Chapter"):

        success, message = add_custom_chapter(
            custom_subject,
            custom_name
        )

        if success:
            st.success(message)
            st.rerun()
        else:
            st.warning(message)


# ==========================================
# 11. ANALYTICS
# ==========================================

elif page == "Analytics":

    st.title("📊 Academic Analytics")
    st.caption("Understand your study performance.")

    backlog = load_backlog()

    if backlog.empty:
        st.info("Add chapters to see your analytics.")
    else:

        subject_data = backlog.groupby("Subject").agg(
            Total_Hours=("Total_Hours", "sum"),
            Completed_Hours=("Completed_Hours", "sum")
        ).reset_index()

        subject_data["Pending_Hours"] = (
            subject_data["Total_Hours"]
            - subject_data["Completed_Hours"]
        ).clip(lower=0)

        st.subheader("Completed vs Pending Hours")

        fig, ax = plt.subplots(figsize=(9, 4))

        x = range(len(subject_data))
        width = 0.35

        ax.bar(
            [i - width / 2 for i in x],
            subject_data["Completed_Hours"],
            width,
            label="Completed"
        )

        ax.bar(
            [i + width / 2 for i in x],
            subject_data["Pending_Hours"],
            width,
            label="Pending"
        )

        ax.set_xticks(list(x))
        ax.set_xticklabels(subject_data["Subject"])
        ax.set_ylabel("Study Hours")
        ax.legend()

        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

        st.subheader("Subject Summary")

        st.dataframe(
            subject_data,
            use_container_width=True,
            hide_index=True
        )

        st.metric(
            "Overall Completion",
            f"{calculate_progress(backlog)}%"
        )


# ==========================================
# 12. SETTINGS
# ==========================================

elif page == "Settings":

    st.title("⚙️ Settings")
    st.caption("Manage your study preferences.")

    hours = st.slider(
        "Daily Study Hours",
        min_value=1,
        max_value=12,
        value=daily_hours
    )

    streak_goal = st.slider(
        "Daily Streak Goal (focused hours)",
        min_value=0.5,
        max_value=8.0,
        value=float(get_streak_goal()),
        step=0.5
    )
    st.caption("A day counts toward your streak when your logged study hours reach this goal.")

    if st.button("Save Settings", type="primary"):
        save_daily_hours(hours)
        save_streak_goal(streak_goal)
        st.success("Settings saved successfully!")
        st.rerun()

    st.divider()

    st.subheader("Data Storage")

    st.write("Your data is stored in CSV files.")

    if BACKLOG_FILE.exists():
        st.download_button(
            "Download Backlog CSV",
            data=BACKLOG_FILE.read_bytes(),
            file_name="work_flow_backlog.csv",
            mime="text/csv"
        )


# ==========================================
# 14. FOOTER
# ==========================================

st.divider()

st.caption(
    "🎯 WORK FLOW | CLASS 12 PCM | "
    "Your journey, your progress. 💜"
)
