SET client_encoding = 'UTF8';
-- =====================================================================
-- MVP database changes (assignment 4). SAFE to run on your existing database:
-- it does NOT delete any data and can be run more than once.
--   1) adds the table used for rate limiting (HTTP 429) of login / forgot-password
--   2) makes the 5 sample accounts loginable (older seed.sql used another hash format)
-- Run in pgAdmin: Query Tool on your database -> Open File -> this file -> F5
-- =====================================================================
BEGIN;

CREATE TABLE IF NOT EXISTS rate_limit_events (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bucket     VARCHAR(30)  NOT NULL,
    subject    VARCHAR(254) NOT NULL,
    created_at TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS rate_limit_events_lookup_idx ON rate_limit_events (bucket, subject, created_at);

-- Development sample accounts only (passwords: Sample#Pass0 ... Sample#Pass4).
UPDATE users SET password_hash = 'pbkdf2:sha256:600000$I0sAu185gRX7oDZl$d930d9ca84f0672623fe0f689d79b0b6312f25a6c4e75891c11b936977b700a0'
 WHERE email = 'admin@marketplace.test' AND password_hash LIKE '$2b$%';
UPDATE users SET password_hash = 'pbkdf2:sha256:600000$VP478sgWotN3Klb3$e69f7c04984228cb3dd0814c6ad86699e1b173b8b41584ac5bbb0e02f97d3b8b'
 WHERE email = 'ali.ahmadi@example.com' AND password_hash LIKE '$2b$%';
UPDATE users SET password_hash = 'pbkdf2:sha256:600000$sniyO0fOAfEEYmnT$32df9618054ea96194bbb89f52d7d22f2895b5be19e16c8d8ce1480d1c6f201e'
 WHERE email = 'sara.karimi@example.com' AND password_hash LIKE '$2b$%';
UPDATE users SET password_hash = 'pbkdf2:sha256:600000$Le8pXIWBpMAedPVR$2367ac7173f96226d6e071d603306d859dc4a81fa4b42016dcd894c876abea9b'
 WHERE email = 'reza.mohammadi@example.com' AND password_hash LIKE '$2b$%';
UPDATE users SET password_hash = 'pbkdf2:sha256:600000$H3pGVtJN30Pj5SuA$10d768da156613aced30864f5eb214528d93a026dcf618e71b116b4162523a2d'
 WHERE email = 'maryam.hosseini@example.com' AND password_hash LIKE '$2b$%';

COMMIT;

-- Check: expected result = 15 tables
SELECT count(*) AS tables FROM information_schema.tables WHERE table_schema = 'public';
