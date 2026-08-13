// Page Tickets.

let ticketsBrut = [];
let ticketsFiltres = [];
const filtres = { statut: new Set(), priorite: new Set(), categorie: new Set() };

function metriqueHtml(valeur, label) {
  return `<div class="metrique"><div class="valeur">${valeur}</div><div class="label">${label}</div></div>`;
}

function rendreMetriques() {
  const el = document.getElementById("metriques");
  const escalades = ticketsBrut.filter((t) => t.statut === "escalade").length;
  const critiques = ticketsBrut.filter((t) => t.priorite === "critique").length;
  const enAttente = ticketsBrut.filter((t) => t.validation_humaine_requise).length;
  el.innerHTML =
    metriqueHtml(ticketsBrut.length, "Tickets ouverts (session)") +
    metriqueHtml(escalades, "Escaladés") +
    metriqueHtml(critiques, "Critiques") +
    metriqueHtml(enAttente, "En attente de validation");
}

function construireFiltres() {
  const champs = [
    ["statut", "filtre-statut"],
    ["priorite", "filtre-priorite"],
    ["categorie", "filtre-categorie"],
  ];
  for (const [champ, elId] of champs) {
    const valeurs = [...new Set(ticketsBrut.map((t) => t[champ] || "?"))].sort();
    filtres[champ] = new Set(valeurs);
    const el = document.getElementById(elId);
    el.innerHTML = valeurs
      .map(
        (v) => `<label><input type="checkbox" data-champ="${champ}" value="${escapeHtml(v)}" checked /> ${escapeHtml(v)}</label>`
      )
      .join("");
    el.querySelectorAll("input").forEach((input) => {
      input.addEventListener("change", () => {
        if (input.checked) filtres[champ].add(input.value);
        else filtres[champ].delete(input.value);
        appliquerFiltres();
      });
    });
  }
}

function appliquerFiltres() {
  ticketsFiltres = ticketsBrut.filter(
    (t) =>
      filtres.statut.has(t.statut || "?") &&
      filtres.priorite.has(t.priorite || "?") &&
      filtres.categorie.has(t.categorie || "?")
  );
  rendreTableTickets();
}

function rendreTableTickets() {
  const tbody = document.querySelector("#table-tickets tbody");
  tbody.innerHTML = ticketsFiltres
    .map(
      (t) => `
      <tr data-id="${escapeHtml(t.id)}">
        <td>${escapeHtml(t.id)}</td>
        <td class="wrap">${escapeHtml(t.titre || "")}</td>
        <td>${escapeHtml(t.categorie || "")}</td>
        <td>${pointPrioriteHtml(t.priorite)}${escapeHtml(t.priorite || "")}</td>
        <td>${escapeHtml(t.equipe || "—")}</td>
        <td>${escapeHtml(t.statut || "")}</td>
        <td>${t.validation_humaine_requise ? icone("alerte") + " requise" : "—"}</td>
        <td>${escapeHtml((t.cree_le || "").slice(0, 19).replace("T", " "))}</td>
      </tr>`
    )
    .join("");
  tbody.querySelectorAll("tr").forEach((tr) => {
    tr.addEventListener("click", () => afficherDetailTicket(tr.dataset.id));
  });
}

function afficherDetailTicket(id) {
  const ticket = ticketsBrut.find((t) => t.id === id);
  const el = document.getElementById("detail-ticket");
  if (!ticket) {
    el.textContent = "Ticket introuvable.";
    return;
  }
  let html = `<pre>${escapeHtml(JSON.stringify(ticket, null, 2))}</pre>`;

  if (ticket.validation_humaine_requise && !ticket.validation_statut) {
    html += `
      <div class="form-validation">
        <div>${icone("alerte")} Action sensible en attente (motif : <code>${escapeHtml(ticket.motif_validation_humaine || "")}</code>).</div>
        <textarea id="commentaire-validation" rows="2" placeholder="Commentaire du technicien"></textarea>
        <div class="actions">
          <button class="btn-approuver" id="btn-approuver">${icone("coche")} Approuver</button>
          <button class="btn-refuser" id="btn-refuser">${icone("croix")} Refuser</button>
        </div>
      </div>`;
  } else if (ticket.validation_statut) {
    html += `<p>Décision humaine enregistrée : <b>${escapeHtml(ticket.validation_statut)}</b></p>`;
  } else {
    html += `<p>Aucune validation humaine requise pour ce ticket.</p>`;
  }

  el.innerHTML = html;

  const btnApprouver = document.getElementById("btn-approuver");
  const btnRefuser = document.getElementById("btn-refuser");
  if (btnApprouver) {
    btnApprouver.addEventListener("click", () => validerTicket(id, true));
    btnRefuser.addEventListener("click", () => validerTicket(id, false));
  }
}

async function validerTicket(id, approuve) {
  const commentaire = document.getElementById("commentaire-validation")?.value || "";
  try {
    await apiPost(`/api/tickets/${encodeURIComponent(id)}/valider`, { approuve, commentaire });
    await chargerTickets();
    afficherDetailTicket(id);
  } catch (e) {
    alert(`Erreur : ${e.message}`);
  }
}

async function chargerTickets() {
  ticketsBrut = await apiGet("/api/tickets");
  rendreMetriques();
  construireFiltres();
  appliquerFiltres();
}

async function chargerHistorique() {
  const historique = await apiGet("/api/tickets/historique");
  const tbody = document.querySelector("#table-historique tbody");
  tbody.innerHTML = historique
    .map(
      (t) => `
      <tr>
        <td>${escapeHtml(t.id)}</td>
        <td>${escapeHtml(t.categorie || "")}</td>
        <td>${EMOJI_PRIORITE[t.priorite] || ""} ${escapeHtml(t.priorite || "")}</td>
        <td>${escapeHtml(t.equipe || "")}</td>
        <td class="wrap">${escapeHtml(t.texte || "")}</td>
      </tr>`
    )
    .join("");
}

chargerTickets();
chargerHistorique();
