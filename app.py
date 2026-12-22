# app.py
# ------
# This is the main file of the website's backend. It uses Flask, a small
# Python web framework, to receive requests from the browser (for example
# "show me the front page") and send back the right HTML page.
#
# Run it with:  python app.py
# Then open http://127.0.0.1:5000 in a browser.

import os
# re: Python's "regular expressions" module, used below to check that a
# username only contains allowed characters.
import re

# load_dotenv reads the ".env" file (if there is one) and puts each
# NAME=value line into the environment, as if it had been set in the
# terminal. This is how settings like DATABASE_URL reach the app locally
# without ever being written into the code. On Render there's no .env file:
# the same settings are entered in Render's dashboard instead.
from dotenv import load_dotenv

# Flask: the class that creates our web application.
# render_template: a helper that loads an HTML file from the "templates"
# folder, fills in any {{ ... }} placeholders, and returns it as a response.
# request: holds everything about the request currently being handled,
# including the form the user submitted (request.form).
# session: remembers things about a visitor between page loads (here: which
#   user is logged in). Flask stores it in a cookie in the visitor's browser,
#   signed with SECRET_KEY so that it can't be edited or forged (see below).
# g: a place to store things for the length of ONE request (here: the
#   logged-in user's details, so every page and template can use them).
# redirect: sends the browser to a different page.
from flask import Flask, g, redirect, render_template, request, session
# CSRFProtect (from the Flask-WTF package) adds protection against
# "cross-site request forgery" to every form on the site; CSRFError is the
# error it raises when a form arrives without a valid token. See below.
from flask_wtf.csrf import CSRFError, CSRFProtect
# psycopg's error types, so we can recognise the specific error PostgreSQL
# raises when a username is already taken.
from psycopg import errors
# generate_password_hash turns a password into a "hash": a scrambled string
# that can't be turned back into the password. It comes with Flask (from
# its Werkzeug library) and uses scrypt, an algorithm built to be slow on
# purpose, so an attacker who steals the database can only try a handful of
# password guesses per second instead of billions. It also adds a random
# "salt" to every hash, so two users with the same password still get
# completely different hashes.
# check_password_hash does the opposite check at login: it hashes the typed
# password the same way (with the same salt) and tells us whether the result
# matches the stored hash.
from werkzeug.security import check_password_hash, generate_password_hash
# ProxyFix: see the "Running behind a proxy" section below.
from werkzeug.middleware.proxy_fix import ProxyFix

# Our own database helpers (see db.py). get_db gives us the database
# connection for the current request.
import db
from db import get_db

# Load .env before anything reads the settings below.
load_dotenv()

# Create the web application object.
# __name__ tells Flask where this file lives, so it knows to look for the
# "templates" folder (HTML pages) and "static" folder (CSS, JS, images)
# right next to it.
app = Flask(__name__)

# Store the database address in the app's settings so db.py can find it.
# os.environ["DATABASE_URL"] (with square brackets) deliberately crashes with
# a clear "KeyError: DATABASE_URL" if the setting is missing, instead of
# starting a site that can't reach its database.
app.config["DATABASE_URL"] = os.environ["DATABASE_URL"]

# SECRET_KEY is a long random string that Flask uses to sign the session
# cookie. The cookie itself is readable by the browser, but the signature
# means any change to it (for example, editing it to claim to be a different
# user) is detected and the cookie is thrown away. Anyone who knew the key
# could forge a login as any user, so it is kept out of the code and out of
# git, in .env locally and in Render's settings when deployed. Like
# DATABASE_URL, a missing key stops the app with a clear KeyError.
app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]
# HttpOnly: JavaScript running on the page can't read the session cookie,
# so even if an attacker managed to inject a script, it couldn't steal it.
# (Flask already defaults to this; it's set here to make it explicit.)
app.config["SESSION_COOKIE_HTTPONLY"] = True
# SameSite=Lax: the browser won't attach the session cookie when another
# website tries to submit a form to our site in the background. This is a
# first layer of protection against "cross-site request forgery" (CSRF),
# where a malicious site makes your browser act on our site as you.
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# CSRF protection, the second and main layer against forged form submissions.
# How the attack works: you're logged in to our site, then visit a malicious
# site that contains a hidden form pointing at our site (for example, one
# that would make a forum post as you). Your browser would send our site's
# cookie along with it, so without protection we'd think you submitted it.
#
# How CSRFProtect stops it:
#   1. Every page with a form includes a hidden field holding a random
#      "CSRF token" (templates add it with csrf_token(), see login.html and
#      base.html). The token is tied to the visitor's session.
#   2. On every POST request, CSRFProtect checks that the submitted token
#      matches. If it's missing or wrong, the request is rejected before our
#      route function ever runs.
# A malicious site can't read our pages, so it can't know the token, so its
# forged forms always fail the check.
csrf = CSRFProtect(app)

