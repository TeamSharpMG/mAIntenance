"""Module RAG : ingestion de la base de connaissances, indexation et recherche par similarité.

Utilise les embeddings Ollama (nomic-embed-text) quand disponibles, avec repli automatique
sur une vectorisation TF-IDF locale (scikit-learn) si Ollama n'est pas accessible — afin que
la recherche documentaire fonctionne même sans LLM local installé.
"""
from __future__ import annotations

import json
import pickle
import re
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.config import KB_DIR, LOGS_DIR, RAG_MIN_SIMILARITY_EMBEDDINGS, RAG_MIN_SIMILARITY_TFIDF, RAG_TOP_K
from src.llm_client import OllamaError, embed, is_ollama_disponible
from src.models import SourceCitee

_CACHE_PATH = LOGS_DIR / "rag_index_cache.pkl"


@dataclass
class DocumentKB:
    id: str
    categorie: str
    titre: str
    contenu: str
    etapes: list[str]


_RE_ETAPE = re.compile(r"^(\d+)\.\s+(.*)$")


def _extraire_etapes(contenu: str) -> list[str]:
    """Extrait les étapes numérotées (1. 2. 3. ...) d'une procédure KB, en recollant
    les lignes de continuation indentées. Permet d'exposer le diagnostic/la résolution
    concrète de la fiche plutôt qu'une simple référence à la source."""
    etapes: list[str] = []
    courante: list[str] | None = None
    for ligne in contenu.splitlines():
        m = _RE_ETAPE.match(ligne)
        if m:
            if courante is not None:
                etapes.append(" ".join(courante).strip())
            courante = [m.group(2).strip()]
        elif courante is not None and ligne.startswith((" ", "\t")) and ligne.strip():
            courante.append(ligne.strip())
        elif courante is not None:
            etapes.append(" ".join(courante).strip())
            courante = None
    if courante is not None:
        etapes.append(" ".join(courante).strip())
    return etapes


def _parse_document(path) -> DocumentKB:
    texte = path.read_text(encoding="utf-8")
    front_matter = {}
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", texte, re.DOTALL)
    corps = texte
    if m:
        bloc, corps = m.group(1), m.group(2)
        for ligne in bloc.splitlines():
            if ":" in ligne:
                cle, val = ligne.split(":", 1)
                front_matter[cle.strip()] = val.strip()
    corps = corps.strip()
    return DocumentKB(
        id=front_matter.get("id", path.stem),
        categorie=front_matter.get("categorie", "autre"),
        titre=front_matter.get("titre", path.stem),
        contenu=corps,
        etapes=_extraire_etapes(corps),
    )


class IndexRAG:
    def __init__(self):
        self.documents: list[DocumentKB] = []
        self.embeddings: np.ndarray | None = None
        self.mode: str = "non_initialise"
        self._tfidf_vectorizer: TfidfVectorizer | None = None

    def ingerer(self) -> None:
        """Charge tous les documents du dossier knowledge_base et construit l'index."""
        self.documents = [_parse_document(p) for p in sorted(KB_DIR.glob("*.md"))]
        if not self.documents:
            self.mode = "vide"
            return

        if is_ollama_disponible():
            try:
                vecteurs = [embed(doc.contenu) for doc in self.documents]
                self.embeddings = np.array(vecteurs)
                self.mode = "ollama_embeddings"
                self._sauvegarder_cache()
                return
            except OllamaError:
                pass

        # Repli TF-IDF (fonctionne sans LLM)
        self._tfidf_vectorizer = TfidfVectorizer()
        matrice = self._tfidf_vectorizer.fit_transform([d.contenu for d in self.documents])
        self.embeddings = matrice.toarray()
        self.mode = "tfidf"

    def _sauvegarder_cache(self):
        with open(_CACHE_PATH, "wb") as f:
            pickle.dump({"documents": self.documents, "embeddings": self.embeddings, "mode": self.mode}, f)

    def rechercher(self, requete: str, top_k: int = RAG_TOP_K) -> tuple[list[SourceCitee], bool]:
        """Retourne les passages les plus pertinents + un booléen 'reponse_soutenue'."""
        if not self.documents or self.embeddings is None:
            return [], False

        if self.mode == "ollama_embeddings":
            try:
                vecteur_requete = np.array(embed(requete)).reshape(1, -1)
            except OllamaError:
                return [], False
            similarites = cosine_similarity(vecteur_requete, self.embeddings)[0]
        else:
            vecteur_requete = self._tfidf_vectorizer.transform([requete]).toarray()
            similarites = cosine_similarity(vecteur_requete, self.embeddings)[0]

        indices_tries = np.argsort(similarites)[::-1][:top_k]
        sources = []
        for i in indices_tries:
            score = float(similarites[i])
            if score <= 0:
                continue
            doc = self.documents[i]
            sources.append(
                SourceCitee(
                    id=doc.id,
                    titre=doc.titre,
                    extrait=doc.contenu[:300].replace("\n", " "),
                    score_similarite=round(score, 3),
                )
            )

        seuil = RAG_MIN_SIMILARITY_EMBEDDINGS if self.mode == "ollama_embeddings" else RAG_MIN_SIMILARITY_TFIDF
        reponse_soutenue = bool(sources) and sources[0].score_similarite >= seuil
        return sources, reponse_soutenue


    def obtenir_document(self, doc_id: str) -> DocumentKB | None:
        for doc in self.documents:
            if doc.id == doc_id:
                return doc
        return None


_index_global: IndexRAG | None = None


def get_index() -> IndexRAG:
    global _index_global
    if _index_global is None:
        _index_global = IndexRAG()
        _index_global.ingerer()
    return _index_global
