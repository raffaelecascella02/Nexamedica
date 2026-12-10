import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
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
        "data_nascita": "1985-04-12",
        "codice_fiscale": "VRDLCU85D12H501X",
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
        "data_nascita": "1992-08-15",
        "codice_fiscale": "NREGLI92M55H501N",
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
        "data_nascita": "1948-02-09",
        "codice_fiscale": "BNCMRA48B09F839U",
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


def giorni_lavorativi(partenza: date, quanti: int, verso_futuro: bool) -> list:
    """Restituisce i primi `quanti` giorni feriali dopo (o prima di) `partenza`, esclusa la data stessa."""
    passo = timedelta(days=1 if verso_futuro else -1)
    giorni, giorno = [], partenza
    while len(giorni) < quanti:
        giorno += passo
        if giorno.weekday() < 5:
            giorni.append(giorno)
    return giorni


def seed_storico(paz: dict, med: dict, pre: dict):
    """
    Inserisce visite già avvenute direttamente su DB: le API, correttamente, non accettano
    appuntamenti nel passato. Serve a popolare referti e dashboard con dati realistici.
    """
    db = SessionLocal()
    try:
        if db.query(models.Referto).count() > 0:
            print("[SKIP DB] Storico già presente.")
            return

        passati = giorni_lavorativi(date.today(), 40, verso_futuro=False)
        costi = {pr.id_prestazione: pr.costo_base for pr in db.query(models.CatalogoPrestazioni).all()}
        reparti = {m.id_medico: m.reparto for m in db.query(models.Medico).all()}

        storico = [
            # (paziente, medico, prestazione, giorno passato, pagamento, sintomi, diagnosi)
            ("luca.verdi@email.it", "rossi@nexamedica.it", "Visita Cardiologica", passati[38], "Saldato",
             "Palpitazioni sporadiche sotto sforzo.", "Ritmo sinusale regolare. Controllo tra 6 mesi."),
            ("mario.bianchi@email.it", "ferretti@nexamedica.it", "Visita Ortopedica", passati[30], "Saldato",
             "Dolore al ginocchio destro dopo attività sportiva.", "Lieve tendinopatia rotulea. Riposo e fisioterapia."),
            ("giulia.neri@email.it", "bianchi@nexamedica.it", "Visita Dermatologica", passati[21], "Saldato",
             None, "Controllo nevi nella norma. Nessuna lesione sospetta."),
            ("luca.verdi@email.it", "rossi@nexamedica.it", "Elettrocardiogramma (ECG)", passati[12], "Da saldare",
             None, "Tracciato nella norma."),
            ("giulia.neri@email.it", "rossi@nexamedica.it", "Visita Cardiologica", passati[5], "Da saldare",
             "Affaticamento e lieve dispnea.", "Pressione arteriosa ai limiti alti. Monitoraggio domiciliare per 30 giorni."),
        ]
        for email_paz, email_med, visita, giorno, pagamento, sintomi, diagnosi in storico:
            prenotazione = models.Prenotazione(
                id_paziente=paz[email_paz], id_medico=med[email_med], id_prestazione=pre[visita],
                data_prenotazione=giorno - timedelta(days=10), data_appuntamento=giorno,
                luogo=f"Reparto {reparti[med[email_med]]}",
                stato_visita=models.StatoVisita.completata,
                costo_applicato=costi[pre[visita]],
                stato_pagamento=models.StatoPagamento(pagamento),
            )
            db.add(prenotazione)
            db.flush()
            db.add(models.Referto(id_prenotazione=prenotazione.id_prenotazione, data_emissione=giorno,
                                  descrizione_sintomi=sintomi, diagnosi=diagnosi))

        # Visite saldate e poi cancellate: una ancora da rimborsare, una già rimborsata
        for email_paz, email_med, visita, giorno, pagamento in [
            ("luca.verdi@email.it", "bianchi@nexamedica.it", "Visita Dermatologica", passati[8], "Da rimborsare"),
            ("mario.bianchi@email.it", "ferretti@nexamedica.it", "Visita Ortopedica", passati[25], "Rimborsato"),
        ]:
            db.add(models.Prenotazione(
                id_paziente=paz[email_paz], id_medico=med[email_med], id_prestazione=pre[visita],
                data_prenotazione=giorno - timedelta(days=12), data_appuntamento=giorno,
                luogo=f"Reparto {reparti[med[email_med]]}", stato_visita=models.StatoVisita.cancellata,
                costo_applicato=costi[pre[visita]], stato_pagamento=models.StatoPagamento(pagamento),
            ))

        # Visita di ieri (giorno feriale) ancora da refertare: permette di mostrare l'emissione del referto dal frontend
        db.add(models.Prenotazione(
            id_paziente=paz["mario.bianchi@email.it"], id_medico=med["rossi@nexamedica.it"],
            id_prestazione=pre["Visita Cardiologica"], data_prenotazione=passati[0] - timedelta(days=7),
            data_appuntamento=passati[0], luogo=f"Reparto {reparti[med['rossi@nexamedica.it']]}",
            stato_visita=models.StatoVisita.programmata, costo_applicato=costi[pre["Visita Cardiologica"]],
            stato_pagamento=models.StatoPagamento.da_saldare,
        ))
        db.commit()
        print(f"[OK DB] Inserite {len(storico)} visite completate con referto, 2 visite cancellate con rimborso e 1 visita da refertare.")
    finally:
        db.close()


