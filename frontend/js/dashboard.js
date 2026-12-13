const API_BASE_URL = "http://127.0.0.1:8000";
const token = localStorage.getItem("access_token");

// Se non c'è il token, torna al login
if (!token) {
    window.location.href = "index.html";
}

let currentUser = null;
let prestazioniCache = [];
let mediciCache = [];
let pazientePrenotazioniCache = [];
let medicoPrenotazioniCache = [];
let adminPrenotazioniCache = [];
let mappaPazientiCache = {};
let mappaMediciCache = {};
let mappaPrestazioniCache = {};
let medicoRefertiCache = [];

// Neutralizza i caratteri HTML nei testi inseriti dagli utenti prima di inserirli con innerHTML (prevenzione XSS)
function esc(valore) {
    return String(valore ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}

// Converte una data ISO (AAAA-MM-GG) nel formato italiano GG/MM/AAAA.
// Non usa new Date(): "2026-12-10" verrebbe interpretata come mezzanotte UTC
// e in alcuni fusi orari mostrerebbe il giorno precedente.
function formattaData(iso) {
    if (!iso) return "—";
    const [anno, mese, giorno] = iso.split("-");
    return `${giorno}/${mese}/${anno}`;
}

const NOMI_MESI = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno",
                   "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"];

// Popola un menu dei mesi con i soli mesi presenti nelle date indicate (ISO), in ordine cronologico,
// mantenendo la scelta corrente se è ancora disponibile
function aggiornaOpzioniMese(meseId, dateIso) {
    const select = document.getElementById(meseId);
    const selezionato = select.value;
    const mesi = [...new Set(dateIso.filter(Boolean).map(d => d.slice(0, 7)))].sort();

    select.innerHTML = `<option value="">Tutti i mesi</option>` + mesi.map(chiave => {
        const [anno, mese] = chiave.split("-");
        return `<option value="${chiave}">${NOMI_MESI[Number(mese) - 1]} ${anno}</option>`;
    }).join("");
    select.value = mesi.includes(selezionato) ? selezionato : "";
}