# Running behind a proxy (Render).
# The login rate limit below counts failed attempts per IP address. Locally,
# request.remote_addr is the visitor's real address. On Render, every request
# first passes through Render's own server (a "proxy"), so remote_addr would
# be the proxy's address for EVERY visitor, and 10 failed logins from anyone
# would lock everyone out. The proxy puts the real address in a header called
# X-Forwarded-For; ProxyFix copies it into remote_addr.
# This is only switched on when BEHIND_PROXY=1 is set (in Render's settings),
# because without a proxy in front, visitors could write a fake
# X-Forwarded-For header themselves and dodge the limit.
# x_for=1 means "trust exactly one proxy": the one Render puts in front of us.
if os.environ.get("BEHIND_PROXY") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)

# Hook the database helpers into the app: close connections after each
# request and register the "flask --app app init-db" command.
db.init_app(app)


# @app.before_request runs this function at the start of EVERY request,
# before the page's own route function.
@app.before_request
def load_logged_in_user():
    """Look up the logged-in user (if any) and store them in g.user.

    After this runs, g.user is either a dictionary like
    {"id": 3, "username": "Arrian"}, or None if nobody is logged in.
    Templates can use it too (base.html uses it to change the navbar).
    """
    # session.get returns None if the visitor hasn't logged in.
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return
    # Fetch the user's current details from the database. Only the columns
    # we need are selected; the password hash is never loaded here.
    # fetchone() returns the first matching row, or None if there isn't one
    # (for example, if the account was deleted after they logged in).
    g.user = get_db().execute(
        "SELECT id, username FROM users WHERE id = %s", (user_id,)
    ).fetchone()


# If a form fails the CSRF check, show a short explanation instead of a
# confusing error page. This also happens innocently if a page was left open
# for a long time (tokens expire after an hour) or the user logged out in
# another tab. The "400" is the HTTP status code for "bad request".
@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    return "This form has expired or is invalid. Go back, refresh the page and try again.", 400


# A "route" connects a URL path to a Python function.
# @app.route("/") means: when someone visits the root of the site
# (http://127.0.0.1:5000/), run the home() function below.
@app.route("/")
def home():
    # Find templates/index.html, process it, and send it to the browser.
    return render_template("index.html")


# The benchmark page. For now this only SHOWS the form (GET). Saving the
# submitted benchmark (POST) will be added once all the pages are built, so
# submitting the form shows "Method Not Allowed" until then.
@app.route("/benchmark")
def benchmark():
    return render_template("benchmark.html")


# Rules for new accounts. Keeping them here makes them easy to find and change.
USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 30
# A pattern that a username must match completely:
#   ^ and $ mean "from the very start to the very end of the text",
#   [A-Za-z0-9_-] means "one letter, digit, underscore or hyphen",
#   + means "one or more of those".
# So spaces, symbols and look-alike characters from other alphabets (which
# could be used to imitate another user's name) are all rejected.
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
PASSWORD_MIN_LENGTH = 8
# An upper limit stops someone from submitting a huge "password" that would
# make the server spend a long time hashing it.
PASSWORD_MAX_LENGTH = 128


def check_new_account(username, password):
    """Check a new username and password against the rules above.

    Returns an error message to show the user if something is wrong, or None
    if everything is fine. These checks always run on the server: the
    browser's own checks (like "required" in the HTML) are just a
    convenience, because anyone can send a request without using our form.
    """
    if not USERNAME_MIN_LENGTH <= len(username) <= USERNAME_MAX_LENGTH:
        return f"Username must be {USERNAME_MIN_LENGTH} to {USERNAME_MAX_LENGTH} characters long."
    if not USERNAME_PATTERN.match(username):
        return "Username can only contain letters, numbers, underscores (_) and hyphens (-)."
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        return f"Password must be {PASSWORD_MIN_LENGTH} to {PASSWORD_MAX_LENGTH} characters long."
    return None


