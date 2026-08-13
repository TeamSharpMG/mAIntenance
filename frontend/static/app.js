// Utilitaires partagés entre toutes les pages (nav, fetch, rendu markdown-lite).

async function apiGet(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`GET ${url} -> ${r.status}`);
  return r.json();
}

async function apiPost(url, body) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  if (!r.ok) {
    const detail = await r.text();
    throw new Error(`POST ${url} -> ${r.status}: ${detail}`);
  }
  return r.json();
}

const CLASSE_PRIORITE = { critique: "badge-critique", haute: "badge-haute", moyenne: "badge-moyenne", basse: "badge-basse" };

function badgeHtml(texte, classe) {
  return `<span class="badge ${classe}">${escapeHtml(texte)}</span>`;
}

// Petit point coloré (remplace les émojis 🔴🟠🟡🟢 pour indiquer la priorité, rendu
// identique sur toutes les plateformes contrairement aux émojis).
function pointPrioriteHtml(priorite) {
  return `<span class="point point-${escapeHtml(priorite || "")}" aria-hidden="true"></span>`;
}

// --- Icônes SVG minimalistes (traits simples, sans dépendance externe) ---
const ICON_PATHS = {
  moniteur: '<rect x="3" y="4" width="18" height="12" rx="2"/><line x1="8" y1="20" x2="16" y2="20"/><line x1="12" y1="16" x2="12" y2="20"/>',
  message: '<path d="M4 4h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H9l-4 4v-4H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/>',
  ticket: '<path d="M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4V8z"/><line x1="12" y1="7" x2="12" y2="10"/><line x1="12" y1="14" x2="12" y2="17"/>',
  graphique: '<rect x="4" y="10" width="3.4" height="10" fill="currentColor" stroke="none"/><rect x="10.3" y="4" width="3.4" height="16" fill="currentColor" stroke="none"/><rect x="16.6" y="13" width="3.4" height="7" fill="currentColor" stroke="none"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  envoyer: '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4 20-7z"/>',
  alerte: '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
  coche: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.5 2.5L16 9"/>',
  croix: '<circle cx="12" cy="12" r="9"/><line x1="9" y1="9" x2="15" y2="15"/><line x1="15" y1="9" x2="9" y2="15"/>',
  recherche: '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.5" y2="16.5"/>',
  lecture: '<circle cx="12" cy="12" r="9"/><path d="M10 8.3v7.4a.5.5 0 0 0 .77.42l5.8-3.7a.5.5 0 0 0 0-.84l-5.8-3.7a.5.5 0 0 0-.77.42z" fill="currentColor" stroke="none"/>',
  presse_papier: '<rect x="6" y="4" width="12" height="16" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1"/><line x1="9" y1="11" x2="15" y2="11"/><line x1="9" y1="15" x2="15" y2="15"/>',
  utilisateur: '<circle cx="12" cy="8" r="4"/><path d="M4 20c0-4 4-6 8-6s8 2 8 6"/>',
  info: '<circle cx="12" cy="12" r="9"/><line x1="12" y1="11" x2="12" y2="16"/><circle cx="12" cy="7.6" r="0.6" fill="currentColor" stroke="none"/>',
  document: '<path d="M5 3h9l5 5v13H5z"/><line x1="8" y1="10" x2="16" y2="10"/><line x1="8" y1="14" x2="16" y2="14"/>',
};

function icone(nom, classe) {
  const contenu = ICON_PATHS[nom];
  if (!contenu) return "";
  return `<svg class="icone ${classe || ""}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${contenu}</svg>`;
}

function escapeHtml(txt) {
  const div = document.createElement("div");
  div.textContent = txt ?? "";
  return div.innerHTML;
}

// Rendu markdown minimal : **gras**, `code`, _italique_, lignes "- " -> liste, paragraphes.
function renduMarkdownLite(texte) {
  const lignes = (texte || "").split("\n");
  let html = "";
  let dansListe = false;
  for (const ligneBrute of lignes) {
    const ligne = ligneBrute.trim();
    if (ligne.startsWith("- ")) {
      if (!dansListe) { html += "<ul>"; dansListe = true; }
      html += `<li>${inlineMarkdown(ligne.slice(2))}</li>`;
      continue;
    }
    if (dansListe) { html += "</ul>"; dansListe = false; }
    if (ligne === "") continue;
    html += `<p>${inlineMarkdown(ligne)}</p>`;
  }
  if (dansListe) html += "</ul>";
  return html;
}

function inlineMarkdown(texte) {
  let s = escapeHtml(texte);
  s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/`(.+?)`/g, "<code>$1</code>");
  s = s.replace(/_(.+?)_/g, "<em>$1</em>");
  return s;
}

// Bandeau LLM (utilisé sur la page Assistant).
async function chargerBandeauLlm(elementId) {
  const el = document.getElementById(elementId);
  if (!el) return;
  try {
    const infos = await apiGet("/api/llm-info");
    if (infos.disponible) {
      el.innerHTML = `${icone("coche")} LLM actif : ${escapeHtml(infos.provider)} — ${escapeHtml(infos.chat_model)}`;
      el.classList.add("ok");
    } else {
      el.innerHTML = `${icone("info")} Aucun LLM joignable (${escapeHtml(infos.provider)}) — mode règles + RAG`;
      el.classList.add("ko");
    }
  } catch (e) {
    el.innerHTML = `${icone("alerte")} Impossible de vérifier le LLM`;
  }
}
