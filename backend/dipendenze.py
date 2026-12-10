"""
Dipendenze condivise dalle rotte, espresse come tipi annotati (Annotated).

Una firma come `current_user: SoloAdmin` equivale a
`current_user: models.Account = Depends(security.require_roles(models.RuoloUtente.admin))`:
FastAPI risolve la dipendenza allo stesso modo, ma la regola di accesso si legge a colpo d'occhio
e resta definita in un unico punto.
"""
from typing import Annotated, cast

from fastapi import Depends
from sqlalchemy.orm import Session

import models
import security
from database import get_db

R = models.RuoloUtente

# Sessione del database, aperta per la durata della richiesta e chiusa al termine
DbSession = Annotated[Session, Depends(get_db)]

# Qualsiasi utente con un token JWT valido
UtenteAutenticato = Annotated[models.Account, Depends(security.get_current_user)]

# Utenti autenticati con uno dei ruoli indicati (altrimenti 403)
SoloAdmin = Annotated[models.Account, Depends(security.require_roles(R.admin))]
SoloMedico = Annotated[models.Account, Depends(security.require_roles(R.medico))]
AdminOMedico = Annotated[models.Account, Depends(security.require_roles(R.admin, R.medico))]
AdminOPaziente = Annotated[models.Account, Depends(security.require_roles(R.admin, R.paziente))]
MedicoOPaziente = Annotated[models.Account, Depends(security.require_roles(R.medico, R.paziente))]
QualsiasiRuolo = Annotated[models.Account, Depends(security.require_roles(R.admin, R.medico, R.paziente))]


def ha_ruolo(utente: models.Account, ruolo: models.RuoloUtente) -> bool:
    """Indica se l'utente autenticato ha il ruolo indicato."""
    return cast(models.RuoloUtente, utente.ruolo) == ruolo
