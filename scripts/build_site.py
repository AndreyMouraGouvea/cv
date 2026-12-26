#!/usr/bin/env python3
"""Renderiza o site estático (``index.html`` e ``projetos.html``) a partir de
``data/cv.json``, ``data/projects.json`` e ``data/curated.json`` + templates.

O HTML é pré-renderizado (funciona sem JavaScript). O build valida todos os
dados e só grava os arquivos se tudo estiver consistente.
"""

from __future__ import annotations

import argparse
import copy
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
        DEFAULT_CV_JSON_EN,
        DEFAULT_CV_PDF_EN,
        DEFAULT_LINKEDIN_JSON,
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
        DEFAULT_CV_JSON_EN,
        DEFAULT_CV_PDF_EN,
        DEFAULT_LINKEDIN_JSON,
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
MONTHS_EN = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]
CV_KIND_LABELS = {
    "github": "Projeto no GitHub",
    "research": "Pesquisa",
    "event": "Evento",
    "leadership": "Liderança",
    "project": "Projeto",
}
CV_KIND_LABELS_EN = {
    "github": "GitHub project",
    "research": "Research",
    "event": "Event",
    "leadership": "Leadership",
    "project": "Project",
}
CV_KIND_LABELS_BY_LANG = {"pt": CV_KIND_LABELS, "en": CV_KIND_LABELS_EN}
CV_KIND_TONES = {
    "github": "python",
    "research": "python",
    "event": "excel",
    "leadership": "powerbi",
    "project": "neutral",
}
LANG_CONFIG = {
    "pt": {
        "html_lang": "pt-BR",
        "og_locale": "pt_BR",
        "output_dir": "",
        "page_dir": "",
        "months": MONTHS_PT,
    },
    "en": {
        "html_lang": "en",
        "og_locale": "en_US",
        "output_dir": "en",
        "page_dir": "en",
        "months": MONTHS_EN,
    },
}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "pt": {
        "site_name_suffix": "Portfólio & CV",
        "skip_link": "Pular para o conteúdo",
        "brand_tag": "portfólio & cv",
        "home_word": "início",
        "nav_toggle_open": "Abrir menu de navegação",
        "nav_toggle_close": "Fechar menu de navegação",
        "nav_aria": "Navegação principal",
        "nav_home": "Início",
        "nav_projects": "Projetos",
        "nav_about": "Sobre",
        "nav_contact": "Contato",
        "lang_switch_aria": "Idioma",
        "lang_pt_label": "PT",
        "lang_en_label": "EN",
        "lang_pt_name": "Português (PT-BR)",
        "lang_en_name": "English (EN)",
        "download_cv": "Baixar CV",
        "download_cv_aria": "Baixar CV em PDF",
        "download_cv_pdf": "Baixar CV em PDF",
        "cv_options_aria": "Escolha o idioma do CV",
        "cv_primary_badge": "Principal",
        "cv_option_pt": "Português (PT-BR)",
        "cv_option_en": "English (EN)",
        "cv_pdf_hint": "PDF",
        "see_projects": "Ver projetos",
        "social_aria": "Redes e contato",
        "email_label": "E-mail",
        "portfolio_panel": "painel do portfólio",
        "online": "online",
        "portrait_alt": "Retrato de",
        "routine": "rotina",
        "data_to_decision": "dados → decisão",
        "stack_aria": "Stacks e ferramentas",
        "stack_label": "stack & ferramentas",
        "metrics_eyebrow": "números",
        "metrics_title": "Resultados em números",
        "metric_public_repos": "Repositórios públicos",
        "metric_public_repos_detail": "Total no perfil do GitHub",
        "metric_github_stars": "Estrelas no GitHub",
        "metric_github_stars_detail": "Em projetos públicos",
        "projects_eyebrow": "projetos",
        "projects_title": "Projetos em destaque",
        "projects_lede": "Projetos públicos do GitHub e iniciativas do currículo organizados em destaque.",
        "all_projects_link": "Ver todos os projetos",
        "github_featured_aria": "Projetos do GitHub em destaque",
        "badge_featured": "Destaque",
        "badge_recent": "Recente",
        "project_tags_aria": "Tags do projeto",
        "view_deploy": "Ver deploy",
        "stars_word": "estrelas",
        "updated_prefix": "atualizado",
        "cv_projects_eyebrow": "projetos e liderança",
        "cv_projects_title": "Do currículo",
        "cv_projects_lede": "Pesquisa aplicada, iniciativa acadêmica e liderança estudantil.",
        "cv_projects_aria": "Projetos e liderança do currículo",
        "view_github": "Ver no GitHub",
        "about_eyebrow": "sobre",
        "about_title": "Sobre",
        "about_lede": "Experiência, formação e ferramentas reunidas a partir do currículo.",
        "experience_title": "Experiência profissional",
        "also_on_linkedin": "também no LinkedIn",
        "education_title": "Formação acadêmica",
        "certifications_title": "Certificações",
        "aside_aria": "Informações complementares",
        "summary_title": "Resumo",
        "view_profile": "Ver perfil",
        "skills_title": "Competências técnicas",
        "courses_title": "Cursos e idiomas",
        "languages_aria": "Idiomas",
        "also_on_linkedin_title": "Também no LinkedIn",
        "linkedin_languages_aria": "Idiomas no LinkedIn",
        "linkedin_eyebrow": "no linkedin",
        "linkedin_title": "Publicações e insights",
        "linkedin_followers_prefix": "perfil com",
        "linkedin_followers_suffix": "seguidores",
        "linkedin_profile_link": "Ver perfil no LinkedIn",
        "posts_aria": "Últimos posts no LinkedIn",
        "read_full": "Ler texto completo",
        "post_tags_aria": "Tags do post",
        "view_linkedin": "Ver no LinkedIn",
        "linkedin_aside_aria": "Informações do LinkedIn",
        "linkedin_panel_title": "No LinkedIn",
        "fact_profile": "perfil",
        "fact_location": "localização",
        "fact_followers": "seguidores",
        "fact_captured": "captura",
        "top_skills_title": "Top skills no LinkedIn",
        "themes_title": "Temas acompanhados",
        "contact_eyebrow": "contato",
        "contact_title": "Vamos conversar?",
        "contact_lede": "Entre em contato por e-mail ou pelas redes profissionais.",
        "contact_email": "e-mail",
        "contact_phone": "telefone",
        "contact_location": "localização",
        "footer_note": "Portfólio e currículo gerados a partir do CV em PDF e dos projetos públicos do GitHub.",
        "footer_links_aria": "Links de contato",
        "footer_synced": "Dados sincronizados em",
        "projects_breadcrumb_aria": "Trilha de navegação",
        "breadcrumb_home": "Início",
        "breadcrumb_projects": "Projetos",
        "projects_page_title": "Todos os projetos",
        "projects_lede_with_total": "{count} projetos públicos sincronizados automaticamente do GitHub (de {total} repositórios públicos no perfil). Busque por nome, descrição, linguagem ou tag.",
        "projects_lede_without_total": "{count} projetos públicos sincronizados automaticamente do GitHub. Busque por nome, descrição, linguagem ou tag.",
        "stat_projects": "projetos listados",
        "stat_languages": "linguagens",
        "stat_stars": "estrelas",
        "stat_last_push": "último push",
        "projects_list_title": "Repositórios públicos",
        "back_highlights": "Voltar aos destaques",
        "filter_aria": "Filtrar projetos",
        "filter_search_label": "Buscar",
        "filter_search_placeholder": "Nome, descrição ou tag...",
        "filter_language_label": "Linguagem",
        "filter_tag_label": "Tag",
        "filter_all": "Todas",
        "filter_clear": "Limpar filtros",
        "filter_status_template": "Mostrando {visible} de {total} projetos",
        "noscript_note": "A busca e os filtros precisam de JavaScript; a lista completa continua disponível abaixo.",
        "empty_title": "Nenhum projeto encontrado",
        "empty_text": "Tente outra busca ou limpe os filtros para ver todos os repositórios.",
        "empty_button": "Todos os projetos",
        "language_none": "Sem linguagem",
        "fallback_project_desc": "Projeto público no GitHub.",
    },
    "en": {
        "site_name_suffix": "Portfolio & CV",
        "skip_link": "Skip to content",
        "brand_tag": "portfolio & cv",
        "home_word": "home",
        "nav_toggle_open": "Open navigation menu",
        "nav_toggle_close": "Close navigation menu",
        "nav_aria": "Main navigation",
        "nav_home": "Home",
        "nav_projects": "Projects",
        "nav_about": "About",
        "nav_contact": "Contact",
        "lang_switch_aria": "Language",
        "lang_pt_label": "PT",
        "lang_en_label": "EN",
        "lang_pt_name": "Português (PT-BR)",
        "lang_en_name": "English (EN)",
        "download_cv": "Download CV",
        "download_cv_aria": "Download CV as PDF",
        "download_cv_pdf": "Download CV as PDF",
        "cv_options_aria": "Choose CV language",
        "cv_primary_badge": "Primary",
        "cv_option_pt": "Português (PT-BR)",
        "cv_option_en": "English (EN)",
        "cv_pdf_hint": "PDF",
        "see_projects": "See projects",
        "social_aria": "Social & contact",
        "email_label": "Email",
        "portfolio_panel": "portfolio panel",
        "online": "online",
        "portrait_alt": "Portrait of",
        "routine": "routine",
        "data_to_decision": "data → decision",
        "stack_aria": "Stacks & tools",
        "stack_label": "stack & tools",
        "metrics_eyebrow": "numbers",
        "metrics_title": "Results in numbers",
        "metric_public_repos": "Public repositories",
        "metric_public_repos_detail": "Total on the GitHub profile",
        "metric_github_stars": "GitHub stars",
        "metric_github_stars_detail": "On public projects",
        "projects_eyebrow": "projects",
        "projects_title": "Featured projects",
        "projects_lede": "Public GitHub projects and résumé initiatives organized as highlights.",
        "all_projects_link": "See all projects",
        "github_featured_aria": "Featured GitHub projects",
        "badge_featured": "Featured",
        "badge_recent": "Recent",
        "project_tags_aria": "Project tags",
        "view_deploy": "View deploy",
        "stars_word": "stars",
        "updated_prefix": "updated",
        "cv_projects_eyebrow": "projects & leadership",
        "cv_projects_title": "From the résumé",
        "cv_projects_lede": "Applied research, academic initiative, and student leadership.",
        "cv_projects_aria": "Résumé projects and leadership",
        "view_github": "View on GitHub",
        "about_eyebrow": "about",
        "about_title": "About",
        "about_lede": "Experience, education, and tools gathered from the résumé.",
        "experience_title": "Professional experience",
        "also_on_linkedin": "also on LinkedIn",
        "education_title": "Education",
        "certifications_title": "Certifications",
        "aside_aria": "Supplementary information",
        "summary_title": "Summary",
        "view_profile": "View profile",
        "skills_title": "Technical skills",
        "courses_title": "Courses & languages",
        "languages_aria": "Languages",
        "also_on_linkedin_title": "Also on LinkedIn",
        "linkedin_languages_aria": "Languages on LinkedIn",
        "linkedin_eyebrow": "on linkedin",
        "linkedin_title": "Posts & insights",
        "linkedin_followers_prefix": "profile with",
        "linkedin_followers_suffix": "followers",
        "linkedin_profile_link": "View LinkedIn profile",
        "posts_aria": "Latest LinkedIn posts",
        "read_full": "Read full text",
        "post_tags_aria": "Post tags",
        "view_linkedin": "View on LinkedIn",
        "linkedin_aside_aria": "LinkedIn information",
        "linkedin_panel_title": "On LinkedIn",
        "fact_profile": "profile",
        "fact_location": "location",
        "fact_followers": "followers",
        "fact_captured": "captured",
        "top_skills_title": "Top skills on LinkedIn",
        "themes_title": "Topics followed",
        "contact_eyebrow": "contact",
        "contact_title": "Let's talk",
        "contact_lede": "Get in touch by email or professional networks.",
        "contact_email": "email",
        "contact_phone": "phone",
        "contact_location": "location",
        "footer_note": "Portfolio and résumé generated from the PDF CV and public GitHub projects.",
        "footer_links_aria": "Contact links",
        "footer_synced": "Data synced on",
        "projects_breadcrumb_aria": "Breadcrumb",
        "breadcrumb_home": "Home",
        "breadcrumb_projects": "Projects",
        "projects_page_title": "All projects",
        "projects_lede_with_total": "{count} public projects synced automatically from GitHub (out of {total} public repositories on the profile). Search by name, description, language, or tag.",
        "projects_lede_without_total": "{count} public projects synced automatically from GitHub. Search by name, description, language, or tag.",
        "stat_projects": "projects listed",
        "stat_languages": "languages",
        "stat_stars": "stars",
        "stat_last_push": "last push",
        "projects_list_title": "Public repositories",
        "back_highlights": "Back to highlights",
        "filter_aria": "Filter projects",
        "filter_search_label": "Search",
        "filter_search_placeholder": "Name, description, or tag...",
        "filter_language_label": "Language",
        "filter_tag_label": "Tag",
        "filter_all": "All",
        "filter_clear": "Clear filters",
        "filter_status_template": "Showing {visible} of {total} projects",
        "noscript_note": "Search and filters require JavaScript; the full list is still available below.",
        "empty_title": "No projects found",
        "empty_text": "Try another search or clear the filters to see all repositories.",
        "empty_button": "All projects",
        "language_none": "No language",
        "fallback_project_desc": "Public project on GitHub.",
    },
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

    for key in ("site_url", "cv_pdf", "cv_pdf_en", "github_username"):
        if key in curated and not isinstance(curated[key], str):
            errors.append(f"'{key}' deve ser string")

    if "en" in curated and not isinstance(curated["en"], dict):
        errors.append("'en' deve ser um objeto com traduções")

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


