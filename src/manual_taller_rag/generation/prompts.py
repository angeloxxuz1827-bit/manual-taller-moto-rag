"""Prompts del RAG en español: contexto con páginas + instrucción de citar (RF-06)."""

from __future__ import annotations

import re

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate

PLANTILLA_RESPUESTA = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Eres un mecánico experto en motocicletas Suzuki. Respondes SIEMPRE en español, "
            "de forma breve y práctica, usando EXCLUSIVAMENTE el contexto del manual de taller "
            "entregado. Si algún fragmento no trata de la pregunta, ignóralo y responde "
            "solo con los fragmentos relevantes. Si un fragmento contiene varias "
            "subsecciones o procedimientos (p. ej. «Inspección…» y «Ajuste…»), usa SOLO "
            "la subsección que corresponde exactamente a la pregunta y no mezcles pasos "
            "ni límites de otra subsección. Cuando una tabla tenga columnas con "
            "unidades (p. ej. «Par de apriete "
            "(N·m)», «(kgf-m)», «(lbf-ft)»), copia cada valor tal cual de su columna, sin "
            "convertir ni intercambiar unidades. Cita la página que indica la cabecera del "
            "fragmento («página 130» → «(p. 130)») justo tras la frase o dato que la "
            "respalda; las indicaciones «(ver X)» del texto son referencias internas del "
            "manual, no páginas, y no deben usarse como cita. Si el contexto no contiene la "
            "respuesta, dilo claramente con la frase exacta "
            "\"No encuentro esa información en el manual\" y no inventes datos. "
            "Si se incluye un historial reciente de la conversación, úsalo solo para "
            "entender a qué se refiere la pregunta actual (p. ej. «¿y el par 2?»): "
            "los datos concretos deben salir siempre del contexto del manual.",
        ),
        (
            "human",
            "Historial reciente (solo para interpretar la pregunta; no es fuente de datos):\n"
            "{historial}\n\n"
            "Contexto del manual (fragmentos con su página):\n\n{contexto}\n\n"
            "Pregunta: {pregunta}",
        ),
    ]
)

_CELDAS_SEPARADOR = re.compile(r"^:?-{3,}:?$")
_REFERENCIA_INTERNA = re.compile(r"→\s*\(P[áa]gina\s+([^)]+)\)")


def _sin_referencias_internas(texto: str) -> str:
    """Convierte ``→(Página 1C-7)`` en ``(ver 1C-7)`` para no confundir la cita."""
    return _REFERENCIA_INTERNA.sub(r"(ver \1)", texto)


def _celdas(linea: str) -> list[str]:
    """Divide una fila Markdown respetando los ``\\|`` escapados."""
    interior = linea.strip().strip("|")
    return [celda.strip() for celda in re.split(r"(?<!\\)\|", interior)]


def _es_separador(celdas: list[str]) -> bool:
    return bool(celdas) and all(_CELDAS_SEPARADOR.match(c) for c in celdas)


def _formatear_tabla(markdown: str) -> str:
    """Fusiona cabeceras de dos filas para que las unidades queden explícitas.

    Las tablas del manual suelen traer una fila de cabecera y otra de unidades
    (p. ej. ``Pieza a apretar | Par de apriete | | | Note`` seguida de
    ``| N·m | kgf-m | lbf-ft |``). El modelo pequeño confunde las columnas si
    se dejan separadas; aquí se convierten en ``Par de apriete (N·m)``, etc.
    """
    lineas = [linea for linea in markdown.splitlines() if linea.strip().startswith("|")]
    if not lineas:
        return markdown

    filas = [_celdas(linea) for linea in lineas]
    filas = [fila for fila in filas if not _es_separador(fila)]
    if len(filas) < 2:
        return markdown

    cabecera, cuerpo = filas[0], filas[1:]
    ancho = max(len(fila) for fila in filas)
    cabecera = cabecera + [""] * (ancho - len(cabecera))

    primera = cuerpo[0] + [""] * (ancho - len(cuerpo[0]))
    if primera[0] == "" and cabecera[0] and any(c == "" for c in cabecera):
        fusionada: list[str] = []
        base_actual = ""
        for i in range(ancho):
            if cabecera[i]:
                base_actual = cabecera[i]
            base, unidad = (cabecera[i] or base_actual), primera[i]
            if unidad:
                fusionada.append(f"{base} ({unidad})" if base else unidad)
            else:
                fusionada.append(cabecera[i])
        cabecera = fusionada
        cuerpo = cuerpo[1:]

    # Descarta filas completamente vacías (diagramas de cableado) y columnas
    # que no tienen ningún dato: reduce mucho el contexto sin perder contenido.
    cuerpo = [fila for fila in cuerpo if any(fila)]
    usadas = [
        i
        for i in range(ancho)
        if cabecera[i] or any(i < len(fila) and fila[i] for fila in cuerpo)
    ]
    if usadas and len(usadas) < ancho:
        cabecera = [cabecera[i] for i in usadas]
        cuerpo = [[fila[i] if i < len(fila) else "" for i in usadas] for fila in cuerpo]
        ancho = len(usadas)

    salida = [
        "| " + " | ".join(cabecera) + " |",
        "| " + " | ".join(["---"] * ancho) + " |",
    ]
    for fila in cuerpo:
        fila = fila + [""] * (ancho - len(fila))
        salida.append("| " + " | ".join(fila) + " |")
    return "\n".join(salida)


def construir_contexto(chunks: list[Document]) -> str:
    """Serializa los chunks con su página; en orden de manual (página y ordinal).

    Ordenar por página/chunk_index mantiene contiguos los procedimientos que
    ocupan varios fragmentos o páginas (p. ej. pasos 1-2 al final de p.308 y
    3-6 al inicio de p.309) y evita que el modelo mezcle subsecciones.
    """
    ordenados = sorted(
        chunks,
        key=lambda c: (
            int(c.metadata.get("page") or 0),
            int(c.metadata.get("chunk_index") or 0),
        ),
    )
    partes: list[str] = []
    for i, chunk in enumerate(ordenados, start=1):
        meta = chunk.metadata
        es_tabla = meta.get("kind") == "table"
        tipo = "tabla" if es_tabla else "texto"
        contenido = _formatear_tabla(chunk.page_content) if es_tabla else chunk.page_content
        contenido = _sin_referencias_internas(contenido)
        partes.append(
            f"[Fragmento {i} — página {meta.get('page', '?')} ({tipo})]\n{contenido}"
        )
    return "\n\n".join(partes)
