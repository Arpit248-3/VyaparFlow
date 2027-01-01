"""Calendar-day and calendar-week scheduling for frozen recipe batches."""

from collections import Counter
from datetime import timedelta

from .db import ProductionWork


def monday(day):
    return day - timedelta(days=day.weekday())


def plan_work(basket, offers, pickup, days, slots=(), validate=None):
    start = days[0]["date"]
    daily = {slot["date"]: slot["free"] for slot in days}
    weekly = {slot["week_start"]: slot["week_free"] for slot in days}
    work, batches = [], []
    for index, (dish, original_pickup, lead_days) in enumerate(offers):
        retained = pickup == original_pickup
        if not retained and (pickup - start).days < lead_days:
            return (
                [],
                f"{dish['name']} requires {lead_days} days of booking notice.",
            )
        for stage, units in (
            ("finish", dish["time_units"] - dish["prep_units"]),
            ("prep", dish["prep_units"]),
        ):
            if not units:
                continue
            task = {
                "dish_id": dish["id"],
                "batch_index": index,
                "stage": stage,
                "units": units * dish["quantity"],
                "materials": {
                    str(row["ingredient_id"]): row["amount"] * dish["quantity"]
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
                if retained:
                    options = [
                        day for day in options if day.isoformat() == dish["prep_date"]
                    ]
                if not options:
                    return (
                        [],
                        "Too little notice for the required preparation interval.",
                    )
                batches.append((options, task))
    # Keep finishing for one pickup together. Prep still uses the day/week budgets.
    windows = [slot for slot in slots if slot["production_date"] == pickup]
    preferred = basket.slot_id if pickup == basket.pickup_date else None
    if windows or preferred:
        finish_units = sum(task["units"] for task in work)
        window = next(
            (
                slot
                for slot in windows
                if slot["free"] >= finish_units
                and (preferred is None or slot["id"] == preferred)
            ),
            None,
        )
        if not window:
            return [], "No matching finishing slot has enough capacity."
        for task in work:
            task["slot_id"] = window["id"]
            task["start_hour"] = window["start_hour"]
            task["end_hour"] = window["end_hour"]

    # Place constrained batches first. Try the latest valid day, backtracking if
    # it leaves a later batch without a day. A line's prep batch stays together.
    if len(batches) > 400:
        return [], "Too many prep batches. Split the request."
    batches.sort(key=lambda pair: (len(pair[0]), -pair[1]["units"]))
    failed = set()
    budget = 20000

    def assign(index):
        if index == len(batches):
            return True
        # With incoming deliveries, equal workload can mean different dated ingredients.
        allocation = tuple(task["production_date"] for task in work) if validate else ()
        state = (index, tuple(daily.values()), allocation)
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
            if (not validate or not validate(work)) and assign(index + 1):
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


def material_balances(work, inventory, days, incoming_by_day=None):
    incoming = incoming_by_day or {}
    demand = Counter()
    for task in work:
        for item, amount in task["materials"].items():
            demand[task["production_date"], int(item)] += amount
    for stock in inventory:
        item = stock["id"]
        balance = stock["on_hand"] - stock["overdue"]
        for slot, held in zip(days, stock["days"], strict=True):
            day = slot["date"]
            balance += incoming.get((day, item), 0)
            balance -= held + demand[day, item]
            yield stock, day, balance


def check_materials(work, inventory, days, incoming_by_day=None):
    for stock, day, balance in material_balances(
        work, inventory, days, incoming_by_day
    ):
        if balance < 0:
            return f"{stock['name']} is short by {-balance} {stock['unit']} on {day}."
    return None


def work_view(task: ProductionWork):
    return {
        "dish_id": task.dish_id,
        "stage": task.stage,
        "date": task.production_date,
        "units": task.units,
        "complete": task.complete,
        "slot_id": task.slot_id,
        "start_hour": task.slot.start_hour if task.slot else None,
        "end_hour": task.slot.end_hour if task.slot else None,
    }
