# Portfólio & CV — Andrey Moura Gouvêa

Site pessoal e currículo online (PT-BR), estático, pré-renderizado em HTML + CSS + JS puro (sem framework) e **dirigido por dados**. O conteúdo vem de quatro fontes:

- `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf` — CV oficial em PDF (fonte primária dos fatos do CV: experiências, formação, competências, cursos e idiomas);
- `data/linkedin.json` — dados do perfil público do LinkedIn (captura local feita pelo dono em navegador logado, sem credenciais no repositório): about, experiências complementares, formação extra, 10 certificações, idiomas, top skills, 4 posts originais e temas acompanhados;
- `data/curated.json` — curadoria editável à mão (destaques, descrições/tags em PT-BR, repositórios ocultos, links de deploy manuais, métricas do hero e ordem da faixa de stacks);
- API pública do GitHub (`AndreyMouraGouvea`) — repositórios públicos, linguagens, estrelas e datas de atualização.

Os scripts em `scripts/` transformam essas fontes em `data/cv.json` e `data/projects.json` e geram as páginas `index.html` e `projetos.html` na raiz do repositório. O deploy é estático no **GitHub Pages** em `https://andreymouragouvea.github.io/cv/`, publicado pelo próprio GitHub Actions (sem build step externo).

## Estrutura do repositório

```text
.
├── index.html                  # página inicial gerada (não editar à mão)
├── projetos.html               # lista completa de projetos gerada (não editar à mão)
├── .nojekyll                   # faz o GitHub Pages servir os arquivos sem processar Jekyll
├── assets/
│   ├── cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf   # fonte do CV (não alterada pelos scripts)
│   ├── img/andrey-linkedin.jpg               # retrato (perfil do LinkedIn) usado no hero e em og:image
│   ├── img/favicon.svg                       # favicon próprio (monograma AMG)
│   ├── css/site.css                          # identidade visual (CSS puro)
│   └── js/site.js                            # menu mobile, reveal, filtros progressivos
├── data/
│   ├── curated.json            # curadoria manual (editável)
│   ├── linkedin.json           # dados do LinkedIn (captura local; editável/substituível)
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
│   ├── index.html              # hero, stacks, métricas, projetos, sobre, LinkedIn, contato
│   ├── projetos.html           # todos os projetos + busca/filtros
│   └── _icons.html             # macros de ícones SVG próprios
├── .github/workflows/sync.yml  # sincronização + deploy no GitHub Pages
└── requirements.txt            # pypdf + Jinja2
```

## Como o site é gerado

1. **`scripts/sync_cv.py`** extrai o texto do PDF com `pypdf` (usando `space_width=100`, necessário porque o PDF oficial codifica os espaços entre palavras como ajustes de kerning/TJ), interpreta as seções do CV e escreve `data/cv.json` de forma atômica: nome, headline, localização, contato, resumo, experiências (cargo, empresa, período, bullets), projetos e liderança, formação, competências técnicas, cursos e idiomas.
   - Se o PDF mudar e alguma seção/campo essencial não for encontrado, o script termina com erro claro (código 1) e **preserva** o `data/cv.json` existente.
   - Também aceita texto alternativo para testes: `--text "..."`, `--text-file caminho.txt` ou `--pdf outro.pdf` e `--output caminho.json`.
   - Se o conteúdo não mudou, o timestamp de extração existente é preservado para evitar commits diários desnecessários.
2. **`scripts/sync_projects.py`** consulta a API REST do GitHub (`/users/AndreyMouraGouvea/repos?per_page=100&type=owner`, paginado), usando `GITHUB_TOKEN` se estiver no ambiente (ou anônimo). Filtra repositórios privados, forks, arquivados, `cv`, o repositório de perfil e os nomes listados em `hidden_repos`; ordena por `pushed_at` decrescente e grava `data/projects.json` com os campos de cada projeto (nome, descrição, linguagem, estrelas, URL, homepage/deploy, topics, pushed_at, tags) e estatísticas agregadas (total de repositórios públicos, visíveis, estrelas, contagem/percentual por linguagem, último push).
   - Em falha de rede ou rate limit da API, o script imprime um aviso, **mantém o `data/projects.json` existente** e sai com código 0 para não quebrar o build.
   - `--repos-json arquivo.json` permite gerar offline a partir de uma fixture local (usado nos testes).
3. **`scripts/build_site.py`** lê `data/cv.json`, `data/projects.json`, `data/curated.json` e `data/linkedin.json`, valida todos os dados (falha com mensagem clara se algo estiver inválido, se faltar `data/linkedin.json` ou se faltar asset/PDF), combina curadoria + dados automáticos + LinkedIn e renderiza `templates/` com Jinja2 para `index.html` e `projetos.html` na raiz. Tudo é HTML pré-renderizado: o site funciona sem JavaScript (o JS só adiciona menu mobile, reveal on scroll e busca/filtros progressivos).

