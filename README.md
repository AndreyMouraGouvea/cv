# Portfólio & CV — Andrey Moura Gouvêa

Site pessoal e currículo online **bilíngue (PT-BR e EN)**, estático, pré-renderizado em HTML + CSS + JS puro (sem framework) e **dirigido por dados**. O conteúdo vem de cinco fontes:

- `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf` — CV oficial em PDF em português (fonte primária dos fatos do CV em PT-BR);
- `assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf` — CV oficial em PDF em inglês (mesmo layout, fonte primária dos fatos do CV em EN);
- `data/linkedin.json` — dados do perfil público do LinkedIn (captura local feita pelo dono em navegador logado, sem credenciais no repositório): about, experiências complementares, formação extra, 10 certificações, idiomas, top skills, 4 posts originais e temas acompanhados, com traduções EN;
- `data/curated.json` — curadoria editável à mão (destaques, descrições/tags em PT-BR e EN, repositórios ocultos, links de deploy manuais, métricas do hero e ordem da faixa de stacks);
- API pública do GitHub (`AndreyMouraGouvea`) — repositórios públicos, linguagens, estrelas e datas de atualização.

Os scripts em `scripts/` transformam essas fontes em `data/cv.json` e `data/cv_en.json`, `data/projects.json`, e geram quatro páginas pré-renderizadas na raiz e em `en/`: `index.html`, `projetos.html`, `en/index.html` e `en/projetos.html`. O deploy é estático no **GitHub Pages** em `https://andreymouragouvea.github.io/cv/`, publicado pelo próprio GitHub Actions (sem build step externo).

## Estrutura do repositório

```text
.
├── index.html                  # home PT-BR gerada (não editar à mão)
├── projetos.html               # projetos PT-BR gerada (não editar à mão)
├── en/
│   ├── index.html              # home EN gerada (não editar à mão)
│   └── projetos.html           # projetos EN gerada (não editar à mão)
├── .nojekyll                   # faz o GitHub Pages servir os arquivos sem processar Jekyll
├── assets/
│   ├── cv/
│   │   ├── Andrey_Moura_Gouvea_CV_PT-BR.pdf  # fonte do CV PT-BR (não alterada pelos scripts)
│   │   └── Andrey_Moura_Gouvea_CV_EN.pdf     # fonte do CV EN (não alterada pelos scripts)
│   ├── img/andrey-linkedin.jpg               # retrato (perfil do LinkedIn) usado no hero e em og:image
│   ├── img/favicon.svg                       # favicon próprio (monograma AMG)
│   ├── css/site.css                          # identidade visual (CSS puro), seletor de idioma e menu de CV
│   └── js/site.js                            # menu mobile, dropdown do CV, reveal, filtros progressivos
├── data/
│   ├── curated.json            # curadoria manual PT-BR + bloco "en" com traduções (editável)
│   ├── linkedin.json           # LinkedIn (captura local) + campos "*_en" (editável/substituível)
│   ├── cv.json                 # gerado por scripts/sync_cv.py a partir do PDF PT-BR
│   ├── cv_en.json              # gerado por scripts/sync_cv.py a partir do PDF EN
│   └── projects.json           # gerado por scripts/sync_projects.py
├── scripts/
│   ├── common.py               # utilidades compartilhadas
│   ├── sync_cv.py              # PDFs/texto -> data/cv.json e data/cv_en.json
│   ├── sync_projects.py        # API GitHub -> data/projects.json
│   ├── build_site.py           # data/*.json + templates/ -> 4 páginas HTML (PT e EN)
│   └── test_*.py               # testes (unittest, sem rede)
├── templates/
│   ├── base.html               # head/SEO, hreflang, header, seletor de idioma, menu de CV, rodapé
│   ├── _ui.html                # macro do menu de download do CV (PT-BR e EN)
│   ├── index.html              # hero, stacks, métricas, projetos, sobre, LinkedIn, contato
│   ├── projetos.html           # todos os projetos + busca/filtros
│   └── _icons.html             # macros de ícones SVG próprios
├── .github/workflows/sync.yml  # sincronização + deploy no GitHub Pages
└── requirements.txt            # pypdf + Jinja2
```

## Site bilíngue

