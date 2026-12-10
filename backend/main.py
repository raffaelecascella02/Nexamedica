from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from database import engine, get_db
import models, crud, schemas, security
from typing import cast
from datetime import date

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Nexamedica API")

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

# Esegue un'operazione CRUD trasformando le violazioni dei vincoli del DB in un errore HTTP gestito
def esegui_con_controllo_integrita(db: Session, operazione, *args):
    try:
        return operazione(db, *args)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Operazione in conflitto con dati già presenti (vincolo di unicità o di integrità).")

# Rotta di test base per verificare che il server risponda
@app.get("/")
def read_root():
    return {"stato": "Online", "messaggio": "Database Nexamedica inizializzato con successo!"}

#region AUTENTICAZIONE
# Rotta di login OAuth2: verifica email/password e restituisce il token JWT
@app.post("/login", response_model=schemas.Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # OAuth2PasswordRequestForm usa il campo 'username': nel nostro caso contiene l'email
    db_account = crud.get_account_by_email(db, form_data.username)

    if not db_account or not security.verify_password(form_data.password, cast(str, db_account.hashed_password)):
        raise HTTPException(
            status_code=401,
            detail="Email o password non corretti.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    access_token = security.create_access_token(
        data={"sub": str(db_account.id_account), "ruolo": db_account.ruolo.value}
    )
    return {"access_token": access_token, "token_type": "bearer"}

# Rotta protetta per verificare il token e leggere i dati dell'utente autenticato
@app.get("/me", response_model=schemas.AccountResponse)
def read_me(current_user: models.Account = Depends(security.get_current_user)):
    return current_user
#endregion

#region PAZIENTE
# Rotta per leggere tutti i pazienti inseriti
@app.get("/pazienti/", response_model=list[schemas.PazienteResponse])
def lista_pazienti(db: Session=Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.medico))):
    return crud.get_pazienti(db)

# Rotta per leggere i dati di un paziente da DB
@app.get("/pazienti/{id_paziente}", response_model=schemas.PazienteResponse)
def lista_paziente_by_id(id_paziente: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.medico, models.RuoloUtente.paziente))):
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente and cast(int, current_user.id_account) != id_paziente:
        raise HTTPException(status_code=403, detail="Non puoi visualizzare i dati di un altro paziente.")

    db_paziente = crud.get_paziente(db, id_paziente)

    if not db_paziente:
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    return db_paziente

# Rotta per l'inserimento di un paziente a DB
@app.post("/pazienti/", response_model=schemas.PazienteResponse, status_code=201)
def create_paziente(paziente: schemas.PazienteCreate, db: Session=Depends(get_db)):
    db_paziente = crud.get_paziente_by_cf(db, codice_fiscale=paziente.codice_fiscale)

    if db_paziente:
        raise HTTPException(status_code=400, detail="Codice Fiscale già registrato a sistema.")

    if crud.email_gia_registrata(db, paziente.email):
        raise HTTPException(status_code=400, detail="Email già registrata a sistema.")

    return esegui_con_controllo_integrita(db, crud.create_paziente, paziente)

# Rotta per l'aggiornamento di un paziente (payload parziale)
@app.patch("/pazienti/{id_paziente}", response_model=schemas.PazienteResponse)
def update_paziente(id_paziente: int, aggiornamento_paziente: schemas.PazienteUpdate, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.paziente))):
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente and cast(int, current_user.id_account) != id_paziente:
        raise HTTPException(status_code=403, detail="Non puoi modificare i dati di un altro paziente.")
    
    db_paziente = crud.get_paziente(db, id_paziente)

    if not db_paziente:
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    if aggiornamento_paziente.email and crud.email_gia_registrata(db, aggiornamento_paziente.email, escludi_id=id_paziente):
        raise HTTPException(status_code=400, detail="Email già registrata a sistema.")

    if aggiornamento_paziente.codice_fiscale:
        db_cf = crud.get_paziente_by_cf(db, aggiornamento_paziente.codice_fiscale)
        if db_cf and cast(int, db_cf.id_paziente) != id_paziente:
            raise HTTPException(status_code=400, detail="Codice Fiscale già registrato a sistema.")

    # Se cambia uno tra codice fiscale, data di nascita e sesso, la coerenza va verificata
    # combinando i valori nuovi con quelli già salvati per i campi non inviati
    if {"codice_fiscale", "data_nascita", "sesso"} & aggiornamento_paziente.model_fields_set:
        try:
            schemas.verifica_coerenza_anagrafica(
                aggiornamento_paziente.codice_fiscale or cast(str, db_paziente.codice_fiscale),
                aggiornamento_paziente.data_nascita or cast(date, db_paziente.data_nascita),
                aggiornamento_paziente.sesso or cast(models.Sesso, db_paziente.sesso),
            )
        except ValueError as errore:
            raise HTTPException(status_code=422, detail=str(errore))

    return esegui_con_controllo_integrita(db, crud.update_paziente, id_paziente, aggiornamento_paziente)