// Minuscolo e senza accenti, per una ricerca testuale tollerante ("nicolo" trova "Nicolò")
function normalizzaTesto(testo) {
    return String(testo ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

// Modi di confrontare il valore di una riga con la scelta fatta nel filtro
const CONFRONTI = {
    uguale: (valoreRiga, scelta) => valoreRiga === scelta,
    prefisso: (valoreRiga, scelta) => valoreRiga.startsWith(scelta),          // mese: "2026-12-10" inizia con "2026-12"
    testo: (valoreRiga, scelta) => normalizzaTesto(valoreRiga).includes(normalizzaTesto(scelta))
};

// Filtro generico: ogni filtro indica il controllo HTML (id), come ricavare il valore dalla riga e come confrontarlo.
// Si applicano solo i filtri con un valore scelto; una riga resta se li soddisfa tutti.
function applicaFiltri(lista, filtri) {
    const attivi = filtri
        .map(f => ({ ...f, scelta: document.getElementById(f.id).value.trim() }))
        .filter(f => f.scelta !== "");
    return lista.filter(riga => attivi.every(f => CONFRONTI[f.confronto](String(f.valore(riga) ?? ""), f.scelta)));
}

// Collega i filtri al rendering: i menu e le date ridisegnano al cambio, le ricerche mentre si scrive
function collegaFiltri(filtri, resetId, renderFn) {
    filtri.forEach(f => {
        const evento = f.confronto === "testo" ? "input" : "change";
        document.getElementById(f.id).addEventListener(evento, renderFn);
    });
    document.getElementById(resetId).addEventListener("click", () => {
        filtri.forEach(f => { document.getElementById(f.id).value = ""; });
        renderFn();
    });
}

const perDataAppuntamento = (a, b) => a.data_appuntamento.localeCompare(b.data_appuntamento) || a.id_prenotazione - b.id_prenotazione;
const nomePaziente = id => mappaPazientiCache[id] || `Paziente #${id}`;
const nomeMedico = id => mappaMediciCache[id] || `Medico #${id}`;
const nomePrestazione = id => mappaPrestazioniCache[id] || `Prestazione #${id}`;
// Una visita cancellata e mai pagata non ha importo dovuto; se era stata pagata resta visibile il rimborso.
// Tabella e filtro usano la stessa etichetta.
const statoPagamentoVisibile = p =>
    (p.stato_visita === "Cancellata" && p.stato_pagamento === "Da saldare") ? "Non dovuto" : p.stato_pagamento;

// Configurazione dei filtri di ogni tabella
const FILTRI = {
    prenotazioniPaziente: [
        { id: "filtroStatoPaziente", valore: p => p.stato_visita, confronto: "uguale" },
        { id: "filtroPagamentoPaziente", valore: statoPagamentoVisibile, confronto: "uguale" },
        { id: "filtroMesePaziente", valore: p => p.data_appuntamento, confronto: "prefisso" },
        { id: "filtroDataPaziente", valore: p => p.data_appuntamento, confronto: "uguale" }
    ],
    prenotazioniMedico: [
        { id: "filtroStatoMedico", valore: p => p.stato_visita, confronto: "uguale" },
        { id: "filtroMeseMedico", valore: p => p.data_appuntamento, confronto: "prefisso" },
        { id: "filtroDataMedico", valore: p => p.data_appuntamento, confronto: "uguale" },
        { id: "cercaPazienteMedico", valore: p => nomePaziente(p.id_paziente), confronto: "testo" }
    ],
    refertiMedico: [
        { id: "filtroMeseRefertiMedico", valore: r => r.data_emissione, confronto: "prefisso" },
        { id: "cercaPazienteRefertiMedico", valore: r => nomePaziente(r.prenotazione?.id_paziente), confronto: "testo" }
    ],
    prenotazioniAdmin: [
        { id: "filtroStatoAdmin", valore: p => p.stato_visita, confronto: "uguale" },
        { id: "filtroPagamentoAdmin", valore: statoPagamentoVisibile, confronto: "uguale" },
        { id: "filtroMeseAdmin", valore: p => p.data_appuntamento, confronto: "prefisso" },
        { id: "filtroDataAdmin", valore: p => p.data_appuntamento, confronto: "uguale" },
        { id: "filtroMedicoAdmin", valore: p => p.id_medico, confronto: "uguale" },
        { id: "cercaPazienteAdmin", valore: p => nomePaziente(p.id_paziente), confronto: "testo" }
    ]
};

// Affianca a ogni referto la prenotazione a cui si riferisce (data visita, prestazione, medico, paziente)
function arricchisciReferti(referti, prenotazioni) {
    const perId = Object.fromEntries(prenotazioni.map(p => [p.id_prenotazione, p]));
    return referti
        .map(r => ({ ...r, prenotazione: perId[r.id_prenotazione] }))
        .sort((a, b) => b.data_emissione.localeCompare(a.data_emissione) || b.id_referto - a.id_referto);   // dal più recente
}

function renderPagamentoCell(prenotazione) {
    const etichetta = statoPagamentoVisibile(prenotazione);
    return `<span class="badge ${getBadgeClass(etichetta)}">${etichetta}</span>`;
}

function renderCostoCell(prenotazione) {
    const importo = `€ ${Number(prenotazione.costo_applicato).toFixed(2)}`;
    if (statoPagamentoVisibile(prenotazione) === "Non dovuto") {
        return `<span class="text-muted text-decoration-line-through">${importo}</span>`;
    }
    return importo;
}

// Helper centralizzato per chiamate autenticate con JWT
async function apiFetch(endpoint, options = {}) {
    const headers = {
        "Authorization": `Bearer ${token}`,
        ...(options.headers || {})
    };
    if (options.body && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
    }

    const response = await fetch(`${API_BASE_URL}${endpoint}`, { ...options, headers });

    // Se il token è scaduto o non valido, forza il logout
    if (response.status === 401) {
        localStorage.removeItem("access_token");
        window.location.href = "index.html";
        return null;
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        const msg = Array.isArray(data.detail)
            ? data.detail[0].msg.replace(/^Value error, /, "")
            : (data.detail || `Errore ${response.status}`);
        throw new Error(msg);
    }
    return data;
}

// Mostra un messaggio all'utente. Se l'errore nasce in una finestra aperta (modulo), compare dentro la finestra,
// accanto ai campi da correggere; altrimenti in cima alla pagina, che viene portata in vista.
function showAlert(message, type = "danger") {
    const corpoModale = document.querySelector(".modal.show .modal-body");
    if (corpoModale && type === "danger") {
        let box = corpoModale.querySelector(".alert-modale");
        if (!box) {
            box = document.createElement("div");
            box.setAttribute("role", "alert");
            corpoModale.prepend(box);
        }
        box.textContent = message;
        box.className = "alert alert-danger alert-modale";
        return;
    }
    const box = document.getElementById("dashboardAlert");
    box.textContent = message;
    box.className = `alert alert-${type}`;
    box.scrollIntoView({ behavior: "smooth", block: "center" });
}

// All'apertura di una finestra si tolgono gli errori rimasti dal tentativo precedente
document.addEventListener("show.bs.modal", e => {
    e.target.querySelectorAll(".alert-modale").forEach(box => box.remove());
});

function getBadgeClass(stato) {
    switch (stato) {
        case "In attesa":
        case "Da saldare":
            return "bg-warning text-dark";
        case "Programmata":
            return "bg-info text-dark";
        case "Completata":
        case "Saldato":
            return "bg-success";
        case "Cancellata":
        case "Da rimborsare":
            return "bg-danger";
        case "Rimborsato":
            return "bg-light text-dark border";
        default:
            return "bg-secondary";
    }
}

// Filtra i medici in base alla specializzazione della prestazione selezionata
function aggiornaSelectMedici() {
    const idPrestazione = Number(document.getElementById("selectPrestazione").value);
    const prestazione = prestazioniCache.find(p => p.id_prestazione === idPrestazione);
    const selectMedico = document.getElementById("selectMedico");

    if (!prestazione) {
        selectMedico.innerHTML = `<option value="">Nessun medico disponibile</option>`;
        return;
    }

    const mediciAbilitati = mediciCache.filter(m => m.specializzazione === prestazione.specializzazione);

    if (!mediciAbilitati.length) {
        selectMedico.innerHTML = `<option value="">Nessuno specialista in ${esc(prestazione.specializzazione)}</option>`;
        return;
    }

    selectMedico.innerHTML = mediciAbilitati.map(m =>
        `<option value="${m.id_medico}">Dr. ${esc(m.nome)} ${esc(m.cognome)} — ${esc(m.specializzazione)}</option>`
    ).join("");
}

document.getElementById("selectPrestazione").addEventListener("change", aggiornaSelectMedici);

// Logout
document.getElementById("logoutBtn").addEventListener("click", () => {
    localStorage.removeItem("access_token");
    window.location.href = "index.html";
});

// Inizializzazione Dashboard
async function initDashboard() {
    try {
        currentUser = await apiFetch("/me");
        if (!currentUser) return;

        document.getElementById("userEmail").textContent = currentUser.email;
        document.getElementById("userRoleBadge").textContent = currentUser.ruolo;

        if (currentUser.ruolo === "paziente") {
            document.getElementById("pazienteSection").classList.remove("d-none");
            await loadPazienteData();
        } else if (currentUser.ruolo === "medico") {
            document.getElementById("medicoSection").classList.remove("d-none");
            await loadMedicoData();
        } else if (currentUser.ruolo === "admin") {
            document.getElementById("adminSection").classList.remove("d-none");
            await loadAdminData();
        }
    } catch (err) {
        showAlert(`Impossibile caricare il profilo: ${err.message}`);
    }
}

// ==================== VISTA PAZIENTE ====================

async function loadPazienteData() {
    try {
        const [prenotazioni, referti, prestazioni, medici] = await Promise.all([
            apiFetch("/prenotazioni/"),
            apiFetch("/referti/"),
            apiFetch("/prestazioni/"),
            apiFetch("/medici/")
        ]);

        mappaMediciCache = Object.fromEntries(medici.map(m => [m.id_medico, `Dr. ${m.nome} ${m.cognome}`]));
        mappaPrestazioniCache = Object.fromEntries(prestazioni.map(pr => [pr.id_prestazione, pr.nome_visita]));

        // 1. Tabella Prenotazioni
        pazientePrenotazioniCache = prenotazioni;
        renderPazientePrenotazioni();
        renderRiepilogoPaziente(prenotazioni);

        // 2. Tabella Referti (dal più recente)
        const refBody = document.getElementById("pazienteRefertiBody");
        const refertiCompleti = arricchisciReferti(referti, prenotazioni);
        if (!refertiCompleti.length) {
            refBody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">Nessun referto disponibile.</td></tr>`;
        } else {
            refBody.innerHTML = refertiCompleti.map(r => `
                <tr>
                    <td>${formattaData(r.prenotazione?.data_appuntamento)}</td>
                    <td>${esc(nomePrestazione(r.prenotazione?.id_prestazione))}</td>
                    <td>${esc(nomeMedico(r.prenotazione?.id_medico))}</td>
                    <td>${formattaData(r.data_emissione)}</td>
                    <td>${r.descrizione_sintomi ? esc(r.descrizione_sintomi) : "<em>Nessuno</em>"}</td>
                    <td>${esc(r.diagnosi)}</td>
                </tr>
            `).join("");
        }

        // 3. Catalogo Prestazioni + Select del form
        prestazioniCache = prestazioni;
        mediciCache = medici;

        const catBody = document.getElementById("catalogoBody");
        catBody.innerHTML = prestazioni.map(pr => `
            <tr>
                <td>${esc(pr.nome_visita)} <span class="badge bg-light text-dark border ms-1">${esc(pr.specializzazione)}</span></td>
                <td>€ ${Number(pr.costo_base).toFixed(2)}</td>
            </tr>
        `).join("");

        document.getElementById("selectPrestazione").innerHTML = prestazioni.map(pr =>
            `<option value="${pr.id_prestazione}">${esc(pr.nome_visita)} (€ ${Number(pr.costo_base).toFixed(2)})</option>`
        ).join("");

        aggiornaSelectMedici();

    } catch (err) {
        showAlert(`Errore nel caricamento dei dati: ${err.message}`);
    }
}

// Invio nuova prenotazione (Paziente)
document.getElementById("prenotazioneForm").addEventListener("submit", async (e) => {
    e.preventDefault();

    const payload = {
        id_paziente: currentUser.id_account || currentUser.id_paziente,
        id_medico: Number(document.getElementById("selectMedico").value),
        id_prestazione: Number(document.getElementById("selectPrestazione").value),
        data_appuntamento: document.getElementById("inputDataAppuntamento").value,
        stato_visita: "In attesa",
        stato_pagamento: "Da saldare"
    };

    try {
        await apiFetch("/prenotazioni/", {
            method: "POST",
            body: JSON.stringify(payload)
        });

        bootstrap.Modal.getInstance(document.getElementById("nuovaPrenotazioneModal")).hide();
        showAlert("Prenotazione creata con successo!", "success");
        await loadPazienteData();
    } catch (err) {
        showAlert(`Errore prenotazione: ${err.message}`);
    }
});

// Ritiro di una richiesta ancora "In attesa" (Paziente): dopo la conferma del medico la visita si può solo cancellare
async function ritiraPrenotazione(idPrenotazione) {
    if (!confirm(`Vuoi ritirare la richiesta #${idPrenotazione}? Verrà eliminata.`)) return;
    try {
        await apiFetch(`/prenotazioni/${idPrenotazione}`, { method: "DELETE" });
        showAlert(`Richiesta #${idPrenotazione} ritirata.`, "success");
        await loadPazienteData();
    } catch (err) {
        showAlert(`Errore nel ritiro della richiesta: ${err.message}`);
    }
}

// ==================== VISTA MEDICO ====================

async function loadMedicoData() {
    try {
        const [prenotazioni, referti, pazienti, prestazioni] = await Promise.all([
            apiFetch("/prenotazioni/"),
            apiFetch("/referti/"),
            apiFetch("/pazienti/"),
            apiFetch("/prestazioni/")
        ]);

        // Mappe ID -> nome per mostrare paziente e prestazione in tabella
        mappaPazientiCache = Object.fromEntries(
            pazienti.map(pz => [pz.id_paziente, `${pz.nome} ${pz.cognome}`])
        );
        mappaPrestazioniCache = Object.fromEntries(prestazioni.map(pr => [pr.id_prestazione, pr.nome_visita]));

        medicoPrenotazioniCache = prenotazioni;
        renderMedicoPrenotazioni();
        renderRiepilogoMedico(prenotazioni);

        medicoRefertiCache = arricchisciReferti(referti, prenotazioni);
        renderMedicoReferti();
    } catch (err) {
        showAlert(`Errore nel caricamento dell'area medico: ${err.message}`);
    }
}

// Conferma o Cancella una prenotazione (Medico)
async function aggiornaStatoVisita(idPrenotazione, nuovoStato) {
    if (nuovoStato === "Cancellata") {
        const confermato = confirm(`Sei sicuro di voler cancellare la prenotazione #${idPrenotazione}? L'operazione non è reversibile.`);
        if (!confermato) return;
    }

    try {
        await apiFetch(`/prenotazioni/${idPrenotazione}`, {
            method: "PATCH",
            body: JSON.stringify({ stato_visita: nuovoStato })
        });
        showAlert(`Prenotazione #${idPrenotazione} aggiornata a "${nuovoStato}".`, "success");
        await loadMedicoData();
    } catch (err) {
        showAlert(`Errore aggiornamento stato: ${err.message}`);
    }
}

// Apre la modale per emettere il referto
function apriModaleReferto(idPrenotazione) {
    document.getElementById("refertoIdPrenotazione").value = idPrenotazione;
    document.getElementById("refertoPrenotazioneLabel").textContent = idPrenotazione;
    document.getElementById("inputSintomi").value = "";
    document.getElementById("inputDiagnosi").value = "";

    bootstrap.Modal.getOrCreateInstance(document.getElementById("nuovoRefertoModal")).show();
}

// Invio nuovo referto (Medico)
document.getElementById("refertoForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const sintomi = document.getElementById("inputSintomi").value.trim();

    const payload = {
        id_prenotazione: Number(document.getElementById("refertoIdPrenotazione").value),
        descrizione_sintomi: sintomi || null,
        diagnosi: document.getElementById("inputDiagnosi").value.trim()
    };

    try {
        await apiFetch("/referti/", {
            method: "POST",
            body: JSON.stringify(payload)
        });

        bootstrap.Modal.getInstance(document.getElementById("nuovoRefertoModal")).hide();
        showAlert("Referto emesso e visita completata con successo!", "success");
        await loadMedicoData();
    } catch (err) {
        showAlert(`Errore emissione referto: ${err.message}`);
    }
});

// ==================== VISTA ADMIN ====================

async function loadAdminData() {
    try {
        const [prenotazioni, pazienti, medici, prestazioni] = await Promise.all([
            apiFetch("/prenotazioni/"),
            apiFetch("/pazienti/"),
            apiFetch("/medici/"),
            apiFetch("/prestazioni/")
        ]);

        // 1. Popola KPI
        const daSaldareCount = prenotazioni.filter(
            p => p.stato_pagamento === "Da saldare" && p.stato_visita !== "Cancellata"
        ).length;

        document.getElementById("kpiPrenotazioni").textContent = prenotazioni.length;
        document.getElementById("kpiDaSaldare").textContent = daSaldareCount;
        document.getElementById("kpiPazienti").textContent = pazienti.length;
        document.getElementById("kpiMedici").textContent = medici.length;

        // 2. Mappe + cache + rendering filtrato prenotazioni admin
        mappaPazientiCache = Object.fromEntries(
            pazienti.map(pz => [pz.id_paziente, `${pz.nome} ${pz.cognome}`])
        );
        mappaMediciCache = Object.fromEntries(
            medici.map(m => [m.id_medico, `Dr. ${m.nome} ${m.cognome}`])
        );
        mappaPrestazioniCache = Object.fromEntries(prestazioni.map(pr => [pr.id_prestazione, pr.nome_visita]));

        // Menu dei medici del filtro, mantenendo la scelta corrente
        const selectMedici = document.getElementById("filtroMedicoAdmin");
        const medicoScelto = selectMedici.value;
        selectMedici.innerHTML = `<option value="">Tutti i medici</option>` + medici.map(m =>
            `<option value="${m.id_medico}">Dr. ${esc(m.nome)} ${esc(m.cognome)}</option>`
        ).join("");
        selectMedici.value = medici.some(m => String(m.id_medico) === medicoScelto) ? medicoScelto : "";

        adminPrenotazioniCache = prenotazioni;
        renderAdminPrenotazioni();
        renderGrafici(prenotazioni);

        // 3. Medici
        document.getElementById("adminMediciBody").innerHTML = medici.length
            ? [...medici].sort((a, b) => a.cognome.localeCompare(b.cognome)).map(m => `
                <tr>
                    <td>Dr. ${esc(m.nome)} ${esc(m.cognome)}</td>
                    <td>${esc(m.matricola)}</td>
                    <td><span class="badge bg-light text-dark border">${esc(m.specializzazione)}</span></td>
                    <td>${esc(m.reparto)}</td>
                    <td>${esc(m.email)}</td>
                </tr>
            `).join("")
            : `<tr><td colspan="5" class="text-center text-muted py-3">Nessun medico registrato.</td></tr>`;

        // 4. Catalogo Prestazioni, con modifica ed eliminazione
        prestazioniCache = prestazioni;
        const catBody = document.getElementById("adminCatalogoBody");
        catBody.innerHTML = prestazioni.map(pr => `
            <tr>
                <td>${esc(pr.nome_visita)}</td>
                <td><span class="badge bg-light text-dark border">${esc(pr.specializzazione)}</span></td>
                <td>€ ${Number(pr.costo_base).toFixed(2)}</td>
                <td>
                    <button class="btn btn-outline-primary btn-sm me-1" title="Modifica" onclick="apriModalePrestazione(${pr.id_prestazione})"><i class="bi bi-pencil"></i></button>
                    <button class="btn btn-outline-danger btn-sm" title="Elimina" onclick="eliminaPrestazione(${pr.id_prestazione})"><i class="bi bi-trash"></i></button>
                </td>
            </tr>
        `).join("");

        // Specializzazioni già note, suggerite nei moduli: evitano varianti come "cardiologia" e "Cardiologia"
        const specializzazioni = [...new Set([...prestazioni, ...medici].map(x => x.specializzazione))].sort();
        document.getElementById("elencoSpecializzazioni").innerHTML =
            specializzazioni.map(s => `<option value="${esc(s)}"></option>`).join("");

    } catch (err) {
        showAlert(`Errore nel caricamento dell'area admin: ${err.message}`);
    }
}

// Aggiorna lo stato di pagamento a 'Saldato' (Admin)
async function aggiornaPagamento(idPrenotazione, nuovoStato) {
    try {
        await apiFetch(`/prenotazioni/${idPrenotazione}`, {
            method: "PATCH",
            body: JSON.stringify({ stato_pagamento: nuovoStato })
        });
        showAlert(`Pagamento della prenotazione #${idPrenotazione} registrato come ${nuovoStato}.`, "success");
        await loadAdminData();
    } catch (err) {
        showAlert(`Errore aggiornamento pagamento: ${err.message}`);
    }
}

// Registrazione di un nuovo medico (Admin)
document.getElementById("medicoForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const valore = id => document.getElementById(id).value.trim();
    const payload = {
        ruolo: "medico",
        nome: valore("medicoNome"),
        cognome: valore("medicoCognome"),
        matricola: valore("medicoMatricola"),
        specializzazione: valore("medicoSpecializzazione"),
        reparto: valore("medicoReparto"),
        email: valore("medicoEmail"),
        password: document.getElementById("medicoPassword").value
    };
    try {
        await apiFetch("/medici/", { method: "POST", body: JSON.stringify(payload) });
        bootstrap.Modal.getInstance(document.getElementById("nuovoMedicoModal")).hide();
        e.target.reset();
        showAlert(`Medico ${payload.nome} ${payload.cognome} registrato.`, "success");
        await loadAdminData();
    } catch (err) {
        showAlert(`Errore nella registrazione del medico: ${err.message}`);
    }
});

