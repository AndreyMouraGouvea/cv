"""Utilidades compartilhadas pelos scripts de sincronização e build do site."""

from __future__ import annotations

import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
TEMPLATES_DIR = BASE_DIR / "templates"
DEFAULT_TEMPLATES_DIR = TEMPLATES_DIR
ASSETS_DIR = BASE_DIR / "assets"
DEFAULT_CV_PDF = ASSETS_DIR / "cv" / "Andrey_Moura_Gouvea_CV_PT-BR.pdf"
DEFAULT_CV_PDF_EN = ASSETS_DIR / "cv" / "Andrey_Moura_Gouvea_CV_EN.pdf"
DEFAULT_CV_JSON = DATA_DIR / "cv.json"
DEFAULT_CV_JSON_EN = DATA_DIR / "cv_en.json"
DEFAULT_PROJECTS_JSON = DATA_DIR / "projects.json"
DEFAULT_CURATED_JSON = DATA_DIR / "curated.json"
DEFAULT_LINKEDIN_JSON = DATA_DIR / "linkedin.json"


class DataError(ValueError):
    """Erro de dados/template com mensagem amigável para o usuário."""


def collapse_ws(text: str) -> str:
    """Colapsa todos os espaços em branco (inclusive quebras de linha) em um espaço."""
    return re.sub(r"\s+", " ", text or "").strip()


def strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def slugify(text: str) -> str:
    """Gera um slug ASCII simples, adequado para atributos HTML e seletores."""
    ascii_text = strip_accents(text or "").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return slug or "item"


def read_json(path: Path, *, label: str | None = None) -> Any:
    path = Path(path)
    name = label or path.name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DataError(f"Arquivo não encontrado: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"JSON inválido em {name} ({path}): {exc}") from exc
    except OSError as exc:
        raise DataError(f"Não foi possível ler {path}: {exc}") from exc


def write_text_atomic(path: Path, text: str) -> None:
    """Grava texto de forma atômica: ou o arquivo é substituído por completo, ou fica intacto."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def write_json_atomic(path: Path, data: Any) -> None:
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    write_text_atomic(path, payload)


def display_path(path: Path) -> str:
    """Caminho relativo à raiz do repositório quando possível (útil em logs e JSON)."""
    path = Path(path).resolve()
    try:
        return path.relative_to(BASE_DIR).as_posix()
    except ValueError:
        return str(path)
