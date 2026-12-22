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
from flask import Flask, render_template, request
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
from werkzeug.security import generate_password_hash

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

# Hook the database helpers into the app: close connections after each
# request and register the "flask --app app init-db" command.
db.init_app(app)


# A "route" connects a URL path to a Python function.
# @app.route("/") means: when someone visits the root of the site
# (http://127.0.0.1:5000/), run the home() function below.
@app.route("/")
def home():
    # Find templates/index.html, process it, and send it to the browser.
    return render_template("index.html")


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


# The log in / sign up page.
# methods=["GET", "POST"] lets this route handle two kinds of request:
#   GET:  the browser asking to see the page (clicking a link, typing the address).
#   POST: the browser sending the filled-in form (clicking one of the buttons).
@app.route("/login", methods=["GET", "POST"])
def login():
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

    # The "Log in" button isn't handled yet; that's the next commit.
    return render_template("login.html", error="Logging in isn't available yet.", username=username)


# This block only runs when the file is started directly with
# "python app.py" (not when it's imported by another program).
if __name__ == "__main__":
    # Start Flask's built-in development server on http://127.0.0.1:5000.
    # debug=True automatically reloads the server when you save a file and
    # shows detailed error pages. It is ONLY for working on your own
    # computer: it must be turned off before the site is ever made public,
    # because the debug page can let visitors run code on the server.
    app.run(debug=True)
