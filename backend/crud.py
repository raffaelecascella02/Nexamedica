from sqlalchemy.orm import Session
import models, schemas, security
from datetime import date

#region AUTENTICAZIONE
# Le email vengono salvate e confrontate sempre in minuscolo e senza spazi
def normalizza_email(email: str) -> str:
    return email.strip().lower()

def get_account_by_email(db: Session, email: str):
    return db.query(models.Account).filter(models.Account.email == normalizza_email(email)).first()

# True se l'email appartiene già a un account diverso da quello indicato (utile nei PATCH)
def email_gia_registrata(db: Session, email: str, escludi_id: int | None = None) -> bool:
    db_account = get_account_by_email(db, email)
    return db_account is not None and bool(db_account.id_account != escludi_id)
#endregion

#region CONTROLLO DIPENDENZE
# Verifiche usate prima delle DELETE: un record clinico o contabile collegato blocca la cancellazione
def esistono_prenotazioni(db: Session, campo, valore) -> bool:
    return db.query(models.Prenotazione).filter(campo == valore).first() is not None
#endregion

#region PAZIENTE
# CREATE
def create_paziente(db: Session, paziente: schemas.PazienteCreate):
    db_paziente = models.Paziente(
        email = normalizza_email(paziente.email),
        hashed_password = security.get_password_hash(paziente.password),
        ruolo = models.RuoloUtente.paziente,

        nome = paziente.nome,
        cognome = paziente.cognome,
        sesso = paziente.sesso,
        data_nascita = paziente.data_nascita,
        codice_fiscale = paziente.codice_fiscale,
        indirizzo_residenza = paziente.indirizzo_residenza,
        indirizzo_domicilio = paziente.indirizzo_domicilio,
        recapito_telefonico = paziente.recapito_telefonico,
    )

    db.add(db_paziente)
    db.commit()
    db.refresh(db_paziente)
    return db_paziente

# READ
def get_paziente(db: Session, paziente_id: int):
    return db.query(models.Paziente).filter(models.Paziente.id_paziente == paziente_id).first()

def get_paziente_by_cf(db: Session, codice_fiscale: str):
    return db.query(models.Paziente).filter(models.Paziente.codice_fiscale == codice_fiscale).first()

def get_pazienti(db: Session, skip: int = 0, amount: int = 100):
    return db.query(models.Paziente).offset(skip).limit(amount).all()

# UPDATE
def update_paziente(db: Session, paziente_id: int, dati_aggiornamento: schemas.PazienteUpdate):
    db_paziente = get_paziente(db, paziente_id)

    if db_paziente:
        # Trasforma i dati in ingresso in un dizionario, scartando i campi non inviati
        update_data = dati_aggiornamento.model_dump(exclude_unset=True)
    
        for chiave, valore in update_data.items():
            if chiave == "password":
                setattr(db_paziente, "hashed_password", security.get_password_hash(valore))
            elif chiave == "ruolo":
                continue
            elif chiave == "email":
                setattr(db_paziente, "email", normalizza_email(valore))
            else:
                setattr(db_paziente, chiave, valore)

        db.commit()
        db.refresh(db_paziente)

    return db_paziente

# DELETE
def delete_paziente(db: Session, paziente_id: int):
    db_paziente = get_paziente(db, paziente_id)

    if db_paziente:
        db.delete(db_paziente)
        db.commit()

    return db_paziente

def delete_paziente_by_cf(db: Session, codice_fiscale: str):
    db_paziente = get_paziente_by_cf(db, codice_fiscale.upper())
    if db_paziente:
        db.delete(db_paziente)
        db.commit()
    return db_paziente

#endregion

#region MEDICO
# CREATE
def create_medico(db: Session, medico: schemas.MedicoCreate):
    db_medico = models.Medico(
        email = normalizza_email(medico.email),
        hashed_password = security.get_password_hash(medico.password),
        ruolo = models.RuoloUtente.medico,

        nome = medico.nome,
        cognome = medico.cognome,
        matricola = medico.matricola.upper(),
        specializzazione = medico.specializzazione,
        reparto = medico.reparto
    )

    db.add(db_medico)
    db.commit()
    db.refresh(db_medico)
    return db_medico

