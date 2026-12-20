from supabase import Client, create_client
from app.config import SUPABASE_URL, SUPABASE_KEY

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Faltan las variables SUPABASE_URL o SUPABASE_KEY en el .env")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
