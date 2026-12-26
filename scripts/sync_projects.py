#!/usr/bin/env python3
"""Sincroniza os repositórios públicos do GitHub e gera ``data/projects.json``.

Consulta a API REST do GitHub (paginada), filtra forks/arquivados/privados e
repositórios fora do portfólio (``cv``, perfil, ocultos em ``curated.json``),
ordena por ``pushed_at`` decrescente e grava estatísticas agregadas.

Se a API falhar ou atingir rate limit, o ``data/projects.json`` existente é
preservado e o script sai com um aviso (código 0), para não quebrar o build.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

try:  # execução como `python scripts/sync_projects.py`
    from common import (
        DEFAULT_CURATED_JSON,
        DEFAULT_PROJECTS_JSON,
        DataError,
        display_path,
        read_json,
        slugify,
        write_json_atomic,
    )
except ImportError:  # pragma: no cover - import como pacote em testes externos
    from scripts.common import (  # type: ignore[no-redef]
        DEFAULT_CURATED_JSON,
        DEFAULT_PROJECTS_JSON,
        DataError,
        display_path,
        read_json,
        slugify,
        write_json_atomic,
    )


DEFAULT_USERNAME = "AndreyMouraGouvea"
API_BASE = "https://api.github.com"
PER_PAGE = 100
MAX_PAGES = 10
EXCLUDED_NAMES = {"cv", ".github"}
USER_AGENT = "portfolio-cv-sync/1.0 (+https://github.com/AndreyMouraGouvea/cv)"


class GitHubApiError(RuntimeError):
    """Falha ao consultar a API do GitHub."""


def load_hidden_repos(curated_path: Path) -> list[str]:
    """Lê a lista de repositórios ocultos de ``curated.json`` (tolerante a falhas)."""
    path = Path(curated_path)
    if not path.exists():
        return []
    try:
        data = read_json(path, label=path.name)
    except DataError as exc:
        print(f"AVISO: não foi possível ler {display_path(path)}: {exc}", file=sys.stderr)
        return []
    if not isinstance(data, dict):
        print(f"AVISO: {display_path(path)} deve conter um objeto JSON; ignorando.", file=sys.stderr)
        return []
    hidden = data.get("hidden_repos", [])
    if not isinstance(hidden, list):
        print(
            f"AVISO: 'hidden_repos' em {display_path(path)} deve ser uma lista; ignorando.",
            file=sys.stderr,
        )
        return []
    return [str(name).strip() for name in hidden if str(name).strip()]


def fetch_page_http(
    page: int,
    *,
    username: str = DEFAULT_USERNAME,
    token: str | None = None,
    api_base: str = API_BASE,
    timeout: float = 20.0,
) -> list[dict[str, Any]]:
    """Busca uma página de repositórios do dono na API REST do GitHub."""
    url = (
        f"{api_base.rstrip('/')}/users/{username}/repos"
        f"?per_page={PER_PAGE}&type=owner&page={page}"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
            data = json.loads(payload)
    except urllib.error.HTTPError as exc:
        hint = ""
        if exc.code == 403:
            hint = " (possível rate limit ou acesso negado)"
        elif exc.code == 404:
            hint = " (usuário não encontrado)"
        raise GitHubApiError(f"API do GitHub respondeu HTTP {exc.code}{hint}") from exc
    except urllib.error.URLError as exc:
        raise GitHubApiError(f"falha de rede ao acessar a API do GitHub: {exc.reason}") from exc
    except TimeoutError as exc:
        raise GitHubApiError("timeout ao acessar a API do GitHub") from exc
    except json.JSONDecodeError as exc:
        raise GitHubApiError("resposta da API do GitHub não é um JSON válido") from exc
    except OSError as exc:
        raise GitHubApiError(f"erro de conexão com a API do GitHub: {exc}") from exc

    if not isinstance(data, list):
        raise GitHubApiError("resposta inesperada da API do GitHub (esperava uma lista)")
    return data


def paginate_repos(
    fetch_page: Callable[[int], list[dict[str, Any]]],
    *,
    max_pages: int = MAX_PAGES,
) -> list[dict[str, Any]]:
    """Coleta todas as páginas de repositórios, evitando duplicatas."""
    all_repos: list[dict[str, Any]] = []
    seen: set[str] = set()
    for page in range(1, max_pages + 1):
        batch = fetch_page(page)
        if not isinstance(batch, list):
            raise GitHubApiError(f"página {page} da API do GitHub não retornou uma lista")
        if not batch:
            break
        for repo in batch:
            if not isinstance(repo, dict):
                continue
            key = str(repo.get("id") or repo.get("full_name") or repo.get("name") or "")
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            all_repos.append(repo)
        if len(batch) < PER_PAGE:
            break
    return all_repos


def map_repo(repo: dict[str, Any]) -> dict[str, Any]:
    """Converte um objeto da API do GitHub no formato enxuto do portfólio."""
    name = str(repo.get("name") or "").strip()
    homepage = str(repo.get("homepage") or "").strip()
    if homepage and not homepage.lower().startswith(("http://", "https://")):
        homepage = "https://" + homepage
    if homepage in {"", "https://", "http://"}:
        homepage = ""

    topics_raw = repo.get("topics") or []
    topics: list[str] = []
    if isinstance(topics_raw, list):
        for topic in topics_raw:
            topic = str(topic).strip()
            if topic and topic not in topics:
                topics.append(topic)

    language_raw = repo.get("language")
    language = str(language_raw).strip() if language_raw else None
    tags: list[str] = []
    if language:
        tags.append(language)
    for topic in topics:
        if topic not in tags:
            tags.append(topic)

    try:
        stars = int(repo.get("stargazers_count") or 0)
    except (TypeError, ValueError):
        stars = 0

    pushed_at = str(repo.get("pushed_at") or repo.get("updated_at") or "").strip() or None
    created_at = str(repo.get("created_at") or "").strip() or None
    full_name = str(repo.get("full_name") or "").strip() or name
    url = str(repo.get("html_url") or "").strip() or (
        f"https://github.com/{full_name}" if full_name else ""
    )

    return {
        "name": name,
        "full_name": full_name,
        "description": str(repo.get("description") or "").strip() or None,
        "language": language,
        "stars": stars,
        "url": url,
        "homepage": homepage or None,
        "topics": topics,
        "tags": tags,
        "pushed_at": pushed_at,
        "created_at": created_at,
        "is_fork": bool(repo.get("fork")),
        "is_archived": bool(repo.get("archived")),
        "category": None,
    }


def _is_public(repo: dict[str, Any]) -> bool:
    return not bool(repo.get("private")) and not bool(repo.get("disabled"))


def _base_excluded_name(name: str, username: str) -> bool:
    lowered = name.strip().lower()
    return lowered in EXCLUDED_NAMES or lowered == username.strip().lower()


def build_projects_data(
    repos: Iterable[dict[str, Any]],
    *,
    username: str = DEFAULT_USERNAME,
    hidden_repos: Iterable[str] = (),
    now: datetime | None = None,
) -> dict[str, Any]:
    """Filtra, ordena e agrega os repositórios públicos."""
    now = now or datetime.now(timezone.utc)
    hidden = {str(name).strip().lower() for name in hidden_repos if str(name).strip()}

    repo_list = [repo for repo in repos if isinstance(repo, dict)]
    public_repos = [repo for repo in repo_list if _is_public(repo)]

    forks_excluded = 0
    archived_excluded = 0
    hidden_excluded = 0
    name_excluded = 0
    projects: list[dict[str, Any]] = []

    for repo in public_repos:
        name = str(repo.get("name") or "")
        if repo.get("fork"):
            forks_excluded += 1
            continue
        if repo.get("archived"):
            archived_excluded += 1
            continue
        if not name:
            continue
        if _base_excluded_name(name, username):
            name_excluded += 1
            continue
        if name.strip().lower() in hidden:
            hidden_excluded += 1
            continue
        projects.append(map_repo(repo))

    # Ordem: pushed_at mais recente primeiro; empate resolvido por nome.
    projects.sort(key=lambda item: item["name"].lower())
    projects.sort(key=lambda item: item["pushed_at"] or "", reverse=True)

    language_counts = Counter(
        item["language"] for item in projects if item.get("language")
    )
    total_with_language = sum(language_counts.values())
    languages = [
        {
            "name": lang,
            "count": count,
            "percent": round((count / total_with_language) * 100, 1)
            if total_with_language
            else 0.0,
        }
        for lang, count in sorted(
            language_counts.items(), key=lambda pair: (-pair[1], pair[0].lower())
        )
    ]

    pushed_dates = [item["pushed_at"] for item in projects if item.get("pushed_at")]
    stats = {
        "username": username,
        "total_public": len(public_repos),
        "visible_projects": len(projects),
        "forks_excluded": forks_excluded,
        "archived_excluded": archived_excluded,
        "hidden_excluded": hidden_excluded,
        "excluded_by_name": name_excluded,
        "stars": sum(item["stars"] for item in projects),
        "languages": languages,
        "latest_push": max(pushed_dates) if pushed_dates else None,
        "hidden_repos": sorted(hidden),
    }
    return {
        "schema_version": 1,
        "username": username,
        "generated_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "stats": stats,
        "projects": projects,
    }


def _strip_volatile(data: dict[str, Any]) -> dict[str, Any]:
    clone = dict(data)
    clone.pop("generated_at", None)
    return clone


def sync_projects(
    *,
    output_path: Path = DEFAULT_PROJECTS_JSON,
    curated_path: Path = DEFAULT_CURATED_JSON,
    username: str = DEFAULT_USERNAME,
    token: str | None = None,
    fetch_page: Callable[[int], list[dict[str, Any]]] | None = None,
    hidden_repos: list[str] | None = None,
    now: datetime | None = None,
) -> int:
    """Executa a sincronização. Em falha da API, preserva o arquivo e retorna 0."""
    now = now or datetime.now(timezone.utc)
    hidden = hidden_repos if hidden_repos is not None else load_hidden_repos(curated_path)

    existing: Any = None
    if output_path.exists():
        try:
            existing = read_json(output_path, label=output_path.name)
        except DataError:
            existing = None

    if fetch_page is None:
        token = token if token is not None else os.environ.get("GITHUB_TOKEN")

        def _fetch(page: int) -> list[dict[str, Any]]:
            return fetch_page_http(page, username=username, token=token)

        fetch = _fetch
    else:
        fetch = fetch_page

    try:
        repos = paginate_repos(fetch)
    except Exception as exc:  # rede/rate limit/JSON inválido: não quebra o build
        print(
            f"AVISO: falha ao consultar a API do GitHub ({exc}); "
            f"mantendo {display_path(output_path)} existente.",
            file=sys.stderr,
        )
        return 0

    data = build_projects_data(
        repos, username=username, hidden_repos=hidden, now=now
    )

    if isinstance(existing, dict) and _strip_volatile(existing) == _strip_volatile(data):
        existing_ts = existing.get("generated_at")
        if existing_ts:
            data["generated_at"] = existing_ts
            print(
                f"Projetos sem alterações em {display_path(output_path)} "
                f"({data['stats']['visible_projects']} repositórios visíveis)."
            )
            return 0

    try:
        write_json_atomic(output_path, data)
    except OSError as exc:
        print(
            f"AVISO: não foi possível gravar {display_path(output_path)}: {exc}",
            file=sys.stderr,
        )
        return 0

    print(
        f"Projetos sincronizados em {display_path(output_path)}: "
        f"{data['stats']['visible_projects']} visíveis de "
        f"{data['stats']['total_public']} públicos."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sincroniza repositórios públicos do GitHub para data/projects.json."
    )
    parser.add_argument("--output", default=str(DEFAULT_PROJECTS_JSON))
    parser.add_argument("--curated", default=str(DEFAULT_CURATED_JSON))
    parser.add_argument("--username", default=DEFAULT_USERNAME)
    parser.add_argument(
        "--repos-json",
        help="Arquivo local com a lista de repos (formato da API) para modo offline/testes.",
    )
    args = parser.parse_args(argv)

    curated_path = Path(args.curated)
    if args.repos_json:
        try:
            raw = json.loads(Path(args.repos_json).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(
                f"AVISO: não foi possível ler {args.repos_json} ({exc}); "
                f"mantendo {display_path(Path(args.output))} existente.",
                file=sys.stderr,
            )
            return 0
        if isinstance(raw, dict):
            raw = raw.get("repos", raw.get("projects", []))
        if not isinstance(raw, list):
            print(
                f"AVISO: {args.repos_json} deve conter uma lista de repositórios; "
                "mantendo o arquivo existente.",
                file=sys.stderr,
            )
            return 0
        return sync_projects(
            output_path=Path(args.output),
            curated_path=curated_path,
            username=args.username,
            fetch_page=lambda _page: raw,
        )

    return sync_projects(
        output_path=Path(args.output),
        curated_path=curated_path,
        username=args.username,
    )


if __name__ == "__main__":
    raise SystemExit(main())
