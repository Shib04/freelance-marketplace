"""Data layer for assignment 5: project workspace, messages, submissions, lifecycle, reviews.

Every rule (who may do what, in which status) is checked HERE in the backend, inside one
database transaction; the triggers/constraints in the database are only the second safety net.
"""
import psycopg.errors as pg_errors

from data import RuleError, _db_rule
from db import _connect

WORKSPACE_STATES = ("in_progress", "submitted", "revision_requested", "completed")
CANCELLABLE_STATES = ("draft", "open", "in_progress", "submitted", "revision_requested")

_CONTEXT_SQL = """
SELECT p.id, p.title, p.description, p.status, p.pricing_type, p.budget, p.deadline, p.created_at,
       p.employer_id,
       pr.id AS proposal_id, pr.freelancer_id, pr.amount AS agreed_amount,
       pr.estimated_days, pr.estimated_hours,
       e.first_name AS employer_first, e.last_name AS employer_last,
       f.first_name AS freelancer_first, f.last_name AS freelancer_last
FROM projects p
LEFT JOIN proposals pr ON pr.project_id = p.id AND pr.status = 'accepted'
JOIN users e ON e.id = p.employer_id
LEFT JOIN users f ON f.id = pr.freelancer_id
WHERE p.id = %s
"""


def _context(conn, project_id, lock=False):
    row = conn.execute(_CONTEXT_SQL + (" FOR UPDATE OF p" if lock else ""), (project_id,)).fetchone()
    if row is None or row["freelancer_id"] is None:
        raise RuleError("فضای کاری برای این پروژه وجود ندارد.", 404)
    return row


def _role(ctx, user_id):
    """Only the owner and the SELECTED freelancer belong to the workspace; everybody else gets 403."""
    if user_id == ctx["employer_id"]:
        return "employer"
    if user_id == ctx["freelancer_id"]:
        return "freelancer"
    raise RuleError("فقط کارفرمای پروژه و فریلنسر منتخب به فضای کاری دسترسی دارند.", 403)


# ------------------------------------------------------------------- workspace
def get_workspace(user_id, project_id):
    """Returns (context, role). Raises RuleError 404/403."""
    with _connect() as conn:
        ctx = _context(conn, project_id)
        return ctx, _role(ctx, user_id)


def list_workspaces(user_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT p.id, p.title, p.status, p.employer_id, pr.freelancer_id,
                      e.first_name AS employer_first, e.last_name AS employer_last,
                      f.first_name AS freelancer_first, f.last_name AS freelancer_last,
                      (SELECT count(*) FROM messages m
                        WHERE m.project_id = p.id AND m.read_at IS NULL AND m.sender_id <> %s) AS unread
               FROM projects p
               JOIN proposals pr ON pr.project_id = p.id AND pr.status = 'accepted'
               JOIN users e ON e.id = p.employer_id
               JOIN users f ON f.id = pr.freelancer_id
               WHERE p.employer_id = %s OR pr.freelancer_id = %s
               ORDER BY (p.status IN ('in_progress', 'submitted', 'revision_requested')) DESC,
                        p.updated_at DESC, p.id DESC""",
            (user_id, user_id, user_id),
        ).fetchall()


# -------------------------------------------------------------------- messages
def unread_total(user_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT count(*) AS n FROM messages m
               JOIN projects p ON p.id = m.project_id
               LEFT JOIN proposals pr ON pr.project_id = p.id AND pr.status = 'accepted'
               WHERE m.read_at IS NULL AND m.sender_id <> %s
                 AND (p.employer_id = %s OR pr.freelancer_id = %s)""",
            (user_id, user_id, user_id),
        ).fetchone()["n"]


_MESSAGE_COLUMNS = """m.id, m.sender_id, m.body, m.created_at, m.read_at, u.first_name, u.last_name"""


def list_messages(user_id, project_id):
    """Whole history. Messages of the other party are then marked as read. The returned rows
    still show the state BEFORE marking, so the page can highlight what was unread."""
    with _connect() as conn:
        _role(_context(conn, project_id), user_id)
        rows = conn.execute(
            f"SELECT {_MESSAGE_COLUMNS} FROM messages m JOIN users u ON u.id = m.sender_id "
            "WHERE m.project_id = %s ORDER BY m.id", (project_id,)).fetchall()
        conn.execute("UPDATE messages SET read_at = now() "
                     "WHERE project_id = %s AND sender_id <> %s AND read_at IS NULL", (project_id, user_id))
        return rows


