
import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from pathlib import Path
from datetime import date, datetime, timedelta
import uuid

# =========================================================
# 1. PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="WORK FLOW | Student Dashboard",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded"
)

# =========================================================
# 2. FILES AND DATA STORAGE
# =========================================================

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"

DATA_DIR.mkdir(exist_ok=True)

BACKLOG_FILE = DATA_DIR / "backlog.csv"
PLAN_FILE = DATA_DIR / "plan.csv"
SETTINGS_FILE = DATA_DIR / "settings.csv"

BACKLOG_COLUMNS = [
    "id", "subject", "chapter", "total_hours",
    "difficulty", "completed_hours", "created_at"
]

PLAN_COLUMNS = [
    "id", "task_id", "date", "planned_hours", "completed"
]

SETTINGS_COLUMNS = ["daily_hours", "deadline"]

def load_data(file, columns):
    if file.exists():
        try:
            df = pd.read_csv(file)
            for column in columns:
                if column not in df.columns:
                    df[column] = None
            return df[columns]
        except (pd.errors.EmptyDataError, pd.errors.ParserError):
            pass

    return pd.DataFrame(columns=columns)


def save_data(df, file):
    df.to_csv(file, index=False)


def get_backlog():
    return load_data(BACKLOG_FILE, BACKLOG_COLUMNS)


def get_plan():
    return load_data(PLAN_FILE, PLAN_COLUMNS)


def get_settings():
    settings = load_data(SETTINGS_FILE, SETTINGS_COLUMNS)

    if settings.empty:
        return {"daily_hours": 6.0, "deadline": str(date.today() + timedelta(days=30))}

    return {
        "daily_hours": float(settings.iloc[0]["daily_hours"]),
        "deadline": str(settings.iloc[0]["deadline"])
    }


def save_settings(daily_hours, deadline):
    settings = pd.DataFrame([{
        "daily_hours": daily_hours,
        "deadline": str(deadline)
    }])
    save_data(settings, SETTINGS_FILE)


# =========================================================
# 3. CLASS 12 SUBJECT AND CHAPTER LIBRARY
# =========================================================

CHAPTERS = {
    "Physics": [
        "Electric Charges and Fields",
        "Electrostatic Potential and Capacitance",
        "Current Electricity",
        "Moving Charges and Magnetism",
        "Magnetism and Matter",
        "Electromagnetic Induction",
        "Alternating Current",
        "Electromagnetic Waves",
        "Ray Optics and Optical Instruments",
        "Wave Optics",
        "Dual Nature of Radiation and Matter",
        "Atoms",
        "Nuclei",
        "Semiconductor Electronics"
    ],

    "Chemistry": [
        "Solutions",
        "Electrochemistry",
        "Chemical Kinetics",
        "The d- and f-Block Elements",
        "Coordination Compounds",
        "Haloalkanes and Haloarenes",
        "Alcohols, Phenols and Ethers",
        "Aldehydes, Ketones and Carboxylic Acids",
        "Amines",
        "Biomolecules"
    ],

    "Mathematics": [
        "Relations and Functions",
        "Inverse Trigonometric Functions",
        "Matrices",
        "Determinants",
        "Continuity and Differentiability",
        "Applications of Derivatives",
        "Integrals",
        "Applications of Integrals",
        "Differential Equations",
        "Vector Algebra",
        "Three Dimensional Geometry",
        "Linear Programming",
        "Probability"
    ]
}

# Starter chapter library; verify it against your board's current syllabus.

SUBJECTS = list(CHAPTERS.keys())

# =========================================================
# 4. HELPER FUNCTIONS
# =========================================================

def remaining_hours(row):
    return max(
        0.0,
        float(row["total_hours"]) - float(row["completed_hours"])
    )


def get_progress(backlog):
    if backlog.empty:
        return 0

    total = pd.to_numeric(
        backlog["total_hours"], errors="coerce"
    ).fillna(0).sum()

    completed = pd.to_numeric(
        backlog["completed_hours"], errors="coerce"
    ).fillna(0).sum()

    if total <= 0:
        return 0

    return min(100, round(completed / total * 100))