// Apre la modale del catalogo: vuota per una nuova prestazione, compilata per una modifica
function apriModalePrestazione(idPrestazione = null) {
    const prestazione = prestazioniCache.find(pr => pr.id_prestazione === idPrestazione);
    document.getElementById("prestazioneModalTitolo").textContent = prestazione ? "Modifica prestazione" : "Nuova prestazione";
    document.getElementById("prestazioneId").value = prestazione ? prestazione.id_prestazione : "";
    document.getElementById("prestazioneNome").value = prestazione ? prestazione.nome_visita : "";
    document.getElementById("prestazioneSpecializzazione").value = prestazione ? prestazione.specializzazione : "";
    document.getElementById("prestazioneCosto").value = prestazione ? prestazione.costo_base : "";
    bootstrap.Modal.getOrCreateInstance(document.getElementById("prestazioneModal")).show();
}

document.getElementById("prestazioneForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("prestazioneId").value;
    const payload = {
        nome_visita: document.getElementById("prestazioneNome").value.trim(),
        specializzazione: document.getElementById("prestazioneSpecializzazione").value.trim(),
        costo_base: Number(document.getElementById("prestazioneCosto").value)
    };
    try {
        await apiFetch(id ? `/prestazioni/${id}` : "/prestazioni/", {
            method: id ? "PATCH" : "POST",
            body: JSON.stringify(payload)
        });
        bootstrap.Modal.getInstance(document.getElementById("prestazioneModal")).hide();
        showAlert(id ? "Prestazione aggiornata." : "Prestazione aggiunta al catalogo.", "success");
        await loadAdminData();
    } catch (err) {
        showAlert(`Errore nel salvataggio della prestazione: ${err.message}`);
    }
});