### Integração do LinkedIn no conteúdo

O build usa `data/linkedin.json` sem duplicar o CV (o PDF continua sendo a fonte primária, especialmente em conflitos de datas):

- **Hero e Sobre:** o campo `about` do LinkedIn (mais completo, inclui desenvolvimento web/mobile freelance) é o lede do hero e o texto do painel "Resumo" no Sobre, com selo/link "também no LinkedIn".
- **Trajetória:** a timeline mostra as duas experiências da Arteris vindas do CV + "Monitor — Amaze Travel · Freelance" (Florianópolis, SC) vinda do LinkedIn, marcada com selo "também no LinkedIn". Formação do CV (Unicamp, Etec, La Verne) é mantida e ganha dois complementos do LinkedIn (ELS Language Centers e Curso Top Guide/Monitoria).
- **Projetos e liderança do CV:** CAART e PIBIC/CNPq ganham notas complementares do LinkedIn com o nome completo da entidade, período do LinkedIn (jul/2023 – out/2026 e ago/2025 – jul/2026) e descrição — sem duplicar cards e mantendo o período/título do CV.
- **Certificações:** painel com as 10 certificações (nome, emissor, data formatada em pt-BR, skills e detalhe quando houver).
- **Idiomas:** os idiomas do CV permanecem e uma lista "Também no LinkedIn" adiciona a visão do LinkedIn (Português nativo, Inglês proficiência profissional plena, Espanhol básico/Duolingo 31).
- **Seção "No LinkedIn" (`#linkedin`) na home:** cards com os 4 posts originais (título, texto resumido + `<details>` para expandir o texto completo, tags, data relativa, link para o perfil/atividade) e painel lateral com headline, localização, seguidores, top skills e `repost_themes` como chips de temas acompanhados.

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
3. O workflow `.github/workflows/sync.yml` roda em qualquer push em `main` (sem filtro de paths), regenera `data/cv.json`, `data/projects.json`, `index.html` e `projetos.html`, roda os testes, commita como `github-actions[bot]` se houver diferença e publica no GitHub Pages no mesmo run.

Também é possível rodar tudo manualmente (veja abaixo). Se o PDF estiver em um formato inesperado, `sync_cv.py` falha sem sobrescrever `data/cv.json`, e o site continua no ar com os últimos dados válidos.

## Como atualizar o LinkedIn (`data/linkedin.json`)

O `data/linkedin.json` é atualizado localmente: o dono captura os dados do próprio perfil no navegador com sessão logada (não há login automatizado, senha, cookie ou token no repositório). O arquivo versionado contém o resultado estruturado dessa captura, com `source`, `profile_url`, `captured_at`, `headline`, `about`, `followers`, `experience`, `education`, `certifications`, `languages`, `top_skills`, `posts` e `repost_themes`.

Para atualizar: substitua `data/linkedin.json` por uma nova captura mantendo o mesmo esquema, rode `python scripts/build_site.py` localmente (ou apenas faça commit/push em `main`) e o workflow regenera as páginas e republica no GitHub Pages. O build **exige** o arquivo e falha com mensagem clara se ele estiver ausente ou inválido, preservando o HTML existente. Datas em inglês do LinkedIn (ex.: `Oct 2026`) são convertidas para pt-BR pelo build (`out/2026`; períodos como `jul/2023 – out/2026`).

## Como editar `data/curated.json`

O arquivo é JSON puro, editável à mão:

- `site_url`: URL pública do site (atualmente `https://andreymouragouvea.github.io/cv`). É usado em `canonical`, `og:url` e na URL absoluta de `og:image`/JSON-LD; os links internos e assets continuam relativos para funcionar no subpath `/cv/`.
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
# 3) servir localmente na raiz
python -m http.server 8000
# abra http://localhost:8000 e http://localhost:8000/projetos.html
```

Para simular exatamente o GitHub Pages (subpath `/cv/`), sirva a pasta pai do repositório e acesse `/cv/`:

```bash
cd ..
python -m http.server 8000
# abra http://localhost:8000/cv/ e http://localhost:8000/cv/projetos.html
```

Todos os links internos e assets (CSS, JS, imagens, favicon, PDF, links entre páginas) são relativos, sem começar com `/`, então funcionam tanto na raiz quanto em `/cv/`.

Para rodar offline os testes de projetos ou simular dados: `python scripts/sync_projects.py --repos-json caminho.json --output tmp/projects.json`. Para testar o parser do CV com outro texto: `python scripts/sync_cv.py --text-file tmp/cv.txt --output tmp/cv.json`.

## Testes

```bash
python -m unittest discover -s scripts -p 'test_*.py' -v
```

Os testes cobrem:

- extração/parse do PDF atual (identidade, contato, resumo, todas as experiências e bullets, projetos e liderança — incluindo o item CAART sem marcador de bullet no PDF —, formação, competências, cursos e idiomas), texto alternativo via argumento/arquivo, métricas de fallback e preservação do JSON existente em caso de erro;
- filtragem/ordenação/agregação de projetos com fixtures (sem rede), paginação simulada, normalização de homepage/tags, preservação do `projects.json` em falha/rate limit e CLI offline;
- build do site (seções e metadados, links de assets existentes e relativos para o subpath `/cv/`, HTML com tags balanceadas e sem placeholders, página de projetos completa e funcional sem JS, combinação curadoria + recentes, ocultos, métricas de fallback que acompanham mudanças no CV, falha segura sem sobrescrever HTML em caso de dados inválidos);
- integração do LinkedIn: seção `#linkedin` com os 4 posts originais e textos completos, temas e top skills, perfil linkado, certificações, idiomas complementares, Monitor na Amaze Travel na timeline sem duplicar Arteris, notas de CAART/PIBIC, formação extra, validação e falha segura quando `data/linkedin.json` falta ou é inválido.

