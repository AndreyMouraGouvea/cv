"""Testes do build do site estático: estrutura, links, dados e falhas seguras."""

from __future__ import annotations

import copy
import html
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

try:
    import build_site
    import sync_cv
except ImportError:  # pragma: no cover
    from scripts import build_site, sync_cv  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


class TagBalanceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs) -> None:
        return

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_TAGS:
            return
        if not self.stack:
            self.errors.append(f"fechamento sem abertura: </{tag}>")
        elif self.stack[-1] != tag:
            self.errors.append(
                f"fechamento fora de ordem: esperava </{self.stack[-1]}>, veio </{tag}>"
            )
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
        else:
            self.stack.pop()


class RefParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.refs: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        for name, value in attrs:
            if name in {"href", "src"} and value:
                self.refs.append(value)


def load_real_data():
    cv = json.loads((DATA_DIR / "cv.json").read_text(encoding="utf-8"))
    projects = json.loads((DATA_DIR / "projects.json").read_text(encoding="utf-8"))
    curated = json.loads((DATA_DIR / "curated.json").read_text(encoding="utf-8"))
    linkedin = json.loads((DATA_DIR / "linkedin.json").read_text(encoding="utf-8"))
    return cv, projects, curated, linkedin


def load_real_cv_en():
    return json.loads((DATA_DIR / "cv_en.json").read_text(encoding="utf-8"))


def make_project(name: str, pushed_at: str, **overrides):
    data = {
        "name": name,
        "full_name": f"TestUser/{name}",
        "description": f"Descrição original de {name}",
        "language": "Python",
        "stars": 0,
        "url": f"https://github.com/TestUser/{name}",
        "homepage": None,
        "topics": [],
        "tags": ["Python"],
        "pushed_at": pushed_at,
        "created_at": pushed_at,
        "is_fork": False,
        "is_archived": False,
        "category": None,
    }
    data.update(overrides)
    return data


def make_projects_data(projects, *, total_public=10, stars=0):
    return {
        "schema_version": 1,
        "username": "TestUser",
        "generated_at": "2026-12-26T12:00:00Z",
        "stats": {
            "username": "TestUser",
            "total_public": total_public,
            "visible_projects": len(projects),
            "forks_excluded": 0,
            "archived_excluded": 0,
            "hidden_excluded": 0,
            "excluded_by_name": 0,
            "stars": stars,
            "languages": [{"name": "Python", "count": len(projects), "percent": 100.0}],
            "latest_push": "2026-12-26T12:00:00Z",
            "hidden_repos": [],
        },
        "projects": projects,
    }


class TestRealBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cv, cls.projects_data, cls.curated, cls.linkedin = load_real_data()
        cls.cv_en = load_real_cv_en()
        cls.model = build_site.build_view_model(
            cls.cv, cls.projects_data, cls.curated, cls.linkedin
        )
        cls.model_en = build_site.build_view_model(
            cls.cv_en, cls.projects_data, cls.curated, cls.linkedin, lang="en"
        )
        cls.rendered_pt = build_site.render_html(cls.model)
        cls.rendered_en = build_site.render_html(cls.model_en)
        cls.rendered = {**cls.rendered_pt, **cls.rendered_en}
        cls.index = cls.rendered_pt["index.html"]
        cls.projetos = cls.rendered_pt["projetos.html"]
        cls.index_en = cls.rendered_en["en/index.html"]
        cls.projetos_en = cls.rendered_en["en/projetos.html"]

    def test_required_sections_and_metadata_index(self) -> None:
        html_text = self.index
        self.assertIn('<html lang="pt-BR">', html_text)
        for element_id in ("inicio", "projetos", "sobre", "linkedin", "contato", "conteudo"):
            self.assertIn(f'id="{element_id}"', html_text)
        self.assertIn("Baixar CV", html_text)
        self.assertIn('name="theme-color"', html_text)
        self.assertIn('property="og:image"', html_text)
        self.assertIn("assets/img/andrey-linkedin.jpg", html_text)
        self.assertIn('name="twitter:image"', html_text)
        self.assertIn('rel="icon"', html_text)
        self.assertIn("assets/img/favicon.svg", html_text)
        self.assertIn("assets/css/site.css", html_text)
        self.assertIn("assets/js/site.js", html_text)
        self.assertIn("application/ld+json", html_text)
        self.assertIn("Navegação principal", html_text)
        self.assertIn("data-nav-toggle", html_text)

    def test_cv_content_is_rendered_from_data(self) -> None:
        html_text = self.index
        cv = self.cv
        self.assertIn(html.escape(cv["name"]), html_text)
        for part in cv["headline_parts"]:
            self.assertIn(html.escape(part), html_text)
        self.assertIn(html.escape(self.linkedin["about"]), html_text)
        self.assertIn("desenvolvimento web/mobile freelance", html_text)
        self.assertIn(html.escape(cv["contact"]["email"]), html_text)
        self.assertIn(html.escape(cv["contact"]["linkedin"], quote=True), html_text)
        self.assertIn(html.escape(cv["contact"]["github"], quote=True), html_text)
        self.assertIn(html.escape(cv["location"]["full"]), html_text)

        for job in cv["experience"]:
            self.assertIn(html.escape(job["role"]), html_text)
            self.assertIn(html.escape(job["company"]), html_text)
            self.assertIn(html.escape(job["period"]), html_text)
            for bullet in job["bullets"]:
                self.assertIn(html.escape(bullet), html_text)

        for edu in cv["education"]:
            self.assertIn(html.escape(edu["degree"]), html_text)
            self.assertIn(html.escape(edu["institution"]), html_text)

        for project in cv["projects"]:
            self.assertIn(html.escape(project["title"]), html_text)
            self.assertIn(html.escape(project["description"]), html_text)
        self.assertIn("https://github.com/AndreyMouraGouvea/projeto_web", html_text)

        for group in cv["skills"]:
            self.assertIn(html.escape(group["group"]), html_text)
            for item in group["items"]:
                self.assertIn(html.escape(item), html_text)

        for course in cv["courses"]:
            self.assertIn(html.escape(course["institution"]), html_text)
            for topic in course["topics"]:
                self.assertIn(
                    html.escape(" · ".join(course["topics"])), html_text
                )
                break
        for language in cv["languages"]:
            self.assertIn(html.escape(language["language"]), html_text)
            self.assertIn(html.escape(language["level"]), html_text)

    def test_pdf_and_download_link(self) -> None:
        self.assertIn(
            'href="assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf"', self.index
        )
        self.assertIn(
            'download="Andrey_Moura_Gouvea_CV_PT-BR.pdf"', self.index
        )
        self.assertIn(
            'href="assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf"', self.index
        )
        self.assertIn(
            'download="Andrey_Moura_Gouvea_CV_EN.pdf"', self.index
        )
        self.assertIn("Português (PT-BR)", self.index)
        self.assertIn("English (EN)", self.index)
        self.assertTrue(
            (REPO_ROOT / "assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf").is_file()
        )
        self.assertTrue(
            (REPO_ROOT / "assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf").is_file()
        )

    def test_language_selector_and_hreflang_pt(self) -> None:
        self.assertIn('<html lang="pt-BR">', self.index)
        self.assertIn(
            '<link rel="alternate" hreflang="pt-BR" href="https://andreymouragouvea.github.io/cv/">',
            self.index,
        )
        self.assertIn(
            '<link rel="alternate" hreflang="en" href="https://andreymouragouvea.github.io/cv/en/">',
            self.index,
        )
        self.assertIn(
            'href="en/index.html" hreflang="en" lang="en"', self.index
        )
        self.assertIn('aria-current="true">PT</a>', self.index)
        self.assertIn(
            '<link rel="alternate" hreflang="en" href="https://andreymouragouvea.github.io/cv/en/projetos.html">',
            self.projetos,
        )
        self.assertIn(
            'href="en/projetos.html" hreflang="en" lang="en"', self.projetos
        )
        self.assertIn('aria-current="true">PT</a>', self.projetos)

    def test_english_pages_are_translated_and_prefixed(self) -> None:
        self.assertTrue(self.index_en.startswith("<!DOCTYPE html>"))
        self.assertIn('<html lang="en">', self.index_en)
        self.assertIn('<html lang="en">', self.projetos_en)
        self.assertNotIn("{{", self.index_en)
        self.assertNotIn("{%", self.index_en)
        self.assertNotIn("{{", self.projetos_en)
        self.assertNotIn("{%", self.projetos_en)

        # Meta/SEO/JSON-LD em inglês.
        self.assertIn(
            "<title>Andrey Moura Gouvêa — Transportation Operations, Data Analysis and Automation</title>",
            self.index_en,
        )
        self.assertIn('property="og:locale" content="en_US"', self.index_en)
        self.assertIn('"jobTitle": "Transportation Operations, Data Analysis and Automation"', self.index_en)
        self.assertIn(
            '<link rel="canonical" href="https://andreymouragouvea.github.io/cv/en/">',
            self.index_en,
        )
        self.assertIn(
            '<link rel="canonical" href="https://andreymouragouvea.github.io/cv/en/projetos.html">',
            self.projetos_en,
        )
        self.assertIn(
            '<link rel="alternate" hreflang="pt-BR" href="https://andreymouragouvea.github.io/cv/">',
            self.index_en,
        )
        self.assertIn(
            '<link rel="alternate" hreflang="en" href="https://andreymouragouvea.github.io/cv/en/">',
            self.index_en,
        )

        # Textos de UI traduzidos.
        for expected in (
            "Skip to content",
            "Main navigation",
            "Download CV",
            "See projects",
            "Featured projects",
            "From the résumé",
            "About",
            "Professional experience",
            "Education",
            "Certifications",
            "Technical skills",
            "Courses &amp; languages",
            "Posts &amp; insights",
            "Read full text",
            "Let&#39;s talk",
            "Portfolio and résumé generated",
            "also on LinkedIn",
        ):
            self.assertIn(expected, self.index_en)

        for unexpected in (
            "Pular para o conteúdo",
            "Navegação principal",
            "Baixar CV",
            "Projetos em destaque",
            "Todos os projetos",
            "Fale conosco",
            "Vamos conversar?",
            "Dados sincronizados em",
            "Também no LinkedIn",
            "Temas acompanhados",
        ):
            self.assertNotIn(unexpected, self.index_en)

        # Conteúdo do CV EN.
        self.assertIn("Transportation Engineering undergraduate at Unicamp", self.index_en)
        self.assertIn("Operations Analyst", self.index_en)
        self.assertIn("Operations Control Center (OCC) Intern", self.index_en)
        self.assertIn("Automated a process that previously took 5 hours", self.index_en)
        self.assertIn("Bachelor’s degree in Transportation Engineering", self.index_en)
        self.assertIn("Technical Diploma in Systems Development", self.index_en)
        self.assertIn("Operations and data", self.index_en)
        self.assertIn("Spreadsheet data web app (GitHub)", self.index_en)

        # Curadoria e LinkedIn traduzidos.
        self.assertIn("Santos × Cajati railway dashboard", self.index_en)
        self.assertIn("Case study of the Santos–Cajati railway", self.index_en)
        self.assertIn("Logistics, Freight, and Corn Storage Workshop", self.index_en)
        self.assertIn("Digital twins and real-time traffic data", self.index_en)
        self.assertIn("Python for Machine Learning", self.index_en)
        self.assertIn("about 2 months ago", self.index_en)
        self.assertIn("Student Association /", self.index_en)
        self.assertIn("CNPq scholar", self.index_en)
        self.assertIn("Original posts and topics followed on LinkedIn — profile with 191 followers.", self.index_en)

        # Links e assets relativos corretos para /cv/en/.
        self.assertIn('href="../assets/css/site.css"', self.index_en)
        self.assertIn('src="../assets/js/site.js"', self.index_en)
        self.assertIn('src="../assets/img/andrey-linkedin.jpg"', self.index_en)
        self.assertIn('href="../assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf"', self.index_en)
        self.assertIn('download="Andrey_Moura_Gouvea_CV_EN.pdf"', self.index_en)
        self.assertIn('href="../assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf"', self.index_en)
        self.assertIn('download="Andrey_Moura_Gouvea_CV_PT-BR.pdf"', self.index_en)
        self.assertIn('href="../index.html" hreflang="pt-BR" lang="pt-BR"', self.index_en)
        self.assertIn('aria-current="true">EN</a>', self.index_en)
        self.assertIn('href="projetos.html"', self.index_en)

        # Página de projetos EN.
        for expected in (
            "All projects",
            "Public repositories",
            "Search",
            "Clear filters",
            "Showing 97 of 97 projects",
            "Back to highlights",
            "View deploy",
            "Search and filters require JavaScript",
            "No projects found",
            "Santos × Cajati railway dashboard",
            "Transport &amp; data",
        ):
            self.assertIn(expected, self.projetos_en)
        for unexpected in (
            "Todos os projetos",
            "Repositórios públicos",
            "Limpar filtros",
            "Mostrando 97 de 97 projetos",
            "Voltar aos destaques",
            "Nenhum projeto encontrado",
        ):
            self.assertNotIn(unexpected, self.projetos_en)
        self.assertIn('href="../projetos.html" hreflang="pt-BR" lang="pt-BR"', self.projetos_en)
        self.assertIn('href="index.html#projetos"', self.projetos_en)
        self.assertIn('aria-current="true">EN</a>', self.projetos_en)
        self.assertIn('data-status-template="Showing {visible} of {total} projects"', self.projetos_en)
        self.assertIn('href="../assets/css/site.css"', self.projetos_en)
        self.assertIn('src="../assets/js/site.js"', self.projetos_en)
        self.assertIn('href="../assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf"', self.projetos_en)

    def test_english_model_uses_translated_data(self) -> None:
        model = self.model_en
        self.assertEqual(model["lang"], "en")
        self.assertEqual(model["headline_parts"][0], "Transportation Operations")
        self.assertEqual(model["metrics"][0]["label"], "Process automation")
        self.assertEqual(model["metrics"][2]["value"], "10h/day → 1h")
        self.assertEqual(model["metrics"][-2]["label"], "Public repositories")
        self.assertEqual(model["github_featured"][0]["title"], "Santos × Cajati railway dashboard")
        self.assertEqual(model["github_featured"][0]["tags"], ["Python", "Streamlit", "Transport", "Data"])
        self.assertEqual(model["github_featured"][0]["pushed_label"], "Jul 2026")
        self.assertEqual(model["github_featured"][1]["pushed_label"], "Dec 2026")
        self.assertEqual(model["linkedin_posts"][0]["title"], "Logistics, Freight, and Corn Storage Workshop")
        self.assertEqual(model["linkedin_certifications"][1]["name"], "Python for Machine Learning")
        self.assertEqual(model["cv_projects"][2]["kind_label"], "Leadership")
        self.assertEqual(model["cv_downloads"][0]["code"], "en")
        self.assertTrue(model["cv_downloads"][0]["primary"])
        self.assertEqual(model["cv_downloads"][0]["url"], "../assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf")
        self.assertEqual(model["cv_downloads"][1]["url"], "../assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf")
        self.assertEqual(len(model["timeline"]), 3)
        self.assertEqual(sum(1 for job in model["timeline"] if job["source"] == "LinkedIn"), 1)
        self.assertIn("Portuguese", [lang["language"] for lang in model["linkedin_languages"]])
        self.assertEqual(model["linkedin_location_label"], "Limeira, SP")
        monitor = [job for job in model["timeline"] if job["source"] == "LinkedIn"][0]
        self.assertEqual(monitor["location"], "Florianópolis, SC")
        self.assertEqual(model["linkedin_lede"], "Original posts and topics followed on LinkedIn — profile with 191 followers.")

    def test_linkedin_section_posts_and_cv_enrichment(self) -> None:
        html_text = self.index
        linkedin = self.linkedin
        self.assertIn('id="linkedin"', html_text)
        self.assertIn('href="' + html.escape(linkedin["profile_url"], quote=True) + '"', html_text)
        for post in linkedin["posts"]:
            self.assertIn(html.escape(post["title"]), html_text)
            self.assertIn(html.escape(post["text"]), html_text)
            self.assertIn(html.escape(post["date_label"]), html_text)
            for tag in post["tags"]:
                self.assertIn(html.escape(tag), html_text)
        for theme in linkedin["repost_themes"]:
            self.assertIn(html.escape(theme), html_text)
        for skill in linkedin["top_skills"]:
            self.assertIn(html.escape(skill), html_text)
        for cert in linkedin["certifications"]:
            self.assertIn(html.escape(cert["name"]), html_text)
            self.assertIn(html.escape(cert["issuer"]), html_text)

        # Experiência extra do LinkedIn entra na timeline sem duplicar Arteris.
        self.assertIn("Monitor", html_text)
        self.assertIn("Amaze Travel", html_text)
        self.assertIn("Florianópolis, SC", html_text)
        self.assertEqual(
            sum(1 for job in self.model["timeline"] if job["source"] == "LinkedIn"), 1
        )
        self.assertEqual(
            sum(1 for job in self.model["timeline"] if "Arteris" in job["company"]), 2
        )
        for job in self.model["timeline"]:
            if job["source"] == "LinkedIn":
                self.assertIn("também no LinkedIn", html_text)

        # Formação complementar do LinkedIn + formação principal do CV.
        self.assertIn("ELS Language Centers", html_text)
        self.assertIn("Curso Top Guide", html_text)
        self.assertIn("2023–2029 (previsão)", html_text)
        self.assertIn("Etec de Peruíbe", html_text)

        # Projetos e liderança do CV enriquecidos com datas/descrições do LinkedIn.
        self.assertIn("Student Union André Rebouças", html_text)
        self.assertIn("jul/2023 – out/2026", html_text)
        self.assertIn("ago/2025 – jul/2026", html_text)
        self.assertIn("CAART (2024–2025)", html_text)
        self.assertIn("Iniciação científica PIBIC/CNPq", html_text)

        # Idiomas do LinkedIn aparecem como complemento aos do CV.
        self.assertIn("proficiência profissional plena", html_text)
        self.assertIn("básico (Duolingo 31)", html_text)
        self.assertIn("Full professional proficiency", html_text)  # title attr
        self.assertIn("B2 (TOEFL, 2024)", html_text)

    def test_canonical_and_subpath_relative_links(self) -> None:
        self.assertIn(
            '<link rel="canonical" href="https://andreymouragouvea.github.io/cv/">',
            self.index,
        )
        self.assertIn(
            '<link rel="canonical" href="https://andreymouragouvea.github.io/cv/projetos.html">',
            self.projetos,
        )
        for name, html_text in (("index.html", self.index), ("projetos.html", self.projetos)):
            parser = RefParser()
            parser.feed(html_text)
            for ref in parser.refs:
                self.assertFalse(
                    ref.startswith("/"),
                    f"link interno absoluto (quebra no subpath /cv/) em {name}: {ref}",
                )

    def test_metrics_stack_and_featured_projects(self) -> None:
        for metric in self.model["metrics"]:
            self.assertIn(html.escape(metric["value"]), self.index)
            self.assertIn(html.escape(metric["label"]), self.index)
        values = [metric["value"] for metric in self.model["metrics"]]
        self.assertIn("5h → 3min", values)
        self.assertIn("1 mês → 3h", values)
        self.assertIn("10h/dia → 1h", values)
        self.assertIn(str(self.projects_data["stats"]["total_public"]), values)

        for item in self.model["stack"]:
            self.assertIn(html.escape(item["label"]), self.index)

        featured_names = [p["name"] for p in self.model["github_featured"]]
        self.assertTrue(featured_names)
        # Destaques curados vêm primeiro, depois os recentes automáticos.
        featured_curated = self.curated["featured"]
        self.assertEqual(featured_names[: len(featured_curated)], featured_curated)
        for project in self.model["github_featured"]:
            self.assertIn(html.escape(project["title"]), self.index)
            self.assertIn(html.escape(project["url"], quote=True), self.index)
            if project["deploy"]:
                self.assertIn(html.escape(project["deploy"], quote=True), self.index)
        self.assertIn('href="projetos.html"', self.index)
        self.assertIn("Ver todos os projetos", self.index)

    def test_projetos_page_complete_and_progressive(self) -> None:
        html_text = self.projetos
        self.assertIn('<html lang="pt-BR">', html_text)
        self.assertIn('id="projetos"', html_text)
        self.assertIn("Todos os projetos", html_text)
        self.assertIn("data-filter-search", html_text)
        self.assertIn("data-filter-language", html_text)
        self.assertIn("data-filter-tag", html_text)
        self.assertIn("data-projects-list", html_text)
        self.assertIn("data-filter-status", html_text)
        self.assertIn("<noscript>", html_text)
        count = len(self.model["all_projects"])
        self.assertEqual(html_text.count("data-project\n"), count)
        self.assertEqual(count, self.projects_data["stats"]["visible_projects"])
        for project in self.model["all_projects"]:
            self.assertIn(html.escape(project["name"], quote=True), html_text)
            self.assertIn(html.escape(project["url"], quote=True), html_text)
            self.assertIn(
                f'data-language="{project["language_key"]}"', html_text
            )
        for language in self.model["languages_filter"]:
            self.assertIn(f'value="{language["key"]}"', html_text)
        # Sem JS, os cards não começam escondidos; controles são progressivos.
        self.assertNotIn("data-project hidden", html_text)
        self.assertIn("data-empty hidden", html_text)

    def test_html_tags_balanced_and_no_placeholders(self) -> None:
        for name, html_text in (
            ("index.html", self.index),
            ("projetos.html", self.projetos),
            ("en/index.html", self.index_en),
            ("en/projetos.html", self.projetos_en),
        ):
            parser = TagBalanceParser()
            parser.feed(html_text)
            parser.close()
            self.assertEqual(parser.errors, [], f"tags desbalanceadas em {name}")
            self.assertEqual(parser.stack, [], f"tags abertas em {name}: {parser.stack}")
            self.assertNotIn("{{", html_text)
            self.assertNotIn("{%", html_text)
            self.assertNotIn("TODO", html_text)
            self.assertNotIn(">None<", html_text)

    def test_local_asset_references_exist(self) -> None:
        for name, html_text in (
            ("index.html", self.index),
            ("projetos.html", self.projetos),
            ("en/index.html", self.index_en),
            ("en/projetos.html", self.projetos_en),
        ):
            parser = RefParser()
            parser.feed(html_text)
            page_dir = REPO_ROOT / "en" if name.startswith("en/") else REPO_ROOT
            local_refs = [
                ref.split("#", 1)[0]
                for ref in parser.refs
                if ref
                and not ref.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:"))
            ]
            self.assertTrue(local_refs, f"sem referências locais em {name}")
            for ref in local_refs:
                self.assertFalse(ref.startswith("/"), f"link local absoluto em {name}: {ref}")
                target = (page_dir / ref).resolve()
                self.assertTrue(
                    target.is_file(),
                    f"referência local inexistente em {name}: {ref}",
                )
                self.assertTrue(
                    target.is_relative_to(REPO_ROOT.resolve()),
                    f"referência local saiu do repositório em {name}: {ref}",
                )

    def test_build_writes_all_four_pages_to_output_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with redirect_stdout(io.StringIO()):
                rendered = build_site.build_site(
                    output_dir=Path(tmp), quiet=True
                )
            self.assertEqual(
                set(rendered),
                {
                    "index.html",
                    "projetos.html",
                    "en/index.html",
                    "en/projetos.html",
                },
            )
            for name in (
                "index.html",
                "projetos.html",
                "en/index.html",
                "en/projetos.html",
            ):
                self.assertTrue((Path(tmp) / name).is_file())
                self.assertGreater((Path(tmp) / name).stat().st_size, 10_000)


