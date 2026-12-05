"""User profile: view and edit (name, headline, bio, skills)."""
from flask import abort, flash, g, redirect, render_template, request, url_for

import data
import workspace_data as wd
from security import login_required

from . import bp
from .forms import parse_profile_form


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if g.user["is_admin"]:
        abort(403)                                    # admin accounts have no user profile
    skills = data.list_skills()
    current = data.get_profile(g.user["id"])
    summary = wd.get_public_profile(g.user["id"])
    reviews = wd.get_reviews_received(g.user["id"])
    errors = {}
    values = {"first_name": current["first_name"], "last_name": current["last_name"],
              "headline": current["headline"] or "", "bio": current["bio"] or "",
              "skill_ids": list(current["skill_ids"])}
    if request.method == "POST":
        values, errors = parse_profile_form(request.form, {s["id"] for s in skills})
        if not errors:
            try:
                data.save_profile(g.user["id"], values["first_name"], values["last_name"],
                                  values["headline"] or None, values["bio"] or None, values["skill_ids"])
            except data.RuleError as exc:
                flash(exc.message, "error")
                return render_template("profile.html", email=current["email"], values=values,
                                       errors=errors, skills=skills, summary=summary, reviews=reviews), exc.status
            flash("پروفایل ذخیره شد.", "success")
            return redirect(url_for("main.profile"))
        flash("لطفاً خطاهای فرم را اصلاح کنید.", "error")
        return render_template("profile.html", email=current["email"], values=values,
                               errors=errors, skills=skills, summary=summary, reviews=reviews), 400
    return render_template("profile.html", email=current["email"], values=values, errors=errors, skills=skills, summary=summary, reviews=reviews)