# Rotta per l'eliminazione di un paziente a DB tramite ID (PK)
@app.delete("/pazienti/{id_paziente}", response_model=schemas.PazienteResponse)
def delete_paziente(id_paziente: int, db: Session=Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    if crud.esistono_prenotazioni(db, models.Prenotazione.id_paziente, id_paziente):
        raise HTTPException(status_code=409, detail="Impossibile eliminare il paziente: esistono prenotazioni a suo nome.")

    db_paziente = crud.delete_paziente(db, id_paziente)

    if not db_paziente:
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    return db_paziente

# Rotta per l'eliminazione di un paziente a DB tramite Codice Fiscale
@app.delete("/pazienti/cf/{codice_fiscale}", response_model=schemas.PazienteResponse)
def delete_paziente_by_cf(codice_fiscale: str, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    db_esistente = crud.get_paziente_by_cf(db, codice_fiscale.upper())
    if db_esistente and crud.esistono_prenotazioni(db, models.Prenotazione.id_paziente, db_esistente.id_paziente):
        raise HTTPException(status_code=409, detail="Impossibile eliminare il paziente: esistono prenotazioni a suo nome.")

    db_paziente = crud.delete_paziente_by_cf(db, codice_fiscale)

    if not db_paziente:
        raise HTTPException(status_code=404, detail="Codice Fiscale paziente non presente a sistema.")

    return db_paziente
#endregion

#region MEDICO
# Rotta per leggere tutti i medici inseriti
@app.get("/medici/", response_model=list[schemas.MedicoResponse])
def lista_medici(db: Session=Depends(get_db), current_user: models.Account = Depends(security.get_current_user)):
    return crud.get_medici(db)

# Rotta per leggere i dati di un medico da DB
@app.get("/medici/{id_medico}", response_model=schemas.MedicoResponse)
def lista_medico_by_id(id_medico: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.get_current_user)):
    db_medico = crud.get_medico(db, id_medico)

    if not db_medico:
            raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")
    
    return db_medico

# Rotta per l'inserimento di un medico a DB
@app.post("/medici/", response_model=schemas.MedicoResponse, status_code=201)
def create_medico(medico: schemas.MedicoCreate, db: Session=Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    db_medico = crud.get_medico_by_matricola(db, matricola=medico.matricola.upper())

    if db_medico:
        raise HTTPException(status_code=400, detail="Matricola già registrata a sistema.")

    if crud.email_gia_registrata(db, medico.email):
        raise HTTPException(status_code=400, detail="Email già registrata a sistema.")

    return esegui_con_controllo_integrita(db, crud.create_medico, medico)

# Rotta per l'aggiornamento di un medico (payload parziale)
@app.patch("/medici/{id_medico}", response_model=schemas.MedicoResponse)
def update_medico(id_medico: int, aggiornamento_medico: schemas.MedicoUpdate, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    db_medico = crud.get_medico(db, id_medico)

    if not db_medico:
        raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")

    if aggiornamento_medico.email and crud.email_gia_registrata(db, aggiornamento_medico.email, escludi_id=id_medico):
        raise HTTPException(status_code=400, detail="Email già registrata a sistema.")

    if aggiornamento_medico.matricola:
        db_matricola = crud.get_medico_by_matricola(db, aggiornamento_medico.matricola.upper())
        if db_matricola and cast(int, db_matricola.id_medico) != id_medico:
            raise HTTPException(status_code=400, detail="Matricola già registrata a sistema.")

    return esegui_con_controllo_integrita(db, crud.update_medico, id_medico, aggiornamento_medico)

# Rotta per l'eliminazione di un medico a DB tramite ID (PK)
@app.delete("/medici/{id_medico}", response_model=schemas.MedicoResponse)
def delete_medico(id_medico: int, db: Session=Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    if crud.esistono_prenotazioni(db, models.Prenotazione.id_medico, id_medico):
        raise HTTPException(status_code=409, detail="Impossibile eliminare il medico: ha prenotazioni associate.")

    db_medico = crud.delete_medico(db, id_medico)

    if not db_medico:
        raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")

    return db_medico

# Rotta per l'eliminazione di un medico a DB tramite matricola
@app.delete("/medici/matricola/{matricola}", response_model=schemas.MedicoResponse)
def delete_medico_by_matricola(matricola: str, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    db_esistente = crud.get_medico_by_matricola(db, matricola.upper())
    if db_esistente and crud.esistono_prenotazioni(db, models.Prenotazione.id_medico, db_esistente.id_medico):
        raise HTTPException(status_code=409, detail="Impossibile eliminare il medico: ha prenotazioni associate.")

    db_medico = crud.delete_medico_by_matricola(db, matricola)

    if not db_medico:
        raise HTTPException(status_code=404, detail="Matricola medico non presente a sistema.")

    return db_medico
#endregion

#region CATALOGO PRESTAZIONI
# Rotta per leggere tutte le prestazioni presenti nel catalogo
@app.get("/prestazioni/", response_model=list[schemas.CatalogoPrestazioniResponse])
def lista_prestazioni(db: Session = Depends(get_db)):
    db_prestazione = crud.get_prestazioni(db)
    return db_prestazione

# Rotta per leggere i dati di una prestazione presente nel catalogo
@app.get("/prestazioni/{id_prestazione}", response_model=schemas.CatalogoPrestazioniResponse)
def lista_prestazione_by_id(id_prestazione: int, db: Session = Depends(get_db)):
    db_prestazione = crud.get_prestazione(db, id_prestazione)

    if not db_prestazione:
        raise HTTPException(status_code=404, detail="ID prestazione non presente a catalogo.")
    
    return db_prestazione   

# Rotta per inserire una nuova prestazione nel catalogo
@app.post("/prestazioni/", response_model=schemas.CatalogoPrestazioniResponse, status_code=201)
def create_prestazione(prestazione: schemas.CatalogoPrestazioniCreate, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    db_prestazione = crud.get_prestazione_by_nome(db, nome_visita=prestazione.nome_visita)

    if db_prestazione:
        raise HTTPException(status_code=400, detail="Prestazione già presente a catalogo.")

    return crud.create_prestazione(db, prestazione)

# Rotta per modificare una prestazione
@app.patch("/prestazioni/{id_prestazione}", response_model=schemas.CatalogoPrestazioniResponse)
def update_prestazione(id_prestazione: int, dati_aggiornamento: schemas.CatalogoPrestazioniUpdate, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    db_prestazione = crud.get_prestazione(db, id_prestazione)

    if not db_prestazione:
        raise HTTPException(status_code=404, detail="ID prestazione non presente a catalogo.")
    
    return crud.update_prestazione(db, id_prestazione, dati_aggiornamento)

# Rotta per cancellare una prestazione presente nel catalogo
@app.delete("/prestazioni/{id_prestazione}", response_model=schemas.CatalogoPrestazioniResponse)
def delete_prestazione(id_prestazione: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    if crud.esistono_prenotazioni(db, models.Prenotazione.id_prestazione, id_prestazione):
        raise HTTPException(status_code=409, detail="Impossibile eliminare la prestazione: è collegata a prenotazioni esistenti.")

    db_prestazione = crud.delete_prestazione(db, id_prestazione)

    if not db_prestazione:
        raise HTTPException(status_code=404, detail="ID prestazione non presente a catalogo.")

    return db_prestazione
#endregion

#region PRENOTAZIONE
# Ciclo di vita della visita: da ogni stato si può passare solo agli stati elencati.
# "Completata" non compare come destinazione: la imposta solo l'emissione del referto.
TRANSIZIONI_STATO_VISITA = {
    models.StatoVisita.in_attesa: {models.StatoVisita.programmata, models.StatoVisita.cancellata},
    models.StatoVisita.programmata: {models.StatoVisita.cancellata},
    models.StatoVisita.completata: set(),
    models.StatoVisita.cancellata: set(),
}
STATI_FINALI = {models.StatoVisita.completata, models.StatoVisita.cancellata}
CAMPI_MODIFICABILI_DAL_MEDICO = {"stato_visita", "data_appuntamento", "luogo"}

# Rotta per leggere tutte le prenotazioni presenti a sistema
@app.get("/prenotazioni/", response_model=list[schemas.PrenotazioneResponse])
def lista_prenotazioni(
    db: Session = Depends(get_db),
    current_user: models.Account = Depends(
        security.require_roles(
            models.RuoloUtente.admin,
            models.RuoloUtente.medico,
            models.RuoloUtente.paziente
            )
        )
    ):
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente:
        return db.query(models.Prenotazione).filter(
            models.Prenotazione.id_paziente == current_user.id_account
        ).all()
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.medico:
        return db.query(models.Prenotazione).filter(
            models.Prenotazione.id_medico == current_user.id_account
        ).all()
    return crud.get_prenotazioni(db)

# Rotta per leggere i dati di una singola prenotazione presente a DB
@app.get("/prenotazioni/{id_prenotazione}", response_model=schemas.PrenotazioneResponse)
def lista_prenotazione_by_id(id_prenotazione: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.medico, models.RuoloUtente.paziente))):
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)

    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente and cast(int, db_prenotazione.id_paziente) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi visualizzare la prenotazione di un altro paziente.")
    
    return db_prenotazione

# Rotta per leggere tutte le prenotazioni di un singolo paziente
@app.get("/prenotazioni/paziente/{id_paziente}", response_model=list[schemas.PrenotazioneResponse])
def lista_prenotazioni_by_paziente(id_paziente: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.medico, models.RuoloUtente.paziente))):
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente and cast(int, current_user.id_account) != id_paziente:
        raise HTTPException(status_code=403, detail="Non puoi visualizzare la prenotazione di un altro paziente.")

    if not crud.get_paziente(db, id_paziente):
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    return crud.get_prenotazioni_by_paziente(db, id_paziente)

# Rotta per leggere tutte le prenotazioni di un singolo medico
@app.get("/prenotazioni/medico/{id_medico}", response_model=list[schemas.PrenotazioneResponse])
def lista_prenotazioni_by_medico(id_medico: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.medico))):
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.medico and cast(int, current_user.id_account) != id_medico:
        raise HTTPException(status_code=403, detail="Non puoi visualizzare le prenotazioni di un altro medico.")

    if not crud.get_medico(db, id_medico):
        raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")

    return crud.get_prenotazioni_by_medico(db, id_medico)

# Rotta per l'inserimento di una prenotazione a DB
@app.post("/prenotazioni/", response_model=schemas.PrenotazioneResponse, status_code=201)
def create_prenotazione(prenotazione: schemas.PrenotazioneCreate, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.paziente))):
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente and cast(int, current_user.id_account) != prenotazione.id_paziente:
        raise HTTPException(status_code=403, detail="Non puoi creare una prenotazione per un altro paziente.")
    
    if not crud.get_paziente(db, prenotazione.id_paziente):
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema")

    db_medico = crud.get_medico(db, prenotazione.id_medico)
    if not db_medico:
        raise HTTPException(status_code=404, detail="ID medico non presente a sistema")
    
    db_prestazione = crud.get_prestazione(db, prenotazione.id_prestazione)
    if not db_prestazione:
        raise HTTPException(status_code=404, detail="ID prestazione non presente a sistema")

    if cast(str, db_medico.specializzazione) != cast(str, db_prestazione.specializzazione):
        raise HTTPException(
            status_code=400,
            detail=f"Il medico selezionato ({db_medico.specializzazione}) non è abilitato per questa prestazione ({db_prestazione.specializzazione})."
        )
    
    db_duplicata = crud.get_prenotazione_duplicata(
        db,
        prenotazione.id_paziente,
        prenotazione.id_medico,
        prenotazione.id_prestazione,
        prenotazione.data_appuntamento
    )
    if db_duplicata:
        raise HTTPException(status_code=400, detail="Prenotazione già presente per questa data.")

    if not prenotazione.luogo or cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente:
        prenotazione.luogo = f"Reparto {db_medico.reparto}"

    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente:
        prenotazione.stato_visita = models.StatoVisita.in_attesa
        prenotazione.stato_pagamento = models.StatoPagamento.da_saldare

    # Una prenotazione nasce sempre aperta: "Completata" si ottiene solo con il referto
    if prenotazione.stato_visita in STATI_FINALI:
        raise HTTPException(status_code=400, detail="Una nuova prenotazione deve essere 'In attesa' o 'Programmata'.")

    return crud.create_prenotazione(db, prenotazione, cast(float, db_prestazione.costo_base))

