"""Data layer for the MVP pages: projects, proposals, profile.

Rules (owner checks, status checks, "one proposal per user", "one accepted proposal")
are enforced HERE in the backend, inside ONE database transaction each.
The database triggers/constraints from assignment 2 stay active as a second safety net.
All SQL is parameterised (no string formatting of user input -> no SQL injection).
"""
import psycopg.errors as pg_errors

from db import _connect


class RuleError(Exception):
    """A business rule was broken. `message` is shown to the user, `status` is the HTTP code."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def _db_rule(exc):
    """A database constraint/trigger refused the change: translate to a friendly error."""
    return RuleError("قوانین سامانه اجازهٔ ثبت این تغییر را نمی‌دهد. اطلاعات را بررسی کنید.", 409)


# ----------------------------------------------------------------- reference data
def list_categories():
    with _connect() as conn:
        return conn.execute("SELECT id, title FROM categories ORDER BY title").fetchall()


def list_skills():
    with _connect() as conn:
        return conn.execute("SELECT id, name FROM skills ORDER BY name").fetchall()


# --------------------------------------------------------------------- projects
_PROJECT_COLUMNS = """
    p.id, p.employer_id, p.title, p.description, p.pricing_type, p.budget, p.status,
    p.deadline, p.created_at, p.updated_at,
    ARRAY(SELECT c.title FROM project_categories pc JOIN categories c ON c.id = pc.category_id
          WHERE pc.project_id = p.id ORDER BY c.title) AS categories,
    ARRAY(SELECT s.name FROM project_skills ps JOIN skills s ON s.id = ps.skill_id
          WHERE ps.project_id = p.id ORDER BY s.name) AS skills
