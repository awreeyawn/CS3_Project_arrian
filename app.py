# app.py
# ------
# This is the main file of the website's backend. It uses Flask, a small
# Python web framework, to receive requests from the browser (for example
# "show me the front page") and send back the right HTML page.
#
# Run it with:  python app.py
# Then open http://127.0.0.1:5000 in a browser.

import os

# load_dotenv reads the ".env" file (if there is one) and puts each
# NAME=value line into the environment, as if it had been set in the
# terminal. This is how settings like DATABASE_URL reach the app locally
# without ever being written into the code. On Render there's no .env file:
# the same settings are entered in Render's dashboard instead.
from dotenv import load_dotenv

# Flask: the class that creates our web application.
# render_template: a helper that loads an HTML file from the "templates"
# folder, fills in any {{ ... }} placeholders, and returns it as a response.
from flask import Flask, render_template

# Our own database helpers (see db.py).
import db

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


# The log in / sign up page.
# For now this only SHOWS the form (a "GET" request, which is what a browser
# sends when you click a link or type the address). Submitting the form sends
# a "POST" request, which this route doesn't accept yet, so clicking either
# button shows "Method Not Allowed" until the next commits add that part.
@app.route("/login")
def login():
    return render_template("login.html")


# This block only runs when the file is started directly with
# "python app.py" (not when it's imported by another program).
if __name__ == "__main__":
    # Start Flask's built-in development server on http://127.0.0.1:5000.
    # debug=True automatically reloads the server when you save a file and
    # shows detailed error pages. It is ONLY for working on your own
    # computer: it must be turned off before the site is ever made public,
    # because the debug page can let visitors run code on the server.
    app.run(debug=True)