# Rotta per modificare una prenotazione
@app.patch("/prenotazioni/{id_prenotazione}", response_model=schemas.PrenotazioneResponse)
def update_prenotazione(id_prenotazione: int, dati_aggiornamento: schemas.PrenotazioneUpdate, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.medico))):
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)

    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.medico and cast(int, db_prenotazione.id_medico) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi modificare la prenotazione di un altro medico.")

    campi_inviati = set(dati_aggiornamento.model_dump(exclude_unset=True))
    stato_attuale = cast(models.StatoVisita, db_prenotazione.stato_visita)

    # Pagamenti e costi sono di competenza amministrativa
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.medico and campi_inviati - CAMPI_MODIFICABILI_DAL_MEDICO:
        raise HTTPException(status_code=403, detail="Il medico può modificare solo stato, data e luogo della visita.")

    # Una visita chiusa resta immutabile, salvo la registrazione del pagamento
    if stato_attuale in STATI_FINALI and campi_inviati - {"stato_pagamento"}:
        raise HTTPException(status_code=400, detail=f"La visita è in stato '{stato_attuale.value}' e non può più essere modificata.")

    if dati_aggiornamento.stato_visita is not None and dati_aggiornamento.stato_visita != stato_attuale:
        if dati_aggiornamento.stato_visita not in TRANSIZIONI_STATO_VISITA[stato_attuale]:
            raise HTTPException(
                status_code=400,
                detail=f"Passaggio di stato non consentito: da '{stato_attuale.value}' a '{dati_aggiornamento.stato_visita.value}'."
            )

    if dati_aggiornamento.stato_pagamento == models.StatoPagamento.saldato and stato_attuale == models.StatoVisita.cancellata:
        raise HTTPException(status_code=400, detail="Una visita cancellata non prevede pagamento.")

    if dati_aggiornamento.costo_applicato is not None:
        db_prestazione = crud.get_prestazione(db, cast(int, db_prenotazione.id_prestazione))
        if db_prestazione and dati_aggiornamento.costo_applicato > cast(float, db_prestazione.costo_base):
            raise HTTPException(
                status_code=400,
                detail=f"Il costo applicato non può superare il costo base a catalogo ({db_prestazione.costo_base} €)."
            )

    return crud.update_prenotazione(db, id_prenotazione, dati_aggiornamento)
