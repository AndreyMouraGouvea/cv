"""Testes do parser e da sincronização do CV (PDF e texto alternativo)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

try:
    import sync_cv
except ImportError:  # pragma: no cover
    from scripts import sync_cv  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parent.parent
PDF_PATH = REPO_ROOT / "assets" / "cv" / "Andrey_Moura_Gouvea_CV_PT-BR.pdf"
PDF_PATH_EN = REPO_ROOT / "assets" / "cv" / "Andrey_Moura_Gouvea_CV_EN.pdf"

ALT_CV_TEXT = """Joana Exemplo
Operações | Dados e Automação
Campinas, SP, Brasil | +55 11 90000-0000 | joana@example.com
linkedin.com/in/joana-exemplo | github.com/joanaexemplo
Resumo profissional
Profissional de teste com atuação em operações e dados.
Experiência profissional
Analista de Dados — Empresa X | 01/2024–02/2025
· Automatizou um processo que levava 2 horas para 10 minutos.
· Criou relatórios em Power BI.
Projetos e liderança
· Projeto Alpha (2024): descrição do projeto Alpha.
Formação acadêmica
Bacharelado em Teste — Universidade Y | 2020–2024
Competências técnicas
Operações e dados: análise de dados, relatórios.
Tecnologias: Python, SQL e Power BI.
Cursos e idiomas
Curso Z (2024): Python e SQL.
Inglês: avançado.
"""


class TestCvParserFromPdf(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw_text, cls.pages = sync_cv.extract_pdf_text(PDF_PATH)
        cls.cv = sync_cv.parse_cv_text(cls.raw_text)

    def test_pdf_extraction_has_pages_and_spaces(self) -> None:
        self.assertEqual(self.pages, 1)
        self.assertIn("Andrey Moura Gouvêa", self.raw_text)
        self.assertIn("Experiência profissional", self.raw_text)
        # Garante que os espaços entre palavras foram recuperados do PDF.
        self.assertIn("Operações de Transportes", self.raw_text)

    def test_identity_and_contact(self) -> None:
        cv = self.cv
        self.assertEqual(cv["name"], "Andrey Moura Gouvêa")
        self.assertEqual(
            cv["headline"],
            "Operações de Transportes | Análise de Dados e Automação",
        )
        self.assertEqual(
            cv["headline_parts"],
            ["Operações de Transportes", "Análise de Dados e Automação"],
        )
        self.assertEqual(cv["location"]["full"], "Limeira, SP, Brasil")
        self.assertEqual(cv["location"]["short"], "Limeira, SP")
        contact = cv["contact"]
        self.assertEqual(contact["email"], "a270072@dac.unicamp.br")
        self.assertEqual(contact["phone"], "+55 14 9818-34795")
        self.assertTrue(contact["phone_href"].startswith("tel:+55"))
        self.assertEqual(
            contact["linkedin"],
            "https://www.linkedin.com/in/andrey-gouv%C3%AAa-192b65336/",
        )
        self.assertEqual(
            contact["linkedin_display"],
            "linkedin.com/in/andrey-gouvêa-192b65336",
        )
        self.assertEqual(contact["github"], "https://github.com/AndreyMouraGouvea")
        self.assertEqual(contact["github_display"], "github.com/AndreyMouraGouvea")

    def test_summary_is_complete(self) -> None:
        summary = self.cv["summary"]
        self.assertTrue(summary.startswith("Graduando em Engenharia de Transportes na Unicamp"))
        self.assertIn("Centro de Controle Operacional (CCO)", summary)
        self.assertIn("Excel/VBA", summary)
        self.assertTrue(summary.endswith("ferramentas internas."))
        self.assertNotIn("\n", summary)

    def test_experience_with_all_bullets(self) -> None:
        experience = self.cv["experience"]
        self.assertEqual(len(experience), 2)

        first = experience[0]
        self.assertEqual(first["role"], "Analista Operacional")
        self.assertEqual(first["company"], "Arteris Intervias")
        self.assertEqual(first["period"], "08/2026–10/2026")
        self.assertEqual(first["start"], "08/2026")
        self.assertEqual(first["end"], "10/2026")
        self.assertFalse(first["current"])
        self.assertEqual(len(first["bullets"]), 6)
        joined = "\n".join(first["bullets"])
        self.assertIn("5 horas", joined)
        self.assertIn("3 minutos", joined)
        self.assertIn("um mês inteiro de trabalho de duas pessoas", joined)
        self.assertIn("10 horas diárias", joined)
        self.assertIn("Playwright, PyAutoGUI, SAP GUI Scripting", joined)
        self.assertIn("Power Apps", joined)
        self.assertIn("agência reguladora", joined)
        self.assertEqual(first["bullets"][0], "Automatizou um processo que levava 5 horas, reduzindo o tempo de execução para 3 minutos.")
        self.assertTrue(first["bullets"][-1].startswith("Elaborou relatórios periódicos"))

        second = experience[1]
        self.assertEqual(
            second["role"], "Estagiário do Centro de Controle Operacional (CCO)"
        )
        self.assertEqual(second["company"], "Arteris Intervias")
        self.assertEqual(second["period"], "02/2026–08/2026")
        self.assertEqual(len(second["bullets"]), 1)
        self.assertTrue(second["bullets"][0].startswith("Analisou ocorrências e dados"))
        self.assertTrue(second["bullets"][0].endswith("Power BI e Excel/VBA."))

    def test_projects_and_leadership(self) -> None:
        projects = self.cv["projects"]
        self.assertEqual(len(projects), 4)
        titles = [p["title"] for p in projects]
        self.assertEqual(
            titles,
            [
                "Projeto web de dados (GitHub)",
                "Iniciação científica PIBIC/CNPq",
                "Tecnologia em Foco (Unicamp, 2025)",
                "CAART (2024–2025)",
            ],
        )
        web = projects[0]
        self.assertEqual(web["link"], "https://github.com/AndreyMouraGouvea/projeto_web")
        self.assertEqual(web["kind"], "github")
        self.assertIn("pandas", web["description"])
        self.assertNotIn("github.com", web["description"])
        self.assertEqual(projects[1]["kind"], "research")
        self.assertIn("Ponte Juscelino Kubitschek de Oliveira", projects[1]["description"])
        self.assertEqual(projects[2]["kind"], "event")
        self.assertEqual(projects[3]["kind"], "leadership")
        self.assertIn("presidente do Centro Acadêmico", projects[3]["description"])
        # CAART é um item sem marcador de bullet no PDF e não deve ser perdido.
        self.assertNotIn("CAART", projects[2]["description"])
        for project in projects:
            self.assertTrue(project["title"])
            self.assertTrue(project["description"])
            self.assertIsNone(project["link"]) if project is not web else None

    def test_education(self) -> None:
        education = self.cv["education"]
        self.assertEqual(len(education), 3)
        self.assertEqual(education[0]["degree"], "Bacharelado em Engenharia de Transportes")
        self.assertEqual(education[0]["institution"], "Unicamp, Faculdade de Tecnologia")
        self.assertEqual(education[0]["period"], "2023–2029 (previsão)")
        self.assertEqual(education[0]["note"], "previsão")
        self.assertEqual(education[1]["degree"], "Técnico em Desenvolvimento de Sistemas")
        self.assertEqual(education[1]["institution"], "Etec de Peruíbe")
        self.assertEqual(education[1]["period"], "2020–2022")
        self.assertEqual(
            education[2]["degree"],
            "Intercâmbio em Finanças e Contabilidade e Inglês Corporativo",
        )
        self.assertEqual(
            education[2]["institution"], "University of La Verne, Califórnia, EUA"
        )
        self.assertEqual(education[2]["period"], "julho de 2025")

    def test_skills(self) -> None:
        skills = {group["group"]: group["items"] for group in self.cv["skills"]}
        self.assertIn("Operações e dados", skills)
        self.assertIn("Tecnologias", skills)
        self.assertIn("relatórios operacionais e regulatórios", skills["Operações e dados"])
        self.assertIn("melhoria de processos", skills["Operações e dados"])
        tech = skills["Tecnologias"]
        self.assertEqual(
            tech,
            [
                "Python",
                "pandas",
                "NumPy",
                "DuckDB",
                "Streamlit",
                "Playwright",
                "PyAutoGUI",
                "SAP GUI Scripting",
                "Microsoft Excel",
                "VBA",
                "Power BI",
                "Power Apps",
            ],
        )

    def test_courses_and_languages(self) -> None:
        courses = self.cv["courses"]
        self.assertEqual(len(courses), 2)
        self.assertEqual(courses[0]["institution"], "Hashtag Treinamentos")
        self.assertEqual(courses[0]["year"], "2026")
        self.assertEqual(
            courses[0]["topics"],
            ["Python", "Excel", "Power BI", "Dashboards com Python (Streamlit e Dash)"],
        )
        self.assertEqual(courses[1]["institution"], "Sapiência")
        self.assertEqual(courses[1]["topics"], ["Modelagem de Dados"])

        languages = self.cv["languages"]
        self.assertEqual(
            languages,
            [
                {"language": "Português", "level": "nativo"},
                {"language": "Inglês", "level": "B2 (TOEFL, 2024)"},
                {"language": "Espanhol", "level": "intermediário"},
            ],
        )

    def test_fallback_metrics_derived_from_cv(self) -> None:
        metrics = sync_cv.derive_metrics_from_cv(self.cv)
        self.assertEqual(
            [metric["value"] for metric in metrics],
            ["5h → 3min", "1 mês → 3h", "10h/dia → 1h"],
        )
        for metric in metrics:
            self.assertTrue(metric["label"])
            self.assertIn("Arteris Intervias", metric["detail"])


class TestCvParserFromPdfEn(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw_text, cls.pages = sync_cv.extract_pdf_text(PDF_PATH_EN)
        cls.cv = sync_cv.parse_cv_text(cls.raw_text)

    def test_pdf_extraction_and_language_detection(self) -> None:
        self.assertEqual(self.pages, 1)
        self.assertEqual(sync_cv.detect_cv_lang(self.raw_text), "en")
        self.assertIn("Andrey Moura Gouvêa", self.raw_text)
        self.assertIn("Professional Experience", self.raw_text)
        self.assertIn("Transportation Operations", self.raw_text)

    def test_identity_contact_and_summary(self) -> None:
        cv = self.cv
        self.assertEqual(cv["name"], "Andrey Moura Gouvêa")
        self.assertEqual(
            cv["headline"],
            "Transportation Operations | Data Analysis and Automation",
        )
        self.assertEqual(
            cv["headline_parts"],
            ["Transportation Operations", "Data Analysis and Automation"],
        )
        self.assertEqual(cv["location"]["full"], "Limeira, São Paulo, Brazil")
        self.assertEqual(cv["location"]["short"], "Limeira, São Paulo")
        contact = cv["contact"]
        self.assertEqual(contact["email"], "a270072@dac.unicamp.br")
        self.assertEqual(contact["phone"], "+55 14 9818-34795")
        self.assertEqual(
            contact["linkedin"],
            "https://www.linkedin.com/in/andrey-gouv%C3%AAa-192b65336/",
        )
        self.assertEqual(contact["github"], "https://github.com/AndreyMouraGouvea")
        summary = cv["summary"]
        self.assertTrue(
            summary.startswith("Transportation Engineering undergraduate at Unicamp")
        )
        self.assertIn("Operations Control Center (OCC)", summary)
        self.assertIn("Excel VBA", summary)
        self.assertNotIn("\n", summary)

    def test_experience_and_bullets(self) -> None:
        experience = self.cv["experience"]
        self.assertEqual(len(experience), 2)
        first = experience[0]
        self.assertEqual(first["role"], "Operations Analyst")
        self.assertEqual(first["company"], "Arteris Intervias")
        self.assertEqual(first["period"], "08/2026–10/2026")
        self.assertFalse(first["current"])
        self.assertEqual(len(first["bullets"]), 6)
        joined = "\n".join(first["bullets"])
        self.assertIn("5 hours", joined)
        self.assertIn("3 minutes", joined)
        self.assertIn("full month of work for two people", joined)
        self.assertIn("10 hours of daily analyst work", joined)
        self.assertIn("Playwright, PyAutoGUI, SAP GUI Scripting", joined)
        self.assertIn("Power Apps", joined)
        self.assertIn("regulatory agency", joined)

        second = experience[1]
        self.assertEqual(second["role"], "Operations Control Center (OCC) Intern")
        self.assertEqual(second["company"], "Arteris Intervias")
        self.assertEqual(second["period"], "02/2026–08/2026")
        self.assertEqual(len(second["bullets"]), 1)

    def test_projects_education_skills_and_courses(self) -> None:
        projects = self.cv["projects"]
        self.assertEqual(
            [p["title"] for p in projects],
            [
                "Spreadsheet data web app (GitHub)",
                "Undergraduate research (PIBIC/CNPq)",
                "Tecnologia em Foco (Unicamp, 2025)",
            ],
        )
        self.assertEqual(projects[0]["link"], "https://github.com/AndreyMouraGouvea/projeto_web")
        self.assertEqual(projects[0]["kind"], "github")
        self.assertEqual(projects[1]["kind"], "research")
        self.assertIn("complex networks", projects[1]["description"])
        self.assertEqual(projects[2]["kind"], "leadership")
        self.assertIn("CAART", projects[2]["description"])

        education = self.cv["education"]
        self.assertEqual(len(education), 3)
        self.assertEqual(
            education[0]["degree"], "Bachelor’s degree in Transportation Engineering"
        )
        self.assertEqual(
            education[0]["institution"],
            "University of Campinas (Unicamp), School of Technology",
        )
        self.assertEqual(education[0]["period"], "2023–2029 (expected)")
        self.assertTrue(education[0]["current"])
        self.assertEqual(
            education[1]["degree"], "Technical Diploma in Systems Development"
        )
        self.assertEqual(education[1]["institution"], "Etec de Peruíbe")
        self.assertEqual(education[1]["period"], "2020–2022")
        self.assertEqual(
            education[2]["degree"],
            "Academic exchange in Finance and Accounting and Business English",
        )
        self.assertEqual(
            education[2]["institution"],
            "University of La Verne, California, United States",
        )
        self.assertEqual(education[2]["period"], "July 2025")

        skills = {group["group"]: group["items"] for group in self.cv["skills"]}
        self.assertIn("Operations and data", skills)
        self.assertIn("Tools", skills)
        self.assertIn(
            "operational and regulatory reporting", skills["Operations and data"]
        )
        self.assertEqual(
            skills["Tools"],
            [
                "Python",
                "pandas",
                "NumPy",
                "DuckDB",
                "Streamlit",
                "Playwright",
                "PyAutoGUI",
                "SAP GUI Scripting",
                "Microsoft Excel",
                "VBA",
                "Power BI",
                "Power Apps",
            ],
        )
        courses = self.cv["courses"]
        self.assertEqual(courses[0]["institution"], "Hashtag Treinamentos")
        self.assertEqual(
            courses[0]["topics"],
            ["Python", "Excel", "Power BI", "Python dashboards (Streamlit and Dash)"],
        )
        self.assertEqual(courses[1]["topics"], ["Data Modeling"])
        self.assertEqual(
            self.cv["languages"],
            [
                {"language": "Portuguese", "level": "native"},
                {"language": "English", "level": "B2 (TOEFL, 2024)"},
                {"language": "Spanish", "level": "intermediate"},
            ],
        )

    def test_english_fallback_metrics(self) -> None:
        metrics = sync_cv.derive_metrics_from_cv(self.cv, lang="en")
        self.assertEqual(
            [metric["value"] for metric in metrics],
            ["5h → 3min", "1 month → 3h", "10h/day → 1h"],
        )
        self.assertEqual(metrics[0]["label"], "Process automation")
        self.assertTrue(all("Arteris Intervias" in m["detail"] for m in metrics))


class TestCvBilingualSync(unittest.TestCase):
    def test_sync_all_cvs_generates_pt_and_en_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pt_out = tmp_path / "cv.json"
            en_out = tmp_path / "cv_en.json"
            with redirect_stdout(io.StringIO()):
                rc = sync_cv.sync_all_cvs(
                    pt_output=pt_out,
                    en_output=en_out,
                    now=sync_cv.datetime(
                        2026, 1, 2, 3, 4, 5, tzinfo=sync_cv.timezone.utc
                    ),
                )
            self.assertEqual(rc, 0)
            pt_data = json.loads(pt_out.read_text(encoding="utf-8"))
            en_data = json.loads(en_out.read_text(encoding="utf-8"))
            self.assertEqual(pt_data["headline_parts"][0], "Operações de Transportes")
            self.assertEqual(en_data["headline_parts"][0], "Transportation Operations")
            self.assertEqual(
                en_data["source"]["pdf"], "assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf"
            )

    def test_en_failure_is_clear_and_preserves_existing_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pt_out = tmp_path / "cv.json"
            en_out = tmp_path / "cv_en.json"
            original = '{"name": "EN antigo preservado"}\n'
            en_out.write_text(original, encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
                rc = sync_cv.sync_all_cvs(
                    en_pdf=tmp_path / "nao-existe-en.pdf",
                    pt_output=pt_out,
                    en_output=en_out,
                )
            self.assertEqual(rc, 1)
            self.assertEqual(en_out.read_text(encoding="utf-8"), original)
            self.assertTrue(pt_out.is_file())
            self.assertIn("ERRO ao sincronizar CV (EN)", stderr.getvalue())
            self.assertIn("não encontrado", stderr.getvalue())

    def test_cli_single_en_pdf_autodetects_language(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cv_en.json"
            with redirect_stdout(io.StringIO()):
                rc = sync_cv.main(
                    ["--pdf", str(PDF_PATH_EN), "--output", str(output)]
                )
            self.assertEqual(rc, 0)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["headline_parts"][0], "Transportation Operations")


class TestCvAlternativeInputAndSafety(unittest.TestCase):
    def test_parse_alternative_text(self) -> None:
        cv = sync_cv.parse_cv_text(ALT_CV_TEXT)
        self.assertEqual(cv["name"], "Joana Exemplo")
        self.assertEqual(cv["headline_parts"], ["Operações", "Dados e Automação"])
        self.assertEqual(cv["contact"]["email"], "joana@example.com")
        self.assertEqual(
            cv["contact"]["linkedin"], "https://www.linkedin.com/in/joana-exemplo/"
        )
        self.assertEqual(cv["contact"]["github"], "https://github.com/joanaexemplo")
        self.assertEqual(len(cv["experience"]), 1)
        self.assertEqual(len(cv["experience"][0]["bullets"]), 2)
        self.assertEqual(cv["projects"][0]["title"], "Projeto Alpha (2024)")
        self.assertEqual(
            cv["skills"][1]["items"], ["Python", "SQL", "Power BI"]
        )
        self.assertEqual(cv["courses"][0]["topics"], ["Python", "SQL"])
        self.assertEqual(
            cv["languages"], [{"language": "Inglês", "level": "avançado"}]
        )
        self.assertEqual(
            [m["value"] for m in sync_cv.derive_metrics_from_cv(cv)],
            ["2h → 10min"],
        )

    def test_cli_text_file_creates_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            text_file = tmp_path / "cv.txt"
            text_file.write_text(ALT_CV_TEXT, encoding="utf-8")
            output = tmp_path / "cv.json"
            with redirect_stdout(io.StringIO()):
                rc = sync_cv.main(
                    ["--text-file", str(text_file), "--output", str(output)]
                )
            self.assertEqual(rc, 0)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["name"], "Joana Exemplo")
            self.assertEqual(data["source"]["kind"], "text")
            self.assertEqual(Path(data["source"]["input"]).resolve(), text_file.resolve())
            self.assertIn("extracted_at", data["source"])

    def test_cli_text_argument_creates_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cv.json"
            with redirect_stdout(io.StringIO()):
                rc = sync_cv.main(["--text", ALT_CV_TEXT, "--output", str(output)])
            self.assertEqual(rc, 0)
            self.assertTrue(output.is_file())

    def test_invalid_text_fails_and_preserves_existing_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cv.json"
            original = '{"name": "conteudo antigo preservado"}\n'
            output.write_text(original, encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
                rc = sync_cv.main(
                    ["--text", "texto sem seções do CV", "--output", str(output)]
                )
            self.assertEqual(rc, 1)
            self.assertEqual(output.read_text(encoding="utf-8"), original)
            self.assertIn("ERRO ao sincronizar CV", stderr.getvalue())
            self.assertIn("Seções obrigatórias", stderr.getvalue())

    def test_missing_pdf_fails_and_preserves_existing_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cv.json"
            original = '{"name": "antigo"}\n'
            output.write_text(original, encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
                rc = sync_cv.main(
                    [
                        "--pdf",
                        str(Path(tmp) / "nao-existe.pdf"),
                        "--output",
                        str(output),
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertEqual(output.read_text(encoding="utf-8"), original)
            self.assertIn("não encontrado", stderr.getvalue())

    def test_sync_cv_preserves_timestamp_when_content_is_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cv.json"
            fixed = sync_cv.datetime(2026, 1, 2, 3, 4, 5, tzinfo=sync_cv.timezone.utc)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    sync_cv.sync_cv(
                        text=ALT_CV_TEXT, output_path=output, now=fixed
                    ),
                    0,
                )
                later = sync_cv.datetime(2026, 2, 3, 4, 5, 6, tzinfo=sync_cv.timezone.utc)
                self.assertEqual(
                    sync_cv.sync_cv(
                        text=ALT_CV_TEXT, output_path=output, now=later
                    ),
                    0,
                )
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["source"]["extracted_at"], "2026-01-02T03:04:05Z")


if __name__ == "__main__":
    unittest.main()
