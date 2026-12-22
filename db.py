# db.py
# -----
# Everything to do with talking to the PostgreSQL database lives here, so the
# rest of the app never has to know how the connection is made.
#
# How it works, in short:
#   1. The database's address and login come from the DATABASE_URL setting,
#      never from the code itself (so passwords are never committed to git).
#   2. The first time a request needs the database, get_db() opens a
#      connection and keeps it on Flask's "g" object for the rest of that
#      request.
#   3. When the request finishes, close_db() closes the connection.
#   4. "flask --app app init-db" creates the tables described in schema.sql.

# click: the library Flask uses to build command-line commands (like init-db).
import click
# psycopg: the driver that lets Python send SQL to PostgreSQL.
import psycopg
# dict_row makes query results come back as dictionaries, so we can write
# row["username"] instead of remembering that username is column number 1.
from psycopg.rows import dict_row
# current_app: the Flask app handling the current request.
# g: a place to store things for the length of ONE request; it's emptied
#    automatically when the request ends.
from flask import current_app, g


def get_db():
    """Return a database connection for the current request.

    The connection is opened the first time this is called during a request
    and reused for any later calls in that same request, so a page that runs
    several queries only connects once.
    """
    if "db" not in g:
        # DATABASE_URL looks like:
        #   postgresql://USERNAME:PASSWORD@HOST:PORT/DATABASE_NAME
        # Locally it comes from the .env file; on Render it's set in the
        # service's environment settings.
        database_url = current_app.config["DATABASE_URL"]
        g.db = psycopg.connect(database_url, row_factory=dict_row)
    return g.db


def close_db(error=None):
    """Close this request's database connection, if one was opened.

    Flask calls this automatically at the end of every request (see
    init_app below). "error" is filled in by Flask if the request crashed;
    we close the connection either way.
    """
    # pop() removes "db" from g and returns it, or returns None if this
    # request never used the database.
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the database tables by running the SQL in schema.sql."""
    db = get_db()
    # open_resource opens a file relative to the app's folder.
    with current_app.open_resource("schema.sql") as f:
        # The file is read as bytes, so decode it into normal text first.
        db.execute(f.read().decode("utf-8"))
    # Changes to the database aren't saved until they're committed.
    db.commit()


# @click.command("init-db") turns the function below into a terminal command.
# Run it with:  flask --app app init-db
@click.command("init-db")
def init_db_command():
    """Create the tables (safe to run more than once: existing data is kept)."""
    init_db()
    click.echo("Database tables are ready.")


def init_app(app):
    """Connect this file's functions to the Flask app (called from app.py)."""
    # Run close_db at the end of every request.
    app.teardown_appcontext(close_db)
    # Make "init-db" available as a "flask" terminal command.
    app.cli.add_command(init_db_command)
