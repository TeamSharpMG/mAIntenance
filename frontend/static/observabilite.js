// Page Observabilité.

let traces = [];

function rendreMetriques() {
  const el = document.getElementById("metriques");
  const erreurs = traces.filter((t) => t.erreur).length;
  const latences = traces.map((t) => t.latence_ms).filter((v) => typeof v === "number");
  const moyenne = latences.length ? latences.reduce((a, b) => a + b, 0) / latences.length : null;
  el.innerHTML =
    `<div class="metrique"><div class="valeur">${traces.length}</div><div class="label">Traces enregistrées</div></div>` +
    `<div class="metrique"><div class="valeur">${erreurs}</div><div class="label">Erreurs</div></div>` +
    `<div class="metrique"><div class="valeur">${moyenne !== null ? moyenne.toFixed(0) : "N/A"}</div><div class="label">Latence moyenne (ms)</div></div>`;
}

function rendreBarresLatence() {
  const parEtape = {};
  for (const t of traces) {
    if (typeof t.latence_ms !== "number") continue;
    const cle = t.etape || "?";
    (parEtape[cle] = parEtape[cle] || []).push(t.latence_ms);
  }
  const moyennes = Object.entries(parEtape)
    .map(([etape, valeurs]) => [etape, valeurs.reduce((a, b) => a + b, 0) / valeurs.length])
    .sort((a, b) => b[1] - a[1]);
  const max = moyennes.length ? Math.max(...moyennes.map((m) => m[1])) : 1;

  const el = document.getElementById("barres-latence");
  el.innerHTML = moyennes
    .map(
      ([etape, valeur]) => `
      <div class="barre-ligne">
        <span class="barre-label">${escapeHtml(etape)}</span>
        <div class="barre-fond"><div class="barre-remplissage" style="width:${(valeur / max) * 100}%"></div></div>
        <span class="barre-valeur">${valeur.toFixed(0)} ms</span>
      </div>`
    )
    .join("");
}

function rendreTableTraces() {
  const tbody = document.querySelector("#table-traces tbody");
  const dernieres = traces.slice(-200);
  tbody.innerHTML = dernieres
    .map(
      (t) => `
      <tr>
        <td>${escapeHtml(t.trace_id || "")}</td>
        <td>${escapeHtml((t.horodatage || "").slice(0, 19).replace("T", " "))}</td>
        <td>${escapeHtml(t.etape || "")}</td>
        <td>${t.latence_ms ?? ""}</td>
        <td>${t.erreur ? `${icone("alerte")} ${escapeHtml(t.erreur)}` : ""}</td>
      </tr>`
    )
    .join("");
}

function remplirSelectTraces() {
  const idsUniques = [...new Set(traces.map((t) => t.trace_id))].reverse();
  const select = document.getElementById("select-trace");
  select.innerHTML =
    `<option value="">(aucune)</option>` + idsUniques.map((id) => `<option value="${escapeHtml(id)}">${escapeHtml(id)}</option>`).join("");
  select.addEventListener("change", () => afficherDetailTrace(select.value));
}

function afficherDetailTrace(traceId) {
  const el = document.getElementById("detail-trace");
  if (!traceId) {
    el.innerHTML = "";
    return;
  }
  const sousEnsemble = traces.filter((t) => t.trace_id === traceId);
  el.innerHTML = sousEnsemble
    .map(
      (t) => `
      <details style="margin-bottom:0.5rem">
        <summary>${escapeHtml(t.etape || "")} — ${t.latence_ms ?? "?"} ms</summary>
        <pre>${escapeHtml(JSON.stringify(t.donnees, null, 2))}</pre>
      </details>`
    )
    .join("");
}

async function charger() {
  traces = await apiGet("/api/observabilite?limite=1000");
  if (!traces.length) {
    document.querySelector(".page").innerHTML = `
      <h1>${icone("graphique", "icone-titre")} Observabilité</h1>
      <p>Aucune trace pour le moment. Soumettez un ticket depuis la page <a href="/">Assistant</a> pour générer des logs.</p>`;
    return;
  }
  rendreMetriques();
  rendreBarresLatence();
  rendreTableTraces();
  remplirSelectTraces();
}

charger();