def messages_after(user_id, project_id, after_id):
    """For polling: new messages + ids of MY messages that the other side has read."""
    with _connect() as conn:
        _role(_context(conn, project_id), user_id)
        rows = conn.execute(
            f"SELECT {_MESSAGE_COLUMNS} FROM messages m JOIN users u ON u.id = m.sender_id "
            "WHERE m.project_id = %s AND m.id > %s ORDER BY m.id", (project_id, after_id)).fetchall()
        conn.execute("UPDATE messages SET read_at = now() "
                     "WHERE project_id = %s AND sender_id <> %s AND read_at IS NULL", (project_id, user_id))
        read_ids = [r["id"] for r in conn.execute(
            "SELECT id FROM messages WHERE project_id = %s AND sender_id = %s AND read_at IS NOT NULL",
            (project_id, user_id)).fetchall()]
        return rows, read_ids


def send_message(user_id, project_id, body):
    try:
        with _connect() as conn:
            ctx = _context(conn, project_id)
            _role(ctx, user_id)
            if ctx["status"] not in WORKSPACE_STATES:
                raise RuleError("گفتگو برای این پروژه بسته است.", 409)
            return conn.execute(
                "INSERT INTO messages (project_id, sender_id, body) VALUES (%s, %s, %s) RETURNING id",
                (project_id, user_id, body)).fetchone()["id"]
    except pg_errors.CheckViolation as exc:
        raise _db_rule(exc) from None


# ----------------------------------------------------------------- submissions
def list_submissions(project_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT id, version, description, result_url, status, submitted_at, reviewed_at, revision_note
               FROM submissions WHERE project_id = %s ORDER BY version DESC""", (project_id,)).fetchall()


def submit_work(user_id, project_id, description, result_url):
    """Only the selected freelancer, only while in_progress / revision_requested.
    New version row + project -> submitted, in ONE transaction."""
    try:
        with _connect() as conn:
            ctx = _context(conn, project_id, lock=True)
            if _role(ctx, user_id) != "freelancer":
                raise RuleError("فقط فریلنسر منتخب می‌تواند نتیجهٔ کار را تحویل دهد.", 403)
            if ctx["status"] not in ("in_progress", "revision_requested"):
                raise RuleError("در وضعیت فعلی پروژه امکان تحویل کار وجود ندارد.", 409)
            version = conn.execute("SELECT COALESCE(max(version), 0) + 1 AS v FROM submissions WHERE project_id = %s",
                                   (project_id,)).fetchone()["v"]
            conn.execute(
                "INSERT INTO submissions (project_id, freelancer_id, version, description, result_url) "
                "VALUES (%s, %s, %s, %s, %s)", (project_id, user_id, version, description, result_url))
            conn.execute("UPDATE projects SET status = 'submitted' WHERE id = %s", (project_id,))
            return version
    except (pg_errors.CheckViolation, pg_errors.UniqueViolation) as exc:
        raise _db_rule(exc) from None


def _latest_pending_submission(conn, project_id):
    row = conn.execute("SELECT id FROM submissions WHERE project_id = %s AND status = 'submitted' "
                       "ORDER BY version DESC LIMIT 1", (project_id,)).fetchone()
    if row is None:
        raise RuleError("تحویل در انتظار بررسی وجود ندارد.", 409)
    return row["id"]


def approve_submission(user_id, project_id):
    """Owner approves the latest delivery -> submission approved + project completed (atomic)."""
    try:
        with _connect() as conn:
            ctx = _context(conn, project_id, lock=True)
            if _role(ctx, user_id) != "employer":
                raise RuleError("فقط کارفرمای پروژه می‌تواند نتیجهٔ کار را تأیید کند.", 403)
            if ctx["status"] != "submitted":
                raise RuleError("فقط پروژهٔ «تحویل‌داده‌شده» قابل تأیید است.", 409)
            sub_id = _latest_pending_submission(conn, project_id)
            conn.execute("UPDATE submissions SET status = 'approved', reviewed_at = now() WHERE id = %s", (sub_id,))
            conn.execute("UPDATE projects SET status = 'completed' WHERE id = %s", (project_id,))
    except pg_errors.CheckViolation as exc:
        raise _db_rule(exc) from None


def request_revision(user_id, project_id, note):
    """Owner asks for changes -> submission revision_requested + project revision_requested (atomic)."""
    try:
        with _connect() as conn:
            ctx = _context(conn, project_id, lock=True)
            if _role(ctx, user_id) != "employer":
                raise RuleError("فقط کارفرمای پروژه می‌تواند درخواست اصلاح ثبت کند.", 403)
            if ctx["status"] != "submitted":
                raise RuleError("فقط برای پروژهٔ «تحویل‌داده‌شده» می‌توان درخواست اصلاح ثبت کرد.", 409)
            sub_id = _latest_pending_submission(conn, project_id)
            conn.execute("UPDATE submissions SET status = 'revision_requested', revision_note = %s, "
                         "reviewed_at = now() WHERE id = %s", (note, sub_id))
            conn.execute("UPDATE projects SET status = 'revision_requested' WHERE id = %s", (project_id,))
    except pg_errors.CheckViolation as exc:
        raise _db_rule(exc) from None


def cancel_project(user_id, project_id):
    """Owner cancels the project (any non-final status). Pending proposals are rejected by the DB."""
    try:
        with _connect() as conn:
            row = conn.execute("SELECT employer_id, status FROM projects WHERE id = %s FOR UPDATE",
                               (project_id,)).fetchone()
            if row is None:
                raise RuleError("پروژه پیدا نشد.", 404)
            if row["employer_id"] != user_id:
                raise RuleError("فقط مالک پروژه می‌تواند آن را لغو کند.", 403)
            if row["status"] not in CANCELLABLE_STATES:
                raise RuleError("این پروژه در وضعیت فعلی قابل لغو نیست.", 409)
            conn.execute("UPDATE projects SET status = 'cancelled' WHERE id = %s", (project_id,))
    except pg_errors.CheckViolation as exc:
        raise _db_rule(exc) from None


# --------------------------------------------------------------------- reviews
def get_project_reviews(project_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT r.id, r.reviewer_id, r.reviewee_id, r.rating, r.comment, r.created_at,
                      u.first_name AS reviewer_first, u.last_name AS reviewer_last
               FROM reviews r JOIN users u ON u.id = r.reviewer_id
               WHERE r.project_id = %s ORDER BY r.created_at""", (project_id,)).fetchall()


