import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from database import SessionLocal, engine
import models, security

BASE_URL = "http://127.0.0.1:8000"

STATO_VISITA_DEFAULT = "Programmata"
STATO_PAGAMENTO_DEFAULT = "Da saldare"

ADMIN_EMAIL = "admin@nexamedica.it"
ADMIN_PASS = "admin123"

PAZIENTI = [
    {
        "email": "luca.verdi@email.it",
        "ruolo": "paziente",
        "nome": "Luca",
        "cognome": "Verdi",
        "sesso": "M",
        "codice_fiscale": "BNCMRO48B09C746L",
        "indirizzo_residenza": "Via Tiburtina 120, Roma",
        "indirizzo_domicilio": "Via Tiburtina 120, Roma",
        "recapito_telefonico": "3331234567",
        "password": "paziente123",
    },
    {
        "email": "giulia.neri@email.it",
        "ruolo": "paziente",
        "nome": "Giulia",
        "cognome": "Neri",
        "sesso": "F",
        "codice_fiscale": "VRDGLI92M55H501Z",
        "indirizzo_residenza": "Via Nomentana 45, Roma",
        "indirizzo_domicilio": "Via Nomentana 45, Roma",
        "recapito_telefonico": "3339876543",
        "password": "paziente123",
    },
    {
        "email": "mario.bianchi@email.it",
        "ruolo": "paziente",
        "nome": "Mario",
        "cognome": "Bianchi",
        "sesso": "M",
        "codice_fiscale": "SPSLCU85D12F839K",
        "indirizzo_residenza": "Via Gallia 75, Roma",
        "indirizzo_domicilio": "Via Gallia 75, Roma",
        "recapito_telefonico": "3478891023",
        "password": "paziente123",
    },
]

MEDICI = [
    {
        "email": "rossi@nexamedica.it",
        "ruolo": "medico",
        "nome": "Elena",
        "cognome": "Rossi",
        "matricola": "MED001",
        "specializzazione": "Cardiologia",
        "reparto": "Cardiologia",
        "password": "medico123",
    },
    {
        "email": "bianchi@nexamedica.it",
        "ruolo": "medico",
        "nome": "Andrea",
        "cognome": "Bianchi",
        "matricola": "MED002",
        "specializzazione": "Dermatologia",
        "reparto": "Dermatologia",
        "password": "medico123",
    },
    {
        "email": "ferretti@nexamedica.it",
        "ruolo": "medico",
        "nome": "Marco",
        "cognome": "Ferretti",
        "matricola": "MED003",
        "specializzazione": "Ortopedia",
        "reparto": "Ortopedia",
        "password": "medico123",
    },
]

PRESTAZIONI = [
    {"nome_visita": "Visita Cardiologica", "costo_base": 120.0, "specializzazione": "Cardiologia"},
    {"nome_visita": "Visita Dermatologica", "costo_base": 90.0, "specializzazione": "Dermatologia"},
    {"nome_visita": "Visita Ortopedica", "costo_base": 80.0, "specializzazione": "Ortopedia"},
    {"nome_visita": "Elettrocardiogramma (ECG)", "costo_base": 50.0, "specializzazione": "Cardiologia"},
]


def bootstrap_admin():
    """Crea l'account admin direttamente su DB se non esiste già."""
    models.Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        esistente = db.query(models.Account).filter(models.Account.email == ADMIN_EMAIL).first()
        if esistente:
            print(f"[SKIP DB] Admin '{ADMIN_EMAIL}' già presente.")
            return

        admin = models.Amministratore(
            email=ADMIN_EMAIL,
            ruolo=models.RuoloUtente.admin,
            hashed_password=security.get_password_hash(ADMIN_PASS),
            nome="Marco",
            cognome="Ferri",
            mansione=list(models.MansioneAmministratore)[0],
        )
        db.add(admin)
        db.commit()
        print(f"[OK DB] Creato admin '{ADMIN_EMAIL}'.")
    finally:
        db.close()


