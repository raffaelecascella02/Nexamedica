const API_BASE_URL = "http://127.0.0.1:8000";

const alertBox = document.getElementById("alertBox");
const loginForm = document.getElementById("loginForm");
const registerForm = document.getElementById("registerForm");

// La data di nascita non può essere futura: limite impostato a oggi, in ora locale
const oggi = new Date();
document.getElementById("regDataNascita").setAttribute(
    "max", `${oggi.getFullYear()}-${String(oggi.getMonth() + 1).padStart(2, "0")}-${String(oggi.getDate()).padStart(2, "0")}`
);

function showAlert(message, type = "danger") {
    alertBox.textContent = message;
    alertBox.className = `alert alert-${type}`;
}

function hideAlert() {
    alertBox.className = "alert d-none";
}

// Se c'è già un token valido, reindirizza subito alla dashboard
if (localStorage.getItem("access_token")) {
    window.location.href = "dashboard.html";
}

// LOGIN (OAuth2PasswordRequestForm richiede form-urlencoded con campi username e password)
loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideAlert();

    const email = document.getElementById("loginEmail").value.trim();
    const password = document.getElementById("loginPassword").value;

    const formData = new URLSearchParams();
    formData.append("username", email);
    formData.append("password", password);

    try {
        const response = await fetch(`${API_BASE_URL}/login`, {
            method: "POST",
            headers: { "Content-Type": "application/x-www-form-urlencoded" },
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            showAlert(data.detail || "Credenziali non valide.");
            return;
        }

        localStorage.setItem("access_token", data.access_token);
        window.location.href = "dashboard.html";
    } catch (err) {
        showAlert("Impossibile contattare il server. Verifica che Uvicorn sia avviato.");
    }
});

// REGISTRAZIONE PAZIENTE (POST /pazienti/)
registerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideAlert();

    const payload = {
        email: document.getElementById("regEmail").value.trim(),
        ruolo: "paziente",
        nome: document.getElementById("regNome").value.trim(),
        cognome: document.getElementById("regCognome").value.trim(),
        sesso: document.getElementById("regSesso").value,
        data_nascita: document.getElementById("regDataNascita").value,
        codice_fiscale: document.getElementById("regCF").value.trim().toUpperCase(),
        indirizzo_residenza: document.getElementById("regResidenza").value.trim(),
        indirizzo_domicilio: document.getElementById("regDomicilio").value.trim(),
        recapito_telefonico: document.getElementById("regTelefono").value.trim(),
        password: document.getElementById("regPassword").value
    };

    try {
        const response = await fetch(`${API_BASE_URL}/pazienti/`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        const data = await response.json();

        if (!response.ok) {
            const msg = Array.isArray(data.detail)
                ? data.detail[0].msg.replace(/^Value error, /, "")
                : (data.detail || "Errore durante la registrazione.");
            showAlert(msg);
            return;
        }

        showAlert("Registrazione completata! Ora puoi accedere con le tue credenziali.", "success");
        registerForm.reset();
        document.getElementById("login-tab").click();
    } catch (err) {
        showAlert("Impossibile contattare il server. Verifica che Uvicorn sia avviato.");
    }
});