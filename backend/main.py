"""
Punto di ingresso dell'API Nexamedica: crea l'applicazione FastAPI, configura CORS e documentazione
e registra un router per ciascuna risorsa. La logica delle rotte è nel pacchetto `routers/`,
le regole di dominio condivise in `servizi.py`.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import models
from database import engine
from documentazione import DESCRIZIONE_API, TAG_METADATA
from routers import auth, medici, pazienti, prenotazioni, prestazioni, referti

models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Nexamedica API",
    description=DESCRIZIONE_API,
    version="1.0.0",
    openapi_tags=TAG_METADATA,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (auth.router, pazienti.router, medici.router, prestazioni.router, prenotazioni.router, referti.router):
    app.include_router(router)


@app.get("/", tags=["Sistema"], summary="Stato del servizio")
def read_root():
    return {"stato": "Online", "messaggio": "Database Nexamedica inizializzato con successo!"}
