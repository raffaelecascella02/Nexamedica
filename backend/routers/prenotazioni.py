"""Rotte: prenotazioni."""
from typing import cast

from fastapi import APIRouter, HTTPException

import crud
import models
import schemas
import servizi
from dipendenze import DbSession, ha_ruolo, AdminOMedico, AdminOPaziente, QualsiasiRuolo
from documentazione import errori

router = APIRouter(prefix="/prenotazioni", tags=["Prenotazioni"])

# Rotta per leggere tutte le prenotazioni presenti a sistema
@router.get("/", response_model=list[schemas.PrenotazioneResponse], summary="Elenco delle prenotazioni visibili all'utente", description="L'amministratore vede tutte le prenotazioni, il medico le proprie, il paziente le proprie.", responses=errori(401, 403))
def lista_prenotazioni(
    db: DbSession,
    current_user: QualsiasiRuolo
    ):
    if ha_ruolo(current_user, models.RuoloUtente.paziente):
        return db.query(models.Prenotazione).filter(
            models.Prenotazione.id_paziente == current_user.id_account
        ).all()
    if ha_ruolo(current_user, models.RuoloUtente.medico):
        return db.query(models.Prenotazione).filter(
            models.Prenotazione.id_medico == current_user.id_account
        ).all()
    return crud.get_prenotazioni(db)

# Rotta per leggere i dati di una singola prenotazione presente a DB
@router.get("/{id_prenotazione}", response_model=schemas.PrenotazioneResponse, summary="Dettaglio di una prenotazione", description="Il paziente vede le proprie prenotazioni, il medico quelle con lui, l'amministratore tutte.", responses=errori(401, 403, 404))
def lista_prenotazione_by_id(id_prenotazione: int, db: DbSession, current_user: QualsiasiRuolo):
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)

    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if ha_ruolo(current_user, models.RuoloUtente.paziente) and cast(int, db_prenotazione.id_paziente) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi visualizzare la prenotazione di un altro paziente.")

    if ha_ruolo(current_user, models.RuoloUtente.medico) and cast(int, db_prenotazione.id_medico) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi visualizzare la prenotazione di un altro medico.")

    return db_prenotazione

# Rotta per leggere tutte le prenotazioni di un singolo paziente
@router.get("/paziente/{id_paziente}", response_model=list[schemas.PrenotazioneResponse], summary="Prenotazioni di un paziente", description="Al medico vengono restituite solo le prenotazioni del paziente fatte con lui.", responses=errori(401, 403, 404))
def lista_prenotazioni_by_paziente(id_paziente: int, db: DbSession, current_user: QualsiasiRuolo):
    if ha_ruolo(current_user, models.RuoloUtente.paziente) and cast(int, current_user.id_account) != id_paziente:
        raise HTTPException(status_code=403, detail="Non puoi visualizzare la prenotazione di un altro paziente.")

    if not crud.get_paziente(db, id_paziente):
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    prenotazioni = crud.get_prenotazioni_by_paziente(db, id_paziente)
    if ha_ruolo(current_user, models.RuoloUtente.medico):
        # il medico vede solo le prenotazioni del paziente fatte con lui
        return [p for p in prenotazioni if cast(int, p.id_medico) == cast(int, current_user.id_account)]
    return prenotazioni

# Rotta per leggere tutte le prenotazioni di un singolo medico
@router.get("/medico/{id_medico}", response_model=list[schemas.PrenotazioneResponse], summary="Prenotazioni di un medico", responses=errori(401, 403, 404))
def lista_prenotazioni_by_medico(id_medico: int, db: DbSession, current_user: AdminOMedico):
    if ha_ruolo(current_user, models.RuoloUtente.medico) and cast(int, current_user.id_account) != id_medico:
        raise HTTPException(status_code=403, detail="Non puoi visualizzare le prenotazioni di un altro medico.")

    if not crud.get_medico(db, id_medico):
        raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")

    return crud.get_prenotazioni_by_medico(db, id_medico)

# Rotta per l'inserimento di una prenotazione a DB
@router.post("/", response_model=schemas.PrenotazioneResponse, status_code=201, summary="Creazione di una prenotazione", description="Data: almeno un giorno di preavviso, giorno feriale, entro un anno. Il medico deve avere la specializzazione richiesta dalla prestazione. Data di prenotazione e costo sono decisi dal server; se crea il paziente, la richiesta nasce *In attesa* e *Da saldare*.", responses=errori(400, 401, 403, 404, 409))
def create_prenotazione(prenotazione: schemas.PrenotazioneCreate, db: DbSession, current_user: AdminOPaziente):
    if ha_ruolo(current_user, models.RuoloUtente.paziente) and cast(int, current_user.id_account) != prenotazione.id_paziente:
        raise HTTPException(status_code=403, detail="Non puoi creare una prenotazione per un altro paziente.")
    
    if not crud.get_paziente(db, prenotazione.id_paziente):
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    db_medico = crud.get_medico(db, prenotazione.id_medico)
    if not db_medico:
        raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")
    
    db_prestazione = crud.get_prestazione(db, prenotazione.id_prestazione)
    if not db_prestazione:
        raise HTTPException(status_code=404, detail="ID prestazione non presente a sistema.")

    servizi.prepara_nuova_prenotazione(db, prenotazione, db_medico, db_prestazione, current_user)

    return crud.create_prenotazione(db, prenotazione, cast(float, db_prestazione.costo_base))

# Rotta per modificare una prenotazione
@router.patch("/{id_prenotazione}", response_model=schemas.PrenotazioneResponse, summary="Modifica di una prenotazione (stato, data, pagamento)", description="Transizioni ammesse: *In attesa* → *Programmata* o *Cancellata*; *Programmata* → *Cancellata*. *Completata* si ottiene solo emettendo il referto. Il medico modifica solo stato, data e luogo delle proprie visite; una visita chiusa accetta solo modifiche al pagamento. Pagamento: *Da saldare* → *Saldato*; se una visita saldata viene cancellata, il pagamento passa automaticamente a *Da rimborsare*, poi *Rimborsato*.", responses=errori(400, 401, 403, 404))
def update_prenotazione(id_prenotazione: int, dati_aggiornamento: schemas.PrenotazioneUpdate, db: DbSession, current_user: AdminOMedico):
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)

    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if ha_ruolo(current_user, models.RuoloUtente.medico) and cast(int, db_prenotazione.id_medico) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi modificare la prenotazione di un altro medico.")

    servizi.verifica_modifica_prenotazione(db, db_prenotazione, dati_aggiornamento, current_user)

    return crud.update_prenotazione(db, id_prenotazione, dati_aggiornamento)

# Rotta per cancellare una prenotazione presente nel sistema
@router.delete("/{id_prenotazione}", response_model=schemas.PrenotazioneResponse, summary="Eliminazione o ritiro di una prenotazione", description="Il paziente può ritirare solo una propria richiesta *In attesa*. Una prenotazione refertata o con un pagamento registrato non si elimina (`409`): va cancellata.", responses=errori(400, 401, 403, 404, 409))
def delete_prenotazione(id_prenotazione: int, db: DbSession, current_user: AdminOPaziente):
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)

    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if ha_ruolo(current_user, models.RuoloUtente.paziente) and cast(int, db_prenotazione.id_paziente) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi cancellare la prenotazione di un altro paziente.")

    servizi.verifica_eliminazione_prenotazione(db, db_prenotazione, current_user)

    return crud.delete_prenotazione(db, id_prenotazione)
