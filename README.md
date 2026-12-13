# Entre Bytes

Blog pessoal estático, gerado a partir de arquivos Markdown por `build.py`.

## Licenças

Consulte [LICENSE](LICENSE) para conhecer as licenças aplicáveis ao projeto e o escopo de cada uma. Em resumo, o código-fonte é distribuído sob GPL-3.0-only e os textos do blog sob CC BY 4.0. As ilustrações com a fursona (a maioria das capas, ou seja, as imagens em `assets/`) e a foto de perfil ficam fora da CC BY, assim como materiais de terceiros, conforme o documento.

## Estrutura de conteúdo

As publicações ficam em `content/posts/`. Cada arquivo Markdown representa um post e seu nome, sem a extensão `.md`, é usado como identificador (slug) para gerar a página em `posts/`.

A página sobre o blog é escrita em `content/sobre.md`. O gerador lê dela o campo `title`; o restante do arquivo é convertido para HTML.

Para gerar o site localmente:

```bash
python build.py
```

O gerador usa apenas a biblioteca padrão do Python. Todo o site é escrito em `_site/` (ignorada pelo Git) e **somente essa pasta é publicada**. O build copia para lá apenas os itens listados em `PUBLIC_COPY` no `build.py` (`css/`, `js/`, `assets/`, `favicon.svg`). Dentro de `assets/`, arquivos Markdown (como instruções `agent.md`) são excluídos da cópia; apenas os recursos estáticos são publicados. `content/`, `templates/`, `build.py` e o restante do repositório nunca chegam ao servidor.

Para testar localmente:

```bash
python build.py
python -m http.server -d _site 8000   # http://localhost:8000
```

## Interface do site

A interface usa só HTML, CSS e JavaScript próprios, sem CDN, sem fontes externas e sem dependências. Tudo precisa continuar legível sem CSS e sem JavaScript (lynx, w3m): o HTML segue a ordem header → conteúdo → sidebar → rodapé, e os recursos de JS são apenas melhorias progressivas.

- **Paleta da marca** (`:root` em `css/style.css`): `#0B0B0B` (fundo), `#1A1A1A` (cards), `#E8E8EB` (texto), `#FFD600` (amarelo, acento principal) e `#00A8FF` (azul, links). `--line` é a divisória neutra e `--blue-dim`, o azul apagado. O site é só escuro, sem tema claro.
- **Header e rodapé** ficam em `templates/page.html`. O menu é `início · artigos · artes · sobre · arquivo · mais`; o "mais" é um `<details>` sem JS. `js/nav.js` só marca o item atual com `aria-current="page"`. O ícone de lupa leva a `index.html#busca`, e `js/search.js` foca o campo ao chegar nessa âncora.
- **Home** (`index_body` no `build.py`): hero com `assets/Bytes-Hero.png` (variante WebP em `assets/web/Bytes-Hero-1132.webp`), "Últimos artigos" com os 3 posts mais recentes, e a seção "Todos os posts" com as abas CSS-only (posts, categorias, tags, anos, artes) e a busca.
- **Sidebar**: Bem-vindo, Categorias (ícone por slug em `CATEGORY_ICONS`; categoria nova usa o ícone de pasta), Anos (links para `arquivo.html#ano-AAAA`), Tags, Autores e Classificação indicativa. Os modos "lateral" e "mosaico" escolhidos em `configuracoes.html` continuam funcionando; o mosaico usa o `#sidebar-track` e o botão `.sidebar-more` emitidos pelo `build.py`.
- **Efeito CRT**: `js/effects.js` continua ativo e puramente decorativo (varredura azul e scanlines, estáticas com `prefers-reduced-motion`).
- **Arquivo**: `arquivo.html` lista todos os posts por ano e mês.

## Front matter

O front matter é um bloco opcional no início de cada arquivo Markdown, delimitado por duas linhas com três hífens (`---`). Ele contém metadados usados pelo gerador para montar títulos, datas, listagens, categorias, tags e restrição etária.

### Campos disponíveis

