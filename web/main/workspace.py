"""Project workspace (owner + selected freelancer only): messages, deliveries, lifecycle."""
import re

from flask import abort, flash, g, jsonify, redirect, render_template, request, url_for

import data
import workspace_data as wd
from formatting import fa_date
from security import regular_user_required

from . import bp

URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


def _fail(exc):
    """403/404 -> error page, other rule errors -> flash message."""
    if exc.status in (403, 404):
        abort(exc.status)
    flash(exc.message, "error")


def _back(project_id, anchor=""):
    return redirect(url_for("main.workspace", project_id=project_id) + anchor)


@bp.route("/my/workspaces")
@regular_user_required
def my_workspaces():
    return render_template("my_workspaces.html", items=wd.list_workspaces(g.user["id"]))


@bp.route("/projects/<int:project_id>/workspace")
@regular_user_required
def workspace(project_id):
    uid = g.user["id"]
    try:
        ctx, role = wd.get_workspace(uid, project_id)         # 403 for anybody else
        messages = wd.list_messages(uid, project_id)          # also marks the other side's messages as read
    except data.RuleError as exc:
        abort(exc.status)
    submissions = wd.list_submissions(project_id)
    reviews = wd.get_project_reviews(project_id) if ctx["status"] == "completed" else []
    my_review = next((r for r in reviews if r["reviewer_id"] == uid), None)
    their_review = next((r for r in reviews if r["reviewer_id"] != uid), None)
    other_id = ctx["freelancer_id"] if role == "employer" else ctx["employer_id"]
    other_name = (f"{ctx['freelancer_first']} {ctx['freelancer_last']}" if role == "employer"
                  else f"{ctx['employer_first']} {ctx['employer_last']}")
    return render_template(
        "workspace.html", ctx=ctx, role=role, messages=messages, submissions=submissions,
        my_review=my_review, their_review=their_review, other_id=other_id, other_name=other_name,
        last_message_id=messages[-1]["id"] if messages else 0,
        can_message=ctx["status"] in wd.WORKSPACE_STATES,
        can_submit=role == "freelancer" and ctx["status"] in ("in_progress", "revision_requested"),
        can_decide=role == "employer" and ctx["status"] == "submitted",
        can_cancel=role == "employer" and ctx["status"] in wd.CANCELLABLE_STATES,
        can_review=ctx["status"] == "completed" and my_review is None)


# ------------------------------------------------------------------ messages
def _message_json(row, uid):
    return {"id": row["id"], "mine": row["sender_id"] == uid, "sender": f"{row['first_name']} {row['last_name']}",
            "body": row["body"], "time": fa_date(row["created_at"], with_time=True),
            "read": row["read_at"] is not None}


@bp.route("/projects/<int:project_id>/workspace/messages")
@regular_user_required
def workspace_messages(project_id):
    """Polled by the page every few seconds -> new messages without reloading the page."""
    raw = request.args.get("after", "0")
    after_id = int(raw) if raw.isdigit() and len(raw) < 18 else 0
    try:
        rows, read_ids = wd.messages_after(g.user["id"], project_id, after_id)
    except data.RuleError as exc:
        return jsonify(error=exc.message), exc.status
    return jsonify(messages=[_message_json(r, g.user["id"]) for r in rows], read_ids=read_ids)


@bp.route("/projects/<int:project_id>/workspace/message", methods=["POST"])
@regular_user_required
def message_send(project_id):
    body = request.form.get("body", "").replace("\r\n", "\n").strip()
    if not body:
        flash("متن پیام را بنویسید.", "error")
    elif len(body) > 2000:
        flash("پیام نباید بیشتر از ۲۰۰۰ کاراکتر باشد.", "error")
    else:
        try:
            wd.send_message(g.user["id"], project_id, body)
        except data.RuleError as exc:
            _fail(exc)
    return _back(project_id, "#messages")


# ----------------------------------------------------------- deliveries / lifecycle
@bp.route("/projects/<int:project_id>/submit", methods=["POST"])
@regular_user_required
def work_submit(project_id):
    description = request.form.get("description", "").strip()
    url = request.form.get("result_url", "").strip()
    errors = []
    if len(description) < 10:
        errors.append("توضیحات کار انجام‌شده باید حداقل ۱۰ کاراکتر باشد.")
    if len(description) > 5000:
        errors.append("توضیحات بیش از حد طولانی است.")
    if not URL_RE.match(url) or len(url) > 500:
        errors.append("لینک نتیجهٔ کار باید یک آدرس معتبر با http:// یا https:// باشد.")
    if errors:
        for e in errors:
            flash(e, "error")
        return _back(project_id, "#submit")
    try:
        version = wd.submit_work(g.user["id"], project_id, description, url)
        flash(f"نسخهٔ {version} تحویل داده شد و منتظر بررسی کارفرما است.", "success")
    except data.RuleError as exc:
        _fail(exc)
    return _back(project_id, "#deliveries")


@bp.route("/projects/<int:project_id>/approve", methods=["POST"])
@regular_user_required
def work_approve(project_id):
    try:
        wd.approve_submission(g.user["id"], project_id)
        flash("نتیجهٔ کار تأیید شد و پروژه تکمیل شد. اکنون می‌توانید نظر و امتیاز ثبت کنید.", "success")
    except data.RuleError as exc:
        _fail(exc)
    return _back(project_id)


@bp.route("/projects/<int:project_id>/revision", methods=["POST"])
@regular_user_required
def work_revision(project_id):
    note = request.form.get("note", "").strip()
    if len(note) < 10 or len(note) > 3000:
        flash("توضیحات درخواست اصلاح باید بین ۱۰ تا ۳۰۰۰ کاراکتر باشد.", "error")
        return _back(project_id, "#decide")
    try:
        wd.request_revision(g.user["id"], project_id, note)
        flash("درخواست اصلاح ثبت شد.", "success")
    except data.RuleError as exc:
        _fail(exc)
    return _back(project_id, "#deliveries")


@bp.route("/projects/<int:project_id>/cancel", methods=["POST"])
@regular_user_required
def project_cancel(project_id):
    try:
        wd.cancel_project(g.user["id"], project_id)
        flash("پروژه لغو شد.", "success")
    except data.RuleError as exc:
        _fail(exc)
    return redirect(url_for("main.my_projects"))