def create_account(username, password):
    """Save a new account in the database.

    Returns an error message if the username is already taken, or None if
    the account was created.
    """
    database = get_db()
    try:
        # The %s placeholders are filled in by psycopg, which sends the
        # values to PostgreSQL separately from the SQL command itself. This
        # is called a "parameterized query". Because the values never become
        # part of the command, a username like  x'); DROP TABLE users; --
        # is stored as plain text instead of being run as SQL. (Building the
        # SQL by gluing strings together would allow that attack, which is
        # called "SQL injection".)
        database.execute(
            "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
            (username, generate_password_hash(password)),
        )
        # Save the new row permanently.
        database.commit()
    except errors.UniqueViolation:
        # schema.sql makes usernames unique (ignoring upper/lower case), so
        # PostgreSQL refuses the INSERT if the name is taken. We let the
        # database enforce this rather than checking first ourselves: if two
        # people signed up with the same name at the same moment, a
        # "check, then insert" approach could let both through.
        # rollback() cancels the failed INSERT so the connection is usable again.
        database.rollback()
        return "That username is already taken."
    return None


# A real password hash for a made-up password, used by log_in below when the
# username doesn't exist (see the comment there for why).
DUMMY_PASSWORD_HASH = generate_password_hash("not-a-real-password")


# Login rate limiting: limits on failed login attempts, to stop attackers
# from guessing passwords by trying thousands of them.
# Within any LOGIN_WINDOW_MINUTES-long period:
#   - one IP address may fail at most MAX_FAILED_LOGINS_PER_IP times
#     (stops one computer guessing at many accounts), and
#   - one account may be failed at most MAX_FAILED_LOGINS_PER_ACCOUNT times,
#     from all IP addresses combined (stops many computers guessing at one
#     account's password).
# Once a limit is hit, logging in is refused until older failures fall out of
# the window. Trade-off: someone deliberately failing logins on another
# user's account can lock that user out for up to 15 minutes, which is
# acceptable for now.
LOGIN_WINDOW_MINUTES = 15
MAX_FAILED_LOGINS_PER_IP = 10
MAX_FAILED_LOGINS_PER_ACCOUNT = 10


def too_many_failed_logins(username, ip_address):
    """Return True if this IP address or this account has hit a limit above."""
    database = get_db()
    # Count recent failures from this IP address. "make_interval(mins => %s)"
    # turns our number of minutes into a PostgreSQL time span, so the WHERE
    # clause means "attempted within the last 15 minutes". The index created
    # in schema.sql makes this count fast even with lots of rows.
    # The result looks like {"count": 3}.
    ip_failures = database.execute(
        """
        SELECT COUNT(*) AS count FROM failed_logins
        WHERE ip_address = %s
          AND attempted_at > NOW() - make_interval(mins => %s)
        """,
        (ip_address, LOGIN_WINDOW_MINUTES),
    ).fetchone()["count"]
    # Count recent failures for this username (stored in lower case, so
    # "Arrian" and "arrian" count as the same account).
    account_failures = database.execute(
        """
        SELECT COUNT(*) AS count FROM failed_logins
        WHERE username = LOWER(%s)
          AND attempted_at > NOW() - make_interval(mins => %s)
        """,
        (username, LOGIN_WINDOW_MINUTES),
    ).fetchone()["count"]
    return (
        ip_failures >= MAX_FAILED_LOGINS_PER_IP
        or account_failures >= MAX_FAILED_LOGINS_PER_ACCOUNT
    )


def record_failed_login(username, ip_address):
    """Save a failed login attempt, and tidy away old ones."""
    database = get_db()
    database.execute(
        "INSERT INTO failed_logins (username, ip_address) VALUES (LOWER(%s), %s)",
        (username, ip_address),
    )
    # Failures older than a day can never count towards a limit again, so
    # delete them. This keeps the table small, and means the usernames (and
    # IP addresses) people typed aren't kept around longer than needed.
    database.execute(
        "DELETE FROM failed_logins WHERE attempted_at < NOW() - INTERVAL '1 day'"
    )
    database.commit()


