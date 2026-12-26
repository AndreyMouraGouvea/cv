#!/usr/bin/env python3
"""Extrai o CV em PDF (ou um texto alternativo) e gera ``data/cv.json`` estruturado.

O parser foi desenhado para o CV oficial em PT-BR, mas evita depender de
posições fixas: ele reconhece os cabeçalhos de seção, bullets e padrões de
contato. Se algum campo essencial não for encontrado, o script termina com
erro e preserva o ``data/cv.json`` existente.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:  # execução como `python scripts/sync_cv.py`
    from common import (
        BASE_DIR,
        DEFAULT_CV_JSON,
        DEFAULT_CV_JSON_EN,
        DEFAULT_CV_PDF,
        DEFAULT_CV_PDF_EN,
        DataError,
        collapse_ws,
        display_path,
        read_json,
        slugify,
        strip_accents,
        write_json_atomic,
    )
except ImportError:  # pragma: no cover - import como pacote em testes externos
    from scripts.common import (  # type: ignore[no-redef]
        BASE_DIR,
        DEFAULT_CV_JSON,
        DEFAULT_CV_JSON_EN,
        DEFAULT_CV_PDF,
        DEFAULT_CV_PDF_EN,
        DataError,
        collapse_ws,
        display_path,
        read_json,
        slugify,
        strip_accents,
        write_json_atomic,
    )


class CvParseError(DataError):
    """O texto do CV não pôde ser interpretado com segurança."""


SECTION_HEADERS: list[tuple[str, str]] = [
    ("summary", "Resumo profissional"),
    ("experience", "Experiência profissional"),
    ("projects", "Projetos e liderança"),
    ("education", "Formação acadêmica"),
    ("skills", "Competências técnicas"),
    ("courses_languages", "Cursos e idiomas"),
]

SECTION_HEADERS_EN: list[tuple[str, str]] = [
    ("summary", "Professional Summary"),
    ("experience", "Professional Experience"),
    ("projects", "Projects and Leadership"),
    ("education", "Education"),
    ("skills", "Technical Skills"),
    ("courses_languages", "Training and Languages"),
]

SECTION_HEADERS_BY_LANG: dict[str, list[tuple[str, str]]] = {
    "pt": SECTION_HEADERS,
    "en": SECTION_HEADERS_EN,
}
SECTION_TITLES_BY_LANG: dict[str, dict[str, str]] = {
    lang: dict(headers) for lang, headers in SECTION_HEADERS_BY_LANG.items()
}

BULLET_RE = re.compile(r"^\s*(?:[·•●▪◦‣*]|[-–—](?=\s))\s*(?P<text>.*)$")
EXPERIENCE_HEADER_RE = re.compile(
    r"^(?P<role>.+?)\s+[—–-]\s+(?P<company>.+?)\s*\|\s*(?P<period>.+?)\s*$"
)
EDUCATION_HEADER_RE = re.compile(
    r"^(?P<degree>.+?)\s+[—–-]\s+(?P<institution>.+?)\s*\|\s*(?P<period>.+?)\s*$"
)
# Cabeçalho de formação cujo período quebrou para a linha seguinte ("... |").
EDUCATION_HEADER_OPEN_RE = re.compile(
    r"^.+?\s+[—–-]\s+.+\|\s*$"
)
PROJECT_TITLE_RE = re.compile(r"^(?P<title>[^:]{2,110}):\s*(?P<description>.+)$")
PROJECT_YEAR_LINE_RE = re.compile(
    r"^[A-ZÀ-Ý][^:]{1,90}\(\s*(?:19|20)\d{2}(?:\s*[–—-]\s*(?:19|20)?\d{2,4})?[^)]*\)\s*:"
)
URL_RE = re.compile(
    r"(?P<url>(?:https?://|www\.)[^\s]+|(?:github\.com|linkedin\.com)/[^\s]+)",
    re.IGNORECASE,
)
TIME_EXPR_RE = re.compile(
    r"\b(?P<qty>um|uma|\d+)\s*(?P<unit>horas?|h|minutos?|min|m[êe]s(?:es)?|dias?)"
    r"(?P<daily>\s+di[áa]ri[ao]s?)?\b",
    re.IGNORECASE,
)
TIME_EXPR_RE_EN = re.compile(
    r"\b(?P<qty>one|a|an|\d+)(?:\s+full)?[\s-]+"
    r"(?P<unit>hours?|h|minutes?|min|months?|days?)"
    r"(?P<daily>\s+(?:of\s+)?(?:daily|per\s+day))?\b",
    re.IGNORECASE,
)


def _norm_key(text: str) -> str:
    return strip_accents(collapse_ws(text)).lower().rstrip(":")


def extract_pdf_text(pdf_path: Path) -> tuple[str, int]:
    """Extrai o texto do PDF usando pypdf.

    O CV oficial é gerado com um PDF cujos espaços entre palavras são feitos
    por ajustes de kerning (TJ) em vez do glifo de espaço. O parâmetro
    ``space_width`` do pypdf faz esses vãos serem reconhecidos como espaços.
    """
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependência deve estar instalada
        raise CvParseError(
            "Dependência 'pypdf' não instalada. Rode: pip install -r requirements.txt"
        ) from exc

    try:
        reader = PdfReader(str(pdf_path))
    except FileNotFoundError as exc:
        raise CvParseError(f"PDF do CV não encontrado: {pdf_path}") from exc
    except Exception as exc:  # PDF corrompido ou protegido
        raise CvParseError(f"Não foi possível abrir o PDF do CV ({pdf_path}): {exc}") from exc

    if not reader.pages:
        raise CvParseError(f"O PDF do CV não tem páginas: {pdf_path}")

    chunks: list[str] = []
    try:
        for page in reader.pages:
            text = page.extract_text(space_width=100)
            if not text or not text.strip():
                text = page.extract_text() or ""
            chunks.append(text)
    except Exception as exc:
        raise CvParseError(f"Falha ao extrair texto do PDF do CV: {exc}") from exc

    raw = "\n".join(chunks)
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    if not raw.strip():
        raise CvParseError("O PDF do CV não contém texto extraível (pode ser só imagem).")
    return raw, len(reader.pages)


def detect_cv_lang(text: str) -> str:
    """Detecta o idioma do CV pelos títulos de seção (PT-BR ou EN)."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    scores = {"pt": 0, "en": 0}
    for raw_line in lines:
        if not collapse_ws(raw_line):
            continue
        key = _norm_key(raw_line)
        for lang, headers in SECTION_HEADERS_BY_LANG.items():
            if key in {_norm_key(title) for _, title in headers}:
                scores[lang] += 1
    if scores["en"] > scores["pt"]:
        return "en"
    if scores["pt"] > 0:
        return "pt"
    # Sem cabeçalhos reconhecidos: mantém PT como padrão para a mensagem de erro.
    return "pt"