// Eliminazione dal catalogo: il backend la blocca (409) se la prestazione è già stata prenotata
async function eliminaPrestazione(idPrestazione) {
    const nome = nomePrestazione(idPrestazione);
    if (!confirm(`Eliminare "${nome}" dal catalogo?`)) return;
    try {
        await apiFetch(`/prestazioni/${idPrestazione}`, { method: "DELETE" });
        showAlert(`"${nome}" eliminata dal catalogo.`, "success");
        await loadAdminData();
    } catch (err) {
        showAlert(`Eliminazione non riuscita: ${err.message}`);
    }
}

// ==================== GRAFICI (AREA ADMIN) ====================

// Colori delle serie: sempre nello stesso ordine, così ogni voce mantiene il suo colore
const COLORI_SERIE = { incassato: "#257de0", daIncassare: "#f47230", rimborsi: "#00b894" };
const STATI_VISITA = ["In attesa", "Programmata", "Completata", "Cancellata"];
const MESI_BREVI = ["Gen", "Feb", "Mar", "Apr", "Mag", "Giu", "Lug", "Ago", "Set", "Ott", "Nov", "Dic"];
// Data locale in formato AAAA-MM-GG (non UTC: tra mezzanotte e le 2 in Italia toISOString() darebbe ancora il giorno prima)
const dataLocaleISO = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const formattaEuro = v => v.toLocaleString("it-IT", { style: "currency", currency: "EUR" });
const graficiAttivi = {};

