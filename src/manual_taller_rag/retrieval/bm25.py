"""Búsqueda léxica BM25 en Python puro para el retrieval híbrido.

- Tokenizador para español: minúsculas, sin acentos, tokens alfanuméricos y
  lista corta de stopwords. Conserva códigos cortos (``C13``, ``P0105``,
  ``HO2``), que es justo lo que la búsqueda vectorial pierde.
- Índice en memoria; sin dependencias externas.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

_TOKEN = re.compile(r"[a-z0-9]+")

# Stopwords básicas en español (sin acentos: el texto ya viene normalizado).
_STOPWORDS = frozenset(
    """
    a al algo algun alguna algunas alguno algunos ante bajo con contra cual cuales
    cuando de del desde donde dos el ella ellas ellos en entre era eran es esa
    esas ese eso esos esta estas este esto estos fue fueron ha han hay la las le
    les lo los mas me mi mis mucho muy no nos o os otra otro para pero poco por
    porque que quien se ser si sin sobre son su sus te tiene tienen todo tu tus
    un una unas uno unos y ya
    """.split()
)


def normalizar_texto(texto: str) -> str:
    """Minúsculas y sin diacríticos (``Bujía`` → ``bujia``)."""
    descompuesto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def tokenizar(texto: str) -> list[str]:
    """Devuelve tokens normalizados sin stopwords."""
    return [
        token
        for token in _TOKEN.findall(normalizar_texto(texto))
        if token not in _STOPWORDS
    ]


class BM25Index:
    """Índice BM25 (Okapi) sobre una lista de documentos identificados por id."""

    def __init__(
        self,
        ids: list[str],
        documentos: list[str],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        if len(ids) != len(documentos):
            raise ValueError("ids y documentos deben tener la misma longitud")
        self._ids = list(ids)
        self._k1 = k1
        self._b = b
        self._freqs: list[Counter[str]] = []
        self._lens: list[int] = []
        df: Counter[str] = Counter()

        for documento in documentos:
            tokens = tokenizar(documento)
            frecuencias = Counter(tokens)
            self._freqs.append(frecuencias)
            self._lens.append(len(tokens))
            df.update(frecuencias.keys())

        self._n = len(self._ids)
        self._avgdl = (sum(self._lens) / self._n) if self._n else 0.0
        self._idf = {
            termino: math.log(1 + (self._n - freq + 0.5) / (freq + 0.5))
            for termino, freq in df.items()
        }

    def __len__(self) -> int:
        return self._n

    def search(self, consulta: str, k: int = 20) -> list[tuple[str, float]]:
        """Devuelve ``(id, puntuación)`` de los ``k`` mejores, mayor a menor."""
        tokens = tokenizar(consulta)
        if not tokens or self._n == 0:
            return []

        terminos = Counter(tokens)
        puntuaciones: list[tuple[str, float]] = []
        for doc_id, frecuencias, longitud in zip(self._ids, self._freqs, self._lens):
            score = 0.0
            for termino, veces_consulta in terminos.items():
                f = frecuencias.get(termino, 0)
                if not f:
                    continue
                idf = self._idf.get(termino, 0.0)
                denom = f + self._k1 * (
                    1 - self._b + self._b * (longitud / self._avgdl if self._avgdl else 0.0)
                )
                score += veces_consulta * idf * (f * (self._k1 + 1) / denom)
            if score > 0:
                puntuaciones.append((doc_id, score))

        puntuaciones.sort(key=lambda par: (-par[1], par[0]))
        return puntuaciones[:k]
