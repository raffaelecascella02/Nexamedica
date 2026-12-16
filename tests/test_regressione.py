"""
Test di regressione Nexamedica: riproduce i bug trovati nell'audit e verifica che siano corretti.
Uso (dalla cartella principale del repository):  python tests/test_regressione.py backend
Lavora su una COPIA temporanea della cartella backend: il tuo nexamedica.db non viene toccato.
"""
import sys, os, shutil, tempfile
copia = os.path.join(tempfile.mkdtemp(), "backend")
shutil.copytree(sys.argv[1] if len(sys.argv) > 1 else "backend", copia,
                ignore=shutil.ignore_patterns("*.db", "__pycache__", "venv", ".venv", ".env"))
os.chdir(copia); sys.path.insert(0, copia)
from datetime import date, timedelta
from fastapi.testclient import TestClient
import main, models, security
from database import SessionLocal
c = TestClient(main.app, raise_server_exceptions=False)
db = SessionLocal()
db.add(models.Amministratore(email="admin@x.it", hashed_password=security.get_password_hash("a"), ruolo=models.RuoloUtente.admin, nome="A", cognome="B", mansione=models.MansioneAmministratore.segreteria)); db.commit()
ok = fail = 0
def check(nome, ottenuto, atteso):
    global ok, fail
    esito = ottenuto == atteso
    ok += esito; fail += (not esito)
    print(("PASS" if esito else "FAIL"), f"{nome}: ottenuto {ottenuto}, atteso {atteso}")
def tok(e,p): return {"Authorization": "Bearer "+c.post("/login", data={"username":e,"password":p}).json()["access_token"]}
A = tok("admin@x.it","a")
def paz(email, cf, nome, data_nascita, sesso="M"):
    return c.post("/pazienti/", json=dict(email=email, ruolo="paziente", nome=nome, cognome="T", sesso=sesso, data_nascita=data_nascita, codice_fiscale=cf, indirizzo_residenza="x", indirizzo_domicilio="x", recapito_telefonico="1", password="p"))
def wd(start, n=1):
    d=start
    for _ in range(n):
        d+=timedelta(days=1)
        while d.weekday()>=5: d+=timedelta(days=1)
    return d
mid = c.post("/medici/", headers=A, json=dict(email="med@x.it", ruolo="medico", nome="M", cognome="R", matricola="med001", specializzazione="Cardiologia", reparto="Cardiologia", password="m")).json()["id_medico"]
c.post("/medici/", headers=A, json=dict(email="med2@x.it", ruolo="medico", nome="N", cognome="S", matricola="MED002", specializzazione="Dermatologia", reparto="Derm", password="m"))
M, M2 = tok("med@x.it","m"), tok("med2@x.it","m")
pr = c.post("/prestazioni/", headers=A, json=dict(nome_visita="ECG", costo_base=80, specializzazione="Cardiologia")).json()["id_prestazione"]
oggi = date.today(); d1, d2, d3 = wd(oggi,1), wd(oggi,2), wd(oggi,3)
def prenota(H, pid, giorno, **extra):
    body = dict(id_paziente=pid,id_medico=mid,id_prestazione=pr,data_appuntamento=str(giorno),stato_visita="In attesa",stato_pagamento="Da saldare"); body.update(extra)
    return c.post("/prenotazioni/", headers=H, json=body)

print("--- Riuso ID e dati orfani ---")
p1 = paz("Mario@X.it ","RSSMRA80A01H501U","Mario","1980-01-01").json()["id_paziente"]; P1 = tok("mario@x.it","p")
check("email salvata normalizzata (login in minuscolo)", "Authorization" in P1, True)
b1 = prenota(P1, p1, d1).json()
check("DELETE paziente con prenotazioni", c.delete(f"/pazienti/{p1}", headers=A).status_code, 409)
p2 = paz("anna@x.it","VRDNNA90A41F205M","Anna","1990-01-01","F").json()["id_paziente"]; P2 = tok("anna@x.it","p")
check("nuovo paziente NON riceve l'ID di un account eliminato", p2 != p1, True)
check("Anna non vede prenotazioni altrui", c.get("/prenotazioni/", headers=P2).json(), [])
tmp = paz("temp@x.it","BNCLGU85C15F205A","Temp","1985-03-15").json()["id_paziente"]
check("DELETE paziente senza prenotazioni", c.delete(f"/pazienti/{tmp}", headers=A).status_code, 200)
nuovo = paz("nuovo@x.it","BNCLGU85C15F205A","Nuovo","1985-03-15").json()["id_paziente"]
check("ID dell'ultimo account eliminato non riusato", nuovo != tmp, True)

