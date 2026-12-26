# Portfólio & CV — Andrey Moura Gouvêa

Site pessoal e currículo online (PT-BR), estático, pré-renderizado em HTML + CSS + JS puro (sem framework) e **dirigido por dados**. O conteúdo vem de três fontes:

- `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf` — CV oficial em PDF (fonte primária de dados pessoais, experiências, formação, competências, cursos e idiomas);
- `data/curated.json` — curadoria editável à mão (destaques, descrições/tags em PT-BR, repositórios ocultos, links de deploy manuais, métricas do hero e ordem da faixa de stacks);
- API pública do GitHub (`AndreyMouraGouvea`) — repositórios públicos, linguagens, estrelas e datas de atualização.

Os scripts em `scripts/` transformam essas fontes em `data/cv.json` e `data/projects.json` e geram as páginas `index.html` e `projetos.html` na raiz do repositório. O deploy é estático, sem build step no Vercel.

## Estrutura do repositório

```text
.
├── index.html                  # página inicial gerada (não editar à mão)
├── projetos.html               # lista completa de projetos gerada (não editar à mão)
├── assets/
│   ├── cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf   # fonte do CV (não alterada pelos scripts)
│   ├── img/andrey-avatar.jpg                 # retrato usado no hero e em og:image
│   ├── img/favicon.svg                       # favicon próprio (monograma AG)
│   ├── css/site.css                          # identidade visual (CSS puro)
│   └── js/site.js                            # menu mobile, reveal, filtros progressivos
├── data/
│   ├── curated.json            # curadoria manual (editável)
│   ├── cv.json                 # gerado por scripts/sync_cv.py
│   └── projects.json           # gerado por scripts/sync_projects.py
├── scripts/
│   ├── common.py               # utilidades compartilhadas
│   ├── sync_cv.py              # PDF/texto -> data/cv.json
│   ├── sync_projects.py        # API GitHub -> data/projects.json
│   ├── build_site.py           # data/*.json + templates/ -> index.html e projetos.html
│   └── test_*.py               # testes (unittest, sem rede)
├── templates/
│   ├── base.html               # head/SEO, header, menu mobile, rodapé
│   ├── index.html              # hero, stacks, métricas, projetos, sobre, contato
│   ├── projetos.html           # todos os projetos + busca/filtros
│   └── _icons.html             # macros de ícones SVG próprios
├── .github/workflows/sync.yml  # automação diária e por push
├── requirements.txt            # pypdf + Jinja2
└── vercel.json                 # apenas headers de segurança/cache (sem build)
```

## Como o site é gerado

1. **`scripts/sync_cv.py`** extrai o texto do PDF com `pypdf` (usando `space_width=100`, necessário porque o PDF oficial codifica os espaços entre palavras como ajustes de kerning/TJ), interpreta as seções do CV e escreve `data/cv.json` de forma atômica: nome, headline, localização, contato, resumo, experiências (cargo, empresa, período, bullets), projetos e liderança, formação, competências técnicas, cursos e idiomas.
   - Se o PDF mudar e alguma seção/campo essencial não for encontrado, o script termina com erro claro (código 1) e **preserva** o `data/cv.json` existente.
   - Também aceita texto alternativo para testes: `--text "..."`, `--text-file caminho.txt` ou `--pdf outro.pdf` e `--output caminho.json`.
   - Se o conteúdo não mudou, o timestamp de extração existente é preservado para evitar commits diários desnecessários.
2. **`scripts/sync_projects.py`** consulta a API REST do GitHub (`/users/AndreyMouraGouvea/repos?per_page=100&type=owner`, paginado), usando `GITHUB_TOKEN` se estiver no ambiente (ou anônimo). Filtra repositórios privados, forks, arquivados, `cv`, o repositório de perfil e os nomes listados em `hidden_repos`; ordena por `pushed_at` decrescente e grava `data/projects.json` com os campos de cada projeto (nome, descrição, linguagem, estrelas, URL, homepage/deploy, topics, pushed_at, tags) e estatísticas agregadas (total de repositórios públicos, visíveis, estrelas, contagem/percentual por linguagem, último push).
   - Em falha de rede ou rate limit da API, o script imprime um aviso, **mantém o `data/projects.json` existente** e sai com código 0 para não quebrar o build.
   - `--repos-json arquivo.json` permite gerar offline a partir de uma fixture local (usado nos testes).
3. **`scripts/build_site.py`** lê `data/cv.json`, `data/projects.json` e `data/curated.json`, valida os dados (falha com mensagem clara se algo estiver inválido ou se faltar asset/PDF), combina curadoria + dados automáticos e renderiza `templates/` com Jinja2 para `index.html` e `projetos.html` na raiz. Tudo é HTML pré-renderizado: o site funciona sem JavaScript (o JS só adiciona menu mobile, reveal on scroll e busca/filtros progressivos).

