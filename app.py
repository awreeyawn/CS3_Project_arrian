# app.py
# ------
# This is the main file of the website's backend. It uses Flask, a small
# Python web framework, to receive requests from the browser (for example
# "show me the front page") and send back the right HTML page.
#
# Run it with:  python app.py
# Then open http://127.0.0.1:5000 in a browser.

# Flask: the class that creates our web application.
# render_template: a helper that loads an HTML file from the "templates"
# folder, fills in any {{ ... }} placeholders, and returns it as a response.
from flask import Flask, render_template

# Create the web application object.
# __name__ tells Flask where this file lives, so it knows to look for the
# "templates" folder (HTML pages) and "static" folder (CSS, JS, images)
# right next to it.
app = Flask(__name__)


# A "route" connects a URL path to a Python function.
# @app.route("/") means: when someone visits the root of the site
# (http://127.0.0.1:5000/), run the home() function below.
@app.route("/")
def home():
    # Find templates/index.html, process it, and send it to the browser.
    return render_template("index.html")


# This block only runs when the file is started directly with
# "python app.py" (not when it's imported by another program).
if __name__ == "__main__":
    # Start Flask's built-in development server on http://127.0.0.1:5000.
    # debug=True automatically reloads the server when you save a file and
    # shows detailed error pages. It is ONLY for working on your own
    # computer: it must be turned off before the site is ever made public,
    # because the debug page can let visitors run code on the server.
    app.run(debug=True)