# Rotta per cancellare una prenotazione presente nel sistema
@app.delete("/prenotazioni/{id_prenotazione}", response_model=schemas.PrenotazioneResponse)
def delete_prenotazione(id_prenotazione: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin, models.RuoloUtente.paziente))):
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)

    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente and cast(int, db_prenotazione.id_paziente) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi cancellare la prenotazione di un altro paziente.")

    if crud.get_referto_by_id_prenotazione(db, id_prenotazione):
        raise HTTPException(status_code=409, detail="Impossibile eliminare una prenotazione già refertata.")

    # Il paziente può ritirare solo una richiesta non ancora confermata dal medico
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente and cast(models.StatoVisita, db_prenotazione.stato_visita) != models.StatoVisita.in_attesa:
        raise HTTPException(status_code=400, detail="Puoi ritirare solo una richiesta ancora 'In attesa'.")

    return crud.delete_prenotazione(db, id_prenotazione)

#region REFERTO
# Un medico può leggere o modificare solo i referti delle proprie prenotazioni
def verifica_titolarita_medico(db: Session, current_user: models.Account, id_prenotazione: int):
    if cast(models.RuoloUtente, current_user.ruolo) != models.RuoloUtente.medico:
        return
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)
    if not db_prenotazione or cast(int, db_prenotazione.id_medico) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi accedere ai referti delle prenotazioni di un altro medico.")

