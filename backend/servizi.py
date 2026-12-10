"""
Regole di dominio condivise dalle rotte: ciclo di vita della visita, titolarità dei dati clinici
e traduzione delle violazioni di vincoli del database in errori HTTP gestiti.
Le rotte si occupano di HTTP (parametri, autorizzazioni, risposte); qui stanno le regole del poliambulatorio.
"""
from typing import cast

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import crud
import models
import schemas
from dipendenze import ha_ruolo

V = models.StatoVisita

# Ciclo di vita della visita: da ogni stato si può passare solo agli stati elencati.
# "Completata" non compare come destinazione: la imposta solo l'emissione del referto.
TRANSIZIONI_STATO_VISITA = {
    V.in_attesa: {V.programmata, V.cancellata},
    V.programmata: {V.cancellata},
    V.completata: set(),
    V.cancellata: set(),
}
STATI_FINALI = {V.completata, V.cancellata}
CAMPI_MODIFICABILI_DAL_MEDICO = {"stato_visita", "data_appuntamento", "luogo"}


def esegui_con_controllo_integrita(db: Session, operazione, *args):
    """Esegue un'operazione CRUD trasformando le violazioni dei vincoli del DB in un errore 409."""
    try:
        return operazione(db, *args)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Operazione in conflitto con dati già presenti (vincolo di unicità o di integrità).")


def verifica_titolarita_medico(db: Session, current_user: models.Account, id_prenotazione: int) -> None:
    """Un medico può leggere o modificare solo i referti delle proprie prenotazioni (per gli altri ruoli non fa nulla)."""
    if not ha_ruolo(current_user, models.RuoloUtente.medico):
        return
    db_prenotazione = crud.get_prenotazione(db, id_prenotazione)
    if not db_prenotazione or cast(int, db_prenotazione.id_medico) != cast(int, current_user.id_account):
        raise HTTPException(status_code=403, detail="Non puoi accedere ai referti delle prenotazioni di un altro medico.")


def verifica_modifica_prenotazione(db: Session, db_prenotazione: models.Prenotazione,
                                   dati: schemas.PrenotazioneUpdate, current_user: models.Account) -> None:
    """Applica le regole di dominio a una modifica parziale (PATCH) di una prenotazione; solleva HTTPException se violate."""
    campi_inviati = set(dati.model_dump(exclude_unset=True))
    stato_attuale = cast(models.StatoVisita, db_prenotazione.stato_visita)

    # Pagamenti e costi sono di competenza amministrativa
    if ha_ruolo(current_user, models.RuoloUtente.medico) and campi_inviati - CAMPI_MODIFICABILI_DAL_MEDICO:
        raise HTTPException(status_code=403, detail="Il medico può modificare solo stato, data e luogo della visita.")

    # Una visita chiusa resta immutabile, salvo la registrazione del pagamento
    if stato_attuale in STATI_FINALI and campi_inviati - {"stato_pagamento"}:
        raise HTTPException(status_code=400, detail=f"La visita è in stato '{stato_attuale.value}' e non può più essere modificata.")

    if dati.stato_visita is not None and dati.stato_visita != stato_attuale:
        if dati.stato_visita not in TRANSIZIONI_STATO_VISITA[stato_attuale]:
            raise HTTPException(
                status_code=400,
                detail=f"Passaggio di stato non consentito: da '{stato_attuale.value}' a '{dati.stato_visita.value}'."
            )

    if dati.stato_pagamento == models.StatoPagamento.saldato and stato_attuale == V.cancellata:
        raise HTTPException(status_code=400, detail="Una visita cancellata non prevede pagamento.")

    if dati.costo_applicato is not None:
        db_prestazione = crud.get_prestazione(db, cast(int, db_prenotazione.id_prestazione))
        if db_prestazione and dati.costo_applicato > cast(float, db_prestazione.costo_base):
            raise HTTPException(
                status_code=400,
                detail=f"Il costo applicato non può superare il costo base a catalogo ({db_prestazione.costo_base} €)."
            )
