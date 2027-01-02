"""Dynamic catalogue BOM details, management and Customer CRM backed by live DB."""

from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.inventory import lock_workspace, stock_rows
from backend.models import Action, Customer, Order, Product, Recipe, Thread, Turn
from backend.orders import Db, Shop, frozen_items, protect_write, stock

catalogue_crm_router = APIRouter(prefix="/api", dependencies=[Depends(protect_write)])


def infer_category(product: Product) -> str:
    if product.category and product.category != "General":
        return product.category
    lower = f"{product.sku} {product.name}".casefold()
    if "cupcake" in lower:
        return "Cupcakes"
    if "cake" in lower:
        return "Cakes"
    if "brownie" in lower:
        return "Brownies"
    if "cookie" in lower:
        return "Cookies"
    return "Breads & Gift Boxes"


def build_allergen_matrix(
    product: Product, ingredient_names: list[str]
) -> dict[str, object]:
    if product.allergen_matrix_json:
        return product.allergen_matrix_json
    lower_ings = {name.casefold() for name in ingredient_names}
    # This description applies to the fictional bakery's original recipes only.
    from backend.orders import CATALOGUE, EXTRA

    eggless = bool(ingredient_names) and any(
        product.sku == sku and product.name == name for sku, name, _ in CATALOGUE + EXTRA
    )
    verified: list[str] = ["100% Eggless bakery recipe"] if eggless else []
    if "flour" in lower_ings:
        verified.append("Contains Wheat / Gluten (recipe ingredient)")
    if any(k in lower_ings for k in ("butter", "cream", "milk")):
        verified.append("Contains Dairy (recipe ingredient)")
    if any(k in lower_ings for k in ("cocoa", "chocolate")):
        verified.append("Contains Cocoa / Chocolate")
    if "walnut" in lower_ings or "walnut" in product.name.casefold():
        verified.append("Contains Tree Nuts (Walnuts)")
    if not ingredient_names:
        verified = ["Recipe BOM not yet linked — verify ingredients directly"]
    return {
        "eggless_recipe": eggless,
        "verified_from_recipe": verified,
        "owner_confirmation_required": [
            "Zero cross-contact guarantee (shared ovens and tins)",
            "Certified vegan / sugar-free / allergen-isolated preparation",
        ],
    }


def _default_description(product: Product, category: str) -> str:
    if product.description.strip():
        return product.description.strip()
    if category == "Cakes":
        return f"Freshly baked artisanal {product.name.lower()} handcrafted to order for Bengaluru pickups."
    if category == "Cupcakes":
        return f"Single-serve {product.name.lower()} piped fresh in small batches before pickup."
    if category == "Brownies":
        return f"Rich fudge-baked {product.name.lower()} sliced to order from fresh bakery trays."
    return f"Made-to-order {product.name.lower()} prepared cleanly from live bakery stock."


def _default_variants(product: Product, category: str) -> list[dict]:
    if product.variants_json:
        return product.variants_json
    if category == "Cakes" and "1.5" not in product.name:
        return [{"label": "Standard (1 kg)", "price_paise": product.price_paise}]
    if "1.5" in product.name:
        return [{"label": "1.5 kg Celebration", "price_paise": product.price_paise}]
    return [{"label": "Per unit / pack", "price_paise": product.price_paise}]


def _default_customizations(category: str) -> list[str]:
    if category == "Cakes":
        return ["Custom inscription plaque", "Eggless signature finish", "Gift box ribbon"]
    return ["Gift message card", "Separate box packing"]