- **Páginas PT-BR** na raiz (`index.html`, `projetos.html`, `<html lang="pt-BR">`) e **páginas EN** em `en/` (`en/index.html`, `en/projetos.html`, `<html lang="en">`), todas geradas pelo `scripts/build_site.py` a partir do mesmo template.
- **Seletor de idioma** visível no header (desktop e menu mobile), com `PT` / `EN`; o idioma ativo tem `aria-current="true"` e o link inativo leva à página equivalente no outro idioma (`en/index.html`, `en/projetos.html`, `../index.html`, `../projetos.html`).
- **SEO/alternates**: cada página tem `canonical`, `og:locale`, `og:locale:alternate`, `JSON-LD` traduzido e `<link rel="alternate" hreflang="pt-BR" | "en" | "x-default">` apontando para o par equivalente.
- **Caminhos relativos**: páginas PT usam `assets/...`; páginas EN usam `../assets/...`, `../index.html`, `../projetos.html`, funcionando no subpath `/cv/`.
- **Download de CV**: o botão/menu “Baixar CV” (PT) e “Download CV” (EN) oferece os dois PDFs com `download` e nomes amigáveis:
  - Português (PT-BR) → `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf` (principal na home PT);
  - English (EN) → `assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf` (principal na home EN).
  O menu usa `<details>/<summary>` (funciona sem JavaScript), fecha com Escape/clique fora e fica estático no menu mobile.
- **Conteúdo traduzido**: textos de UI/meta/OG/JSON-LD em inglês; dados do CV vindos de `data/cv_en.json`; curadoria EN em `data/curated.json` (`en.project_overrides` e `en.hero_metrics`); LinkedIn EN via campos `*_en` em `data/linkedin.json`. Nomes próprios de empresas/instituições e descrições originais de repositórios do GitHub são mantidos; os textos curados em destaque, tags, categorias, métricas, certificações, posts e temas são traduzidos.

## Como o site é gerado

1. **`scripts/sync_cv.py`** extrai o texto dos dois PDFs oficiais com `pypdf` (usando `space_width=100`, necessário porque os PDFs codificam os espaços entre palavras como ajustes de kerning/TJ), detecta o idioma pelos títulos de seção (PT-BR ou EN), interpreta as seções do CV e escreve de forma atômica:
   - `data/cv.json` a partir de `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf`;
   - `data/cv_en.json` a partir de `assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf`.
   - Ambos usam o mesmo esquema estruturado: nome, headline, localização, contato, resumo, experiências (cargo, empresa, período, bullets), projetos e liderança, formação, competências técnicas, cursos e idiomas.
   - Sem argumentos, o script sincroniza os dois PDFs. Se qualquer um falhar (seção/campo ausente, PDF inexistente etc.), ele imprime um erro claro identificando PT-BR ou EN (ex.: `ERRO ao sincronizar CV (EN): ...`), retorna código 1 e **preserva** o JSON existente daquele idioma.
   - Também aceita modo de arquivo único para testes: `--pdf outro.pdf --output caminho.json` (detecta o idioma automaticamente; use `--lang pt|en` para forçar), `--text "..."` ou `--text-file caminho.txt`.
   - Se o conteúdo não mudou, o timestamp de extração existente é preservado para evitar commits diários desnecessários.
2. **`scripts/sync_projects.py`** consulta a API REST do GitHub (`/users/AndreyMouraGouvea/repos?per_page=100&type=owner`, paginado), usando `GITHUB_TOKEN` se estiver no ambiente (ou anônimo). Filtra repositórios privados, forks, arquivados, `cv`, o repositório de perfil e os nomes listados em `hidden_repos`; ordena por `pushed_at` decrescente e grava `data/projects.json` com os campos de cada projeto (nome, descrição, linguagem, estrelas, URL, homepage/deploy, topics, pushed_at, tags) e estatísticas agregadas (total de repositórios públicos, visíveis, estrelas, contagem/percentual por linguagem, último push).
   - Em falha de rede ou rate limit da API, o script imprime um aviso, **mantém o `data/projects.json` existente** e sai com código 0 para não quebrar o build.
   - `--repos-json arquivo.json` permite gerar offline a partir de uma fixture local (usado nos testes).
