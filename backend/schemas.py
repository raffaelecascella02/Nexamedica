from pydantic import BaseModel, EmailStr, ConfigDict, Field, StringConstraints, field_validator, model_validator
from typing import Annotated, Optional
from datetime import date
import codicefiscale
from models import RuoloUtente, Sesso, MansioneAmministratore, StatoPagamento, StatoVisita # Importiamo gli Enum di SQLAlchemy da models.py

# definizione tipi custom
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] # rimuove spazi inizio/fine; invalida stringhe vuote
MatricolaStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=10)] # fa lo stesso tipo di controllo su stringa "matricola"

#region CODICE FISCALE E ANAGRAFICA
# Formato del codice fiscale, omocodia compresa: in caso di codici identici l'Agenzia delle Entrate
# sostituisce cifre con lettere (0=L, 1=M, 2=N, 3=P, 4=Q, 5=R, 6=S, 7=T, 8=U, 9=V) nelle posizioni numeriche.
CIFRA_O_OMOCODIA = "[0-9LMNPQRSTUV]"
CF_PATTERN = rf"^[A-Z]{{6}}{CIFRA_O_OMOCODIA}{{2}}[ABCDEHLMPRST]{CIFRA_O_OMOCODIA}{{2}}[A-Z]{CIFRA_O_OMOCODIA}{{3}}[A-Z]$"
DECODIFICA_OMOCODIA = str.maketrans("LMNPQRSTUV", "0123456789")
LETTERE_MESE = "ABCDEHLMPRST"   # A = gennaio ... T = dicembre

# Verifica del codice fiscale (riusata in creazione e aggiornamento): il formato è garantito dal pattern,
# il carattere di controllo (16ª posizione) va ricalcolato dai primi 15 caratteri e confrontato.
# Nota: isvalid() della libreria controlla solo il formato e non ammette l'omocodia, quindi non si usa.
def verifica_codice_fiscale(v: str) -> str:
    if codicefiscale.control_code(v[:15]) != v[15]:
        raise ValueError("Il codice fiscale non è valido: carattere di controllo errato")
    return v

# Ricava dal codice fiscale giorno, mese, ultime due cifre dell'anno e sesso (per le donne il giorno è aumentato di 40)
def dati_nascita_da_codice_fiscale(cf: str) -> tuple[int, int, int, str]:
    anno = int(cf[6:8].translate(DECODIFICA_OMOCODIA))
    mese = LETTERE_MESE.index(cf[8]) + 1
    giorno = int(cf[9:11].translate(DECODIFICA_OMOCODIA))
    sesso = "F" if giorno > 40 else "M"
    return (giorno - 40 if giorno > 40 else giorno), mese, anno, sesso

# Coerenza tra codice fiscale, data di nascita e sesso dichiarati.
# Il codice riporta solo due cifre dell'anno, quindi il confronto sull'anno è modulo 100.
# Con sesso "Altro" il controllo sul sesso non si applica: il codice fiscale prevede solo M/F.
def verifica_coerenza_anagrafica(cf: str, data_nascita: date, sesso: Sesso) -> None:
    giorno, mese, anno, sesso_cf = dati_nascita_da_codice_fiscale(cf)
    if (data_nascita.day, data_nascita.month, data_nascita.year % 100) != (giorno, mese, anno):
        raise ValueError(
            f"La data di nascita non corrisponde al codice fiscale, che indica il {giorno:02d}/{mese:02d} "
            f"di un anno che termina in {anno:02d}."
        )
    if sesso != Sesso.altro and sesso.value != sesso_cf:
        raise ValueError(f"Il sesso indicato non corrisponde al codice fiscale, che indica '{sesso_cf}'.")

# Data di nascita plausibile: non futura e non oltre 130 anni fa
def verifica_data_nascita(v: date) -> date:
    oggi = date.today()
    if v > oggi:
        raise ValueError("La data di nascita non può essere nel futuro.")
    if v.year < oggi.year - 130:
        raise ValueError("La data di nascita non è plausibile.")
    return v
#endregion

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
    data_nascita: date
    codice_fiscale: str = Field(..., pattern=CF_PATTERN)
    indirizzo_residenza: NonEmptyStr
    indirizzo_domicilio: NonEmptyStr
    recapito_telefonico: NonEmptyStr

    @field_validator("codice_fiscale")
    @classmethod
    def valida_cin(cls, v: str) -> str:
        return verifica_codice_fiscale(v)

    @field_validator("data_nascita")
    @classmethod
    def valida_data_nascita(cls, v: date) -> date:
        return verifica_data_nascita(v)

class PazienteCreate(PazienteBase):
    password: str = Field(..., min_length=1)

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "email": "sam.bianchi@email.it", "ruolo": "paziente", "nome": "Sam", "cognome": "Bianchi",
        "sesso": "Altro", "data_nascita": "1995-06-20", "codice_fiscale": "BNCSMA95H20H501Q",
        "indirizzo_residenza": "Via Roma 1, Roma", "indirizzo_domicilio": "Via Roma 1, Roma",
        "recapito_telefonico": "3330000000", "password": "paziente123"
    }]})

    # Validazione tra più campi: si esegue dopo quella dei singoli campi, a dati già controllati
    @model_validator(mode="after")
    def valida_coerenza_anagrafica(self):
        verifica_coerenza_anagrafica(self.codice_fiscale, self.data_nascita, self.sesso)
        return self

class PazienteResponse(PazienteBase):
    id_paziente: int
    model_config = ConfigDict(from_attributes=True)