def generate_study_plan(daily_hours, deadline):
    backlog = get_backlog()
    plan = get_plan()

    if backlog.empty:
        return False, "Add some backlog chapters first."

    pending = backlog.copy()

    pending["remaining"] = (
        pd.to_numeric(pending["total_hours"], errors="coerce").fillna(0)
        - pd.to_numeric(pending["completed_hours"], errors="coerce").fillna(0)
    ).clip(lower=0)

    pending = pending[pending["remaining"] > 0].copy()

    if pending.empty:
        return False, "All chapters are already completed!"

    # Preserve completed study sessions.
    if not plan.empty:
        completed_mask = (
            plan["completed"].astype(str).str.lower() == "true"
        )
        completed_plan = plan[completed_mask].copy()
    else:
        completed_plan = pd.DataFrame(columns=PLAN_COLUMNS)

    # Prioritise harder chapters first.
    difficulty_order = {
        "Hard": 0,
        "Medium": 1,
        "Easy": 2
    }

    pending["priority"] = pending["difficulty"].map(
        difficulty_order
    ).fillna(1)

    pending = pending.sort_values(
        by="priority",
        ascending=True
    )

    new_sessions = []

    current_day = date.today()
    remaining_capacity = float(daily_hours)

    # Account for completed sessions already done today.
    if not completed_plan.empty:
        today_done = completed_plan[
            completed_plan["date"].astype(str) == str(current_day)
        ]

        used_hours = pd.to_numeric(
            today_done["planned_hours"], errors="coerce"
        ).fillna(0).sum()

        remaining_capacity -= used_hours

        if remaining_capacity <= 0:
            current_day += timedelta(days=1)
            remaining_capacity = float(daily_hours)

    for _, task in pending.iterrows():

        hours_left = float(task["remaining"])

        while hours_left > 0:

            if remaining_capacity <= 0:
                current_day += timedelta(days=1)
                remaining_capacity = float(daily_hours)

            session_hours = min(
                hours_left,
                remaining_capacity
            )

            new_sessions.append({
                "id": str(uuid.uuid4()),
                "task_id": str(task["id"]),
                "date": str(current_day),
                "planned_hours": round(session_hours, 2),
                "completed": False
            })

            hours_left = round(hours_left - session_hours, 2)
            remaining_capacity = round(
                remaining_capacity - session_hours, 2
            )

    new_plan = pd.DataFrame(
        new_sessions,
        columns=PLAN_COLUMNS
    )

    final_plan = pd.concat(
        [completed_plan, new_plan],
        ignore_index=True
    )

    save_data(final_plan, PLAN_FILE)

    last_day = current_day

    if last_day > deadline:
        return True, (
            f"Plan created, but it extends beyond your deadline "
            f"to {last_day.strftime('%d %b %Y')}. "
            "Consider increasing daily study hours."
        )

    return True, "Your personalised study plan has been generated!"


# =========================================================
# 5. LOAD CURRENT DATA
# =========================================================

backlog = get_backlog()
plan = get_plan()
settings = get_settings()

# =========================================================
# 6. SIDEBAR
# =========================================================

st.sidebar.title("🎯 WORK FLOW")
st.sidebar.caption("YOUR PERSONAL ACADEMIC COMPANION")

st.sidebar.divider()

page = st.sidebar.radio(
    "MAIN MENU",
    [
        "Dashboard",
        "Create Workflow",
        "My Backlog",
        "Daily Planner",
        "Analytics",
        "Settings"
    ]
)

st.sidebar.divider()

st.sidebar.markdown("### CLASS 12")
st.sidebar.markdown("**PHYSICS • CHEMISTRY • MATHEMATICS**")

st.sidebar.divider()

st.sidebar.caption("Plan smarter. Study better.")
st.sidebar.caption("One chapter at a time. 💜")

# =========================================================
# 7. DASHBOARD
# =========================================================