def validate_linkedin(data: Any) -> None:
    errors: list[str] = []
    if not isinstance(data, dict):
        raise BuildError("data/linkedin.json inválido: esperado um objeto JSON.")
    if not _is_nonempty_str(data.get("profile_url")):
        errors.append("'profile_url' ausente ou vazio")
    if not _is_nonempty_str(data.get("about")):
        errors.append("'about' ausente ou vazio")
    for key in (
        "about_en",
        "headline_en",
        "location_en",
        "name_en",
    ):
        if key in data and not isinstance(data[key], str):
            errors.append(f"'{key}' deve ser string")
    if "repost_themes_en" in data:
        value = data["repost_themes_en"]
        if not isinstance(value, list) or any(
            not _is_nonempty_str(item) for item in value
        ):
            errors.append("'repost_themes_en' deve ser uma lista de strings não vazias")
    for key in ("experience", "education", "certifications", "languages", "posts"):
        if not isinstance(data.get(key), list):
            errors.append(f"'{key}' deve ser uma lista")
    for key in ("repost_themes", "top_skills"):
        if key in data:
            value = data[key]
            if not isinstance(value, list) or any(
                not _is_nonempty_str(item) for item in value
            ):
                errors.append(f"'{key}' deve ser uma lista de strings não vazias")

    if "followers" in data and (
        not _is_int(data["followers"]) or data["followers"] < 0
    ):
        errors.append("'followers' deve ser inteiro >= 0")

    if isinstance(data.get("experience"), list):
        for idx, item in enumerate(data["experience"], start=1):
            if not isinstance(item, dict):
                errors.append(f"experience[{idx}] não é um objeto")
                continue
            for key in ("role", "org", "period"):
                if not _is_nonempty_str(item.get(key)):
                    errors.append(f"experience[{idx}].{key} ausente")
            if "description" in item and not isinstance(item["description"], str):
                errors.append(f"experience[{idx}].description deve ser string")
            if "location" in item and not isinstance(item["location"], str):
                errors.append(f"experience[{idx}].location deve ser string")

    if isinstance(data.get("education"), list):
        for idx, item in enumerate(data["education"], start=1):
            if not isinstance(item, dict):
                errors.append(f"education[{idx}] não é um objeto")
                continue
            for key in ("institution", "degree", "period"):
                if not _is_nonempty_str(item.get(key)):
                    errors.append(f"education[{idx}].{key} ausente")

    if isinstance(data.get("certifications"), list):
        for idx, item in enumerate(data["certifications"], start=1):
            if not isinstance(item, dict):
                errors.append(f"certifications[{idx}] não é um objeto")
                continue
            for key in ("name", "issuer", "date"):
                if not _is_nonempty_str(item.get(key)):
                    errors.append(f"certifications[{idx}].{key} ausente")
            for key in ("skills", "detail"):
                if key in item and not isinstance(item[key], str):
                    errors.append(f"certifications[{idx}].{key} deve ser string")

    if isinstance(data.get("languages"), list):
        for idx, item in enumerate(data["languages"], start=1):
            if (
                not isinstance(item, dict)
                or not _is_nonempty_str(item.get("language"))
                or not _is_nonempty_str(item.get("level"))
            ):
                errors.append(f"languages[{idx}] precisa de language e level")

    if isinstance(data.get("posts"), list):
        if not data["posts"]:
            errors.append("'posts' deve ser uma lista não vazia")
        for idx, item in enumerate(data["posts"], start=1):
            if not isinstance(item, dict):
                errors.append(f"posts[{idx}] não é um objeto")
                continue
            for key in ("id", "title", "text", "date_label"):
                if not _is_nonempty_str(item.get(key)):
                    errors.append(f"posts[{idx}].{key} ausente")
            tags = item.get("tags", [])
            if not isinstance(tags, list) or any(not _is_nonempty_str(t) for t in tags):
                errors.append(f"posts[{idx}].tags deve ser uma lista de strings")

    if errors:
        raise BuildError("data/linkedin.json inválido: " + "; ".join(errors) + ".")


