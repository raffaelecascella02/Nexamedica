# 🏥 Nexamedica - PW 16 (API Full-Stack Sanitaria)

> **Project Work per il Corso di Laurea in Informatica per le Aziende Digitali (L-31)**  
> **Università Telematica Pegaso** — Anno Accademico 2025/2026  

---

## 📌 Descrizione del Progetto
**Nexamedica** è un'applicazione web full-stack basata su architettura **RESTful API** progettata per la gestione delle prenotazioni sanitarie, la consultazione dei referti medici e della rendicontazione dei pagamenti.

Il sistema adotta un'architettura **disaccoppiata (decoupled)** con separazione netta dei ruoli applicativi:
* **Backend:** Sviluppato in Python sfruttando l'architettura orientata agli oggetti e il framework **FastAPI**.
* **Frontend:** Realizzato in HTML5, CSS3 (Bootstrap 5) e JavaScript Vanilla per il consumo asincrono delle API tramite chiamate HTTP.
* **Documentazione:** Generazione automatica dello standard **OpenAPI 3.0 / Swagger UI**.

---

## 👥 Ruoli e Funzionalità Principali
* **Paziente:** Un utente può registrarsi in piattaforma per prenotare una visita specialistica presso un presidio ospedaliero o un centro privato, consultando il catalogo delle prestazioni disponibili e relativi costi, selezionando la prestazione di riferimento, lo specialista e la data in cui desidera effettuare la visita.
I filtri per data e stato appuntamento permettono una consultazione più fluida delle prenotazioni richieste.
* **Medico:** Il medico gestisce gli appuntamenti ed il flusso documentale pre e post visita. Egli è in grado di gestire le prenotazioni comunicando l'eventuale disponibilità richiesta dal paziente per una determinata prestazione e generare referti quando la visita si conclude.
I filtri per stato e data consentono una gestione degli appuntamenti più fluida.
* **Admin:** L'amministratore è colui che gestisce l'intera parte organizzativa e finanziaria. Tiene traccia, attraverso una pratica dashboard con i KPI degli utenti registrati in piattaforma (personale medico e pazienti), dei pagamenti mancati e delle prenotazioni presenti in piattaforma.

---

## 🛠️ Stack Tecnologico
* **Backend:** Python 3.11+, FastAPI, Pydantic, Uvicorn, SQLAlchemy / SQLite
* **Frontend:** HTML5, CSS3, JavaScript Vanilla (Fetch API), Bootstrap 5, Bootstrap Icons
* **Testing API:** OpenAPI 3.0 / Swagger UI
* **Version Control:** Git & GitHub
* **Meccanismi di Autenticazione:** JWT Authentication 

---

## 🚀 Come eseguire il progetto in locale (Offline Setup)

### Prerequisiti
* **Python 3.11+** installato a sistema
* **Git** per clonare il repository
* Un browser moderno (Chrome, Firefox, Edge)

### 1. Clona il repository
```bash
git clone https://github.com/raffaelecascella02/Nexamedica.git
cd Nexamedica
```

