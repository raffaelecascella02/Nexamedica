"""
Configurazione letta dalle variabili d'ambiente (file backend/.env, escluso dal repository).
I valori sensibili, come la chiave di firma dei token, non sono scritti nel codice.
"""
import os
import secrets
import warnings

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Chiave di firma dei token JWT. Senza .env se ne genera una casuale a ogni avvio:
# l'API funziona, ma i token rilasciati prima di un riavvio non sono più validi.
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    SECRET_KEY = secrets.token_urlsafe(32)
    warnings.warn("SECRET_KEY non impostata in backend/.env: generata una chiave temporanea valida fino al riavvio.")

ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# Origini autorizzate dalla policy CORS, separate da virgola
CORS_ORIGINS = [
    origine.strip()
    for origine in os.getenv(
        "CORS_ORIGINS",
        "http://127.0.0.1:5500,http://localhost:5500,http://127.0.0.1:3000,http://localhost:3000",
    ).split(",")
    if origine.strip()
]