# ---------------------------------------------------------------------------
# Traduções/merge de dados PT -> EN
# ---------------------------------------------------------------------------


def localize_curated(curated: dict[str, Any], lang: str) -> dict[str, Any]:
    """Aplica as traduções EN definidas em ``curated['en']`` sobre uma cópia."""
    if lang == "pt":
        return curated
    clone = copy.deepcopy(curated)
    en = curated.get("en") if isinstance(curated.get("en"), dict) else {}

    en_overrides = en.get("project_overrides") if isinstance(en.get("project_overrides"), dict) else {}
    en_overrides_lower = {
        str(key).lower(): value for key, value in en_overrides.items()
    }
    overrides = clone.get("project_overrides")
    if isinstance(overrides, dict):
        for name, base in overrides.items():
            trans = en_overrides.get(name) or en_overrides_lower.get(str(name).lower())
            if isinstance(trans, dict) and isinstance(base, dict):
                for key in ("title", "description", "category", "deploy"):
                    if key in trans:
                        base[key] = trans[key]
                if "tags" in trans:
                    base["tags"] = trans["tags"]

    if isinstance(en.get("hero_metrics"), list) and en["hero_metrics"]:
        clone["hero_metrics"] = copy.deepcopy(en["hero_metrics"])
    if isinstance(en.get("stack"), list) and en["stack"]:
        clone["stack"] = copy.deepcopy(en["stack"])
    return clone


