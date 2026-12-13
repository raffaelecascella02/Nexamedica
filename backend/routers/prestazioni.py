"""Rotte: catalogo prestazioni."""
from typing import cast

from fastapi import APIRouter, HTTPException

import crud
import models
import schemas
from dipendenze import DbSession, SoloAdmin
from documentazione import errori

router = APIRouter(prefix="/prestazioni", tags=["Catalogo prestazioni"])

# Rotta per leggere tutte le prestazioni presenti nel catalogo
@router.get("/", response_model=list[schemas.CatalogoPrestazioniResponse], summary="Elenco delle prestazioni a catalogo")
def lista_prestazioni(db: DbSession):
    db_prestazione = crud.get_prestazioni(db)
    return db_prestazione

# Rotta per leggere i dati di una prestazione presente nel catalogo
@router.get("/{id_prestazione}", response_model=schemas.CatalogoPrestazioniResponse, summary="Dettaglio di una prestazione", responses=errori(404))
def lista_prestazione_by_id(id_prestazione: int, db: DbSession):
    db_prestazione = crud.get_prestazione(db, id_prestazione)

    if not db_prestazione:
        raise HTTPException(status_code=404, detail="ID prestazione non presente a catalogo.")
    
    return db_prestazione   

# Rotta per inserire una nuova prestazione nel catalogo
@router.post("/", response_model=schemas.CatalogoPrestazioniResponse, status_code=201, summary="Inserimento di una prestazione a catalogo", responses=errori(401, 403, 409))
def create_prestazione(prestazione: schemas.CatalogoPrestazioniCreate, db: DbSession, current_user: SoloAdmin):
    db_prestazione = crud.get_prestazione_by_nome(db, nome_visita=prestazione.nome_visita)

    if db_prestazione:
        raise HTTPException(status_code=409, detail="Prestazione già presente a catalogo.")

    return crud.create_prestazione(db, prestazione)

# Rotta per modificare una prestazione
@router.patch("/{id_prestazione}", response_model=schemas.CatalogoPrestazioniResponse, summary="Modifica di una prestazione a catalogo", responses=errori(401, 403, 404, 409))
def update_prestazione(id_prestazione: int, dati_aggiornamento: schemas.CatalogoPrestazioniUpdate, db: DbSession, current_user: SoloAdmin):
    db_prestazione = crud.get_prestazione(db, id_prestazione)

    if not db_prestazione:
        raise HTTPException(status_code=404, detail="ID prestazione non presente a catalogo.")

    # Rinominare una prestazione con il nome di un'altra creerebbe un doppione a catalogo
    if dati_aggiornamento.nome_visita:
        omonima = crud.get_prestazione_by_nome(db, dati_aggiornamento.nome_visita)
        if omonima and cast(int, omonima.id_prestazione) != id_prestazione:
            raise HTTPException(status_code=409, detail="Prestazione già presente a catalogo.")
    
    return crud.update_prestazione(db, id_prestazione, dati_aggiornamento)

# Rotta per cancellare una prestazione presente nel catalogo
@router.delete("/{id_prestazione}", response_model=schemas.CatalogoPrestazioniResponse, summary="Eliminazione di una prestazione dal catalogo", description="Bloccata con `409` se la prestazione è collegata a prenotazioni.", responses=errori(401, 403, 404, 409))
def delete_prestazione(id_prestazione: int, db: DbSession, current_user: SoloAdmin):
    if crud.esistono_prenotazioni(db, models.Prenotazione.id_prestazione, id_prestazione):
        raise HTTPException(status_code=409, detail="Impossibile eliminare la prestazione: è collegata a prenotazioni esistenti.")

    db_prestazione = crud.delete_prestazione(db, id_prestazione)

    if not db_prestazione:
        raise HTTPException(status_code=404, detail="ID prestazione non presente a catalogo.")

    return db_prestazione