# Rotta per leggere tutti i referti presenti a sistema (con paginazione)
@app.get("/referti/", response_model=list[schemas.RefertoResponse])
def lista_referti(
    skip: int = 0,
    amount: int = 100,
    db: Session = Depends(get_db),
    current_user: models.Account = Depends(
        security.require_roles(
            models.RuoloUtente.admin,
            models.RuoloUtente.medico,
            models.RuoloUtente.paziente
            )
        )
    ):

    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente:
        return (
            db.query(models.Referto)
            .join(models.Prenotazione)
            .filter(models.Prenotazione.id_paziente == current_user.id_account)
            .all()
        )
    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.medico:
        return (
            db.query(models.Referto)
            .join(models.Prenotazione)
            .filter(models.Prenotazione.id_medico == current_user.id_account)
            .all()
        )
    return crud.get_referti(db, skip, amount)

# Rotta per leggere un singolo referto tramite ID
@app.get("/referti/{id_referto}", response_model=schemas.RefertoResponse)
def lista_referto_by_id(id_referto: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.medico, models.RuoloUtente.paziente))):
    db_referto = crud.get_referto(db, id_referto)

    if not db_referto:
        raise HTTPException(status_code=404, detail="ID referto non presente a sistema.")

    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente:
        db_prenotazione = crud.get_prenotazione(db, cast(int, db_referto.id_prenotazione))
        if not db_prenotazione or cast(int, db_prenotazione.id_paziente) != cast(int, current_user.id_account):
            raise HTTPException(status_code=403, detail="Non puoi visualizzare il referto di un altro paziente.")

    verifica_titolarita_medico(db, current_user, cast(int, db_referto.id_prenotazione))
    return db_referto