// Classifica l'importo di una prenotazione: incassato, da incassare, rimborso o nessuno (visita cancellata mai pagata)
function vocePagamento(p) {
    if (p.stato_pagamento === "Saldato") return "incassato";
    if (p.stato_pagamento === "Da rimborsare" || p.stato_pagamento === "Rimborsato") return "rimborsi";
    if (p.stato_pagamento === "Da saldare" && p.stato_visita !== "Cancellata") return "daIncassare";
    return null;
}

// Somma gli importi per mese della visita (ultimi 12 mesi presenti nei dati)
function datiIncassiPerMese(prenotazioni) {
    const perMese = {};
    for (const p of prenotazioni) {
        const voce = vocePagamento(p);
        if (!voce) continue;
        const mese = p.data_appuntamento.slice(0, 7); // AAAA-MM
        perMese[mese] ??= { incassato: 0, daIncassare: 0, rimborsi: 0 };
        perMese[mese][voce] += Number(p.costo_applicato);
    }
    const mesi = Object.keys(perMese).sort().slice(-12);
    return { mesi, perMese };
}

// Crea (o ricrea, dopo un aggiornamento dei dati) un grafico sul canvas indicato
function disegnaGrafico(idCanvas, configurazione) {
    graficiAttivi[idCanvas]?.destroy();
    graficiAttivi[idCanvas] = new Chart(document.getElementById(idCanvas), configurazione);
}

