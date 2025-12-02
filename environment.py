from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set


# Core data models
@dataclass
class Appliance:
    name: str
    power_kw: float         
    duration_hours: int      
    deadline_hour: int       
    is_flexible: bool = True
    allowed_hours: Optional[Set[int]] = None


@dataclass
class HVACSystem:
    base_setpoint: float = 72.0
    min_temp: float = 68.0
    max_temp: float = 76.0

    def energy_use_for_hour(self, outside_temp: float, setpoint: float) -> float:
        base_kw = 0.5              
        extra_kw_per_degree = 0.1 
        temp_diff = abs(setpoint - outside_temp)
        power_kw = base_kw + extra_kw_per_degree * temp_diff
        return power_kw 

class TOUPricing:

    def __init__(
        self,
        pricing_type: str = "standard",
        off_peak_rate: float = 0.10,
        mid_peak_rate: float = 0.18,
        peak_rate: float = 0.25,
    ):
        self.pricing_type = pricing_type
        self.off_peak_rate = off_peak_rate
        self.mid_peak_rate = mid_peak_rate
        self.peak_rate = peak_rate
        self.prices: Dict[int, float] = self._create_pricing_schedule()

    def _create_pricing_schedule(self) -> Dict[int, float]:
    
        schedule: Dict[int, float] = {}

        if self.pricing_type == "standard":
            for h in range(24):
                if 0 <= h <= 5 or 22 <= h <= 23:
                    schedule[h] = self.off_peak_rate
                elif 6 <= h <= 15:
                    schedule[h] = self.mid_peak_rate
                else:
                    schedule[h] = self.peak_rate

        elif self.pricing_type == "summer":
            for h in range(24):
                if 0 <= h <= 5 or h == 23:
                    schedule[h] = self.off_peak_rate
                elif 6 <= h <= 11:
                    schedule[h] = self.mid_peak_rate
                elif 12 <= h <= 21:
                    schedule[h] = self.peak_rate
                else:  
                    schedule[h] = self.mid_peak_rate

        elif self.pricing_type == "winter":
            for h in range(24):
                if 0 <= h <= 5 or 21 <= h <= 23:
                    schedule[h] = self.off_peak_rate
                elif 6 <= h <= 9 or 18 <= h <= 20:
                    schedule[h] = self.peak_rate
                else:
                    schedule[h] = self.mid_peak_rate

        else:
            for h in range(24):
                schedule[h] = self.mid_peak_rate

        return schedule

    def get_price(self, hour: int) -> float:
        return self.prices[hour % 24]

    def get_daily_schedule(self) -> List[float]:
        return [self.prices[h] for h in range(24)]

@dataclass
class HouseholdEnvironment:
    appliances: List[Appliance]
    tou_pricing: TOUPricing
    hvac: HVACSystem = field(default_factory=HVACSystem)

    monthly_budget_kwh: float = 500.0
    month_to_date_kwh: float = 0.0
    day_of_month: int = 1
    month_cost: float = 0.0

    hourly_usage: List[float] = field(default_factory=list)
    hourly_costs: List[float] = field(default_factory=list)

    max_appliance_kwh: float = 0.0  
    max_appliances_per_hour: int = 0       

    def get_daily_budget_cap(self) -> float:
        days_in_month = 30
        days_remaining = max(days_in_month - self.day_of_month + 1, 1)
        remaining_kwh = max(self.monthly_budget_kwh - self.month_to_date_kwh, 0.0)
        return remaining_kwh / days_remaining

    def _reset_day(self) -> None:
        self.hourly_usage = []
        self.hourly_costs = []

    def simulate_day(
        self,
        appliance_schedule: Dict[int, List[str]],
        hvac_setpoints: List[float],
        outside_temps: List[float],
    ) -> Dict[str, Any]:
        
        assert len(hvac_setpoints) == 24, "Need 24 HVAC setpoints"
        assert len(outside_temps) == 24, "Need 24 outside temperatures"

        self._reset_day()

        remaining_hours = {a.name: a.duration_hours for a in self.appliances}
        running_now = {a.name: False for a in self.appliances}

        total_cost = 0.0
        total_kwh = 0.0
        deadline_violations = 0
        comfort_violations = 0

        for hour in range(24):
            setpoint = hvac_setpoints[hour]
            outside_temp = outside_temps[hour]
            price = self.tou_pricing.get_price(hour)

            if not (self.hvac.min_temp <= setpoint <= self.hvac.max_temp):
                comfort_violations += 1
                setpoint = min(max(setpoint, self.hvac.min_temp), self.hvac.max_temp)

            for name in appliance_schedule.get(hour, []):
                if remaining_hours.get(name, 0) > 0:
                    running_now[name] = True

            kwh_this_hour = 0.0

            # Appliance energy
            for a in self.appliances:
                if running_now[a.name] and remaining_hours[a.name] > 0:
                    kwh_this_hour += a.power_kw
                    remaining_hours[a.name] -= 1
                    if remaining_hours[a.name] == 0:
                        running_now[a.name] = False

            # HVAC energy
            hvac_kwh = self.hvac.energy_use_for_hour(outside_temp, setpoint)
            kwh_this_hour += hvac_kwh

            cost_this_hour = kwh_this_hour * price
            total_kwh += kwh_this_hour
            total_cost += cost_this_hour

            self.hourly_usage.append(kwh_this_hour)
            self.hourly_costs.append(cost_this_hour)

        # Deadline violations: any appliance not finished by the end of the day
        for a in self.appliances:
            if remaining_hours[a.name] > 0:
                deadline_violations += 1

        self.month_to_date_kwh += total_kwh
        self.month_cost += total_cost

        return {
            "total_cost": total_cost,
            "total_kwh": total_kwh,
            "deadline_violations": deadline_violations,
            "comfort_violations": comfort_violations,
            "hourly_usage": self.hourly_usage,
            "hourly_costs": self.hourly_costs,
        }
