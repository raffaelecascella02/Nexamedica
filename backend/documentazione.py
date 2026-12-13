"""
Metadati per la documentazione OpenAPI (Swagger UI su /docs, ReDoc su /redoc).
Le risposte di errore di ogni rotta sono ricavate dai codici che la rotta può effettivamente restituire.
"""

DESCRIZIONE_API = """
API REST del poliambulatorio **Nexamedica**: gestione di pazienti, medici, catalogo delle prestazioni,
prenotazioni e referti, con controllo degli accessi basato sui ruoli (**admin**, **medico**, **paziente**).

### Autenticazione
1. `POST /login` con email (nel campo `username`) e password restituisce un **token JWT**.
2. Il token va inviato nell'header `Authorization: Bearer <token>`.
   In questa pagina basta premere **Authorize** e inserire email e password.

### Convenzioni
* Date in formato ISO 8601 (`AAAA-MM-GG`); la localizzazione avviene nel frontend.
* `400` regola di dominio violata (es. transizione di stato non consentita) · `401` token assente o non valido ·
  `403` ruolo o titolarità insufficienti · `404` risorsa inesistente ·
  `409` conflitto con dati già presenti (duplicati) o collegati (eliminazione bloccata) · `422` dati non validi.
"""

TAG_METADATA = [
    {"name": "Autenticazione", "description": "Login con rilascio del token JWT e profilo dell'utente autenticato."},
    {"name": "Pazienti", "description": "Anagrafica dei pazienti. La registrazione è pubblica; codice fiscale, data di nascita e sesso devono essere coerenti."},
    {"name": "Medici", "description": "Anagrafica dei medici, gestita dall'amministrazione."},
    {"name": "Catalogo prestazioni", "description": "Prestazioni erogabili con tariffa base e specializzazione richiesta."},
    {"name": "Prenotazioni", "description": "Prenotazioni delle visite e loro ciclo di vita: In attesa → Programmata → Completata, oppure Cancellata."},
    {"name": "Referti", "description": "Referti clinici, emessi solo dal medico titolare della visita e dopo la visita stessa."},
    {"name": "Sistema", "description": "Verifica dello stato del servizio."},
]

_DESCRIZIONI_ERRORI = {
    400: "Regola di dominio violata (es. transizione di stato non consentita, medico non abilitato alla prestazione)",
    401: "Token assente, scaduto o non valido",
    403: "Ruolo non autorizzato o risorsa di un altro utente",
    404: "Risorsa non trovata",
    409: "Conflitto con dati collegati o già presenti",
}


def errori(*codici: int) -> dict:
    """
    Costruisce il parametro `responses` di una rotta a partire dai codici di errore che può restituire.
    Il 422 è escluso: FastAPI lo documenta già su ogni rotta con lo schema dell'errore di validazione.
    """
    return {codice: {"description": _DESCRIZIONI_ERRORI[codice]} for codice in sorted(set(codici)) if codice != 422}
