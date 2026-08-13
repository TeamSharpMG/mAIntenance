// Page Assistant (chat).

const etat = {
  messages: [], // {role: "user"|"assistant", content: string}
  conversationTexte: "",
  decisionCourante: null,
  ticketIdCourant: null,
};

const elMessages = document.getElementById("messages");
const elForm = document.getElementById("form-composer");
const elInput = document.getElementById("input-message");
const elBtnEnvoyer = document.getElementById("btn-envoyer");
const elUtilisateurId = document.getElementById("input-utilisateur-id");
const elListeExemples = document.getElementById("liste-exemples");
const elPanneauContenu = document.getElementById("panneau-contenu");

function reinitialiserConversation() {
  etat.messages = [];
  etat.conversationTexte = "";
  etat.decisionCourante = null;
  etat.ticketIdCourant = null;
  rendreMessages();
  rendrePanneau();
}

function rendreMessages() {
  if (etat.messages.length === 0) {
    elMessages.innerHTML = `
      <div class="message-vide">
        <h1>Décrivez votre problème informatique</h1>
        <p>L'assistant analyse, diagnostique et vous guide — comme un technicien de niveau 1.</p>
      </div>`;
    return;
  }
  elMessages.innerHTML = etat.messages
    .map((msg) => {
      const avatar = icone(msg.role === "user" ? "utilisateur" : "moniteur", "icone-lg");
      const contenu = msg.chargement
        ? `<span class="chargement">${escapeHtml(msg.content)}</span>`
        : renduMarkdownLite(msg.content);
      return `
        <div class="message-row ${msg.role}">
          <div class="avatar">${avatar}</div>
          <div class="bulle">${contenu}</div>
        </div>`;
    })
    .join("");
  elMessages.scrollTop = elMessages.scrollHeight;
}

function rendrePanneau() {
  const decision = etat.decisionCourante;
  if (!decision) {
    elPanneauContenu.innerHTML = "Aucun ticket en cours. Démarrez la conversation, ou lancez un scénario de démonstration.";
    return;
  }
  const classe = CLASSE_PRIORITE[decision.priorite] || "badge-info";
  let html = "";
  html += badgeHtml(decision.categorie, "badge-info");
  html += `<span class="badge ${classe}">${pointPrioriteHtml(decision.priorite)}${escapeHtml(decision.priorite)}</span>`;
  html += badgeHtml(`confiance ${Math.round((decision.confiance || 0) * 100)}%`, "badge-info");
  html += `<div style="margin-top:0.6rem"><b>Action :</b> ${escapeHtml((decision.action || "").toUpperCase())}<br>`;
  html += `<b>Équipe :</b> ${escapeHtml(decision.equipe || "—")}<br>`;
  html += `<b>Ticket :</b> ${escapeHtml(etat.ticketIdCourant || "(pas encore créé)")}</div>`;

  if (decision.validation_humaine_requise) {
    html += `<div style="margin-top:0.5rem"><span class="badge badge-alerte">${icone("alerte")} Validation humaine requise</span></div>`;
  }
  if (decision.incertain) {
    html += `<div style="margin-top:0.3rem"><span class="badge badge-alerte">${icone("recherche")} Réponse incertaine</span></div>`;
  }
  if (decision.informations_manquantes && decision.informations_manquantes.length) {
    html += `<div style="margin-top:0.6rem"><b>Informations manquantes :</b> ${decision.informations_manquantes
      .map((i) => `<code>${escapeHtml(i)}</code>`)
      .join(", ")}</div>`;
  }

  html += `<details><summary>JSON structuré</summary><pre>${escapeHtml(JSON.stringify(decision, null, 2))}</pre></details>`;

  elPanneauContenu.innerHTML = html;
}

async function envoyerMessage(texte) {
  if (!texte || !texte.trim()) return;

  etat.messages.push({ role: "user", content: texte });
  const indexChargement = etat.messages.length;
  etat.messages.push({ role: "assistant", content: "Analyse en cours…", chargement: true });
  rendreMessages();

  elBtnEnvoyer.disabled = true;
  try {
    const reponse = await apiPost("/api/chat", {
      conversation_texte: etat.conversationTexte,
      message: texte,
      utilisateur_id: elUtilisateurId.value.trim() || null,
    });
    etat.conversationTexte = reponse.conversation_texte;
    etat.decisionCourante = reponse.decision;
    if (reponse.ticket_id) etat.ticketIdCourant = reponse.ticket_id;
    etat.messages[indexChargement] = { role: "assistant", content: reponse.reponse };
  } catch (e) {
    etat.messages[indexChargement] = {
      role: "assistant",
      content: `⚠️ Erreur lors de l'appel à l'assistant : ${e.message}`,
    };
  }
  elBtnEnvoyer.disabled = false;
  rendreMessages();
  rendrePanneau();
}

elForm.addEventListener("submit", (evt) => {
  evt.preventDefault();
  const texte = elInput.value;
  elInput.value = "";
  elInput.style.height = "auto";
  envoyerMessage(texte);
});

elInput.addEventListener("keydown", (evt) => {
  if (evt.key === "Enter" && !evt.shiftKey) {
    evt.preventDefault();
    elForm.requestSubmit();
  }
});

elInput.addEventListener("input", () => {
  elInput.style.height = "auto";
  elInput.style.height = Math.min(elInput.scrollHeight, 200) + "px";
});

document.getElementById("btn-nouvelle-conversation").addEventListener("click", reinitialiserConversation);

async function chargerExemples() {
  try {
    const exemples = await apiGet("/api/exemples");
    elListeExemples.innerHTML = "";
    for (const [nom, texte] of Object.entries(exemples)) {
      const btn = document.createElement("button");
      btn.className = "btn btn-block";
      btn.textContent = nom;
      btn.addEventListener("click", () => envoyerMessage(texte));
      elListeExemples.appendChild(btn);
    }
  } catch (e) {
    elListeExemples.textContent = "Impossible de charger les scénarios.";
  }
}

chargerBandeauLlm("llm-badge");
chargerExemples();
rendreMessages();
rendrePanneau();