| Campo | Obrigatório | Descrição |
| --- | --- | --- |
| `title` | Não | Título da publicação. Se omitido, o nome do arquivo (sem `.md`) é usado. |
| `date` | Não | Data original da publicação no formato `AAAA-MM-DD`. É exibida no post e nas listagens, ordena as publicações e alimenta o arquivo por ano/mês e o RSS. |
| `updated` | Não | Data da última revisão no formato `AAAA-MM-DD`. Quando preenchida, é exibida no cabeçalho do post como “Atualizado em”; não altera a ordenação nem a data original do RSS. |
| `description` | Não | Resumo curto exibido na listagem inicial e usado nas descrições de metadados/compartilhamento. Se omitido, fica vazio. |
| `tags` | Não | Lista de tags separadas por vírgulas. Cada tag gera links e uma página própria em `tags/`. |
| `categories` | Não | Lista de categorias separadas por vírgulas. São independentes das tags: têm página própria em `categorias/`, aba e card próprios no índice e pílula azul em caixa-alta (tags são amarelas). |
| `classification` | Não | Classificação de conteúdo. `18+` e `adult` restringem o carregamento do corpo até a confirmação e exibem o selo `+18`; `+14`, `14+` e `teen` exibem somente o selo `+14`, sem bloqueio. |
| `breaks` | Não | `true`, `1`, `yes` ou `sim` preservam cada quebra de linha do parágrafo como `<br>` (útil para versos e diário). Posts com a categoria ou a tag `Poesia` já têm esse comportamento automaticamente. Sem isso, linhas consecutivas são unidas num parágrafo, como no Markdown comum. Em qualquer post, uma linha terminada em dois espaços ou em `\` também gera `<br>`. |
| `authorship` | Não | Origem da produção editorial. Aceita `human`, `ai-assisted` ou `ai-generated`; exibe um selo no post e nas listagens. |
| `development` | Não | Quando definido como `true`, exibe o selo “Em desenvolvimento” no cabeçalho do post e nas listagens. Outros valores não ativam o selo. |

Todos os campos são opcionais para o parser. Na prática, recomenda-se informar pelo menos `title`, `date` e `description` para que a publicação apareça corretamente identificada e contextualizada.

### Exemplo completo

```yaml
---
title: Uma publicação de exemplo
date: 2026-10-31
updated: 2026-11-03
description: Um resumo curto que aparece na página inicial.
tags: Linux, Segurança, Desenvolvimento
categories: Tecnologia, Sistemas
classification: public
authorship: human
---

O conteúdo da publicação começa aqui.
```

Para uma publicação destinada a adultos:

```yaml
---
title: Uma publicação adulta
date: 2026-10-31
updated: 2026-11-03
description: Resumo da publicação.
tags: Pessoal, Reflexões
classification: 18+
---