// Riepilogo del paziente: prossima visita e somme per voce di pagamento (stesse regole dei grafici admin)
function renderRiepilogoPaziente(prenotazioni) {
    const somma = voce => prenotazioni.filter(p => vocePagamento(p) === voce)
        .reduce((totale, p) => totale + Number(p.costo_applicato), 0);
    const sommaStato = stato => prenotazioni.filter(p => p.stato_pagamento === stato)
        .reduce((totale, p) => totale + Number(p.costo_applicato), 0);

    document.getElementById("kpiPagato").textContent = formattaEuro(somma("incassato"));
    document.getElementById("kpiDaPagare").textContent = formattaEuro(somma("daIncassare"));
    document.getElementById("kpiRimborsi").textContent = formattaEuro(somma("rimborsi"));
    const inArrivo = sommaStato("Da rimborsare");
    document.getElementById("kpiRimborsiDettaglio").textContent = inArrivo ? `di cui ${formattaEuro(inArrivo)} da ricevere` : "";

    // Prossima visita: la prima, in ordine di data, tra quelle future ancora in attesa o programmate
    const oggi = dataLocaleISO(new Date());
    const prossima = prenotazioni
        .filter(p => p.data_appuntamento >= oggi && ["In attesa", "Programmata"].includes(p.stato_visita))
        .sort((a, b) => a.data_appuntamento.localeCompare(b.data_appuntamento))[0];
    document.getElementById("kpiProssimaVisita").textContent = prossima ? formattaData(prossima.data_appuntamento) : "Nessuna";
    document.getElementById("kpiProssimaVisitaDettaglio").textContent = prossima
        ? `${nomePrestazione(prossima.id_prestazione)} · ${prossima.stato_visita}` : "";
}

// Riepilogo del medico: solo ciò che richiede un'azione (conferme, visite del giorno, referti arretrati)
function renderRiepilogoMedico(prenotazioni) {
    const oggi = dataLocaleISO(new Date());
    const elencoPazienti = lista => {
        if (!lista.length) return "nessuna";
        const nomi = lista.slice(0, 2).map(p => nomePaziente(p.id_paziente));
        return lista.length > 2 ? `${nomi.join(", ")} e altri ${lista.length - 2}` : nomi.join(", ");
    };
    const imposta = (id, valore, dettaglio) => {
        document.getElementById(id).textContent = valore;
        document.getElementById(`${id}Dettaglio`).textContent = dettaglio;
    };

    const daConfermare = prenotazioni.filter(p => p.stato_visita === "In attesa");
    imposta("kpiDaConfermare", daConfermare.length, daConfermare.length === 1 ? "richiesta in attesa" : daConfermare.length ? "richieste in attesa" : "nessuna richiesta");

    const visiteOggi = prenotazioni.filter(p => p.data_appuntamento === oggi && p.stato_visita === "Programmata");
    imposta("kpiVisiteOggi", visiteOggi.length, elencoPazienti(visiteOggi));

    // Visite programmate con data già arrivata: il referto si può (e si deve) emettere
    const daRefertare = prenotazioni.filter(p => p.stato_visita === "Programmata" && p.data_appuntamento <= oggi);
    imposta("kpiRefertiDaEmettere", daRefertare.length, elencoPazienti(daRefertare));

    const prossima = prenotazioni
        .filter(p => p.data_appuntamento > oggi && p.stato_visita === "Programmata")
        .sort((a, b) => a.data_appuntamento.localeCompare(b.data_appuntamento))[0];
    imposta("kpiProssimaVisitaMedico",
        prossima ? formattaData(prossima.data_appuntamento) : "Nessuna",
        prossima ? `${nomePaziente(prossima.id_paziente)} · ${nomePrestazione(prossima.id_prestazione)}` : "");
}

