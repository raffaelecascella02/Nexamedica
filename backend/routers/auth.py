"""Rotte: autenticazione."""
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

import crud
import schemas
import security
from dipendenze import DbSession, UtenteAutenticato
from documentazione import errori

router = APIRouter(tags=["Autenticazione"])

# Rotta di login OAuth2: verifica email/password e restituisce il token JWT
@router.post("/login", response_model=schemas.Token, summary="Login e rilascio del token JWT", description="Il campo `username` contiene l'email dell'utente. Restituisce un token JWT da inviare come `Authorization: Bearer <token>`.", responses=errori(401))
def login(form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession):
    # OAuth2PasswordRequestForm usa il campo 'username': nel nostro caso contiene l'email
    db_account = crud.get_account_by_email(db, form_data.username)

    if not db_account or not security.verify_password(form_data.password, cast(str, db_account.hashed_password)):
        raise HTTPException(
            status_code=401,
            detail="Email o password non corretti.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    access_token = security.create_access_token(
        data={"sub": str(db_account.id_account), "ruolo": db_account.ruolo.value}
    )
    return {"access_token": access_token, "token_type": "bearer"}

# Rotta protetta per verificare il token e leggere i dati dell'utente autenticato
@router.get("/me", response_model=schemas.AccountResponse, summary="Profilo dell'utente autenticato", responses=errori(401))
def read_me(current_user: UtenteAutenticato):
    return current_user