if page == "Dashboard":

    st.title("Welcome to WORK FLOW ✨")
    st.caption(
        "Your academic journey, organised in one place."
    )

    st.divider()

    total_chapters = len(backlog)

    if not backlog.empty:
        completed_chapters = sum(
            remaining_hours(row) <= 0
            for _, row in backlog.iterrows()
        )

        total_hours = pd.to_numeric(
            backlog["total_hours"], errors="coerce"
        ).fillna(0).sum()

        completed_hours = pd.to_numeric(
            backlog["completed_hours"], errors="coerce"
        ).fillna(0).sum()

        pending_hours = max(0, total_hours - completed_hours)
    else:
        completed_chapters = 0
        total_hours = 0
        completed_hours = 0
        pending_hours = 0

    progress = get_progress(backlog)

    # Overview cards
    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Total Chapters", total_chapters)
    c2.metric("Completed Chapters", completed_chapters)
    c3.metric("Pending Hours", f"{pending_hours:.1f} hrs")
    c4.metric("Overall Progress", f"{progress}%")

    st.divider()

    left, right = st.columns([1.3, 1])

    with left:
        st.subheader("📈 Overall Progress")
        st.progress(progress / 100)
        st.write(f"**{progress}%** of your backlog completed.")

        st.subheader("📚 Subject Progress")

        for subject in SUBJECTS:
            subject_data = backlog[
                backlog["subject"] == subject
            ]

            if subject_data.empty:
                subject_progress = 0
            else:
                subject_total = pd.to_numeric(
                    subject_data["total_hours"], errors="coerce"
                ).fillna(0).sum()

                subject_done = pd.to_numeric(
                    subject_data["completed_hours"], errors="coerce"
                ).fillna(0).sum()

                subject_progress = (
                    subject_done / subject_total
                    if subject_total > 0 else 0
                )

            st.write(f"**{subject}**")
            st.progress(float(subject_progress))

    with right:
        st.subheader("🎯 Your Study Goals")

        st.metric(
            "Daily Study Target",
            f"{settings['daily_hours']} hours"
        )

        st.metric(
            "Backlog Deadline",
            settings["deadline"]
        )

        st.info(
            "Consistency matters more than studying "
            "for extremely long hours once in a while."
        )

    st.divider()

    st.subheader("📅 Today's Schedule")

    today_plan = plan[
        plan["date"].astype(str) == str(date.today())
    ] if not plan.empty else pd.DataFrame()

    if today_plan.empty:
        st.info(
            "No study sessions scheduled for today. "
            "Create a workflow to get started."
        )
    else:
        for _, session in today_plan.iterrows():
            task = backlog[
                backlog["id"].astype(str) == str(session["task_id"])
            ]

            if not task.empty:
                chapter = task.iloc[0]["chapter"]
                subject = task.iloc[0]["subject"]

                status = (
                    "Completed"
                    if str(session["completed"]).lower() == "true"
                    else "Pending"
                )

                st.write(
                    f"**{subject} — {chapter}** | "
                    f"{session['planned_hours']} hours | {status}"
                )

# =========================================================
# 8. CREATE WORKFLOW
# =========================================================

elif page == "Create Workflow":

    st.title("📝 Create Your Workflow")
    st.caption("Build your personalised backlog-clearing plan.")

    st.subheader("Step 1 — Select Subjects")

    selected_subjects = st.multiselect(
        "Choose your subjects",
        SUBJECTS,
        default=SUBJECTS
    )

    available_chapters = []

    for subject in selected_subjects:
        for chapter in CHAPTERS[subject]:
            available_chapters.append(
                f"{subject} | {chapter}"
            )

    st.subheader("Step 2 — Select Pending Chapters")

    selected_chapters = st.multiselect(
        "Select the chapters you need to complete",
        available_chapters
    )

    st.subheader("Step 3 — Estimate Study Time")

    difficulty = st.select_slider(
        "Overall chapter difficulty",
        options=["Easy", "Medium", "Hard"],
        value="Medium"
    )

    hours_per_chapter = st.number_input(
        "Estimated hours per selected chapter",
        min_value=0.5,
        max_value=30.0,
        value=3.0,
        step=0.5
    )

    st.divider()

    st.subheader("Step 4 — Your Availability")

    daily_hours = st.slider(
        "How many hours can you study every day?",
        min_value=1,
        max_value=12,
        value=int(settings["daily_hours"])
    )

    deadline = st.date_input(
        "Backlog completion deadline",
        value=date.fromisoformat(settings["deadline"]),
        min_value=date.today()
    )

    if st.button(
        "➕ Add Selected Chapters",
        type="primary",
        use_container_width=True
    ):

        if not selected_chapters:
            st.warning("Please select at least one chapter.")

        else:
            current_backlog = get_backlog()
            new_rows = []

            existing = set(
                zip(
                    current_backlog["subject"].astype(str),
                    current_backlog["chapter"].astype(str)
                )
            ) if not current_backlog.empty else set()

            for item in selected_chapters:
                subject, chapter = item.split(" | ", 1)

                if (subject, chapter) in existing:
                    continue

                new_rows.append({
                    "id": str(uuid.uuid4()),
                    "subject": subject,
                    "chapter": chapter,
                    "total_hours": hours_per_chapter,
                    "difficulty": difficulty,
                    "completed_hours": 0.0,
                    "created_at": str(date.today())
                })

            if new_rows:
                updated = pd.concat(
                    [
                        current_backlog,
                        pd.DataFrame(new_rows)
                    ],
                    ignore_index=True
                )

                save_data(updated, BACKLOG_FILE)

                save_settings(daily_hours, deadline)

                st.success(
                    f"{len(new_rows)} chapters added to your backlog!"
                )

                st.rerun()

            else:
                st.info(
                    "Those chapters are already in your backlog."
                )

    st.divider()

    st.subheader("Step 5 — Generate Your Timetable")

    if st.button(
        "🚀 Generate My Study Plan",
        type="primary",
        use_container_width=True
    ):

        save_settings(daily_hours, deadline)

        success, message = generate_study_plan(
            daily_hours,
            deadline
        )

        if success:
            st.success(message)
        else:
            st.warning(message)

