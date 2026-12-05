SET client_encoding = 'UTF8';
-- =====================================================================
-- Assignment 5 database changes. SAFE to run on your existing database:
-- it keeps all data and can be run more than once.
--   1) project statuses: + submitted, + revision_requested (new lifecycle)
--   2) new tables: messages, submissions, reviews (with their rule triggers)
-- Run in pgAdmin: Query Tool on your database -> Open File -> this file -> F5
-- =====================================================================
BEGIN;

ALTER TABLE projects DROP CONSTRAINT IF EXISTS projects_status_chk;
ALTER TABLE projects ADD CONSTRAINT projects_status_chk
    CHECK (status IN ('draft', 'open', 'in_progress', 'submitted', 'revision_requested', 'completed', 'cancelled'));

CREATE OR REPLACE FUNCTION fn_projects_before_update() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.employer_id IS DISTINCT FROM OLD.employer_id THEN
        RAISE EXCEPTION 'The employer of a project cannot be changed'
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.pricing_type IS DISTINCT FROM OLD.pricing_type
       AND EXISTS (SELECT 1 FROM proposals WHERE project_id = OLD.id) THEN
        RAISE EXCEPTION 'pricing_type cannot change after proposals were received'
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NOT (   (OLD.status = 'draft'              AND NEW.status IN ('open', 'cancelled'))
                OR (OLD.status = 'open'               AND NEW.status IN ('in_progress', 'cancelled'))
                OR (OLD.status = 'in_progress'        AND NEW.status IN ('submitted', 'cancelled'))
                OR (OLD.status = 'submitted'          AND NEW.status IN ('completed', 'revision_requested', 'cancelled'))
                OR (OLD.status = 'revision_requested' AND NEW.status IN ('submitted', 'cancelled')) ) THEN
            RAISE EXCEPTION 'Invalid project status transition: % -> %', OLD.status, NEW.status
                USING ERRCODE = 'check_violation';
        END IF;

        IF NEW.status = 'in_progress'
           AND NOT EXISTS (SELECT 1 FROM proposals
                           WHERE project_id = OLD.id AND status = 'accepted') THEN
            RAISE EXCEPTION 'A project can become in_progress only when one proposal is accepted'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_projects_before_update ON projects;
CREATE TRIGGER trg_projects_before_update BEFORE UPDATE ON projects
    FOR EACH ROW EXECUTE FUNCTION fn_projects_before_update();

-- ---------------------------------------------------------------------
-- 9b. Workspace / lifecycle (assignment 5): messages, submissions, reviews
-- ---------------------------------------------------------------------
-- Messages between the project owner and the SELECTED freelancer (one conversation per project).
-- read_at = when the OTHER party opened it (NULL = unread).
CREATE TABLE IF NOT EXISTS messages (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects (id) ON DELETE RESTRICT,
    sender_id  BIGINT NOT NULL REFERENCES users (id)    ON DELETE RESTRICT,
    body       TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    read_at    TIMESTAMPTZ,
    CONSTRAINT messages_body_chk CHECK (btrim(body) <> '' AND char_length(body) <= 2000)
);
CREATE INDEX IF NOT EXISTS messages_project_idx ON messages (project_id, id);
CREATE INDEX IF NOT EXISTS messages_unread_idx ON messages (project_id, sender_id) WHERE read_at IS NULL;

-- Every delivery (version 1, 2, ...) is kept forever; the employer's answer is stored in the same row.
CREATE TABLE IF NOT EXISTS submissions (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id    BIGINT NOT NULL REFERENCES projects (id) ON DELETE RESTRICT,
    freelancer_id BIGINT NOT NULL REFERENCES users (id)    ON DELETE RESTRICT,
    version       INTEGER NOT NULL,
    description   TEXT NOT NULL,
    result_url    VARCHAR(500) NOT NULL,
    status        VARCHAR(20) NOT NULL DEFAULT 'submitted',
    submitted_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at   TIMESTAMPTZ,
    revision_note TEXT,
    CONSTRAINT submissions_version_chk CHECK (version >= 1),
    CONSTRAINT submissions_description_chk CHECK (btrim(description) <> ''),
    CONSTRAINT submissions_url_chk CHECK (result_url ~* '^https?://'),
    CONSTRAINT submissions_status_chk CHECK (status IN ('submitted', 'approved', 'revision_requested')),
    CONSTRAINT submissions_revision_note_chk
        CHECK ((status = 'revision_requested') = (revision_note IS NOT NULL AND btrim(revision_note) <> '')),
    CONSTRAINT submissions_version_uq UNIQUE (project_id, version)
);
CREATE INDEX IF NOT EXISTS submissions_project_idx ON submissions (project_id, version DESC);

-- After completion each party rates the other (1..5), at most ONE review per reviewer per project.
CREATE TABLE IF NOT EXISTS reviews (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id  BIGINT NOT NULL REFERENCES projects (id) ON DELETE RESTRICT,
    reviewer_id BIGINT NOT NULL REFERENCES users (id)    ON DELETE RESTRICT,
    reviewee_id BIGINT NOT NULL REFERENCES users (id)    ON DELETE RESTRICT,
    rating      SMALLINT NOT NULL,
    comment     TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT reviews_rating_chk CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT reviews_not_self_chk CHECK (reviewer_id <> reviewee_id),
    CONSTRAINT reviews_comment_chk CHECK (comment IS NULL OR char_length(comment) <= 1000),
    CONSTRAINT reviews_one_per_reviewer_uq UNIQUE (project_id, reviewer_id)
);
CREATE INDEX IF NOT EXISTS reviews_reviewee_idx ON reviews (reviewee_id);