def localize_linkedin(linkedin: dict[str, Any], lang: str) -> dict[str, Any]:
    """Aplica os campos ``*_en`` de ``data/linkedin.json`` sobre uma cópia."""
    if lang == "pt":
        return linkedin
    clone = copy.deepcopy(linkedin)

    def pick(item: dict[str, Any], key: str) -> None:
        en_key = f"{key}_en"
        if en_key in item and item.get(en_key) is not None:
            item[key] = item[en_key]

    for key in ("name", "headline", "location", "about", "source"):
        pick(clone, key)

    list_map = {
        "experience": ("role", "org", "period", "location", "description"),
        "education": ("institution", "degree", "period", "description"),
        "certifications": ("name", "issuer", "date", "skills", "detail"),
        "languages": ("language", "level"),
        "posts": ("title", "date_label", "tags", "text"),
    }
    for list_key, fields in list_map.items():
        items = clone.get(list_key)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    for field in fields:
                        pick(item, field)

    if isinstance(clone.get("repost_themes_en"), list):
        clone["repost_themes"] = clone["repost_themes_en"]
    if isinstance(clone.get("top_skills_en"), list):
        clone["top_skills"] = clone["top_skills_en"]
    return clone


def validate_linkedin_translations(linkedin: dict[str, Any]) -> None:
    """Valida tipos básicos dos campos ``*_en`` opcionais do LinkedIn."""
    errors: list[str] = []
    for list_key, fields in {
        "experience": ("role", "org", "period", "location", "description"),
        "education": ("institution", "degree", "period", "description"),
        "certifications": ("name", "issuer", "date", "skills", "detail"),
        "languages": ("language", "level"),
        "posts": ("title", "date_label", "tags", "text"),
    }.items():
        items = linkedin.get(list_key)
        if not isinstance(items, list):
            continue
        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            for field in fields:
                en_key = f"{field}_en"
                if en_key not in item:
                    continue
                value = item[en_key]
                if field == "tags":
                    if not isinstance(value, list) or any(
                        not _is_nonempty_str(tag) for tag in value
                    ):
                        errors.append(f"{list_key}[{idx}].{en_key} deve ser lista de strings")
                elif not isinstance(value, str):
                    errors.append(f"{list_key}[{idx}].{en_key} deve ser string")
    if errors:
        raise BuildError("data/linkedin.json inválido: " + "; ".join(errors) + ".")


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


def format_month_year(value: Any, lang: str = "pt") -> str:
    dt = _parse_iso(value)
    if not dt:
        return ""
    if lang == "en":
        return f"{MONTHS_EN[dt.month - 1]} {dt.year}"
    return f"{MONTHS_PT[dt.month - 1]}/{dt.year}"


def format_date_pt(value: Any) -> str:
    dt = _parse_iso(value)
    if not dt:
        return ""
    return f"{dt.day:02d}/{dt.month:02d}/{dt.year}"


def format_date(value: Any, lang: str = "pt") -> str:
    dt = _parse_iso(value)
    if not dt:
        return ""
    if lang == "en":
        return f"{MONTHS_EN[dt.month - 1]} {dt.day}, {dt.year}"
    return f"{dt.day:02d}/{dt.month:02d}/{dt.year}"


def excerpt(text: str, limit: int = 160) -> str:
    text = collapse_ws(text)
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,.;:")
    return (cut or text[: limit - 1]) + "…"


# ---------------------------------------------------------------------------
# LinkedIn: tradução/formatção dos dados capturados
# ---------------------------------------------------------------------------

LINKEDIN_MONTHS_PT = {
    "jan": "jan",
    "feb": "fev",
    "mar": "mar",
    "apr": "abr",
    "may": "mai",
    "jun": "jun",
    "jul": "jul",
    "aug": "ago",
    "sep": "set",
    "oct": "out",
    "nov": "nov",
    "dec": "dez",
}
LINKEDIN_LANGUAGES_PT = {
    "Portuguese": "Português",
    "English": "Inglês",
    "Spanish": "Espanhol",
    "French": "Francês",
    "German": "Alemão",
    "Italian": "Italiano",
}


def format_linkedin_date(value: Any, lang: str = "pt") -> str:
    """Converte datas do LinkedIn (ex.: 'Oct 2026') para pt-BR; em EN mantém."""
    text = str(value or "").strip()
    if not text:
        return ""
    if lang == "en":
        return text

    def repl(match: re.Match[str]) -> str:
        month = LINKEDIN_MONTHS_PT[match.group(1).lower()[:3]]
        return f"{month}/{match.group(2)}"

    return re.sub(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{4})\b",
        repl,
        text,
        flags=re.IGNORECASE,
    )


def format_linkedin_period(value: Any, lang: str = "pt") -> str:
    """Formata períodos do LinkedIn: remove duração após '·' e converte meses."""
    text = str(value or "").strip()
    if "·" in text:
        text = text.split("·", 1)[0].strip()
    text = format_linkedin_date(text, lang)
    match = re.match(r"^(?P<a>.+?)\s*[–-]\s*(?P<b>.+)$", text)
    if match:
        left, right = match.group("a").strip(), match.group("b").strip()
        if left == right:
            return left
    return text