print("--- Anagrafica: coerenza tra codice fiscale, data di nascita e sesso ---")
check("data di nascita diversa da quella nel CF", paz("x1@x.it","GLLGNN70A01F205G","Gianni","1971-01-01").status_code, 422)
check("sesso diverso da quello nel CF", paz("x2@x.it","GLLGNN70A01F205G","Gianni","1970-01-01","F").status_code, 422)
check("data di nascita nel futuro", paz("x3@x.it","GLLGNN70A01F205G","Gianni", str(date.today() + timedelta(days=1))).status_code, 422)
r = paz("sam@x.it","BNCSMA95H20H501Q","Sam","1995-06-20","Altro")
check("sesso 'Altro' con data coerente", r.status_code, 201)
check("data di nascita restituita dall'API", r.json().get("data_nascita"), "1995-06-20")
check("codice fiscale omocodico accettato", paz("omo@x.it","RSSMRA80A01H50MM","Omo","1980-01-01").status_code, 201)
check("PATCH data di nascita incoerente", c.patch(f"/pazienti/{p2}", headers=P2, json=dict(data_nascita="1991-01-01")).status_code, 422)
check("PATCH sesso incoerente", c.patch(f"/pazienti/{p2}", headers=P2, json=dict(sesso="M")).status_code, 422)

print("--- Catalogo ---")
pr2 = c.post("/prestazioni/", headers=A, json=dict(nome_visita="Visita X", costo_base=50, specializzazione="Cardiologia")).json()["id_prestazione"]
check("DELETE prestazione inutilizzata", c.delete(f"/prestazioni/{pr2}", headers=A).status_code, 200)
check("GET dopo DELETE", c.get(f"/prestazioni/{pr2}").status_code, 404)
check("DELETE prestazione usata da prenotazioni", c.delete(f"/prestazioni/{pr}", headers=A).status_code, 409)
pr3 = c.post("/prestazioni/", headers=A, json=dict(nome_visita="Visita Y", costo_base=40, specializzazione="Cardiologia")).json()["id_prestazione"]
check("POST prestazione con nome già a catalogo", c.post("/prestazioni/", headers=A, json=dict(nome_visita="visita y", costo_base=40, specializzazione="Cardiologia")).status_code, 409)
nome_pr = c.get(f"/prestazioni/{pr}").json()["nome_visita"]
check("PATCH prestazione rinominata come un'altra", c.patch(f"/prestazioni/{pr3}", headers=A, json=dict(nome_visita=nome_pr)).status_code, 409)

print("--- Unicità ---")
check("email duplicata paziente (maiuscole diverse)", paz("ANNA@x.it","GLLGNN70A01F205G","Gianni","1970-01-01").status_code,409)
check("email duplicata medico", c.post("/medici/", headers=A, json=dict(email="anna@x.it", ruolo="medico", nome="M", cognome="R", matricola="MED009", specializzazione="C", reparto="C", password="m")).status_code,409)
check("matricola duplicata (minuscola)", c.post("/medici/", headers=A, json=dict(email="z@x.it", ruolo="medico", nome="M", cognome="R", matricola="MED001", specializzazione="C", reparto="C", password="m")).status_code,409)
check("PATCH email paziente verso email altrui", c.patch(f"/pazienti/{p2}", headers=P2, json=dict(email="mario@x.it")).status_code,409)
check("PATCH CF con checksum errato", c.patch(f"/pazienti/{p2}", headers=P2, json=dict(codice_fiscale="RSSMRA80A01H501A")).status_code, 422)
check("PATCH CF già usato", c.patch(f"/pazienti/{p2}", headers=P2, json=dict(codice_fiscale="RSSMRA80A01H501U")).status_code,409)
check("PATCH propria email (stessa) consentita", c.patch(f"/pazienti/{p2}", headers=P2, json=dict(email="anna@x.it")).status_code, 200)