def api_post(endpoint: str, payload: dict, token: Optional[str] = None, atteso: Optional[int] = None) -> Optional[dict]:
    url = f"{BASE_URL}{endpoint}"
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            if atteso:
                print(f"[ANOMALIA] POST {endpoint} accettata ({resp.status}) ma era atteso {atteso}")
            else:
                print(f"[OK {resp.status}] POST {endpoint}")
            return body
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        if atteso and e.code == atteso:
            print(f"[OK {e.code} atteso] POST {endpoint} -> rifiutata come previsto")
        elif e.code == 400:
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
    medici_db = api_get("/medici/", token=admin_token)
    prestazioni_db = api_get("/prestazioni/")

    if not (pazienti_db and medici_db and prestazioni_db):
        print("\n[STOP] Mancano pazienti, medici o prestazioni nel DB: salto le prenotazioni.")
        return

    paz = {p["email"]: p["id_paziente"] for p in pazienti_db}
    med = {m["email"]: m["id_medico"] for m in medici_db}
    pre = {p["nome_visita"]: p["id_prestazione"] for p in prestazioni_db}
    futuri = giorni_lavorativi(date.today(), 6, verso_futuro=True)

    print("\n--- 4. Prenotazioni future (protetta: Admin) ---")
    prenotazioni = [
        ("luca.verdi@email.it", "rossi@nexamedica.it", "Visita Cardiologica", futuri[0], "Programmata"),
        ("giulia.neri@email.it", "bianchi@nexamedica.it", "Visita Dermatologica", futuri[1], "In attesa"),
        ("mario.bianchi@email.it", "ferretti@nexamedica.it", "Visita Ortopedica", futuri[2], "Programmata"),
        ("giulia.neri@email.it", "rossi@nexamedica.it", "Elettrocardiogramma (ECG)", futuri[4], "In attesa"),
    ]
    for email_paz, email_med, visita, giorno, stato in prenotazioni:
        api_post("/prenotazioni/", {
            "id_paziente": paz[email_paz],
            "id_medico": med[email_med],
            "id_prestazione": pre[visita],
            "data_appuntamento": giorno.isoformat(),
            "stato_visita": stato,
            "stato_pagamento": STATO_PAGAMENTO_DEFAULT,
        }, token=admin_token)

    print("\n--- 5. Storico visite e referti (inserimento diretto su DB) ---")
    seed_storico(paz, med, pre)

    print("\n--- 6. Verifiche negative (risposte di errore attese) ---")
    sabato = date.today() + timedelta(days=(5 - date.today().weekday()) % 7 or 7)
    api_post("/prenotazioni/", {
        "id_paziente": paz["luca.verdi@email.it"], "id_medico": med["rossi@nexamedica.it"],
        "id_prestazione": pre["Visita Cardiologica"], "data_appuntamento": sabato.isoformat(),
        "stato_visita": "Programmata", "stato_pagamento": STATO_PAGAMENTO_DEFAULT,
    }, token=admin_token, atteso=422)
    api_post("/prenotazioni/", {
        "id_paziente": paz["luca.verdi@email.it"], "id_medico": med["rossi@nexamedica.it"],
        "id_prestazione": pre["Visita Cardiologica"], "data_appuntamento": (date.today() + timedelta(days=400)).isoformat(),
        "stato_visita": "Programmata", "stato_pagamento": STATO_PAGAMENTO_DEFAULT,
    }, token=admin_token, atteso=422)
    prenotazioni_db = api_get("/prenotazioni/", token=admin_token)
    altrui = next((p for p in prenotazioni_db if p["id_medico"] != med["rossi@nexamedica.it"] and p["stato_visita"] == "Programmata"), None)
    if altrui:
        medico_token = api_login(MEDICI[0]["email"], MEDICI[0]["password"])
        api_post("/referti/", {"id_prenotazione": altrui["id_prenotazione"], "diagnosi": "Tentativo non autorizzato"},
                 token=medico_token, atteso=403)

    print("\nSeed completato con successo!")
    print("\n--- CREDENZIALI DI TEST ---")
    print(f"Admin:      {ADMIN_EMAIL} | {ADMIN_PASS}")
    print(f"Medico 1:   {MEDICI[0]['email']} | {MEDICI[0]['password']}")
    print(f"Paziente 1: {PAZIENTI[0]['email']} | {PAZIENTI[0]['password']}")


if __name__ == "__main__":
    main()