-- Rules that need data from other tables (all raise SQLSTATE 23514):
CREATE OR REPLACE FUNCTION fn_messages_before_insert() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_employer BIGINT; v_status TEXT; v_freelancer BIGINT;
BEGIN
    SELECT p.employer_id, p.status INTO v_employer, v_status FROM projects p WHERE p.id = NEW.project_id;
    IF NOT FOUND THEN RETURN NEW; END IF;      -- the foreign key reports the error
    SELECT pr.freelancer_id INTO v_freelancer FROM proposals pr
     WHERE pr.project_id = NEW.project_id AND pr.status = 'accepted';
    IF v_freelancer IS NULL THEN
        RAISE EXCEPTION 'A conversation exists only after a proposal was accepted' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.sender_id NOT IN (v_employer, v_freelancer) THEN
        RAISE EXCEPTION 'Only the project owner and the selected freelancer can write messages' USING ERRCODE = 'check_violation';
    END IF;
    IF v_status NOT IN ('in_progress', 'submitted', 'revision_requested', 'completed') THEN
        RAISE EXCEPTION 'Messages are closed for project status %', v_status USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_messages_before_insert ON messages;
CREATE TRIGGER trg_messages_before_insert BEFORE INSERT ON messages
    FOR EACH ROW EXECUTE FUNCTION fn_messages_before_insert();

CREATE OR REPLACE FUNCTION fn_submissions_before_insert() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_status TEXT; v_freelancer BIGINT;
BEGIN
    SELECT p.status INTO v_status FROM projects p WHERE p.id = NEW.project_id;
    IF NOT FOUND THEN RETURN NEW; END IF;
    SELECT pr.freelancer_id INTO v_freelancer FROM proposals pr
     WHERE pr.project_id = NEW.project_id AND pr.status = 'accepted';
    IF v_freelancer IS NULL OR NEW.freelancer_id <> v_freelancer THEN
        RAISE EXCEPTION 'Only the selected freelancer can submit work' USING ERRCODE = 'check_violation';
    END IF;
    IF v_status NOT IN ('in_progress', 'revision_requested') THEN
        RAISE EXCEPTION 'Work can be submitted only while the project is in_progress or revision_requested (now: %)', v_status
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status <> 'submitted' THEN
        RAISE EXCEPTION 'A new submission must start as submitted' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_submissions_before_insert ON submissions;
CREATE TRIGGER trg_submissions_before_insert BEFORE INSERT ON submissions
    FOR EACH ROW EXECUTE FUNCTION fn_submissions_before_insert();

CREATE OR REPLACE FUNCTION fn_submissions_before_update() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.project_id <> OLD.project_id OR NEW.freelancer_id <> OLD.freelancer_id
       OR NEW.version <> OLD.version OR NEW.description <> OLD.description
       OR NEW.result_url <> OLD.result_url OR NEW.submitted_at <> OLD.submitted_at THEN
        RAISE EXCEPTION 'The content of a submission cannot be changed (history is kept)' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.status <> 'submitted' AND NEW.status IS DISTINCT FROM OLD.status THEN
        RAISE EXCEPTION 'Submission status "%" is final', OLD.status USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_submissions_before_update ON submissions;
CREATE TRIGGER trg_submissions_before_update BEFORE UPDATE ON submissions
    FOR EACH ROW EXECUTE FUNCTION fn_submissions_before_update();

CREATE OR REPLACE FUNCTION fn_reviews_before_insert() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_employer BIGINT; v_status TEXT; v_freelancer BIGINT;
BEGIN
    SELECT p.employer_id, p.status INTO v_employer, v_status FROM projects p WHERE p.id = NEW.project_id;
    IF NOT FOUND THEN RETURN NEW; END IF;
    IF v_status <> 'completed' THEN
        RAISE EXCEPTION 'Reviews are possible only after the project is completed (now: %)', v_status USING ERRCODE = 'check_violation';
    END IF;
    SELECT pr.freelancer_id INTO v_freelancer FROM proposals pr
     WHERE pr.project_id = NEW.project_id AND pr.status = 'accepted';
    IF NOT (   (NEW.reviewer_id = v_employer   AND NEW.reviewee_id = v_freelancer)
            OR (NEW.reviewer_id = v_freelancer AND NEW.reviewee_id = v_employer)) THEN
        RAISE EXCEPTION 'Only the two parties of the project can review each other' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_reviews_before_insert ON reviews;
CREATE TRIGGER trg_reviews_before_insert BEFORE INSERT ON reviews
    FOR EACH ROW EXECUTE FUNCTION fn_reviews_before_insert();

COMMIT;

-- Check: expected result = 18 tables
SELECT count(*) AS tables FROM information_schema.tables WHERE table_schema = 'public';