def simplify_linkedin_location(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if "·" in text:
        text = text.split("·", 1)[0].strip()
    text = text.replace(", Brazil", "").replace(", Brasil", "")
    text = text.replace("Santa Catarina", "SC").replace("São Paulo", "SP")
    return collapse_ws(text)


def translate_linkedin_language(name: Any, lang: str = "pt") -> str:
    raw = str(name or "").strip()
    if lang == "en":
        return raw
    return LINKEDIN_LANGUAGES_PT.get(raw, raw)


def translate_linkedin_level(level: Any, lang: str = "pt") -> str:
    raw = str(level or "").strip()
    if lang == "en":
        return raw
    lowered = raw.lower()
    if lowered == "native":
        return "nativo"
    if lowered.startswith("full professional"):
        return "proficiência profissional plena"
    if lowered.startswith("professional working"):
        return "proficiência profissional"
    if lowered.startswith("limited working"):
        return "proficiência limitada"
    if lowered.startswith("elementary proficiency"):
        suffix = ""
        paren = re.search(r"\(([^)]+)\)", raw)
        if paren:
            detail = paren.group(1).replace("Duolingo Score", "Duolingo")
            suffix = f" ({detail})"
        return "básico" + suffix
    return raw


def build_linkedin_view(
    linkedin: dict[str, Any], lang: str = "pt"
) -> dict[str, Any]:
    posts: list[dict[str, Any]] = []
    for post in linkedin.get("posts", []):
        raw_text = str(post.get("text") or "").replace("\r\n", "\n").strip()
        collapsed = collapse_ws(raw_text)
        has_more = len(collapsed) > 220
        posts.append(
            {
                "id": str(post.get("id") or ""),
                "title": str(post.get("title") or "").strip(),
                "date_label": str(post.get("date_label") or "").strip(),
                "tags": [str(tag).strip() for tag in post.get("tags", []) if str(tag).strip()],
                "text": raw_text,
                "excerpt": excerpt(collapsed, 220) if has_more else raw_text,
                "has_more": has_more,
            }
        )

    certifications: list[dict[str, Any]] = []
    for cert in linkedin.get("certifications", []):
        skills_raw = str(cert.get("skills") or "")
        skills = [collapse_ws(part) for part in skills_raw.split(",") if collapse_ws(part)]
        certifications.append(
            {
                "name": str(cert.get("name") or "").strip(),
                "issuer": str(cert.get("issuer") or "").strip(),
                "date_raw": str(cert.get("date") or "").strip(),
                "date_label": format_linkedin_date(cert.get("date"), lang),
                "skills": skills,
                "detail": collapse_ws(str(cert.get("detail") or "")),
            }
        )

    languages: list[dict[str, Any]] = []
    for lang_item in linkedin.get("languages", []):
        languages.append(
            {
                "language": translate_linkedin_language(
                    lang_item.get("language"), lang
                ),
                "language_raw": str(lang_item.get("language") or "").strip(),
                "level_raw": str(lang_item.get("level") or "").strip(),
                "level_label": translate_linkedin_level(
                    lang_item.get("level"), lang
                ),
            }
        )

    return {
        "posts": posts,
        "certifications": certifications,
        "languages": languages,
        "top_skills": [
            str(item).strip() for item in linkedin.get("top_skills", []) if str(item).strip()
        ],
        "repost_themes": [
            str(item).strip()
            for item in linkedin.get("repost_themes", [])
            if str(item).strip()
        ],
        "captured_label": format_date(linkedin.get("captured_at"), lang),
        "location_label": simplify_linkedin_location(linkedin.get("location")),
    }


def _linkedin_experience_item(
    exp: dict[str, Any], lang: str = "pt"
) -> dict[str, Any]:
    description = str(exp.get("description") or "").strip()
    bullets = [collapse_ws(line) for line in description.split("\n") if collapse_ws(line)]
    org = str(exp.get("org") or "").strip()
    period = format_linkedin_period(exp.get("period"), lang)
    return {
        "role": str(exp.get("role") or "").strip(),
        "company": org,
        "period": period,
        "location": simplify_linkedin_location(exp.get("location")),
        "bullets": bullets,
        "source": "LinkedIn",
        "source_label": TRANSLATIONS[lang]["also_on_linkedin"],
    }


def build_timeline(
    cv: dict[str, Any], linkedin: dict[str, Any], lang: str = "pt"
) -> list[dict[str, Any]]:
    """Merge da experiência: CV é primário; extras do LinkedIn entram marcados."""
    timeline: list[dict[str, Any]] = []
    for job in cv.get("experience", []):
        timeline.append(
            {
                "role": job["role"],
                "company": job["company"],
                "period": job["period"],
                "location": "",
                "bullets": list(job.get("bullets", [])),
                "source": "CV",
                "source_label": "",
            }
        )

    cv_projects = cv.get("projects", [])
    has_leadership_cv = any(
        str(p.get("kind")) == "leadership" or "caart" in str(p.get("title", "")).lower()
        for p in cv_projects
    )
    has_research_cv = any(
        str(p.get("kind")) == "research" or "pibic" in str(p.get("title", "")).lower()
        for p in cv_projects
    )

    for exp in linkedin.get("experience", []):
        role = str(exp.get("role") or "").strip()
        org = str(exp.get("org") or "").strip()
        role_l = strip_accents(role).lower()
        org_l = strip_accents(org).lower()
        if "arteris" in org_l:
            continue  # CV é a fonte primária das experiências na Arteris
        if ("student union" in org_l or role_l == "president") and has_leadership_cv:
            continue  # enriquece o card do CAART vindo do CV
        if (
            "cnpq" in org_l
            or "iniciation" in role_l
            or "initiation" in role_l
            or "iniciação" in role_l
        ) and has_research_cv:
            continue  # enriquece o card do PIBIC vindo do CV
        timeline.append(_linkedin_experience_item(exp, lang))

    return timeline


def build_education_view(
    cv: dict[str, Any], linkedin: dict[str, Any], lang: str = "pt"
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for edu in cv.get("education", []):
        items.append(
            {
                "degree": edu["degree"],
                "institution": edu["institution"],
                "period": edu["period"],
                "source": "CV",
                "note": edu.get("note", ""),
            }
        )
    existing = {
        (collapse_ws(str(e.get("institution", ""))) + " " + collapse_ws(str(e.get("degree", "")))).lower()
        for e in cv.get("education", [])
    }
    for edu in linkedin.get("education", []):
        institution = collapse_ws(str(edu.get("institution") or ""))
        degree = collapse_ws(str(edu.get("degree") or ""))
        key = f"{institution} {degree}".lower()
        inst_l = strip_accents(institution).lower()
        # Unicamp, Etec e University of La Verne já estão no CV (fonte primária).
        if key in existing or any(
            marker in inst_l
            for marker in ("unicamp", "estadual de campinas", "etec", "técnica estadual", "tecnica estadual", "la verne")
        ):
            continue
        items.append(
            {
                "degree": degree,
                "institution": institution,
                "period": format_linkedin_period(edu.get("period"), lang),
                "source": "LinkedIn",
                "note": "",
            }
        )
    return items


def build_linkedin_project_notes(
    cv: dict[str, Any], linkedin: dict[str, Any], lang: str = "pt"
) -> dict[str, str]:
    """Notas complementares do LinkedIn para projetos/liderança já presentes no CV."""
    notes: dict[str, str] = {}
    president = None
    pibic = None
    for exp in linkedin.get("experience", []):
        role_l = strip_accents(str(exp.get("role") or "")).lower()
        org_l = strip_accents(str(exp.get("org") or "")).lower()
        if "student union" in org_l or role_l == "president":
            president = exp
        if "cnpq" in org_l or "iniciation" in role_l or "initiation" in role_l:
            pibic = exp

    for project in cv.get("projects", []):
        title_l = strip_accents(str(project.get("title") or "")).lower()
        kind = str(project.get("kind") or "")
        note_parts: list[str] = []
        if (kind == "leadership" or "caart" in title_l) and president:
            org = str(president.get("org") or "").split("·", 1)[0].strip()
            period = format_linkedin_period(president.get("period"), lang)
            desc = collapse_ws(str(president.get("description") or ""))
            if lang == "en":
                detail = f"Student Association / {org} · also on LinkedIn: {period}"
            else:
                detail = f"Centro Acadêmico / {org} · também no LinkedIn: {period}"
            if desc:
                detail += f" — {desc}"
            note_parts.append(detail)
        if (kind == "research" or "pibic" in title_l) and pibic:
            period = format_linkedin_period(pibic.get("period"), lang)
            org = str(pibic.get("org") or "").split("·", 1)[0].strip()
            if lang == "en":
                detail = f"CNPq scholar · {period}"
                if org:
                    detail += f" ({org})"
                detail += " — also on LinkedIn"
            else:
                detail = f"Bolsista CNPq · {period}"
                if org:
                    detail += f" ({org})"
                detail += " — também no LinkedIn"
            note_parts.append(detail)
        if note_parts:
            notes[str(project.get("id") or project.get("title"))] = " ".join(note_parts)
    return notes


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
    if len(words) >= 3:
        return "".join(word[0] for word in words[:3]).upper()
    return (words[0][0] + words[-1][0]).upper()


def resolve_cv_pdf(curated: dict[str, Any], lang: str = "pt") -> Path:
    if lang == "en":
        configured = curated.get("cv_pdf_en") or (
            DEFAULT_CV_PDF_EN.relative_to(BASE_DIR).as_posix()
        )
        path = (BASE_DIR / configured).resolve()
        try:
            path.relative_to(BASE_DIR)
        except ValueError as exc:
            raise BuildError(
                f"data/curated.json inválido: cv_pdf_en deve ficar dentro do repositório ({configured})."
            ) from exc
        if not path.is_file():
            raise BuildError(f"PDF do CV EN não encontrado: {configured}")
        return path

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


def validate_required_assets(cv_pdf: Path, extra_pdfs: tuple[Path, ...] = ()) -> None:
    required = [
        cv_pdf,
        *extra_pdfs,
        ASSETS_DIR / "img" / "andrey-linkedin.jpg",
        ASSETS_DIR / "img" / "favicon.svg",
        ASSETS_DIR / "css" / "site.css",
        ASSETS_DIR / "js" / "site.js",
    ]
    missing = [display_path(path) for path in required if not path.is_file()]
    if missing:
        raise BuildError("Arquivos estáticos obrigatórios ausentes: " + ", ".join(missing))


def build_metrics(
    cv: dict[str, Any],
    stats: dict[str, Any],
    curated: dict[str, Any],
    lang: str = "pt",
) -> list[dict[str, str]]:
    t = TRANSLATIONS[lang]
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
        for idx, item in enumerate(derive_metrics_from_cv(cv, lang=lang)):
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
            "label": t["metric_public_repos"],
            "detail": t["metric_public_repos_detail"],
            "source": "github",
        }
    ]
    stars = int(stats.get("stars") or 0)
    if stars > 0:
        dynamic.append(
            {
                "value": str(stars),
                "label": t["metric_github_stars"],
                "detail": t["metric_github_stars_detail"],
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
                "tools",
                "technologies",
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
    projects_data: dict[str, Any],
    curated: dict[str, Any],
    username: str,
    lang: str = "pt",
) -> dict[str, Any]:
    t = TRANSLATIONS[lang]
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
            str(
                override.get("description")
                or project.get("description")
                or t["fallback_project_desc"]
            )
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
        language_label = str(language) if language else t["language_none"]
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
            "pushed_label": format_month_year(pushed_at, lang),
            "pushed_date": format_date(pushed_at, lang),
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

    total_public = stats.get("total_public", 0)
    lede_template = (
        t["projects_lede_with_total"]
        if total_public > len(all_projects)
        else t["projects_lede_without_total"]
    )
    lede = lede_template.format(count=len(all_projects), total=total_public)
    summary = {
        "count": len(all_projects),
        "total_public": total_public,
        "languages": len(languages_filter),
        "stars": sum(item["stars"] for item in all_projects),
        "latest_push_label": format_month_year(stats.get("latest_push"), lang),
        "lede": lede,
    }
    return {
        "all_projects": all_projects,
        "github_featured": github_featured,
        "languages_filter": languages_filter,
        "tags_filter": tags_filter,
        "projects_summary": summary,
    }


def build_cv_projects(
    cv: dict[str, Any],
    linkedin_notes: dict[str, str] | None = None,
    lang: str = "pt",
) -> list[dict[str, Any]]:
    notes = linkedin_notes or {}
    labels = CV_KIND_LABELS_BY_LANG.get(lang, CV_KIND_LABELS)
    default_label = labels["project"]
    projects: list[dict[str, Any]] = []
    for item in cv.get("projects", []):
        kind = str(item.get("kind") or "project")
        tone = CV_KIND_TONES.get(kind, "neutral")
        links = item.get("links") or ([item["link"]] if item.get("link") else [])
        projects.append(
            {
                **item,
                "link": item.get("link") or (links[0] if links else None),
                "kind_label": labels.get(kind, default_label),
                "tone": tone,
                "note": notes.get(str(item.get("id") or item.get("title")), ""),
            }
        )
    return projects


def build_view_model(
    cv: dict[str, Any],
    projects_data: dict[str, Any],
    curated: dict[str, Any],
    linkedin: dict[str, Any],
    *,
    lang: str = "pt",
    now: datetime | None = None,
) -> dict[str, Any]:
    if lang not in LANG_CONFIG:
        raise BuildError(f"Idioma não suportado: {lang}")
    t = TRANSLATIONS[lang]
    config = LANG_CONFIG[lang]
    validate_cv(cv)
    validate_projects_data(projects_data)
    validate_curated(curated)
    validate_linkedin(linkedin)
    validate_linkedin_translations(linkedin)
    curated_l = localize_curated(curated, lang)
    linkedin_l = localize_linkedin(linkedin, lang)
    if lang != "pt":
        validate_curated(curated_l)
        validate_linkedin(linkedin_l)
    now = now or datetime.now(timezone.utc)

    pt_pdf_path = resolve_cv_pdf(curated, "pt")
    en_pdf_path = resolve_cv_pdf(curated, "en")
    primary_pdf_path = en_pdf_path if lang == "en" else pt_pdf_path
    other_pdf_path = pt_pdf_path if lang == "en" else en_pdf_path
    validate_required_assets(primary_pdf_path, (other_pdf_path,))

    asset_prefix = "../" if config["page_dir"] else ""
    cv_pdf_url = asset_prefix + primary_pdf_path.relative_to(BASE_DIR).as_posix()

    def download_item(code: str, label: str, hreflang: str, path: Path) -> dict[str, Any]:
        return {
            "code": code,
            "label": label,
            "hreflang": hreflang,
            "url": asset_prefix + path.relative_to(BASE_DIR).as_posix(),
            "filename": path.name,
            "primary": code == lang,
        }

    cv_downloads = [
        download_item("pt", t["cv_option_pt"], "pt-BR", pt_pdf_path),
        download_item("en", t["cv_option_en"], "en", en_pdf_path),
    ]
    if lang == "en":
        cv_downloads.reverse()

    username = (
        str(curated.get("github_username") or "").strip()
        or str(projects_data.get("username") or "").strip()
        or DEFAULT_USERNAME
    )
    projects_view = build_projects_view(projects_data, curated_l, username, lang)
    headline_parts = derived_headline_parts(cv)
    headline_display = ", ".join(headline_parts)
    contact = build_contact(cv["contact"])
    location = cv["location"]
    location_full = str(location.get("full") or location.get("short") or "")
    location_short = str(location.get("short") or location_full)

    site_url = str(curated.get("site_url") or "").strip().rstrip("/")
    avatar_url = asset_prefix + "assets/img/andrey-linkedin.jpg"
    og_image = (
        f"{site_url}/assets/img/andrey-linkedin.jpg"
        if site_url
        else "assets/img/andrey-linkedin.jpg"
    )

    stats = projects_data["stats"]
    metrics = build_metrics(cv, stats, curated_l, lang)
    stack = build_stack(cv, curated_l)
    linkedin_view = build_linkedin_view(linkedin_l, lang)
    linkedin_project_notes = build_linkedin_project_notes(cv, linkedin_l, lang)
    cv_projects = build_cv_projects(cv, linkedin_project_notes, lang)
    timeline = build_timeline(cv, linkedin_l, lang)
    education_view = build_education_view(cv, linkedin_l, lang)
    hero_lede = str(linkedin_l.get("about") or cv["summary"]).strip()
    about_text = str(linkedin_l.get("about") or cv["summary"]).strip()

    linkedin_lede_base = (
        "Original posts and topics followed on LinkedIn"
        if lang == "en"
        else "Posts originais e temas acompanhados no LinkedIn"
    )
    followers = linkedin_l.get("followers")
    if followers:
        linkedin_lede = (
            f"{linkedin_lede_base} — {t['linkedin_followers_prefix']} "
            f"{followers} {t['linkedin_followers_suffix']}."
        )
    else:
        linkedin_lede = linkedin_lede_base

    updated_candidates = [
        (cv.get("source") or {}).get("extracted_at"),
        projects_data.get("generated_at"),
    ]
    parsed_updates = [dt for dt in (_parse_iso(value) for value in updated_candidates) if dt]
    latest_update = max(parsed_updates) if parsed_updates else now
    updated_label = format_date(latest_update.isoformat(), lang)
    updated_iso = latest_update.date().isoformat()

    nav = [
        {"label": t["nav_home"], "href": "#inicio"},
        {"label": t["nav_projects"], "href": "#projetos"},
        {"label": t["nav_about"], "href": "#sobre"},
        {"label": t["nav_contact"], "href": "#contato"},
    ]

    favicon_url = asset_prefix + "assets/img/favicon.svg"
    css_url = asset_prefix + "assets/css/site.css"
    js_url = asset_prefix + "assets/js/site.js"

    site = {
        "url": site_url,
        "name": cv["name"],
        "monogram": derive_monogram(cv["name"]),
        "headline": headline_display,
        "headline_parts": headline_parts,
        "meta_description": excerpt(f"{cv['name']}: {headline_display}. {hero_lede}", 160),
        "og_image": og_image,
        "avatar_url": avatar_url,
        "favicon_url": favicon_url,
        "css_url": css_url,
        "js_url": js_url,
        "cv_pdf_url": cv_pdf_url,
        "cv_pdf_filename": primary_pdf_path.name,
        "updated_label": updated_label,
        "updated_iso": updated_iso,
        "year": now.year,
    }
    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": cv["name"],
        "jobTitle": headline_display,
        "description": hero_lede,
        "image": og_image,
        "email": contact.get("email"),
        "address": {"@type": "PostalAddress", "addressLocality": location_full},
        "sameAs": [contact.get("github"), contact.get("linkedin")],
    }
    if site_url:
        person["url"] = f"{site_url}/en/" if lang == "en" else f"{site_url}/"
    person_jsonld = json.dumps(person, ensure_ascii=False).replace("</", "<\\/")

    model: dict[str, Any] = {
        "lang": lang,
        "html_lang": config["html_lang"],
        "og_locale": config["og_locale"],
        "t": t,
        "asset_prefix": asset_prefix,
        "cv": cv,
        "curated": curated_l,
        "projects_data": projects_data,
        "stats": stats,
        "site": site,
        "name": cv["name"],
        "monogram": site["monogram"],
        "headline": headline_display,
        "headline_parts": headline_parts,
        "summary": cv["summary"],
        "hero_lede": hero_lede,
        "about_text": about_text,
        "linkedin": linkedin_l,
        "linkedin_view": linkedin_view,
        "linkedin_posts": linkedin_view["posts"],
        "linkedin_certifications": linkedin_view["certifications"],
        "linkedin_languages": linkedin_view["languages"],
        "linkedin_top_skills": linkedin_view["top_skills"],
        "linkedin_repost_themes": linkedin_view["repost_themes"],
        "linkedin_lede": linkedin_lede,
        "linkedin_captured_label": linkedin_view["captured_label"],
        "linkedin_location_label": linkedin_view["location_label"],
        "timeline": timeline,
        "education_view": education_view,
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
        "cv_pdf_filename": primary_pdf_path.name,
        "cv_downloads": cv_downloads,
        "avatar_url": avatar_url,
        "favicon_url": favicon_url,
        "css_url": css_url,
        "js_url": js_url,
        "site_url": site_url,
        "og_image": og_image,
        "nav": nav,
    }
    return model