3. **`scripts/build_site.py`** lê `data/cv.json`, `data/cv_en.json`, `data/projects.json`, `data/curated.json` e `data/linkedin.json`, valida todos os dados (falha com mensagem clara se algo estiver inválido, se faltar algum JSON/PDF/asset), aplica as traduções EN, combina curadoria + dados automáticos + LinkedIn e renderiza `templates/` com Jinja2 para `index.html`, `projetos.html`, `en/index.html` e `en/projetos.html`. Tudo é HTML pré-renderizado: o site funciona sem JavaScript (o JS só adiciona menu mobile, dropdown do CV, reveal on scroll e busca/filtros progressivos). O build só grava os arquivos depois de validar e renderizar as quatro páginas com sucesso.

### Integração do LinkedIn no conteúdo

O build usa `data/linkedin.json` sem duplicar o CV (o PDF continua sendo a fonte primária, especialmente em conflitos de datas):

- **Hero e Sobre:** o campo `about` (ou `about_en` em EN) do LinkedIn (mais completo, inclui desenvolvimento web/mobile freelance) é o lede do hero e o texto do painel "Resumo"/"Summary" no Sobre, com selo/link "também no LinkedIn"/"also on LinkedIn".
- **Trajetória:** a timeline mostra as duas experiências da Arteris vindas do CV + "Monitor — Amaze Travel · Freelance" (Florianópolis, SC) vinda do LinkedIn, marcada com selo "também no LinkedIn"/"also on LinkedIn". Formação do CV (Unicamp, Etec, La Verne) é mantida e ganha dois complementos do LinkedIn (ELS Language Centers e Curso Top Guide/Monitoria).
- **Projetos e liderança do CV:** CAART e PIBIC/CNPq ganham notas complementares do LinkedIn com o nome completo da entidade, período do LinkedIn e descrição — sem duplicar cards e mantendo o período/título do CV. Em EN, a nota usa `description_en` e os rótulos em inglês.
- **Certificações:** painel com as 10 certificações (nome, emissor, data formatada conforme o idioma, skills e detalhe quando houver; em EN usa `name_en`/`detail_en` e datas como `Oct 2026`).
- **Idiomas:** os idiomas do CV permanecem e uma lista "Também no LinkedIn"/"Also on LinkedIn" adiciona a visão do LinkedIn.
- **Seção "No LinkedIn" (`#linkedin`) na home:** cards com os 4 posts originais (título, texto resumido + `<details>` para expandir o texto completo, tags, data relativa, link para o perfil/atividade) e painel lateral com headline, localização, seguidores, top skills e `repost_themes`/`repost_themes_en` como chips de temas acompanhados.

### Combinação curado + automático

No grid da home, a ordem é sempre:

1. os repositórios de `featured` (em `data/curated.json`), na ordem definida ali, com título/descrição/tags de `project_overrides` (PT-BR) ou `en.project_overrides` (EN) e deploy de `deploy_links`/`project_overrides`/homepage do GitHub;
2. os repositórios públicos mais recentes (ordenados por `pushed_at`), até `recent_limit` itens, que não estejam repetidos nem ocultos.

Assim, **qualquer novo repositório público aparece automaticamente** na lista completa de `projetos.html`/`en/projetos.html` e, por ser recente, entra também no grid da home. Repositórios antigos de estudo continuam disponíveis na lista completa, mas não ocupam destaque. Os cards "Projetos e liderança" vêm diretamente de `data/cv.json` (PT) ou `data/cv_en.json` (EN).

## Como atualizar o CV (PT-BR e EN)

1. Substitua o PDF correspondente mantendo o mesmo nome:
   - PT-BR: `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf` (`cv_pdf` em `data/curated.json`);
   - EN: `assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf` (`cv_pdf_en` em `data/curated.json`).
   Mantenha os títulos de seção reconhecidos pelo parser:
   - **PT-BR:** `Resumo profissional`, `Experiência profissional`, `Projetos e liderança`, `Formação acadêmica`, `Competências técnicas`, `Cursos e idiomas`;
   - **EN:** `Professional Summary`, `Professional Experience`, `Projects and Leadership`, `Education`, `Technical Skills`, `Training and Languages`.