# Schema per l'aggiornamento parziale (PATCH/PUT) - Tutti i campi sono opzionali
class PazienteUpdate(BaseModel):
    email: Optional[EmailStr] = None
    nome: Optional[NonEmptyStr] = None
    cognome: Optional[NonEmptyStr] = None
    sesso: Optional[Sesso] = None
    data_nascita: Optional[date] = None
    codice_fiscale: Optional[str] = Field(None, pattern=CF_PATTERN)
    indirizzo_residenza: Optional[NonEmptyStr] = None
    indirizzo_domicilio: Optional[NonEmptyStr] = None
    recapito_telefonico: Optional[NonEmptyStr] = None
    password: Optional[str] = Field(None, min_length=1)

    @field_validator("codice_fiscale")
    @classmethod
    def valida_cin(cls, v: Optional[str]) -> Optional[str]:
        return verifica_codice_fiscale(v) if v is not None else v

    @field_validator("data_nascita")
    @classmethod
    def valida_data_nascita(cls, v: Optional[date]) -> Optional[date]:
        return verifica_data_nascita(v) if v is not None else v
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

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "email": "conti@nexamedica.it", "ruolo": "medico", "nome": "Laura", "cognome": "Conti",
        "matricola": "MED004", "specializzazione": "Cardiologia", "reparto": "Cardiologia", "password": "medico123"
    }]})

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
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "nome_visita": "Ecocardiogramma", "costo_base": 110.0, "specializzazione": "Cardiologia"
    }]})

class CatalogoPrestazioniResponse(CatalogoPrestazioniBase):
    id_prestazione: int
    model_config = ConfigDict(from_attributes=True)

class CatalogoPrestazioniUpdate(BaseModel):
    nome_visita: Optional[NonEmptyStr] = None
    costo_base: Optional[float] = Field(None, gt=0)
    specializzazione: Optional[NonEmptyStr] = None
#endregion

#region PRENOTAZIONE
# Stessa data di oggi tra un anno; il 29 febbraio diventa 28 febbraio se l'anno successivo non è bisestile
def data_limite_un_anno(oggi: date) -> date:
    try:
        return oggi.replace(year=oggi.year + 1)
    except ValueError:
        return oggi.replace(year=oggi.year + 1, day=28)

# Regole sulla data dell'appuntamento, condivise da creazione (POST) e modifica (PATCH)
def valida_data_appuntamento(data_inserita: date) -> date:
    oggi = date.today()
    if data_inserita <= oggi:
        raise ValueError("La prenotazione richiede almeno un giorno di preavviso.")
    if data_inserita.weekday() >= 5:
        raise ValueError("Il poliambulatorio è chiuso il sabato e la domenica.")
    limite = data_limite_un_anno(oggi)
    if data_inserita > limite:
        raise ValueError(f"Non è possibile prenotare oltre un anno da oggi (ultima data utile: {limite.strftime('%d/%m/%Y')}).")
    return data_inserita

class PrenotazioneBase(BaseModel):
    id_paziente: int = Field(..., gt=0)
    id_medico: int = Field(..., gt=0)
    id_prestazione: int = Field(..., gt=0)
    data_appuntamento: date
    stato_visita: StatoVisita
    stato_pagamento: StatoPagamento

class PrenotazioneCreate(PrenotazioneBase):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "id_paziente": 2, "id_medico": 5, "id_prestazione": 1, "data_appuntamento": "2027-01-12",
        "stato_visita": "In attesa", "stato_pagamento": "Da saldare"
    }]})

    luogo: Optional[NonEmptyStr] = None
    # Facoltativa: il server la sovrascrive sempre con la data odierna
    data_prenotazione: Optional[date] = None

    @field_validator("data_appuntamento")
    @classmethod
    def valida_data_futura(cls, data_inserita: date) -> date:
        return valida_data_appuntamento(data_inserita)

class PrenotazioneResponse(PrenotazioneBase):
    id_prenotazione: int
    data_prenotazione: date
    luogo: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)
    costo_applicato: float = Field(..., ge=0)

class PrenotazioneUpdate(BaseModel):
    data_appuntamento: Optional[date] = None
    luogo: Optional[NonEmptyStr] = None
    stato_visita: Optional[StatoVisita] = None
    costo_applicato: Optional[float] = Field(None, ge=0)
    stato_pagamento: Optional[StatoPagamento] = None

    @field_validator("data_appuntamento")
    @classmethod
    def valida_nuova_data(cls, data_inserita: Optional[date]) -> Optional[date]:
        return valida_data_appuntamento(data_inserita) if data_inserita is not None else data_inserita
#endregion

#region REFERTO
class RefertoBase(BaseModel):
    id_prenotazione: int = Field(..., gt=0)
    descrizione_sintomi: Optional[NonEmptyStr] = None
    diagnosi: NonEmptyStr

class RefertoCreate(RefertoBase):
    # Facoltativa: il server la imposta alla data di emissione effettiva
    data_emissione: Optional[date] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "id_prenotazione": 10, "descrizione_sintomi": "Palpitazioni sporadiche sotto sforzo.",
        "diagnosi": "Ritmo sinusale regolare. Controllo tra 6 mesi."
    }]})

class RefertoResponse(RefertoBase):
    id_referto: int
    data_emissione: date
    model_config = ConfigDict(from_attributes=True)

class RefertoUpdate(BaseModel):
    data_emissione: Optional[date] = None
    descrizione_sintomi: Optional[NonEmptyStr] = None
    diagnosi: Optional[NonEmptyStr] = None
#endregion