print("--- Prenotazioni ---")
r = prenota(P2, p2, d2, data_prenotazione="1990-01-01")
check("POST valida da paziente (flusso frontend)", r.status_code, 201)
b2 = r.json()
check("data_prenotazione impostata dal server", b2["data_prenotazione"], str(oggi))
check("stessa prenotazione due volte", prenota(P2, p2, d2).status_code, 409)
check("data oltre 1 anno", prenota(P2, p2, oggi+timedelta(days=500)).status_code, 422)
check("sabato", prenota(P2, p2, oggi+timedelta(days=(5-oggi.weekday())%7 or 7)).status_code, 422)
check("admin crea prenotazione già Completata", prenota(A, p2, d3, stato_visita="Completata").status_code, 400)
check("medico: PATCH pagamento", c.patch(f"/prenotazioni/{b2['id_prenotazione']}", headers=M, json=dict(stato_pagamento="Saldato")).status_code, 403)
check("medico: PATCH data 4000-12-05", c.patch(f"/prenotazioni/{b2['id_prenotazione']}", headers=M, json=dict(data_appuntamento="4000-12-05")).status_code, 422)
check("medico: In attesa -> Completata", c.patch(f"/prenotazioni/{b2['id_prenotazione']}", headers=M, json=dict(stato_visita="Completata")).status_code, 400)
check("medico: Conferma (frontend)", c.patch(f"/prenotazioni/{b2['id_prenotazione']}", headers=M, json=dict(stato_visita="Programmata")).status_code, 200)
check("paziente ritira visita già confermata", c.delete(f"/prenotazioni/{b2['id_prenotazione']}", headers=P2).status_code, 400)
check("admin: Segna saldato (frontend)", c.patch(f"/prenotazioni/{b2['id_prenotazione']}", headers=A, json=dict(stato_pagamento="Saldato")).status_code, 200)
check("medico: Annulla (frontend)", c.patch(f"/prenotazioni/{b1['id_prenotazione']}", headers=M, json=dict(stato_visita="Cancellata")).status_code, 200)
check("cancellata -> riprogrammata", c.patch(f"/prenotazioni/{b1['id_prenotazione']}", headers=A, json=dict(stato_visita="Programmata")).status_code, 400)
check("saldare visita cancellata", c.patch(f"/prenotazioni/{b1['id_prenotazione']}", headers=A, json=dict(stato_pagamento="Saldato")).status_code, 400)
b3 = prenota(P2, p2, d3).json()
check("paziente ritira richiesta In attesa", c.delete(f"/prenotazioni/{b3['id_prenotazione']}", headers=P2).status_code, 200)

print("--- Pagamenti e rimborsi ---")
d4 = wd(oggi, 4)
br = prenota(P2, p2, d4).json()
check("admin salda una richiesta ancora in attesa", c.patch(f"/prenotazioni/{br['id_prenotazione']}", headers=A, json=dict(stato_pagamento="Saldato")).status_code, 200)
check("paziente ritira una richiesta già pagata", c.delete(f"/prenotazioni/{br['id_prenotazione']}", headers=P2).status_code, 409)
c.patch(f"/prenotazioni/{br['id_prenotazione']}", headers=M, json=dict(stato_visita="Programmata"))
r = c.patch(f"/prenotazioni/{br['id_prenotazione']}", headers=M, json=dict(stato_visita="Cancellata"))
check("medico cancella una visita già saldata", r.status_code, 200)
check("il pagamento passa a 'Da rimborsare'", r.json().get("stato_pagamento"), "Da rimborsare")
check("'Da rimborsare' -> 'Saldato'", c.patch(f"/prenotazioni/{br['id_prenotazione']}", headers=A, json=dict(stato_pagamento="Saldato")).status_code, 400)
check("admin registra il rimborso", c.patch(f"/prenotazioni/{br['id_prenotazione']}", headers=A, json=dict(stato_pagamento="Rimborsato")).status_code, 200)
check("admin elimina una prenotazione rimborsata", c.delete(f"/prenotazioni/{br['id_prenotazione']}", headers=A).status_code, 409)
bx = prenota(P2, p2, wd(oggi, 5)).json()
check("'Da rimborsare' impostato a mano", c.patch(f"/prenotazioni/{bx['id_prenotazione']}", headers=A, json=dict(stato_pagamento="Da rimborsare")).status_code, 400)

