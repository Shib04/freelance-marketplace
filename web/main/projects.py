"""Project list, details, create/edit, publish, "My projects"."""
from flask import abort, flash, g, jsonify, redirect, render_template, request, url_for

import data
import workspace_data as wd
from formatting import IRAN_TZ
from security import login_required, regular_user_required

from . import bp
from .forms import parse_project_form


def _handle_rule_error(exc):
    if exc.status in (403, 404):
        abort(exc.status)
    flash(exc.message, "error")


# ------------------------------------------------------------------ public pages
def _int_arg(name):
    raw = request.args.get(name, "")
    return int(raw) if raw.isdigit() and len(raw) < 18 else None


@bp.route("/projects")
def project_list():
    q = request.args.get("q", "").strip()[:100]
    category_id, skill_id = _int_arg("category"), _int_arg("skill")
    pricing = request.args.get("pricing", "")
    pricing = pricing if pricing in ("fixed", "hourly") else ""
    sort = request.args.get("sort", "new")
    projects = data.search_open_projects(q, category_id, skill_id, pricing or None, sort)
    ctx = dict(projects=projects, q=q, category_id=category_id, skill_id=skill_id, pricing=pricing, sort=sort)
    if request.args.get("fragment") == "1":          # Live Search: only the results are returned
        return render_template("_project_results.html", **ctx)
    return render_template("project_list.html", categories=data.list_categories(),
                           skills=data.list_skills(), **ctx)


@bp.route("/api/suggest")
def api_suggest():
    """Autocomplete suggestions (JSON list of strings)."""
    q = request.args.get("q", "").strip()[:50]
    return jsonify(data.suggest_terms(q) if len(q) >= 2 else [])


@bp.route("/projects/<int:project_id>")
def project_detail(project_id):
    project = data.get_project(project_id)
    if project is None:
        abort(404)
    is_owner = bool(g.user) and g.user["id"] == project["employer_id"]
    if project["status"] == "draft" and not is_owner:
        abort(404)                                    # drafts are private
    my_proposal = data.get_user_proposal(project_id, g.user["id"]) if g.user and not is_owner else None
    can_propose = (bool(g.user) and not g.user["is_admin"] and not is_owner
                   and project["status"] == "open" and my_proposal is None)
    has_workspace = False
    if g.user and not g.user["is_admin"] and project["status"] in wd.WORKSPACE_STATES:
        try:
            wd.get_workspace(g.user["id"], project_id)      # owner or selected freelancer only
            has_workspace = True
        except data.RuleError:
            has_workspace = False
    return render_template("project_detail.html", project=project, is_owner=is_owner,
                           my_proposal=my_proposal, can_propose=can_propose, has_workspace=has_workspace)


# ------------------------------------------------------------ create / edit (owner)
def _form_page(project, values, errors, title):
    return render_template("project_form.html", project=project, values=values, errors=errors,
                           categories=data.list_categories(), skills=data.list_skills(), page_title=title)


@bp.route("/projects/new", methods=["GET", "POST"])
@regular_user_required
def project_new():
    categories, skills = data.list_categories(), data.list_skills()
    if request.method == "POST":
        publish = request.form.get("action") == "publish"
        values, errors, cleaned = parse_project_form(
            request.form, {c["id"] for c in categories}, {s["id"] for s in skills}, publish)
        if cleaned is None:
            flash("لطفاً خطاهای فرم را اصلاح کنید.", "error")
            return _form_page(None, values, errors, "ثبت پروژهٔ جدید"), 400
        try:
            project_id = data.create_project(g.user["id"], cleaned, values["category_ids"],
                                             values["skill_ids"], publish)
        except data.RuleError as exc:
            _handle_rule_error(exc)
            return _form_page(None, values, errors, "ثبت پروژهٔ جدید"), exc.status
        flash("پروژه منتشر شد و برای دریافت پیشنهاد باز است." if publish
              else "پروژه به‌عنوان پیش‌نویس ذخیره شد.", "success")
        return redirect(url_for("main.project_detail", project_id=project_id))
    values = {"title": "", "description": "", "pricing_type": "fixed", "budget": "", "deadline": "",
             "category_ids": [], "skill_ids": []}
    return _form_page(None, values, {}, "ثبت پروژهٔ جدید")


@bp.route("/projects/<int:project_id>/edit", methods=["GET", "POST"])
@regular_user_required
def project_edit(project_id):
    project = data.get_project(project_id)
    if project is None:
        abort(404)
    if project["employer_id"] != g.user["id"]:
        abort(403)                                    # users cannot edit other users' projects
    if project["status"] not in ("draft", "open"):
        flash("این پروژه در وضعیت فعلی قابل ویرایش نیست.", "error")
        return redirect(url_for("main.project_detail", project_id=project_id))

    categories, skills = data.list_categories(), data.list_skills()
    if request.method == "POST":
        publish = request.form.get("action") == "publish"
        values, errors, cleaned = parse_project_form(
            request.form, {c["id"] for c in categories}, {s["id"] for s in skills},
            publish or project["status"] == "open")           # an open project must keep category+skill
        if cleaned is None:
            flash("لطفاً خطاهای فرم را اصلاح کنید.", "error")
            return _form_page(project, values, errors, "ویرایش پروژه"), 400
        try:
            data.update_project(g.user["id"], project_id, cleaned, values["category_ids"],
                                values["skill_ids"], publish)
        except data.RuleError as exc:
            _handle_rule_error(exc)
            return _form_page(project, values, errors, "ویرایش پروژه"), exc.status
        flash("پروژه منتشر شد." if publish and project["status"] == "draft" else "تغییرات پروژه ذخیره شد.", "success")
        return redirect(url_for("main.project_detail", project_id=project_id))

    values = {"title": project["title"], "description": project["description"],
              "pricing_type": project["pricing_type"], "budget": str(int(project["budget"])),
              "deadline": project["deadline"].astimezone(IRAN_TZ).date().isoformat() if project["deadline"] else "",
              "category_ids": list(project["category_ids"]), "skill_ids": list(project["skill_ids"])}
    return _form_page(project, values, {}, "ویرایش پروژه")


@bp.route("/projects/<int:project_id>/publish", methods=["POST"])
@regular_user_required
def project_publish(project_id):
    try:
        data.publish_project(g.user["id"], project_id)
        flash("پروژه منتشر شد و برای دریافت پیشنهاد باز است.", "success")
    except data.RuleError as exc:
        _handle_rule_error(exc)
    return redirect(url_for("main.my_projects"))


# --------------------------------------------------------------- "My projects"
@bp.route("/my/projects")
@regular_user_required
def my_projects():
    return render_template("my_projects.html", projects=data.get_my_projects(g.user["id"]))