"""


def _normalize(text):
    """Arabic letters people often type (ي ك) are treated as the Persian ones (ی ک)."""
    return text.replace("ي", "ی").replace("ك", "ک")


def _like_pattern(text):
    """Escape LIKE wildcards so a user typing % or _ searches for those characters."""
    text = _normalize(text).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{text}%"


_SORTS = {
    "new": "p.created_at DESC, p.id DESC",
    "old": "p.created_at ASC, p.id ASC",
    "budget_desc": "p.budget DESC, p.id DESC",
    "budget_asc": "p.budget ASC, p.id DESC",
}


def search_open_projects(q, category_id=None, skill_id=None, pricing_type=None, sort="new"):
    """Open projects. Optional: text search in title/description, category, skill, pricing type, sort."""
    where = ["p.status = 'open'"]
    params = []
    if q:
        where.append("(translate(p.title, 'يك', 'یک') ILIKE %s ESCAPE '\\' "
                     "OR translate(p.description, 'يك', 'یک') ILIKE %s ESCAPE '\\')")
        params += [_like_pattern(q), _like_pattern(q)]
    if category_id is not None:
        where.append("EXISTS (SELECT 1 FROM project_categories pc2 "
                     "WHERE pc2.project_id = p.id AND pc2.category_id = %s)")
        params.append(category_id)
    if skill_id is not None:
        where.append("EXISTS (SELECT 1 FROM project_skills ps2 "
                     "WHERE ps2.project_id = p.id AND ps2.skill_id = %s)")
        params.append(skill_id)
    if pricing_type in ("fixed", "hourly"):
        where.append("p.pricing_type = %s")
        params.append(pricing_type)
    order = _SORTS.get(sort, _SORTS["new"])           # whitelist: user input never enters the SQL text
    sql = f"SELECT {_PROJECT_COLUMNS} FROM projects p WHERE " + " AND ".join(where) + f" ORDER BY {order}"
    with _connect() as conn:
        return conn.execute(sql, params).fetchall()


def suggest_terms(q):
    """Autocomplete: a few matching open-project titles, skills and categories."""
    pattern = _like_pattern(q)
    out = []
    queries = (
        "SELECT title AS t FROM projects WHERE status = 'open' "
        "AND translate(title, 'يك', 'یک') ILIKE %s ESCAPE '\\' ORDER BY created_at DESC LIMIT 5",
        "SELECT name AS t FROM skills WHERE translate(name, 'يك', 'یک') ILIKE %s ESCAPE '\\' ORDER BY name LIMIT 4",
        "SELECT title AS t FROM categories WHERE translate(title, 'يك', 'یک') ILIKE %s ESCAPE '\\' ORDER BY title LIMIT 3",
    )
    with _connect() as conn:
        for sql in queries:
            for row in conn.execute(sql, (pattern,)).fetchall():
                if row["t"] not in out:
                    out.append(row["t"])
    return out


def get_project(project_id):
    with _connect() as conn:
        return conn.execute(
            f"""SELECT {_PROJECT_COLUMNS},
                   u.first_name, u.last_name, u.created_at AS employer_since,
                   pf.headline AS employer_headline,
                   ARRAY(SELECT pc.category_id FROM project_categories pc
                         WHERE pc.project_id = p.id) AS category_ids,
                   ARRAY(SELECT ps.skill_id FROM project_skills ps
                         WHERE ps.project_id = p.id) AS skill_ids,
                   (SELECT count(*) FROM proposals pr WHERE pr.project_id = p.id) AS proposal_count
                FROM projects p
                JOIN users u ON u.id = p.employer_id
                LEFT JOIN profiles_user pf ON pf.user_id = u.id
                WHERE p.id = %s""",
            (project_id,),
        ).fetchone()


def _replace_links(conn, project_id, category_ids, skill_ids):
    conn.execute("DELETE FROM project_categories WHERE project_id = %s", (project_id,))
    conn.execute("DELETE FROM project_skills WHERE project_id = %s", (project_id,))
    with conn.cursor() as cur:
        if category_ids:
            cur.executemany("INSERT INTO project_categories (project_id, category_id) VALUES (%s, %s)",
                            [(project_id, c) for c in category_ids])
        if skill_ids:
            cur.executemany("INSERT INTO project_skills (project_id, skill_id) VALUES (%s, %s)",
                            [(project_id, s) for s in skill_ids])


def create_project(owner_id, d, category_ids, skill_ids, publish):
    """Insert a project (draft or open) with its categories and skills. Returns the new id."""
    status = "open" if publish else "draft"
    try:
        with _connect() as conn:
            row = conn.execute(
                "INSERT INTO projects (employer_id, title, description, pricing_type, budget, status, deadline) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (owner_id, d["title"], d["description"], d["pricing_type"], d["budget"], status, d["deadline"]),
            ).fetchone()
            _replace_links(conn, row["id"], category_ids, skill_ids)
            return row["id"]
    except (pg_errors.CheckViolation, pg_errors.ForeignKeyViolation) as exc:
        raise _db_rule(exc) from None


def update_project(owner_id, project_id, d, category_ids, skill_ids, publish):
    """Owner edits a draft/open project (optionally publishing a draft) in one transaction."""
    try:
        with _connect() as conn:
            row = conn.execute(
                "SELECT employer_id, status, pricing_type FROM projects WHERE id = %s FOR UPDATE",
                (project_id,),
            ).fetchone()
            if row is None:
                raise RuleError("پروژه پیدا نشد.", 404)
            if row["employer_id"] != owner_id:
                raise RuleError("فقط مالک پروژه می‌تواند آن را ویرایش کند.", 403)
            if row["status"] not in ("draft", "open"):
                raise RuleError("این پروژه در وضعیت فعلی قابل ویرایش نیست.", 409)
            received = conn.execute("SELECT count(*) AS n FROM proposals WHERE project_id = %s",
                                    (project_id,)).fetchone()["n"]
            if d["pricing_type"] != row["pricing_type"] and received > 0:
                raise RuleError("بعد از دریافت پیشنهاد، نوع قیمت‌گذاری قابل تغییر نیست.", 409)
            conn.execute(
                "UPDATE projects SET title = %s, description = %s, pricing_type = %s, budget = %s, "
                "deadline = %s WHERE id = %s",
                (d["title"], d["description"], d["pricing_type"], d["budget"], d["deadline"], project_id),
            )
            _replace_links(conn, project_id, category_ids, skill_ids)
            if publish and row["status"] == "draft":
                conn.execute("UPDATE projects SET status = 'open' WHERE id = %s", (project_id,))
    except (pg_errors.CheckViolation, pg_errors.ForeignKeyViolation) as exc:
        raise _db_rule(exc) from None


def publish_project(owner_id, project_id):
    """draft -> open. Needs at least one category and one skill."""
    try:
        with _connect() as conn:
            row = conn.execute("SELECT employer_id, status FROM projects WHERE id = %s FOR UPDATE",
                               (project_id,)).fetchone()
            if row is None:
                raise RuleError("پروژه پیدا نشد.", 404)
            if row["employer_id"] != owner_id:
                raise RuleError("فقط مالک پروژه می‌تواند آن را منتشر کند.", 403)
            if row["status"] != "draft":
                raise RuleError("فقط پروژهٔ پیش‌نویس قابل انتشار است.", 409)
            counts = conn.execute(
                "SELECT (SELECT count(*) FROM project_categories WHERE project_id = %s) AS c, "
                "       (SELECT count(*) FROM project_skills WHERE project_id = %s) AS s",
                (project_id, project_id),
            ).fetchone()
            if counts["c"] == 0 or counts["s"] == 0:
                raise RuleError("برای انتشار، حداقل یک دسته‌بندی و یک مهارت لازم است. پروژه را ویرایش کنید.", 400)
            conn.execute("UPDATE projects SET status = 'open' WHERE id = %s", (project_id,))
    except pg_errors.CheckViolation as exc:
        raise _db_rule(exc) from None


def get_my_projects(user_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT p.id, p.title, p.status, p.pricing_type, p.budget, p.created_at,
                      (SELECT count(*) FROM proposals pr WHERE pr.project_id = p.id) AS proposal_count,
                      (SELECT count(*) FROM proposals pr
                        WHERE pr.project_id = p.id AND pr.status = 'pending') AS pending_count
               FROM projects p WHERE p.employer_id = %s
               ORDER BY p.created_at DESC, p.id DESC""",
            (user_id,),
        ).fetchall()


