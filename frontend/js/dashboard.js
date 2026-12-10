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

// Popola il menu dei mesi con i soli mesi che contengono prenotazioni, in ordine cronologico,
// mantenendo la scelta corrente se è ancora disponibile
function aggiornaOpzioniMese(meseId, lista) {
    const select = document.getElementById(meseId);
    const selezionato = select.value;
    const mesi = [...new Set(lista.map(p => p.data_appuntamento.slice(0, 7)))].sort();

    select.innerHTML = `<option value="">Tutti i mesi</option>` + mesi.map(chiave => {
        const [anno, mese] = chiave.split("-");
        return `<option value="${chiave}">${NOMI_MESI[Number(mese) - 1]} ${anno}</option>`;
    }).join("");
    select.value = mesi.includes(selezionato) ? selezionato : "";
}

// Filtra per stato, mese (AAAA-MM) e giorno, poi ordina per data appuntamento crescente (a parità di data, per ID).
// Il confronto sul mese usa il prefisso della data ISO: "2026-12-10".startsWith("2026-12")
function filtraPrenotazioni(lista, statoId, meseId, dataId) {
    aggiornaOpzioniMese(meseId, lista);
    const stato = document.getElementById(statoId).value;
    const mese = document.getElementById(meseId).value;
    const data = document.getElementById(dataId).value;
    return lista
        .filter(p => {
            const matchStato = !stato || p.stato_visita === stato;
            const matchMese = !mese || p.data_appuntamento.startsWith(mese);
            const matchData = !data || p.data_appuntamento === data;
            return matchStato && matchMese && matchData;
        })
        .sort((a, b) => a.data_appuntamento.localeCompare(b.data_appuntamento) || a.id_prenotazione - b.id_prenotazione);
}

function renderPagamentoCell(prenotazione) {
    if (prenotazione.stato_visita === "Cancellata") {
        return `<span class="badge bg-secondary">Non dovuto</span>`;
    }
    return `<span class="badge ${getBadgeClass(prenotazione.stato_pagamento)}">${prenotazione.stato_pagamento}</span>`;
}

function renderCostoCell(prenotazione) {
    const importo = `€ ${Number(prenotazione.costo_applicato).toFixed(2)}`;
    if (prenotazione.stato_visita === "Cancellata") {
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
            ? data.detail[0].msg
            : (data.detail || `Errore ${response.status}`);
        throw new Error(msg);
    }
    return data;
}

function showAlert(message, type = "danger") {
    const box = document.getElementById("dashboardAlert");
    box.textContent = message;
    box.className = `alert alert-${type}`;
}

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
            return "bg-danger";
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

        // 1. Tabella Prenotazioni
        pazientePrenotazioniCache = prenotazioni;
        renderPazientePrenotazioni();

        // 2. Tabella Referti
        const refBody = document.getElementById("pazienteRefertiBody");
        if (!referti.length) {
            refBody.innerHTML = `<tr><td colspan="4" class="text-center text-muted py-3">Nessun referto disponibile.</td></tr>`;
        } else {
            refBody.innerHTML = referti.map(r => `
                <tr>
                    <td>#${r.id_prenotazione}</td>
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

// ==================== VISTA MEDICO ====================

async function loadMedicoData() {
    try {
        const [prenotazioni, referti, pazienti] = await Promise.all([
            apiFetch("/prenotazioni/"),
            apiFetch("/referti/"),
            apiFetch("/pazienti/")
        ]);

        // Mappa ID -> Nome Cognome per mostrare il nome del paziente in tabella
        mappaPazientiCache = Object.fromEntries(
            pazienti.map(pz => [pz.id_paziente, `${pz.nome} ${pz.cognome}`])
        );
        medicoPrenotazioniCache = prenotazioni;
        renderMedicoPrenotazioni();

        // Tabella Referti Emessi
        const refBody = document.getElementById("medicoRefertiBody");
        if (!referti.length) {
            refBody.innerHTML = `<tr><td colspan="4" class="text-center text-muted py-3">Nessun referto emesso.</td></tr>`;
        } else {
            refBody.innerHTML = referti.map(r => `
                <tr>
                    <td>#${r.id_prenotazione}</td>
                    <td>${formattaData(r.data_emissione)}</td>
                    <td>${r.descrizione_sintomi ? esc(r.descrizione_sintomi) : "<em>Nessuno</em>"}</td>
                    <td>${esc(r.diagnosi)}</td>
                </tr>
            `).join("");
        }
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
        adminPrenotazioniCache = prenotazioni;
        renderAdminPrenotazioni();

        // 3. Catalogo Prestazioni
        const catBody = document.getElementById("adminCatalogoBody");
        catBody.innerHTML = prestazioni.map(pr => `
            <tr>
                <td>${esc(pr.nome_visita)}</td>
                <td><span class="badge bg-light text-dark border">${esc(pr.specializzazione)}</span></td>
                <td>€ ${Number(pr.costo_base).toFixed(2)}</td>
            </tr>
        `).join("");

    } catch (err) {
        showAlert(`Errore nel caricamento dell'area admin: ${err.message}`);
    }
}

// Aggiorna lo stato di pagamento a 'Saldato' (Admin)
async function segnaSaldato(idPrenotazione) {
    try {
        await apiFetch(`/prenotazioni/${idPrenotazione}`, {
            method: "PATCH",
            body: JSON.stringify({ stato_pagamento: "Saldato" })
        });
        showAlert(`Pagamento della prenotazione #${idPrenotazione} registrato come Saldato.`, "success");
        await loadAdminData();
    } catch (err) {
        showAlert(`Errore aggiornamento pagamento: ${err.message}`);
    }
}