2. Rode `python scripts/sync_cv.py` localmente (ou apenas faça commit/push em `main`) para regenerar `data/cv.json` **e** `data/cv_en.json`.
3. Faça commit e push na branch `main` (se rodou localmente, inclua os PDFs e os JSONs gerados).
4. O workflow `.github/workflows/sync.yml` roda em qualquer push em `main` (sem filtro de paths), regenera os dois JSONs de CV, `data/projects.json` e as quatro páginas, roda os testes, commita como `github-actions[bot]` se houver diferença e publica no GitHub Pages no mesmo run.

Se um PDF estiver em um formato inesperado, `sync_cv.py` falha com mensagem clara indicando o idioma e **não sobrescreve** o JSON daquele idioma; o site continua no ar com os últimos dados válidos. Se apenas o CV EN falhar, o PT continua sendo atualizado normalmente.

## Como atualizar o LinkedIn (`data/linkedin.json`)

O `data/linkedin.json` é atualizado localmente: o dono captura os dados do próprio perfil no navegador com sessão logada (não há login automatizado, senha, cookie ou token no repositório). O arquivo versionado contém o resultado estruturado dessa captura, com `source`, `profile_url`, `captured_at`, `headline`, `about`, `followers`, `experience`, `education`, `certifications`, `languages`, `top_skills`, `posts` e `repost_themes`.

**Traduções EN:** os campos em português são a base PT-BR; ao lado deles ficam os campos `*_en` usados somente nas páginas EN:

- raiz: `about_en`, `headline_en`, `location_en`, `name_en`, `repost_themes_en` e `top_skills_en` (opcionais);
- cada item de `experience`: `role_en`, `org_en`, `period_en`, `location_en`, `description_en`;
- cada item de `education`: `institution_en`, `degree_en`, `period_en`, `description_en`;
- cada item de `certifications`: `name_en`, `issuer_en`, `date_en`, `skills_en`, `detail_en`;
- cada item de `languages`: `language_en`, `level_en`;
- cada item de `posts`: `title_en`, `date_label_en`, `tags_en`, `text_en`.

Se um campo `*_en` não existir, o build usa o valor base como fallback. Para atualizar: substitua `data/linkedin.json` por uma nova captura mantendo o mesmo esquema (e atualize/adicione as traduções `*_en`), rode `python scripts/build_site.py` localmente (ou apenas faça commit/push em `main`) e o workflow regenera as páginas e republica no GitHub Pages. O build **exige** o arquivo e falha com mensagem clara se ele estiver ausente ou inválido, preservando o HTML existente. Datas em inglês do LinkedIn (ex.: `Oct 2026`) são convertidas para pt-BR no build PT (`out/2026`; períodos como `jul/2023 – out/2026`) e mantidas em inglês no build EN (`Oct 2026`; `Jul 2023 – Oct 2026`).

## Como editar `data/curated.json`

O arquivo é JSON puro, editável à mão:

- `site_url`: URL pública do site (atualmente `https://andreymouragouvea.github.io/cv`). É usado em `canonical`, `og:url` e na URL absoluta de `og:image`/JSON-LD; os links internos e assets continuam relativos para funcionar no subpath `/cv/`.
- `cv_pdf`: caminho do PDF do CV PT-BR dentro do repositório (padrão `assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf`).
- `cv_pdf_en`: caminho do PDF do CV EN dentro do repositório (padrão `assets/cv/Andrey_Moura_Gouvea_CV_EN.pdf`).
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
  - **Fallback:** se `hero_metrics` for omitido ou estiver vazio, o build deriva as métricas dos bullets do CV que tenham duas grandezas de tempo (ex.: "5 horas ... 3 minutos" vira `5h → 3min`; "um mês ... 3 horas" vira `1 mês → 3h`; "10 horas diárias ... 1 hora" vira `10h/dia → 1h`; em EN, `1 month → 3h` e `10h/day → 1h`). O texto das experiências e bullets sempre vem do CV; só o resumo das métricas usa a curadoria quando presente.
  - As métricas dinâmicas do GitHub (total de repositórios públicos e estrelas, quando houver) são sempre acrescentadas ao final pelo build a partir de `data/projects.json`, com rótulos no idioma da página.
- `stack`: lista de chips da faixa de stacks/ferramentas. Se omitida, o build usa o grupo "Tecnologias"/"Tools" do CV.
- `en`: bloco de traduções EN (opcional; fallback para o PT se ausente):
  - `en.project_overrides`: mesmo mapa por repositório, com `title`, `description`, `tags`, `category` (e `deploy`, se necessário) em inglês;
  - `en.hero_metrics`: lista de métricas em inglês (valores, rótulos e detalhes);
  - `en.stack`: lista opcional de stacks em inglês.

