"""Rotte: pazienti."""
from typing import cast
from datetime import date

from fastapi import APIRouter, HTTPException

import crud
import models
import schemas
import servizi
from dipendenze import DbSession, ha_ruolo, SoloAdmin, AdminOMedico, AdminOPaziente, QualsiasiRuolo
from documentazione import errori

router = APIRouter(prefix="/pazienti", tags=["Pazienti"])

# Rotta per leggere tutti i pazienti inseriti
@router.get("/", response_model=list[schemas.PazienteResponse], summary="Elenco dei pazienti", description="L'amministratore vede tutti i pazienti, il medico solo quelli che hanno almeno una prenotazione con lui.", responses=errori(401, 403))
def lista_pazienti(db: DbSession, current_user: AdminOMedico):
    if ha_ruolo(current_user, models.RuoloUtente.medico):
        propri = db.query(models.Prenotazione.id_paziente).filter(models.Prenotazione.id_medico == current_user.id_account)
        return db.query(models.Paziente).filter(models.Paziente.id_paziente.in_(propri)).all()
    return crud.get_pazienti(db)

# Rotta per leggere i dati di un paziente da DB
@router.get("/{id_paziente}", response_model=schemas.PazienteResponse, summary="Dettaglio di un paziente", description="Il paziente vede solo i propri dati, il medico solo quelli dei propri pazienti.", responses=errori(401, 403, 404))
def lista_paziente_by_id(id_paziente: int, db: DbSession, current_user: QualsiasiRuolo):
    if ha_ruolo(current_user, models.RuoloUtente.paziente) and cast(int, current_user.id_account) != id_paziente:
        raise HTTPException(status_code=403, detail="Non puoi visualizzare i dati di un altro paziente.")

    if ha_ruolo(current_user, models.RuoloUtente.medico) and not db.query(models.Prenotazione).filter(
            models.Prenotazione.id_paziente == id_paziente, models.Prenotazione.id_medico == current_user.id_account).first():
        raise HTTPException(status_code=403, detail="Non puoi visualizzare i dati di un paziente che non ha prenotazioni con te.")

    db_paziente = crud.get_paziente(db, id_paziente)

    if not db_paziente:
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    return db_paziente

# Rotta per l'inserimento di un paziente a DB
@router.post("/", response_model=schemas.PazienteResponse, status_code=201, summary="Registrazione di un nuovo paziente", description="Rotta pubblica. Email e codice fiscale devono essere univoci; il codice fiscale (omocodia compresa) deve avere un carattere di controllo corretto ed essere coerente con data di nascita e sesso (con sesso *Altro* il controllo sul sesso non si applica).", responses=errori(409))
def create_paziente(paziente: schemas.PazienteCreate, db: DbSession):
    db_paziente = crud.get_paziente_by_cf(db, codice_fiscale=paziente.codice_fiscale)

    if db_paziente:
        raise HTTPException(status_code=409, detail="Codice Fiscale già registrato a sistema.")

    if crud.email_gia_registrata(db, paziente.email):
        raise HTTPException(status_code=409, detail="Email già registrata a sistema.")

    return servizi.esegui_con_controllo_integrita(db, crud.create_paziente, paziente)

# Rotta per l'aggiornamento di un paziente (payload parziale)
@router.patch("/{id_paziente}", response_model=schemas.PazienteResponse, summary="Modifica parziale dei dati di un paziente", description="Il paziente può modificare solo i propri dati. Se cambia uno tra codice fiscale, data di nascita e sesso, la coerenza è verificata sui valori risultanti.", responses=errori(401, 403, 404, 409, 422))
def update_paziente(id_paziente: int, aggiornamento_paziente: schemas.PazienteUpdate, db: DbSession, current_user: AdminOPaziente):
    if ha_ruolo(current_user, models.RuoloUtente.paziente) and cast(int, current_user.id_account) != id_paziente:
        raise HTTPException(status_code=403, detail="Non puoi modificare i dati di un altro paziente.")
    
    db_paziente = crud.get_paziente(db, id_paziente)

    if not db_paziente:
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    if aggiornamento_paziente.email and crud.email_gia_registrata(db, aggiornamento_paziente.email, escludi_id=id_paziente):
        raise HTTPException(status_code=409, detail="Email già registrata a sistema.")

    if aggiornamento_paziente.codice_fiscale:
        db_cf = crud.get_paziente_by_cf(db, aggiornamento_paziente.codice_fiscale)
        if db_cf and cast(int, db_cf.id_paziente) != id_paziente:
            raise HTTPException(status_code=409, detail="Codice Fiscale già registrato a sistema.")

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

    return servizi.esegui_con_controllo_integrita(db, crud.update_paziente, id_paziente, aggiornamento_paziente)

# Rotta per l'eliminazione di un paziente a DB tramite ID (PK)
@router.delete("/{id_paziente}", response_model=schemas.PazienteResponse, summary="Eliminazione di un paziente per ID", description="Bloccata con `409` se il paziente ha prenotazioni: la storia clinica e contabile non si cancella.", responses=errori(401, 403, 404, 409))
def delete_paziente(id_paziente: int, db: DbSession, current_user: SoloAdmin):
    if crud.esistono_prenotazioni(db, models.Prenotazione.id_paziente, id_paziente):
        raise HTTPException(status_code=409, detail="Impossibile eliminare il paziente: esistono prenotazioni a suo nome.")

    db_paziente = crud.delete_paziente(db, id_paziente)

    if not db_paziente:
        raise HTTPException(status_code=404, detail="ID paziente non presente a sistema.")

    return db_paziente

# Rotta per l'eliminazione di un paziente a DB tramite Codice Fiscale
@router.delete("/cf/{codice_fiscale}", response_model=schemas.PazienteResponse, summary="Eliminazione di un paziente per codice fiscale", description="Bloccata con `409` se il paziente ha prenotazioni.", responses=errori(401, 403, 404, 409))
def delete_paziente_by_cf(codice_fiscale: str, db: DbSession, current_user: SoloAdmin):
    db_esistente = crud.get_paziente_by_cf(db, codice_fiscale.upper())
    if db_esistente and crud.esistono_prenotazioni(db, models.Prenotazione.id_paziente, db_esistente.id_paziente):
        raise HTTPException(status_code=409, detail="Impossibile eliminare il paziente: esistono prenotazioni a suo nome.")

    db_paziente = crud.delete_paziente_by_cf(db, codice_fiscale)

    if not db_paziente:
        raise HTTPException(status_code=404, detail="Codice Fiscale paziente non presente a sistema.")

    return db_paziente