### Combinação curado + automático

No grid da home, a ordem é sempre:

1. os repositórios de `featured` (em `data/curated.json`), na ordem definida ali, com título/descrição/tags em PT-BR de `project_overrides` e deploy de `deploy_links`/`project_overrides`/homepage do GitHub;
2. os repositórios públicos mais recentes (ordenados por `pushed_at`), até `recent_limit` itens, que não estejam repetidos nem ocultos.

Assim, **qualquer novo repositório público aparece automaticamente** na lista completa de `projetos.html` e, por ser recente, entra também no grid da home. Repositórios antigos de estudo continuam disponíveis na lista completa, mas não ocupam destaque. Os cards "Projetos e liderança" vêm diretamente de `data/cv.json`.

## Como atualizar o CV

1. Substitua o arquivo `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf` pela nova versão em PDF. Mantenha o mesmo nome (ou ajuste `cv_pdf` em `data/curated.json` se renomear) e os títulos de seção usados no CV:
   - `Resumo profissional`
   - `Experiência profissional`
   - `Projetos e liderança`
   - `Formação acadêmica`
   - `Competências técnicas`
   - `Cursos e idiomas`
2. Faça commit e push na branch `main`.
3. O workflow `.github/workflows/sync.yml` roda sozinho (o gatilho de `push` observa `assets/cv/**`), regenera `data/cv.json`, `data/projects.json`, `index.html` e `projetos.html`, roda os testes e commita como `github-actions[bot]` se houver diferença. O Vercel então faz o deploy do novo commit.

Também é possível rodar tudo manualmente (veja abaixo). Se o PDF estiver em um formato inesperado, `sync_cv.py` falha sem sobrescrever `data/cv.json`, e o site continua no ar com os últimos dados válidos.

## Como editar `data/curated.json`

O arquivo é JSON puro, editável à mão:

- `site_url`: URL pública do site (ex.: `https://seu-projeto.vercel.app`). Quando preenchido, é usado em `canonical`, `og:url` e na URL absoluta de `og:image`/JSON-LD. Pode ficar `""`; nesse caso as imagens usam caminho relativo.
- `cv_pdf`: caminho do PDF do CV dentro do repositório (padrão `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf`).
- `github_username`: usuário do GitHub sincronizado (padrão `AndreyMouraGouvea`).
- `featured`: lista ordenada de nomes de repositórios (como no GitHub) que viram os primeiros cards do grid da home.
- `hidden_repos`: lista de repositórios que **não** devem aparecer em lugar nenhum do site (são filtrados no sync e reforçados no build).
- `deploy_links`: mapa opcional `"nome-do-repo": "https://url-do-deploy"` para links manuais de deploy (útil quando o campo `homepage` do GitHub está vazio/errado).
- `project_overrides`: mapa por nome de repositório com:
  - `title`: título em PT-BR;
  - `description`: descrição em PT-BR;
  - `tags`: lista de tags exibidas nos cards e usadas no filtro;
  - `deploy`: URL de deploy (alternativa a `deploy_links`);
  - `category`: selo opcional de categoria.
- `recent_limit`: quantos repositórios recentes não curados entram automaticamente no grid da home (padrão `2`; use `0` para desligar).
- `hero_metrics`: lista de métricas exibidas na faixa de números. Cada item tem `value`, `label` e, opcionalmente, `detail` e `tone` (`python`, `powerbi`, `excel` ou `neutral`).
  - **Fallback:** se `hero_metrics` for omitido ou estiver vazio, o build deriva as métricas dos bullets do CV que tenham duas grandezas de tempo (ex.: "5 horas ... 3 minutos" vira `5h → 3min`; "um mês ... 3 horas" vira `1 mês → 3h`; "10 horas diárias ... 1 hora" vira `10h/dia → 1h`). O texto das experiências e bullets sempre vem do CV; só o resumo das métricas usa a curadoria quando presente.
  - As métricas dinâmicas do GitHub (total de repositórios públicos e estrelas, quando houver) são sempre acrescentadas ao final pelo build a partir de `data/projects.json`.
- `stack`: lista de chips da faixa de stacks/ferramentas. Se omitida, o build usa o grupo "Tecnologias" de `data/cv.json`.

## Rodar localmente