# READ
def get_medico(db: Session, medico_id: int):
    return db.query(models.Medico).filter(models.Medico.id_medico == medico_id).first()

def get_medico_by_matricola(db: Session, matricola: str):
    return db.query(models.Medico).filter(models.Medico.matricola == matricola).first()

def get_medici(db: Session, skip: int = 0, amount: int = 100):
    return db.query(models.Medico).offset(skip).limit(amount).all()

# UPDATE
def update_medico(db: Session, medico_id: int, dati_aggiornamento: schemas.MedicoUpdate):
    db_medico = get_medico(db, medico_id)

    if db_medico:
        update_data = dati_aggiornamento.model_dump(exclude_unset=True)
    
        for chiave, valore in update_data.items():
            if chiave == "password":
                setattr(db_medico, "hashed_password", security.get_password_hash(valore))
            elif chiave == "ruolo":
                continue
            elif chiave == "email":
                setattr(db_medico, "email", normalizza_email(valore))
            elif chiave == "matricola":
                setattr(db_medico, "matricola", valore.upper())
            else:
                setattr(db_medico, chiave, valore)

        db.commit()
        db.refresh(db_medico)

    return db_medico

# DELETE
def delete_medico(db: Session, medico_id: int):
    db_medico = get_medico(db, medico_id)

    if db_medico:
        db.delete(db_medico)
        db.commit()

    return db_medico

def delete_medico_by_matricola(db: Session, matricola: str):
    db_medico = get_medico_by_matricola(db, matricola.upper())
    if db_medico:
        db.delete(db_medico)
        db.commit()
    return db_medico
#endregion

#region CATALOGO PRESTAZIONI
# CREATE
def create_prestazione(db: Session, catalogo_prestazioni: schemas.CatalogoPrestazioniCreate):
    db_catalogo = models.CatalogoPrestazioni(
        nome_visita = catalogo_prestazioni.nome_visita,
        costo_base = catalogo_prestazioni.costo_base,
        specializzazione= catalogo_prestazioni.specializzazione
    )

    db.add(db_catalogo)
    db.commit()
    db.refresh(db_catalogo)
    return db_catalogo

# READ
def get_prestazioni(db: Session, skip: int = 0, amount: int = 100):
    return db.query(models.CatalogoPrestazioni).offset(skip).limit(amount).all()

def get_prestazione(db: Session, prestazione_id: int):
    return db.query(models.CatalogoPrestazioni).filter(models.CatalogoPrestazioni.id_prestazione == prestazione_id).first()

def get_prestazione_by_nome(db: Session, nome_visita: str):
    return db.query(models.CatalogoPrestazioni).filter(models.CatalogoPrestazioni.nome_visita.ilike(nome_visita.strip())).first()

# UPDATE
def update_prestazione(db: Session, prestazione_id: int, dati_aggiornamento: schemas.CatalogoPrestazioniUpdate):
    db_prestazione = get_prestazione(db, prestazione_id)

    if db_prestazione:
            update_data = dati_aggiornamento.model_dump(exclude_unset=True)
        
            for chiave, valore in update_data.items():
                setattr(db_prestazione, chiave, valore)
    
            db.commit()
            db.refresh(db_prestazione)
    
    return db_prestazione

# DELETE
def delete_prestazione(db: Session, prestazione_id: int):
    db_prestazione = get_prestazione(db, prestazione_id)

    if db_prestazione:
        db.delete(db_prestazione)
        db.commit()

    return db_prestazione
# endregion

