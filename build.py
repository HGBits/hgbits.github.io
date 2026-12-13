#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 hgbits <https://github.com/HGBits>
"""
build.py — gerador estático do blog de hgbits.
Zero dependências externas (só stdlib). Lê Markdown em content/,
escreve o site final em _site/ usando templates/page.html.

Uso:
    python build.py
"""
import re
import html
import struct
from functools import lru_cache
import posixpath
import shutil
import unicodedata
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from pathlib import Path
from datetime import datetime, timezone
from email.utils import format_datetime

ROOT_DIR = Path(__file__).parent
CONTENT = ROOT_DIR / "content"

# Tudo que o build gera vai para OUT_DIR, e SÓ OUT_DIR é publicado (ver
# .github/workflows/build.yml). Arquivos do repositório que não estiverem em
# PUBLIC_COPY nunca chegam ao servidor (content/, build.py, templates/, etc.).
OUT_DIR = ROOT_DIR / "_site"
PUBLIC_COPY = ["css", "js", "assets", "favicon.svg"]
TEMPLATE = (ROOT_DIR / "templates" / "page.html").read_text(encoding="utf-8")

# Ajuste aqui se o domínio real do blog for diferente.
SITE_URL = "https://hgbits.github.io"
SITE_NAME = "Entre Bytes"
SITE_DESCRIPTION = "Blog pessoal de hgbits — Linux User, Libertário e Gamedev."

MESES = ["", "jan", "fev", "mar", "abr", "mai", "jun",
         "jul", "ago", "set", "out", "nov", "dez"]

IMG_INLINE_RE = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)')
IMG_BLOCK_RE = re.compile(r'^!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)\s*$')
# Capa de post: SOMENTE a imagem com alt exatamente "Capa do Post", sozinha na linha.
# Qualquer outra imagem do corpo não é capa.
COVER_RE = re.compile(r'^!\[Capa do Post\]\(([^)\s]+)(?:\s+"[^"]*")?\)\s*$', re.MULTILINE)
TABLE_SEP_RE = re.compile(r'^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$')

def resolve_src(src, root):
    """Caminhos absolutos (http, //, /, #) ficam intactos; relativos ganham o
    prefixo ROOT (\"\" na raiz, \"../\" dentro de posts/) para resolver certo
    não importa de onde a página é servida."""
    if re.match(r'^([a-zA-Z][a-zA-Z0-9+.\-]*:)?//', src) or src.startswith(("/", "#")):
        return src
    return root + src

def post_url(slug):
    """URL absoluta do post, com percent-encoding (slugs acentuados são válidos
    nos hrefs relativos, mas RSS, sitemap, canonical e Open Graph exigem URL codificada)."""
    return f"{SITE_URL}/posts/{quote(slug)}.html"

@lru_cache(maxsize=None)
def image_size(src):
    """(largura, altura) de uma imagem local PNG/JPEG/GIF lendo só o cabeçalho
    (stdlib, sem Pillow). None se for URL externa, não existir ou formato desconhecido."""
    key = asset_key(src)
    if key is None:
        return None
    path = ROOT_DIR / key
    try:
        with open(path, "rb") as fh:
            head = fh.read(32)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                return struct.unpack(">II", head[16:24])
            if head[:6] in (b"GIF87a", b"GIF89a"):
                return struct.unpack("<HH", head[6:10])
            if head[:2] == b"\xff\xd8":
                fh.seek(2)
                while True:
                    marker = fh.read(4)
                    if len(marker) < 4 or marker[0] != 0xFF:
                        return None
                    if marker[1] in (0xC0, 0xC1, 0xC2):
                        h, w = struct.unpack(">HH", fh.read(5)[1:5])
                        return w, h
                    fh.seek(struct.unpack(">H", marker[2:4])[0] - 2, 1)
    except (OSError, struct.error):
        return None
    return None

# Larguras geradas por tools/optimize_images.py (assets/web/<nome>-<largura>.webp).
WEBP_WIDTHS = (320, 640, 1200)

def webp_source(src, root, sizes):
    """<source> WebP com srcset se existirem variantes em assets/web/ para a imagem
    local `src` (assets/<nome>.ext ou assets/capas/<nome>.ext). Sem variantes devolve \"\" e a <img> segue sozinha."""
    key = asset_key(src)
    if key is None or posixpath.dirname(key) not in ("assets", "assets/capas"):
        return ""
    stem = posixpath.splitext(posixpath.basename(key))[0]
    found = [(w, f"assets/web/{stem}-{w}.webp") for w in WEBP_WIDTHS
             if (ROOT_DIR / f"assets/web/{stem}-{w}.webp").is_file()]
    if not found:
        return ""
    srcset = ", ".join(f"{root}{quote(path)} {w}w" for w, path in found)
    return f'<source type="image/webp" srcset="{srcset}" sizes="{sizes}">'

def picture(img_html, src, root, sizes):
    """Envolve a <img> em <picture> quando há variantes WebP; senão devolve a <img>."""
    source = webp_source(src, root, sizes)
    return f"<picture>{source}{img_html}</picture>" if source else img_html

SIZES_POST = "(min-width: 760px) 720px, 94vw"
SIZES_CARD = "(min-width: 860px) 660px, 94vw"
SIZES_THUMB = "144px"
SIZES_GRID = "250px"

def img_attrs(src):
    """width/height + decoding para evitar salto de layout (CLS) ao carregar a imagem."""
    size = image_size(src)
    dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
    return f'{dims} decoding="async"'