Conteúdo da publicação.
```

### Regras e limitações do parser

O bloco é inspirado na sintaxe YAML, mas **não é um parser YAML completo**. O `build.py` lê cada linha no formato simples `chave: valor`:

- Use uma propriedade por linha.
- O texto antes do primeiro `:` é o nome do campo; o restante é o valor.
- Não use listas YAML, objetos aninhados, continuações de linha ou estruturas complexas.
- Para `tags` e `categories`, escreva os nomes na mesma linha, separados por vírgulas. Não use a sintaxe de lista com hífens. Categorias e tags não se misturam: o mesmo nome em `categories` e em `tags` gera duas páginas distintas (`categorias/` e `tags/`).
- `authorship` aceita `human`, `ai-assisted` ou `ai-generated`. Campo ausente ou valor desconhecido não exibe selo.
- `authors` aceita um ou mais nomes separados por vírgulas, exibidos na identificação de autoria da publicação e reunidos na lista de autores da sidebar. Cada nome leva a uma página com as publicações associadas a ele. A lista considera todos os nomes declarados, inclusive coautores e autores de obras traduzidas ou republicadas. Exemplo: `authors: Nome Sobrenome, Outro Nome`.
- Valores de texto são mantidos como texto. Em `classification` e `authorship`, espaços externos e aspas simples ou duplas são removidos e o valor é convertido para minúsculas.
- Se não houver front matter delimitado corretamente no início do arquivo, o arquivo inteiro será tratado como corpo Markdown e os metadados ficarão vazios.

Os campos `date` e `updated`, quando informados, devem usar o formato `AAAA-MM-DD`. `date` representa a publicação original; `updated` registra a última revisão e só aparece no cabeçalho quando preenchido. A revisão não altera a ordem cronológica das publicações nem a data original do RSS. Datas válidas em `date` são organizadas cronologicamente. Uma publicação sem data aparece no grupo **sem data**; uma data que não possa ser interpretada pode aparecer como texto literal e ser agrupada em **sem mês**.

### Autoria e uso de IA

O campo opcional `authorship` informa como o conteúdo editorial foi produzido:

- `human`: texto produzido por uma pessoa, sem participação de IA na elaboração do conteúdo.
- `ai-assisted`: texto produzido por uma pessoa com auxílio de IA em pesquisa, revisão, estruturação ou redação parcial.
- `ai-generated`: texto gerado integralmente por IA, sem autoria humana substantiva do conteúdo.

O valor aparece como selo no cabeçalho do post e nas listagens. Correção ortográfica automatizada, por si só, não exige classificar um texto como integralmente gerado por IA. Posts antigos sem o campo continuam sem selo.

### Classificação e posts 18+

O campo `classification` é opcional. Os valores abaixo, sem distinção entre maiúsculas e minúsculas, marcam a publicação como restrita:

- `18+`
- `adult`

Os valores `+14`, `14+` e `teen` são classificações exclusivamente visuais e equivalentes: exibem o selo `+14` no cabeçalho do post e nas listagens, sem bloqueio de leitura.

Qualquer outro valor, inclusive `public` ou a ausência do campo, não restringe nada nem exibe selo.

Para posts restritos (`18+`/`adult`), o build:

1. Gera a página do post sem o corpo. Ela contém título, data, tags, selo `+18` e o Age Gate.
2. Renderiza o corpo em um fragmento HTML separado em `_site/restricted/<slug>.html`. Esse arquivo não é incluído na página inicial, no feed, na busca nem nos metadados.
3. O navegador só solicita o fragmento depois que o leitor confirma ter 18 anos ou mais. Se a pessoa recusar, nenhuma requisição é feita. Se a confirmação já estiver salva em `localStorage`, o fragmento é carregado automaticamente ao abrir o post.
4. Mantém o `description` público para contextualizar a publicação. Posts adultos continuam sem botão de compartilhamento; a capa (`![Capa do Post](...)`) segue pública na listagem e na galeria Artes, e os comentários Giscus só carregam depois da confirmação de maioridade.
5. As imagens referenciadas pelo fragmento usam os caminhos normais de `assets/`; como o site é estático, esses arquivos também podem ser acessados diretamente.

**Limite importante:** o Age Gate controla quando o navegador carrega o conteúdo, não quem pode baixá-lo. O fragmento em `/restricted/` é um recurso público e qualquer pessoa que descubra sua URL pode acessá-lo sem confirmar idade. Isso é lazy loading e uma barreira de interface, não autenticação nem proteção de conteúdo. O Markdown original continua fora da pasta publicada; somente o HTML renderizado do fragmento é publicado.

## Revisão de publicações

O blog permite registrar a revisão de uma publicação sem substituir sua data original. Para isso, use o campo opcional `updated` no front matter do arquivo Markdown em `content/posts/`.

### Como registrar uma revisão

1. Abra o arquivo Markdown da publicação que foi revisada.
2. Adicione ou atualize o campo `updated` com a data da revisão, no formato `AAAA-MM-DD`.
3. Salve o arquivo e execute `python build.py` para regenerar o site.

Exemplo:

```yaml
---
title: Minha publicação
date: 2026-10-31
updated: 2026-11-03
description: Resumo da publicação.
tags: Linux, Desenvolvimento
---
```

Quando `updated` estiver preenchido, a página da publicação exibirá **“Atualizado em: 03 nov 2026”** ao lado da data original de publicação. Se o campo estiver vazio ou ausente, a indicação de atualização não será exibida.

A revisão é apenas um registro da última atualização editorial: ela não altera a data de publicação, a ordem dos posts, o agrupamento no arquivo cronológico nem a data `pubDate` do RSS. O gerador não mantém um histórico de versões ou de revisões anteriores; o campo armazena somente a data mais recente informada pelo autor.

---

## Sumário automático (TOC)

Cada publicação pode receber um sumário automático com links para suas seções. O gerador monta esse sumário a partir dos títulos Markdown de nível 2 e 3 (`##` e `###`).

### Como funciona