# =========================================================
# 9. MY BACKLOG
# =========================================================

elif page == "My Backlog":

    st.title("📚 My Backlog")
    st.caption("Manage your pending Class 12 chapters.")

    backlog = get_backlog()

    if backlog.empty:
        st.info(
            "Your backlog is empty. Visit Create Workflow "
            "to add chapters."
        )

    else:

        subject_filter = st.selectbox(
            "Filter by subject",
            ["All Subjects"] + SUBJECTS
        )

        filtered = backlog.copy()

        if subject_filter != "All Subjects":
            filtered = filtered[
                filtered["subject"] == subject_filter
            ]

        for _, row in filtered.iterrows():

            total = float(row["total_hours"])
            done = float(row["completed_hours"])
            remaining = max(0, total - done)

            with st.expander(
                f"{row['subject']} | {row['chapter']}"
            ):

                st.write(
                    f"Difficulty: **{row['difficulty']}**"
                )

                st.write(
                    f"Completed: {done:.1f} / {total:.1f} hours"
                )

                st.progress(
                    min(1.0, done / total) if total else 0
                )

                st.write(
                    f"Remaining: **{remaining:.1f} hours**"
                )

                new_done = st.number_input(
                    "Update completed hours",
                    min_value=0.0,
                    max_value=total,
                    value=min(done, total),
                    step=0.5,
                    key=f"hours_{row['id']}"
                )

                if st.button(
                    "Save Progress",
                    key=f"save_{row['id']}"
                ):

                    current = get_backlog()

                    current.loc[
                        current["id"].astype(str) == str(row["id"]),
                        "completed_hours"
                    ] = new_done

                    save_data(current, BACKLOG_FILE)

                    st.success("Progress saved!")
                    st.rerun()

# =========================================================
# 10. DAILY PLANNER AND TRACKER
# =========================================================

