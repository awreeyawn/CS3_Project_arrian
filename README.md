# CS3_Project_arrian

## Running locally

1. Install PostgreSQL (https://www.postgresql.org/download/) and create a
   database user and database for development. In `psql`, run:

   ```
   CREATE USER forum_dev WITH PASSWORD 'devpassword';
   CREATE DATABASE forum_dev OWNER forum_dev;
   ```

2. Set up Python and the project's packages:

   ```
   python3 -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env`. Change `DATABASE_URL` if you used a
   different username, password or database name, and replace `SECRET_KEY`
   with your own random value, generated with:

   ```
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

4. Create the database tables (safe to run again at any time):

   ```
   flask --app app init-db
   ```

5. Start the site:

   ```
   python app.py
   ```

   Then open http://127.0.0.1:5000