# -------------------------------------------------------------------- proposals
def get_user_proposal(project_id, user_id):
    with _connect() as conn:
        return conn.execute(
            "SELECT id, status FROM proposals WHERE project_id = %s AND freelancer_id = %s",
            (project_id, user_id),
        ).fetchone()


def create_proposal(user_id, project_id, amount, cover_letter, days, hours):
    """Backend rules: not admin, project exists and is open, not the owner,
    at most ONE proposal per user and project (a withdrawn one still counts)."""
    try:
        with _connect() as conn:
            project = conn.execute(
                "SELECT employer_id, status, pricing_type FROM projects WHERE id = %s", (project_id,)
            ).fetchone()
            if project is None:
                raise RuleError("پروژه پیدا نشد.", 404)
            if conn.execute("SELECT 1 FROM admins WHERE user_id = %s", (user_id,)).fetchone():
                raise RuleError("حساب مدیر نمی‌تواند پیشنهاد ارسال کند.", 403)
            if project["employer_id"] == user_id:
                raise RuleError("برای پروژهٔ خودتان نمی‌توانید پیشنهاد ارسال کنید.", 403)
            if project["status"] != "open":
                raise RuleError("فقط برای پروژه‌های باز می‌توان پیشنهاد ارسال کرد.", 409)
            existing = conn.execute(
                "SELECT status FROM proposals WHERE project_id = %s AND freelancer_id = %s",
                (project_id, user_id),
            ).fetchone()
            if existing:
                raise RuleError("برای این پروژه قبلاً پیشنهاد ثبت کرده‌اید؛ ارسال مجدد مجاز نیست "
                                "(حتی اگر پیشنهاد را پس گرفته باشید).", 409)
            if project["pricing_type"] == "fixed":
                hours = None                          # hours only make sense for hourly projects
            row = conn.execute(
                "INSERT INTO proposals (project_id, freelancer_id, amount, cover_letter, "
                "estimated_days, estimated_hours, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, 'pending') RETURNING id",
                (project_id, user_id, amount, cover_letter, days, hours),
            ).fetchone()
            return row["id"]
    except pg_errors.UniqueViolation:
        raise RuleError("برای این پروژه قبلاً پیشنهاد ثبت کرده‌اید.", 409) from None
    except pg_errors.CheckViolation as exc:
        raise _db_rule(exc) from None


