from dataclasses import dataclass
from typing import Dict, List, Tuple, Any, Optional
from environment import HouseholdEnvironment, Appliance

@dataclass
class DecisionLog:
    hour: int
    appliance: Optional[str] = None
    action: Optional[str] = None
    reasons: Optional[List[str]] = None
    details: Optional[str] = None


class EnergyAdvisorAgent:
    """
    Simple day-ahead planner with:
      - baseline policy (run ASAP)
      - greedy policy (run in cheapest hours before deadline)
    """

    def __init__(self, env: HouseholdEnvironment, outside_temps: List[float]):
        self.env = env
        self.outside_temps = outside_temps
        self.logs: List[DecisionLog] = []

    # Compute baseline and greedy schedules, simulate both, return metrics and schedules.
    def plan_day(self) -> Dict[str, Any]:
        self.logs = []

        baseline_schedule, baseline_hvac = self._baseline_policy()
        baseline_result = self.env.simulate_day(
            appliance_schedule=baseline_schedule,
            hvac_setpoints=baseline_hvac,
            outside_temps=self.outside_temps,
        )

        greedy_schedule, greedy_hvac = self._greedy_policy()
        greedy_result = self.env.simulate_day(
            appliance_schedule=greedy_schedule,
            hvac_setpoints=greedy_hvac,
            outside_temps=self.outside_temps,
        )

        explanations = self._render_explanations()

        return {
            "baseline_schedule": baseline_schedule,
            "baseline_hvac": baseline_hvac,
            "baseline_metrics": baseline_result,
            "greedy_schedule": greedy_schedule,
            "greedy_hvac": greedy_hvac,
            "greedy_metrics": greedy_result,
            "explanations": explanations,
        }
    
    # Convert DecisionLog entries into human-readable explanation strings.
    def _render_explanations(self) -> List[str]:
        sentences: List[str] = []
        for log in self.logs:
            if log.action == "schedule" and log.appliance:
                base = f"At hour {log.hour}, the agent scheduled {log.appliance}."
                reason_bits = []

                if log.reasons:
                    if "low_price" in log.reasons:
                        reason_bits.append("electricity was relatively cheap")
                    if "deadline" in log.reasons:
                        reason_bits.append("it needed to finish before its deadline")
                if reason_bits:
                    base += " This time was chosen because " + " and ".join(reason_bits) + "."

                if log.details:
                    base += " " + log.details

                sentences.append(base)

            elif log.action == "hvac":
                base = f"At hour {log.hour}, the agent adjusted the HVAC setpoint."
                if log.reasons and "avoid_peak" in log.reasons:
                    base += " This change reduces HVAC usage during a high price period."
                if log.details:
                    base += " " + log.details
                sentences.append(base)

        return sentences

    # Runs each appliance as early as possible in the order given.
    def _baseline_policy(self) -> Tuple[Dict[int, List[str]], List[float]]:
        schedule: Dict[int, List[str]] = {h: [] for h in range(24)}
        current_hour = 0

        for a in self.env.appliances:
            duration = a.duration_hours
            start = current_hour

            allowed_hours = getattr(a, "allowed_hours", None)

            if allowed_hours is not None:
                latest_start = 24 - duration
                chosen_start: Optional[int] = None
                for s in range(current_hour, latest_start + 1):
                    end = s + duration
                    if all(h in allowed_hours for h in range(s, end)):
                        chosen_start = s
                        break

                if chosen_start is not None:
                    start = chosen_start

            if start < 24:
                schedule[start].append(a.name)

            current_hour = min(24, start + duration)

        hvac_setpoints = [self.env.hvac.base_setpoint] * 24
        return schedule, hvac_setpoints


    def _greedy_policy(self) -> Tuple[Dict[int, List[str]], List[float]]:
        prices = self.env.tou_pricing.get_daily_schedule()
        schedule: Dict[int, List[str]] = {h: [] for h in range(24)}
        hourly_appliance_kw: List[float] = [0.0 for _ in range(24)]
        daily_cap = self.env.get_daily_budget_cap()
        per_hour_cap = daily_cap / 24.0 if daily_cap > 0 else 0.0
        max_kw_cap = getattr(self.env, "max_appliance_kw_per_hour", 0.0)
        max_appliances_cap = getattr(self.env, "max_appliances_per_hour", 0)
 
        appliances_sorted: List[Appliance] = sorted(
            self.env.appliances, key=lambda a: a.deadline_hour
        )

        for a in appliances_sorted:
            duration = a.duration_hours
            latest_start = a.deadline_hour - duration + 1

            base_candidates = [
                s for s in range(0, max(0, latest_start) + 1)
                if s + duration <= 24
            ]
            if not base_candidates:
                continue

            preferred_candidates: List[int] = []

            if getattr(a, "allowed_hours", None) is not None:
                allowed = a.allowed_hours
                for s in base_candidates:
                    end = s + duration
                    if all(h in allowed for h in range(s, end)):
                        preferred_candidates.append(s)

            
            # If there are comfort-respecting options, use them
            if preferred_candidates:
                candidate_starts = preferred_candidates
                comfort_preference_satisfied = True
            else:
                candidate_starts = base_candidates
                comfort_preference_satisfied = (
                    a.allowed_hours is None 
                )

            if not candidate_starts:
                continue

            # Compute the cheapest start for comparison
            cheapest_start = candidate_starts[0]
            cheapest_cost = float("inf")
            for start in candidate_starts:
                end = start + duration
                cost = sum(prices[h] * a.power_kw for h in range(start, end))
                if cost < cheapest_cost:
                    cheapest_cost = cost
                    cheapest_start = start

            best_start: Optional[int] = None
            best_cost = float("inf")
            best_violated_budget = False
            any_budget_feasible = False

            for start in candidate_starts:
                end = start + duration

                # Gentle simultaneous-load constraint
                violates_load = False
                for h in range(start, end):
                    if max_kw_cap > 0.0 and hourly_appliance_kw[h] + a.power_kw > max_kw_cap:
                        violates_load = True
                        break
                    if max_appliances_cap > 0 and len(schedule[h]) + 1 > max_appliances_cap:
                        violates_load = True
                        break
                if violates_load:
                    continue

                # Soft per-hour budget cap
                violates_budget = False
                if per_hour_cap > 0.0:
                    for h in range(start, end):
                        projected = hourly_appliance_kw[h] + a.power_kw

                        if projected > per_hour_cap * 1.3:
                            violates_budget = True
                            break

                cost = sum(prices[h] * a.power_kw for h in range(start, end))

                if not violates_budget:
                    any_budget_feasible = True
                    if best_start is None or best_violated_budget or cost < best_cost:
                        best_start = start
                        best_cost = cost
                        best_violated_budget = False
                else:
                    if not any_budget_feasible and (best_start is None or cost < best_cost):
                        best_start = start
                        best_cost = cost
                        best_violated_budget = True
 
            if best_start is None:
                best_start = cheapest_start
                best_cost = cheapest_cost
                best_violated_budget = False

            schedule[best_start].append(a.name)
            for h in range(best_start, min(24, best_start + duration)):
                hourly_appliance_kw[h] += a.power_kw

            # ---- Logging for explanations ----
            reasons: List[str] = ["low_price"]
            if best_start + duration - 1 >= a.deadline_hour:
                reasons.append("deadline")
            
            if getattr(a, "allowed_hours", None) is not None:
                if comfort_preference_satisfied:
                    reasons.append("user_pref")
                else:
                    reasons.append("user_pref_violated")

            details_parts: List[str] = [
                f"Scheduled {a.name} starting at hour {best_start} "
                f"to minimize cost ({best_cost:.3f}) while meeting deadline {a.deadline_hour}."
            ]

            if getattr(a, "allowed_hours", None) is not None and comfort_preference_satisfied:
                details_parts.append(
                    "Respected the user's comfort preference to only run this appliance "
                    "during specific hours."
                )
            elif getattr(a, "allowed_hours", None) is not None and not comfort_preference_satisfied:
                details_parts.append(
                    "Could not find a time that satisfied the comfort window and the "
                    "deadline, so the comfort preference was violated to avoid missing the deadline."
                )

            if best_start != cheapest_start:
                if not best_violated_budget:
                    details_parts.append(
                        f"Chose hour {best_start} instead of cheaper hour {cheapest_start} "
                        "to avoid running too many appliances at once."
                    )
                else:
                    details_parts.append(
                        f"Chose hour {best_start} instead of cheaper hour {cheapest_start} "
                        f"to stay closer to the daily budget cap (~{daily_cap:.1f} kWh)."
                    )

            self.logs.append(
                DecisionLog(
                    hour=best_start,
                    appliance=a.name,
                    action="schedule",
                    reasons=reasons,
                    details=" ".join(details_parts),
                )
            )

        # HVAC: relax slightly during expensive hours
        hvac_setpoints: List[float] = []
        base = self.env.hvac.base_setpoint
        min_t = self.env.hvac.min_temp
        max_t = self.env.hvac.max_temp

        sorted_prices = sorted(prices)
        peak_threshold = sorted_prices[int(0.75 * len(sorted_prices))]

        for h in range(24):
            if prices[h] >= peak_threshold:
                sp = min(max_t, base + 2.0)
                hvac_setpoints.append(sp)
                self.logs.append(
                    DecisionLog(
                        hour=h,
                        appliance=None,
                        action="hvac",
                        reasons=["avoid_peak"],
                        details=f"Raised setpoint to {sp:.1f}°F during high price hour "
                                f"(price={prices[h]:.2f}).",
                    )
                )
            else:
                hvac_setpoints.append(base)

        return schedule, hvac_setpoints

        