class TestCuratedAndAutomaticCombination(unittest.TestCase):
    def setUp(self) -> None:
        self.cv = json.loads((DATA_DIR / "cv.json").read_text(encoding="utf-8"))
        self.linkedin = json.loads((DATA_DIR / "linkedin.json").read_text(encoding="utf-8"))
        self.projects = [
            make_project("alpha", "2026-02-01T00:00:00Z", stars=1),
            make_project("beta", "2026-05-01T00:00:00Z", language="Python"),
            make_project("gamma", "2026-03-01T00:00:00Z", language="JavaScript", tags=["JavaScript"]),
            make_project("hidden", "2026-12-01T00:00:00Z"),
            make_project("delta", "2024-01-01T00:00:00Z"),
        ]
        self.projects_data = make_projects_data(self.projects, total_public=12, stars=4)
        self.curated = {
            "featured": ["beta"],
            "hidden_repos": ["hidden"],
            "recent_limit": 2,
            "deploy_links": {"beta": "https://deploy.example/beta"},
            "project_overrides": {
                "beta": {
                    "title": "Projeto Beta em PT-BR",
                    "description": "Descrição curada do beta.",
                    "tags": ["Python", "Dados"],
                    "category": "Dados",
                }
            },
        }

    def test_curated_first_then_recent_auto_and_hidden_removed(self) -> None:
        model = build_site.build_view_model(
            self.cv,
            self.projects_data,
            self.curated,
            self.linkedin,
            now=datetime(2026, 12, 26, tzinfo=timezone.utc),
        )
        featured = [p["name"] for p in model["github_featured"]]
        self.assertEqual(featured, ["beta", "gamma", "alpha"])
        self.assertEqual(
            [p["featured_kind"] for p in model["github_featured"]],
            ["curado", "recente", "recente"],
        )
        all_names = [p["name"] for p in model["all_projects"]]
        self.assertNotIn("hidden", all_names)
        self.assertEqual(all_names, ["beta", "gamma", "alpha", "delta"])

        beta = model["github_featured"][0]
        self.assertEqual(beta["title"], "Projeto Beta em PT-BR")
        self.assertEqual(beta["description"], "Descrição curada do beta.")
        self.assertEqual(beta["tags"], ["Python", "Dados"])
        self.assertEqual(beta["deploy"], "https://deploy.example/beta")
        self.assertEqual(beta["category"], "Dados")

        # Métricas dinâmicas do GitHub entram no final (sem hero_metrics curado).
        values = [m["value"] for m in model["metrics"]]
        self.assertIn("5h → 3min", values)
        self.assertEqual(values[-2:], ["12", "4"])
        self.assertEqual(model["metrics"][-2]["label"], "Repositórios públicos")

        rendered = build_site.render_html(model)
        index = rendered["index.html"]
        self.assertIn("Projeto Beta em PT-BR", index)
        self.assertIn("https://deploy.example/beta", index)
        self.assertIn("gamma", index)
        self.assertNotIn(">hidden<", index)

    def test_curated_metrics_override_fallback(self) -> None:
        curated = copy.deepcopy(self.curated)
        curated["hero_metrics"] = [
            {"value": "42", "label": "Métrica curada", "detail": "detalhe", "tone": "excel"}
        ]
        model = build_site.build_view_model(
            self.cv, self.projects_data, curated, self.linkedin
        )
        self.assertEqual(model["metrics"][0]["value"], "42")
        self.assertEqual(model["metrics"][0]["tone"], "excel")
        values = [m["value"] for m in model["metrics"]]
        self.assertNotIn("5h → 3min", values)

    def test_cv_changes_propagate_to_metrics_and_timeline(self) -> None:
        cv = copy.deepcopy(self.cv)
        cv["experience"][0]["bullets"] = [
            "Automatizou um processo que levava 2 horas para 10 minutos.",
            "Novo bullet exclusivo de teste.",
        ]
        model = build_site.build_view_model(
            cv, self.projects_data, self.curated, self.linkedin
        )
        values = [m["value"] for m in model["metrics"]]
        self.assertIn("2h → 10min", values)
        self.assertNotIn("5h → 3min", values)
        rendered = build_site.render_html(model)
        self.assertIn("Novo bullet exclusivo de teste.", rendered["index.html"])
        self.assertNotIn("Automatizou um plano", rendered["index.html"])
        self.assertIn("2h → 10min", rendered["index.html"])

    def test_new_recent_repo_appears_automatically_in_grid_and_list(self) -> None:
        projects = self.projects + [
            make_project("recem-criado", "2026-12-20T00:00:00Z", language="Python", topics=["novo"])
        ]
        projects_data = make_projects_data(projects, total_public=13, stars=4)
        model = build_site.build_view_model(
            self.cv, projects_data, self.curated, self.linkedin
        )
        featured = [p["name"] for p in model["github_featured"]]
        self.assertEqual(featured[0], "beta")
        self.assertEqual(featured[1], "recem-criado")
        all_names = [p["name"] for p in model["all_projects"]]
        self.assertIn("recem-criado", all_names)
        rendered = build_site.render_html(model)
        self.assertIn("recem-criado", rendered["index.html"])
        self.assertIn("recem-criado", rendered["projetos.html"])


