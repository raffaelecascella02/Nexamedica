"""Rotte: medici."""
from typing import cast

from fastapi import APIRouter, HTTPException

import crud
import models
import schemas
import servizi
from dipendenze import DbSession, UtenteAutenticato, SoloAdmin
from documentazione import errori

router = APIRouter(prefix="/medici", tags=["Medici"])

# Rotta per leggere tutti i medici inseriti
@router.get("/", response_model=list[schemas.MedicoResponse], summary="Elenco dei medici", responses=errori(401))
def lista_medici(db: DbSession, current_user: UtenteAutenticato):
    return crud.get_medici(db)

# Rotta per leggere i dati di un medico da DB
@router.get("/{id_medico}", response_model=schemas.MedicoResponse, summary="Dettaglio di un medico", responses=errori(401, 404))
def lista_medico_by_id(id_medico: int, db: DbSession, current_user: UtenteAutenticato):
    db_medico = crud.get_medico(db, id_medico)

    if not db_medico:
            raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")
    
    return db_medico

# Rotta per l'inserimento di un medico a DB
@router.post("/", response_model=schemas.MedicoResponse, status_code=201, summary="Registrazione di un nuovo medico", responses=errori(400, 401, 403, 409))
def create_medico(medico: schemas.MedicoCreate, db: DbSession, current_user: SoloAdmin):
    db_medico = crud.get_medico_by_matricola(db, matricola=medico.matricola.upper())

    if db_medico:
        raise HTTPException(status_code=400, detail="Matricola già registrata a sistema.")

    if crud.email_gia_registrata(db, medico.email):
        raise HTTPException(status_code=400, detail="Email già registrata a sistema.")

    return servizi.esegui_con_controllo_integrita(db, crud.create_medico, medico)

# Rotta per l'aggiornamento di un medico (payload parziale)
@router.patch("/{id_medico}", response_model=schemas.MedicoResponse, summary="Modifica parziale dei dati di un medico", responses=errori(400, 401, 403, 404, 409))
def update_medico(id_medico: int, aggiornamento_medico: schemas.MedicoUpdate, db: DbSession, current_user: SoloAdmin):
    db_medico = crud.get_medico(db, id_medico)

    if not db_medico:
        raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")

    if aggiornamento_medico.email and crud.email_gia_registrata(db, aggiornamento_medico.email, escludi_id=id_medico):
        raise HTTPException(status_code=400, detail="Email già registrata a sistema.")

    if aggiornamento_medico.matricola:
        db_matricola = crud.get_medico_by_matricola(db, aggiornamento_medico.matricola.upper())
        if db_matricola and cast(int, db_matricola.id_medico) != id_medico:
            raise HTTPException(status_code=400, detail="Matricola già registrata a sistema.")

    return servizi.esegui_con_controllo_integrita(db, crud.update_medico, id_medico, aggiornamento_medico)

# Rotta per l'eliminazione di un medico a DB tramite ID (PK)
@router.delete("/{id_medico}", response_model=schemas.MedicoResponse, summary="Eliminazione di un medico per ID", description="Bloccata con `409` se il medico ha prenotazioni associate.", responses=errori(401, 403, 404, 409))
def delete_medico(id_medico: int, db: DbSession, current_user: SoloAdmin):
    if crud.esistono_prenotazioni(db, models.Prenotazione.id_medico, id_medico):
        raise HTTPException(status_code=409, detail="Impossibile eliminare il medico: ha prenotazioni associate.")

    db_medico = crud.delete_medico(db, id_medico)

    if not db_medico:
        raise HTTPException(status_code=404, detail="ID medico non presente a sistema.")

    return db_medico

# Rotta per l'eliminazione di un medico a DB tramite matricola
@router.delete("/matricola/{matricola}", response_model=schemas.MedicoResponse, summary="Eliminazione di un medico per matricola", description="Bloccata con `409` se il medico ha prenotazioni associate.", responses=errori(401, 403, 404, 409))
def delete_medico_by_matricola(matricola: str, db: DbSession, current_user: SoloAdmin):
    db_esistente = crud.get_medico_by_matricola(db, matricola.upper())
    if db_esistente and crud.esistono_prenotazioni(db, models.Prenotazione.id_medico, db_esistente.id_medico):
        raise HTTPException(status_code=409, detail="Impossibile eliminare il medico: ha prenotazioni associate.")

    db_medico = crud.delete_medico_by_matricola(db, matricola)

    if not db_medico:
        raise HTTPException(status_code=404, detail="Matricola medico non presente a sistema.")

    return db_medico
