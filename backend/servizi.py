"""
Regole di dominio condivise dalle rotte: ciclo di vita della visita, titolarità dei dati clinici
e traduzione delle violazioni di vincoli del database in errori HTTP gestiti.
Le rotte si occupano di HTTP (parametri, autorizzazioni, risposte); qui stanno le regole del poliambulatorio.
"""
from datetime import date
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

P = models.StatoPagamento

# Passaggi di stato del pagamento ammessi su richiesta esplicita (PATCH).
# "Da rimborsare" non è tra le destinazioni: lo imposta il sistema quando si cancella una visita già saldata.
TRANSIZIONI_PAGAMENTO = {
    P.da_saldare: {P.saldato},
    P.saldato: set(),
    P.da_rimborsare: {P.rimborsato},
    P.rimborsato: set(),
}
# Stati che indicano un movimento economico avvenuto: la prenotazione va conservata come traccia contabile
PAGAMENTI_REGISTRATI = {P.saldato, P.da_rimborsare, P.rimborsato}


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
    """
    Applica le regole di dominio a una modifica parziale (PATCH) di una prenotazione; solleva HTTPException se violate.
    Se la modifica cancella una visita già saldata, imposta il pagamento a "Da rimborsare".
    """
    campi_inviati = set(dati.model_dump(exclude_unset=True))
    stato_attuale = cast(models.StatoVisita, db_prenotazione.stato_visita)
    pagamento_attuale = cast(models.StatoPagamento, db_prenotazione.stato_pagamento)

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

    if dati.stato_pagamento == P.saldato and stato_attuale == V.cancellata:
        raise HTTPException(status_code=400, detail="Una visita cancellata non prevede pagamento.")

    if dati.stato_pagamento is not None and dati.stato_pagamento != pagamento_attuale:
        if dati.stato_pagamento not in TRANSIZIONI_PAGAMENTO[pagamento_attuale]:
            raise HTTPException(
                status_code=400,
                detail=f"Passaggio di stato del pagamento non consentito: da '{pagamento_attuale.value}' a '{dati.stato_pagamento.value}'."
            )

    if dati.costo_applicato is not None:
        db_prestazione = crud.get_prestazione(db, cast(int, db_prenotazione.id_prestazione))
        if db_prestazione and dati.costo_applicato > cast(float, db_prestazione.costo_base):
            raise HTTPException(
                status_code=400,
                detail=f"Il costo applicato non può superare il costo base a catalogo ({db_prestazione.costo_base} €)."
            )

    # Cancellare una visita già pagata non annulla il pagamento: nasce un debito della struttura verso il paziente
    if dati.stato_visita == V.cancellata and pagamento_attuale == P.saldato:
        dati.stato_pagamento = P.da_rimborsare


def prepara_nuova_prenotazione(db: Session, prenotazione: schemas.PrenotazioneCreate, db_medico: models.Medico,
                               db_prestazione: models.CatalogoPrestazioni, current_user: models.Account) -> None:
    """
    Applica le regole di dominio a una nuova prenotazione e ne completa i valori decisi dal sistema.
    Solleva HTTPException se la prenotazione non è ammessa.
    """
    if cast(str, db_medico.specializzazione) != cast(str, db_prestazione.specializzazione):
        raise HTTPException(
            status_code=400,
            detail=f"Il medico selezionato ({db_medico.specializzazione}) non è abilitato per questa prestazione ({db_prestazione.specializzazione})."
        )

    if crud.get_prenotazione_duplicata(db, prenotazione.id_paziente, prenotazione.id_medico,
                                       prenotazione.id_prestazione, prenotazione.data_appuntamento):
        raise HTTPException(status_code=400, detail="Prenotazione già presente per questa data.")

    # Il luogo è il reparto del medico, salvo indicazione diversa dell'amministrazione
    if not prenotazione.luogo or ha_ruolo(current_user, models.RuoloUtente.paziente):
        prenotazione.luogo = f"Reparto {db_medico.reparto}"

    # La richiesta del paziente nasce sempre in attesa di conferma e da saldare
    if ha_ruolo(current_user, models.RuoloUtente.paziente):
        prenotazione.stato_visita = V.in_attesa
        prenotazione.stato_pagamento = models.StatoPagamento.da_saldare

    # Una prenotazione nasce sempre aperta: "Completata" si ottiene solo con il referto
    if prenotazione.stato_visita in STATI_FINALI:
        raise HTTPException(status_code=400, detail="Una nuova prenotazione deve essere 'In attesa' o 'Programmata'.")


def verifica_eliminazione_prenotazione(db: Session, db_prenotazione: models.Prenotazione, current_user: models.Account) -> None:
    """
    Una prenotazione refertata o con un pagamento registrato non si elimina (si cancella, così resta la traccia
    clinica e contabile); il paziente può ritirare solo una richiesta ancora in attesa.
    """
    if crud.get_referto_by_id_prenotazione(db, cast(int, db_prenotazione.id_prenotazione)):
        raise HTTPException(status_code=409, detail="Impossibile eliminare una prenotazione già refertata.")

    if cast(models.StatoPagamento, db_prenotazione.stato_pagamento) in PAGAMENTI_REGISTRATI:
        raise HTTPException(
            status_code=409,
            detail="Sulla prenotazione risulta un pagamento: va cancellata, non eliminata, per conservare la traccia contabile."
        )

    if ha_ruolo(current_user, models.RuoloUtente.paziente) and cast(models.StatoVisita, db_prenotazione.stato_visita) != V.in_attesa:
        raise HTTPException(status_code=400, detail="Puoi ritirare solo una richiesta ancora 'In attesa'.")


def verifica_emissione_referto(db: Session, db_prenotazione: models.Prenotazione) -> None:
    """Il referto si emette una sola volta, su una visita programmata e solo dopo la data della visita."""
    if cast(models.StatoVisita, db_prenotazione.stato_visita) != V.programmata:
        raise HTTPException(status_code=400, detail="Puoi emettere un referto solo per una visita in stato 'Programmata'.")

    if crud.get_referto_by_id_prenotazione(db, cast(int, db_prenotazione.id_prenotazione)):
        raise HTTPException(status_code=400, detail="Referto già presente per questa prenotazione.")

    if cast(date, db_prenotazione.data_appuntamento) > date.today():
        raise HTTPException(
            status_code=400,
            detail=f"La visita è prevista per il {db_prenotazione.data_appuntamento.strftime('%d/%m/%Y')}: il referto si emette dopo la visita."
        )