## Rodar localmente

Requer Python 3.10+ (o CI usa 3.12).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1) (opcional) atualizar os dados
python scripts/sync_cv.py              # gera data/cv.json e data/cv_en.json
python scripts/sync_projects.py        # define GITHUB_TOKEN se quiser evitar rate limit anônimo
# 2) gerar o site (PT e EN)
python scripts/build_site.py
# 3) servir localmente na raiz
python -m http.server 8000
# abra http://localhost:8000/ e http://localhost:8000/projetos.html
```

Para simular exatamente o GitHub Pages (subpath `/cv/`), sirva a pasta pai do repositório e acesse `/cv/`:

```bash
cd ..
python -m http.server 8000
# abra:
# http://localhost:8000/cv/
# http://localhost:8000/cv/projetos.html
# http://localhost:8000/cv/en/
# http://localhost:8000/cv/en/projetos.html
# PDFs: /cv/assets/cv/Andrey_Moura_Gouvea_CV_PT-BR.pdf e ..._CV_EN.pdf
```

Todos os links internos e assets (CSS, JS, imagens, favicon, PDFs, links entre páginas e entre idiomas) são relativos, sem começar com `/`, então funcionam tanto na raiz quanto em `/cv/` e `/cv/en/`.

Para rodar offline os testes de projetos ou simular dados: `python scripts/sync_projects.py --repos-json caminho.json --output tmp/projects.json`. Para testar o parser do CV com outro texto: `python scripts/sync_cv.py --text-file tmp/cv.txt --output tmp/cv.json` (ou `--pdf caminho.pdf --output tmp/cv.json`; o idioma é detectado automaticamente).

## Testes

```bash
python -m unittest discover -s scripts -p 'test_*.py' -v
```

Os testes cobrem:

- extração/parse do PDF PT-BR atual e do PDF EN atual (identidade, contato, resumo, experiências e bullets, projetos e liderança, formação — incluindo períodos quebrados em duas linhas no EN —, competências, cursos e idiomas), texto alternativo via argumento/arquivo, métricas de fallback, sincronização dos dois CVs, erro claro e preservação do JSON quando o PDF EN falha, e CLI de arquivo único com detecção automática de idioma;
- filtragem/ordenação/agregação de projetos com fixtures (sem rede), paginação simulada, normalização de homepage/tags, preservação do `projects.json` em falha/rate limit e CLI offline;
- build do site PT e EN (seletor de idioma com `aria-current`, hreflang/canonical/OG/JSON-LD nos dois idiomas, links e assets relativos para `/cv/` e `/cv/en/`, HTML com tags balanceadas e sem placeholders, menu de CV com os dois PDFs e `download`, página de projetos completa e funcional sem JS, conteúdo do CV EN, curadoria e LinkedIn traduzidos, combinação curadoria + recentes, ocultos, métricas de fallback que acompanham mudanças no CV, falha segura sem sobrescrever HTML em caso de dados inválidos ou ausência de PDF/JSON EN);
- integração do LinkedIn em PT e EN: seção `#linkedin` com os 4 posts originais e textos completos, temas e top skills, perfil linkado, certificações, idiomas complementares, Monitor na Amaze Travel na timeline sem duplicar Arteris, notas de CAART/PIBIC, formação extra, validação e falha segura quando `data/linkedin.json` falta ou é inválido.

## Automação e deploy (GitHub Pages)

`.github/workflows/sync.yml` roda em:

- `push` em `main` **sem filtro de paths** (qualquer mudança em conteúdo, templates, CSS/JS, dados, PDFs em `assets/cv/`, README, scripts etc. rebuilda e publica);
- `schedule` diário (`17 9 * * *` UTC);
- `workflow_dispatch` manual.

Permissões: `contents: write`, `pages: write` e `id-token: write`. `concurrency` usa o grupo `github-pages` com `cancel-in-progress: false` para serializar execuções e nunca cancelar um deploy em andamento.

