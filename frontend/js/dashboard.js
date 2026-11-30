const API_BASE_URL = "http://127.0.0.1:8000";
const token = localStorage.getItem("access_token");

// Se non c'è il token, torna al login
if (!token) {
    window.location.href = "index.html";
}

let currentUser = null;
let prestazioniCache = [];
let mediciCache = [];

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
        case "Annullata":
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
        selectMedico.innerHTML = `<option value="">Nessuno specialista in ${prestazione.specializzazione}</option>`;
        return;
    }

    selectMedico.innerHTML = mediciAbilitati.map(m =>
        `<option value="${m.id_medico}">Dr. ${m.nome} ${m.cognome} — ${m.specializzazione}</option>`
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
        } else if (currentUser.ruolo === "admin") {
            document.getElementById("adminSection").classList.remove("d-none");
        }
    } catch (err) {
        showAlert(`Impossibile caricare il profilo: ${err.message}`);
    }
}

// Carica i dati della Vista Paziente
async function loadPazienteData() {
    try {
        const [prenotazioni, referti, prestazioni, medici] = await Promise.all([
            apiFetch("/prenotazioni/"),
            apiFetch("/referti/"),
            apiFetch("/prestazioni/"),
            apiFetch("/medici/")
        ]);

        // 1. Tabella Prenotazioni
        const prenBody = document.getElementById("pazientePrenotazioniBody");
        if (!prenotazioni.length) {
            prenBody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">Nessuna prenotazione presente.</td></tr>`;
        } else {
            prenBody.innerHTML = prenotazioni.map(p => `
                <tr>
                    <td>#${p.id_prenotazione}</td>
                    <td>${p.data_appuntamento}</td>
                    <td>${p.luogo}</td>
                    <td><span class="badge ${getBadgeClass(p.stato_visita)}">${p.stato_visita}</span></td>
                    <td><span class="badge ${getBadgeClass(p.stato_pagamento)}">${p.stato_pagamento}</span></td>
                    <td>€ ${Number(p.costo_applicato).toFixed(2)}</td>
                </tr>
            `).join("");
        }

        // 2. Tabella Referti
        const refBody = document.getElementById("pazienteRefertiBody");
        if (!referti.length) {
            refBody.innerHTML = `<tr><td colspan="4" class="text-center text-muted py-3">Nessun referto disponibile.</td></tr>`;
        } else {
            refBody.innerHTML = referti.map(r => `
                <tr>
                    <td>#${r.id_prenotazione}</td>
                    <td>${r.data_emissione}</td>
                    <td>${r.descrizione_sintomi || "<em>Nessuno</em>"}</td>
                    <td>${r.diagnosi}</td>
                </tr>
            `).join("");
        }

        // 3. Catalogo Prestazioni + Select del form
        prestazioniCache = prestazioni;
        mediciCache = medici;

        const catBody = document.getElementById("catalogoBody");
        catBody.innerHTML = prestazioni.map(pr => `
            <tr>
                <td>${pr.nome_visita} <span class="badge bg-light text-dark border ms-1">${pr.specializzazione}</span></td>
                <td>€ ${Number(pr.costo_base).toFixed(2)}</td>
            </tr>
        `).join("");

        document.getElementById("selectPrestazione").innerHTML = prestazioni.map(pr =>
            `<option value="${pr.id_prestazione}">${pr.nome_visita} (€ ${Number(pr.costo_base).toFixed(2)})</option>`
        ).join("");

        aggiornaSelectMedici();

    } catch (err) {
        showAlert(`Errore nel caricamento dei dati: ${err.message}`);
    }
}

// Invio nuova prenotazione
document.getElementById("prenotazioneForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const oggi = new Date().toISOString().split("T")[0];

    const payload = {
        id_paziente: currentUser.id_account || currentUser.id_paziente,
        id_medico: Number(document.getElementById("selectMedico").value),
        id_prestazione: Number(document.getElementById("selectPrestazione").value),
        data_prenotazione: oggi,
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

const domani = new Date();
domani.setDate(domani.getDate() + 1);
document.getElementById("inputDataAppuntamento").setAttribute("min", domani.toISOString().split("T")[0]);

initDashboard();