1. O `build.py` converte o corpo Markdown para HTML e, em seguida, identifica os elementos `<h2>` e `<h3>`.
2. Cada título recebe um identificador (`id`) derivado do texto: letras são convertidas para minúsculas, acentos são removidos e sequências de caracteres não alfanuméricos viram hífens.
3. Se dois títulos gerarem o mesmo identificador, o gerador acrescenta um sufixo numérico (`-2`, `-3` etc.) para manter os links únicos.
4. Quando a publicação tem pelo menos **dois títulos** entre `##` e `###`, o sumário é criado automaticamente. Títulos `#` e `####` ou níveis mais profundos não entram nele. Um `# Título` no corpo é renderizado como `<h2 class="body-title">` (a página já tem o `<h1>` do título do post) e fica fora do sumário; `####` ainda não é reconhecido.

Por padrão, o sumário aparece logo depois do cabeçalho da publicação, antes do corpo do texto.

### Escolher a posição do sumário

Para posicionar o sumário em outro ponto, insira `[[TOC]]` em uma linha isolada no corpo Markdown:

```markdown
## Introdução

Texto introdutório.

[[TOC]]

## Instalação

Conteúdo da seção.
```

O marcador é substituído pelo sumário no local indicado. Apenas a primeira ocorrência é usada. Se a publicação não tiver títulos suficientes para gerar o sumário, o marcador é removido e nenhum sumário é exibido.

### Hierarquia visual

- Seções `##` aparecem no nível principal.
- Subseções `###` aparecem recuadas em relação às seções principais.

O sumário é HTML estático gerado durante a execução de `build.py`. Não depende de JavaScript, bibliotecas externas ou requisições em tempo de leitura. Sua apresentação e o controle de abrir/fechar são definidos pelo CSS do site.

## Sintaxe Markdown reconhecida pelo parser

O conversor em `build.py` implementa um subconjunto pequeno de Markdown, sem bibliotecas externas. Ele não é um parser CommonMark nem um parser Markdown completo. Use as construções abaixo, que correspondem ao comportamento efetivamente implementado.

### Blocos

| Sintaxe | Resultado |
| --- | --- |
| `# Título` | Título de seção renderizado como `h2`, mas excluído do sumário automático. O `h1` já é usado pelo título da publicação. |
| `## Título` | Seção `h2`, incluída no sumário quando há pelo menos dois títulos reconhecidos. |
| `### Título` | Subseção `h3`, incluída no sumário quando há pelo menos dois títulos reconhecidos. |
| `- Item` | Lista não ordenada. |
| `> Texto` | Citação em bloco. Linhas consecutivas iniciadas por `> ` são reunidas em um parágrafo. |
| Linha iniciada pelo delimitador de três crases | Bloco de código até a próxima linha que também começa com esse delimitador. |
| Tabela com cabeçalho, separador e linhas | Tabela HTML com rolagem horizontal quando necessário. |
| Parágrafos separados por linha em branco | Parágrafos HTML. Linhas consecutivas dentro do mesmo parágrafo são unidas por espaços, salvo regras de quebra descritas abaixo. |

Títulos `####` ou mais profundos, listas ordenadas (`1.`), listas aninhadas, listas de definição, linhas horizontais (`---`) e HTML escrito diretamente no Markdown não têm suporte específico. Não conte com o comportamento de outros parsers Markdown para essas construções.

### Listas de tarefas interativas

Use a sintaxe de task list:

```markdown
- [ ] Tarefa ainda pendente
- [x] Tarefa concluída
- [ ] Outra tarefa
```

O marcador precisa estar no início do item, com hífen, espaço e `[ ]` ou `[x]`. O gerador cria caixas de seleção HTML reais. O JavaScript do site salva o estado no `localStorage` do navegador, usando o caminho da publicação como chave:

- Marcar ou desmarcar uma tarefa atualiza o estado imediatamente.
- O progresso permanece no mesmo navegador e perfil, inclusive após fechar a página.
- O estado não é enviado ao servidor nem sincronizado entre dispositivos.
- Limpar os dados do site/navegador remove o progresso salvo.
- Sem JavaScript ou com armazenamento local bloqueado, as caixas continuam interativas durante a visita, mas não há persistência.
- Os identificadores são sequenciais na ordem em que as tarefas aparecem. Evite reordenar ou inserir tarefas no meio de uma lista já utilizada, pois isso pode associar estados antigos a itens diferentes.

A sintaxe de tarefas é reconhecida em listas com hífen no nível superior. Não há suporte a tarefas aninhadas.

### Tabelas

Tabelas usam barras verticais (`|`) e uma linha separadora com pelo menos dois hífens por coluna:

```markdown
| Recurso | Estado | Prioridade |
| --- | :---: | ---: |
| Firewall | Ativo | 1 |
| Backup | Pendente | 2 |
```

Os dois-pontos na linha separadora controlam o alinhamento: `:---` à esquerda, `:---:` centralizado e `---:` à direita. Sem dois-pontos, o alinhamento padrão é à esquerda. O parser espera uma tabela simples em uma linha por célula; não oferece suporte a células multilinha ou a barras verticais escapadas dentro do conteúdo.

### Formatação em linha

O parser reconhece:

- `**texto**` para **negrito**;
- `*texto*` para *itálico*;
- Código em linha: coloque o trecho entre uma crase de abertura e outra de fechamento.
- `[texto](URL)` para links;
- `![texto alternativo](caminho)` para imagens.

Links relativos que apontam para o nome de um arquivo de post com extensão `.md` são convertidos para a página HTML correspondente quando o arquivo de destino existe em `content/posts/`. O nome do arquivo é usado para localizar o post; parâmetros de consulta e fragmentos do link são preservados. Links externos e caminhos que não correspondem a um post permanecem como foram escritos.

O parser não implementa tachado, notas de rodapé, links por referência, autolinks automáticos, HTML inline, escapes completos de Markdown ou a sintaxe de ênfase aninhada do CommonMark. A formatação é baseada em expressões regulares, portanto prefira construções simples e não misture marcação dentro de código em linha.

### Quebras de linha

Por padrão, uma quebra simples no arquivo Markdown não cria uma nova linha visual: as linhas são unidas dentro do mesmo parágrafo. Há três formas de forçar uma quebra (`<br>`):

1. Definir `breaks: true` no front matter. O parser também aceita `1`, `yes` e `sim` como valores equivalentes.
2. Usar a categoria (ou a tag) `Poesia`, que ativa o mesmo comportamento automaticamente.
3. Terminar uma linha com dois espaços ou uma barra invertida.

A quebra explícita vale dentro do parágrafo; uma linha em branco continua iniciando um novo parágrafo.

### Imagens e licenças

Além da legenda comum descrita na seção “Imagens”, o título da imagem pode identificar algumas licenças reconhecidas pelo gerador. Use um dos valores abaixo no título da imagem:

- `CC BY 4.0` ou `CC-BY-4.0`;
- `CC BY-SA 4.0` ou `CC-BY-SA-4.0`;
- `CC BY-NC 4.0` ou `CC-BY-NC-4.0`;
- `CC0 1.0` ou `CC0-1.0`;
- `GPL-3.0`.

Quando reconhecido, o título é convertido em uma identificação de licença com link para o texto da licença, em vez de ser exibido como legenda comum. Em imagens isoladas, títulos não reconhecidos são exibidos como legendas. Em imagens em linha, títulos não reconhecidos não são exibidos.

Blocos de código cercados por três crases são ignorados na coleta de imagens da galeria e na identificação da capa. A identificação da capa exige que a imagem esteja sozinha na linha e use exatamente o texto alternativo `Capa do Post`.

## Imagens

As capas dos posts ficam em `assets/capas/`; imagens auxiliares e demais recursos dos posts ficam em `assets/`. Os caminhos são sempre relativos à raiz do projeto. Por exemplo:

```text
assets/
├── avatar.jpg
├── screenshot.png
└── capas/
    └── nome-da-capa.png
```

Use a sintaxe de imagem do Markdown no corpo do post:

```markdown
![Descrição alternativa](assets/screenshot.png)
```

O texto alternativo (`alt`) descreve a imagem para leitores de tela e aparece quando ela não pode ser carregada. Sempre que possível, escreva uma descrição útil em vez de deixar o campo vazio.

### Legenda

É possível adicionar uma legenda usando o título opcional da imagem:

```markdown
![Captura da aplicação](assets/screenshot.png "Tela inicial da aplicação")
```

Quando a imagem ocupa uma linha sozinha, o gerador a transforma em um bloco `figure` e exibe o título como legenda (`figcaption`). Se a imagem estiver dentro de um parágrafo, ela é renderizada como imagem em linha; nesse caso, o título não é exibido no corpo do post.

### Caminhos das imagens

Os caminhos relativos são interpretados a partir da raiz do blog, e o gerador ajusta automaticamente o prefixo conforme a página gerada:

- Na página inicial e em páginas na raiz, `assets/imagem.png` permanece `assets/imagem.png`.
- Dentro de uma publicação em `posts/`, o mesmo caminho vira `../assets/imagem.png`.

Assim, use sempre o mesmo caminho relativo à raiz do projeto, sem adicionar `../` apenas porque a imagem está sendo usada em um post.

O resolvedor mantém caminhos absolutos e URLs externas sem alterações, incluindo:

- URLs com protocolo, como `https://exemplo.com/imagem.png`;
- URLs iniciadas por `//`;
- caminhos iniciados por `/`, relativos à raiz do domínio.

Prefira armazenar capas em `assets/capas/` e imagens auxiliares em `assets/`. Imagens externas dependem da disponibilidade do servidor de terceiros.

### Como as imagens são processadas

O mecanismo de imagens tem três etapas:

1. **Renderização:** o Markdown reconhece imagens no formato `![texto alternativo](caminho "legenda")`. Imagens em uma linha isolada viram `figure`; imagens dentro de texto viram elementos `img`.
2. **Carregamento:** as imagens geradas recebem `loading="lazy"`, permitindo que o navegador adie o carregamento até que elas estejam próximas da área visível.
3. **Galeria Artes:** o gerador coleta as imagens referenciadas no corpo dos posts e cria `artes.html`, reunindo cada imagem com sua legenda (ou texto alternativo, quando não há legenda) e um link para a publicação de origem.

### Otimização de imagens (WebP responsivo)

As imagens originais de `assets/` e `assets/capas/` podem ser pesadas (capas de ~2 MB). Para o navegador baixar bem menos, rode uma vez, localmente, depois de adicionar ou trocar imagens:

```bash
pip install pillow        # ou: sudo pacman -S python-pillow
python tools/optimize_images.py
```

O script cria `assets/web/<nome>-320.webp`, `-640.webp` e `-1200.webp` para imagens nas duas pastas (sem ampliar; só larguras menores que a original). Faça commit dessa pasta. Quando as variantes existem, o `build.py` envolve a imagem em `<picture>` com `srcset`/`sizes` e mantém a `<img>` original como fallback; sem elas nada muda. O `og:image` continua apontando para o original. O Pillow é só da ferramenta: o build segue sem dependências, e o CI não precisa dele. O `build.py` também grava `width` e `height` em toda imagem local PNG/JPEG/GIF, lendo o cabeçalho do arquivo, para evitar salto de layout.

Trechos de código cercados por crases triplas são ignorados pela coleta da galeria. Uma referência de imagem escrita dentro de um bloco de código, portanto, aparece como código e não é adicionada à página Artes.

A galeria não é um repositório separado: ela é montada automaticamente a partir das referências encontradas nos arquivos Markdown durante cada execução de `build.py`.

Em publicações `18+`/`adult` só a capa (`![Capa do Post](...)`) entra na galeria Artes; as demais imagens do corpo ficam de fora. Atenção: elas continuam acessíveis por URL direta em `assets/`, como o README descreve em “Classificação e posts 18+”.

## Outros recursos gerados

Além das páginas individuais e da página inicial, o gerador cria:

- `sobre.html`: página sobre o autor;
- `artes.html`: galeria das imagens usadas nas publicações;
- `wallpapers.html`: galeria de wallpapers armazenados em `assets/wallpapers/`, com prévia e download do arquivo original;
- `arquivo.html`: arquivo cronológico de todos os posts, por ano e mês (âncoras `#ano-AAAA`);
- páginas em `tags/`: uma página para cada tag;
- páginas em `categorias/`: uma página para cada categoria;
- `feed.xml`: feed RSS;
- `sitemap.xml`: mapa do site;
- `404.html`: página de erro servida pelo GitHub Pages, em largura total, com o Bytes (`assets/Bytes-404.png`), o mini Bytes (`assets/Bytes-404-mini.png`), variantes em `assets/web/Bytes-404*.webp`, faixa de chão em CSS e "404" com glitch em CSS puro (sem JS); o corpo fica em `not_found_body`, no `build.py`, e os estilos em `.notfound` no `css/style.css`;
- `robots.txt`: libera o site, aponta o sitemap e bloqueia `/restricted/` para buscadores (os fragmentos 18+ continuam públicos; isso só evita que sejam indexados).

A publicação no GitHub Pages é feita pelo workflow em `.github/workflows/build.yml`.
