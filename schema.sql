-- schema.sql
-- ----------
-- Describes the tables in the PostgreSQL database.
-- Run with:  flask --app app init-db
--
-- Every statement uses "IF NOT EXISTS", so running init-db again later
-- (for example after adding a new table) never deletes existing data.

-- USERS: one row per account.
CREATE TABLE IF NOT EXISTS users (
    -- A unique number for each user, picked automatically by PostgreSQL
    -- (1, 2, 3, ...). Other tables (like forum posts) will use this number
    -- to point at the user who wrote them.
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- The name the user logs in with and that's shown on their posts.
    -- NOT NULL means every account must have one.
    username TEXT NOT NULL,

    -- The user's password is NEVER stored. Only a "hash" of it is: a
    -- scrambled version made by a one-way function, so even someone who
    -- reads the database can't turn it back into the real password. At
    -- login we hash what the user typed and compare the two hashes.
    password_hash TEXT NOT NULL,

    -- When the account was created. DEFAULT NOW() fills it in automatically.
    -- TIMESTAMPTZ stores the time zone too, so times are never ambiguous.
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Make usernames unique, ignoring upper/lower case. Without LOWER(), "Arrian"
-- and "arrian" could both register, letting someone pose as another user.
-- An index also makes looking a user up by name fast.
CREATE UNIQUE INDEX IF NOT EXISTS users_username_lower_idx
    ON users (LOWER(username));

-- FAILED_LOGINS: one row per failed login attempt, used to limit how many
-- times someone can guess a password (see "Login rate limiting" in app.py).
-- Rows older than a day are deleted automatically by app.py.
CREATE TABLE IF NOT EXISTS failed_logins (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- The username that was typed, in lower case. This is deliberately not
    -- linked to the users table, because failed attempts are often for
    -- usernames that don't exist.
    username TEXT NOT NULL,

    -- The IP address (the internet address of the visitor's network) the
    -- attempt came from.
    ip_address TEXT NOT NULL,

    -- When the attempt happened. Filled in automatically.
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes let PostgreSQL quickly find "failures from this IP address (or for
-- this username) in the last 15 minutes" without reading the whole table.
CREATE INDEX IF NOT EXISTS failed_logins_ip_idx
    ON failed_logins (ip_address, attempted_at);
CREATE INDEX IF NOT EXISTS failed_logins_username_idx
    ON failed_logins (username, attempted_at);