elif page == "Daily Planner":

    st.title("📅 Daily Planner")
    st.caption("Track your daily study sessions.")

    plan = get_plan()
    backlog = get_backlog()

    selected_date = st.date_input(
        "Choose a date",
        value=date.today()
    )

    daily_plan = plan[
        plan["date"].astype(str) == str(selected_date)
    ] if not plan.empty else pd.DataFrame()

    if daily_plan.empty:

        st.info("No sessions found for this date.")

    else:

        st.subheader(
            f"Study Sessions — {selected_date.strftime('%d %B %Y')}"
        )

        total_scheduled = pd.to_numeric(
            daily_plan["planned_hours"], errors="coerce"
        ).fillna(0).sum()

        st.metric(
            "Scheduled Study Time",
            f"{total_scheduled:.1f} hours"
        )

        with st.form("daily_tracker_form"):

            updates = {}

            for _, session in daily_plan.iterrows():

                task = backlog[
                    backlog["id"].astype(str)
                    == str(session["task_id"])
                ]

                if task.empty:
                    continue

                chapter = task.iloc[0]["chapter"]
                subject = task.iloc[0]["subject"]

                old_status = (
                    str(session["completed"]).lower() == "true"
                )

                updates[str(session["id"])] = st.checkbox(
                    f"{subject} — {chapter} "
                    f"({session['planned_hours']} hours)",
                    value=old_status,
                    key=f"tracker_{session['id']}"
                )

            submitted = st.form_submit_button(
                "💾 Save Daily Progress",
                use_container_width=True
            )

        if submitted:

            current_plan = get_plan()
            current_backlog = get_backlog()

            for plan_id, new_status in updates.items():

                match = current_plan[
                    current_plan["id"].astype(str) == plan_id
                ]

                if match.empty:
                    continue

                index = match.index[0]

                old_status = (
                    str(current_plan.at[index, "completed"]).lower()
                    == "true"
                )

                if old_status == new_status:
                    continue

                task_id = str(current_plan.at[index, "task_id"])

                hours = float(
                    current_plan.at[index, "planned_hours"]
                )

                task_match = current_backlog[
                    current_backlog["id"].astype(str) == task_id
                ]

                if not task_match.empty:

                    task_index = task_match.index[0]

                    old_hours = float(
                        current_backlog.at[
                            task_index, "completed_hours"
                        ]
                    )

                    if new_status:
                        old_hours += hours
                    else:
                        old_hours -= hours

                    total = float(
                        current_backlog.at[
                            task_index, "total_hours"
                        ]
                    )

                    current_backlog.at[
                        task_index, "completed_hours"
                    ] = min(total, max(0, old_hours))

                current_plan.at[index, "completed"] = new_status

            save_data(current_plan, PLAN_FILE)
            save_data(current_backlog, BACKLOG_FILE)

            st.success("Daily progress updated!")
            st.rerun()

# =========================================================
# 11. ANALYTICS
# =========================================================

elif page == "Analytics":

    st.title("📊 Academic Analytics")
    st.caption("Understand your progress and study performance.")

    backlog = get_backlog()

    if backlog.empty:

        st.info(
            "Analytics will appear after you add chapters "
            "to your backlog."
        )

    else:

        subject_data = backlog.groupby("subject").agg(
            total_hours=("total_hours", "sum"),
            completed_hours=("completed_hours", "sum")
        ).reset_index()

        subject_data["pending_hours"] = (
            subject_data["total_hours"]
            - subject_data["completed_hours"]
        ).clip(lower=0)

        st.subheader("Subject-wise Progress")

        fig, ax = plt.subplots(figsize=(9, 4))

        x = np.arange(len(subject_data))
        width = 0.35

        ax.bar(
            x - width / 2,
            subject_data["completed_hours"],
            width,
            label="Completed"
        )

        ax.bar(
            x + width / 2,
            subject_data["pending_hours"],
            width,
            label="Pending"
        )

        ax.set_xticks(x)
        ax.set_xticklabels(subject_data["subject"])
        ax.set_ylabel("Study hours")
        ax.set_title("Completed vs Pending Hours")
        ax.legend()

        fig.tight_layout()

        st.pyplot(fig)
        plt.close(fig)

        st.divider()

        st.subheader("Backlog Summary")

        st.dataframe(
            subject_data,
            use_container_width=True,
            hide_index=True
        )

        st.metric(
            "Total Completion",
            f"{get_progress(backlog)}%"
        )

# =========================================================
# 12. SETTINGS
# =========================================================

elif page == "Settings":

    st.title("⚙️ Settings")
    st.caption("Manage your study preferences.")

    settings = get_settings()

    st.subheader("Study Availability")

    daily_hours = st.slider(
        "Daily study hours",
        min_value=1,
        max_value=12,
        value=int(settings["daily_hours"])
    )

    deadline = st.date_input(
        "Target completion date",
        value=date.fromisoformat(settings["deadline"]),
        min_value=date.today()
    )

    if st.button(
        "Save Settings",
        type="primary"
    ):

        save_settings(daily_hours, deadline)

        st.success("Your settings have been saved!")

    st.divider()

    st.subheader("Data Management")

    st.caption(
        "Your backlog, study plan and preferences are stored "
        "in CSV files inside the data folder."
    )

    if st.button("Download Backlog CSV"):
        current = get_backlog()

        st.download_button(
            "Download CSV",
            data=current.to_csv(index=False),
            file_name="work_flow_backlog.csv",
            mime="text/csv"
        )

# =========================================================
# 13. FOOTER
# =========================================================

st.divider()

st.caption(
    "🎯 WORK FLOW | CLASS 12 PCM | Your journey, your progress."
)