def get_my_proposals(user_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT pr.id, pr.amount, pr.status, pr.created_at, pr.estimated_days, pr.estimated_hours,
                      p.id AS project_id, p.title AS project_title, p.pricing_type, p.status AS project_status
               FROM proposals pr JOIN projects p ON p.id = pr.project_id
               WHERE pr.freelancer_id = %s
               ORDER BY pr.created_at DESC, pr.id DESC""",
            (user_id,),
        ).fetchall()


def withdraw_proposal(user_id, proposal_id):
    """The freelancer withdraws his own PENDING proposal."""
    with _connect() as conn:
        row = conn.execute("SELECT freelancer_id, status FROM proposals WHERE id = %s FOR UPDATE",
                           (proposal_id,)).fetchone()
        if row is None:
            raise RuleError("پیشنهاد پیدا نشد.", 404)
        if row["freelancer_id"] != user_id:
            raise RuleError("این پیشنهاد متعلق به شما نیست.", 403)
        if row["status"] != "pending":
            raise RuleError("فقط پیشنهاد «در انتظار بررسی» قابل پس‌گرفتن است.", 409)
        conn.execute("UPDATE proposals SET status = 'withdrawn' WHERE id = %s", (proposal_id,))


def get_project_proposals(project_id):
    """Proposals of one project with the freelancer's public details (name, headline, bio, skills)."""
    with _connect() as conn:
        return conn.execute(
            """SELECT pr.id, pr.amount, pr.cover_letter, pr.estimated_days, pr.estimated_hours,
                      pr.status, pr.created_at, u.id AS freelancer_id,
                      u.first_name, u.last_name, pf.headline, pf.bio,
                      (SELECT round(avg(r.rating), 1) FROM reviews r WHERE r.reviewee_id = u.id) AS avg_rating,
                      (SELECT count(*) FROM reviews r WHERE r.reviewee_id = u.id) AS review_count,
                      ARRAY(SELECT s.name FROM profile_skills ps JOIN skills s ON s.id = ps.skill_id
                            WHERE ps.profile_id = pf.id ORDER BY s.name) AS skills
               FROM proposals pr
               JOIN users u ON u.id = pr.freelancer_id
               LEFT JOIN profiles_user pf ON pf.user_id = u.id
               WHERE pr.project_id = %s
               ORDER BY (pr.status = 'pending') DESC, pr.created_at DESC, pr.id DESC""",
            (project_id,),
        ).fetchall()


def _lock_proposal_for_owner(conn, owner_id, proposal_id):
    """Lock proposal+project rows and check that `owner_id` owns the project."""
    row = conn.execute(
        """SELECT pr.id, pr.project_id, pr.status AS proposal_status,
                  p.employer_id, p.status AS project_status
           FROM proposals pr JOIN projects p ON p.id = pr.project_id
           WHERE pr.id = %s FOR UPDATE""",
        (proposal_id,),
    ).fetchone()
    if row is None:
        raise RuleError("پیشنهاد پیدا نشد.", 404)
    if row["employer_id"] != owner_id:
        raise RuleError("فقط مالک پروژه می‌تواند پیشنهادهای آن را بررسی کند.", 403)
    return row


def accept_proposal(owner_id, proposal_id):
    """ATOMIC (one transaction):
         1. the chosen proposal -> accepted
         2. the other PENDING proposals of the project -> rejected
         3. the project -> in_progress
    Returns the project id."""
    try:
        with _connect() as conn:
            row = _lock_proposal_for_owner(conn, owner_id, proposal_id)
            if row["project_status"] != "open":
                raise RuleError("فقط پیشنهاد پروژهٔ «باز» قابل پذیرش است.", 409)
            if row["proposal_status"] != "pending":
                raise RuleError("فقط پیشنهاد «در انتظار بررسی» قابل پذیرش است.", 409)
            accepted_before = conn.execute(
                "SELECT 1 FROM proposals WHERE project_id = %s AND status = 'accepted'",
                (row["project_id"],),
            ).fetchone()
            if accepted_before:
                raise RuleError("برای این پروژه قبلاً یک پیشنهاد پذیرفته شده است.", 409)
            conn.execute("UPDATE proposals SET status = 'accepted' WHERE id = %s", (proposal_id,))
            conn.execute("UPDATE proposals SET status = 'rejected' "
                         "WHERE project_id = %s AND id <> %s AND status = 'pending'",
                         (row["project_id"], proposal_id))
            conn.execute("UPDATE projects SET status = 'in_progress' "
                         "WHERE id = %s AND status = 'open'", (row["project_id"],))
            return row["project_id"]
    except (pg_errors.CheckViolation, pg_errors.UniqueViolation) as exc:
        raise _db_rule(exc) from None


def reject_proposal(owner_id, proposal_id):
    try:
        with _connect() as conn:
            row = _lock_proposal_for_owner(conn, owner_id, proposal_id)
            if row["proposal_status"] != "pending":
                raise RuleError("فقط پیشنهاد «در انتظار بررسی» قابل رد کردن است.", 409)
            conn.execute("UPDATE proposals SET status = 'rejected' WHERE id = %s", (proposal_id,))
            return row["project_id"]
    except pg_errors.CheckViolation as exc:
        raise _db_rule(exc) from None


# ---------------------------------------------------------------------- profile
def get_profile(user_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT u.first_name, u.last_name, u.email, pf.headline, pf.bio,
                      ARRAY(SELECT ps.skill_id FROM profile_skills ps
                            WHERE ps.profile_id = pf.id) AS skill_ids,
                      ARRAY(SELECT s.name FROM profile_skills ps JOIN skills s ON s.id = ps.skill_id
                            WHERE ps.profile_id = pf.id ORDER BY s.name) AS skill_names
               FROM users u LEFT JOIN profiles_user pf ON pf.user_id = u.id
               WHERE u.id = %s""",
            (user_id,),
        ).fetchone()


def save_profile(user_id, first_name, last_name, headline, bio, skill_ids):
    """Update the user's name and create/update the profile (max ONE per user) + skills."""
    try:
        with _connect() as conn:
            if conn.execute("SELECT 1 FROM admins WHERE user_id = %s", (user_id,)).fetchone():
                raise RuleError("حساب مدیر پروفایل کاربری ندارد.", 403)
            conn.execute("UPDATE users SET first_name = %s, last_name = %s WHERE id = %s",
                         (first_name, last_name, user_id))
            row = conn.execute(
                "INSERT INTO profiles_user (user_id, headline, bio) VALUES (%s, %s, %s) "
                "ON CONFLICT (user_id) DO UPDATE SET headline = EXCLUDED.headline, bio = EXCLUDED.bio "
                "RETURNING id",
                (user_id, headline, bio),
            ).fetchone()
            conn.execute("DELETE FROM profile_skills WHERE profile_id = %s", (row["id"],))
            if skill_ids:
                with conn.cursor() as cur:
                    cur.executemany("INSERT INTO profile_skills (profile_id, skill_id) VALUES (%s, %s)",
                                    [(row["id"], s) for s in skill_ids])
    except (pg_errors.CheckViolation, pg_errors.ForeignKeyViolation) as exc:
        raise _db_rule(exc) from None