print("--- Referti ---")
check("referto per visita futura", c.post("/referti/", headers=M, json=dict(id_prenotazione=b2["id_prenotazione"], diagnosi="x")).status_code, 400)
# visita passata inserita come farebbe il seed
pv = models.Prenotazione(id_paziente=p2,id_medico=mid,id_prestazione=pr,data_prenotazione=oggi-timedelta(days=9),data_appuntamento=oggi-timedelta(days=2),luogo="R",stato_visita=models.StatoVisita.programmata,costo_applicato=80,stato_pagamento=models.StatoPagamento.da_saldare)
db.add(pv); db.commit(); db.refresh(pv)
r = c.post("/referti/", headers=M, json=dict(id_prenotazione=pv.id_prenotazione, data_emissione="2030-01-01", diagnosi="<img src=x onerror=alert(1)>"))
check("referto su visita avvenuta (frontend)", r.status_code, 201)
ref = r.json()
check("data_emissione impostata dal server", ref["data_emissione"], str(oggi))
check("medico 2 legge referto altrui", c.get(f"/referti/{ref['id_referto']}", headers=M2).status_code, 403)
check("medico 2 legge referto, prenotazione e anagrafica altrui", (c.get(f"/referti/prenotazione/{pv.id_prenotazione}", headers=M2).status_code, c.get(f"/prenotazioni/{pv.id_prenotazione}", headers=M2).status_code, c.get(f"/pazienti/{pv.id_paziente}", headers=M2).status_code, len(c.get("/pazienti/", headers=M2).json()), c.get(f"/prenotazioni/paziente/{pv.id_paziente}", headers=M2).json()), (403, 403, 403, 0, []))
check("medico 2 modifica referto altrui", c.patch(f"/referti/{ref['id_referto']}", headers=M2, json=dict(diagnosi="x")).status_code, 403)
check("medico 2 referti per data", c.get(f"/referti/data/{oggi}", headers=M2).json(), [])
check("admin non legge i referti (elenco e dettaglio)", (c.get("/referti/", headers=A).status_code, c.get(f"/referti/{ref['id_referto']}", headers=A).status_code), (403, 403))
check("admin non legge né elimina i referti (per prenotazione, DELETE)", (c.get(f"/referti/prenotazione/{pv.id_prenotazione}", headers=A).status_code, c.delete(f"/referti/{ref['id_referto']}", headers=A).status_code), (403, 405))
check("medico titolare modifica il proprio referto e vede il suo paziente", (c.patch(f"/referti/{ref['id_referto']}", headers=M, json=dict(diagnosi="ok")).status_code, c.get(f"/pazienti/{pv.id_paziente}", headers=M).status_code, any(x["id_paziente"] == pv.id_paziente for x in c.get("/pazienti/", headers=M).json())), (200, 200, True))
check("admin elimina prenotazione refertata", c.delete(f"/prenotazioni/{pv.id_prenotazione}", headers=A).status_code, 409)
check("paziente vede il proprio referto", len(c.get("/referti/", headers=P2).json()), 1)

print("--- Privacy ---")
check("GET /medici/ senza login", c.get("/medici/").status_code, 401)
check("GET /medici/ da paziente loggato", c.get("/medici/", headers=P2).status_code, 200)
print("--- Configurazione ---")
import config
check("SECRET_KEY presente e non quella di sviluppo storica", bool(config.SECRET_KEY) and "nexamedica-dev" not in config.SECRET_KEY, True)
pre = lambda origine: c.options("/prestazioni/", headers={"Origin": origine, "Access-Control-Request-Method": "GET"}).headers.get("access-control-allow-origin")
check("CORS: origine del frontend autorizzata", pre("http://127.0.0.1:5500"), "http://127.0.0.1:5500")
check("CORS: origine sconosciuta respinta", pre("http://sito-esterno.example"), None)
print(f"\nRISULTATO: {ok} superati, {fail} falliti")