# Rotta per leggere il referto associato a una specifica prenotazione
@app.get("/referti/prenotazione/{id_prenotazione}", response_model=schemas.RefertoResponse)
def lista_referto_by_prenotazione(id_prenotazione: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.medico, models.RuoloUtente.paziente))):
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)
    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if cast(models.RuoloUtente, current_user.ruolo) == models.RuoloUtente.paziente and cast(int, db_prenotazione.id_paziente) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi visualizzare il referto di un altro paziente.")

    verifica_titolarita_medico(db, current_user, id_prenotazione)
    db_referto = crud.get_referto_by_id_prenotazione(db, id_prenotazione)
    if not db_referto:
        raise HTTPException(status_code=404, detail="Nessun referto emesso per questa prenotazione.")

    return db_referto

# Rotta per leggere tutti i referti emessi in una specifica data
@app.get("/referti/data/{data_emissione}", response_model=list[schemas.RefertoResponse])
def lista_referti_by_data(data_emissione: date, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.medico))):
    return (
        db.query(models.Referto)
        .join(models.Prenotazione)
        .filter(
            models.Referto.data_emissione == data_emissione,
            models.Prenotazione.id_medico == current_user.id_account
        )
        .all()
    )

# Rotta per creare un nuovo referto
@app.post("/referti/", response_model=schemas.RefertoResponse, status_code=201)
def create_referto(referto: schemas.RefertoCreate, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.medico))):
    db_prenotazione = crud.get_prenotazione(db, referto.id_prenotazione)
    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if cast(int, db_prenotazione.id_medico) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi emettere un referto per la prenotazione di un altro medico.")

    if cast(models.StatoVisita, db_prenotazione.stato_visita) != models.StatoVisita.programmata:
        raise HTTPException(status_code=400, detail="Puoi emettere un referto solo per una visita in stato 'Programmata'.")

    if crud.get_referto_by_id_prenotazione(db, referto.id_prenotazione):
        raise HTTPException(status_code=400, detail="Referto già presente per questa prenotazione.")

    if cast(date, db_prenotazione.data_appuntamento) > date.today():
        raise HTTPException(
            status_code=400,
            detail=f"La visita è prevista per il {db_prenotazione.data_appuntamento.strftime('%d/%m/%Y')}: il referto si emette dopo la visita."
        )

    nuovo_referto = crud.create_referto(db, referto)
    db_prenotazione.stato_visita = models.StatoVisita.completata  # type: ignore
    db.commit()

    return nuovo_referto

# Rotta per modificare un referto esistente
@app.patch("/referti/{id_referto}", response_model=schemas.RefertoResponse)
def update_referto(id_referto: int, dati_aggiornamento: schemas.RefertoUpdate, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.medico))):
    db_referto = crud.get_referto(db, id_referto)

    if not db_referto:
        raise HTTPException(status_code=404, detail="ID referto non presente a sistema.")

    verifica_titolarita_medico(db, current_user, cast(int, db_referto.id_prenotazione))
    return crud.update_referto(db, id_referto, dati_aggiornamento)

# Rotta per cancellare un referto a sistema
@app.delete("/referti/{id_referto}", response_model=schemas.RefertoResponse)
def delete_referto(id_referto: int, db: Session = Depends(get_db), current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))):
    db_referto = crud.delete_referto(db, id_referto)

    if not db_referto:
        raise HTTPException(status_code=404, detail="ID referto non presente a sistema.")

    return db_referto
#endregion