## Automação e deploy (GitHub Pages)

`.github/workflows/sync.yml` roda em:

- `push` em `main` **sem filtro de paths** (qualquer mudança em conteúdo, templates, CSS/JS, dados, README, scripts etc. rebuilda e publica);
- `schedule` diário (`17 9 * * *` UTC);
- `workflow_dispatch` manual.

Permissões: `contents: write`, `pages: write` e `id-token: write`. `concurrency` usa o grupo `github-pages` com `cancel-in-progress: false` para serializar execuções e nunca cancelar um deploy em andamento.

- **Job `sync`:** checkout → Python 3.12 → `pip install -r requirements.txt` → `sync_cv.py` → `sync_projects.py` (com `GITHUB_TOKEN`) → `build_site.py` → testes → se houver diff, commit com `github-actions[bot]` (`chore: sincroniza CV e projetos do GitHub`) e `git push`.
- **Job `deploy` (`needs: sync`):** faz checkout de `main` (já incluindo eventual commit do bot), executa `actions/configure-pages`, remove `.venv`/`.git`, garante `.nojekyll`, envia `actions/upload-pages-artifact` com `path: .` e publica com `actions/deploy-pages` no environment `github-pages` (URL capturada de `steps.deployment.outputs.page_url`).

Como o deploy acontece no mesmo run, commits automáticos feitos com `GITHUB_TOKEN` (que não disparam novos workflows) também são publicados. Não são usados marcadores `[skip ci]`. O `.nojekyll` na raiz evita o processamento Jekyll e garante que arquivos como `data/` e `assets/` sejam servidos estaticamente.

O site fica em **https://andreymouragouvea.github.io/cv/**. O repositório precisa estar público e o Pages habilitado com `build_type=workflow` (configuração feita pelo dono/coordenador; o workflow apenas publica o artefato).

## Identidade visual e acessibilidade

- Tema escuro editorial "painel/notebook de dados", com paleta das stacks prediletas: Python (`#3776AB` / `#FFD43B`), Power BI (`#F2C811`) e Excel (`#217346`), com variações de alto contraste para texto (WCAG AA).
- Tipografia Google Fonts: **Space Grotesk** (títulos e texto) e **IBM Plex Mono** (rótulos, números e tags), com fallback de sistema; no máximo duas famílias.
- Motivos originais de dados/transporte: grid de planilha, gráfico de barras no retrato, linha de rota pontilhada, marquee de chips de stack, cantos técnicos, cards de publicações com detalhes expansíveis nativos (`<details>`) e monograma AMG próprio no favicon.
- HTML semântico, `lang="pt-BR"`, skip link, foco visível, menu mobile com `aria-expanded`/Escape, `prefers-reduced-motion` respeitado (desliga reveal, marquee e transições), SEO com title/description/Open Graph/Twitter usando `assets/img/andrey-linkedin.jpg`, favicon SVG e `theme-color`.
- Layout responsivo de 320px a telas largas; `projetos.html` mostra a lista completa sem JavaScript e ativa busca por texto + filtros de linguagem/tag quando o JS está disponível.

## Limitações e observações

- O parser do CV depende dos títulos de seção e do formato de bullets/contatos do CV oficial; alterações estruturais no PDF podem exigir ajuste em `scripts/sync_cv.py` (e o script falhará com mensagem clara antes de sobrescrever os dados).
- O `data/linkedin.json` é uma captura manual/local do perfil (sem raspagem automática nem credenciais no repo); precisa ser substituído manualmente quando o perfil ou os posts mudarem.
- A API anônima do GitHub tem limite de 60 requisições/hora; no CI é usado o `GITHUB_TOKEN` do workflow. Sem rede, o último `data/projects.json` válido é mantido.
- `data/cv.json`, `data/projects.json`, `index.html` e `projetos.html` são versionados para que o deploy funcione mesmo se o workflow não rodar; não edite esses arquivos à mão (apenas `data/curated.json` e `data/linkedin.json` são fontes editáveis).
