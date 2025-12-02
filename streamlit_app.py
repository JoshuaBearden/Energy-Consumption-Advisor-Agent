import json
import streamlit as st

from environment import HouseholdEnvironment, Appliance, HVACSystem, TOUPricing
from agent import EnergyAdvisorAgent

#  LOAD TOU PLANS DATABASE

def load_tou_plans(path="tou_rates.json"):
    """
    Load TOU price plans from a JSON file.
    Format:
    {
      "Flat": [0.18, 0.18, ..., 0.18],
      "Simple-TOU": [...24 prices...],
      "EV-Plan": [...24 prices...]
    }
    """
    with open(path, "r") as f:
        data = json.load(f)
    return data


#  BUILD ENVIRONMENT

def build_environment(
    tou_name: str,
    tou_plans: dict,
    monthly_budget_kwh: float,
    day_of_month: int,
):
    """
    Build the HouseholdEnvironment exactly like your run_demo.py,
    but configurable from Streamlit.
    """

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

    # Build environment with your caps + budget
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

#      STREAMLIT APP
def main():
    st.title("Smart Home Energy Advisor (CS440 Project)")

    # Load TOU plans
    tou_plans = load_tou_plans()
    tou_names = sorted(tou_plans.keys())

    st.sidebar.header("Configuration")

    tou_name = st.sidebar.selectbox("Select a TOU Plan", tou_names)

    monthly_budget = st.sidebar.slider(
        "Monthly Budget (kWh)",
        min_value=50.0, max_value=1000.0,
        value=120.0, step=10.0
    )

    day_of_month = st.sidebar.slider(
        "Day of Month",
        min_value=1, max_value=30, value=1
    )

    run_button = st.sidebar.button("Run Planner")

    if run_button:
        env = build_environment(
            tou_name=tou_name,
            tou_plans=tou_plans,
            monthly_budget_kwh=monthly_budget,
            day_of_month=day_of_month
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

        # TOU CHART
        st.subheader("Hourly Electricity Prices")
        st.write("Selected plan:", tou_name)
        st.write("Prices (¢/kWh):")
        st.write(tou_plans[tou_name])

        # METRICS
        st.subheader("Metrics Comparison")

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

        # SCHEDULES
        st.subheader("Appliance Schedules (Hour → Appliances)")

        st.write("### Baseline")
        st.json(result["baseline_schedule"])

        st.write("### Greedy")
        st.json(result["greedy_schedule"])

        # EXPLANATIONS
        st.subheader("Sample Explanations (Greedy Policy)")
        for line in result["explanations"][:10]:
            st.markdown(f"- {line}")


if __name__ == "__main__":
    main()
