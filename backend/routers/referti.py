"""Rotte: referti."""
from typing import cast
from datetime import date

from fastapi import APIRouter, HTTPException

import crud
import models
import schemas
import servizi
from dipendenze import DbSession, ha_ruolo, SoloAdmin, SoloMedico, MedicoOPaziente, QualsiasiRuolo
from documentazione import errori

router = APIRouter(prefix="/referti", tags=["Referti"])

# Rotta per leggere tutti i referti presenti a sistema (con paginazione)
@router.get("/", response_model=list[schemas.RefertoResponse], summary="Elenco dei referti visibili all'utente", description="L'amministratore vede tutti i referti, il medico quelli delle proprie visite, il paziente i propri.", responses=errori(401, 403))
def lista_referti(
    db: DbSession,
    current_user: QualsiasiRuolo,
    skip: int = 0,
    amount: int = 100,
    ):

    if ha_ruolo(current_user, models.RuoloUtente.paziente):
        return (
            db.query(models.Referto)
            .join(models.Prenotazione)
            .filter(models.Prenotazione.id_paziente == current_user.id_account)
            .all()
        )
    if ha_ruolo(current_user, models.RuoloUtente.medico):
        return (
            db.query(models.Referto)
            .join(models.Prenotazione)
            .filter(models.Prenotazione.id_medico == current_user.id_account)
            .all()
        )
    return crud.get_referti(db, skip, amount)

# Rotta per leggere un singolo referto tramite ID
@router.get("/{id_referto}", response_model=schemas.RefertoResponse, summary="Dettaglio di un referto", responses=errori(401, 403, 404))
def lista_referto_by_id(id_referto: int, db: DbSession, current_user: MedicoOPaziente):
    db_referto = crud.get_referto(db, id_referto)

    if not db_referto:
        raise HTTPException(status_code=404, detail="ID referto non presente a sistema.")

    if ha_ruolo(current_user, models.RuoloUtente.paziente):
        db_prenotazione = crud.get_prenotazione(db, cast(int, db_referto.id_prenotazione))
        if not db_prenotazione or cast(int, db_prenotazione.id_paziente) != cast(int, current_user.id_account):
            raise HTTPException(status_code=403, detail="Non puoi visualizzare il referto di un altro paziente.")

    servizi.verifica_titolarita_medico(db, current_user, cast(int, db_referto.id_prenotazione))
    return db_referto

# Rotta per leggere il referto associato a una specifica prenotazione
@router.get("/prenotazione/{id_prenotazione}", response_model=schemas.RefertoResponse, summary="Referto di una prenotazione", responses=errori(401, 403, 404))
def lista_referto_by_prenotazione(id_prenotazione: int, db: DbSession, current_user: MedicoOPaziente):
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)
    if not db_prenotazione:
        raise HTTPException(status_code=404, detail="ID prenotazione non presente a sistema.")

    if ha_ruolo(current_user, models.RuoloUtente.paziente) and cast(int, db_prenotazione.id_paziente) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi visualizzare il referto di un altro paziente.")

    servizi.verifica_titolarita_medico(db, current_user, id_prenotazione)
    db_referto = crud.get_referto_by_id_prenotazione(db, id_prenotazione)
    if not db_referto:
        raise HTTPException(status_code=404, detail="Nessun referto emesso per questa prenotazione.")

    return db_referto

# Rotta per leggere tutti i referti emessi in una specifica data
@router.get("/data/{data_emissione}", response_model=list[schemas.RefertoResponse], summary="Referti del medico per data di emissione", responses=errori(401, 403))
def lista_referti_by_data(data_emissione: date, db: DbSession, current_user: SoloMedico):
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
@router.post("/", response_model=schemas.RefertoResponse, status_code=201, summary="Emissione di un referto", description="Solo il medico titolare della prenotazione, solo dopo la data della visita e una sola volta per prenotazione. La data di emissione è quella del server; la visita passa a *Completata*.", responses=errori(400, 401, 403, 404))
def create_referto(referto: schemas.RefertoCreate, db: DbSession, current_user: SoloMedico):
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
@router.patch("/{id_referto}", response_model=schemas.RefertoResponse, summary="Modifica di un referto", description="Solo il medico titolare della prenotazione.", responses=errori(401, 403, 404))
def update_referto(id_referto: int, dati_aggiornamento: schemas.RefertoUpdate, db: DbSession, current_user: SoloMedico):
    db_referto = crud.get_referto(db, id_referto)

    if not db_referto:
        raise HTTPException(status_code=404, detail="ID referto non presente a sistema.")

    servizi.verifica_titolarita_medico(db, current_user, cast(int, db_referto.id_prenotazione))
    return crud.update_referto(db, id_referto, dati_aggiornamento)

# Rotta per cancellare un referto a sistema
@router.delete("/{id_referto}", response_model=schemas.RefertoResponse, summary="Eliminazione di un referto", responses=errori(401, 403, 404))
def delete_referto(id_referto: int, db: DbSession, current_user: SoloAdmin):
    db_referto = crud.delete_referto(db, id_referto)

    if not db_referto:
        raise HTTPException(status_code=404, detail="ID referto non presente a sistema.")

    return db_referto