def build_catalogue_view(
    db: Session, shop: str, stock_snapshot: list[dict]
) -> tuple[list[dict], dict]:
    products = list(
        db.scalars(
            select(Product).where(Product.workspace_id == shop).order_by(Product.name)
        )
    )
    available = {row["name"]: row["available"] for row in stock_snapshot}
    units_by_name = {row["name"]: row["unit"] for row in stock_snapshot}
    recipe_limits: dict[str, int] = {}
    ingredients: dict[str, list[dict]] = {}
    bottleneck_by_sku: dict[str, list[str]] = {}
    per_ing_makeable: dict[str, list[tuple[str, int]]] = {}

    for recipe in db.scalars(select(Recipe).where(Recipe.workspace_id == shop)):
        ingredients.setdefault(recipe.sku, []).append(
            {
                "name": recipe.ingredient,
                "amount": recipe.amount,
                "unit": units_by_name.get(recipe.ingredient),
            }
        )
        units = available.get(recipe.ingredient, 0) // recipe.amount
        per_ing_makeable.setdefault(recipe.sku, []).append((recipe.ingredient, units))
        recipe_limits[recipe.sku] = min(units, recipe_limits.get(recipe.sku, units))

    for sku, pairs in per_ing_makeable.items():
        low = min(u for _, u in pairs)
        bottleneck_by_sku[sku] = sorted(ing for ing, u in pairs if u == low)

    rows = []
    for p in products:
        ing_list = ingredients.get(p.sku, [])
        category = infer_category(p)
        makeable = recipe_limits.get(p.sku)
        rows.append(
            {
                "sku": p.sku,
                "name": p.name,
                "price_paise": p.price_paise,
                "available_units": makeable,
                "ingredients": ing_list,
                "category": category,
                "description": _default_description(p, category),
                "lead_time_hours": p.lead_time_hours if p.lead_time_hours is not None else (24 if category == "Cakes" else 12),
                "prep_notes": p.prep_notes
                or ("Chill 2 hours before boxed collection." if category == "Cakes" else "Bake fresh 4 hours before IST pickup."),
                "variants": _default_variants(p, category),
                "allergen_matrix": build_allergen_matrix(
                    p, [row["name"] for row in ing_list]
                ),
                "customization_options": p.customization_options_json
                or _default_customizations(category),
                "active": bool(p.active),
                "bottleneck_ingredients": bottleneck_by_sku.get(p.sku, []),
            }
        )

    active_rows = [r for r in rows if r["active"]]
    summary = {
        "active_skus": len(active_rows),
        "total_skus": len(rows),
        "makeable_now": sum(
            1 for r in active_rows if (r["available_units"] or 0) > 0
        ),
        "low_or_blocked_skus": sum(
            1 for r in active_rows if (r["available_units"] or 0) == 0
        ),
        "average_price_paise": (
            round(sum(r["price_paise"] for r in active_rows) / len(active_rows))
            if active_rows
            else 0
        ),
    }
    return rows, summary


@catalogue_crm_router.get("/catalogue/{sku}/details")
def get_catalogue_details(sku: str, db: Db, shop: Shop):
    product = db.get(Product, (shop, sku))
    if not product:
        raise HTTPException(404, "Catalogue item not found.")

    stock_snapshot = stock(db, shop)
    stock_map = {row["name"]: row for row in stock_snapshot}

    consumed_by_ing: dict[str, int] = {}
    for action in db.scalars(
        select(Action).where(Action.workspace_id == shop, Action.kind == "prepare")
    ):
        for item in (action.outcome or {}).get("consumed", []):
            ing = item.get("ingredient")
            if isinstance(ing, str):
                consumed_by_ing[ing] = consumed_by_ing.get(ing, 0) + int(
                    item.get("amount") or 0
                )

    recipes = list(
        db.scalars(
            select(Recipe).where(Recipe.workspace_id == shop, Recipe.sku == sku)
        )
    )
    bom = []
    max_units = None
    for r in recipes:
        s = stock_map.get(r.ingredient)
        available_amt = int(s["available"]) if s else 0
        reserved_amt = int(s["reserved"]) if s else 0
        on_hand_amt = int(s["on_hand"]) if s else 0
        can_make = available_amt // r.amount if r.amount > 0 else 0
        max_units = can_make if max_units is None else min(max_units, can_make)
        bom.append(
            {
                "ingredient": r.ingredient,
                "required_per_unit": r.amount,
                "unit": s["unit"] if s else "",
                "available": available_amt,
                "reserved": reserved_amt,
                "on_hand": on_hand_amt,
                "consumed_total": consumed_by_ing.get(r.ingredient, 0),
                "max_units_from_ingredient": can_make,
                "low_stock": bool(s["low_stock"]) if s else False,
                "is_bottleneck": False,
            }
        )
    for row in bom:
        row["is_bottleneck"] = (
            max_units is not None and row["max_units_from_ingredient"] == max_units
        )

    confirmed_orders = 0
    total_units_sold = 0
    revenue_paise = 0
    last_pickup: str | None = None
    for order in db.scalars(
        select(Order)
        .where(Order.workspace_id == shop, Order.stage != "cancelled")
        .order_by(Order.pickup.desc())
    ):
        lines = frozen_items(db, order)
        matched = [line for line in lines if line["sku"] == sku]
        if matched:
            confirmed_orders += 1
            for line in matched:
                total_units_sold += int(line["quantity"])
                revenue_paise += int(line["quantity"]) * int(line["unit_paise"])
            if last_pickup is None:
                last_pickup = order.pickup

    category = infer_category(product)
    return {
        "sku": product.sku,
        "name": product.name,
        "price_paise": product.price_paise,
        "category": category,
        "description": _default_description(product, category),
        "lead_time_hours": product.lead_time_hours
        if product.lead_time_hours is not None
        else (24 if category == "Cakes" else 12),
        "prep_notes": product.prep_notes
        or ("Chill 2 hours before boxed collection." if category == "Cakes" else "Bake fresh 4 hours before IST pickup."),
        "variants": _default_variants(product, category),
        "customization_options": product.customization_options_json
        or _default_customizations(category),
        "active": bool(product.active),
        "max_makeable_units": max_units,
        "bottleneck_ingredients": [b["ingredient"] for b in bom if b["is_bottleneck"]],
        "bom": bom,
        "unit_ingredient_cost_paise": None,
        "allergen_matrix": build_allergen_matrix(
            product, [b["ingredient"] for b in bom]
        ),
        "order_history": {
            "confirmed_orders_count": confirmed_orders,
            "total_units_sold": total_units_sold,
            "revenue_paise": revenue_paise,
            "last_ordered_at": last_pickup,
        },
    }


class CataloguePatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    price_paise: int | None = Field(default=None, ge=100, le=100000000)
    category: str | None = Field(default=None, min_length=1, max_length=40)
    description: str | None = Field(default=None, max_length=400)
    lead_time_hours: int | None = Field(default=None, ge=0, le=720)
    prep_notes: str | None = Field(default=None, max_length=300)
    active: bool | None = None


class RecipeLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    ingredient: str = Field(min_length=1, max_length=32)
    amount: int = Field(ge=1, le=100000)


class CatalogueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sku: str = Field(min_length=2, max_length=24, pattern=r"^[a-z0-9][a-z0-9-]{1,23}$")
    name: str = Field(min_length=1, max_length=80)
    price_paise: int = Field(ge=100, le=100000000)
    category: str = Field(default="General", min_length=1, max_length=40)
    description: str = Field(default="", max_length=400)
    lead_time_hours: int = Field(default=12, ge=0, le=720)
    prep_notes: str = Field(default="", max_length=300)
    recipes: list[RecipeLineInput] = Field(default_factory=list, max_length=12)


@catalogue_crm_router.patch("/catalogue/{sku}")
def update_catalogue_item(sku: str, payload: CataloguePatch, db: Db, shop: Shop):
    lock_workspace(db, shop)
    product = db.get(Product, (shop, sku))
    if not product:
        raise HTTPException(404, "Catalogue item not found.")
    for field in (
        "name",
        "price_paise",
        "category",
        "description",
        "lead_time_hours",
        "prep_notes",
        "active",
    ):
        value = getattr(payload, field)
        if value is not None:
            setattr(product, field, value)
    db.commit()
    return get_catalogue_details(sku, db, shop)


@catalogue_crm_router.post("/catalogue", status_code=201)
def create_catalogue_item(payload: CatalogueCreate, db: Db, shop: Shop):
    lock_workspace(db, shop)
    if db.get(Product, (shop, payload.sku)):
        raise HTTPException(409, f"SKU '{payload.sku}' already exists.")
    ing_rows = stock_rows(db, shop)
    for line in payload.recipes:
        if line.ingredient not in ing_rows:
            raise HTTPException(422, f"Unknown stock ingredient '{line.ingredient}'.")
    product = Product(
        workspace_id=shop,
        sku=payload.sku,
        name=payload.name,
        price_paise=payload.price_paise,
        category=payload.category,
        description=payload.description,
        lead_time_hours=payload.lead_time_hours,
        prep_notes=payload.prep_notes,
        active=True,
    )
    db.add(product)
    for line in payload.recipes:
        db.add(
            Recipe(
                workspace_id=shop,
                sku=payload.sku,
                ingredient=line.ingredient,
                amount=line.amount,
            )
        )
    db.commit()
    return get_catalogue_details(payload.sku, db, shop)


class CustomerInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=24)
    dietary_notes: str = Field(default="", max_length=250)
    allergen_notes: str = Field(default="", max_length=250)


class CustomerPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=24)
    dietary_notes: str | None = Field(default=None, max_length=250)
    allergen_notes: str | None = Field(default=None, max_length=250)


def _serialize_customer_row(row: Customer) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "phone_normalized": row.phone_normalized,
        "dietary_notes": row.dietary_notes,
        "allergen_notes": row.allergen_notes,
        "persisted_profile": True,
    }