def _resolve_lang(text: str, lang: str | None) -> str:
    if lang is None or lang == "auto":
        return detect_cv_lang(text)
    if lang not in SECTION_HEADERS_BY_LANG:
        raise CvParseError(f"Idioma de CV não suportado: {lang}.")
    return lang


def _split_sections(
    text: str, lang: str = "pt"
) -> tuple[list[str], dict[str, list[str]]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    headers = SECTION_HEADERS_BY_LANG.get(lang, SECTION_HEADERS)
    header_lookup = {_norm_key(title): key for key, title in headers}
    titles = dict(headers)
    sections: dict[str, list[str]] = {}
    header_lines: list[str] = []
    current: str | None = None

    for raw_line in lines:
        line = raw_line.replace("\u00a0", " ").rstrip()
        key = header_lookup.get(_norm_key(line)) if collapse_ws(line) else None
        if key is not None:
            if key in sections:
                raise CvParseError(f"Seção duplicada no CV: '{titles[key]}'.")
            current = key
            sections[key] = []
            continue
        if current is None:
            header_lines.append(line)
        else:
            sections[current].append(line)

    missing = [title for key, title in headers if key not in sections]
    if missing:
        label = "EN" if lang == "en" else "PT-BR"
        raise CvParseError(
            f"Seções obrigatórias não encontradas no CV ({label}): " + ", ".join(missing) + "."
        )
    return header_lines, sections


def _non_empty(lines: list[str]) -> list[str]:
    return [line.strip() for line in lines if line.strip()]


def _join_lines(lines: list[str]) -> str:
    return collapse_ws(" ".join(part.strip() for part in lines if part.strip()))


def _split_list(text: str) -> list[str]:
    """Divide uma lista por vírgulas e por " e "/" and " de nível superior.

    Parênteses são respeitados para não quebrar itens como
    "Dashboards com Python (Streamlit e Dash)". As conjunções só separam
    quando o próximo item começa com maiúscula (ex.: "Power BI e Power Apps",
    "Power BI, and Power Apps"); assim expressões como "operational and
    regulatory reporting" permanecem inteiras.
    """
    text = collapse_ws(text)
    items: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
            buf.append(ch)
            i += 1
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
            i += 1
        elif ch == "," and depth == 0:
            items.append("".join(buf))
            buf = []
            i += 1
            # Ignora a conjunção que pode seguir a vírgula ("... , and X").
            rest = text[i:]
            conj = re.match(r"\s+(?:and|e)\s+", rest, re.IGNORECASE)
            if conj:
                i += conj.end()
        elif (
            ch == " "
            and depth == 0
            and (
                text[i + 1 : i + 3] == "e "
                and i + 3 < len(text)
                and text[i + 3].isupper()
                or text[i + 1 : i + 5].lower() == "and "
                and i + 5 < len(text)
                and text[i + 5].isupper()
            )
        ):
            items.append("".join(buf))
            buf = []
            i += 4 if text[i + 1 : i + 4].lower() == "and" else 3
        else:
            buf.append(ch)
            i += 1
    items.append("".join(buf))

    cleaned: list[str] = []
    for item in items:
        item = collapse_ws(item)
        item = re.sub(r"^(?:and|e)\s+", "", item, flags=re.IGNORECASE)
        item = item.strip(" ;.")
        if item:
            cleaned.append(item)
    return cleaned


def _parse_contact(header_lines: list[str]) -> tuple[str, str, list[str], dict[str, Any]]:
    lines = _non_empty(header_lines)
    if len(lines) < 2:
        raise CvParseError(
            "Cabeçalho do CV incompleto: esperava nome, headline e linhas de contato."
        )
    name = collapse_ws(lines[0])
    headline = collapse_ws(lines[1])
    headline_parts = [collapse_ws(part) for part in headline.split("|") if part.strip()]
    if not name:
        raise CvParseError("Nome não encontrado no cabeçalho do CV.")
    if not headline_parts:
        raise CvParseError("Headline/título profissional não encontrado no CV.")

    contact_blob = "\n".join(lines[2:])

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", contact_blob)
    if not email_match:
        raise CvParseError("E-mail de contato não encontrado no CV.")
    email = email_match.group(0)

    phone_match = re.search(r"\+\d[\d\s().-]{7,}\d", contact_blob)
    if not phone_match:
        phone_match = re.search(r"\(?\d{2}\)?\s?\d{4,5}[-\s]?\d{3,5}", contact_blob)
    if not phone_match:
        raise CvParseError("Telefone de contato não encontrado no CV.")
    phone = collapse_ws(phone_match.group(0))
    phone_digits = re.sub(r"\D", "", phone)
    if phone.startswith("+"):
        phone_href = "+" + phone_digits
    elif phone_digits.startswith("55"):
        phone_href = "+" + phone_digits
    else:
        phone_href = phone_digits

    linkedin_match = re.search(
        r"(?P<raw>(?:https?://)?(?:www\.)?linkedin\.com/in/[^\s|]+)",
        contact_blob,
        re.IGNORECASE,
    )
    if not linkedin_match:
        raise CvParseError("Link do LinkedIn não encontrado no CV.")
    from urllib.parse import quote, unquote

    linkedin_raw = linkedin_match.group("raw").rstrip("/.,;")
    linkedin_display = re.sub(r"^https?://(www\.)?", "", linkedin_raw, flags=re.IGNORECASE).rstrip("/")
    if "/in/" not in linkedin_raw.lower():
        raise CvParseError("Link do LinkedIn em formato inesperado no CV.")
    linkedin_path = unquote(linkedin_raw.split("/in/", 1)[1])
    linkedin_url = "https://www.linkedin.com/in/" + quote(linkedin_path, safe="-._~") + "/"

    github_match = re.search(
        r"(?P<raw>(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.-]+)",
        contact_blob,
        re.IGNORECASE,
    )
    if not github_match:
        raise CvParseError("Link do GitHub não encontrado no CV.")
    github_raw = github_match.group("raw").rstrip("/.,;")
    github_display = re.sub(r"^https?://(www\.)?", "", github_raw, flags=re.IGNORECASE).rstrip("/")
    github_url = "https://" + github_display

    # Localização: o segmento do cabeçalho que não é telefone/e-mail/rede e tem vírgula.
    location_raw = ""
    for line in lines[2:]:
        for segment in line.split("|"):
            seg = collapse_ws(segment)
            if (
                seg
                and "," in seg
                and "@" not in seg
                and "linkedin" not in seg.lower()
                and "github" not in seg.lower()
                and not re.search(r"\d{4,}", seg)
            ):
                location_raw = seg
                break
        if location_raw:
            break
    if not location_raw:
        raise CvParseError("Localização não encontrada no cabeçalho do CV.")
    location_parts = [collapse_ws(part) for part in location_raw.split(",") if part.strip()]
    city = location_parts[0] if location_parts else location_raw
    state = location_parts[1] if len(location_parts) > 1 else ""
    country = ", ".join(location_parts[2:]) if len(location_parts) > 2 else ""
    location = {
        "full": location_raw,
        "city": city,
        "state": state,
        "country": country,
        "short": ", ".join(part for part in (city, state) if part) or city,
    }

    contact = {
        "email": email,
        "phone": phone,
        "phone_href": "tel:" + phone_href,
        "linkedin": linkedin_url,
        "linkedin_display": linkedin_display,
        "github": github_url,
        "github_display": github_display,
    }
    return name, headline, headline_parts, {
        "contact": contact,
        "location": location,
    }


def _parse_period(period: str) -> dict[str, Any]:
    raw = collapse_ws(period)
    match = re.match(r"^(?P<start>.+?)\s*[–—-]\s*(?P<end>.+)$", raw)
    start = end = ""
    if match:
        start = collapse_ws(match.group("start"))
        end = collapse_ws(match.group("end"))
    elif raw:
        start = raw
    current = bool(
        re.search(r"\b(atual|presente|hoje|present|current|now|ongoing)\b", end, re.IGNORECASE)
    )
    note_match = re.search(r"\(([^)]+)\)", end)
    note = collapse_ws(note_match.group(1)) if note_match else ""
    return {"period": raw, "start": start, "end": end, "current": current, "note": note}


def _parse_experience(lines: list[str]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def finalize() -> None:
        nonlocal current
        if current is None:
            return
        if not current["bullets"]:
            raise CvParseError(
                f"Experiência sem bullets: {current['role']} — {current['company']}."
            )
        entries.append(current)

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        header_match = EXPERIENCE_HEADER_RE.match(line)
        if header_match and not BULLET_RE.match(line):
            finalize()
            current = {
                "role": collapse_ws(header_match.group("role")),
                "company": collapse_ws(header_match.group("company")),
                "period": collapse_ws(header_match.group("period")),
                "bullets": [],
            }
            continue
        bullet_match = BULLET_RE.match(line)
        if bullet_match:
            if current is None:
                raise CvParseError(f"Bullet encontrado antes de uma experiência: '{line}'.")
            text = collapse_ws(bullet_match.group("text"))
            if text:
                current["bullets"].append(text)
            continue
        if current is None:
            raise CvParseError(
                "Linha inesperada em 'Experiência profissional': " + line[:90]
            )
        if not current["bullets"]:
            raise CvParseError(
                "Linha de continuação encontrada antes do primeiro bullet em "
                f"'{current['role']}'."
            )
        current["bullets"][-1] = collapse_ws(current["bullets"][-1] + " " + line)

    finalize()
    if not entries:
        raise CvParseError("Nenhuma experiência profissional encontrada no CV.")

    for entry in entries:
        entry.update(_parse_period(entry.pop("period")))
        entry["id"] = slugify(f"{entry['role']} {entry['company']} {entry['start']}")
    return entries


def _parse_projects(lines: list[str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        bullet_match = BULLET_RE.match(line)
        if bullet_match:
            current = {"raw": collapse_ws(bullet_match.group("text"))}
            items.append(current)
            continue
        if current is None:
            if PROJECT_YEAR_LINE_RE.match(line):
                current = {"raw": collapse_ws(line)}
                items.append(current)
                continue
            raise CvParseError(
                "Linha inesperada antes do primeiro item em 'Projetos e liderança': "
                + line[:90]
            )
        # O CV atual tem um item (CAART) sem o marcador de bullet, apenas
        # recuado e iniciado por "Título (ano):". Tratamos isso como novo item.
        if PROJECT_YEAR_LINE_RE.match(line):
            current = {"raw": collapse_ws(line)}
            items.append(current)
        else:
            current["raw"] = collapse_ws(current["raw"] + " " + line)

    if not items:
        raise CvParseError("Nenhum item encontrado em 'Projetos e liderança'.")

    projects: list[dict[str, Any]] = []
    for idx, item in enumerate(items, start=1):
        raw = item["raw"]
        match = PROJECT_TITLE_RE.match(raw)
        if match:
            title = collapse_ws(match.group("title"))
            description = collapse_ws(match.group("description"))
        else:
            title = raw
            description = ""

        links: list[str] = []
        link_match = URL_RE.search(description)
        if link_match:
            url = link_match.group("url").rstrip(".,;:)")
            if not re.match(r"^https?://", url, re.IGNORECASE):
                url = "https://" + url
            links.append(url)
            description = collapse_ws(description.replace(link_match.group(0), " "))

        lowered = (title + " " + description).lower()
        if "github" in lowered or any("github.com" in link for link in links):
            kind = "github"
        elif (
            "pibic" in lowered
            or "iniciação científica" in lowered
            or "iniciacao cientifica" in lowered
            or "undergraduate research" in lowered
            or "scientific initiation" in lowered
            or "research" in lowered
        ):
            kind = "research"
        elif (
            "caart" in lowered
            or "presidente" in lowered
            or "president" in lowered
            or "liderança" in lowered
            or "leadership" in lowered
            or "student association" in lowered
            or "student union" in lowered
        ):
            kind = "leadership"
        elif "evento" in lowered or "credenciamento" in lowered or "event" in lowered:
            kind = "event"
        else:
            kind = "project"

        projects.append(
            {
                "id": slugify(f"{idx} {title}"),
                "title": title,
                "description": description,
                "link": links[0] if links else None,
                "links": links,
                "kind": kind,
            }
        )
    return projects


def _parse_education(lines: list[str]) -> list[dict[str, Any]]:
    logical_lines: list[str] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        starts_entry = bool(
            EDUCATION_HEADER_RE.match(line) or EDUCATION_HEADER_OPEN_RE.match(line)
        )
        if starts_entry or not logical_lines:
            logical_lines.append(line)
        else:
            logical_lines[-1] = collapse_ws(logical_lines[-1] + " " + line)

    entries: list[dict[str, Any]] = []
    for line in logical_lines:
        match = EDUCATION_HEADER_RE.match(line)
        if not match:
            raise CvParseError(
                "Não foi possível interpretar a formação acadêmica: " + line[:120]
            )
        degree = collapse_ws(match.group("degree"))
        institution = collapse_ws(match.group("institution"))
        period = collapse_ws(match.group("period"))
        note_match = re.search(r"\(([^)]+)\)", period)
        note = collapse_ws(note_match.group(1)) if note_match else ""
        clean_period = collapse_ws(re.sub(r"\s*\([^)]*\)", "", period))
        period_info = _parse_period(clean_period)
        entries.append(
            {
                "degree": degree,
                "institution": institution,
                "period": period,
                "start": period_info["start"],
                "end": period_info["end"],
                "note": note,
                "current": bool(
                    re.search(
                        r"previs|andamento|cursando|expected|expected graduation|ongoing|in progress",
                        note,
                        re.IGNORECASE,
                    )
                ),
            }
        )
    if not entries:
        raise CvParseError("Nenhuma formação acadêmica encontrada no CV.")
    return entries


def _parse_skills(lines: list[str]) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        match = re.match(r"^(?P<label>[^:]{2,60}):\s*(?P<rest>.*)$", line)
        if match:
            groups.append(
                {
                    "group": collapse_ws(match.group("label")),
                    "raw": match.group("rest").strip(),
                }
            )
        elif groups:
            groups[-1]["raw"] = collapse_ws(groups[-1]["raw"] + " " + line)
        else:
            raise CvParseError(
                "Linha inesperada em 'Competências técnicas': " + line[:100]
            )

    result: list[dict[str, Any]] = []
    for group in groups:
        items = _split_list(group["raw"])
        if not items:
            raise CvParseError(
                f"Grupo de competências vazio: '{group['group']}'."
            )
        result.append({"group": group["group"], "items": items})
    if not result:
        raise CvParseError("Nenhuma competência técnica encontrada no CV.")
    return result


def _split_sentences(text: str) -> list[str]:
    """Divide em frases por ponto final fora de parênteses."""
    sentences: list[str] = []
    buf: list[str] = []
    depth = 0
    for idx, ch in enumerate(text):
        buf.append(ch)
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "." and depth == 0:
            nxt = idx + 1
            while nxt < len(text) and text[nxt].isspace():
                nxt += 1
            if nxt >= len(text) or (nxt < len(text) and text[nxt].isupper()):
                sentence = collapse_ws("".join(buf))
                if sentence:
                    sentences.append(sentence)
                buf = []
    tail = collapse_ws("".join(buf))
    if tail:
        sentences.append(tail)
    return sentences


def _parse_courses_languages(lines: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    joined = _join_lines(lines)
    if not joined:
        raise CvParseError("Seção 'Cursos e idiomas' vazia.")
    sentences = _split_sentences(joined)
    courses: list[dict[str, Any]] = []
    languages: list[dict[str, Any]] = []
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        course_match = re.match(
            r"^(?P<institution>[^:()]+?)\s*\((?P<year>(?:19|20)\d{2})\)\s*:\s*(?P<content>.+)$",
            sentence,
        )
        if course_match:
            content = course_match.group("content").strip().rstrip(".").strip()
            topics = _split_list(content)
            if not topics:
                raise CvParseError(
                    "Curso sem conteúdo identificado: " + sentence[:100]
                )
            courses.append(
                {
                    "institution": collapse_ws(course_match.group("institution")),
                    "year": course_match.group("year"),
                    "topics": topics,
                }
            )
            continue
        language_match = re.match(r"^(?P<language>[^:]{2,40}):\s*(?P<level>.+)$", sentence)
        if language_match:
            level = collapse_ws(language_match.group("level")).rstrip(".").strip()
            languages.append(
                {
                    "language": collapse_ws(language_match.group("language")),
                    "level": level,
                }
            )
            continue
        raise CvParseError(
            "Não foi possível interpretar 'Cursos e idiomas' perto de: " + sentence[:120]
        )

    if not courses:
        raise CvParseError("Nenhum curso encontrado em 'Cursos e idiomas'.")
    if not languages:
        raise CvParseError("Nenhum idioma encontrado em 'Cursos e idiomas'.")
    return courses, languages


def parse_cv_text(text: str, *, lang: str | None = None) -> dict[str, Any]:
    """Converte o texto extraído do CV em um dicionário estruturado.

    O idioma é detectado automaticamente pelos títulos de seção quando
    ``lang`` não é informado (PT-BR ou EN).
    """
    if not isinstance(text, str) or not text.strip():
        raise CvParseError("Texto do CV vazio.")
    resolved_lang = _resolve_lang(text, lang)
    header_lines, sections = _split_sections(text, resolved_lang)
    name, headline, headline_parts, parsed_extra = _parse_contact(header_lines)
    summary = _join_lines(sections["summary"])
    if not summary:
        raise CvParseError("Resumo profissional vazio no CV.")
    experience = _parse_experience(sections["experience"])
    projects = _parse_projects(sections["projects"])
    education = _parse_education(sections["education"])
    skills = _parse_skills(sections["skills"])
    courses, languages = _parse_courses_languages(sections["courses_languages"])

    return {
        "name": name,
        "headline": headline,
        "headline_parts": headline_parts,
        "location": parsed_extra["location"],
        "contact": parsed_extra["contact"],
        "summary": summary,
        "experience": experience,
        "projects": projects,
        "education": education,
        "skills": skills,
        "courses": courses,
        "languages": languages,
    }


def derive_metrics_from_cv(
    cv: dict[str, Any], *, limit: int = 4, lang: str = "pt"
) -> list[dict[str, str]]:
    """Fallback de métricas do hero derivado dos bullets do CV.

    Usado quando ``data/curated.json`` não define ``hero_metrics``. Procura
    bullets com duas grandezas de tempo (antes/depois) e monta valores como
    "5h → 3min" (PT) ou "5h → 3min" (EN). O rótulo é inferido do contexto.
    """
    metrics: list[dict[str, str]] = []
    seen: set[str] = set()
    time_re = TIME_EXPR_RE_EN if lang == "en" else TIME_EXPR_RE

    def fmt(match: re.Match[str]) -> str:
        qty = match.group("qty").lower()
        if qty in {"um", "uma", "one", "a", "an"}:
            qty = "1"
        unit = strip_accents(match.group("unit")).lower()
        if lang == "en":
            if unit.startswith("hour") or unit == "h":
                value = f"{qty}h"
            elif unit.startswith("min"):
                value = f"{qty}min"
            elif unit.startswith("month"):
                value = f"{qty} month" if qty == "1" else f"{qty} months"
            elif unit.startswith("day"):
                value = f"{qty}d"
            else:
                value = f"{qty}{unit}"
            if match.group("daily"):
                value += "/day"
            return value
        if unit.startswith("hora") or unit == "h":
            value = f"{qty}h"
        elif unit.startswith("min"):
            value = f"{qty}min"
        elif unit.startswith("mes") or unit.startswith("mês"):
            value = f"{qty} mês" if qty == "1" else f"{qty} meses"
        elif unit.startswith("dia"):
            value = f"{qty}d"
        else:
            value = f"{qty}{unit}"
        if match.group("daily"):
            value += "/dia"
        return value

    for exp in cv.get("experience", []):
        for bullet in exp.get("bullets", []):
            matches = list(time_re.finditer(bullet))
            if len(matches) < 2:
                continue
            lower = strip_accents(bullet).lower()

            before_val = after_val = ""
            if lang == "en":
                # "The workflow ran in 1 hour, replacing 10 hours of daily analyst work."
                en_before_after = re.search(
                    r"(?:ran|runs|run|executes?)\s+in\s+(.+?),\s*"
                    r"(?:replacing|instead\s+of)\s+(.+?)(?:\.|$)",
                    bullet,
                    re.IGNORECASE,
                )
                if en_before_after:
                    after_matches = list(time_re.finditer(en_before_after.group(1)))
                    before_matches = list(time_re.finditer(en_before_after.group(2)))
                    if before_matches and after_matches:
                        before_val = fmt(before_matches[0])
                        after_val = fmt(after_matches[0])
                if not before_val:
                    before_val, after_val = fmt(matches[0]), fmt(matches[1])
            else:
                before_after = re.search(
                    r"passou a executar em\s+(.+?)\s+o trabalho que exigia\s+(.+?)(?:\s+de\s+um|\s+de\s+uma|\.|$)",
                    bullet,
                    re.IGNORECASE,
                )
                if before_after:
                    before_matches = list(time_re.finditer(before_after.group(2)))
                    after_matches = list(time_re.finditer(before_after.group(1)))
                    if before_matches and after_matches:
                        before_val = fmt(before_matches[0])
                        after_val = fmt(after_matches[0])
                if not before_val:
                    before_val, after_val = fmt(matches[0]), fmt(matches[1])

            value = f"{before_val} → {after_val}"
            if value in seen:
                continue
            seen.add(value)

            if lang == "en":
                if "solar" in lower:
                    label = "Daily solar power generation analysis"
                elif ("process" in lower or "workflow" in lower) and "month" in lower:
                    label = "Internal process automated"
                elif "process" in lower or "workflow" in lower:
                    label = "Process automation"
                elif "report" in lower:
                    label = "Report generation"
                else:
                    label = "Reduced execution time"
            else:
                if "geracao solar" in lower or "solar" in lower:
                    label = "Análise diária de geração solar"
                elif "processo" in lower and ("mes" in lower or "mês" in lower):
                    label = "Processo interno automatizado"
                elif "processo" in lower:
                    label = "Automação de processo"
                elif "relatorio" in lower or "relatórios" in lower:
                    label = "Geração de relatórios"
                else:
                    label = "Tempo de execução reduzido"

            metrics.append(
                {
                    "value": value,
                    "label": label,
                    "detail": f"{exp.get('role', '')} · {exp.get('company', '')}".strip(" ·"),
                    "tone": "",
                }
            )
            if len(metrics) >= limit:
                return metrics
    return metrics


def build_cv_data(
    text: str, *, source: dict[str, Any] | None = None, lang: str | None = None
) -> dict[str, Any]:
    parsed = parse_cv_text(text, lang=lang)
    parsed["source"] = {
        "kind": "pdf",
        "pages": 1,
        **(source or {}),
    }
    return parsed


def _strip_volatile(data: dict[str, Any]) -> dict[str, Any]:
    clone = dict(data)
    source = dict(clone.get("source") or {})
    source.pop("extracted_at", None)
    clone["source"] = source
    return clone


def sync_cv(
    *,
    pdf_path: Path = DEFAULT_CV_PDF,
    text: str | None = None,
    text_source: str = "texto alternativo",
    output_path: Path = DEFAULT_CV_JSON,
    now: datetime | None = None,
    lang: str | None = None,
    label: str = "",
) -> int:
    """Executa a sincronização. Retorna 0 em sucesso e 1 em erro (sem sobrescrever)."""
    now = now or datetime.now(timezone.utc)
    prefix = f"ERRO ao sincronizar CV{f' ({label})' if label else ''}"
    try:
        if text is None:
            raw_text, pages = extract_pdf_text(pdf_path)
            source = {
                "kind": "pdf",
                "pdf": display_path(pdf_path),
                "pages": pages,
                "extracted_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
            }
        else:
            raw_text = text
            source = {
                "kind": "text",
                "input": text_source,
                "pages": 1,
                "extracted_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
            }

        data = parse_cv_text(raw_text, lang=lang)
        data["source"] = source

        existing = None
        if output_path.exists():
            try:
                existing = read_json(output_path, label=output_path.name)
            except DataError:
                existing = None
        if isinstance(existing, dict) and _strip_volatile(existing) == _strip_volatile(data):
            existing_ts = (existing.get("source") or {}).get("extracted_at")
            if existing_ts:
                data["source"]["extracted_at"] = existing_ts
        write_json_atomic(output_path, data)
    except Exception as exc:  # mensagem clara, sem sobrescrever o JSON existente
        print(f"{prefix}: {exc}", file=sys.stderr)
        return 1

    exp_count = len(data["experience"])
    proj_count = len(data["projects"])
    print(
        f"CV sincronizado em {display_path(output_path)} "
        f"({exp_count} experiências, {proj_count} projetos/liderança)."
    )
    return 0


def sync_all_cvs(
    *,
    pt_pdf: Path = DEFAULT_CV_PDF,
    en_pdf: Path = DEFAULT_CV_PDF_EN,
    pt_output: Path = DEFAULT_CV_JSON,
    en_output: Path = DEFAULT_CV_JSON_EN,
    now: datetime | None = None,
) -> int:
    """Sincroniza os dois CVs (PT-BR e EN). Falha com erro claro se algum falhar."""
    now = now or datetime.now(timezone.utc)
    rc_pt = sync_cv(
        pdf_path=pt_pdf,
        output_path=pt_output,
        now=now,
        lang="pt",
        label="PT-BR",
    )
    rc_en = sync_cv(
        pdf_path=en_pdf,
        output_path=en_output,
        now=now,
        lang="en",
        label="EN",
    )
    return 0 if rc_pt == 0 and rc_en == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Extrai os CVs em PDF (PT-BR e EN) e gera data/cv.json e "
            "data/cv_en.json estruturados."
        )
    )
    parser.add_argument(
        "--pdf",
        default=None,
        help=(
            "Caminho de um PDF específico (padrão sem argumentos: sincroniza os "
            "dois PDFs oficiais PT-BR e EN)."
        ),
    )
    alt = parser.add_mutually_exclusive_group()
    alt.add_argument("--text", help="Texto alternativo do CV (para testes).")
    alt.add_argument("--text-file", help="Arquivo com texto alternativo do CV (para testes).")
    parser.add_argument(
        "--output",
        default=None,
        help=(
            "Arquivo JSON de saída no modo de arquivo único "
            "(padrão PT: data/cv.json)."
        ),
    )
    parser.add_argument(
        "--lang",
        choices=("pt", "en"),
        default=None,
        help="Idioma do CV no modo de arquivo único (padrão: detecta automaticamente).",
    )
    args = parser.parse_args(argv)

    if args.text is not None:
        return sync_cv(
            text=args.text,
            text_source="--text",
            output_path=Path(args.output or DEFAULT_CV_JSON),
            lang=args.lang,
        )
    if args.text_file:
        try:
            text = Path(args.text_file).read_text(encoding="utf-8")
        except OSError as exc:
            print(f"ERRO ao sincronizar CV: não foi possível ler {args.text_file}: {exc}", file=sys.stderr)
            return 1
        return sync_cv(
            text=text,
            text_source=display_path(Path(args.text_file)),
            output_path=Path(args.output or DEFAULT_CV_JSON),
            lang=args.lang,
        )
    single_mode = args.pdf is not None or args.output is not None
    if single_mode:
        pdf = Path(args.pdf) if args.pdf is not None else DEFAULT_CV_PDF
        return sync_cv(
            pdf_path=pdf,
            output_path=Path(args.output or DEFAULT_CV_JSON),
            lang=args.lang,
        )
    return sync_all_cvs()


if __name__ == "__main__":
    raise SystemExit(main())