#region PRENOTAZIONE
# CREATE
def create_prenotazione(db: Session, prenotazione: schemas.PrenotazioneCreate, costo_applicato: float):
    db_prenotazione = models.Prenotazione(
        id_paziente = prenotazione.id_paziente,
        id_medico = prenotazione.id_medico,
        id_prestazione = prenotazione.id_prestazione,
        data_prenotazione = date.today(),
        data_appuntamento = prenotazione.data_appuntamento,
        luogo = prenotazione.luogo or "-",
        stato_visita = prenotazione.stato_visita,
        costo_applicato = costo_applicato,
        stato_pagamento = prenotazione.stato_pagamento
    )

    db.add(db_prenotazione)
    db.commit()
    db.refresh(db_prenotazione)
    return db_prenotazione

# READ
def get_prenotazioni(db: Session, skip: int = 0, amount: int = 100):
    return db.query(models.Prenotazione).offset(skip).limit(amount).all()

def get_prenotazione(db: Session, prenotazione_id: int):
    return db.query(models.Prenotazione).filter(models.Prenotazione.id_prenotazione == prenotazione_id).first()

def get_prenotazioni_by_paziente(db: Session, paziente_id: int):
    return db.query(models.Prenotazione).filter(models.Prenotazione.id_paziente == paziente_id).all()

def get_prenotazioni_by_medico(db: Session, medico_id: int):
    return db.query(models.Prenotazione).filter(models.Prenotazione.id_medico == medico_id).all()

def get_prenotazione_duplicata(
    db: Session,
    paziente_id: int,
    medico_id: int,
    prestazione_id: int,
    data_appuntamento: date
):
    return db.query(models.Prenotazione).filter(
        models.Prenotazione.id_paziente == paziente_id,
        models.Prenotazione.id_medico == medico_id,
        models.Prenotazione.id_prestazione == prestazione_id,
        models.Prenotazione.data_appuntamento == data_appuntamento
    ).first()

# UPDATE
def update_prenotazione(db: Session, prenotazione_id: int, dati_aggiornamento: schemas.PrenotazioneUpdate):
    db_prenotazione = get_prenotazione(db, prenotazione_id)

    if db_prenotazione:
        update_data = dati_aggiornamento.model_dump(exclude_unset=True)
    
        for chiave, valore in update_data.items():
            setattr(db_prenotazione, chiave, valore)
            
        db.commit()
        db.refresh(db_prenotazione)
    
    return db_prenotazione

# DELETE
def delete_prenotazione(db: Session, prenotazione_id: int):
    db_prenotazione = get_prenotazione(db, prenotazione_id)

    if db_prenotazione:
        db.delete(db_prenotazione)
        db.commit()

    return db_prenotazione
#endregion

#region REFERTO
# CREATE
def create_referto(db: Session, referto: schemas.RefertoCreate):
    db_referto = models.Referto(
        id_prenotazione = referto.id_prenotazione,
        data_emissione = date.today(),
        descrizione_sintomi = referto.descrizione_sintomi,
        diagnosi = referto.diagnosi
    )

    db.add(db_referto)
    db.commit()
    db.refresh(db_referto)
    return db_referto

# READ
def get_referti(db: Session, skip: int = 0, amount: int = 100):
    return db.query(models.Referto).offset(skip).limit(amount).all()

def get_referto(db: Session, referto_id: int):
    return db.query(models.Referto).filter(models.Referto.id_referto == referto_id).first()

def get_referto_by_id_prenotazione(db: Session, prenotazione_id: int):
    return db.query(models.Referto).filter(models.Referto.id_prenotazione == prenotazione_id).first()

def get_referti_by_data_emissione(db: Session, data_emissione: date):
    return db.query(models.Referto).filter(models.Referto.data_emissione == data_emissione).all()

# UPDATE
def update_referto(db: Session, referto_id: int, dati_aggiornamento: schemas.RefertoUpdate):
    db_referto = get_referto(db, referto_id)

    if db_referto:
        update_data = dati_aggiornamento.model_dump(exclude_unset=True)

        for chiave, valore in update_data.items():
            setattr(db_referto, chiave, valore)
            
        db.commit()
        db.refresh(db_referto)

    return db_referto

# DELETE
def delete_referto(db: Session, referto_id: int):
    db_referto = get_referto(db, referto_id)

    if db_referto:
        db.delete(db_referto)
        db.commit()

    return db_referto
#endregion