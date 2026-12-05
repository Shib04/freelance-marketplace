"""Submit a proposal, "My proposals", withdraw, and the owner's review page (accept / reject)."""
from flask import abort, flash, g, redirect, render_template, request, url_for

import data
from security import regular_user_required

from . import bp
from .forms import parse_proposal_form


def _rule_error(exc):
    if exc.status in (403, 404):
        abort(exc.status)
    flash(exc.message, "error")


# ------------------------------------------------------------- submit (freelancer)
@bp.route("/projects/<int:project_id>/proposal", methods=["GET", "POST"])
@regular_user_required
def proposal_new(project_id):
    project = data.get_project(project_id)
    if project is None or project["status"] == "draft":
        abort(404)
    # Backend rules (do not rely on hidden buttons in the page):
    if project["employer_id"] == g.user["id"]:
        flash("برای پروژهٔ خودتان نمی‌توانید پیشنهاد ارسال کنید.", "error")
        return redirect(url_for("main.project_detail", project_id=project_id))
    if project["status"] != "open":
        flash("فقط برای پروژه‌های باز می‌توان پیشنهاد ارسال کرد.", "error")
        return redirect(url_for("main.project_detail", project_id=project_id))
    if data.get_user_proposal(project_id, g.user["id"]):
        flash("برای این پروژه قبلاً پیشنهاد ثبت کرده‌اید؛ ارسال مجدد مجاز نیست.", "error")
        return redirect(url_for("main.my_proposals"))

    values, errors = {"amount": "", "cover_letter": "", "estimated_days": "", "estimated_hours": ""}, {}
    if request.method == "POST":
        values, errors, cleaned = parse_proposal_form(request.form, project["pricing_type"])
        if cleaned is not None:
            try:
                data.create_proposal(g.user["id"], project_id, cleaned["amount"], cleaned["cover_letter"],
                                     cleaned["days"], cleaned["hours"])
            except data.RuleError as exc:
                _rule_error(exc)
                return render_template("proposal_form.html", project=project, values=values, errors=errors), exc.status
            flash("پیشنهاد شما با وضعیت «در انتظار بررسی» ثبت شد.", "success")
            return redirect(url_for("main.my_proposals"))
        flash("لطفاً خطاهای فرم را اصلاح کنید.", "error")
        return render_template("proposal_form.html", project=project, values=values, errors=errors), 400
    return render_template("proposal_form.html", project=project, values=values, errors=errors)


@bp.route("/my/proposals")
@regular_user_required
def my_proposals():
    return render_template("my_proposals.html", proposals=data.get_my_proposals(g.user["id"]))


@bp.route("/proposals/<int:proposal_id>/withdraw", methods=["POST"])
@regular_user_required
def proposal_withdraw(proposal_id):
    try:
        data.withdraw_proposal(g.user["id"], proposal_id)
        flash("پیشنهاد پس گرفته شد.", "success")
    except data.RuleError as exc:
        _rule_error(exc)
    return redirect(url_for("main.my_proposals"))


# --------------------------------------------------------------- review (owner)
@bp.route("/projects/<int:project_id>/proposals")
@regular_user_required
def proposals_review(project_id):
    project = data.get_project(project_id)
    if project is None:
        abort(404)
    if project["employer_id"] != g.user["id"]:
        abort(403)                                    # only the owner may see / change the proposals
    return render_template("proposals_review.html", project=project,
                           proposals=data.get_project_proposals(project_id))


@bp.route("/proposals/<int:proposal_id>/accept", methods=["POST"])
@regular_user_required
def proposal_accept(proposal_id):
    try:
        project_id = data.accept_proposal(g.user["id"], proposal_id)
        flash("پیشنهاد پذیرفته شد. وضعیت پروژه «در حال انجام» شد و پیشنهادهای دیگر رد شدند.", "success")
        return redirect(url_for("main.proposals_review", project_id=project_id))
    except data.RuleError as exc:
        _rule_error(exc)
    return redirect(request.form.get("back") if request.form.get("back", "").startswith("/")
                    and not request.form.get("back", "").startswith("//") else url_for("main.my_projects"))


@bp.route("/proposals/<int:proposal_id>/reject", methods=["POST"])
@regular_user_required
def proposal_reject(proposal_id):
    try:
        project_id = data.reject_proposal(g.user["id"], proposal_id)
        flash("پیشنهاد رد شد.", "success")
        return redirect(url_for("main.proposals_review", project_id=project_id))
    except data.RuleError as exc:
        _rule_error(exc)
    return redirect(url_for("main.my_projects"))
