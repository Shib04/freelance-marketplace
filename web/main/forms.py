"""Backend validation of the forms (Frontend validation is only a convenience)."""
import re
from datetime import date, datetime, time

from formatting import IRAN_TZ

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
MAX_MONEY = 999_999_999_999            # NUMERIC(14,2) holds up to ~10^12


def clean_text(value, max_len=None):
    value = (value or "").replace("\r\n", "\n").strip()
    return value[:max_len] if max_len else value


def parse_positive_int(raw, label, maximum, required=True):
    """Accepts Persian/Arabic digits and thousands separators. Rejects zero, negatives, junk."""
    text = (raw or "").translate(_DIGITS).replace(",", "").replace("٬", "").replace(" ", "")
    if not text:
        return None, (f"{label} را وارد کنید." if required else None)
    if text.startswith("-"):
        return None, f"{label} نمی‌تواند منفی باشد."
    if not re.fullmatch(r"\d+", text):
        return None, f"{label} باید یک عدد صحیح معتبر باشد."
    number = int(text)
    if number <= 0:
        return None, f"{label} باید بیشتر از صفر باشد."
    if number > maximum:
        return None, f"{label} بیش از حد بزرگ است."
    return number, None


def parse_id_list(raw_values, valid_ids):
    ids = []
    for raw in raw_values:
        if raw.isdigit() and int(raw) in valid_ids and int(raw) not in ids:
            ids.append(int(raw))
    return ids


def parse_project_form(form, valid_category_ids, valid_skill_ids, publish):
    """Returns (values_for_the_form, errors, cleaned). `cleaned` is None when there are errors."""
    values = {
        "title": clean_text(form.get("title"), 200),
        "description": clean_text(form.get("description"), 10000),
        "pricing_type": form.get("pricing_type", "fixed"),
        "budget": clean_text(form.get("budget"), 30),
        "deadline": clean_text(form.get("deadline"), 10),
        "category_ids": parse_id_list(form.getlist("categories"), valid_category_ids),
        "skill_ids": parse_id_list(form.getlist("skills"), valid_skill_ids),
    }
    errors = {}

    if len(values["title"]) < 5:
        errors["title"] = "عنوان پروژه باید حداقل ۵ کاراکتر باشد."
    if len(values["description"]) < 20:
        errors["description"] = "توضیحات پروژه باید حداقل ۲۰ کاراکتر باشد."
    if values["pricing_type"] not in ("fixed", "hourly"):
        errors["pricing_type"] = "نوع قیمت‌گذاری نامعتبر است."
        values["pricing_type"] = "fixed"

    label = "بودجهٔ پروژه" if values["pricing_type"] == "fixed" else "نرخ ساعتی"
    budget, err = parse_positive_int(values["budget"], label, MAX_MONEY)
    if err:
        errors["budget"] = err

    deadline = None
    if values["deadline"]:
        try:
            day = date.fromisoformat(values["deadline"])
            deadline = datetime.combine(day, time(23, 59), tzinfo=IRAN_TZ)
            if deadline <= datetime.now(IRAN_TZ):
                errors["deadline"] = "مهلت تحویل باید در آینده باشد."
        except ValueError:
            errors["deadline"] = "تاریخ مهلت معتبر نیست."

    if publish:
        if not values["category_ids"]:
            errors["categories"] = "برای انتشار، حداقل یک دسته‌بندی انتخاب کنید."
        if not values["skill_ids"]:
            errors["skills"] = "برای انتشار، حداقل یک مهارت انتخاب کنید."

    if errors:
        return values, errors, None
    cleaned = {"title": values["title"], "description": values["description"],
               "pricing_type": values["pricing_type"], "budget": budget, "deadline": deadline}
    return values, errors, cleaned


def parse_proposal_form(form, pricing_type):
    values = {
        "amount": clean_text(form.get("amount"), 30),
        "cover_letter": clean_text(form.get("cover_letter"), 5000),
        "estimated_days": clean_text(form.get("estimated_days"), 10),
        "estimated_hours": clean_text(form.get("estimated_hours"), 10),
    }
    errors = {}
    label = "مبلغ پیشنهادی" if pricing_type == "fixed" else "نرخ ساعتی پیشنهادی"
    amount, err = parse_positive_int(values["amount"], label, MAX_MONEY)
    if err:
        errors["amount"] = err
    if len(values["cover_letter"]) < 10:
        errors["cover_letter"] = "توضیحات پیشنهاد باید حداقل ۱۰ کاراکتر باشد."
    days, err = parse_positive_int(values["estimated_days"], "زمان تخمینی (روز)", 3650)
    if err:
        errors["estimated_days"] = err
    hours = None
    if pricing_type == "hourly":
        hours, err = parse_positive_int(values["estimated_hours"], "تعداد ساعات تخمینی", 100000, required=False)
        if err:
            errors["estimated_hours"] = err
    if errors:
        return values, errors, None
    return values, errors, {"amount": amount, "cover_letter": values["cover_letter"],
                            "days": days, "hours": hours}


def parse_profile_form(form, valid_skill_ids):
    values = {
        "first_name": clean_text(form.get("first_name"), 100),
        "last_name": clean_text(form.get("last_name"), 100),
        "headline": clean_text(form.get("headline"), 150),
        "bio": clean_text(form.get("bio"), 2000),
        "skill_ids": parse_id_list(form.getlist("skills"), valid_skill_ids),
    }
    errors = {}
    if not values["first_name"]:
        errors["first_name"] = "نام را وارد کنید."
    if not values["last_name"]:
        errors["last_name"] = "نام خانوادگی را وارد کنید."
    return values, errors
