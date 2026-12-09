from pydantic import BaseModel, EmailStr, ConfigDict, Field, StringConstraints, field_validator
from typing import Annotated, Optional
from datetime import date
import codicefiscale
from models import RuoloUtente, Sesso, MansioneAmministratore, StatoPagamento, StatoVisita # Importiamo gli Enum di SQLAlchemy da models.py

# definizione tipi custom
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] # rimuove spazi inizio/fine; invalida stringhe vuote
MatricolaStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=10)] # fa lo stesso tipo di controllo su stringa "matricola"

# Verifica formale e checksum del codice fiscale (riusata in creazione e aggiornamento)
def verifica_codice_fiscale(v: str) -> str:
    if not codicefiscale.isvalid(v):
        raise ValueError("Il codice fiscale non è valido: carattere di controllo errato")
    return v

#region ACCOUNT E AUTENTICAZIONE
class AccountBase(BaseModel):
    email: EmailStr
    ruolo: RuoloUtente

class AccountCreate(AccountBase):
    password: str = Field(..., min_length=1)

class AccountResponse(AccountBase):
    id_account: int
    model_config = ConfigDict(from_attributes=True)

# autenticazione
class Token(BaseModel):
    access_token: str
    token_type: str
#endregion

#region PAZIENTE
class PazienteBase(AccountBase):
    nome: NonEmptyStr
    cognome: NonEmptyStr
    sesso: Sesso
    codice_fiscale: str = Field(..., pattern=r"^[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]$")
    indirizzo_residenza: NonEmptyStr
    indirizzo_domicilio: NonEmptyStr
    recapito_telefonico: NonEmptyStr

    # check sulla validità del codice fiscale attraverso la libreria apposita
    @field_validator("codice_fiscale")
    @classmethod
    def valida_cin(cls, v: str) -> str:
        # La libreria verifica il checksum (sostanza)
        return verifica_codice_fiscale(v)

class PazienteCreate(PazienteBase):
    password: str = Field(..., min_length=1)

class PazienteResponse(PazienteBase):
    id_paziente: int
    model_config = ConfigDict(from_attributes=True)

# Schema per l'aggiornamento parziale (PATCH/PUT) - Tutti i campi sono opzionali
class PazienteUpdate(BaseModel):
    email: Optional[EmailStr] = None
    nome: Optional[NonEmptyStr] = None
    cognome: Optional[NonEmptyStr] = None
    sesso: Optional[Sesso] = None
    codice_fiscale: Optional[str] = Field(None, pattern=r"^[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]$")
    indirizzo_residenza: Optional[NonEmptyStr] = None
    indirizzo_domicilio: Optional[NonEmptyStr] = None
    recapito_telefonico: Optional[NonEmptyStr] = None
    password: Optional[str] = Field(None, min_length=1)

    @field_validator("codice_fiscale")
    @classmethod
    def valida_cin(cls, v: Optional[str]) -> Optional[str]:
        return verifica_codice_fiscale(v) if v is not None else v
#endregion

#region MEDICO
class MedicoBase(AccountBase):
    nome: NonEmptyStr
    cognome: NonEmptyStr
    matricola: MatricolaStr
    specializzazione: NonEmptyStr
    reparto: NonEmptyStr

class MedicoCreate(MedicoBase):
    password: str = Field(..., min_length=1)

class MedicoResponse(MedicoBase):
    id_medico: int
    model_config = ConfigDict(from_attributes=True)

class MedicoUpdate(BaseModel):
    email: Optional[EmailStr] = None
    nome: Optional[NonEmptyStr] = None
    cognome: Optional[NonEmptyStr] = None
    matricola: Optional[MatricolaStr] = None
    specializzazione: Optional[NonEmptyStr] = None
    reparto: Optional[NonEmptyStr] = None
    password: Optional[str] = Field(None, min_length=1)
#endregion

#region AMMINISTRATORE
class AmministratoreBase(AccountBase):
    nome: NonEmptyStr
    cognome: NonEmptyStr
    mansione: MansioneAmministratore

class AmministratoreCreate(AmministratoreBase):
    password: str = Field(..., min_length=1)

class AmministratoreResponse(AmministratoreBase):
    id_amministratore: int
    model_config = ConfigDict(from_attributes=True)
#endregion

#region CATALOGO PRESTAZIONI
class CatalogoPrestazioniBase(BaseModel):
    nome_visita: NonEmptyStr
    costo_base: float = Field(..., gt=0)
    specializzazione: NonEmptyStr

class CatalogoPrestazioniCreate(CatalogoPrestazioniBase):
    pass

class CatalogoPrestazioniResponse(CatalogoPrestazioniBase):
    id_prestazione: int
    model_config = ConfigDict(from_attributes=True)

class CatalogoPrestazioniUpdate(BaseModel):
    nome_visita: Optional[NonEmptyStr] = None
    costo_base: Optional[float] = Field(None, gt=0)
    specializzazione: Optional[NonEmptyStr] = None
#endregion

#region PRENOTAZIONE
class PrenotazioneBase(BaseModel):
    id_paziente: int = Field(..., gt=0)
    id_medico: int = Field(..., gt=0)
    id_prestazione: int = Field(..., gt=0)
    data_prenotazione: date
    data_appuntamento: date
    stato_visita: StatoVisita
    stato_pagamento: StatoPagamento

class PrenotazioneCreate(PrenotazioneBase):
    luogo: Optional[NonEmptyStr] = None

    @field_validator("data_appuntamento")
    @classmethod
    def valida_data_futura(cls, data_inserita: date) -> date:
        if data_inserita <= date.today():
            raise ValueError("La prenotazione richiede almeno un giorno di preavviso.")
        if data_inserita.weekday() >= 5:
            raise ValueError("Il poliambulatorio è chiuso il sabato e la domenica.")
        return data_inserita

class PrenotazioneResponse(PrenotazioneBase):
    id_prenotazione: int
    luogo: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)
    costo_applicato: float = Field(..., ge=0)

class PrenotazioneUpdate(BaseModel):
    data_appuntamento: Optional[date] = None
    luogo: Optional[NonEmptyStr] = None
    stato_visita: Optional[StatoVisita] = None
    costo_applicato: Optional[float] = Field(None, ge=0)
    stato_pagamento: Optional[StatoPagamento] = None
#endregion

#region REFERTO
class RefertoBase(BaseModel):
    id_prenotazione: int = Field(..., gt=0)
    data_emissione: date
    descrizione_sintomi: Optional[NonEmptyStr] = None
    diagnosi: NonEmptyStr

class RefertoCreate(RefertoBase):
    pass

class RefertoResponse(RefertoBase):
    id_referto: int
    model_config = ConfigDict(from_attributes=True)

class RefertoUpdate(BaseModel):
    data_emissione: Optional[date] = None
    descrizione_sintomi: Optional[NonEmptyStr] = None
    diagnosi: Optional[NonEmptyStr] = None
#endregion