function renderGrafici(prenotazioni) {
    // Se la libreria non è stata caricata (es. senza connessione) la dashboard funziona comunque, senza grafici
    if (typeof Chart === "undefined") {
        document.getElementById("riepilogoIncassi").textContent = "Grafici non disponibili: libreria Chart.js non caricata.";
        return;
    }

    const assi = {
        x: { grid: { display: false } },
        y: { beginAtZero: true, grid: { color: "rgba(0,0,0,0.06)" }, border: { display: false } }
    };

    // 1. Incassi per mese: tre serie affiancate, importi in euro
    const { mesi, perMese } = datiIncassiPerMese(prenotazioni);
    const etichetteMesi = mesi.map(m => `${MESI_BREVI[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`);
    const serie = [
        ["incassato", "Incassato"],
        ["daIncassare", "Da incassare"],
        ["rimborsi", "Rimborsi"]
    ].map(([chiave, nome]) => ({
        label: nome,
        data: mesi.map(m => perMese[m][chiave]),
        backgroundColor: COLORI_SERIE[chiave],
        borderRadius: 4,
        maxBarThickness: 28
    }));

    disegnaGrafico("graficoIncassi", {
        type: "bar",
        data: { labels: etichetteMesi, datasets: serie },
        options: {
            maintainAspectRatio: false,
            scales: { ...assi, y: { ...assi.y, ticks: { callback: v => formattaEuro(v) } } },
            plugins: {
                legend: { position: "top", align: "start", labels: { boxWidth: 12, boxHeight: 12 } },
                tooltip: { callbacks: { label: c => `${c.dataset.label}: ${formattaEuro(c.parsed.y)}` } }
            }
        }
    });

    const totale = chiave => mesi.reduce((somma, m) => somma + perMese[m][chiave], 0);
    document.getElementById("riepilogoIncassi").textContent = mesi.length
        ? `Totale: incassato ${formattaEuro(totale("incassato"))} · da incassare ${formattaEuro(totale("daIncassare"))} · rimborsi ${formattaEuro(totale("rimborsi"))}`
        : "Nessun importo da mostrare.";

    // 2. Visite per stato: una sola serie, barre orizzontali
    const conteggi = STATI_VISITA.map(stato => prenotazioni.filter(p => p.stato_visita === stato).length);
    disegnaGrafico("graficoStatiVisita", {
        type: "bar",
        data: {
            labels: STATI_VISITA,
            datasets: [{ label: "Visite", data: conteggi, backgroundColor: COLORI_SERIE.incassato, borderRadius: 4, maxBarThickness: 28 }]
        },
        options: {
            indexAxis: "y",
            maintainAspectRatio: false,
            scales: {
                x: { ...assi.y, ticks: { precision: 0 } },
                y: { grid: { display: false } }
            },
            plugins: { legend: { display: false } }
        }
    });

    document.getElementById("riepilogoStatiVisita").textContent =
        STATI_VISITA.map((stato, i) => `${stato}: ${conteggi[i]}`).join(" · ");
}

// ==================== RENDERING TABELLE FILTRATE ====================

function renderPazientePrenotazioni() {
    aggiornaOpzioniMese("filtroMesePaziente", pazientePrenotazioniCache.map(p => p.data_appuntamento));
    const filtrate = applicaFiltri(pazientePrenotazioniCache, FILTRI.prenotazioniPaziente).sort(perDataAppuntamento);
    const prenBody = document.getElementById("pazientePrenotazioniBody");

    if (!filtrate.length) {
        prenBody.innerHTML = `<tr><td colspan="9" class="text-center text-muted py-3">Nessuna prenotazione trovata con i filtri selezionati.</td></tr>`;
        return;
    }

    prenBody.innerHTML = filtrate.map(p => `
        <tr>
            <td>#${p.id_prenotazione}</td>
            <td>${formattaData(p.data_appuntamento)}</td>
            <td>${esc(nomePrestazione(p.id_prestazione))}</td>
            <td>${esc(nomeMedico(p.id_medico))}</td>
            <td>${esc(p.luogo) || "—"}</td>
            <td><span class="badge ${getBadgeClass(p.stato_visita)}">${p.stato_visita}</span></td>
            <td>${renderPagamentoCell(p)}</td>
            <td>${renderCostoCell(p)}</td>
            <td>${p.stato_visita === "In attesa"
                ? `<button class="btn btn-outline-danger btn-sm" onclick="ritiraPrenotazione(${p.id_prenotazione})"><i class="bi bi-x-lg me-1"></i>Ritira</button>`
                : `<span class="text-muted small">—</span>`}</td>
        </tr>
    `).join("");
}

