"""Calendar-day and calendar-week scheduling for frozen recipe batches."""

from collections import Counter
from datetime import timedelta

from .db import ProductionWork


def monday(day):
    return day - timedelta(days=day.weekday())


def plan_work(basket, dishes, pickup, days):
    start = days[0]["date"]
    daily = {slot["date"]: slot["free"] for slot in days}
    weekly = {slot["week_start"]: slot["week_free"] for slot in days}
    work, batches = [], []
    for line in basket.items:
        dish = dishes[line.dish_id]
        if (pickup - start).days < dish["lead_days"]:
            return (
                [],
                f"{dish['name']} requires {dish['lead_days']} days of booking notice.",
            )
        for stage, units in (
            ("finish", dish["time_units"] - dish["prep_units"]),
            ("prep", dish["prep_units"]),
        ):
            if not units:
                continue
            task = {
                "dish_id": line.dish_id,
                "stage": stage,
                "units": units * line.quantity,
                "materials": {
                    str(row["ingredient_id"]): row["amount"] * line.quantity
                    for row in dish["recipe"]
                    if row["stage"] == stage
                },
            }
            if stage == "finish":
                task["production_date"] = pickup
                daily[pickup] -= task["units"]
                weekly[monday(pickup)] -= task["units"]
                if daily[pickup] < 0:
                    return (
                        [],
                        "Finishing work exceeds the pickup day's remaining capacity.",
                    )
                if weekly[monday(pickup)] < 0:
                    return [], "Finishing work exceeds the remaining weekly quota."
                work.append(task)
            else:
                options = [
                    pickup - timedelta(days=n)
                    for n in range(dish["lag_days"], dish["advance_days"] + 1)
                    if pickup - timedelta(days=n) >= start
                ]
                if not options:
                    return (
                        [],
                        "Too little notice for the required preparation interval.",
                    )
                batches.append((options, task))
    # Place constrained batches first. Try the latest valid day, backtracking if
    # it leaves a later batch without a day. A line's prep batch stays together.
    batches.sort(key=lambda pair: (len(pair[0]), -pair[1]["units"]))
    failed = set()
    budget = 20000

    def assign(index):
        if index == len(batches):
            return True
        state = (index, tuple(daily.values()))
        if state in failed or len(failed) >= budget:
            return False
        options, task = batches[index]
        cost = task["units"]
        for day in options:
            week = monday(day)
            if cost > daily[day] or cost > weekly[week]:
                continue
            daily[day] -= cost
            weekly[week] -= cost
            work.append({**task, "production_date": day})
            if assign(index + 1):
                return True
            work.pop()
            weekly[week] += cost
            daily[day] += cost
        failed.add(state)
        return False

    if not assign(0):
        if len(failed) >= budget:
            return (
                [],
                "Planning limit reached. Split the request or choose another date.",
            )
        return (
            [],
            "No prep schedule fits the daily limits, weekly quotas and required lag.",
        )
    return sorted(
        work, key=lambda item: (item["production_date"], item["stage"] == "finish")
    ), None


def check_materials(work, inventory, days):
    demand = Counter()
    for task in work:
        for item, amount in task["materials"].items():
            demand[task["production_date"], int(item)] += amount
    for stock in inventory:
        balance = stock["on_hand"] - stock["overdue"]
        for slot, held in zip(days, stock["days"], strict=True):
            day = slot["date"]
            balance -= held + demand[day, stock["id"]]
            if balance < 0:
                return (
                    f"{stock['name']} is short by {-balance} {stock['unit']} on {day}."
                )
    return None


def work_view(task: ProductionWork):
    return {
        "dish_id": task.dish_id,
        "stage": task.stage,
        "date": task.production_date,
        "units": task.units,
        "complete": task.complete,
    }
