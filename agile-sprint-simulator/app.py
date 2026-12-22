import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from simulator import AgileSprintSimulator

st.set_page_config(page_title="Agile Sprint Simulator", layout="wide")
st.title("Agile Software Development Discrete-Event Simulator")
st.caption("Heterogeneous Team Roles, Priority Backlog Queues, Stochastic Bug Rework & Brooks's Law")

# --- Sidebar Configuration ---
st.sidebar.header("1. Team Composition (Skill Tiers)")
num_seniors = st.sidebar.slider("Senior Developers (Fast, Low Bugs)", 0, 6, 1)
num_mids = st.sidebar.slider("Mid-Level Developers (Baseline)", 0, 8, 2)
num_juniors = st.sidebar.slider("Junior Developers (Slower, Higher Bugs)", 0, 8, 1)

total_devs = num_seniors + num_mids + num_juniors
if total_devs == 0:
    st.sidebar.warning("At least 1 developer required — defaulting to 1 Mid developer.")
    num_mids = 1
    total_devs = 1
st.sidebar.info(f"**Total Team Size:** {total_devs} Developers")

st.sidebar.header("2. Sprint Backlog & Schedule")
num_tasks = st.sidebar.slider("Sprint Backlog Tasks", 5, 100, 25)
sprint_days = st.sidebar.slider("Sprint Deadline (Days)", 5, 30, 10)
hours_per_day = st.sidebar.slider("Productive Focus Hours / Day", 4.0, 8.0, 6.0, step=0.5)

st.sidebar.header("3. Task Effort & Quality")
min_hrs = st.sidebar.number_input("Optimistic Task Hours (Min)", 1.0, 20.0, 3.0)
mode_hrs = st.sidebar.number_input("Most Likely Task Hours (Mode)", min_hrs, 30.0, max(6.0, min_hrs))
max_hrs = st.sidebar.number_input("Pessimistic Task Hours (Max)", mode_hrs, 50.0, max(14.0, mode_hrs))

bug_prob = st.sidebar.slider("Baseline Bug Probability (%)", 0, 80, 25) / 100.0
rework_factor = st.sidebar.slider("Rework Effort Ratio (% of Task)", 10, 100, 45) / 100.0
comm_overhead = st.sidebar.slider("Communication Overhead / Channel (%)", 0.0, 5.0, 1.5, step=0.1) / 100.0
mc_runs = st.sidebar.slider("Monte Carlo Iterations", 20, 300, 100, step=20)
seed = st.sidebar.number_input("Random Seed", 1, 9999, 42)



@st.cache_data(show_spinner=False)
def run_cached(params: dict, mc_iterations: int):
    s = AgileSprintSimulator(**params)
    return s.run_single_sprint(), s.run_monte_carlo(iterations=mc_iterations)


sim_params = dict(
    num_seniors=num_seniors,
    num_mids=num_mids,
    num_juniors=num_juniors,
    num_tasks=num_tasks,
    sprint_days=sprint_days,
    hours_per_day=hours_per_day,
    min_task_hours=min_hrs,
    mode_task_hours=mode_hrs,
    max_task_hours=max_hrs,
    base_bug_probability=bug_prob,
    rework_factor=rework_factor,
    comm_overhead=comm_overhead,
    seed=int(seed),
)
single_res, mc_df = run_cached(sim_params, mc_runs)

# --- Top KPI Metrics ---
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Completion Time", f"{single_res['total_days']} days", delta=f"{round(sprint_days - single_res['total_days'], 1)}d vs deadline")
k2.metric("Deadline Hit Rate", f"{round(mc_df['On Time'].mean() * 100, 1)}%", help=f"Across {mc_runs} simulated sprints")
k3.metric("Team Productivity", f"{single_res['productivity_tasks_per_day']} tasks/day")
k4.metric("Bugs & Rework Share", f"{single_res['total_bugs']} bugs", delta=f"{single_res['rework_share_pct']}% rework", delta_color="inverse")
k5.metric("Dev Utilization", f"{single_res['utilization_pct']}%")

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "Single Sprint Burndown",
        "Developer Performance",
        "Monte Carlo Analysis",
        "What-If Experiment Lab",
        "Scenario Comparison",
    ]
)