function renderMedicoPrenotazioni() {
    aggiornaOpzioniMese("filtroMeseMedico", medicoPrenotazioniCache.map(p => p.data_appuntamento));
    const filtrate = applicaFiltri(medicoPrenotazioniCache, FILTRI.prenotazioniMedico).sort(perDataAppuntamento);
    const prenBody = document.getElementById("medicoPrenotazioniBody");

    if (!filtrate.length) {
        prenBody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-3">Nessun appuntamento trovato con i filtri selezionati.</td></tr>`;
        return;
    }

    prenBody.innerHTML = filtrate.map(p => {
        let azioniHtml = `<span class="text-muted small">—</span>`;

        if (p.stato_visita === "In attesa") {
            azioniHtml = `
                <button class="btn btn-success btn-sm me-1" onclick="aggiornaStatoVisita(${p.id_prenotazione}, 'Programmata')">
                    <i class="bi bi-check-lg me-1"></i>Conferma
                </button>
                <button class="btn btn-outline-danger btn-sm" onclick="aggiornaStatoVisita(${p.id_prenotazione}, 'Cancellata')">
                    <i class="bi bi-x-lg me-1"></i>Annulla
                </button>
            `;
        } else if (p.stato_visita === "Programmata") {
            // Il referto si emette solo dal giorno della visita (stessa regola del backend)
            const refertabile = p.data_appuntamento <= dataLocaleISO(new Date());
            azioniHtml = `
                <span title="${refertabile ? "" : "Disponibile dal giorno della visita"}">
                    <button class="btn btn-primary btn-sm me-1" ${refertabile ? "" : "disabled"} onclick="apriModaleReferto(${p.id_prenotazione})">
                        <i class="bi bi-file-earmark-plus me-1"></i>Referto
                    </button>
                </span>
                <button class="btn btn-outline-danger btn-sm" title="Cancella appuntamento" onclick="aggiornaStatoVisita(${p.id_prenotazione}, 'Cancellata')">
                    <i class="bi bi-x-lg"></i>
                </button>
            `;
        }

        return `
            <tr>
                <td>#${p.id_prenotazione}</td>
                <td>${esc(nomePaziente(p.id_paziente))}</td>
                <td>${esc(nomePrestazione(p.id_prestazione))}</td>
                <td>${formattaData(p.data_appuntamento)}</td>
                <td>${esc(p.luogo) || "—"}</td>
                <td><span class="badge ${getBadgeClass(p.stato_visita)}">${p.stato_visita}</span></td>
                <td>${azioniHtml}</td>
            </tr>
        `;
    }).join("");
}

function renderMedicoReferti() {
    aggiornaOpzioniMese("filtroMeseRefertiMedico", medicoRefertiCache.map(r => r.data_emissione));
    const filtrati = applicaFiltri(medicoRefertiCache, FILTRI.refertiMedico);
    const refBody = document.getElementById("medicoRefertiBody");

    if (!medicoRefertiCache.length) {
        refBody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">Nessun referto emesso.</td></tr>`;
        return;
    }
    if (!filtrati.length) {
        refBody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">Nessun referto trovato con i filtri selezionati.</td></tr>`;
        return;
    }

    refBody.innerHTML = filtrati.map(r => `
        <tr>
            <td>${esc(nomePaziente(r.prenotazione?.id_paziente))}</td>
            <td>${esc(nomePrestazione(r.prenotazione?.id_prestazione))}</td>
            <td>${formattaData(r.prenotazione?.data_appuntamento)}</td>
            <td>${formattaData(r.data_emissione)}</td>
            <td>${r.descrizione_sintomi ? esc(r.descrizione_sintomi) : "<em>Nessuno</em>"}</td>
            <td>${esc(r.diagnosi)}</td>
        </tr>
    `).join("");
}

function renderAdminPrenotazioni() {
    aggiornaOpzioniMese("filtroMeseAdmin", adminPrenotazioniCache.map(p => p.data_appuntamento));
    const filtrate = applicaFiltri(adminPrenotazioniCache, FILTRI.prenotazioniAdmin).sort(perDataAppuntamento);
    const prenBody = document.getElementById("adminPrenotazioniBody");

    if (!filtrate.length) {
        prenBody.innerHTML = `<tr><td colspan="8" class="text-center text-muted py-3">Nessuna prenotazione trovata con i filtri selezionati.</td></tr>`;
        return;
    }

    prenBody.innerHTML = filtrate.map(p => {
        let azionePagamento = `<span class="text-muted small">—</span>`;
        if (p.stato_pagamento === "Da saldare" && p.stato_visita !== "Cancellata") {
            azionePagamento = `<button class="btn btn-success btn-sm" onclick="aggiornaPagamento(${p.id_prenotazione}, 'Saldato')">
                   <i class="bi bi-cash-coin me-1"></i>Segna Saldato
               </button>`;
        } else if (p.stato_pagamento === "Da rimborsare") {
            azionePagamento = `<button class="btn btn-outline-danger btn-sm" onclick="aggiornaPagamento(${p.id_prenotazione}, 'Rimborsato')">
                   <i class="bi bi-arrow-return-left me-1"></i>Segna Rimborsato
               </button>`;
        }

        return `
            <tr>
                <td>#${p.id_prenotazione}</td>
                <td>${esc(nomePaziente(p.id_paziente))}</td>
                <td>${esc(nomeMedico(p.id_medico))}</td>
                <td>${formattaData(p.data_appuntamento)}</td>
                <td><span class="badge ${getBadgeClass(p.stato_visita)}">${p.stato_visita}</span></td>
                <td>${renderPagamentoCell(p)}</td>
                <td>${renderCostoCell(p)}</td>
                <td>${azionePagamento}</td>
            </tr>
        `;
    }).join("");
}

collegaFiltri(FILTRI.prenotazioniPaziente, "resetFiltriPaziente", renderPazientePrenotazioni);
collegaFiltri(FILTRI.prenotazioniMedico, "resetFiltriMedico", renderMedicoPrenotazioni);
collegaFiltri(FILTRI.refertiMedico, "resetFiltriRefertiMedico", renderMedicoReferti);
collegaFiltri(FILTRI.prenotazioniAdmin, "resetFiltriAdmin", renderAdminPrenotazioni);

const domani = new Date();
domani.setDate(domani.getDate() + 1);
document.getElementById("inputDataAppuntamento").setAttribute("min", dataLocaleISO(domani));

initDashboard();