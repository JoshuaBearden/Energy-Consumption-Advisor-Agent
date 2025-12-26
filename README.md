# CS440-Term-Project  
## Energy Consumption Advisor Agent

## Overview
The **Energy Consumption Advisor Agent** is an intelligent scheduling system that helps households manage electricity usage under **time-of-use (TOU)** pricing and monthly energy budgets. The agent combines **decision-theoretic planning**, **heuristic search**, and **explainable AI** methods to reduce energy costs while maintaining user comfort.

A **Streamlit dashboard** visualizes the optimized daily schedule, budget tracking, cost savings, and the reasoning behind each decision.

---

## Key Features
- **Day-Ahead Energy Planning:** 24-hour rolling planning horizon aligned with common utility-sector practices.  
- **Decision-Theoretic Agent Model:** Markov Decision Process (MDP) formulation for evaluating states, actions, and rewards.  
- **Constraint Controller:** Enforces appliance deadlines and HVAC comfort bounds.  
- **Heuristic Scheduler:** Local search techniques for efficient, cost-aware scheduling.  
- **Budget Controller:** Tracks monthly kWh usage and adapts daily energy limits.  
- **Explanation Module:** Rule-based natural-language explanations for all agent actions.  
- **Streamlit Interface:** Interactive visualization of schedules, consumption trends, and decision rationales.

---

## How It Works

### 1. **Perception**  
The agent reads appliance deadlines, TOU prices, cumulative energy usage, and comfort ranges to construct the current household state.

### 2. **Day-Ahead Planning**  
A 24-hour plan is generated using a **rolling finite-horizon** approach. After each simulated day, the plan is re-evaluated with updated information, consistent with the MDP-style planning models covered in class.

### 3. **Decision-Making**  
The planner evaluates:
- **States:** Hour-by-hour household energy context  
- **Actions:** Appliance scheduling and HVAC adjustments  
- **Rewards:** Cost reduction, comfort preservation, and constraint adherence  

The goal is to compute a policy that maximizes total expected utility over the daily horizon.

### 4. **Explanation Generation**  
For each action, the system records influencing factors (e.g., high TOU rates, comfort limits, or budget pressure) and maps them to natural-language templates.  
Example: *“The dishwasher was scheduled at 11 p.m. to avoid the 6–9 p.m. peak rate.”*

### 5. **Visualization**  
The Streamlit dashboard displays schedules, cumulative kWh usage, estimated cost savings, and the reasoning behind each agent decision.

---

## System Architecture
- **Agent Type:** Utility-based, decision-theoretic  
- **Planning Framework:** Finite-horizon MDP with daily re-planning  
- **State Variables:** Time, TOU tier, appliance status, HVAC temperature, cumulative kWh, comfort limits  
- **Actions:** Appliance start/stop times, HVAC setpoints, EV charging behavior  
- **Reward Function:** Cost minimization, comfort maintenance, and scheduling feasibility  

---

## Dependencies
- Python 3.10+  
- `pandas`  
- `numpy`  
- `streamlit`  
- `matplotlib` or `plotly`  
- `scikit-learn` *(optional)*  

---

## Running the Project

Clone the repository and run the Streamlit application:

```bash
git clone https://github.com/your-username/energy-advisor-agent.git
cd energy-advisor-agent

streamlit run streamlit_app.py