def create_review(user_id, project_id, rating, comment):
    """Only the two parties, only after completion, at most one review per reviewer."""
    try:
        with _connect() as conn:
            ctx = _context(conn, project_id, lock=True)
            role = _role(ctx, user_id)
            if ctx["status"] != "completed":
                raise RuleError("ثبت امتیاز فقط بعد از تکمیل پروژه ممکن است.", 409)
            reviewee = ctx["freelancer_id"] if role == "employer" else ctx["employer_id"]
            if conn.execute("SELECT 1 FROM reviews WHERE project_id = %s AND reviewer_id = %s",
                            (project_id, user_id)).fetchone():
                raise RuleError("شما قبلاً برای این پروژه نظر ثبت کرده‌اید.", 409)
            conn.execute(
                "INSERT INTO reviews (project_id, reviewer_id, reviewee_id, rating, comment) "
                "VALUES (%s, %s, %s, %s, %s)", (project_id, user_id, reviewee, rating, comment))
    except pg_errors.UniqueViolation:
        raise RuleError("شما قبلاً برای این پروژه نظر ثبت کرده‌اید.", 409) from None
    except pg_errors.CheckViolation as exc:
        raise _db_rule(exc) from None


# ------------------------------------------------------------- public profile
def get_public_profile(user_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT u.id, u.first_name, u.last_name, u.created_at, pf.headline, pf.bio,
                      ARRAY(SELECT s.name FROM profile_skills ps JOIN skills s ON s.id = ps.skill_id
                            WHERE ps.profile_id = pf.id ORDER BY s.name) AS skills,
                      (SELECT round(avg(r.rating), 1) FROM reviews r WHERE r.reviewee_id = u.id) AS avg_rating,
                      (SELECT count(*) FROM reviews r WHERE r.reviewee_id = u.id) AS review_count,
                      (SELECT count(*) FROM projects p
                         LEFT JOIN proposals pr ON pr.project_id = p.id AND pr.status = 'accepted'
                        WHERE p.status = 'completed'
                          AND (p.employer_id = u.id OR pr.freelancer_id = u.id)) AS completed_count
               FROM users u LEFT JOIN profiles_user pf ON pf.user_id = u.id
               WHERE u.id = %s AND NOT EXISTS (SELECT 1 FROM admins a WHERE a.user_id = u.id)""",
            (user_id,),
        ).fetchone()


def get_reviews_received(user_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT r.rating, r.comment, r.created_at, p.id AS project_id, p.title AS project_title,
                      u.first_name AS reviewer_first, u.last_name AS reviewer_last
               FROM reviews r
               JOIN projects p ON p.id = r.project_id
               JOIN users u ON u.id = r.reviewer_id
               WHERE r.reviewee_id = %s ORDER BY r.created_at DESC, r.id DESC""", (user_id,)).fetchall()
