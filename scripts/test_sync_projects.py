"""Testes da sincronização/filtragem de projetos do GitHub (sem rede)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

try:
    import sync_projects
except ImportError:  # pragma: no cover
    from scripts import sync_projects  # type: ignore[no-redef]


def make_repo(id_: int, name: str, **overrides):
    data = {
        "id": id_,
        "name": name,
        "full_name": f"TestUser/{name}",
        "description": f"Descrição de {name}",
        "language": "Python",
        "stargazers_count": 0,
        "html_url": f"https://github.com/TestUser/{name}",
        "homepage": None,
        "topics": [],
        "pushed_at": "2025-01-01T00:00:00Z",
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2025-01-01T00:00:00Z",
        "fork": False,
        "archived": False,
        "private": False,
    }
    data.update(overrides)
    return data


class TestBuildProjectsData(unittest.TestCase):
    def setUp(self) -> None:
        self.repos = [
            make_repo(1, "recente-python", pushed_at="2026-05-01T10:00:00Z", language="Python", stargazers_count=2, homepage="", topics=["dados", "streamlit"]),
            make_repo(2, "sem-linguagem", pushed_at="2026-06-01T10:00:00Z", language=None, description=None, homepage="example.com/deploy"),
            make_repo(3, "outro-python", pushed_at="2026-05-01T10:00:00Z", language="Python", description="Outro"),
            make_repo(4, "antigo-js", pushed_at="2021-01-01T00:00:00Z", language="JavaScript"),
            make_repo(5, "forkado", fork=True, language="Python"),
            make_repo(6, "arquivado", archived=True, language="Python"),
            make_repo(7, "privado", private=True, language="Python"),
            make_repo(8, "cv", language="HTML"),
            make_repo(9, "testuser", language=None),
            make_repo(10, "oculto", pushed_at="2026-07-01T00:00:00Z", language="Python"),
        ]

    def test_filters_sorts_and_aggregates(self) -> None:
        data = sync_projects.build_projects_data(
            self.repos,
            username="TestUser",
            hidden_repos=["oculto"],
            now=sync_projects.datetime(2026, 12, 26, 12, 0, tzinfo=sync_projects.timezone.utc),
        )
        names = [item["name"] for item in data["projects"]]
        self.assertEqual(
            names,
            ["sem-linguagem", "outro-python", "recente-python", "antigo-js"],
        )
        # Excluídos: fork, arquivado, privado, cv, perfil e oculto.
        self.assertNotIn("forkado", names)
        self.assertNotIn("arquivado", names)
        self.assertNotIn("privado", names)
        self.assertNotIn("cv", names)
        self.assertNotIn("testuser", names)
        self.assertNotIn("oculto", names)

        stats = data["stats"]
        self.assertEqual(stats["total_public"], 9)  # todos menos o privado
        self.assertEqual(stats["visible_projects"], 4)
        self.assertEqual(stats["forks_excluded"], 1)
        self.assertEqual(stats["archived_excluded"], 1)
        self.assertEqual(stats["hidden_excluded"], 1)
        self.assertEqual(stats["excluded_by_name"], 2)
        self.assertEqual(stats["stars"], 2)
        self.assertEqual(stats["latest_push"], "2026-06-01T10:00:00Z")
        languages = {lang["name"]: lang["count"] for lang in stats["languages"]}
        self.assertEqual(languages["Python"], 2)
        self.assertEqual(languages["JavaScript"], 1)
        self.assertEqual(stats["hidden_repos"], ["oculto"])
        self.assertEqual(data["generated_at"], "2026-12-26T12:00:00Z")
        self.assertEqual(data["username"], "TestUser")

    def test_project_fields_and_homepage_normalization(self) -> None:
        data = sync_projects.build_projects_data(
            self.repos, username="TestUser", hidden_repos=[]
        )
        by_name = {item["name"]: item for item in data["projects"]}
        sem = by_name["sem-linguagem"]
        self.assertEqual(sem["language"], None)
        self.assertEqual(sem["description"], None)
        self.assertEqual(sem["homepage"], "https://example.com/deploy")
        self.assertEqual(sem["tags"], [])
        self.assertEqual(sem["stars"], 0)
        self.assertEqual(sem["url"], "https://github.com/TestUser/sem-linguagem")

        recente = by_name["recente-python"]
        self.assertEqual(recente["stars"], 2)
        self.assertIsNone(recente["homepage"])
        self.assertEqual(recente["topics"], ["dados", "streamlit"])
        self.assertEqual(recente["tags"], ["Python", "dados", "streamlit"])
        for key in ("name", "description", "language", "stars", "url", "homepage", "topics", "pushed_at", "tags"):
            self.assertIn(key, recente)

    def test_map_repo_handles_empty_and_missing_fields(self) -> None:
        mapped = sync_projects.map_repo(
            {
                "name": "x",
                "full_name": "u/x",
                "description": "  ",
                "language": None,
                "stargazers_count": "3",
                "html_url": "https://github.com/u/x",
                "homepage": "",
                "topics": ["a", "a", "b"],
                "pushed_at": None,
            }
        )
        self.assertEqual(mapped["stars"], 3)
        self.assertIsNone(mapped["description"])
        self.assertIsNone(mapped["homepage"])
        self.assertEqual(mapped["topics"], ["a", "b"])
        self.assertEqual(mapped["tags"], ["a", "b"])
        self.assertIsNone(mapped["pushed_at"])

    def test_paginate_repos_stops_on_short_page(self) -> None:
        calls: list[int] = []

        def fetch(page: int):
            calls.append(page)
            return [make_repo(1, "a"), make_repo(2, "b")]

        repos = sync_projects.paginate_repos(fetch)
        self.assertEqual(calls, [1])
        self.assertEqual(len(repos), 2)

    def test_paginate_repos_reads_next_page_and_dedupes(self) -> None:
        page1 = [make_repo(i, f"repo-{i}") for i in range(1, 101)]
        page2 = [make_repo(100, "repo-100"), make_repo(101, "repo-101")]
        calls: list[int] = []

        def fetch(page: int):
            calls.append(page)
            return page1 if page == 1 else page2 if page == 2 else []

        repos = sync_projects.paginate_repos(fetch)
        self.assertEqual(calls, [1, 2])
        self.assertEqual(len(repos), 101)


class TestSyncProjectsSafetyAndCli(unittest.TestCase):
    def test_api_failure_preserves_existing_file_and_returns_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "projects.json"
            original = '{"mantido": true}\n'
            output.write_text(original, encoding="utf-8")

            def failing_fetch(_page: int):
                raise sync_projects.GitHubApiError("API do GitHub respondeu HTTP 403 (rate limit)")

            stderr = io.StringIO()
            with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
                rc = sync_projects.sync_projects(
                    output_path=output,
                    hidden_repos=[],
                    fetch_page=failing_fetch,
                )
            self.assertEqual(rc, 0)
            self.assertEqual(output.read_text(encoding="utf-8"), original)
            self.assertIn("AVISO", stderr.getvalue())
            self.assertIn("403", stderr.getvalue())
            self.assertIn("mantendo", stderr.getvalue())

    def test_success_writes_file_and_preserves_timestamp_when_unchanged(self) -> None:
        repos = [make_repo(1, "a", pushed_at="2026-01-01T00:00:00Z")]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "projects.json"
            first = sync_projects.datetime(2026, 1, 1, tzinfo=sync_projects.timezone.utc)
            second = sync_projects.datetime(2026, 6, 1, tzinfo=sync_projects.timezone.utc)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    sync_projects.sync_projects(
                        output_path=output,
                        hidden_repos=[],
                        fetch_page=lambda _page: repos,
                        now=first,
                    ),
                    0,
                )
                self.assertEqual(
                    sync_projects.sync_projects(
                        output_path=output,
                        hidden_repos=[],
                        fetch_page=lambda _page: repos,
                        now=second,
                    ),
                    0,
                )
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["generated_at"], "2026-01-01T00:00:00Z")

            # Um novo repositório público aparece automaticamente no topo.
            newer = repos + [
                make_repo(2, "novo", pushed_at="2026-07-01T00:00:00Z")
            ]
            with redirect_stdout(io.StringIO()):
                sync_projects.sync_projects(
                    output_path=output,
                    hidden_repos=[],
                    fetch_page=lambda _page: newer,
                    now=second,
                )
            updated = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(updated["generated_at"], "2026-06-01T00:00:00Z")
            self.assertEqual(updated["projects"][0]["name"], "novo")
            self.assertEqual(updated["stats"]["visible_projects"], 2)

    def test_cli_with_offline_repos_json_and_hidden_from_curated(self) -> None:
        repos = [make_repo(1, "visivel"), make_repo(2, "oculto")]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fixture = tmp_path / "repos.json"
            fixture.write_text(json.dumps(repos), encoding="utf-8")
            curated = tmp_path / "curated.json"
            curated.write_text(
                json.dumps({"hidden_repos": ["oculto"]}), encoding="utf-8"
            )
            output = tmp_path / "projects.json"
            with redirect_stdout(io.StringIO()):
                rc = sync_projects.main(
                    [
                        "--repos-json",
                        str(fixture),
                        "--curated",
                        str(curated),
                        "--output",
                        str(output),
                    ]
                )
            self.assertEqual(rc, 0)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual([p["name"] for p in data["projects"]], ["visivel"])
            self.assertEqual(data["stats"]["hidden_excluded"], 1)

    def test_cli_invalid_fixture_preserves_existing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fixture = tmp_path / "quebrado.json"
            fixture.write_text("{nao e json", encoding="utf-8")
            output = tmp_path / "projects.json"
            output.write_text('{"ok": 1}\n', encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
                rc = sync_projects.main(
                    ["--repos-json", str(fixture), "--output", str(output)]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(output.read_text(encoding="utf-8"), '{"ok": 1}\n')
            self.assertIn("AVISO", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
