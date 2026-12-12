"""Daily diary logic: diet valid on a date, substitutions, meal status, warnings."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import today as _today
from ..models import Diet, MealLog, User, Weight
from .diet import diet_to_dict, fmt_num, qty_display


def effective_diet(db: Session, patient_id, d: date) -> Diet | None:
    q = (
        select(Diet)
        .where(Diet.patient_id == patient_id, Diet.status == "active")
        .order_by(Diet.start_date.desc().nullslast(), Diet.created_at.desc())
    )
    for diet in db.scalars(q):
        if (diet.start_date is None or diet.start_date <= d) and (
            diet.end_date is None or diet.end_date >= d
        ):
            return diet
    return None


def week_bounds(d: date):
    start = d - timedelta(days=d.weekday())
    return start, start + timedelta(days=6)


def _scale(item: dict, group: dict, member: dict) -> str:
    """Quantity of the substitute, scaled when the planned food has a quantity other than the reference."""
    if member["qty"] is None:
        return member["qty_text"]
    f = 1.0
    if item["qty"] and group["ref_qty"] and (item["unit"] or "").lower() == (group["ref_unit"] or "").lower():
        f = item["qty"] / group["ref_qty"]
    txt = f"{fmt_num(round(member['qty'] * f, 1))} {member['unit']}".strip()
    return f"{txt} {member['qty_text']}".strip() if member["qty_text"] else txt


def option_summary(opt: dict) -> str:
    head = " ".join(x for x in (opt.get("label"), f"({opt['course']})" if opt.get("course") else "") if x)
    body = ", ".join(
        f"{i['name']} {qty_display(i['qty'], i['unit'], i['qty_text'])}".strip() for i in opt["items"]
    )
    return f"{head}: {body}" if head else body


def resolve_meals(doc: dict) -> list[dict]:
    """Resolves "same as lunch" meals and computes the allowed substitutions of every food."""
    groups = {g["id"]: g for g in doc["groups"]}
    by_id = {m["id"]: m for m in doc["meals"]}
    out = []
    for m in doc["meals"]:
        opts = list(m["options"])
        inherited = False
        ref = by_id.get(m["same_as_meal_id"]) if m["same_as_meal_id"] else None
        if ref and ref["id"] != m["id"]:
            inherited = True
            opts = [dict(o, inherited=True) for o in ref["options"]] + opts
        res_opts = []
        for o in opts:
            items = []
            for it in o["items"]:
                g = groups.get(it["group_id"]) if it["group_id"] else None
                subs = []
                if g:
                    for mem in g["members"]:
                        subs.append(
                            {
                                "id": mem["id"],
                                "name": mem["name"],
                                "qty_text": _scale(it, g, mem),
                                "note": mem["note"],
                                "max_per_week": mem["max_per_week"],
                            }
                        )
                items.append(
                    {
                        **it,
                        "group": ({"id": g["id"], "name": g["name"], "note": g["note"]} if g else None),
                        "substitutes": subs,
                        "display": qty_display(it["qty"], it["unit"], it["qty_text"]),
                    }
                )
            res_opts.append({**o, "items": items, "summary": option_summary(o)})
        out.append({**m, "options": res_opts, "inherited": inherited})
    return out


def log_to_dict(ml: MealLog) -> dict:
    return {
        "id": str(ml.id),
        "status": ml.status,
        "option_id": str(ml.option_id) if ml.option_id else None,
        "option_label": ml.option_label,
        "substitutions": ml.substitutions or [],
        "extras": ml.extras or [],
        "adjustments": ml.adjustments or [],
        "free_text": ml.free_text,
        "note": ml.note,
        "meal_name": ml.meal_name,
        "updated_at": ml.updated_at.isoformat() if ml.updated_at else None,
    }


def week_usage(db: Session, patient_id, d: date) -> dict:
    """How many times each alternative / 'extra' item was used in the week of d (for the weekly limits)."""
    a, b = week_bounds(d)
    usage: dict[str, int] = {}
    for ml in db.scalars(
        select(MealLog).where(MealLog.patient_id == patient_id, MealLog.date >= a, MealLog.date <= b)
    ):
        if ml.status == "done" and ml.option_id:
            usage[str(ml.option_id)] = usage.get(str(ml.option_id), 0) + 1
        for e in ml.extras or []:
            usage[e.get("item_id", "")] = usage.get(e.get("item_id", ""), 0) + int(e.get("count", 1) or 1)
    return usage


def build_day(db: Session, patient: User, d: date) -> dict:
    diet = effective_diet(db, patient.id, d)
    logs = {
        str(ml.meal_id): ml
        for ml in db.scalars(select(MealLog).where(MealLog.patient_id == patient.id, MealLog.date == d))
    }
    w = db.scalar(select(Weight).where(Weight.patient_id == patient.id, Weight.date == d))
    res = {
        "date": d.isoformat(),
        "diet": None,
        "meals": [],
        "weight": float(w.kg) if w else None,
        "weight_note": w.note if w else "",
        "missing": 0,
        "orphan_logs": [],
    }
    used_ids = set()
    if diet:
        doc = diet_to_dict(db, diet)
        usage = week_usage(db, patient.id, d)
        res["diet"] = {"id": doc["id"], "name": doc["name"], "notes": doc["notes"]}
        for m in resolve_meals(doc):
            lg = logs.get(m["id"])
            used_ids.add(m["id"])
            for o in m["options"]:
                o["week_used"] = usage.get(o["id"], 0)
                for it in o["items"]:
                    it["week_used"] = usage.get(it["id"], 0)
            state = lg.status if lg else ("missing" if m["required"] else "open")
            if state == "missing":
                res["missing"] += 1
            res["meals"].append({**m, "log": log_to_dict(lg) if lg else None, "state": state})
    # logs of meals no longer in the diet (diet edited or deleted): they stay visible
    for mid, lg in logs.items():
        if mid not in used_ids:
            res["orphan_logs"].append(log_to_dict(lg))
    return res


def missing_days(db: Session, patient: User, until: date, window_days: int = 120) -> list[dict]:
    """Days (up to and including 'until') with required meals not confirmed."""
    diets = list(db.scalars(select(Diet).where(Diet.patient_id == patient.id, Diet.status == "active")))
    if not diets:
        return []
    created = patient.created_at.date() if patient.created_at else until
    first_diet = min((d.start_date or created) for d in diets)
    start = max(first_diet, until - timedelta(days=window_days))
    if start > until:
        return []
    docs = {}
    req_by_diet: dict[uuid.UUID, list[str]] = {}
    for dt in diets:
        doc = diet_to_dict(db, dt)
        docs[dt.id] = doc
        req_by_diet[dt.id] = [m["id"] for m in doc["meals"] if m["required"] and m["kind"] == "meal"]
    logged: dict[date, set] = {}
    for dte, mid in db.execute(
        select(MealLog.date, MealLog.meal_id).where(
            MealLog.patient_id == patient.id, MealLog.date >= start, MealLog.date <= until
        )
    ):
        logged.setdefault(dte, set()).add(str(mid))
    out = []
    ordered = sorted(diets, key=lambda x: (x.start_date or date.min, x.created_at), reverse=True)
    cur = start
    while cur <= until:
        dt = next(
            (
                x
                for x in ordered
                if (x.start_date or date.min) <= cur and (x.end_date is None or x.end_date >= cur)
            ),
            None,
        )
        if dt and req_by_diet[dt.id]:
            miss = [m for m in req_by_diet[dt.id] if m not in logged.get(cur, set())]
            if miss:
                out.append({"date": cur.isoformat(), "missing": len(miss), "total": len(req_by_diet[dt.id])})
        cur += timedelta(days=1)
    return out


def progress(db: Session, patient: User, a: date, b: date) -> dict:
    """Chart series and summary: weight, daily adherence, off-plan, skipped and missing meals."""
    weights = [
        {"date": w.date.isoformat(), "kg": float(w.kg), "note": w.note}
        for w in db.scalars(
            select(Weight)
            .where(Weight.patient_id == patient.id, Weight.date >= a, Weight.date <= b)
            .order_by(Weight.date)
        )
    ]
    diets = list(db.scalars(select(Diet).where(Diet.patient_id == patient.id, Diet.status == "active")))
    req = {}
    for dt in diets:
        doc = diet_to_dict(db, dt)
        req[dt.id] = [m["id"] for m in doc["meals"] if m["required"] and m["kind"] == "meal"]
    ordered = sorted(diets, key=lambda x: (x.start_date or date.min, x.created_at), reverse=True)
    logs: dict[date, list[MealLog]] = {}
    for ml in db.scalars(
        select(MealLog).where(MealLog.patient_id == patient.id, MealLog.date >= a, MealLog.date <= b)
    ):
        logs.setdefault(ml.date, []).append(ml)
    days, cur = [], a
    tot = {"done": 0, "off_plan": 0, "skipped": 0, "missing": 0, "required": 0, "subs": 0, "adjusted": 0}
    while cur <= b:
        dt = next(
            (
                x
                for x in ordered
                if (x.start_date or date.min) <= cur and (x.end_date is None or x.end_date >= cur)
            ),
            None,
        )
        rq = req[dt.id] if dt else []
        ls = logs.get(cur, [])
        done = sum(1 for ml in ls if ml.status == "done" and str(ml.meal_id) in rq)
        off = sum(1 for ml in ls if ml.status == "off_plan")
        sk = sum(1 for ml in ls if ml.status == "skipped")
        logged_req = {str(ml.meal_id) for ml in ls}
        miss = sum(1 for m in rq if m not in logged_req)
        subs = sum(len(ml.substitutions or []) for ml in ls)
        adj = sum(1 for ml in ls if ml.adjustments)
        if dt or ls:
            days.append(
                {
                    "date": cur.isoformat(),
                    "required": len(rq),
                    "done": done,
                    "off_plan": off,
                    "skipped": sk,
                    "missing": miss,
                    "subs": subs,
                    "adjusted": adj,
                    "adherence": round(100 * done / len(rq), 1) if rq else None,
                }
            )
        if dt and cur <= _today() + timedelta(days=1):
            tot["required"] += len(rq)
        tot["done"] += done
        tot["off_plan"] += off
        tot["skipped"] += sk
        tot["subs"] += subs
        tot["adjusted"] += adj
        cur += timedelta(days=1)
    tot["missing"] = sum(d["missing"] for d in days if d["date"] < _today().isoformat())
    ad = [d["adherence"] for d in days if d["adherence"] is not None and d["date"] <= _today().isoformat()]
    summary = {
        **tot,
        "avg_adherence": round(sum(ad) / len(ad), 1) if ad else None,
        "first_weight": weights[0]["kg"] if weights else None,
        "last_weight": weights[-1]["kg"] if weights else None,
        "delta_weight": round(weights[-1]["kg"] - weights[0]["kg"], 2) if len(weights) > 1 else None,
    }
    return {"weights": weights, "days": days, "summary": summary}