### 2. Creazione e attivazione dell'ambiente virtuale
* Linux / macOS:
```bash
python3 -m venv .venv
source .venv/bin/activate
```
* Windows (PowerShell):
```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Installazione delle dipendenze
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configurazione (file `.env`)
La chiave di firma dei token JWT e le origini CORS non sono scritte nel codice: si leggono da `backend/.env`, escluso dal repository.
Copia il modello e inserisci una chiave casuale:
```bash
cd backend
cp .env.example .env        # su Windows (PowerShell): Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"    # incolla il risultato in SECRET_KEY
```
Senza `.env` il server parte comunque con una chiave temporanea, generata a ogni avvio: in quel caso il login va ripetuto dopo ogni riavvio.

### 5. Avvio del server backend (FastAPI + Uvicorn)
Il backend va avviato dalla cartella `backend/`, perché i moduli si importano tra loro come file locali (`from database import ...`). Il database SQLite (`backend/nexamedica.db`) viene creato automaticamente al primo avvio.
```bash
cd backend
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```
* API Base URL: http://127.0.0.1:8000
* Documentazione interattiva Swagger UI: http://127.0.0.1:8000/docs

### 6. Popolamento dati di prova (seed)
Con il server acceso, da un secondo terminale nella cartella `backend/`:
```bash
python seed.py
```
Lo script crea l'amministratore, tre pazienti, tre medici, il catalogo prestazioni, alcune prenotazioni future (con date calcolate a partire da oggi) e uno storico di visite completate con referto. Può essere rilanciato: i dati già presenti vengono saltati. Per ripartire da zero, ferma il server ed elimina `backend/nexamedica.db`.

### 7. Apertura del frontend e verifica dei ruoli
1. Da un terzo terminale, nella cartella principale `Nexamedica/`, avvia un server statico e apri http://127.0.0.1:5500. Aprire `index.html` con doppio clic non funziona: il backend accetta richieste solo dalle origini configurate nella policy CORS.
```bash
python -m http.server 5500 --directory frontend
```
2. Effettua il login con gli account di test per controllare i flussi separati:

    * 🧍🏻**Paziente:** consulta il catalogo, invia una nuova prenotazione (In attesa) e può ritirarla finché non è confermata, filtra le prenotazioni, vede il riepilogo di pagamenti e prossima visita e controlla i referti.
    > 📄**Credenziali di un paziente di test:**\
    > indirizzo email: luca.verdi@email.it\
    > password: paziente123

    * 🧑🏻‍⚕️**Medico:** gestisce gli appuntamenti (Programmata / Cancellata), emette il referto dal giorno della visita (con chiusura automatica a Completata), vede il riepilogo delle attività da svolgere e usa i filtri.
    > 📄**Credenziali di un medico di test:**\
    > indirizzo email: rossi@nexamedica.it\
    > password: medico123

    * 👤**Admin:** controlla i KPI, gestisce i pagamenti (Da saldare → Saldato; le visite cancellate risultano Non dovuto se mai pagate, Da rimborsare → Rimborsato se già saldate) registra nuovi medici e gestisce il catalogo delle prestazioni (inserimento, modifica della tariffa, eliminazione se mai prenotate).
    > 📄**Credenziali di un amministratore di test:**\
    > indirizzo email: admin@nexamedica.it\
    > password: admin123

### 8. Test di regressione
La cartella `tests/` contiene una suite di 67 controlli automatici che verifica:
integrità referenziale e mancato riuso degli ID, unicità di email, codice fiscale e matricola,
regole di dominio sulle prenotazioni (finestra di un anno, weekend, ciclo di vita della visita),
autorizzazioni per ruolo, titolarità dei referti, coerenza tra codice fiscale, data di nascita e sesso, gestione dei rimborsi e configurazione (chiave JWT, policy CORS).

Il test lavora su una copia temporanea della cartella `backend/`: il database di sviluppo non viene modificato.

```bash
pip install httpx          # richiesto dal TestClient di FastAPI, solo per i test
python tests/test_regressione.py backend
```
Risultato atteso: `RISULTATO: 67 superati, 0 falliti`.

### 9. Struttura del backend
```
backend/
├── main.py             # creazione dell'app, CORS, metadati della documentazione, registrazione dei router
├── routers/            # un router per risorsa: auth, pazienti, medici, prestazioni, prenotazioni, referti
├── servizi.py          # regole di dominio: ciclo di vita della visita, titolarità dei referti, gestione dei conflitti
├── dipendenze.py       # dipendenze riutilizzabili (sessione DB, ruoli ammessi) come tipi Annotated
├── documentazione.py   # descrizione dell'API, sezioni e codici di errore mostrati in Swagger
├── schemas.py          # validazione Pydantic (codice fiscale, coerenza anagrafica, date)
├── models.py           # modello dati SQLAlchemy
├── crud.py             # accesso ai dati
├── security.py         # hashing delle password, JWT, controllo dei ruoli
├── config.py           # configurazione da .env: chiave JWT, durata dei token, origini CORS
├── database.py         # connessione SQLite con foreign key attive
└── seed.py             # dati di prova
```
La documentazione interattiva delle API è disponibile su http://127.0.0.1:8000/docs (Swagger UI) e http://127.0.0.1:8000/redoc.

Codici di errore usati in modo uniforme da tutte le rotte:

| Codice | Significato |
|---|---|
| `400` | regola di dominio violata (es. passaggio di stato non consentito, medico non abilitato alla prestazione) |
| `401` | token assente, scaduto o non valido |
| `403` | ruolo non autorizzato o risorsa di un altro utente |
| `404` | risorsa inesistente |
| `409` | conflitto con dati già presenti (email, codice fiscale, matricola, prestazione o prenotazione duplicati) o collegati (eliminazione bloccata) |
| `422` | dati non validi (formato, date, codice fiscale incoerente) |
