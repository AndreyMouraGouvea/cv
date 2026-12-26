#!/usr/bin/env python3
"""Renderiza o site estático (``index.html`` e ``projetos.html``) a partir de
``data/cv.json``, ``data/projects.json`` e ``data/curated.json`` + templates.

O HTML é pré-renderizado (funciona sem JavaScript). O build valida todos os
dados e só grava os arquivos se tudo estiver consistente.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:  # execução como `python scripts/build_site.py`
    from common import (
        ASSETS_DIR,
        BASE_DIR,
        DEFAULT_CURATED_JSON,
        DEFAULT_CV_JSON,
        DEFAULT_PROJECTS_JSON,
        DEFAULT_TEMPLATES_DIR,
        DataError,
        collapse_ws,
        display_path,
        read_json,
        slugify,
        strip_accents,
        write_text_atomic,
    )
    from sync_cv import derive_metrics_from_cv
    from sync_projects import DEFAULT_USERNAME
except ImportError:  # pragma: no cover - import como pacote em testes externos
    from scripts.common import (  # type: ignore[no-redef]
        ASSETS_DIR,
        BASE_DIR,
        DEFAULT_CURATED_JSON,
        DEFAULT_CV_JSON,
        DEFAULT_PROJECTS_JSON,
        DEFAULT_TEMPLATES_DIR,
        DataError,
        collapse_ws,
        display_path,
        read_json,
        slugify,
        strip_accents,
        write_text_atomic,
    )
    from scripts.sync_cv import derive_metrics_from_cv  # type: ignore[no-redef]
    from scripts.sync_projects import DEFAULT_USERNAME  # type: ignore[no-redef]


class BuildError(DataError):
    """Dados inválidos ou falha ao renderizar o site."""


VALID_TONES = {"python", "powerbi", "excel", "neutral"}
TONE_CYCLE = ["python", "excel", "powerbi", "neutral"]
MONTHS_PT = [
    "jan", "fev", "mar", "abr", "mai", "jun",
    "jul", "ago", "set", "out", "nov", "dez",
]
CV_KIND_LABELS = {
    "github": "Projeto no GitHub",
    "research": "Pesquisa",
    "event": "Evento",
    "leadership": "Liderança",
    "project": "Projeto",
}
CV_KIND_TONES = {
    "github": "python",
    "research": "python",
    "event": "excel",
    "leadership": "powerbi",
    "project": "neutral",
}


# ---------------------------------------------------------------------------
# Validação
# ---------------------------------------------------------------------------


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_cv(cv: Any) -> None:
    errors: list[str] = []
    if not isinstance(cv, dict):
        raise BuildError("data/cv.json inválido: esperado um objeto JSON.")
    for key in ("name", "headline", "summary"):
        if not _is_nonempty_str(cv.get(key)):
            errors.append(f"campo '{key}' ausente ou vazio")
    contact = cv.get("contact")
    if not isinstance(contact, dict):
        errors.append("objeto 'contact' ausente")
    else:
        for key in ("email", "linkedin", "github"):
            if not _is_nonempty_str(contact.get(key)):
                errors.append(f"contact.{key} ausente ou vazio")
    location = cv.get("location")
    if not isinstance(location, dict) or not _is_nonempty_str(
        location.get("full") or location.get("short")
    ):
        errors.append("location.full ausente ou vazio")

    experience = cv.get("experience")
    if not isinstance(experience, list) or not experience:
        errors.append("'experience' deve ser uma lista não vazia")
    else:
        for idx, item in enumerate(experience, start=1):
            if not isinstance(item, dict):
                errors.append(f"experience[{idx}] não é um objeto")
                continue
            for key in ("role", "company", "period"):
                if not _is_nonempty_str(item.get(key)):
                    errors.append(f"experience[{idx}].{key} ausente")
            bullets = item.get("bullets")
            if (
                not isinstance(bullets, list)
                or not bullets
                or any(not _is_nonempty_str(b) for b in bullets)
            ):
                errors.append(f"experience[{idx}].bullets deve ser uma lista não vazia")

    projects = cv.get("projects", [])
    if not isinstance(projects, list):
        errors.append("'projects' deve ser uma lista")
    else:
        for idx, item in enumerate(projects, start=1):
            if not isinstance(item, dict):
                errors.append(f"projects[{idx}] não é um objeto")
            elif not _is_nonempty_str(item.get("title")) or not _is_nonempty_str(
                item.get("description")
            ):
                errors.append(f"projects[{idx}] precisa de title e description")

    education = cv.get("education")
    if not isinstance(education, list) or not education:
        errors.append("'education' deve ser uma lista não vazia")
    else:
        for idx, item in enumerate(education, start=1):
            if not isinstance(item, dict):
                errors.append(f"education[{idx}] não é um objeto")
                continue
            for key in ("degree", "institution", "period"):
                if not _is_nonempty_str(item.get(key)):
                    errors.append(f"education[{idx}].{key} ausente")

    skills = cv.get("skills")
    if not isinstance(skills, list) or not skills:
        errors.append("'skills' deve ser uma lista não vazia")
    else:
        for idx, group in enumerate(skills, start=1):
            if not isinstance(group, dict) or not _is_nonempty_str(group.get("group")):
                errors.append(f"skills[{idx}] sem 'group'")
                continue
            items = group.get("items")
            if (
                not isinstance(items, list)
                or not items
                or any(not _is_nonempty_str(i) for i in items)
            ):
                errors.append(f"skills[{idx}].items deve ser uma lista não vazia")

    courses = cv.get("courses")
    if not isinstance(courses, list) or not courses:
        errors.append("'courses' deve ser uma lista não vazia")
    else:
        for idx, course in enumerate(courses, start=1):
            if not isinstance(course, dict) or not _is_nonempty_str(
                course.get("institution")
            ):
                errors.append(f"courses[{idx}].institution ausente")
            elif not isinstance(course.get("topics"), list) or not course["topics"]:
                errors.append(f"courses[{idx}].topics deve ser uma lista não vazia")

    languages = cv.get("languages")
    if not isinstance(languages, list) or not languages:
        errors.append("'languages' deve ser uma lista não vazia")
    else:
        for idx, lang in enumerate(languages, start=1):
            if (
                not isinstance(lang, dict)
                or not _is_nonempty_str(lang.get("language"))
                or not _is_nonempty_str(lang.get("level"))
            ):
                errors.append(f"languages[{idx}] precisa de language e level")

    if errors:
        raise BuildError("data/cv.json inválido: " + "; ".join(errors) + ".")


def validate_projects_data(data: Any) -> None:
    errors: list[str] = []
    if not isinstance(data, dict):
        raise BuildError("data/projects.json inválido: esperado um objeto JSON.")
    stats = data.get("stats")
    if not isinstance(stats, dict):
        errors.append("objeto 'stats' ausente")
    else:
        for key in ("total_public", "visible_projects", "stars"):
            if not _is_int(stats.get(key)) or stats[key] < 0:
                errors.append(f"stats.{key} deve ser inteiro >= 0")
        languages = stats.get("languages")
        if not isinstance(languages, list):
            errors.append("stats.languages deve ser uma lista")
        else:
            for idx, lang in enumerate(languages, start=1):
                if not isinstance(lang, dict) or not _is_nonempty_str(lang.get("name")):
                    errors.append(f"stats.languages[{idx}].name ausente")

    projects = data.get("projects")
    if not isinstance(projects, list):
        errors.append("'projects' deve ser uma lista")
    else:
        names: set[str] = set()
        for idx, project in enumerate(projects, start=1):
            if not isinstance(project, dict):
                errors.append(f"projects[{idx}] não é um objeto")
                continue
            name = project.get("name")
            if not _is_nonempty_str(name):
                errors.append(f"projects[{idx}].name ausente")
            elif name.lower() in names:
                errors.append(f"projects[{idx}].name duplicado ({name})")
            else:
                names.add(name.lower())
            url = project.get("url")
            if not _is_nonempty_str(url) or not str(url).startswith(("http://", "https://")):
                errors.append(f"projects[{idx}].url inválida")
            if not _is_int(project.get("stars", 0)) or project.get("stars", 0) < 0:
                errors.append(f"projects[{idx}].stars deve ser inteiro >= 0")
            for list_key in ("tags", "topics"):
                if list_key in project and not isinstance(project[list_key], list):
                    errors.append(f"projects[{idx}].{list_key} deve ser uma lista")
            if project.get("language") is not None and not isinstance(
                project.get("language"), str
            ):
                errors.append(f"projects[{idx}].language deve ser string ou null")
            if project.get("description") is not None and not isinstance(
                project.get("description"), str
            ):
                errors.append(f"projects[{idx}].description deve ser string ou null")
            if project.get("pushed_at") is not None and not isinstance(
                project.get("pushed_at"), str
            ):
                errors.append(f"projects[{idx}].pushed_at deve ser string ou null")

    if errors:
        raise BuildError("data/projects.json inválido: " + "; ".join(errors) + ".")


def validate_curated(curated: Any) -> None:
    errors: list[str] = []
    if not isinstance(curated, dict):
        raise BuildError("data/curated.json inválido: esperado um objeto JSON.")

    for key in ("site_url", "cv_pdf", "github_username"):
        if key in curated and not isinstance(curated[key], str):
            errors.append(f"'{key}' deve ser string")

    for key in ("featured", "hidden_repos", "stack"):
        if key in curated:
            value = curated[key]
            if not isinstance(value, list) or any(
                not _is_nonempty_str(item) for item in value
            ):
                errors.append(f"'{key}' deve ser uma lista de strings não vazias")

    if "recent_limit" in curated:
        if not _is_int(curated["recent_limit"]) or curated["recent_limit"] < 0:
            errors.append("'recent_limit' deve ser inteiro >= 0")

    if "deploy_links" in curated:
        links = curated["deploy_links"]
        if not isinstance(links, dict):
            errors.append("'deploy_links' deve ser um objeto")
        else:
            for name, url in links.items():
                if not _is_nonempty_str(name) or not _is_nonempty_str(url):
                    errors.append("'deploy_links' deve mapear nomes para URLs")
                    break

    if "project_overrides" in curated:
        overrides = curated["project_overrides"]
        if not isinstance(overrides, dict):
            errors.append("'project_overrides' deve ser um objeto")
        else:
            for name, override in overrides.items():
                if not _is_nonempty_str(name) or not isinstance(override, dict):
                    errors.append(f"project_overrides.{name} inválido")
                    continue
                for key in ("title", "description", "category", "deploy"):
                    if key in override and not isinstance(override[key], str):
                        errors.append(f"project_overrides.{name}.{key} deve ser string")
                if "tags" in override:
                    tags = override["tags"]
                    if not isinstance(tags, list) or any(
                        not _is_nonempty_str(tag) for tag in tags
                    ):
                        errors.append(
                            f"project_overrides.{name}.tags deve ser lista de strings"
                        )

    if "hero_metrics" in curated:
        metrics = curated["hero_metrics"]
        if not isinstance(metrics, list):
            errors.append("'hero_metrics' deve ser uma lista")
        else:
            for idx, metric in enumerate(metrics, start=1):
                if not isinstance(metric, dict):
                    errors.append(f"hero_metrics[{idx}] não é um objeto")
                    continue
                if not _is_nonempty_str(metric.get("value")):
                    errors.append(f"hero_metrics[{idx}].value ausente")
                if not _is_nonempty_str(metric.get("label")):
                    errors.append(f"hero_metrics[{idx}].label ausente")
                for key in ("detail", "tone"):
                    if key in metric and not isinstance(metric[key], str):
                        errors.append(f"hero_metrics[{idx}].{key} deve ser string")

    if errors:
        raise BuildError("data/curated.json inválido: " + "; ".join(errors) + ".")


# ---------------------------------------------------------------------------
# Helpers de apresentação
# ---------------------------------------------------------------------------


def chip_tone(label: str) -> str:
    text = strip_accents(str(label)).lower()
    if any(
        key in text
        for key in (
            "python",
            "pandas",
            "numpy",
            "duckdb",
            "streamlit",
            "playwright",
            "pyautogui",
            "jupyter",
        )
    ):
        return "python"
    if any(key in text for key in ("power bi", "powerbi", "power apps", "powerapps")):
        return "powerbi"
    if any(key in text for key in ("excel", "vba", "sap")):
        return "excel"
    return "neutral"


def project_tone(language: str | None, tags: list[str]) -> str:
    candidates = [language or ""] + list(tags)
    tones = [chip_tone(item) for item in candidates if item]
    for tone in ("powerbi", "excel", "python"):
        if tone in tones:
            return tone
    return "neutral"


def _parse_iso(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            return datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            return None


def format_month_year_pt(value: Any) -> str:
    dt = _parse_iso(value)
    if not dt:
        return ""
    return f"{MONTHS_PT[dt.month - 1]}/{dt.year}"


def format_date_pt(value: Any) -> str:
    dt = _parse_iso(value)
    if not dt:
        return ""
    return f"{dt.day:02d}/{dt.month:02d}/{dt.year}"


def excerpt(text: str, limit: int = 160) -> str:
    text = collapse_ws(text)
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,.;:")
    return (cut or text[: limit - 1]) + "…"


def build_contact(contact: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(contact)
    email = str(contact.get("email") or "")
    enriched["email_href"] = f"mailto:{email}"
    phone = str(contact.get("phone") or "")
    if not enriched.get("phone_href") and phone:
        digits = re.sub(r"\D", "", phone)
        if digits:
            enriched["phone_href"] = ("tel:+", "tel:")[not phone.strip().startswith("+")] + digits
    return enriched


def derived_headline_parts(cv: dict[str, Any]) -> list[str]:
    parts = cv.get("headline_parts")
    if isinstance(parts, list) and parts:
        return [collapse_ws(str(part)) for part in parts if collapse_ws(str(part))]
    headline = str(cv.get("headline") or "")
    return [collapse_ws(part) for part in headline.split("|") if part.strip()]


def derive_monogram(name: str) -> str:
    words = [word for word in re.split(r"\s+", name.strip()) if word]
    if not words:
        return "CV"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[-1][0]).upper()


def resolve_cv_pdf(curated: dict[str, Any]) -> Path:
    configured = curated.get("cv_pdf")
    if configured:
        path = (BASE_DIR / configured).resolve()
        try:
            path.relative_to(BASE_DIR)
        except ValueError as exc:
            raise BuildError(
                f"data/curated.json inválido: cv_pdf deve ficar dentro do repositório ({configured})."
            ) from exc
        if not path.is_file():
            raise BuildError(f"PDF do CV não encontrado: {configured}")
        return path
    pdfs = sorted((ASSETS_DIR / "cv").glob("*.pdf"))
    if not pdfs:
        raise BuildError(
            "Nenhum PDF encontrado em assets/cv/. Adicione o CV em PDF antes do build."
        )
    preferred = ASSETS_DIR / "cv" / "Andrey_Moura_Gouvea_CV_PT-BR.pdf"
    if preferred.is_file():
        return preferred
    return pdfs[0]


def validate_required_assets(cv_pdf: Path) -> None:
    required = [
        cv_pdf,
        ASSETS_DIR / "img" / "andrey-avatar.jpg",
        ASSETS_DIR / "img" / "favicon.svg",
        ASSETS_DIR / "css" / "site.css",
        ASSETS_DIR / "js" / "site.js",
    ]
    missing = [display_path(path) for path in required if not path.is_file()]
    if missing:
        raise BuildError("Arquivos estáticos obrigatórios ausentes: " + ", ".join(missing))


def build_metrics(
    cv: dict[str, Any], stats: dict[str, Any], curated: dict[str, Any]
) -> list[dict[str, str]]:
    metrics: list[dict[str, str]] = []
    curated_metrics = curated.get("hero_metrics")
    if isinstance(curated_metrics, list) and curated_metrics:
        for idx, item in enumerate(curated_metrics):
            tone = item.get("tone") if item.get("tone") in VALID_TONES else TONE_CYCLE[idx % len(TONE_CYCLE)]
            metrics.append(
                {
                    "value": str(item["value"]).strip(),
                    "label": str(item["label"]).strip(),
                    "detail": str(item.get("detail") or "").strip(),
                    "tone": tone,
                    "source": "curado",
                }
            )
    else:
        # Fallback: deriva das métricas dos bullets do CV (documentado no README).
        for idx, item in enumerate(derive_metrics_from_cv(cv)):
            metrics.append(
                {
                    "value": item["value"],
                    "label": item["label"],
                    "detail": item.get("detail", ""),
                    "tone": TONE_CYCLE[idx % len(TONE_CYCLE)],
                    "source": "cv",
                }
            )

    dynamic = [
        {
            "value": str(stats.get("total_public", 0)),
            "label": "Repositórios públicos",
            "detail": "Total no perfil do GitHub",
            "source": "github",
        }
    ]
    stars = int(stats.get("stars") or 0)
    if stars > 0:
        dynamic.append(
            {
                "value": str(stars),
                "label": "Estrelas no GitHub",
                "detail": "Em projetos públicos",
                "source": "github",
            }
        )
    for item in dynamic:
        item["tone"] = TONE_CYCLE[len(metrics) % len(TONE_CYCLE)]
        metrics.append(item)
    return metrics


def build_stack(cv: dict[str, Any], curated: dict[str, Any]) -> list[dict[str, str]]:
    labels: list[str] = []
    if isinstance(curated.get("stack"), list) and curated["stack"]:
        labels = [str(item).strip() for item in curated["stack"] if str(item).strip()]
    else:
        tech_items: list[str] = []
        for group in cv.get("skills", []):
            if strip_accents(str(group.get("group", ""))).lower() in {
                "tecnologias",
                "tecnologia",
                "ferramentas",
            }:
                tech_items = [str(item) for item in group.get("items", [])]
                break
        if not tech_items:
            tech_items = [
                str(item)
                for group in cv.get("skills", [])
                for item in group.get("items", [])
            ]
        labels = tech_items
    return [{"label": label, "tone": chip_tone(label)} for label in labels]


def build_projects_view(
    projects_data: dict[str, Any], curated: dict[str, Any], username: str
) -> dict[str, Any]:
    stats = projects_data["stats"]
    hidden = {
        str(name).strip().lower()
        for name in curated.get("hidden_repos", [])
        if str(name).strip()
    }
    excluded = hidden | {"cv", ".github", username.strip().lower()}

    overrides_raw = curated.get("project_overrides", {})
    overrides = {str(key).lower(): value for key, value in overrides_raw.items()}
    deploy_links = {
        str(key).lower(): str(value).strip()
        for key, value in curated.get("deploy_links", {}).items()
        if str(value).strip()
    }

    def enrich(project: dict[str, Any]) -> dict[str, Any] | None:
        name = str(project.get("name") or "").strip()
        lower = name.lower()
        if not name or lower in excluded:
            return None
        override = overrides.get(lower, {})
        title = collapse_ws(str(override.get("title") or name))
        description = collapse_ws(
            str(override.get("description") or project.get("description") or "Projeto público no GitHub.")
        )
        deploy = (
            deploy_links.get(lower)
            or override.get("deploy")
            or project.get("homepage")
        )
        if deploy:
            deploy = str(deploy).strip()
            if deploy and not deploy.lower().startswith(("http://", "https://")):
                deploy = "https://" + deploy
        else:
            deploy = None

        tags_raw = override.get("tags")
        if isinstance(tags_raw, list) and tags_raw:
            tags = [str(tag).strip() for tag in tags_raw if str(tag).strip()]
        else:
            tags = []
            language = project.get("language")
            if language:
                tags.append(str(language))
            for topic in project.get("topics", []) or []:
                topic = str(topic).strip()
                if topic and topic not in tags:
                    tags.append(topic)

        language = project.get("language")
        language_label = str(language) if language else "Sem linguagem"
        pushed_at = project.get("pushed_at")
        return {
            "name": name,
            "title": title,
            "description": description,
            "description_original": project.get("description"),
            "language": language,
            "language_label": language_label,
            "language_key": slugify(language_label),
            "stars": int(project.get("stars") or 0),
            "url": project["url"],
            "deploy": deploy,
            "topics": list(project.get("topics") or []),
            "tags": tags,
            "tag_keys": [slugify(tag) for tag in tags],
            "category": collapse_ws(str(override.get("category") or "")),
            "pushed_at": pushed_at,
            "pushed_label": format_month_year_pt(pushed_at),
            "pushed_date": format_date_pt(pushed_at),
            "tone": project_tone(language, tags),
            "has_override": lower in overrides,
            "featured_kind": "",
        }

    all_projects: list[dict[str, Any]] = []
    for raw in projects_data.get("projects", []):
        enriched = enrich(raw)
        if enriched is not None:
            all_projects.append(enriched)

    # Mais recentes primeiro (pushed_at desc, nome asc em empate).
    all_projects.sort(key=lambda item: item["name"].lower())
    all_projects.sort(key=lambda item: item["pushed_at"] or "", reverse=True)
    by_name = {item["name"].lower(): item for item in all_projects}

    featured: list[dict[str, Any]] = []
    featured_names = curated.get("featured", []) if isinstance(curated.get("featured"), list) else []
    seen: set[str] = set()
    for raw_name in featured_names:
        key = str(raw_name).strip().lower()
        if not key or key in seen:
            continue
        if key in excluded:
            continue
        project = by_name.get(key)
        if project is None:
            print(
                f"AVISO: projeto em destaque não encontrado nos dados do GitHub: '{raw_name}'. "
                "Ele será ignorado até aparecer em data/projects.json.",
                file=sys.stderr,
            )
            continue
        item = dict(project)
        item["featured_kind"] = "curado"
        featured.append(item)
        seen.add(key)

    recent_limit = curated.get("recent_limit", 2)
    recent: list[dict[str, Any]] = []
    if isinstance(recent_limit, int) and recent_limit > 0:
        for project in all_projects:
            key = project["name"].lower()
            if key in seen:
                continue
            item = dict(project)
            item["featured_kind"] = "recente"
            recent.append(item)
            seen.add(key)
            if len(recent) >= recent_limit:
                break

    github_featured = featured + recent

    language_counts: dict[str, dict[str, Any]] = {}
    for project in all_projects:
        key = project["language_key"]
        entry = language_counts.setdefault(
            key, {"key": key, "label": project["language_label"], "count": 0}
        )
        entry["count"] += 1
    languages_filter = sorted(
        language_counts.values(), key=lambda item: (-item["count"], item["label"].lower())
    )

    tag_counts: dict[str, dict[str, Any]] = {}
    for project in all_projects:
        for key, label in zip(project["tag_keys"], project["tags"]):
            entry = tag_counts.setdefault(key, {"key": key, "label": label, "count": 0})
            entry["count"] += 1
    tags_filter = sorted(
        tag_counts.values(), key=lambda item: (-item["count"], item["label"].lower())
    )

    summary = {
        "count": len(all_projects),
        "total_public": stats.get("total_public", 0),
        "languages": len(languages_filter),
        "stars": sum(item["stars"] for item in all_projects),
        "latest_push_label": format_month_year_pt(stats.get("latest_push")),
    }
    return {
        "all_projects": all_projects,
        "github_featured": github_featured,
        "languages_filter": languages_filter,
        "tags_filter": tags_filter,
        "projects_summary": summary,
    }


def build_cv_projects(cv: dict[str, Any]) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    for item in cv.get("projects", []):
        kind = str(item.get("kind") or "project")
        tone = CV_KIND_TONES.get(kind, "neutral")
        links = item.get("links") or ([item["link"]] if item.get("link") else [])
        projects.append(
            {
                **item,
                "link": item.get("link") or (links[0] if links else None),
                "kind_label": CV_KIND_LABELS.get(kind, "Projeto"),
                "tone": tone,
            }
        )
    return projects


def build_view_model(
    cv: dict[str, Any],
    projects_data: dict[str, Any],
    curated: dict[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    validate_cv(cv)
    validate_projects_data(projects_data)
    validate_curated(curated)
    now = now or datetime.now(timezone.utc)

    cv_pdf_path = resolve_cv_pdf(curated)
    validate_required_assets(cv_pdf_path)
    cv_pdf_url = cv_pdf_path.relative_to(BASE_DIR).as_posix()

    username = (
        str(curated.get("github_username") or "").strip()
        or str(projects_data.get("username") or "").strip()
        or DEFAULT_USERNAME
    )
    projects_view = build_projects_view(projects_data, curated, username)
    headline_parts = derived_headline_parts(cv)
    headline_display = ", ".join(headline_parts)
    contact = build_contact(cv["contact"])
    location = cv["location"]
    location_full = str(location.get("full") or location.get("short") or "")
    location_short = str(location.get("short") or location_full)

    site_url = str(curated.get("site_url") or "").strip().rstrip("/")
    avatar_url = "assets/img/andrey-avatar.jpg"
    og_image = f"{site_url}/{avatar_url}" if site_url else avatar_url

    stats = projects_data["stats"]
    metrics = build_metrics(cv, stats, curated)
    stack = build_stack(cv, curated)
    cv_projects = build_cv_projects(cv)

    updated_candidates = [
        (cv.get("source") or {}).get("extracted_at"),
        projects_data.get("generated_at"),
    ]
    parsed_updates = [dt for dt in (_parse_iso(value) for value in updated_candidates) if dt]
    latest_update = max(parsed_updates) if parsed_updates else now
    updated_label = format_date_pt(latest_update.isoformat())
    updated_iso = latest_update.date().isoformat()

    nav = [
        {"label": "Início", "href": "#inicio"},
        {"label": "Projetos", "href": "#projetos"},
        {"label": "Sobre", "href": "#sobre"},
        {"label": "Contato", "href": "#contato"},
    ]

    site = {
        "url": site_url,
        "name": cv["name"],
        "monogram": derive_monogram(cv["name"]),
        "headline": headline_display,
        "headline_parts": headline_parts,
        "meta_description": excerpt(f"{cv['name']}: {headline_display}. {cv['summary']}", 160),
        "og_image": og_image,
        "avatar_url": avatar_url,
        "favicon_url": "assets/img/favicon.svg",
        "css_url": "assets/css/site.css",
        "js_url": "assets/js/site.js",
        "cv_pdf_url": cv_pdf_url,
        "cv_pdf_filename": cv_pdf_path.name,
        "updated_label": updated_label,
        "updated_iso": updated_iso,
        "year": now.year,
    }
    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": cv["name"],
        "jobTitle": headline_display,
        "description": cv["summary"],
        "image": og_image,
        "email": contact.get("email"),
        "address": {"@type": "PostalAddress", "addressLocality": location_full},
        "sameAs": [contact.get("github"), contact.get("linkedin")],
    }
    if site_url:
        person["url"] = site_url + "/"
    person_jsonld = json.dumps(person, ensure_ascii=False).replace("</", "<\\/")

    model: dict[str, Any] = {
        "cv": cv,
        "curated": curated,
        "projects_data": projects_data,
        "stats": stats,
        "site": site,
        "name": cv["name"],
        "monogram": site["monogram"],
        "headline": headline_display,
        "headline_parts": headline_parts,
        "summary": cv["summary"],
        "contact": contact,
        "location": location,
        "location_full": location_full,
        "location_short": location_short,
        "stack": stack,
        "metrics": metrics,
        "cv_projects": cv_projects,
        "github_featured": projects_view["github_featured"],
        "all_projects": projects_view["all_projects"],
        "languages_filter": projects_view["languages_filter"],
        "tags_filter": projects_view["tags_filter"],
        "projects_summary": projects_view["projects_summary"],
        "person_jsonld": person_jsonld,
        "year": now.year,
        "updated_label": updated_label,
        "updated_iso": updated_iso,
        "cv_pdf_url": cv_pdf_url,
        "cv_pdf_filename": cv_pdf_path.name,
        "avatar_url": avatar_url,
        "favicon_url": "assets/img/favicon.svg",
        "css_url": "assets/css/site.css",
        "js_url": "assets/js/site.js",
        "site_url": site_url,
        "og_image": og_image,
        "nav": nav,
    }
    return model


def _page_context(model: dict[str, Any], page: str) -> dict[str, Any]:
    ctx = dict(model)
    name = model["name"]
    site_url = model["site_url"]
    if page == "home":
        ctx.update(
            {
                "page": "home",
                "page_title": f"{name} — {model['headline']}",
                "meta_description": model["site"]["meta_description"],
                "canonical": f"{site_url}/" if site_url else "",
                "og_url": f"{site_url}/" if site_url else "",
                "nav": [
                    {"label": "Início", "href": "#inicio", "active": False},
                    {"label": "Projetos", "href": "#projetos", "active": False},
                    {"label": "Sobre", "href": "#sobre", "active": False},
                    {"label": "Contato", "href": "#contato", "active": False},
                ],
            }
        )
    elif page == "projects":
        count = model["projects_summary"]["count"]
        ctx.update(
            {
                "page": "projects",
                "page_title": f"Projetos — {name}",
                "meta_description": (
                    f"Lista completa dos {count} projetos públicos de {name} no GitHub, "
                    "com busca e filtro por linguagem e tags."
                ),
                "canonical": f"{site_url}/projetos.html" if site_url else "",
                "og_url": f"{site_url}/projetos.html" if site_url else "",
                "nav": [
                    {"label": "Início", "href": "index.html#inicio", "active": False},
                    {"label": "Projetos", "href": "#projetos", "active": True},
                    {"label": "Sobre", "href": "index.html#sobre", "active": False},
                    {"label": "Contato", "href": "index.html#contato", "active": False},
                ],
            }
        )
    else:  # pragma: no cover - uso interno
        raise BuildError(f"Página desconhecida: {page}")
    return ctx


def make_environment(templates_dir: Path):
    try:
        from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
    except ImportError as exc:  # pragma: no cover
        raise BuildError(
            "Dependência 'Jinja2' não instalada. Rode: pip install -r requirements.txt"
        ) from exc
    if not Path(templates_dir).is_dir():
        raise BuildError(f"Diretório de templates não encontrado: {templates_dir}")
    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=StrictUndefined,
    )
    env.filters["chip_tone"] = chip_tone
    env.filters["slugify"] = slugify
    return env


def render_html(
    model: dict[str, Any], templates_dir: Path = DEFAULT_TEMPLATES_DIR
) -> dict[str, str]:
    env = make_environment(templates_dir)
    rendered: dict[str, str] = {}
    for page, template_name, filename in (
        ("home", "index.html", "index.html"),
        ("projects", "projetos.html", "projetos.html"),
    ):
        try:
            template = env.get_template(template_name)
            html = template.render(**_page_context(model, page))
        except BuildError:
            raise
        except Exception as exc:
            raise BuildError(f"Falha ao renderizar {template_name}: {exc}") from exc
        if "{{" in html or "{%" in html:
            raise BuildError(
                f"O HTML gerado para {filename} contém placeholders não substituídos."
            )
        rendered[filename] = html
    return rendered


def build_site(
    *,
    data_dir: Path = BASE_DIR / "data",
    templates_dir: Path = DEFAULT_TEMPLATES_DIR,
    output_dir: Path = BASE_DIR,
    now: datetime | None = None,
    quiet: bool = False,
) -> dict[str, str]:
    data_dir = Path(data_dir)
    cv_path = data_dir / "cv.json" if data_dir != DEFAULT_CV_JSON.parent else DEFAULT_CV_JSON
    projects_path = (
        data_dir / "projects.json" if data_dir != DEFAULT_PROJECTS_JSON.parent else DEFAULT_PROJECTS_JSON
    )
    curated_path = (
        data_dir / "curated.json" if data_dir != DEFAULT_CURATED_JSON.parent else DEFAULT_CURATED_JSON
    )
    cv = read_json(cv_path, label="cv.json")
    projects_data = read_json(projects_path, label="projects.json")
    curated = read_json(curated_path, label="curated.json")

    model = build_view_model(cv, projects_data, curated, now=now)
    rendered = render_html(model, templates_dir=templates_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    # Só grava depois de validar e renderizar as duas páginas com sucesso.
    for filename, html in rendered.items():
        write_text_atomic(output_dir / filename, html)
    if not quiet:
        print(
            f"Site gerado em {display_path(output_dir)}: index.html e projetos.html "
            f"({model['projects_summary']['count']} projetos, "
            f"{len(model['github_featured'])} em destaque no grid)."
        )
    return rendered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera index.html e projetos.html a partir de data/*.json e templates/."
    )
    parser.add_argument("--data-dir", default=str(BASE_DIR / "data"))
    parser.add_argument("--templates-dir", default=str(DEFAULT_TEMPLATES_DIR))
    parser.add_argument("--output-dir", default=str(BASE_DIR))
    args = parser.parse_args(argv)
    try:
        build_site(
            data_dir=Path(args.data_dir),
            templates_dir=Path(args.templates_dir),
            output_dir=Path(args.output_dir),
        )
    except Exception as exc:
        print(f"ERRO ao gerar o site: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