# --- Tab 1: Burndown & Task Log ---
with tab1:
    c1, c2 = st.columns([3, 2])
    with c1:
        tl = single_res["timeline_df"]
        fig_burn = go.Figure()
        fig_burn.add_trace(go.Scatter(x=tl["day"], y=tl["remaining"], mode="lines+markers", name="Actual Remaining Tasks"))
        fig_burn.add_trace(
            go.Scatter(
                x=[0, sprint_days],
                y=[num_tasks, 0],
                mode="lines",
                name="Ideal Sprint Burndown",
                line=dict(dash="dash", color="gray"),
            )
        )
        fig_burn.add_vline(x=sprint_days, line_dash="dot", line_color="red", annotation_text="Sprint Deadline")
        fig_burn.update_layout(title="Sprint Burndown Chart", xaxis_title="Sprint Day", yaxis_title="Remaining Tasks")
        st.plotly_chart(fig_burn, width="stretch")

    with c2:
        tasks_df = single_res["tasks_df"]
        fig_work = px.bar(
            tasks_df,
            x="Task ID",
            y=["Dev Hours", "Rework Hours"],
            title="Development vs. Bug Rework Hours per Task",
            labels={"value": "Hours", "variable": "Effort Type"},
        )
        st.plotly_chart(fig_work, width="stretch")

    st.subheader("Priority-Ordered Task Execution Log")
    st.dataframe(tasks_df, width="stretch", hide_index=True)

# --- Tab 2: Developer Skill Tier Breakdown ---
with tab2:
    dev_df = single_res["dev_df"]
    d1, d2 = st.columns(2)
    with d1:
        fig_dev_tasks = px.bar(
            dev_df,
            x="Developer",
            y=["Tasks Done", "Bugs Caused"],
            barmode="group",
            color_discrete_sequence=["#2E86AB", "#E63946"],
            title="Tasks Completed vs. Bugs Caused per Developer",
        )
        st.plotly_chart(fig_dev_tasks, width="stretch")

    with d2:
        fig_dev_hrs = px.bar(
            dev_df,
            x="Developer",
            y="Active Hours",
            color="Role",
            title="Active Development + Rework Hours by Role",
        )
        st.plotly_chart(fig_dev_hrs, width="stretch")

    st.subheader("Developer Workload Summary")
    st.dataframe(dev_df, width="stretch", hide_index=True)

# --- Tab 3: Monte Carlo ---
with tab3:
    col_a, col_b = st.columns(2)
    with col_a:
        fig_hist = px.histogram(
            mc_df,
            x="Completion Days",
            nbins=20,
            color="On Time",
            title=f"Sprint Completion Distribution ({mc_runs} Monte Carlo Runs)",
        )
        fig_hist.add_vline(x=sprint_days, line_dash="dash", line_color="red", annotation_text="Deadline")
        st.plotly_chart(fig_hist, width="stretch")

    with col_b:
        fig_scatter = px.scatter(
            mc_df,
            x="Total Bugs",
            y="Completion Days",
            trendline="ols" if mc_df["Total Bugs"].nunique() > 1 else None,
            title="Correlation: Total Bugs vs. Completion Time",
        )
        st.plotly_chart(fig_scatter, width="stretch")