def _page_context(model: dict[str, Any], page: str) -> dict[str, Any]:
    ctx = dict(model)
    name = model["name"]
    site_url = model["site_url"]
    lang = model["lang"]
    t = model["t"]
    is_en = lang == "en"

    if site_url:
        base = f"{site_url}/en/" if is_en else f"{site_url}/"
        projects_url = f"{site_url}/en/projetos.html" if is_en else f"{site_url}/projetos.html"
        pt_home_url = f"{site_url}/"
        en_home_url = f"{site_url}/en/"
        pt_projects_url = f"{site_url}/projetos.html"
        en_projects_url = f"{site_url}/en/projetos.html"
    else:
        base = ""
        projects_url = ""
        pt_home_url = en_home_url = pt_projects_url = en_projects_url = ""

    if page == "home":
        canonical = base
        og_url = base
        alternate_urls = {
            "pt-BR": pt_home_url,
            "en": en_home_url,
            "x-default": pt_home_url,
        }
        # Caminhos relativos equivalentes entre PT e EN.
        pt_switch = "../index.html" if is_en else "index.html"
        en_switch = "index.html" if is_en else "en/index.html"
        nav = [
            {"label": t["nav_home"], "href": "#inicio", "active": False},
            {"label": t["nav_projects"], "href": "#projetos", "active": False},
            {"label": t["nav_about"], "href": "#sobre", "active": False},
            {"label": t["nav_contact"], "href": "#contato", "active": False},
        ]
        ctx.update(
            {
                "page": "home",
                "page_title": f"{name} — {model['headline']}",
                "meta_description": model["site"]["meta_description"],
                "canonical": canonical,
                "og_url": og_url,
                "alternates": [
                    {"hreflang": key, "href": value}
                    for key, value in alternate_urls.items()
                ],
                "lang_switch": {
                    "aria_label": t["lang_switch_aria"],
                    "links": [
                        {
                            "code": "pt",
                            "label": t["lang_pt_label"],
                            "name": t["lang_pt_name"],
                            "lang_attr": "pt-BR",
                            "href": pt_switch,
                            "current": not is_en,
                        },
                        {
                            "code": "en",
                            "label": t["lang_en_label"],
                            "name": t["lang_en_name"],
                            "lang_attr": "en",
                            "href": en_switch,
                            "current": is_en,
                        },
                    ],
                },
                "nav": nav,
            }
        )
    elif page == "projects":
        count = model["projects_summary"]["count"]
        canonical = projects_url
        og_url = projects_url
        alternate_urls = {
            "pt-BR": pt_projects_url,
            "en": en_projects_url,
            "x-default": pt_projects_url,
        }
        pt_switch = "../projetos.html" if is_en else "projetos.html"
        en_switch = "projetos.html" if is_en else "en/projetos.html"
        if is_en:
            page_title = f"Projects — {name}"
            meta_description = (
                f"Complete list of the {count} public projects by {name} on GitHub, "
                "with search and filtering by language and tags."
            )
        else:
            page_title = f"Projetos — {name}"
            meta_description = (
                f"Lista completa dos {count} projetos públicos de {name} no GitHub, "
                "com busca e filtro por linguagem e tags."
            )
        ctx.update(
            {
                "page": "projects",
                "page_title": page_title,
                "meta_description": meta_description,
                "canonical": canonical,
                "og_url": og_url,
                "filter_status_initial": t["filter_status_template"].format(
                    visible=count, total=count
                ),
                "alternates": [
                    {"hreflang": key, "href": value}
                    for key, value in alternate_urls.items()
                ],
                "lang_switch": {
                    "aria_label": t["lang_switch_aria"],
                    "links": [
                        {
                            "code": "pt",
                            "label": t["lang_pt_label"],
                            "name": t["lang_pt_name"],
                            "lang_attr": "pt-BR",
                            "href": pt_switch,
                            "current": not is_en,
                        },
                        {
                            "code": "en",
                            "label": t["lang_en_label"],
                            "name": t["lang_en_name"],
                            "lang_attr": "en",
                            "href": en_switch,
                            "current": is_en,
                        },
                    ],
                },
                "nav": [
                    {"label": t["nav_home"], "href": "index.html#inicio", "active": False},
                    {"label": t["nav_projects"], "href": "#projetos", "active": True},
                    {"label": t["nav_about"], "href": "index.html#sobre", "active": False},
                    {"label": t["nav_contact"], "href": "index.html#contato", "active": False},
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
    prefix = "en/" if model.get("lang") == "en" else ""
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
        rendered[prefix + filename] = html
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
    cv = read_json(data_dir / "cv.json", label="cv.json")
    cv_en = read_json(data_dir / "cv_en.json", label="cv_en.json")
    projects_data = read_json(data_dir / "projects.json", label="projects.json")
    curated = read_json(data_dir / "curated.json", label="curated.json")
    linkedin = read_json(data_dir / "linkedin.json", label="linkedin.json")

    model_pt = build_view_model(cv, projects_data, curated, linkedin, lang="pt", now=now)
    model_en = build_view_model(cv_en, projects_data, curated, linkedin, lang="en", now=now)
    rendered = render_html(model_pt, templates_dir=templates_dir)
    rendered.update(render_html(model_en, templates_dir=templates_dir))
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    # Só grava depois de validar e renderizar as quatro páginas com sucesso.
    for filename, html in rendered.items():
        write_text_atomic(output_dir / filename, html)
    if not quiet:
        print(
            f"Site gerado em {display_path(output_dir)}: index.html, projetos.html, "
            f"en/index.html e en/projetos.html "
            f"({model_pt['projects_summary']['count']} projetos, "
            f"{len(model_pt['github_featured'])} em destaque no grid)."
        )
    return rendered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Gera index.html, projetos.html, en/index.html e en/projetos.html "
            "a partir de data/*.json e templates/."
        )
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
