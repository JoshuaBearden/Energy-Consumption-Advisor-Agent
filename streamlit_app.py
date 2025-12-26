import json
import streamlit as st

from environment import HouseholdEnvironment, Appliance, HVACSystem, TOUPricing
from agent import EnergyAdvisorAgent

# Configure the Streamlit page *before* any other st.* calls.
st.set_page_config(
    page_title="Smart Home Energy Advisor",
    page_icon="⚡",
    layout="wide",
)

def load_tou_plans(path: str = "tou_rates.json"):
    """
    Load TOU price plans from a JSON file.

    Expected format:
    {
      "Flat": [0.18, 0.18, ..., 0.18],
      "Simple-TOU": [...24 prices...],
      "EV-Plan": [...24 prices...]
    }
    """
    with open(path, "r") as f:
        data = json.load(f)
    return data

def build_environment(
    tou_name: str,
    tou_plans: dict,
    monthly_budget_kwh: float,
    day_of_month: int,
) -> HouseholdEnvironment:

    prices = tou_plans[tou_name]

    pricing = TOUPricing(pricing_type="standard")
    pricing.prices = prices

    # --- Example appliances with comfort windows ---
    washer = Appliance(
        name="Washer",
        power_kw=2.0,
        duration_hours=1,
        deadline_hour=20,
        allowed_hours=set(range(8, 20)),  # Only run 8:00–19:59
    )
    dryer = Appliance(
        name="Dryer",
        power_kw=2.5,
        duration_hours=1,
        deadline_hour=21,
        allowed_hours=set(range(8, 20)),
    )
    dishwasher = Appliance(
        name="Dishwasher",
        power_kw=1.5,
        duration_hours=2,
        deadline_hour=22,
        allowed_hours=set(range(9, 22)),
    )

    appliances = [dishwasher, washer, dryer]

    hvac = HVACSystem(
        base_setpoint=72.0,
        min_temp=68.0,
        max_temp=77.0,
    )

    env = HouseholdEnvironment(
        appliances=appliances,
        tou_pricing=pricing,
        hvac=hvac,
        monthly_budget_kwh=monthly_budget_kwh,
        month_to_date_kwh=0.0,
        day_of_month=day_of_month,
    )

    # Attach caps (used by greedy via getattr)
    env.max_appliance_kw_per_hour = 0.0
    env.max_appliances_per_hour = 2

    return env

def schedule_dict_to_rows(schedule: dict) -> list[dict]:
    rows = []
    for h in range(24):
        apps = schedule.get(h, [])
        rows.append(
            {
                "Hour": h,
                "Appliances": ", ".join(apps) if apps else "—",
            }
        )
    return rows


def main():
    st.title("Smart Home Energy Advisor")
    st.caption(
        "Compares a simple baseline schedule against a price-aware greedy plan "
        "under realistic time-of-use electricity prices."
    )

    tou_plans = load_tou_plans()
    tou_names = sorted(tou_plans.keys())

    st.sidebar.header("Configuration")

    tou_name = st.sidebar.selectbox("Select a TOU Plan", tou_names)

    monthly_budget = st.sidebar.slider(
        "Monthly Budget (kWh)",
        min_value=50.0,
        max_value=1000.0,
        value=120.0,
        step=10.0,
    )

    day_of_month = st.sidebar.slider(
        "Day of Month",
        min_value=1,
        max_value=30,
        value=1,
    )

    run_button = st.sidebar.button("Generate day-ahead plan", use_container_width=True)

    if run_button:
        env = build_environment(
            tou_name=tou_name,
            tou_plans=tou_plans,
            monthly_budget_kwh=monthly_budget,
            day_of_month=day_of_month,
        )

        outside_temps = [
            68, 67, 66, 65, 65, 66, 68, 72,
            76, 80, 83, 85, 86, 85, 83, 80,
            78, 76, 74, 72, 70, 69, 68, 67,
        ]

        agent = EnergyAdvisorAgent(env, outside_temps)

        # Run the full comparison (baseline + greedy)
        result = agent.plan_day()

        baseline = result["baseline_metrics"]
        greedy = result["greedy_metrics"]

        st.subheader("Daily summary")

        savings = baseline["total_cost"] - greedy["total_cost"]
        savings_pct = (
            100.0 * savings / baseline["total_cost"]
            if baseline["total_cost"] > 0
            else 0.0
        )
        energy_delta = baseline["total_kwh"] - greedy["total_kwh"]

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric(
                label="Daily cost (greedy)",
                value=f"${greedy['total_cost']:.2f}",
                delta=f"${savings:.2f} saved ({savings_pct:.1f}%)",
            )
        with col2:
            st.metric(
                label="Daily energy (kWh, greedy)",
                value=f"{greedy['total_kwh']:.1f}",
                delta=f"{energy_delta:.1f} kWh vs baseline",
            )
        with col3:
            st.metric(
                label="Greedy violations",
                value=(
                    f"{greedy['deadline_violations']} deadline, "
                    f"{greedy['comfort_violations']} comfort"
                ),
                delta="Baseline: "
                f"{baseline['deadline_violations']} deadline, "
                f"{baseline['comfort_violations']} comfort",
            )

        st.markdown("### Detailed metrics")
        metrics_table = {
            "Metric": [
                "Total Cost ($)",
                "Total kWh",
                "Deadline Violations",
                "Comfort Violations",
            ],
            "Baseline": [
                baseline["total_cost"],
                baseline["total_kwh"],
                baseline["deadline_violations"],
                baseline["comfort_violations"],
            ],
            "Greedy": [
                greedy["total_cost"],
                greedy["total_kwh"],
                greedy["deadline_violations"],
                greedy["comfort_violations"],
            ],
        }
        st.table(metrics_table)

        st.markdown("---")

        st.subheader("Price and usage profiles")

        col_left, col_right = st.columns(2)
        with col_left:
            st.markdown("#### Hourly electricity price")
            st.caption(f"Selected plan: **{tou_name}**")
            st.line_chart(tou_plans[tou_name])

        with col_right:
            st.markdown("#### Hourly energy use (kWh)")
            st.line_chart(
                {
                    "Baseline": baseline.get("hourly_usage", []),
                    "Greedy": greedy.get("hourly_usage", []),
                }
            )

        st.markdown("#### Hourly cost ($)")
        st.line_chart(
            {
                "Baseline": baseline.get("hourly_costs", []),
                "Greedy": greedy.get("hourly_costs", []),
            }
        )

        st.subheader("Daily budget")
        daily_cap = env.get_daily_budget_cap()
        st.write(
            f"Estimated daily energy budget based on **{monthly_budget:.0f} kWh/month**: "
            f"**{daily_cap:.2f} kWh**."
        )
        st.write(
            f"The greedy plan uses **{greedy['total_kwh']:.2f} kWh** today."
        )

        st.markdown("---")

        st.subheader("Appliance schedules (hour → appliances)")

        baseline_rows = schedule_dict_to_rows(result["baseline_schedule"])
        greedy_rows = schedule_dict_to_rows(result["greedy_schedule"])

        tab1, tab2 = st.tabs(["Baseline", "Greedy"])
        with tab1:
            st.dataframe(baseline_rows, use_container_width=True)
        with tab2:
            st.dataframe(greedy_rows, use_container_width=True)

        if result.get("explanations"):
            st.subheader("Why the greedy plan chose this schedule")
            for line in result["explanations"][:10]:
                st.markdown(f"- {line}")

    else:
        st.info(
            "Use the sidebar to choose a pricing plan, monthly budget, and day of "
            "month, then click **Generate day-ahead plan**."
        )


if __name__ == "__main__":
    main()