// ==================== RENDERING TABELLE FILTRATE ====================

function renderPazientePrenotazioni() {
    const filtrate = filtraPrenotazioni(pazientePrenotazioniCache, "filtroStatoPaziente", "filtroMesePaziente", "filtroDataPaziente");
    const prenBody = document.getElementById("pazientePrenotazioniBody");

    if (!filtrate.length) {
        prenBody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">Nessuna prenotazione trovata con i filtri selezionati.</td></tr>`;
        return;
    }

    prenBody.innerHTML = filtrate.map(p => `
        <tr>
            <td>#${p.id_prenotazione}</td>
            <td>${formattaData(p.data_appuntamento)}</td>
            <td>${esc(p.luogo) || "—"}</td>
            <td><span class="badge ${getBadgeClass(p.stato_visita)}">${p.stato_visita}</span></td>
            <td>${renderPagamentoCell(p)}</td>
            <td>${renderCostoCell(p)}</td>
        </tr>
    `).join("");
}

function renderMedicoPrenotazioni() {
    const filtrate = filtraPrenotazioni(medicoPrenotazioniCache, "filtroStatoMedico", "filtroMeseMedico", "filtroDataMedico");
    const prenBody = document.getElementById("medicoPrenotazioniBody");

    if (!filtrate.length) {
        prenBody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">Nessun appuntamento trovato con i filtri selezionati.</td></tr>`;
        return;
    }

    prenBody.innerHTML = filtrate.map(p => {
        const nomePaziente = mappaPazientiCache[p.id_paziente] || `Paziente #${p.id_paziente}`;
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
            azioniHtml = `
                <button class="btn btn-primary btn-sm me-1" onclick="apriModaleReferto(${p.id_prenotazione})">
                    <i class="bi bi-file-earmark-plus me-1"></i>Referto
                </button>
                <button class="btn btn-outline-danger btn-sm" title="Cancella appuntamento" onclick="aggiornaStatoVisita(${p.id_prenotazione}, 'Cancellata')">
                    <i class="bi bi-x-lg"></i>
                </button>
            `;
        }

        return `
            <tr>
                <td>#${p.id_prenotazione}</td>
                <td>${esc(nomePaziente)}</td>
                <td>${formattaData(p.data_appuntamento)}</td>
                <td>${esc(p.luogo) || "—"}</td>
                <td><span class="badge ${getBadgeClass(p.stato_visita)}">${p.stato_visita}</span></td>
                <td>${azioniHtml}</td>
            </tr>
        `;
    }).join("");
}

function renderAdminPrenotazioni() {
    const filtrate = filtraPrenotazioni(adminPrenotazioniCache, "filtroStatoAdmin", "filtroMeseAdmin", "filtroDataAdmin");
    const prenBody = document.getElementById("adminPrenotazioniBody");

    if (!filtrate.length) {
        prenBody.innerHTML = `<tr><td colspan="8" class="text-center text-muted py-3">Nessuna prenotazione trovata con i filtri selezionati.</td></tr>`;
        return;
    }

    prenBody.innerHTML = filtrate.map(p => {
        const nomePaziente = mappaPazientiCache[p.id_paziente] || `Paziente #${p.id_paziente}`;
        const nomeMedico = mappaMediciCache[p.id_medico] || `Dr. ${p.id_medico}`;

        const azionePagamento = (p.stato_pagamento === "Da saldare" && p.stato_visita !== "Cancellata")
            ? `<button class="btn btn-success btn-sm" onclick="segnaSaldato(${p.id_prenotazione})">
                   <i class="bi bi-cash-coin me-1"></i>Segna Saldato
               </button>`
            : `<span class="text-muted small">—</span>`;

        return `
            <tr>
                <td>#${p.id_prenotazione}</td>
                <td>${esc(nomePaziente)}</td>
                <td>${esc(nomeMedico)}</td>
                <td>${formattaData(p.data_appuntamento)}</td>
                <td><span class="badge ${getBadgeClass(p.stato_visita)}">${p.stato_visita}</span></td>
                <td>${renderPagamentoCell(p)}</td>
                <td>${renderCostoCell(p)}</td>
                <td>${azionePagamento}</td>
            </tr>
        `;
    }).join("");
}

[
    ["filtroStatoPaziente", "filtroMesePaziente", "filtroDataPaziente", "resetFiltriPaziente", renderPazientePrenotazioni],
    ["filtroStatoMedico", "filtroMeseMedico", "filtroDataMedico", "resetFiltriMedico", renderMedicoPrenotazioni],
    ["filtroStatoAdmin", "filtroMeseAdmin", "filtroDataAdmin", "resetFiltriAdmin", renderAdminPrenotazioni]
].forEach(([statoId, meseId, dataId, resetId, renderFn]) => {
    [statoId, meseId, dataId].forEach(id => document.getElementById(id).addEventListener("change", renderFn));
    document.getElementById(resetId).addEventListener("click", () => {
        [statoId, meseId, dataId].forEach(id => { document.getElementById(id).value = ""; });
        renderFn();
    });
});

const domani = new Date();
domani.setDate(domani.getDate() + 1);
// Data locale, non UTC: tra mezzanotte e le 2 in Italia toISOString() restituirebbe ancora la data di oggi
const domaniISO = `${domani.getFullYear()}-${String(domani.getMonth() + 1).padStart(2, "0")}-${String(domani.getDate()).padStart(2, "0")}`;
document.getElementById("inputDataAppuntamento").setAttribute("min", domaniISO);

initDashboard();