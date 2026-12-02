ortografia-antiga() {
    local tmp="" py="" ia=0
    local -a arquivos=()

    while (($#)); do
        case "$1" in
            --ia|--json|--detectar) ia=1 ;;
            -h|--ajuda)
                cat <<'AJUDA'
Uso: ortografia-antiga [--ia|--detectar|--json] [arquivo...]
  --ia, --detectar, --json
                    detecta grafias anteriores ao AO90 e caracteres suspeitos
                    com saída JSON Lines, sem Hunspell ou dependências externas.
  Sem arquivo, lê a entrada padrão.
  A ferramenta não corrige nem modifica os arquivos. Requer Python 3.
AJUDA
                return 0 ;;
            --) shift; arquivos+=("$@"); break ;;
            *) arquivos+=("$1") ;;
        esac
        shift
    done

    # type -P ignora funções/aliases do shell (ex.: wrappers lazy do pyenv).
    local py3
    py3="$(type -P python3)" || {
        printf 'Erro: Python 3 não está instalado.\n' >&2
        return 1
    }

    # Sem arquivos informados, recebe o texto pela entrada padrão.
    if [[ ${#arquivos[@]} -eq 0 ]]; then
        tmp="$(mktemp)"
        cat > "$tmp"
        arquivos=("$tmp")
    fi

    trap '[[ -n "$tmp" ]] && rm -f "$tmp"; trap - RETURN' RETURN

    # Script Python: modo "detectar" (grafias anteriores ao Acordo) e
    # modo "mascarar" (cópia só com prosa, mesmas linhas).
    read -r -d '' py <<'PY' || true
import json
import re
import sys
import unicodedata
from pathlib import Path

# Perfil brasileiro anterior ao AO90 (base histórica: ortografia brasileira
# consolidada após a reforma de 1971). Formato: forma AO90:forma anterior.
# Fonte única da detecção.
# Não incluir formas já abolidas no Brasil em 1971 (pára, pêlo etc.) nem
# variantes luso-brasileiras facultativas sem uma regra brasileira inequívoca.
PARES = """
ideia:idéia ideias:idéias assembleia:assembléia assembleias:assembléias
plateia:platéia plateias:platéias geleia:geléia geleias:geléias
epopeia:epopéia epopeias:epopéias odisseia:odisséia odisseias:odisséias
estreia:estréia estreias:estréias estreiam:estréiam europeia:européia europeias:européias
colmeia:colméia colmeias:colméias diarreia:diarréia diarreias:diarréias
Coreia:Coréia
heroico:heróico heroica:heróica heroicos:heróicos heroicas:heróicas
joia:jóia joias:jóias boia:bóia boias:bóias jiboia:jibóia jiboias:jibóias
paranoia:paranóia paranoias:paranóias paranoico:paranóico
paranoica:paranóica paranoicos:paranóicos paranoicas:paranóicas
asteroide:asteróide asteroides:asteróides alcaloide:alcalóide
alcaloides:alcalóides androide:andróide androides:andróides
celuloide:celulóide apoio:apóio apoia:apóia apoiam:apóiam
voo:vôo voos:vôos enjoo:enjôo enjoos:enjôos zoo:zôo zoos:zôos
abençoo:abençôo perdoo:perdôo
creem:crêem deem:dêem leem:lêem veem:vêem preveem:prevêem
descreem:descrêem releem:relêem reveem:revêem proveem:provêem
feiura:feiúra feiuras:feiúras baiuca:baiúca baiucas:baiúcas
linguiça:lingüiça linguiças:lingüiças linguista:lingüista
linguistas:lingüistas linguística:lingüística linguístico:lingüístico
linguísticas:lingüísticas linguísticos:lingüísticos
frequente:freqüente frequentes:freqüentes frequência:freqüência
frequências:freqüências frequentar:freqüentar frequento:freqüento
sequência:seqüência sequências:seqüências sequestro:seqüestro
sequestros:seqüestros sequestrar:seqüestrar sequestrou:seqüestrou
consequência:conseqüência consequências:conseqüências
consequente:conseqüente consequentes:conseqüentes
tranquilo:tranqüilo tranquila:tranqüila tranquilos:tranqüilos
tranquilas:tranqüilas tranquilidade:tranqüilidade
cinquenta:cinqüenta equidade:eqüidade equino:eqüino equinos:eqüinos
delinquente:delinqüente delinquentes:delinqüentes unguento:ungüento
aguentar:agüentar aguento:agüento aguentou:agüentou
pinguim:pingüim pinguins:pingüins sagui:sagüi saguis:sagüis
bilíngue:bilíngüe bilíngues:bilíngües

antirreligioso:anti-religioso antirreligiosa:anti-religiosa
antirreligiosos:anti-religiosos antirreligiosas:anti-religiosas
antissocial:anti-social antissociais:anti-sociais
antissemitismo:anti-semitismo antissemita:anti-semita antissemitas:anti-semitas
contrarregra:contra-regra contrarregras:contra-regras
contrassenha:contra-senha contrassenhas:contra-senhas
infrassom:infra-som infrassons:infra-sons minissaia:mini-saia minissaias:mini-saias
coeducação:co-educação autoestrada:auto-estrada autoestradas:auto-estradas
autoaprendizagem:auto-aprendizagem autoaprendizagens:auto-aprendizagens
agroindustrial:agro-industrial agroindustriais:agro-industriais
aeroespacial:aero-espacial aeroespaciais:aero-espaciais
extraescolar:extra-escolar extraescolares:extra-escolares
"""
formas = dict(p.split(":") for p in PARES.split())
formas = {k.lower(): v for k, v in formas.items()}

padrao = re.compile(
    r"(?<!\w)(" + "|".join(map(re.escape, formas)) + r")(?!\w)",
    re.IGNORECASE
)

RE_CODIGO = re.compile(r"`[^`]*`")
RE_LIXO = re.compile(r"https?://\S+|\]\([^)\s]*|\[\[TOC\]\]|<[^>]+>")
RE_CHAVE = re.compile(r"^[A-Za-z_][\w-]*:")


def branquear(m):
    return " " * len(m.group(0))


def mascarar_linhas(linhas):
    """Esvazia o que não é prosa, preservando o número das linhas:
    chaves de front matter, blocos e trechos de código, URLs, alvos de
    links/imagens e tags HTML."""
    saida = []
    cerca = False
    fm = bool(linhas) and linhas[0].strip() == "---"
    for i, linha in enumerate(linhas):
        if fm:
            if i > 0 and linha.strip() == "---":
                fm = False
            elif i > 0:
                linha = RE_CHAVE.sub(branquear, linha)
            saida.append(linha)
            continue
        if linha.lstrip().startswith(("```", "~~~")):
            cerca = not cerca
            saida.append("")
            continue
        if cerca:
            saida.append("")
            continue
        linha = RE_CODIGO.sub(branquear, linha)
        linha = RE_LIXO.sub(branquear, linha)
        saida.append(linha)
    return saida


def preservar_caixa(original, substituta):
    if original.isupper():
        return substituta.upper()
    if original[:1].isupper():
        return substituta.capitalize()
    return substituta


def ler(nome):
    try:
        return Path(nome).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as erro:
        print(f"Não foi possível ler {nome}: {erro}", file=sys.stderr)
        return None


modo = sys.argv[1]

json_mode = modo == "detectar-json"
achou = False
for nome in sys.argv[2:]:
    linhas = ler(nome)
    if linhas is None:
        achou = True
        continue
    for numero, linha in enumerate(mascarar_linhas(linhas), 1):
        # Letras fora do Latin-1 e acentos combinantes (ex.: "ẽ" em "vocẽ").
        for tok in re.finditer(r"[\w\u0300-\u036f]+", linha):
            suspeito = next(
                (c for c in tok.group(0)
                 if (c.isalpha() and ord(c) > 0xFF)
                 or unicodedata.category(c) == "Mn"),
                None
            )
            if suspeito:
                if json_mode:
                    print(json.dumps({
                        "tipo": "caractere_suspeito",
                        "arquivo": nome,
                        "linha": numero,
                        "termo": tok.group(0),
                        "caractere": suspeito,
                        "unicode": f"U+{ord(suspeito):04X}"
                    }, ensure_ascii=False))
                else:
                    print(
                        f"{nome}:{numero}: caractere suspeito {suspeito!r} "
                        f"(U+{ord(suspeito):04X}) em '{tok.group(0)}'"
                    )
                achou = True
        for ocorrencia in padrao.finditer(linha):
            original = ocorrencia.group(0)
            antiga = preservar_caixa(original, formas[original.lower()])
            if json_mode:
                print(json.dumps({
                    "tipo": "grafia_anterior",
                    "arquivo": nome,
                    "linha": numero,
                    "forma_atual": original,
                    "forma_anterior": antiga
                }, ensure_ascii=False))
            else:
                print(
                    f"{nome}:{numero}: {original} -> {antiga} "
                    f"(grafia anterior ao Acordo)"
                )
            achou = True
sys.exit(1 if achou else 0)
PY

    # Único modo: saída estruturada para consumo por agentes de IA.
    "$py3" -c "$py" detectar-json "${arquivos[@]}"
}