- **Job `sync`:** checkout → Python 3.12 → `pip install -r requirements.txt` → `sync_cv.py` (gera `data/cv.json` e `data/cv_en.json`) → `sync_projects.py` (com `GITHUB_TOKEN`) → `build_site.py` (gera as 4 páginas, incluindo `en/index.html` e `en/projetos.html`) → testes → verificação de que os dois PDFs e as páginas EN existem → se houver diff, commit com `github-actions[bot]` (`chore: sincroniza CV e projetos do GitHub`) usando `git add -A` (inclui `assets/cv/**` e `en/**`) e `git push`.
- **Job `deploy` (`needs: sync`):** faz checkout de `main` (já incluindo eventual commit do bot), executa `actions/configure-pages`, remove `.venv`/`.git`, garante `.nojekyll`, confere os PDFs e páginas EN no artefato, envia `actions/upload-pages-artifact` com `path: .` (portanto `assets/cv/**`, `en/**`, `data/` etc. entram no artefato) e publica com `actions/deploy-pages` no environment `github-pages` (URL capturada de `steps.deployment.outputs.page_url`).

Como o deploy acontece no mesmo run, commits automáticos feitos com `GITHUB_TOKEN` (que não disparam novos workflows) também são publicados. Não são usados marcadores `[skip ci]`. O `.nojekyll` na raiz evita o processamento Jekyll e garante que arquivos como `data/`, `assets/` e `en/` sejam servidos estaticamente.

O site fica em **https://andreymouragouvea.github.io/cv/** (PT-BR) e **https://andreymouragouvea.github.io/cv/en/** (EN). O repositório precisa estar público e o Pages habilitado com `build_type=workflow` (configuração feita pelo dono/coordenador; o workflow apenas publica o artefato).

## Identidade visual e acessibilidade

- Tema escuro editorial "painel/notebook de dados", com paleta das stacks prediletas: Python (`#3776AB` / `#FFD43B`), Power BI (`#F2C811`) e Excel (`#217346`), com variações de alto contraste para texto (WCAG AA).
- Tipografia Google Fonts: **Space Grotesk** (títulos e texto) e **IBM Plex Mono** (rótulos, números e tags), com fallback de sistema; no máximo duas famílias.
- Motivos originais de dados/transporte: grid de planilha, gráfico de barras no retrato, linha de rota pontilhada, marquee de chips de stack, cantos técnicos, cards de publicações com detalhes expansíveis nativos (`<details>`) e monograma AMG próprio no favicon.
- HTML semântico, `lang="pt-BR"` ou `lang="en"`, skip link traduzido, foco visível, menu mobile com `aria-expanded`/Escape (rótulos localizados), seletor de idioma com `aria-current`, menu de CV acessível por teclado (`<details>/<summary>` + Escape/clique fora), `prefers-reduced-motion` respeitado (desliga reveal, marquee e transições), SEO com title/description/Open Graph/Twitter usando `assets/img/andrey-linkedin.jpg`, favicon SVG e `theme-color`.
- Layout responsivo de 320px a telas largas (sem overflow horizontal); `projetos.html`/`en/projetos.html` mostram a lista completa sem JavaScript e ativam busca por texto + filtros de linguagem/tag (com status traduzido) quando o JS está disponível.

## Limitações e observações

- O parser do CV depende dos títulos de seção e do formato de bullets/contatos dos CVs oficiais (PT-BR e EN); alterações estruturais nos PDFs podem exigir ajuste em `scripts/sync_cv.py` (e o script falhará com mensagem clara antes de sobrescrever os dados).
- O `data/linkedin.json` é uma captura manual/local do perfil (sem raspagem automática nem credenciais no repo); precisa ser substituído manualmente quando o perfil ou os posts mudarem, atualizando também os campos `*_en` correspondentes.
- A API anônima do GitHub tem limite de 60 requisições/hora; no CI é usado o `GITHUB_TOKEN` do workflow. Sem rede, o último `data/projects.json` válido é mantido.
- `data/cv.json`, `data/cv_en.json`, `data/projects.json`, `index.html`, `projetos.html`, `en/index.html` e `en/projetos.html` são versionados para que o deploy funcione mesmo se o workflow não rodar; não edite esses arquivos à mão (apenas `data/curated.json` e `data/linkedin.json` são fontes editáveis, além dos PDFs em `assets/cv/`).
