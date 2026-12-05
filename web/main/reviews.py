"""Ratings and feedback (after completion) + public profile with received reviews."""
from flask import abort, flash, g, redirect, render_template, request, url_for

import data
import workspace_data as wd
from security import login_required, regular_user_required

from . import bp


@bp.route("/projects/<int:project_id>/review", methods=["GET", "POST"])
@regular_user_required
def review_new(project_id):
    uid = g.user["id"]
    try:
        ctx, role = wd.get_workspace(uid, project_id)          # only the two parties
    except data.RuleError as exc:
        abort(exc.status)
    if ctx["status"] != "completed":
        flash("ثبت امتیاز فقط بعد از تکمیل پروژه ممکن است.", "error")
        return redirect(url_for("main.workspace", project_id=project_id))
    if any(r["reviewer_id"] == uid for r in wd.get_project_reviews(project_id)):
        flash("شما قبلاً برای این پروژه نظر ثبت کرده‌اید.", "error")
        return redirect(url_for("main.workspace", project_id=project_id))
    other_id = ctx["freelancer_id"] if role == "employer" else ctx["employer_id"]
    other_name = (f"{ctx['freelancer_first']} {ctx['freelancer_last']}" if role == "employer"
                  else f"{ctx['employer_first']} {ctx['employer_last']}")
    values, errors = {"rating": "", "comment": ""}, {}
    if request.method == "POST":
        raw = request.form.get("rating", "")
        values = {"rating": raw, "comment": request.form.get("comment", "").strip()[:1000]}
        if raw not in ("1", "2", "3", "4", "5"):
            errors["rating"] = "یک امتیاز بین ۱ تا ۵ انتخاب کنید."
        if not errors:
            try:
                wd.create_review(uid, project_id, int(raw), values["comment"] or None)
                flash("نظر و امتیاز شما ثبت شد. سپاسگزاریم!", "success")
                return redirect(url_for("main.workspace", project_id=project_id))
            except data.RuleError as exc:
                if exc.status in (403, 404):
                    abort(exc.status)
                flash(exc.message, "error")
                return redirect(url_for("main.workspace", project_id=project_id))
        flash("لطفاً خطاهای فرم را اصلاح کنید.", "error")
        return render_template("review_form.html", ctx=ctx, other_name=other_name, other_id=other_id,
                               values=values, errors=errors), 400
    return render_template("review_form.html", ctx=ctx, other_name=other_name, other_id=other_id,
                           values=values, errors=errors)


@bp.route("/users/<int:user_id>")
@login_required
def user_profile(user_id):
    person = wd.get_public_profile(user_id)
    if person is None:
        abort(404)
    return render_template("user_profile.html", person=person, reviews=wd.get_reviews_received(user_id))
