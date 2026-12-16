"""
Create / upgrade all tables in your Supabase Postgres database.
The API also does this automatically on startup, so running it by hand is
optional. Usage (from the backend/ folder, with your venv active):
    python create_tables.py
"""
from app import migrate

migrate.run()
print("Tables created / upgraded. Check Supabase's Table Editor to confirm.")