# --- Tab 4: Automated Experiment Lab ---
with tab4:
    st.subheader("Experiment: Adding Developers vs. Increasing Bug Rates")
    st.markdown(
        "Evaluates scaling team size (`1 to 12` developers) across varying baseline bug rates (`0%, 20%, 40%, 60%`) "
        "to demonstrate **Brooks's Law** (diminishing returns) and compounding bug rework."
    )
    if st.button("Run Parameter Sweep Experiment", type="primary"):
        sweep_records = []
        for bug_rate in [0.0, 0.20, 0.40, 0.60]:
            for devs in range(1, 13):
                # Distribute team proportionally across Senior / Mid / Junior
                seniors = max(1, devs // 4) if devs >= 3 else 0
                juniors = devs // 3
                mids = max(0, devs - seniors - juniors)

                exp_sim = AgileSprintSimulator(
                    num_seniors=seniors,
                    num_mids=mids,
                    num_juniors=juniors,
                    num_tasks=num_tasks,
                    sprint_days=sprint_days,
                    hours_per_day=hours_per_day,
                    min_task_hours=min_hrs,
                    mode_task_hours=mode_hrs,
                    max_task_hours=max_hrs,
                    base_bug_probability=bug_rate,
                    rework_factor=rework_factor,
                    comm_overhead=comm_overhead,
                    seed=int(seed),
                )
                df_tmp = exp_sim.run_monte_carlo(iterations=40)
                sweep_records.append(
                    {
                        "Total Developers": devs,
                        "Bug Rate": f"{int(bug_rate * 100)}%",
                        "Avg Completion Days": round(df_tmp["Completion Days"].mean(), 2),
                        "Avg Productivity (Tasks/Day)": round(df_tmp["Productivity (Tasks/Day)"].mean(), 2),
                    }
                )
        st.session_state["sweep_df"] = pd.DataFrame(sweep_records)

    if "sweep_df" in st.session_state:
        sweep_df = st.session_state["sweep_df"]
        e1, e2 = st.columns(2)
        with e1:
            fig_exp1 = px.line(
                sweep_df,
                x="Total Developers",
                y="Avg Completion Days",
                color="Bug Rate",
                markers=True,
                title="Completion Time vs. Team Size & Bug Rate",
            )
            fig_exp1.add_hline(y=sprint_days, line_dash="dash", line_color="red", annotation_text="Deadline")
            st.plotly_chart(fig_exp1, width="stretch")

        with e2:
            fig_exp2 = px.line(
                sweep_df,
                x="Total Developers",
                y="Avg Productivity (Tasks/Day)",
                color="Bug Rate",
                markers=True,
                title="Team Velocity vs. Team Size (Brooks's Law)",
            )
            st.plotly_chart(fig_exp2, width="stretch")

# --- Tab 5: Side-by-side Scenario Comparison ---
with tab5:
    st.subheader("Compare Two Scenarios Head-to-Head")
    st.markdown(
        "Define two different team/quality configurations. Backlog size, deadline, task effort, seed and "
        "Monte Carlo iterations are shared from the sidebar so the comparison is fair."
    )

    def scenario_inputs(label: str, key: str, defaults: dict) -> dict:
        st.markdown(f"#### {label}")
        name = st.text_input("Scenario name", defaults["name"], key=f"{key}_name")
        sen = st.slider("Seniors", 0, 6, defaults["sen"], key=f"{key}_sen")
        mid = st.slider("Mid-Level", 0, 8, defaults["mid"], key=f"{key}_mid")
        jun = st.slider("Juniors", 0, 8, defaults["jun"], key=f"{key}_jun")
        bug = st.slider("Baseline Bug Probability (%)", 0, 80, defaults["bug"], key=f"{key}_bug") / 100.0
        rew = st.slider("Rework Effort Ratio (%)", 10, 100, defaults["rew"], key=f"{key}_rew") / 100.0
        com = st.slider("Communication Overhead / Channel (%)", 0.0, 5.0, defaults["com"], step=0.1, key=f"{key}_com") / 100.0
        if sen + mid + jun == 0:
            st.warning("No developers selected - using 1 Mid developer.")
            mid = 1
        return {
            "name": name or label,
            "params": {
                **sim_params,
                "num_seniors": sen,
                "num_mids": mid,
                "num_juniors": jun,
                "base_bug_probability": bug,
                "rework_factor": rew,
                "comm_overhead": com,
            },
            "team": f"{sen}S / {mid}M / {jun}J",
        }

    col_a, col_b = st.columns(2)
    with col_a:
        scen_a = scenario_inputs("Scenario A", "scen_a", {"name": "Junior-heavy team", "sen": 0, "mid": 1, "jun": 3, "bug": 25, "rew": 45, "com": 1.5})
    with col_b:
        scen_b = scenario_inputs("Scenario B", "scen_b", {"name": "Senior-led team", "sen": 2, "mid": 1, "jun": 1, "bug": 25, "rew": 45, "com": 1.5})

    if scen_a["name"] == scen_b["name"]:
        scen_b["name"] = scen_b["name"] + " (B)"
        scen_a["name"] = scen_a["name"] + " (A)"

    res_a, mc_a = run_cached(scen_a["params"], mc_runs)
    res_b, mc_b = run_cached(scen_b["params"], mc_runs)

    def summarize(scen: dict, res: dict, mc: pd.DataFrame) -> dict:
        return {
            "Scenario": scen["name"],
            "Team (Sr/Mid/Jr)": scen["team"],
            "Single-Run Completion (days)": res["total_days"],
            "Avg Completion (days)": round(mc["Completion Days"].mean(), 2),
            "95th Pct Completion (days)": round(mc["Completion Days"].quantile(0.95), 2),
            "Deadline Hit Rate (%)": round(mc["On Time"].mean() * 100, 1),
            "Avg Bugs": round(mc["Total Bugs"].mean(), 1),
            "Avg Rework Share (%)": round(mc["Rework Share (%)"].mean(), 1),
            "Avg Utilization (%)": round(mc["Utilization (%)"].mean(), 1),
            "Avg Velocity (Tasks/Day)": round(mc["Productivity (Tasks/Day)"].mean(), 2),
        }

    sum_a = summarize(scen_a, res_a, mc_a)
    sum_b = summarize(scen_b, res_b, mc_b)
    cmp_df = pd.DataFrame([sum_a, sum_b]).set_index("Scenario").T.astype(str)

    st.markdown("### Results")
    st.dataframe(cmp_df, width="stretch")

    # Verdict: deadline hit rate first, then average completion time
    hit_a, hit_b = sum_a["Deadline Hit Rate (%)"], sum_b["Deadline Hit Rate (%)"]
    days_a, days_b = sum_a["Avg Completion (days)"], sum_b["Avg Completion (days)"]
    if hit_a != hit_b:
        winner, loser = (sum_a, sum_b) if hit_a > hit_b else (sum_b, sum_a)
        st.success(
            f"**{winner['Scenario']}** is the safer plan: it hits the deadline in "
            f"{winner['Deadline Hit Rate (%)']}% of runs vs {loser['Deadline Hit Rate (%)']}% for "
            f"**{loser['Scenario']}**, averaging {winner['Avg Completion (days)']} vs "
            f"{loser['Avg Completion (days)']} days."
        )
    elif days_a != days_b:
        winner, loser = (sum_a, sum_b) if days_a < days_b else (sum_b, sum_a)
        st.success(
            f"Deadline hit rates are equal ({hit_a}%), but **{winner['Scenario']}** finishes faster on "
            f"average ({winner['Avg Completion (days)']} vs {loser['Avg Completion (days)']} days)."
        )
    else:
        st.info("The two scenarios perform identically on the key metrics.")

    v1, v2 = st.columns(2)
    with v1:
        both = pd.concat(
            [
                mc_a.assign(Scenario=scen_a["name"]),
                mc_b.assign(Scenario=scen_b["name"]),
            ]
        )
        fig_cmp_hist = px.histogram(
            both,
            x="Completion Days",
            color="Scenario",
            barmode="overlay",
            opacity=0.6,
            nbins=25,
            title=f"Completion Time Distribution ({mc_runs} runs each)",
        )
        fig_cmp_hist.add_vline(x=sprint_days, line_dash="dash", line_color="red", annotation_text="Deadline")
        st.plotly_chart(fig_cmp_hist, width="stretch")

    with v2:
        fig_cmp_burn = go.Figure()
        for scen, res in ((scen_a, res_a), (scen_b, res_b)):
            tl_s = res["timeline_df"]
            fig_cmp_burn.add_trace(go.Scatter(x=tl_s["day"], y=tl_s["remaining"], mode="lines", name=scen["name"]))
        fig_cmp_burn.add_trace(
            go.Scatter(
                x=[0, sprint_days],
                y=[num_tasks, 0],
                mode="lines",
                name="Ideal",
                line=dict(dash="dash", color="gray"),
            )
        )
        fig_cmp_burn.add_vline(x=sprint_days, line_dash="dot", line_color="red")
        fig_cmp_burn.update_layout(title="Burndown Comparison (single run)", xaxis_title="Sprint Day", yaxis_title="Remaining Tasks")
        st.plotly_chart(fig_cmp_burn, width="stretch")

    metrics_long = pd.DataFrame(
        {
            "Metric": ["Avg Completion (days)", "Avg Bugs", "Avg Rework Share (%)", "Avg Utilization (%)"] * 2,
            "Scenario": [scen_a["name"]] * 4 + [scen_b["name"]] * 4,
            "Value": [sum_a[m] for m in ["Avg Completion (days)", "Avg Bugs", "Avg Rework Share (%)", "Avg Utilization (%)"]]
            + [sum_b[m] for m in ["Avg Completion (days)", "Avg Bugs", "Avg Rework Share (%)", "Avg Utilization (%)"]],
        }
    )
    fig_cmp_bar = px.bar(metrics_long, x="Metric", y="Value", color="Scenario", barmode="group", title="Key Metrics Side-by-Side")
    st.plotly_chart(fig_cmp_bar, width="stretch")