def log_in(username, password):
    """Check a username and password, and log the user in if they match.

    Returns an error message if the login failed, or None if it worked.
    """
    # The visitor's IP address (see "Running behind a proxy" above).
    ip_address = request.remote_addr

    # Check the rate limits BEFORE looking at the password at all. While a
    # limit is hit, even the correct password is refused, so an attacker
    # learns nothing from further guesses.
    if too_many_failed_logins(username, ip_address):
        return f"Too many failed login attempts. Please wait {LOGIN_WINDOW_MINUTES} minutes and try again."

    # Find the account. LOWER() on both sides makes the match ignore
    # upper/lower case, the same way usernames are kept unique in schema.sql,
    # so "arrian" logs in to the "Arrian" account.
    user = get_db().execute(
        "SELECT id, password_hash FROM users WHERE LOWER(username) = LOWER(%s)",
        (username,),
    ).fetchone()

    if user is None:
        # No such user. We still check the password against a dummy hash,
        # which takes the same time as a real check. Otherwise "no such
        # user" would answer noticeably faster than "wrong password", and an
        # attacker could time the responses to find out which usernames exist.
        check_password_hash(DUMMY_PASSWORD_HASH, password)
        is_correct = False
    else:
        is_correct = check_password_hash(user["password_hash"], password)

    if not is_correct:
        # Remember this failure for the rate limits above.
        record_failed_login(username, ip_address)
        # The same message whether the username or the password was wrong,
        # so the page doesn't reveal which usernames have accounts.
        return "Incorrect username or password."

    # Success. Clear out anything left in the session from before, then
    # remember the user's id. From now on, every request from this browser
    # carries the signed session cookie, and load_logged_in_user turns it
    # back into g.user.
    session.clear()
    session["user_id"] = user["id"]
    return None


# The log in / sign up page.
# methods=["GET", "POST"] lets this route handle two kinds of request:
#   GET:  the browser asking to see the page (clicking a link, typing the address).
#   POST: the browser sending the filled-in form (clicking one of the buttons).
@app.route("/login", methods=["GET", "POST"])
def login():
    # Already logged in? There's nothing to do here, so go to the front page.
    if g.user is not None:
        return redirect("/")

    # Just visiting the page: show the empty form.
    if request.method == "GET":
        return render_template("login.html")

    # The form was submitted. request.form holds its fields, looked up by
    # each input's name="..." in login.html. .get(..., "") returns an empty
    # string instead of crashing if a field is missing (for example, if the
    # request didn't come from our form).
    # .strip() removes accidental spaces from the start and end of the username.
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    # Which button was clicked: "login" or "signup" (see the buttons' value="...").
    action = request.form.get("action")

    if action == "signup":
        # Check the rules first, then try to save the account. Either step
        # can return an error message; "or" moves on to create_account only
        # if check_new_account found no problem.
        error = check_new_account(username, password) or create_account(username, password)
        if error:
            # Show the form again with the error. The username is passed back
            # so the user doesn't have to retype it; the password is never
            # sent back to the page.
            return render_template("login.html", error=error, username=username)
        return render_template("login.html", message="Account created. You can now log in.")

    # Otherwise, the "Log in" button was clicked.
    error = log_in(username, password)
    if error:
        return render_template("login.html", error=error, username=username)
    # Logged in: send the browser to the front page. Redirecting (rather than
    # showing a page straight away) means refreshing the page afterwards
    # doesn't ask to re-submit the login form.
    return redirect("/")


# Log out. This only accepts POST (a form button in the navbar), not GET (a
# plain link). Otherwise any other website could log you out just by
# including a link or image pointing at /logout.
@app.route("/logout", methods=["POST"])
def logout():
    # Forget everything in the session, including user_id, so the browser is
    # no longer logged in.
    session.clear()
    return redirect("/")


# This block only runs when the file is started directly with
# "python app.py" (not when it's imported by another program).
if __name__ == "__main__":
    # Start Flask's built-in development server on http://127.0.0.1:5000.
    # debug=True automatically reloads the server when you save a file and
    # shows detailed error pages. It is ONLY for working on your own
    # computer: it must be turned off before the site is ever made public,
    # because the debug page can let visitors run code on the server.
    app.run(debug=True)