def slugify(text):
    text = unicodedata.normalize("NFD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r'[^a-z0-9]+', '-', text).strip('-')
    return text or "tag"

def extract_images(md):
    """Extrai todas as imagens referenciadas no corpo do post (alt/src/legenda)
    para a galeria de artes. NÃO toca no parser de markdown — usa os mesmos
    regexes já compilados só pra coleta de metadado, sem alterar renderização."""
    md_no_code = re.sub(r'```.*?```', '', md, flags=re.DOTALL)
    out = []
    for m in IMG_INLINE_RE.finditer(md_no_code):
        alt, src, caption = m.group(1), m.group(2), m.group(3)
        # Uma pasta (ex.: "assets/") é um marcador de posição, não uma imagem.
        if not src.strip() or src.rstrip().endswith("/"):
            continue
        out.append({"alt": alt, "src": src, "caption": caption or ""})
    return out

def extract_cover(md):
    """Retorna o src da capa do post (![Capa do Post](...)) ou \"\" se não houver.
    Ignora blocos de código e só considera a primeira ocorrência."""
    md_no_code = re.sub(r'```.*?```', '', md, flags=re.DOTALL)
    m = COVER_RE.search(md_no_code)
    if not m:
        return ""
    src = m.group(1).strip()
    # Permite manter a marcação preparada sem criar uma imagem quebrada.
    return "" if not src or src.endswith("/") else src

def is_adult_post(post):
    return post["classification"] in {"18+", "adult"}


def is_teen_post(post):
    """Aceita as grafias +14 (preferida), 14+ e o alias teen."""
    return post["classification"] in {"+14", "14+", "teen"}

HEADING_RE = re.compile(r'<(h2|h3)>(.*?)</\1>', re.DOTALL)

def add_heading_ids(body_html):
    """Pós-processa o HTML já renderizado: dá id a cada h2/h3 e monta o
    sumário (TOC). NÃO mexe no parser de markdown — só decora a saída
    depois de pronta, igual extract_images faz para a galeria de artes."""
    toc = []
    used_slugs = set()

    def repl(m):
        level, inner = m.group(1), m.group(2)
        plain = html.unescape(re.sub(r'<[^>]+>', '', inner)).strip()
        slug = slugify(plain) or "secao"
        base, n = slug, 2
        while slug in used_slugs:
            slug = f"{base}-{n}"
            n += 1
        used_slugs.add(slug)
        toc.append((level, inner, slug))
        return f'<{level} id="{slug}">{inner}</{level}>'

    return HEADING_RE.sub(repl, body_html), toc

# ---------- front matter ----------
def parse_frontmatter(text):
    """Front matter simples 'chave: valor' entre linhas '---'. Sem libs de YAML."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
    if not m:
        return {}, text
    raw, body = m.group(1), m.group(2)
    meta = {}
    for line in raw.splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            meta[key.strip()] = val.strip()
    return meta, body

# ---------- markdown -> html (subconjunto deliberadamente pequeno e auditável) ----------
# Renderização de imagens e identificação de licenças.
IMAGE_LICENSES = {
    "cc by 4.0": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
    "cc-by-4.0": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
    "cc by-sa 4.0": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "cc-by-sa-4.0": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "cc by-nc 4.0": ("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"),
    "cc-by-nc-4.0": ("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"),    "cc0 1.0": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "cc0-1.0": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "gpl-3.0": ("GPL-3.0", "https://www.gnu.org/licenses/gpl-3.0.html"),
}

def image_license_html(title, root=""):
    """Converte títulos reconhecidos em identificação visível e link da licença."""
    if not title:
        return ""
    key = re.sub(r"\s+", " ", title.strip()).lower()
    license_info = IMAGE_LICENSES.get(key)
    if not license_info:
        return ""
    label, url = license_info
    return (f'<span class="image-license">Licença: '
            f'<a href="{url}" rel="license noopener" target="_blank">{label}</a></span>')


def resolve_post_link(href, post_links):
    """Converte links para arquivos Markdown em URLs das páginas geradas."""
    if not post_links:
        return href

    parts = urlsplit(html.unescape(href))
    if parts.scheme or parts.netloc or not parts.path.lower().endswith(".md"):
        return href

    filename = unquote(parts.path).rsplit("/", 1)[-1]
    target = post_links.get(filename)
    if not target:
        return href

    # href chega já escapado (inline_md escapa o texto antes); devolve no mesmo estado.
    return html.escape(urlunsplit(("", "", target, parts.query, parts.fragment)), quote=False)


def inline_md(text, root="", post_links=None):
    text = html.escape(text, quote=False)

    def render_inline_img(m):
        alt, src, title = m.group(1), m.group(2), m.group(3)
        alt_safe = alt.replace('"', "&quot;")
        src_safe = resolve_src(src, root).replace('"', "&quot;")
        license_html = image_license_html(title, root)
        image = picture(f'<img src="{src_safe}" alt="{alt_safe}"{img_attrs(src)} loading="lazy">', src, root, SIZES_POST)
        return f'<span class="inline-image">{image}{license_html}</span>' if license_html else image

    text = IMG_INLINE_RE.sub(render_inline_img, text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    def render_link(m):
        label, href = m.group(1), m.group(2)
        resolved = resolve_post_link(href, post_links)
        # O texto já foi escapado no início de inline_md; escapar de novo
        # transformava "&amp;" em "&amp;amp;" e quebrava query strings.
        return f'<a href="{resolved.replace(chr(34), "&quot;")}">{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", render_link, text)
    return text


def render_paragraph(lines, root, post_links, hard_breaks):
    """Junta as linhas de um parágrafo. Por padrão a quebra simples vira espaço
    (Markdown comum). Vira <br> quando hard_breaks está ligado (poesia/breaks: true)
    ou quando a linha termina com dois espaços ou barra invertida."""
    chunks, current = [], []
    for n, raw in enumerate(lines):
        is_last = n == len(lines) - 1
        explicit = not is_last and raw.endswith(("  ", "\\"))
        current.append(raw.rstrip().rstrip("\\").rstrip() if explicit else raw.rstrip())
        if not is_last and (hard_breaks or explicit):
            chunks.append(current)
            current = []
    chunks.append(current)
    return "<br>\n".join(inline_md(" ".join(c), root, post_links) for c in chunks)


def markdown_to_html(md, root="", post_links=None, hard_breaks=False):
    lines = md.strip("\n").split("\n")
    out = []
    i = 0
    in_list = False
    task_index = 0
    while i < len(lines):
        line = lines[i]

        # bloco de código ```
        if line.strip().startswith("```"):
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
            continue

        # imagem em bloco (sozinha na linha), com legenda opcional
        img_m = IMG_BLOCK_RE.match(line.strip())
        if img_m:
            alt, src, caption = img_m.groups()
            # Ignora marcadores de capa ainda sem arquivo associado.
            if not src.strip() or src.rstrip().endswith("/"):
                i += 1
                continue
            src_r = resolve_src(src, root).replace('"', "&quot;")
            alt_safe = html.escape(alt or "", quote=True)
            fig = "<figure>" + picture(f'<img src="{src_r}" alt="{alt_safe}"{img_attrs(src)} loading="lazy">', src, root, SIZES_POST)
            license_html = image_license_html(caption, root)
            if license_html:
                fig += f"<figcaption>{license_html}</figcaption>"
            elif caption:
                fig += f"<figcaption>{inline_md(caption, root, post_links)}</figcaption>"
            fig += "</figure>"
            out.append(fig)
            i += 1
            continue

        # tabela em pipe: linha de cabeçalho seguida de linha separadora ---|---
        if "|" in line and i + 1 < len(lines) and TABLE_SEP_RE.match(lines[i + 1]):
            header_cells = [c.strip() for c in line.strip().strip("|").split("|")]
            sep_cells = [c.strip() for c in lines[i + 1].strip().strip("|").split("|")]
            aligns = []
            for c in sep_cells:
                left, right = c.startswith(":"), c.endswith(":")
                aligns.append("center" if left and right else "right" if right else "left" if left else "")
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip() and "|" in lines[i]:
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1

            def cell(tag, value, align):
                style = f' style="text-align:{align}"' if align else ""
                return f"<{tag}{style}>{inline_md(value, root, post_links)}</{tag}>"

            thead = "<tr>" + "".join(
                cell("th", c, aligns[j] if j < len(aligns) else "")
                for j, c in enumerate(header_cells)
            ) + "</tr>"
            tbody = "".join(
                "<tr>" + "".join(
                    cell("td", c, aligns[j] if j < len(aligns) else "")
                    for j, c in enumerate(row)
                ) + "</tr>"
                for row in rows
            )
            out.append(f'<div class="table-wrap"><table><thead>{thead}</thead><tbody>{tbody}</tbody></table></div>')
            continue

        # "# " no corpo: o <h1> da página é o título do post, então vira um h2
        # com classe (o HEADING_RE só casa <h2> sem atributos: fica fora do sumário).
        if line.startswith("# "):
            out.append(f'<h2 class="body-title">{inline_md(line[2:], root, post_links)}</h2>')
            i += 1
            continue

        # cabeçalhos
        if line.startswith("## "):
            out.append(f"<h2>{inline_md(line[3:], root, post_links)}</h2>")
            i += 1
            continue
        if line.startswith("### "):
            out.append(f"<h3>{inline_md(line[4:], root, post_links)}</h3>")
            i += 1
            continue
        # citação
        if line.startswith("> "):
            quote_lines = []
            while i < len(lines) and lines[i].startswith("> "):
                quote_lines.append(lines[i][2:])
                i += 1
            out.append(f"<blockquote><p>{inline_md(' '.join(quote_lines), root, post_links)}</p></blockquote>")
            continue

        # listas de tarefas e listas comuns
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            task = re.match(r"^- \[([ xX])\]\s+(.*)$", line)
            if task:
                checked = task.group(1).lower() == "x"
                checked_attr = " checked" if checked else ""
                task_id = str(task_index)
                task_index += 1
                content = inline_md(task.group(2), root, post_links)
                out.append(
                    f'<li class="task-item"><label class="task-label">'
                    f'<input class="task-checkbox" type="checkbox" '
                    f'data-task-checkbox data-task-id="{task_id}"{checked_attr}>'
                    f'<span>{content}</span></label></li>'
                )
            else:
                out.append(f"<li>{inline_md(line[2:], root, post_links)}</li>")
            i += 1
            continue
        else:
            if in_list:
                out.append("</ul>")
                in_list = False

        # linha em branco
        if not line.strip():
            i += 1
            continue

        # parágrafo (junta linhas seguidas até linha em branco)
        para_lines = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(
            ("# ", "## ", "### ", "> ", "- ", "```")
        ):
            para_lines.append(lines[i])
            i += 1
        out.append(f"<p>{render_paragraph(para_lines, root, post_links, hard_breaks)}</p>")

    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def format_date(iso):
    try:
        d = datetime.strptime(iso, "%Y-%m-%d")
        return f"{d.day:02d} {MESES[d.month]} {d.year}"
    except Exception:
        return iso


def reading_time(text):
    words = len(text.split())
    return max(1, round(words / 200))


def render(template, **kwargs):
    out = template
    for key, val in kwargs.items():
        out = out.replace("{{" + key + "}}", val)
    return out

def tag_link(tag, root=""):
    slug = slugify(tag)
    return f'<a class="tag" href="{root}tags/{slug}.html">{html.escape(tag.strip())}</a>'

# Separador entre pílulas: só aparece em navegadores de texto (o CSS esconde .sep),
# onde as pílulas viram links em sequência e precisam de algo entre elas.
LABEL_SEP = ' <span class="sep" aria-hidden="true">&middot;</span> '

def tag_cloud_link(tag, count, root=""):
    """Tag da sidebar: igual a tag_link, com a contagem de posts quando passa de 1."""
    n = f' <span class="count">{count}</span>' if count > 1 else ""
    return f'<a class="tag" href="{root}tags/{slugify(tag)}.html">{html.escape(tag.strip())}{n}</a>'

def tag_pills(tags, root=""):
    return LABEL_SEP.join(tag_link(t, root) for t in tags)

def category_link(category, root=""):
    slug = slugify(category)
    return f'<a class="category" href="{root}categorias/{slug}.html">{html.escape(category.strip())}</a>'

def category_pills(categories, root=""):
    return LABEL_SEP.join(category_link(c, root) for c in categories)

def post_labels(post, root=""):
    """Categorias primeiro, depois tags. São taxonomias independentes, com estilo e páginas próprias."""
    parts = [category_pills(post["categories"], root), tag_pills(post["tags"], root)]
    return " ".join(p for p in parts if p)

# Ícones da sidebar por slug de categoria (SVG 24x24, só traço). Categoria sem ícone próprio usa "pasta".
CATEGORY_ICONS = {
    "artigos": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "diario": '<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4Z"/><path d="M5 17a3 3 0 0 1 3-3h11"/>',
    "poesia": '<path d="M20 4c-6 0-12 4-12 11v3h3c7 0 9-6 9-14Z"/><path d="M4 20 14 10"/>',
    "noticias": '<path d="M4 5h13v14H6a2 2 0 0 1-2-2V5Z"/><path d="M17 8h3v9a2 2 0 0 1-2 2M7 9h7M7 13h7M7 16h4"/>',
    "musica": '<path d="M9 18V5l11-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    "guias": '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
    "tecnologia": '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 9h6v6H9z"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3"/><path d="M2 9h3M2 15h3M19 9h3M19 15h3"/>',
    "programacao": '<path d="m8 7-5 5 5 5"/><path d="m16 7 5 5-5 5"/><path d="m14 4-4 16"/>',
    "hardware": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="1"/><path d="M7 2v3M12 2v3M17 2v3M7 19v3M12 19v3M17 19v3"/>',
    "linux": '<path d="M12 3c-3.3 0-5 2.8-5 6v3c-1.5 1-2.5 2.5-2.5 4.5 0 2.2 1.5 3.5 3.5 3.5 1.2 0 2.2-.5 4-.5s2.8.5 4 .5c2 0 3.5-1.3 3.5-3.5 0-2-1-3.5-2.5-4.5V9c0-3.2-1.7-6-5-6z"/><path d="M9 10h.01M15 10h.01M10 14c1.3 1 2.7 1 4 0M9 17h.01M15 17h.01"/>',
    "filosofia": '<path d="M12 3 5 6v5c0 5 3 8 7 10 4-2 7-5 7-10V6l-7-3z"/><path d="M9 9h6M9 12h6M9 15h4"/><path d="M8 6c1-1 2.5-1.5 4-1.5S15 5 16 6"/>',
    "tutoriais": '<path d="M3 5.5c3-1.5 6-1 9 1 3-2 6-2.5 9-1v13c-3-1.5-6-1-9 1-3-2-6-2.5-9-1v-13z"/><path d="M12 6.5v13M6 9h3M6 12h3M15 9h3M15 12h3"/>',
    "seguranca": '<path d="M12 3 20 6v5c0 5-3.5 8-8 10-4.5-2-8-5-8-10V6l8-3z"/><rect x="9" y="10" width="6" height="5" rx="1"/><path d="M10 10V8a2 2 0 0 1 4 0v2"/>',
}
CATEGORY_ICON_DEFAULT = '<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6Z"/>'

def category_icon(category):
    paths = CATEGORY_ICONS.get(slugify(category), CATEGORY_ICON_DEFAULT)
    return f'<svg class="cat-icon" viewBox="0 0 24 24" aria-hidden="true">{paths}</svg>'

def author_link(author, root="", author_slugs=None):
    slug = (author_slugs or {}).get(author, slugify(author))
    return f'<a href="{root}autores/{slug}.html">{html.escape(author)}</a>'

def author_byline(authors, root="", author_slugs=None):
    return ", ".join(author_link(author, root, author_slugs) for author in authors)

def post_badges(post):
    """Selos de classificação, desenvolvimento e autoria de um post (HTML, cada um possivelmente vazio)."""
    if post["classification"] in {"18+", "adult"}:
        classification_badge = '<span class="adult-badge" aria-label="Classificação indicativa: 18 anos ou mais">+18</span>'
    elif is_teen_post(post):
        classification_badge = '<span class="teen-badge" aria-label="Classificação indicativa: 14 anos ou mais">+14</span>'
    else:
        classification_badge = ""
    development_badge = '<span class="development-badge" aria-label="Post em desenvolvimento">Em desenvolvimento</span>' if post.get("development") else ""
    return classification_badge, development_badge, post.get("authorship_badge", "")

def render_post_list(posts_list, root="", author_slugs=None):
    items = []
    for post in posts_list:
        classification_badge, development_badge, authorship_badge = post_badges(post)
        # Capas são prévias visuais independentes da classificação do conteúdo.
        cover_html = ""
        if post["cover"]:
            cover_src = html.escape(resolve_src(post["cover"], root), quote=True)
            cover_alt = html.escape(f'Capa de {post["title"]}', quote=True)
            cover_html = (f'<a class="post-cover" href="{root}posts/{post["slug"]}.html" tabindex="-1" aria-hidden="true">'
                          + picture(f'<img src="{cover_src}" alt="{cover_alt}"{img_attrs(post["cover"])} loading="lazy">', post["cover"], root, SIZES_CARD) + '</a>\n        ')
        labels = post_labels(post, root)
        labels_html = f'<span class="labels">{labels}</span>' if labels else ""
        items.append(f'''      <li data-search="{html.escape((post["title"] + " " + post["description"] + " " + " ".join(post["categories"] + post["tags"])).lower(), quote=True)}">
        {cover_html}<div><a href="{root}posts/{post["slug"]}.html">{html.escape(post["title"])}</a> {classification_badge} {development_badge} {authorship_badge}</div>
        <p class="meta">{format_date(post["date"])}{f' &middot; Por: {author_byline(post["authors"], root, author_slugs)}' if post["authors"] else ""} &middot; {post["reading"]} min de leitura {labels_html}</p>
        <p class="excerpt">{html.escape(post["description"])}</p>
      </li>''')
    return "\n".join(items)

SIZES_LATEST = "(min-width: 860px) 230px, 94vw"

def render_latest_cards(posts_list, root=""):
    """Cards da seção \"Últimos artigos\" da home: capa, categoria, título, resumo e meta."""
    items = []
    for post in posts_list:
        classification_badge, development_badge, authorship_badge = post_badges(post)
        href = f'{root}posts/{post["slug"]}.html'
        cover_html = ""
        if post["cover"]:
            cover_src = html.escape(resolve_src(post["cover"], root), quote=True)
            cover_alt = html.escape(f'Capa de {post["title"]}', quote=True)
            cover_html = (f'<a class="card-cover" href="{href}" tabindex="-1" aria-hidden="true">'
                          + picture(f'<img src="{cover_src}" alt="{cover_alt}"{img_attrs(post["cover"])} loading="lazy">', post["cover"], root, SIZES_LATEST)
                          + '</a>\n        ')
        categories = category_pills(post["categories"][:1], root)
        categories_html = f'<p class="card-labels">{categories}</p>\n          ' if categories else ""
        iso = html.escape(post["date"], quote=True)
        badges = " ".join(b for b in (classification_badge, development_badge, authorship_badge) if b)
        badges_html = f'<p class="card-badges">{badges}</p>\n          ' if badges else ""
        items.append(f'''      <li class="card">
        {cover_html}<div class="card-body">
          {categories_html}<h3><a href="{href}">{html.escape(post["title"])}</a></h3>
          {badges_html}<p class="excerpt">{html.escape(post["description"])}</p>
          <p class="card-meta"><time datetime="{iso}">{format_date(post["date"])}</time> <span class="sep-dot" aria-hidden="true">&middot;</span> {post["reading"]} min</p>
        </div>
      </li>''')
    return "\n".join(items)

def head_extra(canonical, og_type, og_title, og_description, og_image=""):
    """Bloco de <head> com canonical + Open Graph + Twitter Card.
    Tudo escapado — mesmo tratamento que TITLE/DESCRIPTION já recebiam."""
    c = html.escape(canonical, quote=True)
    t = html.escape(og_title, quote=True)
    d = html.escape(og_description, quote=True)
    ty = html.escape(og_type, quote=True)
    img_meta = ""
    card = "summary"
    if og_image:
        img = html.escape(og_image, quote=True)
        img_meta = (f'\n<meta property="og:image" content="{img}">'
                    f'\n<meta name="twitter:image" content="{img}">')
        card = "summary_large_image"
    return f'''<link rel="canonical" href="{c}">
<link rel="alternate" type="application/rss+xml" title="{html.escape(SITE_NAME, quote=True)}" href="{{{{ROOT}}}}feed.xml">
<meta property="og:type" content="{ty}">
<meta property="og:site_name" content="{html.escape(SITE_NAME, quote=True)}">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{c}">{img_meta}
<meta name="twitter:card" content="{card}">
<meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}">'''


ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

def build_rss(posts):
    items = []
    dates = []
    for p in posts:
        try:
            dt = datetime.strptime(p["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            dates.append(dt)
        except Exception:
            dt = datetime.now(timezone.utc)
        link = post_url(p["slug"])
        items.append(f'''    <item>
      <title>{html.escape(p["title"], quote=True)}</title>
      <link>{link}</link>
      <guid>{link}</guid>
      <pubDate>{format_datetime(dt)}</pubDate>
      <description>{html.escape(p["description"], quote=True)}</description>
    </item>''')
    # lastBuildDate = data do post mais recente: o feed só muda quando o conteúdo muda.
    now = format_datetime(max(dates) if dates else datetime.now(timezone.utc))
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{html.escape(SITE_NAME, quote=True)}</title>
    <link>{SITE_URL}/</link>
    <atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>
    <description>{html.escape(SITE_DESCRIPTION, quote=True)}</description>
    <language>pt-br</language>
    <lastBuildDate>{now}</lastBuildDate>
{chr(10).join(items)}
  </channel>
</rss>
'''

def build_sitemap(posts, tag_map, category_map):
    """lastmod só quando é verdadeiro: data do post (ou updated), e para tags/índice/artes
    a do post mais recente. Páginas sem data própria (sobre, termos, privacidade) ficam
    sem lastmod em vez de receber a data do build."""
    def mod(p):
        for key in ("updated", "date"):
            if ISO_DATE_RE.match(p.get(key) or ""):
                return p[key]
        return ""
    newest = max((mod(p) for p in posts), default="")
    urls = [(f"{SITE_URL}/", newest), (f"{SITE_URL}/artes.html", newest),
            (f"{SITE_URL}/wallpapers.html", ""), (f"{SITE_URL}/arquivo.html", newest),
            (f"{SITE_URL}/configuracoes.html", ""),
            (f"{SITE_URL}/sobre.html", ""), (f"{SITE_URL}/termos.html", ""),
            (f"{SITE_URL}/privacidade.html", "")]
    urls += [(post_url(p["slug"]), mod(p)) for p in posts]
    urls += [(f"{SITE_URL}/tags/{slugify(t)}.html", max((mod(p) for p in plist), default=""))
             for t, plist in tag_map.items()]
    urls += [(f"{SITE_URL}/categorias/{slugify(c)}.html", max((mod(p) for p in plist), default=""))
             for c, plist in category_map.items()]
    entries = "\n".join(
        "  <url>\n    <loc>" + u + "</loc>\n"
        + (f"    <lastmod>{lastmod}</lastmod>\n" if lastmod else "")
        + "  </url>" for u, lastmod in urls)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
'''

def asset_key(src):
    """Caminho relativo normalizado de uma imagem local; None se for URL/absoluto."""
    src = unquote(src.strip())
    if not src or src.startswith(("/", "#")) or re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", src):
        return None
    return posixpath.normpath(src)

def copy_public_files():
    """Copia para OUT_DIR somente a lista explícita PUBLIC_COPY."""
    for name in PUBLIC_COPY:
        src = ROOT_DIR / name
        dst = OUT_DIR / name
        if src.is_dir():
            # Arquivos Markdown em assets/ são documentação interna, não recursos do site.
            ignore = shutil.ignore_patterns("*.md") if name == "assets" else None
            shutil.copytree(src, dst, ignore=ignore)
        elif src.is_file():
            shutil.copy2(src, dst)
        else:
            print(f"AVISO: {name} está em PUBLIC_COPY mas não existe.")
    (OUT_DIR / ".nojekyll").touch()

def main():
    posts = []
    (CONTENT / "posts").mkdir(parents=True, exist_ok=True)
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir()
    (OUT_DIR / "posts").mkdir()
    # Arquivos de instrução para agentes não são publicações.
    post_files = sorted(
        path for path in (CONTENT / "posts").glob("*.md")
        if path.name.lower() != "agent.md"
    )
    post_links = {
        key: f"/posts/{md_file.stem}.html"
        for md_file in post_files
        for key in (md_file.name, md_file.stem)
    }
    for md_file in post_files:
        raw = md_file.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
        categories = [c.strip() for c in meta.get("categories", "").split(",") if c.strip()]
        # Categorias e tags são taxonomias separadas (páginas, índice e estilo próprios).
        tags = list(dict.fromkeys(tags))
        categories = list(dict.fromkeys(categories))
        classification = meta.get("classification", "").strip().strip("\\\"'").lower()
        authors = [a.strip() for a in meta.get("authors", "").split(",") if a.strip()]
        authorship = meta.get("authorship", "").strip().strip("\\\"'").lower()
        authorship_labels = {
            "human": ("Feito por humano", "Autoria humana"),
            "ai-assisted": ("Auxiliado por IA", "Conteúdo produzido com auxílio de inteligência artificial"),
            "ai-generated": ("Feito integralmente por IA", "Conteúdo gerado integralmente por inteligência artificial"),
        }
        authorship_label, authorship_aria = authorship_labels.get(authorship, ("", ""))
        authorship_badge = (
            f'<span class="authorship-badge" aria-label="{authorship_aria}">{authorship_label}</span>'
            if authorship_label else ""
        )
        adult = classification in {"18+", "adult"}
        hard_breaks = (meta.get("breaks", "").strip().strip("\\\"'").lower() in {"true", "1", "yes", "sim"}
                       or any(t.lower() == "poesia" for t in categories + tags))
        raw_body_html = markdown_to_html(body, root="../", post_links=post_links, hard_breaks=hard_breaks)
        body_html, toc = add_heading_ids(raw_body_html)
        posts.append({
            "slug": md_file.stem,
            "title": meta.get("title", md_file.stem),
            "date": meta.get("date", ""),
            "updated": meta.get("updated", "").strip().strip('"\''),
            "description": meta.get("description", ""),
            "classification": classification,
            "authors": authors,
            "authorship": authorship,
            "authorship_badge": authorship_badge,
            "development": meta.get("development", "").strip().strip("\\\"'").lower() == "true",
            "tags": tags,
            "categories": categories,
            "images": extract_images(body),
            "cover": extract_cover(body),
            "body_html": body_html,
            "toc": toc,
            "reading": reading_time(body),
        })
    posts.sort(key=lambda p: p["date"], reverse=True)

    # Índice de autores: inclui todos os nomes declarados no front matter,
    # inclusive coautores e autores de obras traduzidas ou republicadas.
    author_map = {}
    for post in posts:
        for author in post["authors"]:
            author_map.setdefault(author, []).append(post)
    author_slugs = {}
    used_author_slugs = set()
    for author in sorted(author_map, key=str.casefold):
        base = slugify(author)
        slug, suffix = base, 2
        while slug in used_author_slugs:
            slug = f"{base}-{suffix}"
            suffix += 1
        used_author_slugs.add(slug)
        author_slugs[author] = slug

    # ---------- gera cada post ----------
    for idx, post in enumerate(posts):
        prev_p = posts[idx + 1] if idx + 1 < len(posts) else None
        next_p = posts[idx - 1] if idx > 0 else None
        def nav_card(target, direction):
            if not target:
                return '<span class="post-nav-empty" aria-hidden="true"></span>'
            cover_html = ""
            if target["cover"]:
                cover_src = html.escape(resolve_src(target["cover"], "../"), quote=True)
                cover_alt = html.escape(f'Capa de {target["title"]}', quote=True)
                cover_html = picture(f'<img src="{cover_src}" alt="{cover_alt}"{img_attrs(target["cover"])} loading="lazy">', target["cover"], "../", SIZES_THUMB)
            label = "Post anterior" if direction == "prev" else "Próximo post"
            arrow = "&larr;" if direction == "prev" else "&rarr;"
            return (f'<a class="post-nav-card post-nav-{direction}" href="{target["slug"]}.html" rel="{direction}">'
                    f'{cover_html}<span class="post-nav-label">{label} {arrow}</span>'
                    f'<span class="post-nav-title">{html.escape(target["title"])}</span></a>')

        prev_link = nav_card(prev_p, "prev")
        next_link = nav_card(next_p, "next")

        toc_html = ""
        if len(post["toc"]) >= 2:
            toc_items = "\n".join(
                f'          <li class="toc-{level}"><a href="#{slug}">{text}</a></li>'
                for level, text, slug in post["toc"]
            )
            toc_html = f'''
      <div class="toc">
        <input type="checkbox" id="toc-toggle" class="toc-checkbox">
        <label for="toc-toggle" class="toc-button">Sumário</label>
        <nav class="toc-panel" aria-label="sumário do post">
          <ul>
{toc_items}
          </ul>
        </nav>
      </div>'''

        # [[TOC]] posiciona o sumário no ponto escolhido pelo autor.
        # Sem marcador, mantém o comportamento atual: sumário após o cabeçalho.
        toc_marker = re.compile(r'<p>\s*\[\[TOC\]\]\s*</p>')
        if toc_html and toc_marker.search(post["body_html"]):
            post["body_html"] = toc_marker.sub(toc_html, post["body_html"], count=1)
            toc_html = ""
        elif not toc_html:
            post["body_html"] = toc_marker.sub("", post["body_html"])

        teen_badge = (
            ' <span class="teen-badge" aria-label="Classificação indicativa: 14 anos ou mais">+14</span>'
            if is_teen_post(post) else ""
        )
        development_badge = (
            '<span class="development-badge" aria-label="Post em desenvolvimento">Em desenvolvimento</span>'
            if post.get("development") else ""
        )
        body = f'''    <article class="article-wrap">
      <header class="post-header">
        <h1>{html.escape(post["title"])}{teen_badge} {development_badge} {post["authorship_badge"]}</h1>
        <p class="byline">Publicado em: {format_date(post["date"])}{f' &middot; Atualizado em: {format_date(post["updated"])}' if post["updated"] else ''}{f' &middot; Por: {author_byline(post["authors"], "../", author_slugs)}' if post["authors"] else ''} &middot; {post["reading"]} min de leitura</p>
        <p class="tags">{post_labels(post, root="../")}</p>
      </header>
{toc_html}
      <div id="post-content">
{post["body_html"]}
      </div>

      <section class="share-wrap" data-share aria-label="compartilhar publicação">
        <button class="share-toggle" type="button" aria-expanded="false" aria-controls="share-options">
          ↗ Compartilhar publicação
        </button>
        <div class="share-options" id="share-options" hidden>
          <button type="button" data-share-native hidden>Compartilhar...</button>
          <a data-share-mastodon target="_blank" rel="noopener noreferrer">Mastodon</a>
          <a data-share-telegram target="_blank" rel="noopener noreferrer">Telegram</a>
          <a data-share-x target="_blank" rel="noopener noreferrer">X</a>
          <a data-share-email>E-mail</a>
        </div>
        <p class="share-status" data-share-status role="status" aria-live="polite"></p>
      </section>

      <section class="giscus-wrap" aria-label="comentários">
        <script src="https://giscus.app/client.js"
                data-repo="HGBits/hgbits.github.io"
                data-repo-id="R_kgDOTQ92dw"
                data-category="Comentários"
                data-category-id="DIC_kwDOTQ92d84DGItE"
                data-mapping="pathname"
                data-strict="0"
                data-reactions-enabled="1"
                data-emit-metadata="0"
                data-input-position="bottom"
                data-theme="noborder_dark"
                data-lang="pt"
                crossorigin="anonymous"
                async>
        </script>
      </section>

      <nav class="post-nav" aria-label="navegação entre posts">
        {prev_link}
        {next_link}
      </nav>
    </article>'''

        if is_adult_post(post):
            restricted_dir = OUT_DIR / "restricted"
            restricted_dir.mkdir(exist_ok=True)
            (restricted_dir / f'{post["slug"]}.html').write_text(
                post["body_html"], encoding="utf-8"
            )
            body = f'''    <article class="article-wrap">
      <header class="post-header">
        <h1>{html.escape(post["title"])} <span class="adult-badge" aria-label="Classificação indicativa: 18 anos ou mais">+18</span> {development_badge} {post["authorship_badge"]}</h1>
        <p class="byline">Publicado em: {format_date(post["date"])}{f' &middot; Por: {author_byline(post["authors"], "../", author_slugs)}' if post["authors"] else ''}</p>
        <p class="tags">{post_labels(post, root="../")}</p>
      </header>
      <section class="age-gate" id="post-content" data-age-gate
               data-age-content-url="../restricted/{html.escape(post["slug"], quote=True)}.html">
        <div class="age-gate-prompt" data-age-prompt>
          <p class="age-gate-label">conteúdo restrito</p>
          <h2>Esta publicação é destinada a adultos</h2>
          <p>Confirme que você tem 18 anos ou mais para carregar o conteúdo.</p>
          <div class="age-gate-actions">
            <button class="age-gate-button age-gate-yes" type="button" data-age-yes>Tenho 18 anos ou mais</button>
            <button class="age-gate-button" type="button" data-age-no>Não tenho 18 anos</button>
          </div>
        </div>
        <div class="age-gate-denied" data-age-denied hidden>
          <p class="age-gate-label">acesso recusado</p>
          <h2>O conteúdo não foi carregado</h2>
          <p>Você recusou a confirmação de maioridade.</p>
          <a href="../index.html">Voltar ao início</a>
        </div>
        <div class="age-gate-content" data-age-content hidden aria-live="polite">
          <p data-age-status role="status">Carregando publicação...</p>
          <div data-age-body></div>
          <button type="button" data-age-retry hidden>Tentar carregar novamente</button>
        </div>
      </section>

      <section class="giscus-wrap" data-age-comments hidden aria-label="comentários">
        <div data-giscus></div>
      </section>

      <nav class="post-nav" aria-label="navegação entre posts">
        {prev_link}
        {next_link}
      </nav>
    </article>'''

        canonical = post_url(post["slug"])
        html_out = render(
            TEMPLATE,
            TITLE=html.escape(f'{post["title"]} :: Entre Bytes', quote=True),
            DESCRIPTION=html.escape(post["description"], quote=True),
            HEAD_EXTRA=head_extra(
                canonical, "article", post["title"], post["description"],
                og_image=(f'{SITE_URL}/{quote(post["cover"], safe="/")}' if post["cover"]
                          and not post["cover"].startswith(("http", "/")) else "")),
            YEAR=str(datetime.now().year),
            ROOT="../",
            BODY=body,
        )
        (OUT_DIR / "posts" / f'{post["slug"]}.html').write_text(html_out, encoding="utf-8")

    # ---------- gera lista de tags ----------
    tag_map = {}
    category_map = {}
    for post in posts:
        for t in post["tags"]:
            tag_map.setdefault(t, []).append(post)
        for c in post["categories"]:
            category_map.setdefault(c, []).append(post)

    # ---------- arquivo por ano e mês ----------
    year_map = {}
    for post in posts:
        date = post["date"]
        year = date[:4] if date[:4].isdigit() else "sem data"
        try:
            month = datetime.strptime(date, "%Y-%m-%d").month
        except ValueError:
            month = 0
        year_map.setdefault(year, {}).setdefault(month, []).append(post)

    posts_items = render_post_list(posts, root="", author_slugs=author_slugs)

    def term_items(term_map, link_fn):
        return "\n".join(f'''      <li>
        {link_fn(term)}
        <ul class="taglist-posts">
{chr(10).join(f'          <li><a href="posts/{p["slug"]}.html">{html.escape(p["title"])}</a></li>' for p in plist)}
        </ul>
      </li>''' for term, plist in term_map.items())

    tags_items = term_items(tag_map, tag_link)
    categories_items = term_items(category_map, category_link)

    # Sidebar: tags usadas em 2+ posts, da mais usada para a menos; o resto fica recolhido num <details>
    # (que navegadores de texto mostram aberto). A lista completa continua na aba Tags.
    cloud_main = sorted((t for t in tag_map if len(tag_map[t]) > 1), key=lambda t: (-len(tag_map[t]), t.lower()))
    cloud_rest = sorted((t for t in tag_map if len(tag_map[t]) == 1), key=str.lower)
    tag_cloud = " ".join(tag_cloud_link(t, len(tag_map[t])) for t in cloud_main)
    if cloud_rest:
        tag_cloud += (f'\n            <details class="tag-more"><summary>mais {len(cloud_rest)} tags</summary>'
                      f'<div class="tag-cloud">{" ".join(tag_cloud_link(t, 1) for t in cloud_rest)}</div></details>')
    category_list = "\n".join(
        f'            <li><a href="categorias/{slugify(c)}.html">{category_icon(c)}'
        f'<span class="cat-name">{html.escape(c.strip())}</span><span class="count">{len(category_map[c])}</span></a></li>'
        for c in sorted(category_map, key=lambda c: (-len(category_map[c]), c.casefold()))
    )
    author_cloud = " ".join(
        f'<a class="author-link" href="autores/{author_slugs[a]}.html">{html.escape(a)}'
        f'<span class="count">{len(author_map[a])}</span></a>'
        for a in sorted(author_map, key=str.casefold)
    )
    month_names = {
        1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril",
        5: "maio", 6: "junho", 7: "julho", 8: "agosto",
        9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
        0: "sem mês",
    }
    years_sorted = sorted((y for y in year_map if y != "sem data"), reverse=True)
    if "sem data" in year_map:
        years_sorted.append("sem data")

    archive_years = []
    for year in years_sorted:
        month_groups = []
        for month in sorted(year_map[year], reverse=True):
            month_posts = year_map[year][month]
            links = "\n".join(
                f'              <li><a href="posts/{post["slug"]}.html">{html.escape(post["title"])}</a></li>'
                for post in month_posts
            )
            month_groups.append(f'''          <section class="archive-month">
            <h3 class="archive-month-title">{month_names[month]}</h3>
            <ul class="taglist-posts">
{links}
            </ul>
          </section>''')
        archive_years.append(f'''      <li class="archive-year" id="ano-{slugify(year)}">
        <span class="tag">{html.escape(year)}</span>
        <div class="archive-months">
{chr(10).join(month_groups)}
        </div>
      </li>''')

    anos_items = "\n".join(archive_years)
    year_list = "\n".join(
        f'            <li><a href="arquivo.html#ano-{slugify(y)}"><span class="year-name">{html.escape(y)}</span>'
        f'<span class="count">{sum(len(v) for v in year_map[y].values())}</span></a></li>'
        for y in years_sorted
    )

    # ---------- galeria de artes ----------
    arte_items = []
    for post in posts:
        is_adult = post["classification"] in {"18+", "adult"}
        for img in post["images"]:
            src_r = resolve_src(img["src"], "").replace('"', "&quot;")
            alt_safe = html.escape(img["alt"] or "", quote=True)
            cap = img["caption"] or img["alt"] or ""
            gallery_caption = image_license_html(img["caption"]) or html.escape(cap)
            # A capa identificada pelo alt exato "Capa do Post" é uma prévia pública.
            # As demais imagens de posts +18 não são publicadas (ver restricted_assets).
            if is_adult and img["alt"] != "Capa do Post":
                continue
            image_html = f'''        <a href="posts/{post["slug"]}.html">
          {picture(f'<img src="{src_r}" alt="{alt_safe}"{img_attrs(img["src"])} loading="lazy">', img["src"], "", SIZES_GRID)}
        </a>'''
            card_class = "art-card"
            arte_items.append(f'''      <figure class="{card_class}">
{image_html}
        <figcaption>
          {html.escape(cap)}<br>
          <a href="posts/{post["slug"]}.html">{html.escape(post["title"])}</a>
        </figcaption>
      </figure>''')

    artes_body = f'''    <article class="article-wrap">
      <h1>artes</h1>
      <p class="tagline">Todas as imagens usadas nos posts, num só lugar.</p>
      <div class="art-grid">
{chr(10).join(arte_items) if arte_items else "        <p>Nenhuma imagem publicada ainda.</p>"}
      </div>
    </article>'''

    artes_html = render(
        TEMPLATE,
        TITLE="artes :: Entre Bytes",
        DESCRIPTION="Galeria de imagens usadas nos posts de hgbits.",
        HEAD_EXTRA=head_extra(f"{SITE_URL}/artes.html", "website", "artes", "Galeria de imagens dos posts."),
        YEAR=str(datetime.now().year),
        ROOT="",
        BODY=artes_body,
    )
    (OUT_DIR / "artes.html").write_text(artes_html, encoding="utf-8")

    # ---------- wallpapers ----------
    wallpaper_files = sorted(
        path for path in (ROOT_DIR / "assets" / "wallpapers").iterdir()
        if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
    ) if (ROOT_DIR / "assets" / "wallpapers").is_dir() else []
    wallpaper_items = []
    for index, path in enumerate(wallpaper_files, 1):
        src = f"assets/wallpapers/{path.name}"
        src_r = html.escape(src, quote=True)
        name = f"Wallpaper {index:02d}"
        size = image_size(src)
        resolution = f"{size[0]} × {size[1]}" if size else "imagem original"
        wallpaper_items.append(f'''      <figure class="wallpaper-card">
        <a class="wallpaper-preview" href="{src_r}" target="_blank" rel="noopener">
          <img src="{src_r}" alt="{name}"{img_attrs(src)} loading="lazy">
        </a>
        <figcaption>
          <span class="wallpaper-name">{name}</span>
          <span class="wallpaper-resolution">{resolution}</span>
          <a class="wallpaper-download" href="{src_r}" download>baixar <span aria-hidden="true">↓</span></a>
        </figcaption>
      </figure>''')

    wallpapers_body = f'''    <article class="wallpapers-page">
      <h1>wallpapers</h1>
      <p class="tagline">Imagens para levar um pouco do Entre Bytes para a sua área de trabalho.</p>
      <div class="wallpapers-grid">
{chr(10).join(wallpaper_items) if wallpaper_items else "        <p>Nenhum wallpaper publicado ainda.</p>"}
      </div>
    </article>'''

    wallpapers_html = render(
        TEMPLATE,
        TITLE="wallpapers :: Entre Bytes",
        DESCRIPTION="Wallpapers originais do Entre Bytes para desktop e dispositivos.",
        HEAD_EXTRA=head_extra(f"{SITE_URL}/wallpapers.html", "website", "wallpapers", "Wallpapers do Entre Bytes."),
        YEAR=str(datetime.now().year),
        ROOT="",
        BODY=wallpapers_body,
    )
    (OUT_DIR / "wallpapers.html").write_text(wallpapers_html, encoding="utf-8")

    # ---------- arquivo.html (todos os posts por ano e mês) ----------
    arquivo_body = f'''    <article class="article-wrap">
      <h1>arquivo</h1>
      <p class="tagline">Todos os posts, por ano e mês.</p>
      <ul class="taglist">
{anos_items}
      </ul>
      <p class="colophon"><a href="index.html">&larr; voltar ao início</a></p>
    </article>'''

    arquivo_html = render(
        TEMPLATE,
        TITLE="arquivo :: Entre Bytes",
        DESCRIPTION="Arquivo cronológico de todos os posts, por ano e mês.",
        HEAD_EXTRA=head_extra(f"{SITE_URL}/arquivo.html", "website", "arquivo", "Arquivo cronológico de todos os posts."),
        YEAR=str(datetime.now().year),
        ROOT="",
        BODY=arquivo_body,
    )
    (OUT_DIR / "arquivo.html").write_text(arquivo_html, encoding="utf-8")


    latest_cards = render_latest_cards(posts[:3])
    index_body = f'''    <section class="hero" aria-labelledby="hero-title">
      <div class="hero-art">
        <picture>
          <source type="image/webp" srcset="assets/web/Bytes-Hero-1132.webp" sizes="1132px">
          <img src="assets/Bytes-Hero.png" alt="Bytes, a fursona do autor, de capuz preto e amarelo e fones de ouvido, diante da lua e de uma cidade à noite" width="1132" height="280" fetchpriority="high" decoding="async">
        </picture>
      </div>
      <div class="hero-copy">
        <h1 id="hero-title">Entre <b>Bytes</b></h1>
        <p class="tagline">Linux User, Libertário e Gamedev.</p>
        <a class="btn" href="#ultimos">Explore o blog <span aria-hidden="true">&rarr;</span></a>
      </div>
    </section>

    <div class="layout-grid">
      <div class="layout-main">
        <section class="latest" id="ultimos" aria-labelledby="ultimos-title">
          <div class="section-head">
            <h2 id="ultimos-title"><span class="slashes" aria-hidden="true"></span>Últimos artigos</h2>
            <a class="section-link" href="#todos">Ver todos os posts <span aria-hidden="true">&rarr;</span></a>
          </div>
          <ul class="latest-list">
{latest_cards}
          </ul>
        </section>

        <section class="all-posts" id="todos" aria-labelledby="todos-title">
        <span id="busca"></span>
        <div class="section-head">
          <h2 id="todos-title"><span class="slashes" aria-hidden="true"></span>Todos os posts</h2>
          <a class="section-link" href="arquivo.html">Arquivo por ano e mês <span aria-hidden="true">&rarr;</span></a>
        </div>
        <div class="tabs">
          <input type="radio" name="tabs" id="tab-posts" checked>
          <input type="radio" name="tabs" id="tab-categorias">
          <input type="radio" name="tabs" id="tab-tags">
          <input type="radio" name="tabs" id="tab-anos">
          <input type="radio" name="tabs" id="tab-artes">
          <div class="tab-labels">
            <label for="tab-posts">Posts</label>
            <label for="tab-categorias">Categorias</label>
            <label for="tab-tags">Tags</label>
            <label for="tab-anos">Anos</label>
            <label for="tab-artes">Artes</label>
          </div>
          <div class="tab-panels">
            <section class="tab-panel panel-posts">
              <ul class="postlist">
{posts_items}
              </ul>
            </section>
            <section class="tab-panel panel-categorias">
              <ul class="taglist">
{categories_items}
              </ul>
            </section>
            <section class="tab-panel panel-tags">
              <ul class="taglist">
{tags_items}
              </ul>
            </section>
            <section class="tab-panel panel-anos">
              <ul class="taglist">
{anos_items}
              </ul>
            </section>
            <section class="tab-panel panel-artes">
              <div class="art-grid">
{chr(10).join(arte_items) if arte_items else "                <p>Nenhuma imagem publicada ainda.</p>"}
              </div>
              <p class="colophon"><a href="artes.html">abrir galeria completa</a></p>
            </section>
          </div>
        </div>
        </section>

        <p class="colophon">{len(posts)} posts &middot; gerado por build.py a partir de Markdown, sem CDN</p>
      </div>

      <aside class="sidebar" aria-label="barra lateral">
        <div class="sidebar-track" id="sidebar-track">
        <div class="sidebar-card sidebar-welcome">
          <h2><span class="slashes" aria-hidden="true"></span>Bem-vindo!</h2>
          <div class="sidebar-profile">
            <div class="sidebar-avatar">
              {picture('<img src="assets/avatar.jpg" alt="Foto de hgbits" width="56" height="56" loading="lazy">', "assets/avatar.jpg", "", "56px")}
            </div>
            <p class="sidebar-mark">hgbits</p>
          </div>
          <p>{html.escape(SITE_DESCRIPTION)}</p>
          <a class="btn" href="sobre.html">Sobre o autor <span aria-hidden="true">&rarr;</span></a>
        </div>
        <div class="sidebar-card">
          <h2><span class="slashes" aria-hidden="true"></span>Categorias</h2>
          <ul class="cat-list">
{category_list}
          </ul>
        </div>
        <div class="sidebar-card">
          <h2><span class="slashes" aria-hidden="true"></span>Anos</h2>
          <ul class="year-list">
{year_list}
          </ul>
        </div>
        <div class="sidebar-card">
          <h2><span class="slashes" aria-hidden="true"></span>Tags</h2>
          <div class="tag-cloud">{tag_cloud}</div>
        </div>
        <div class="sidebar-card">
          <h2><span class="slashes" aria-hidden="true"></span>Autores</h2>
          <div class="author-list">{author_cloud}</div>
        </div>
        <section class="sidebar-card classification-card" aria-labelledby="classification-title">
          <h2 id="classification-title"><span class="slashes" aria-hidden="true"></span>Classificação indicativa</h2>
          <div class="classification-entry">
            <span class="adult-badge">+18</span>
            <p>Publicações com conteúdo mais pesado, que pode abordar sexo, ansiedade, coação sexual, prostituição, depressão ou violência.</p>
          </div>
          <div class="classification-entry">
            <span class="teen-badge">+14</span>
            <p>Publicações que podem conter xingamentos, bullying, medo, preconceito e insinuações sexuais leves, sem conteúdo explícito.</p>
          </div>
        </section>
        </div>
        <button class="sidebar-more" type="button" hidden>Ver mais &rarr;</button>
      </aside>
    </div>'''

    index_html = render(
        TEMPLATE,
        TITLE=SITE_NAME,
        DESCRIPTION=html.escape(SITE_DESCRIPTION, quote=True),
        HEAD_EXTRA=head_extra(f"{SITE_URL}/", "website", SITE_NAME, SITE_DESCRIPTION),
        YEAR=str(datetime.now().year),
        ROOT="",
        BODY=index_body,
    )
    (OUT_DIR / "index.html").write_text(index_html, encoding="utf-8")

    # ---------- sobre.html ----------
    sobre_raw = (CONTENT / "sobre.md").read_text(encoding="utf-8")
    meta, body = parse_frontmatter(sobre_raw)
    sobre_title = meta.get("title", "sobre")
    sobre_body = f'''    <article class="article-wrap">
      <h1>{html.escape(sobre_title)}</h1>

{markdown_to_html(body)}
    </article>'''
    sobre_html = render(
        TEMPLATE,
        TITLE="sobre :: Entre Bytes",
        DESCRIPTION="Sobre hgbits.",
        HEAD_EXTRA=head_extra(f"{SITE_URL}/sobre.html", "website", sobre_title, "Sobre hgbits."),
        YEAR=str(datetime.now().year),
        ROOT="",
        BODY=sobre_body,
    )
    (OUT_DIR / "sobre.html").write_text(sobre_html, encoding="utf-8")

    # ---------- termos de uso ----------
    termos_raw = (CONTENT / "termos.md").read_text(encoding="utf-8")
    termos_meta, termos_content = parse_frontmatter(termos_raw)
    termos_title = termos_meta.get("title", "termos de uso")
    termos_body = f'''    <article class="article-wrap">
      <h1>{html.escape(termos_title)}</h1>
      <p class="tagline">Condições de acesso e utilização do site.</p>
{markdown_to_html(termos_content)}
    </article>'''
    termos_html = render(
        TEMPLATE,
        TITLE="termos de uso :: Entre Bytes",
        DESCRIPTION="Termos de uso do site hgbits.",
        HEAD_EXTRA=head_extra(f"{SITE_URL}/termos.html", "website", termos_title, "Termos de uso do site hgbits."),
        YEAR=str(datetime.now().year),
        ROOT="",
        BODY=termos_body,
    )
    (OUT_DIR / "termos.html").write_text(termos_html, encoding="utf-8")

    # ---------- política de privacidade ----------
    privacidade_raw = (CONTENT / "privacidade.md").read_text(encoding="utf-8")
    privacidade_meta, privacidade_content = parse_frontmatter(privacidade_raw)
    privacidade_title = privacidade_meta.get("title", "política de privacidade")
    privacidade_body = f'''    <article class="article-wrap">
      <h1>{html.escape(privacidade_title)}</h1>
      <p class="tagline">Como o site trata dados pessoais e informações técnicas.</p>

{markdown_to_html(privacidade_content)}
    </article>'''
    privacidade_html = render(
        TEMPLATE,
        TITLE="política de privacidade :: Entre Bytes",
        DESCRIPTION="Política de Privacidade do site hgbits.",
        HEAD_EXTRA=head_extra(f"{SITE_URL}/privacidade.html", "website", privacidade_title, "Política de Privacidade do site hgbits."),
        YEAR=str(datetime.now().year),
        ROOT="",
        BODY=privacidade_body,
    )
    (OUT_DIR / "privacidade.html").write_text(privacidade_html, encoding="utf-8")

    # ---------- configurações ----------
    configuracoes_body = '''    <article class="article-wrap">
      <h1>configurações</h1>
      <p class="tagline">Ajuste a leitura do site ao seu conforto.</p>
      <section class="settings-panel" aria-labelledby="font-size-title">
        <h2 id="font-size-title">tamanho da fonte</h2>
        <div class="font-size-control">
          <label for="font-size-range">Escala do texto: <output class="font-size-value" id="font-size-value" for="font-size-range">100%</output></label>
          <input id="font-size-range" type="range" min="80" max="120" step="5" value="100">
        </div>
        <div class="settings-actions">
          <button class="settings-reset" type="button" id="font-size-reset">restaurar padrão</button>
        </div>
      </section>
      <section class="settings-panel" aria-labelledby="post-layout-title">
        <h2 id="post-layout-title">exibição das publicações</h2>
        <fieldset class="layout-choice">
          <legend>Estilo de listagem</legend>
          <label class="layout-option">
            <input type="radio" name="post-layout" value="list">
            <span class="layout-option-icon" aria-hidden="true">☷</span>
            <span><strong>Lista</strong><small>Visual compacto, com foco no texto</small></span>
          </label>
          <label class="layout-option">
            <input type="radio" name="post-layout" value="blocks" checked>
            <span class="layout-option-icon" aria-hidden="true">▤</span>
            <span><strong>Blocos</strong><small>Publicações em sequência vertical</small></span>
          </label>
          <label class="layout-option">
            <input type="radio" name="post-layout" value="cards">
            <span class="layout-option-icon" aria-hidden="true">▦</span>
            <span><strong>Cards</strong><small>Grade de cartões lado a lado</small></span>
          </label>
        </fieldset>
      </section>
      <section class="settings-panel" aria-labelledby="sidebar-layout-title">
        <h2 id="sidebar-layout-title">exibição da sidebar</h2>
        <fieldset class="layout-choice sidebar-layout-choice">
          <legend>Posicionamento</legend>
          <label class="layout-option">
            <input type="radio" name="sidebar-layout" value="side" checked>
            <span class="layout-option-icon" aria-hidden="true">▯</span>
            <span><strong>Lateral</strong><small>Coluna ao lado das publicações</small></span>
          </label>
          <label class="layout-option">
            <input type="radio" name="sidebar-layout" value="mosaic">
            <span class="layout-option-icon" aria-hidden="true">▦</span>
            <span><strong>Mosaico horizontal</strong><small>Barra de cartões abaixo das publicações</small></span>
          </label>
        </fieldset>
      </section>
    </article>'''
    configuracoes_html = render(
        TEMPLATE,
        TITLE="configurações :: Entre Bytes",
        DESCRIPTION="Configurações de leitura do site hgbits.",
        HEAD_EXTRA=head_extra(f"{SITE_URL}/configuracoes.html", "website", "Configurações", "Ajuste o tamanho da fonte do site."),
        YEAR=str(datetime.now().year),
        ROOT="",
        BODY=configuracoes_body,
    )
    (OUT_DIR / "configuracoes.html").write_text(configuracoes_html, encoding="utf-8")


    # ---------- páginas por autor ----------
    (OUT_DIR / "autores").mkdir(parents=True, exist_ok=True)
    for author, plist in sorted(author_map.items(), key=lambda item: item[0].casefold()):
        slug = author_slugs[author]
        n = len(plist)
        author_body = f'''    <article class="article-wrap">
      <h1>autor: {html.escape(author)}</h1>
      <p class="tagline">{n} {"publicação associada" if n == 1 else "publicações associadas"} a este nome.</p>
      <ul class="postlist">
{render_post_list(plist, root="../", author_slugs=author_slugs)}
      </ul>
      <p class="colophon"><a href="../index.html">&larr; voltar ao início</a></p>
    </article>'''
        author_html = render(
            TEMPLATE,
            TITLE=html.escape(f'Autor: {author} :: Entre Bytes', quote=True),
            DESCRIPTION=html.escape(f'Publicações associadas a {author}.', quote=True),
            HEAD_EXTRA=head_extra(f"{SITE_URL}/autores/{slug}.html", "website", f"Autor: {author}", f"Publicações associadas a {author}."),
            YEAR=str(datetime.now().year),
            ROOT="../",
            BODY=author_body,
        )
        (OUT_DIR / "autores" / f"{slug}.html").write_text(author_html, encoding="utf-8")

    # ---------- páginas por tag e por categoria ----------
    for dirname, label, term_map, phrase, desc in (
        ("tags", "tag", tag_map, "com essa tag", "Posts marcados com a tag"),
        ("categorias", "categoria", category_map, "nessa categoria", "Posts na categoria"),
    ):
        (OUT_DIR / dirname).mkdir(parents=True, exist_ok=True)
        for term, plist in term_map.items():
            slug = slugify(term)
            n = len(plist)
            term_body = f'''    <article class="article-wrap">
      <h1>{label}: {html.escape(term)}</h1>
      <p class="tagline">{n} post{"s" if n != 1 else ""} {phrase}.</p>
      <ul class="postlist">
{render_post_list(plist, root="../")}
      </ul>
      <p class="colophon"><a href="../index.html">&larr; voltar pra todos os posts</a></p>
    </article>'''
            term_html_out = render(
                TEMPLATE,
                TITLE=html.escape(f'{label}: {term} :: Entre Bytes', quote=True),
                DESCRIPTION=html.escape(f'{desc} {term}.', quote=True),
                HEAD_EXTRA=head_extra(f"{SITE_URL}/{dirname}/{slug}.html", "website", f"{label}: {term}", f"{desc} {term}."),
                YEAR=str(datetime.now().year),
                ROOT="../",
                BODY=term_body,
            )
            (OUT_DIR / dirname / f"{slug}.html").write_text(term_html_out, encoding="utf-8")

    # ---------- feed.xml + sitemap.xml ----------
    (OUT_DIR / "feed.xml").write_text(build_rss(posts), encoding="utf-8")
    (OUT_DIR / "sitemap.xml").write_text(build_sitemap(posts, tag_map, category_map), encoding="utf-8")

    # ---------- 404.html (GitHub Pages serve este arquivo em URLs inexistentes) ----------
    # ROOT="/" porque a página é servida em qualquer caminho.
    not_found_body = '''    <section class="notfound" aria-labelledby="notfound-title">
      <div class="notfound-copy">
        <p class="notfound-bubble"><b>Ops...</b> Parece que você se perdeu por aqui.</p>
        <p class="notfound-code" data-text="404">404</p>
        <h1 id="notfound-title">Página <b>não encontrada</b></h1>
        <p class="notfound-text">A página que você está procurando pode ter sido removida, renomeada ou nunca existido.</p>
        <p class="notfound-actions">
          <a class="btn" href="/index.html"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3 11 9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/></svg>Voltar para o início</a>
          <a class="btn btn-ghost" href="/arquivo.html"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/></svg>Explorar o site</a>
        </p>
        <p class="colophon">Ou <a href="/index.html#busca">busque um post</a> pelo título ou pela tag.</p>
      </div>
      <div class="notfound-art">
        <picture>
          <source type="image/webp" srcset="/assets/web/Bytes-404-320.webp 320w, /assets/web/Bytes-404-640.webp 640w, /assets/web/Bytes-404-1060.webp 1060w" sizes="(min-width: 860px) 54vw, 100vw">
          <img src="/assets/Bytes-404.png" alt="Bytes, a fursona do autor, de capuz preto e amarelo e fones de ouvido, sentado com o rosto apoiado na mão, entediado" width="1060" height="805" decoding="async">
        </picture>
      </div>
      <picture class="notfound-mini">
        <source type="image/webp" srcset="/assets/web/Bytes-404-mini-320.webp">
        <img src="/assets/Bytes-404-mini.png" alt="" width="426" height="172" loading="lazy" decoding="async">
      </picture>
      <div class="notfound-ground" aria-hidden="true"></div>
    </section>'''
    (OUT_DIR / "404.html").write_text(render(
        TEMPLATE,
        TITLE="404: página não encontrada :: Entre Bytes",
        DESCRIPTION="Página não encontrada.",
        HEAD_EXTRA='<meta name="robots" content="noindex">',
        YEAR=str(datetime.now().year),
        ROOT="/",
        BODY=not_found_body,
    ), encoding="utf-8")

    # ---------- robots.txt ----------
    # Os fragmentos 18+ são públicos por design (ver README); isto só os tira da
    # indexação dos buscadores, não é controle de acesso.
    (OUT_DIR / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nDisallow: /restricted/\n\n"
        f"Sitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")

    copy_public_files()

    print(f"OK: {len(posts)} posts, {len(tag_map)} tags, {len(category_map)} categorias, index.html, sobre.html, termos.html, privacidade.html, "
          f"artes.html, wallpapers.html, arquivo.html, {len(tag_map)} páginas de tag, {len(category_map)} páginas de categoria, feed.xml e sitemap.xml gerados.")

if __name__ == "__main__":
    main()
