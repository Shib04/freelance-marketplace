"""Display helpers used by the templates: Persian digits, Jalali (Shamsi) dates, money, labels."""
from datetime import datetime, timedelta, timezone

IRAN_TZ = timezone(timedelta(hours=3, minutes=30))     # Iran has no daylight saving time since 2022
_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

STATUS_LABELS = {
    "draft": "پیش‌نویس", "open": "باز", "in_progress": "در حال انجام",
    "submitted": "تحویل‌داده‌شده", "revision_requested": "نیازمند اصلاح",
    "completed": "تکمیل‌شده", "cancelled": "لغوشده",
}
SUBMISSION_LABELS = {"submitted": "در انتظار بررسی", "approved": "تأییدشده", "revision_requested": "نیازمند اصلاح"}
PROPOSAL_LABELS = {
    "pending": "در انتظار بررسی", "accepted": "پذیرفته‌شده",
    "rejected": "ردشده", "withdrawn": "پس‌گرفته‌شده",
}
PRICING_LABELS = {"fixed": "قیمت ثابت", "hourly": "ساعتی"}


def fa_num(value):
    return str(value).translate(_FA)


def gregorian_to_jalali(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy, gy = 979, gy - 1600
    else:
        jy, gy = 0, gy - 621
    gy2 = gy + 1 if gm > 2 else gy
    days = (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100) + ((gy2 + 399) // 400) - 80 + gd + g_d_m[gm - 1]
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days // 31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd


def fa_date(value, with_time=False):
    if not value:
        return "—"
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(IRAN_TZ)
    jy, jm, jd = gregorian_to_jalali(value.year, value.month, value.day)
    text = f"{jy:04d}/{jm:02d}/{jd:02d}"
    if with_time and isinstance(value, datetime):
        text += f" {value.hour:02d}:{value.minute:02d}"
    return fa_num(text)


def money(value):
    if value is None:
        return "—"
    return fa_num(f"{int(value):,}".replace(",", "٬"))


def status_label(value):
    return STATUS_LABELS.get(value, value)


def proposal_label(value):
    return PROPOSAL_LABELS.get(value, value)


def pricing_label(value):
    return PRICING_LABELS.get(value, value)


def submission_label(value):
    return SUBMISSION_LABELS.get(value, value)


def stars(value):
    """4.3 -> ★★★★☆"""
    n = max(0, min(5, round(float(value or 0))))
    return "★" * n + "☆" * (5 - n)


def rating_text(value):
    return fa_num(f"{float(value):.1f}") if value is not None else "—"


def register(app):
    app.jinja_env.filters.update(fa_num=fa_num, fa_date=fa_date, money=money,
                                 status_label=status_label, proposal_label=proposal_label,
                                 pricing_label=pricing_label, submission_label=submission_label,
                                 stars=stars, rating_text=rating_text)