def api_login(email: str, password: str) -> str:
    """Effettua il login su /login (OAuth2 form) e restituisce il token JWT."""
    url = f"{BASE_URL}/login"
    form_data = urllib.parse.urlencode({"username": email, "password": password}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=form_data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            print(f"[OK {resp.status}] LOGIN {email}")
            return body["access_token"]
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise SystemExit(f"[ERR {e.code}] Login fallito per {email}: {err_body}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Impossibile raggiungere {BASE_URL}. Verifica che Uvicorn sia avviato. ({e.reason})")


def api_post(endpoint: str, payload: dict, token: Optional[str] = None) -> Optional[dict]:
    url = f"{BASE_URL}{endpoint}"
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            print(f"[OK {resp.status}] POST {endpoint}")
            return body
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        if e.code == 400:
            print(f"[SKIP 400] POST {endpoint} -> già presente ({err_body})")
        else:
            print(f"[ERR {e.code}] POST {endpoint} -> {err_body}")
        return None
    except urllib.error.URLError as e:
        raise SystemExit(f"Impossibile raggiungere {BASE_URL}. Verifica che Uvicorn sia avviato. ({e.reason})")


def api_get(endpoint: str, token: Optional[str] = None) -> list:
    url = f"{BASE_URL}{endpoint}"
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    print("--- 0. Bootstrap Admin (DB) & Login ---")
    bootstrap_admin()
    admin_token = api_login(ADMIN_EMAIL, ADMIN_PASS)

    print("\n--- 1. Pazienti (rotta pubblica) ---")
    for p in PAZIENTI:
        api_post("/pazienti/", p)

    print("\n--- 2. Medici (protetta: Admin) ---")
    for m in MEDICI:
        api_post("/medici/", m, token=admin_token)

    print("\n--- 3. Catalogo Prestazioni (protetta: Admin) ---")
    for pr in PRESTAZIONI:
        api_post("/prestazioni/", pr, token=admin_token)

    # Recupera gli ID reali presenti a DB
    pazienti_db = api_get("/pazienti/", token=admin_token)
    medici_db = api_get("/medici/")
    prestazioni_db = api_get("/prestazioni/")

    if not (pazienti_db and medici_db and prestazioni_db):
        print("\n[STOP] Mancano pazienti, medici o prestazioni nel DB: salto le prenotazioni.")
        return

    print("\n--- 4. Prenotazioni (protetta: Admin) ---")
    prenotazioni = [
        {
            "id_paziente": pazienti_db[0]["id_paziente"],
            "id_medico": medici_db[0]["id_medico"],
            "id_prestazione": prestazioni_db[0]["id_prestazione"],
            "data_prenotazione": "2026-11-24",
            "data_appuntamento": "2026-12-03",
            "luogo": "Ambulatorio A - Piano 1",
            "stato_visita": STATO_VISITA_DEFAULT,
            "stato_pagamento": STATO_PAGAMENTO_DEFAULT,
        },
        {
            "id_paziente": pazienti_db[1 % len(pazienti_db)]["id_paziente"],
            "id_medico": medici_db[1 % len(medici_db)]["id_medico"],
            "id_prestazione": prestazioni_db[1 % len(prestazioni_db)]["id_prestazione"],
            "data_prenotazione": "2026-11-24",
            "data_appuntamento": "2026-12-05",
            "luogo": "Ambulatorio B - Piano 2",
            "stato_visita": STATO_VISITA_DEFAULT,
            "stato_pagamento": STATO_PAGAMENTO_DEFAULT,
        },
        {
            "id_paziente": pazienti_db[2 % len(pazienti_db)]["id_paziente"],
            "id_medico": medici_db[2 % len(medici_db)]["id_medico"],
            "id_prestazione": prestazioni_db[2 % len(prestazioni_db)]["id_prestazione"],
            "data_prenotazione": "2026-11-24",
            "data_appuntamento": "2026-12-09",
            "luogo": "Ambulatorio C - Piano 1",
            "stato_visita": STATO_VISITA_DEFAULT,
            "stato_pagamento": STATO_PAGAMENTO_DEFAULT,
        },
    ]

    for pren in prenotazioni:
        api_post("/prenotazioni/", pren, token=admin_token)

    prenotazioni_db = api_get("/prenotazioni/", token=admin_token)
    if not prenotazioni_db:
        print("\n[STOP] Nessuna prenotazione nel DB: salto i referti.")
        return

    print("\n--- 5. Referti (protetta: Medico) ---")
    medico_token = api_login(MEDICI[0]["email"], MEDICI[0]["password"])

    referti = [
        {
            "id_prenotazione": prenotazioni_db[0]["id_prenotazione"],
            "data_emissione": "2026-12-03",
            "descrizione_sintomi": "Lieve affaticamento sotto sforzo e sporadiche palpitazioni.",
            "diagnosi": "Ritmo sinusale regolare nella norma. Consigliato controllo tra 6 mesi.",
        },
    ]

    if len(prenotazioni_db) >= 2:
        referti.append(
            {
                "id_prenotazione": prenotazioni_db[1]["id_prenotazione"],
                "data_emissione": "2026-12-05",
                "descrizione_sintomi": None,
                "diagnosi": "Visita specialistica di controllo nella norma. Nessuna terapia richiesta.",
            }
        )

    for ref in referti:
        api_post("/referti/", ref, token=medico_token)

    print("\nSeed completato con successo!")
    print("\n--- CREDENZIALI DI TEST ---")
    print(f"Admin:      {ADMIN_EMAIL} | {ADMIN_PASS}")
    print(f"Medico 1:   {MEDICI[0]['email']} | {MEDICI[0]['password']}")
    print(f"Paziente 1: {PAZIENTI[0]['email']} | {PAZIENTI[0]['password']}")


if __name__ == "__main__":
    main()