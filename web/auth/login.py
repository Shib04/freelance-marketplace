"""Login page, logout.

Rate limiting (HTTP 429 Too Many Requests):
  * per e-mail : MAX_FAILED_LOGINS wrong passwords -> locked for LOCKOUT_MINUTES
  * per IP     : LOGIN_IP_LIMIT login attempts in LOGIN_IP_WINDOW_MINUTES minutes
"""
import math
import os

from flask import (flash, g, make_response, redirect, render_template, request,
                   session, url_for)

import db
from security import (DUMMY_HASH, is_safe_next, validate_email, verify_password)

from . import bp

GENERIC_LOGIN_ERROR = "ایمیل یا رمز عبور نادرست است."  # never says which one is wrong


def _int_env(name, default):
    try:
        return max(1, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def _limits():
    return (_int_env("MAX_FAILED_LOGINS", 5), _int_env("LOCKOUT_MINUTES", 5),
            _int_env("FAILURE_WINDOW_MINUTES", 15))


def _too_many_attempts(email, next_url, seconds, message=None):
    """HTTP 429 page + Retry-After header (seconds until the limit ends)."""
    minutes = max(1, math.ceil(seconds / 60))
    message = message or ("تعداد تلاش‌های ناموفق ورود بیش از حد مجاز بود. به‌دلیل امنیتی، ورود شما تا "
                          f"{minutes} دقیقهٔ دیگر مسدود است.")
    resp = make_response(render_template("login.html", email=email, error=message, next_url=next_url), 429)
    resp.headers["Retry-After"] = str(seconds)
    return resp


@bp.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.values.get("next", "")
    if not is_safe_next(next_url):
        next_url = ""
    if g.user:
        return redirect(next_url or url_for("main.project_list"))

    email = ""
    error = None
    status = 200

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            error, status = "ایمیل و رمز عبور را وارد کنید.", 400
        elif validate_email(email):
            error, status = "ایمیل واردشده معتبر نیست.", 400
        else:
            max_failed, lock_minutes, window_minutes = _limits()

            # 0) Too many login requests from this IP address?
            ip_wait = db.rate_limit_hit("login_ip", request.remote_addr or "unknown",
                                        _int_env("LOGIN_IP_LIMIT", 30), _int_env("LOGIN_IP_WINDOW_MINUTES", 5))
            if ip_wait > 0:
                return _too_many_attempts(email, next_url, ip_wait,
                                          "تعداد درخواست‌های ورود از این دستگاه بیش از حد مجاز است. "
                                          "چند دقیقه بعد دوباره تلاش کنید.")

            # 1) Locked? Refuse BEFORE looking at the password (even a correct one is refused).
            locked_for = db.get_login_lock_seconds(email)
            if locked_for > 0:
                return _too_many_attempts(email, next_url, locked_for)

            user = db.find_user_by_email(email)
            # Always verify (against a dummy hash if the user is unknown) -> same timing.
            password_ok = verify_password(user["password_hash"] if user else DUMMY_HASH, password)
            if user is None or not password_ok:
                # 2) Count the failure. Unknown e-mails are counted too (no account enumeration).
                locked_for = db.record_failed_login(email, max_failed, lock_minutes, window_minutes)
                if locked_for > 0:
                    return _too_many_attempts(email, next_url, locked_for)
                error, status = GENERIC_LOGIN_ERROR, 401
            elif user["status"] != "active":
                # Only reached with the CORRECT password, so nothing is leaked.
                error, status = "این حساب کاربری فعال نیست. با پشتیبانی تماس بگیرید.", 403
            else:
                db.clear_login_failures(email)   # success -> counter back to zero
                session.clear()                  # new session on every login (prevents fixation)
                session["user_id"] = user["id"]
                session.permanent = True
                return redirect(next_url or url_for("main.project_list"))

    return render_template("login.html", email=email, error=error, next_url=next_url), status


@bp.route("/welcome")
def welcome():
    """The old temporary page is gone: the real home page of the platform is the project list."""
    return redirect(url_for("main.project_list"))


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("از حساب کاربری خارج شدید.", "success")
    return redirect(url_for("auth.login"))