Requer Python 3.10+ (o CI usa 3.12).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1) (opcional) atualizar os dados
python scripts/sync_cv.py
python scripts/sync_projects.py        # define GITHUB_TOKEN se quiser evitar rate limit anônimo
# 2) gerar o site
python scripts/build_site.py
# 3) servir localmente
python -m http.server 8000
# abra http://localhost:8000 e http://localhost:8000/projetos.html
```

Para rodar offline os testes de projetos ou simular dados: `python scripts/sync_projects.py --repos-json caminho.json --output tmp/projects.json`. Para testar o parser do CV com outro texto: `python scripts/sync_cv.py --text-file tmp/cv.txt --output tmp/cv.json`.

## Testes

```bash
python -m unittest discover -s scripts -p 'test_*.py' -v
```

Os testes cobrem:

- extração/parse do PDF atual (identidade, contato, resumo, todas as experiências e bullets, projetos e liderança — incluindo o item CAART sem marcador de bullet no PDF —, formação, competências, cursos e idiomas), texto alternativo via argumento/arquivo, métricas de fallback e preservação do JSON existente em caso de erro;
- filtragem/ordenação/agregação de projetos com fixtures (sem rede), paginação simulada, normalização de homepage/tags, preservação do `projects.json` em falha/rate limit e CLI offline;
- build do site (seções e metadados, links de assets existentes, HTML com tags balanceadas e sem placeholders, página de projetos completa e funcional sem JS, combinação curadoria + recentes, ocultos, métricas de fallback que acompanham mudanças no CV, falha segura sem sobrescrever HTML em caso de dados inválidos).

## Automação (GitHub Actions)

`.github/workflows/sync.yml` roda em:

- `push` em `main` que altere `assets/cv/**`, `data/curated.json`, `templates/**`, `scripts/**`, `requirements.txt` ou o próprio workflow;
- `schedule` diário (`17 9 * * *` UTC);
- `workflow_dispatch` manual.

O job tem `permissions: contents: write`, `concurrency` para evitar corridas e executa: checkout → Python 3.12 → `pip install -r requirements.txt` → `sync_cv.py` → `sync_projects.py` (com `GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}`) → `build_site.py` → testes → se houver diff, commit com `github-actions[bot]` e mensagem `chore: sincroniza CV e projetos do GitHub` e `git push`.

Não são usados marcadores `[skip ci]`/`[skip vercel]`, então o Vercel faz o deploy do commit atualizado. Pushes feitos com `GITHUB_TOKEN` não disparam novos workflows (não há loop), e o job ainda ignora explicitamente eventos `push` cujo ator seja `github-actions[bot]`.

## Deploy

O deploy é estático na raiz do repositório: `index.html`, `projetos.html`, `assets/`, `data/` e `vercel.json` (apenas headers de cache/segurança; não há build step). Com a integração Git do Vercel configurada na branch `main`, cada push (incluindo os commits do bot) publica automaticamente.

Para gerar URLs absolutas em `canonical`, Open Graph e JSON-LD, preencha `site_url` em `data/curated.json` com o domínio final do projeto no Vercel e rode `python scripts/build_site.py` (ou dê push; o workflow regenera).

## Identidade visual e acessibilidade

- Tema escuro editorial "painel/notebook de dados", com paleta das stacks prediletas: Python (`#3776AB` / `#FFD43B`), Power BI (`#F2C811`) e Excel (`#217346`), com variações de alto contraste para texto (WCAG AA).
- Tipografia Google Fonts: **Space Grotesk** (títulos e texto) e **IBM Plex Mono** (rótulos, números e tags), com fallback de sistema; no máximo duas famílias.
- Motivos originais de dados/transporte: grid de planilha, gráfico de barras no retrato, linha de rota pontilhada, marquee de chips de stack, cantos técnicos e monograma AG próprio no favicon.
- HTML semântico, `lang="pt-BR"`, skip link, foco visível, menu mobile com `aria-expanded`/Escape, `prefers-reduced-motion` respeitado (desliga reveal, marquee e transições), SEO com title/description/Open Graph/Twitter usando `assets/img/andrey-avatar.jpg`, favicon SVG e `theme-color`.
- Layout responsivo de 320px a telas largas; `projetos.html` mostra a lista completa sem JavaScript e ativa busca por texto + filtros de linguagem/tag quando o JS está disponível.

## Limitações e observações

- O parser do CV depende dos títulos de seção e do formato de bullets/contatos do CV oficial; alterações estruturais no PDF podem exigir ajuste em `scripts/sync_cv.py` (e o script falhará com mensagem clara antes de sobrescrever os dados).
- A API anônima do GitHub tem limite de 60 requisições/hora; no CI é usado o `GITHUB_TOKEN` do workflow. Sem rede, o último `data/projects.json` válido é mantido.
- `data/cv.json`, `data/projects.json`, `index.html` e `projetos.html` são versionados para que o deploy funcione mesmo se o workflow não rodar; não edite os três primeiros à mão (exceto `data/curated.json`).
