import random
import pandas as pd
import simpy

ROLE_PROFILES = {
    "Senior": {"speed_mult": 0.75, "bug_mult": 0.50},
    "Mid": {"speed_mult": 1.00, "bug_mult": 1.00},
    "Junior": {"speed_mult": 1.35, "bug_mult": 1.40},
}

PRIORITY_ORDER = {"High": 1, "Medium": 2, "Low": 3}


class AgileSprintSimulator:
    def __init__(
        self,
        num_seniors: int = 1,
        num_mids: int = 2,
        num_juniors: int = 1,
        num_tasks: int = 25,
        sprint_days: int = 10,
        hours_per_day: float = 6.0,
        min_task_hours: float = 3.0,
        mode_task_hours: float = 6.0,
        max_task_hours: float = 14.0,
        base_bug_probability: float = 0.25,
        rework_factor: float = 0.45,
        comm_overhead: float = 0.015,
        seed: int | None = 42,
    ):
        self.num_seniors = num_seniors
        self.num_mids = num_mids
        self.num_juniors = num_juniors
        self.total_developers = max(1, num_seniors + num_mids + num_juniors)
        self.num_tasks = num_tasks
        self.sprint_days = sprint_days
        self.hours_per_day = hours_per_day
        self.min_task_hours = min_task_hours
        self.mode_task_hours = mode_task_hours
        self.max_task_hours = max_task_hours
        self.base_bug_probability = base_bug_probability
        self.rework_factor = rework_factor
        self.comm_overhead = comm_overhead
        self.seed = seed

    def _build_team(self) -> list[dict]:
        team = []
        for i in range(1, self.num_seniors + 1):
            team.append({"name": f"Senior-{i}", "role": "Senior", **ROLE_PROFILES["Senior"]})
        for i in range(1, self.num_mids + 1):
            team.append({"name": f"Mid-{i}", "role": "Mid", **ROLE_PROFILES["Mid"]})
        for i in range(1, self.num_juniors + 1):
            team.append({"name": f"Junior-{i}", "role": "Junior", **ROLE_PROFILES["Junior"]})
        if not team:
            team.append({"name": "Mid-1", "role": "Mid", **ROLE_PROFILES["Mid"]})
        return team

    def _communication_multiplier(self) -> float:
        """Brooks's Law: communication channels = N(N-1)/2."""
        n = self.total_developers
        channels = (n * (n - 1)) / 2
        return 1.0 + (self.comm_overhead * channels)

    def _generate_backlog(self) -> list[dict]:
        priorities = random.choices(
            ["High", "Medium", "Low"], weights=[0.30, 0.50, 0.20], k=self.num_tasks
        )
        tasks = []
        for idx, prio in enumerate(priorities, start=1):
            base_hrs = random.triangular(
                self.min_task_hours, self.max_task_hours, self.mode_task_hours
            )
            tasks.append(
                {
                    "task_id": f"TASK-{idx:02d}",
                    "priority": prio,
                    "priority_rank": PRIORITY_ORDER[prio],
                    "base_hours": base_hrs,
                }
            )
        tasks.sort(key=lambda t: (t["priority_rank"], t["task_id"]))
        return tasks

    def run_single_sprint(self, seed_offset: int = 0) -> dict:
        if self.seed is not None:
            random.seed(self.seed + seed_offset)

        env = simpy.Environment()
        team = self._build_team()
        dev_pool = simpy.Store(env, capacity=len(team))
        for dev in team:
            dev_pool.put(dev)

        overhead_mult = self._communication_multiplier()
        backlog = self._generate_backlog()

        dev_stats = {
            d["name"]: {"Developer": d["name"], "Role": d["role"], "Tasks Done": 0, "Bugs Caused": 0, "Active Hours": 0.0}
            for d in team
        }

        stats = {
            "completed_tasks": 0,
            "total_bugs": 0,
            "total_work_hours": 0.0,
            "total_rework_hours": 0.0,
            "task_logs": [],
            "timeline": [{"hour": 0.0, "day": 0.0, "remaining": self.num_tasks, "done": 0, "bugs": 0}],
        }

        def execute_task(task: dict):
            dev = yield dev_pool.get()
            start_time = env.now

            effective_duration = task["base_hours"] * dev["speed_mult"] * overhead_mult
            effective_bug_prob = min(0.95, self.base_bug_probability * dev["bug_mult"])

            yield env.timeout(effective_duration)
            stats["total_work_hours"] += effective_duration
            dev_stats[dev["name"]]["Active Hours"] += effective_duration

            bugs_on_task = 0
            rework_hours = 0.0

            while random.random() < effective_bug_prob:
                bugs_on_task += 1
                stats["total_bugs"] += 1
                dev_stats[dev["name"]]["Bugs Caused"] += 1

                fix_time = effective_duration * self.rework_factor * random.uniform(0.7, 1.3)
                yield env.timeout(fix_time)
                rework_hours += fix_time
                stats["total_work_hours"] += fix_time
                stats["total_rework_hours"] += fix_time
                dev_stats[dev["name"]]["Active Hours"] += fix_time

            stats["completed_tasks"] += 1
            dev_stats[dev["name"]]["Tasks Done"] += 1
            remaining = self.num_tasks - stats["completed_tasks"]

            stats["timeline"].append(
                {
                    "hour": round(env.now, 2),
                    "day": round(env.now / self.hours_per_day, 2),
                    "remaining": remaining,
                    "done": stats["completed_tasks"],
                    "bugs": stats["total_bugs"],
                }
            )

            stats["task_logs"].append(
                {
                    "Task ID": task["task_id"],
                    "Priority": task["priority"],
                    "Assigned To": dev["name"],
                    "Start (Day)": round(start_time / self.hours_per_day, 2),
                    "Finish (Day)": round(env.now / self.hours_per_day, 2),
                    "Dev Hours": round(effective_duration, 2),
                    "Rework Hours": round(rework_hours, 2),
                    "Bugs": bugs_on_task,
                }
            )

            yield dev_pool.put(dev)

        for task in backlog:
            env.process(execute_task(task))

        env.run()

        total_hours = env.now
        total_days = total_hours / self.hours_per_day
        capacity_hours = self.total_developers * total_hours
        utilization = (stats["total_work_hours"] / capacity_hours * 100) if capacity_hours > 0 else 0.0
        productivity = self.num_tasks / total_days if total_days > 0 else 0.0

        dev_df = pd.DataFrame(dev_stats.values())
        dev_df["Active Hours"] = dev_df["Active Hours"].round(2)

        return {
            "total_hours": round(total_hours, 2),
            "total_days": round(total_days, 2),
            "on_time": total_days <= self.sprint_days,
            "total_bugs": stats["total_bugs"],
            "rework_share_pct": round(
                (stats["total_rework_hours"] / stats["total_work_hours"] * 100)
                if stats["total_work_hours"] > 0
                else 0.0,
                1,
            ),
            "utilization_pct": round(utilization, 1),
            "productivity_tasks_per_day": round(productivity, 2),
            "timeline_df": pd.DataFrame(stats["timeline"]),
            "tasks_df": pd.DataFrame(stats["task_logs"]),
            "dev_df": dev_df,
        }

    def run_monte_carlo(self, iterations: int = 100) -> pd.DataFrame:
        records = []
        for i in range(iterations):
            res = self.run_single_sprint(seed_offset=i)
            records.append(
                {
                    "Run": i + 1,
                    "Completion Days": res["total_days"],
                    "On Time": res["on_time"],
                    "Total Bugs": res["total_bugs"],
                    "Rework Share (%)": res["rework_share_pct"],
                    "Productivity (Tasks/Day)": res["productivity_tasks_per_day"],
                    "Utilization (%)": res["utilization_pct"],
                }
            )
        return pd.DataFrame(records)