@catalogue_crm_router.get("/customers")
def list_customers(db: Db, shop: Shop, limit: int = 100, offset: int = 0):
    from backend import finance

    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    customers = list(
        db.scalars(
            select(Customer)
            .where(Customer.workspace_id == shop)
            .order_by(Customer.name)
        )
    )
    threads = list(
        db.scalars(
            select(Thread).where(Thread.workspace_id == shop).order_by(Thread.customer)
        )
    )
    orders_rows = db.execute(
        select(Order, Turn.thread_id)
        .join(Turn, Turn.proposal_id == Order.proposal_id)
        .where(Order.workspace_id == shop)
    ).all()
    all_orders = [o for o, _ in orders_rows]
    balances = finance.accounts(db, shop, all_orders)

    by_name: dict[str, dict] = {}
    for c in customers:
        key = c.name.casefold()
        by_name[key] = {
            "id": c.id,
            "name": c.name,
            "phone_normalized": c.phone_normalized,
            "external_id": c.external_id,
            "dietary_notes": c.dietary_notes,
            "allergen_notes": c.allergen_notes,
            "orders_count": 0,
            "active_orders_count": 0,
            "lifetime_spend_paise": 0,
            "outstanding_paise": 0,
            "thread_ids": [],
            "persisted_profile": True,
        }
    for t in threads:
        key = t.customer.casefold()
        entry = by_name.setdefault(
            key,
            {
                "id": t.id,
                "name": t.customer,
                "phone_normalized": None,
                "external_id": None,
                "dietary_notes": "",
                "allergen_notes": "",
                "orders_count": 0,
                "active_orders_count": 0,
                "lifetime_spend_paise": 0,
                "outstanding_paise": 0,
                "thread_ids": [],
                "persisted_profile": False,
            },
        )
        entry["thread_ids"].append(t.id)
    thread_to_name = {t.id: t.customer.casefold() for t in threads}
    for order, tid in orders_rows:
        key = thread_to_name.get(tid) or order.customer.casefold()
        entry = by_name.get(key)
        if not entry:
            continue
        if order.stage != "cancelled":
            entry["orders_count"] += 1
            entry["lifetime_spend_paise"] += order.total_paise
        if order.stage not in ("cancelled", "fulfilled"):
            entry["active_orders_count"] += 1
        entry["outstanding_paise"] += balances[order.id]["outstanding_paise"]

    items = sorted(by_name.values(), key=lambda x: x["name"].casefold())
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "limit": limit,
        "offset": offset,
    }


@catalogue_crm_router.post("/customers", status_code=201)
def create_customer(payload: CustomerInput, db: Db, shop: Shop):
    from backend.whatsapp import normalize_indian_phone

    lock_workspace(db, shop)
    phone_norm = normalize_indian_phone(payload.phone) if payload.phone else None
    row = Customer(
        id=str(uuid4()),
        workspace_id=shop,
        name=payload.name,
        phone_normalized=phone_norm,
        dietary_notes=payload.dietary_notes,
        allergen_notes=payload.allergen_notes,
    )
    db.add(row)
    db.commit()
    return _serialize_customer_row(row)


@catalogue_crm_router.patch("/customers/{customer_id}")
def update_customer(
    customer_id: str, payload: CustomerPatch, db: Db, shop: Shop
):
    from backend.whatsapp import normalize_indian_phone

    lock_workspace(db, shop)
    row = db.scalar(
        select(Customer).where(
            Customer.workspace_id == shop, Customer.id == customer_id
        )
    )
    if not row:
        thread = db.scalar(
            select(Thread).where(Thread.workspace_id == shop, Thread.id == customer_id)
        )
        if not thread:
            raise HTTPException(404, "Customer profile not found.")
        row = Customer(
            id=str(uuid4()),
            workspace_id=shop,
            name=payload.name or thread.customer,
            phone_normalized=normalize_indian_phone(payload.phone) if payload.phone else None,
            dietary_notes=payload.dietary_notes or "",
            allergen_notes=payload.allergen_notes or "",
        )
        db.add(row)
        db.commit()
        return _serialize_customer_row(row)
    if payload.name is not None:
        row.name = payload.name
    if payload.phone is not None:
        row.phone_normalized = normalize_indian_phone(payload.phone)
    if payload.dietary_notes is not None:
        row.dietary_notes = payload.dietary_notes
    if payload.allergen_notes is not None:
        row.allergen_notes = payload.allergen_notes
    db.commit()
    return _serialize_customer_row(row)