class TestBuildValidationAndFailures(unittest.TestCase):
    def _write_data(
        self, tmp_path: Path, cv, projects, curated, linkedin, cv_en=None
    ) -> Path:
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        if cv_en is None:
            cv_en = cv
        (data_dir / "cv.json").write_text(json.dumps(cv), encoding="utf-8")
        (data_dir / "cv_en.json").write_text(json.dumps(cv_en), encoding="utf-8")
        (data_dir / "projects.json").write_text(json.dumps(projects), encoding="utf-8")
        (data_dir / "curated.json").write_text(json.dumps(curated), encoding="utf-8")
        (data_dir / "linkedin.json").write_text(json.dumps(linkedin), encoding="utf-8")
        return data_dir

    def test_invalid_cv_fails_build_and_preserves_existing_html(self) -> None:
        cv, projects, curated, linkedin = load_real_data()
        cv_en = load_real_cv_en()
        broken_cv = copy.deepcopy(cv)
        broken_cv["name"] = ""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_dir = self._write_data(tmp_path, broken_cv, projects, curated, linkedin, cv_en)
            output_dir = tmp_path / "out"
            output_dir.mkdir()
            (output_dir / "index.html").write_text("HTML ANTIGO", encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = build_site.main(
                    [
                        "--data-dir",
                        str(data_dir),
                        "--output-dir",
                        str(output_dir),
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertEqual(
                (output_dir / "index.html").read_text(encoding="utf-8"),
                "HTML ANTIGO",
            )
            self.assertIn("cv.json inválido", stderr.getvalue())

    def test_invalid_projects_data_fails(self) -> None:
        cv, projects, curated, linkedin = load_real_data()
        broken = copy.deepcopy(projects)
        broken["projects"][0]["url"] = "ftp://invalido"
        with self.assertRaises(build_site.BuildError) as ctx:
            build_site.build_view_model(cv, broken, curated, linkedin)
        self.assertIn("projects.json inválido", str(ctx.exception))

    def test_invalid_curated_data_fails(self) -> None:
        cv, projects, curated, linkedin = load_real_data()
        broken = copy.deepcopy(curated)
        broken["hero_metrics"] = [{"value": "1", "label": ""}]
        with self.assertRaises(build_site.BuildError) as ctx:
            build_site.build_view_model(cv, projects, broken, linkedin)
        self.assertIn("curated.json inválido", str(ctx.exception))

    def test_invalid_linkedin_data_fails(self) -> None:
        cv, projects, curated, linkedin = load_real_data()
        broken = copy.deepcopy(linkedin)
        broken["about"] = ""
        with self.assertRaises(build_site.BuildError) as ctx:
            build_site.build_view_model(cv, projects, curated, broken)
        self.assertIn("linkedin.json inválido", str(ctx.exception))

    def test_missing_linkedin_file_fails_and_preserves_html(self) -> None:
        cv, projects, curated, linkedin = load_real_data()
        cv_en = load_real_cv_en()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_dir = self._write_data(tmp_path, cv, projects, curated, linkedin, cv_en)
            (data_dir / "linkedin.json").unlink()
            output_dir = tmp_path / "out"
            output_dir.mkdir()
            (output_dir / "index.html").write_text("HTML ANTIGO", encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = build_site.main(
                    [
                        "--data-dir",
                        str(data_dir),
                        "--output-dir",
                        str(output_dir),
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertEqual(
                (output_dir / "index.html").read_text(encoding="utf-8"),
                "HTML ANTIGO",
            )
            self.assertIn("linkedin.json", stderr.getvalue())

    def test_missing_cv_pdf_fails(self) -> None:
        cv, projects, curated, linkedin = load_real_data()
        broken = copy.deepcopy(curated)
        broken["cv_pdf"] = "assets/cv/nao-existe.pdf"
        with self.assertRaises(build_site.BuildError) as ctx:
            build_site.build_view_model(cv, projects, broken, linkedin)
        self.assertIn("PDF do CV não encontrado", str(ctx.exception))

    def test_missing_en_cv_pdf_fails_clearly(self) -> None:
        cv, projects, curated, linkedin = load_real_data()
        cv_en = load_real_cv_en()
        broken = copy.deepcopy(curated)
        broken["cv_pdf_en"] = "assets/cv/nao-existe-en.pdf"
        with self.assertRaises(build_site.BuildError) as ctx:
            build_site.build_view_model(
                cv_en, projects, broken, linkedin, lang="en"
            )
        self.assertIn("PDF do CV EN não encontrado", str(ctx.exception))

    def test_missing_cv_en_for_build_fails_and_preserves_html(self) -> None:
        cv, projects, curated, linkedin = load_real_data()
        cv_en = load_real_cv_en()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_dir = self._write_data(tmp_path, cv, projects, curated, linkedin, cv_en)
            (data_dir / "cv_en.json").unlink()
            output_dir = tmp_path / "out"
            output_dir.mkdir()
            (output_dir / "index.html").write_text("HTML ANTIGO", encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = build_site.main(
                    [
                        "--data-dir",
                        str(data_dir),
                        "--output-dir",
                        str(output_dir),
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertEqual(
                (output_dir / "index.html").read_text(encoding="utf-8"),
                "HTML ANTIGO",
            )
            self.assertIn("cv_en.json", stderr.getvalue())

    def test_missing_data_file_fails_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = build_site.main(
                    [
                        "--data-dir",
                        str(tmp_path / "inexistente"),
                        "--output-dir",
                        str(tmp_path / "out"),
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertIn("ERRO ao gerar o site", stderr.getvalue())
            self.assertIn("não encontrado", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
