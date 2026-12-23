#!/usr/bin/env python3
"""Sincroniza e publica o Painel do Matheus sem edição manual do dados.json.

Fontes automáticas:
- registros locais das rotinas (data/hora da última conferência);
- dados públicos locais do Emprego no Brasil e dos Encartes;
- arquivos reais do vídeo educativo em produção;
- tarefas/etapas já registradas em dados.json (aprovações continuam humanas).

Se o conteúdo mudar, publica no GitHub e confere o Pages ao vivo por MD5.
Se nada mudar, não cria commit.
"""
import argparse
import base64
import copy
import fcntl
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Sao_Paulo")
BASE = Path(__file__).resolve().parent
HOME = Path.home()
DADOS = BASE / "dados.json"
ESTADO = HOME / "workspace/goals/painel-de-acompanhamento-do-matheus/hidden_files/sincronizacao.json"
REPO = "matheusfs92/painel-acompanhamento-matheus"
SITE = "https://matheusfs92.github.io/painel-acompanhamento-matheus"
ARQUIVOS_PUBLICOS = [
    "dados.json", "index.html", "README.md", "llms.txt",
    "atualizar.py", "sincronizar_publicar.py",
]

# título da rotina -> (registro local, horários diários ou semanais)
ROTINAS = {
    "Varredura de empresas fechando e demitindo": (
        "workspace/goals/varredura-empresas-fechando/hidden_files/empresas.md",
        [(None, 10, 48)],
    ),
    "Encartes de supermercado — verificação diária": (
        "workspace/goals/encartes-e-pre-os-de-mercados-em-s-o-leopoldo/hidden_files/vigia-2026-12-23.md",
        [(None, 10, 11)],
    ),
    "Resumo diário do Gmail": (
        "workspace/goals/resumo-di-rio-do-gmail/hidden_files/last_summary.md",
        [(None, 7, 44)],
    ),
    "Curtidas do X, Facebook e TikTok": (
        "workspace/goals/curtidas-do-x/hidden_files/curtidas.md",
        [(None, 10, 11)],
    ),
    "Comentários nas tuas publicações": (
        "workspace/goals/coment-rios-nas-publica-es-do-matheus/hidden_files/comentarios.md",
        [(None, 19, 51)],
    ),
    "X para Facebook": (
        "workspace/goals/x-para-facebook-autom-tico/hidden_files/last_x_post.md",
        [(None, 9, 24), (None, 17, 38)],
    ),
    "Corte silencioso por IA": (
        "workspace/goals/varredura-empresas-fechando/hidden_files/corte-silencioso-2026-12-23.md",
        [(None, 9, 40)],
    ),
    "Novo CAGED": (
        "workspace/goals/acompanhamento-do-novo-caged/hidden_files/last_caged.md",
        [(None, 9, 15)],
    ),
    "Cursos gratuitos de ofício manual de manhã": (
        "workspace/goals/cursos-gratuitos-de-of-cio-manual-em-s-o-leopoldo/hidden_files/avisados.md",
        [(0, 9, 15)],  # segunda
    ),
    "Leilões de imóveis sem lance": (
        "workspace/vigia-leiloes-imoveis/historico.json",
        [(0, 10, 48)],  # segunda
    ),
}


def agora():
    return datetime.now(TZ)


def fmt_data_hora(dt):
    return dt.astimezone(TZ).strftime("%d/%m/%Y %H:%M")


def fmt_curta(dt):
    return dt.astimezone(TZ).strftime("%d/%m %H:%M")


def proxima_ocorrencia(agora_dt, horarios):
    candidatos = []
    for dias in range(0, 9):
        dia = (agora_dt + timedelta(days=dias)).date()
        for weekday, hora, minuto in horarios:
            if weekday is not None and dia.weekday() != weekday:
                continue
            candidato = datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=TZ)
            if candidato > agora_dt:
                candidatos.append(candidato)
    return min(candidatos) if candidatos else None


def carregar_json(caminho, padrao=None):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(padrao)


def salvar_atomico(caminho, texto):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(caminho.suffix + ".tmp")
    temporario.write_text(texto, encoding="utf-8")
    os.replace(temporario, caminho)


def sem_carimbos(dados):
    copia = copy.deepcopy(dados)
    copia.pop("atualizado_em", None)
    if isinstance(copia.get("automacao"), dict):
        copia["automacao"].pop("ultima_sincronizacao", None)
    # A rotina do próprio painel muda a cada sincronização; não deve, sozinha,
    # gerar commit novo a cada 5 minutos.
    for rotina in copia.get("rotinas", []):
        if rotina.get("titulo") == "Painel automático":
            rotina.pop("ultima", None)
            rotina.pop("proxima", None)
    return copia


def validar_privacidade(dados):
    texto = json.dumps(dados, ensure_ascii=False)
    proibidos = [
        (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "e-mail"),
        (r"R\$\s*\d", "valor em reais"),
        (r"(?i)(senha|password|token|api[_ -]?key)\s*[:=]\s*\S+", "credencial"),
    ]
    for padrao, nome in proibidos:
        if re.search(padrao, texto):
            raise SystemExit(f"Publicação barrada: painel público contém {nome}.")


def garantir_automacao(dados):
    dados["automacao"] = {
        "ativa": True,
        "intervalo_conferencia_minutos": 5,
        "ultima_sincronizacao": agora().isoformat(timespec="seconds"),
        "como_funciona": (
            "Um vigia confere as fontes a cada 5 minutos. Se tarefa, rotina ou "
            "arquivo mudar, o painel sincroniza, publica no GitHub e confere ao vivo. "
            "A página aberta busca dados novos a cada 30 segundos."
        ),
    }

    if not any(r.get("titulo") == "Painel automático" for r in dados["rotinas"]):
        dados["rotinas"].insert(0, {
            "titulo": "Painel automático",
            "status": "ativa, a cada 5 minutos",
            "detalhe": (
                "Vigia tarefas, rotinas e arquivos. Mudou alguma fonte, ele atualiza "
                "este painel, publica e confere ao vivo sem edição manual."
            ),
            "ultima": fmt_data_hora(agora()),
            "proxima": "em até 5 minutos",
        })
    else:
        for rotina in dados["rotinas"]:
            if rotina.get("titulo") == "Painel automático":
                rotina["status"] = "ativa, a cada 5 minutos"
                rotina["ultima"] = fmt_data_hora(agora())
                rotina["proxima"] = "em até 5 minutos"

    if not any(t.get("id") == "painel-automatico" for t in dados["tarefas"]):
        tarefa = {
            "id": "painel-automatico",
            "categoria": "agora",
            "titulo": "Painel atualizando sozinho",
            "descricao": (
                "Tarefas e rotinas entram aqui sem tu precisar pedir atualização manual. "
                "O vigia confere as fontes a cada 5 minutos e publica só quando algo muda."
            ),
            "etapas": [
                {"texto": "Ligar tarefas e rotinas às fontes reais", "feita": True},
                {"texto": "Criar vigia automático de 5 em 5 minutos", "feita": True},
                {"texto": "Publicar só quando mudar e conferir ao vivo", "feita": True},
                {"texto": "Manter aprovações e dados privados fora da automação", "feita": True},
            ],
            "link": SITE + "/",
            "link_texto": "Abrir painel",
            "proximo_passo": "Só acompanhar: mudou a fonte, o painel muda junto",
            "status": "automático, conferindo a cada 5 minutos",
        }
        # Depois do vídeo atual, para não roubar o cartão "tarefa atual".
        pos = next((i + 1 for i, t in enumerate(dados["tarefas"])
                    if t.get("id") == "video-educativo-2027"), 1)
        dados["tarefas"].insert(pos, tarefa)


def atualizar_rotinas(dados):
    agora_dt = agora()
    for rotina in dados["rotinas"]:
        titulo = rotina.get("titulo")
        if titulo not in ROTINAS:
            continue
        relativo, horarios = ROTINAS[titulo]
        fonte = HOME / relativo
        if titulo == "Encartes de supermercado — verificação diária":
            # Registro mais novo da vigia (vigia-AAAA-MM-DD.md), não um dia fixo.
            registros = sorted(fonte.parent.glob("vigia-*.md"))
            if registros:
                fonte = registros[-1]
        if fonte.exists():
            mtime = datetime.fromtimestamp(fonte.stat().st_mtime, TZ)
            rotina["ultima"] = fmt_data_hora(mtime)
        proxima = proxima_ocorrencia(agora_dt, horarios)
        if proxima:
            rotina["proxima"] = fmt_curta(proxima)

    emprego = carregar_json(HOME / "workspace/site-emprego/dados.json", {})
    if emprego:
        total = emprego.get("total_empresas")
        vagas = emprego.get("vagas_afetadas_aprox")
        estabelecimentos = (emprego.get("estabelecimentos_fechados") or {}).get("total")
        if total and vagas:
            vagas_fmt = f"{int(vagas):,}".replace(",", ".")
            detalhe = f"{total} empresas, cerca de {vagas_fmt} vagas afetadas"
            if estabelecimentos:
                detalhe += f", {estabelecimentos} estabelecimentos separados"
            detalhe += ". Angel Services e calçados só em monitoramento."
            for rotina in dados["rotinas"]:
                if rotina.get("titulo") == "Varredura de empresas fechando e demitindo":
                    rotina["detalhe"] = detalhe

    encartes = carregar_json(
        HOME / "workspace/fabrica-de-scripts/encartes-mercados/api/index.json", {})
    contagens = encartes.get("contagens") or {}
    for rotina in dados["rotinas"]:
        if rotina.get("titulo") != "Encartes de supermercado — verificação diária":
            continue
        if contagens:
            rotina["detalhe"] = (
                f"Coletor automático às 23:30, 04:30 e 09:00; Muse confere fontes "
                f"e site todo dia por volta das 10:11 e completa o que o script não pega. "
                f"Hoje no site: {contagens.get('encartes', '?')} encartes, "
                f"{contagens.get('copias_salvas', '?')} cópias guardadas e "
                f"{contagens.get('precos', '?')} preços. Encarte vencido nunca é apagado."
            )
        coletor = proxima_ocorrencia(agora_dt, [(None, 23, 30), (None, 4, 30), (None, 9, 0)])
        conferencia = proxima_ocorrencia(agora_dt, [(None, 10, 11)])
        if coletor and conferencia:
            rotina["proxima"] = (
                f"coletor {fmt_curta(coletor)}; conferência {fmt_curta(conferencia)}"
            )
        rotina["link"] = (
            "https://matheusfs92.github.io/fabrica-de-scripts/"
            "encartes-mercados.html?v=20261223vigia3"
        )
        rotina["link_texto"] = "Abrir encartes de hoje"


def existe_com_tamanho(padrao):
    return any(p.is_file() and p.stat().st_size > 0 for p in HOME.glob(padrao))


def atualizar_video(dados):
    tarefa = next((t for t in dados["tarefas"] if t.get("id") == "video-educativo-2027"), None)
    if not tarefa:
        return

    base_v2 = HOME / "workspace/projecao-2027-empresas/video-educativo-v2"
    roteiro = base_v2 / "roteiro-narracao-horizontal.txt"
    if not roteiro.exists():
        return
    texto_roteiro = roteiro.read_text(encoding="utf-8", errors="ignore").lower()

    horizontal = base_v2 / "video-horizontal-projecao-2027.mp4"
    horizontal_tmp = base_v2 / "video-horizontal-tmp.mp4"
    # O horizontal bruto pode existir enquanto a versão final ainda comprime.
    # Só conta como pronto quando o arquivo final está em tamanho entregável
    # e não há temporário de compressão em andamento.
    horizontal_pronto = (
        horizontal.is_file()
        and 0 < horizontal.stat().st_size < 100_000_000
        and not horizontal_tmp.exists()
    )
    conferido = (base_v2 / "LEIA-ME.md").exists() or (
        base_v2 / "trabalho/verificacao/conferido.txt"
    ).exists()
    entregue = (base_v2 / "entregue.txt").exists()
    publicacao = carregar_json(base_v2 / "publicacao-estado.json", {}) or {}
    autorizada = bool(publicacao.get("autorizada")) or entregue
    legendas = [
        base_v2 / "legendas/youtube-titulo-descricao.txt",
        base_v2 / "legendas/facebook.txt",
        base_v2 / "legendas/instagram.txt",
        base_v2 / "legendas/x.txt",
        base_v2 / "legendas/tiktok-kwai.txt",
    ]
    textos_prontos = bool(publicacao.get("textos_chamativos_com_link_emprego")) or (
        all(p.is_file() and p.stat().st_size > 0 for p in legendas)
        and all(
            "https://matheusfs92.github.io/emprego-no-brasil/" in
            p.read_text(encoding="utf-8", errors="ignore")
            for p in legendas
        )
    )
    # Um registro de publicação com os links reais também avança as etapas,
    # mesmo se quem publicou esquecer de atualizar o JSON de estado.
    registro_publicacao = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in base_v2.glob("publicacao*.md")
        if p.is_file()
    )
    links_estado = json.dumps(publicacao.get("links") or {}, ensure_ascii=False)
    evidencia_links = registro_publicacao + "\n" + links_estado
    redes = {
        "youtube": bool(publicacao.get("youtube")) or bool(re.search(
            r"(?:youtube\.com/(?:watch\?v=|shorts/)|youtu\.be/)",
            evidencia_links, re.I)),
        "facebook": bool(publicacao.get("facebook")) or bool(re.search(
            r"facebook\.com/.+/(?:posts|reel|videos)/", evidencia_links, re.I)),
        "instagram": bool(publicacao.get("instagram")) or bool(re.search(
            r"instagram\.com/(?:p|reel)/", evidencia_links, re.I)),
        "x": bool(publicacao.get("x")) or bool(re.search(
            r"(?:x|twitter)\.com/matheusfs1992/status/", evidencia_links, re.I)),
    }
    tiktok_kwai_entregue = bool(publicacao.get("tiktok_kwai_entregue"))
    links_conferidos = bool(publicacao.get("links_conferidos"))
    etapas_antigas = {
        e.get("texto"): bool(e.get("feita")) for e in tarefa.get("etapas", [])
    }

    sinais = [
        "abre empresa também" in texto_roteiro,
        "quatro milhões" in texto_roteiro and "rotatividade" in texto_roteiro,
        "cnpj aberto não é vaga criada" in texto_roteiro,
        existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/trabalho/paineis-h/*.png")
        and existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/trabalho/paineis-v/*.png"),
        existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/trabalho/audio-h/narracao.wav")
        and existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/trabalho/audio-v/narracao.wav")
        and existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/trabalho/personagem-h.mp4")
        and existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/trabalho/personagem-v.mp4"),
        horizontal_pronto,
        existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/video-vertical-projecao-2027.mp4")
        and existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/capa-horizontal-projecao-2027.jpg")
        and existe_com_tamanho(
            "workspace/projecao-2027-empresas/video-educativo-v2/capa-vertical-projecao-2027.jpg"),
        conferido,
        entregue or autorizada,
        textos_prontos,
        redes["youtube"],
        redes["facebook"],
        redes["instagram"],
        redes["x"],
        tiktok_kwai_entregue,
        links_conferidos,
    ]
    if conferido:
        # A conferência visual pode terminar enquanto o horizontal ainda
        # comprime para entrega; ela não prova a etapa 6.
        for indice in (0, 1, 2, 3, 4, 6, 7):
            sinais[indice] = True
    if autorizada:
        # Ele viu a versão nova e autorizou publicar: produção e entrega
        # estão encerradas; o que falta é a publicação em cada rede.
        for indice in range(9):
            sinais[indice] = True

    textos_etapas = [
        "Incluir a objeção “empresas também abrem”",
        "Incluir abertura, fechamento, saldo do Caged e rotatividade",
        "Explicar para leigos: CNPJ aberto não é vaga criada",
        "Refazer telas grandes e legíveis",
        "Regravar narração com apresentador animado",
        "Montar e comprimir o vídeo horizontal novo",
        "Montar vertical novo e capas obrigatórias",
        "Conferir quadros e telas no tamanho de celular",
        "Entregar para tu ver e tu aprovar publicar em todas as redes",
        "Preparar textos chamativos com o link do site de emprego",
        "Publicar no YouTube com capa, título e descrição",
        "Publicar no Facebook",
        "Publicar no Instagram",
        "Publicar no X",
        "Entregar vertical e legenda para tu postar no TikTok e Kwai",
        "Conferir os links e entregar o resumo das publicações",
    ]
    # Etapa já marcada feita no painel nunca volta atrás numa sincronização.
    sinais = [
        feita or etapas_antigas.get(texto, False)
        for texto, feita in zip(textos_etapas, sinais)
    ]

    # Botões clicáveis das publicações. O link vem do estado ou do registro
    # em Markdown; rede sem link confirmado não ganha botão nem é dada como
    # publicada só porque a tentativa começou.
    links_brutos = publicacao.get("links") or {}
    padroes_links = {
        "youtube": r"https?://(?:www\.)?(?:youtube\.com/(?:watch\?v=|shorts/)|youtu\.be/)[A-Za-z0-9_-]+",
        "facebook": r"https?://(?:www\.)?facebook\.com/(?:reel|[^/\s]+/(?:posts|videos))/[^\s)]+",
        "instagram": r"https?://(?:www\.)?instagram\.com/(?:p|reel)/[A-Za-z0-9_-]+/?",
        "x": r"https?://(?:www\.)?(?:x|twitter)\.com/matheusfs1992/status/\d+",
    }
    rotulos_links = {
        "youtube": "Abrir YouTube",
        "facebook": "Abrir Facebook",
        "instagram": "Abrir Instagram",
        "x": "Abrir X",
    }
    links_publicacao = []
    for chave in ("youtube", "facebook", "instagram", "x"):
        url = links_brutos.get(chave)
        if not (isinstance(url, str) and re.fullmatch(padroes_links[chave], url, re.I)):
            achado = re.search(padroes_links[chave], evidencia_links, re.I)
            url = achado.group(0) if achado else None
        if url:
            links_publicacao.append({"texto": rotulos_links[chave], "url": url})
    links_publicacao.append({
        "texto": "Abrir site de emprego",
        "url": "https://matheusfs92.github.io/emprego-no-brasil/",
    })

    nomes_redes = ["YouTube", "Facebook", "Instagram", "X"]
    publicadas = [nome for nome, feita in zip(nomes_redes, sinais[10:14]) if feita]
    pendentes_redes = [nome for nome, feita in zip(nomes_redes, sinais[10:14]) if not feita]
    if publicadas and pendentes_redes:
        resumo_publicacao = (
            " Já publicado: " + ", ".join(publicadas) +
            ". Ainda falta: " + ", ".join(pendentes_redes) + "."
        )
    elif publicadas:
        resumo_publicacao = " Já publicado: " + ", ".join(publicadas) + "."
    else:
        resumo_publicacao = ""

    tarefa.update({
        "titulo": (
            "Publicar vídeo educativo 2027 em todas as redes"
            if autorizada else
            "Refazer vídeo educativo 2027: empresas abrindo e fechando"
        ),
        "descricao": (
            "Tu viste a versão nova e autorizaste publicar em todas as redes, "
            "inclusive YouTube, com texto chamativo e o link do site de emprego. "
            "O vídeo responde à objeção “umas fecham, outras abrem”: CNPJ aberto "
            "não é vaga criada, saldo do Caged encolhendo e explicação simples "
            "para leigos, mantendo moradores de rua e Bolsa Família." +
            resumo_publicacao
            if autorizada else
            "Versão nova do vídeo de emprego e economia respondendo à objeção "
            "“umas fecham, outras abrem”: abertura e fechamento de empresas, "
            "MEI sem funcionário, saldo e rotatividade do Caged e explicação "
            "simples para leigos, mantendo moradores de rua e Bolsa Família. "
            "Publicação só depois de tu ver e aprovar."
        ),
        "etapas": [
            {"texto": texto, "feita": feita}
            for texto, feita in zip(textos_etapas, sinais)
        ],
        "link": "https://matheusfs92.github.io/emprego-no-brasil/",
        "link_texto": "Abrir site de emprego",
        "links": links_publicacao,
    })

    if all(sinais):
        tarefa["categoria"] = "concluido"
        tarefa["status"] = "publicado e conferido em todas as redes"
        tarefa["proximo_passo"] = "Acompanhar comentários e alcance"
    elif autorizada:
        pendentes = [
            nome for nome, feita in zip(
                ["YouTube", "Facebook", "Instagram", "X"], sinais[10:14])
            if not feita
        ]
        tarefa["categoria"] = "agora"
        if publicadas and pendentes:
            tarefa["status"] = (
                ", ".join(publicadas) + " publicados; falta " + ", ".join(pendentes)
            )
        elif publicadas:
            tarefa["status"] = "publicado nas redes; conferindo os links"
        else:
            tarefa["status"] = "publicando nas redes sociais agora"
        proximos = []
        if pendentes:
            proximos.append("publicar no " + ", ".join(pendentes))
        if not sinais[14]:
            proximos.append("entregar vertical e legenda do TikTok/Kwai")
        if not sinais[15]:
            proximos.append("conferir os links")
        proximo = "; ".join(proximos)
        tarefa["proximo_passo"] = proximo[:1].upper() + proximo[1:]
    elif all(sinais[:9]):
        tarefa["categoria"] = "aguardando"
        tarefa["status"] = "versão nova pronta para tu ver e aprovar"
        tarefa["proximo_passo"] = "Tu ver o vídeo refeito e decidir a publicação"
    elif sinais[7] and sinais[5] and sinais[6]:
        tarefa["categoria"] = "agora"
        tarefa["status"] = "versão nova conferida, entregando para tu ver"
        tarefa["proximo_passo"] = "Entregar horizontal, vertical e capas"
    elif sinais[7]:
        tarefa["categoria"] = "agora"
        tarefa["status"] = "versão nova conferida, comprimindo o horizontal"
        tarefa["proximo_passo"] = "Terminar a compressão e entregar para tu ver"
    elif sinais[5] and sinais[6]:
        tarefa["categoria"] = "agora"
        tarefa["status"] = "refazendo: horizontal e vertical prontos, conferindo telas"
        tarefa["proximo_passo"] = "Conferir quadros no celular e entregar para tu ver"
    elif sinais[3] or sinais[4] or sinais[6]:
        tarefa["categoria"] = "agora"
        tarefa["status"] = "refazendo o vídeo agora"
        tarefa["proximo_passo"] = (
            "Terminar e comprimir o horizontal, conferir as telas e entregar"
        )
    else:
        tarefa["categoria"] = "agora"
        tarefa["status"] = "refazendo roteiro com a objeção das empresas que abrem"
        tarefa["proximo_passo"] = "Fechar dados e explicação simples para leigos"


def registrar_concluidos(dados, estado):
    anteriores = estado.get("categorias", {})
    hoje = agora().strftime("%d/%m/%Y")
    titulos_hoje = {c.get("titulo") for c in dados["concluidos"] if c.get("data") == hoje}
    for tarefa in dados["tarefas"]:
        if (tarefa.get("categoria") == "concluido"
                and anteriores.get(tarefa.get("id")) not in (None, "concluido")
                and tarefa.get("titulo") not in titulos_hoje):
            dados["concluidos"].insert(0, {
                "data": hoje,
                "titulo": tarefa["titulo"],
                "detalhe": tarefa.get("descricao", "Concluído e conferido."),
            })
    estado["categorias"] = {t["id"]: t.get("categoria") for t in dados["tarefas"]}


def sincronizar():
    estado = carregar_json(ESTADO, {}) or {}
    for _ in range(3):
        mtime_antes = DADOS.stat().st_mtime_ns
        dados = json.loads(DADOS.read_text(encoding="utf-8"))
        original = copy.deepcopy(dados)
        garantir_automacao(dados)
        atualizar_rotinas(dados)
        atualizar_video(dados)
        registrar_concluidos(dados, estado)
        validar_privacidade(dados)
        mudou = sem_carimbos(dados) != sem_carimbos(original)
        if mudou:
            dados["atualizado_em"] = agora().isoformat(timespec="seconds")
        if DADOS.stat().st_mtime_ns != mtime_antes:
            continue  # outra tarefa mexeu no meio; relê e mescla de novo
        # Só grava quando o conteúdo muda. Gravar carimbo a cada conferência
        # faria o vigia acordar de novo para sempre.
        if mudou:
            salvar_atomico(DADOS, json.dumps(dados, ensure_ascii=False, indent=2) + "\n")
        estado["ultima_sincronizacao"] = agora().isoformat(timespec="seconds")
        salvar_atomico(ESTADO, json.dumps(estado, ensure_ascii=False, indent=2) + "\n")
        return mudou, dados
    raise SystemExit("dados.json mudou durante a sincronização três vezes; tentar de novo.")


def md5_bytes(conteudo):
    return hashlib.md5(conteudo).hexdigest()


def baixar(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "painel-matheus-automatico"})
    with urllib.request.urlopen(pedido, timeout=30) as resposta:
        return resposta.read()


def publicar_e_conferir(instantaneo=None):
    sys.path.insert(0, str(HOME / "workspace/custom-connectors/custom.github/bin"))
    from github import call

    if instantaneo is None:
        instantaneo = {
            nome: (BASE / nome).read_bytes()
            for nome in ARQUIVOS_PUBLICOS if (BASE / nome).exists()
        }
    publicados = []
    for nome, conteudo_local in instantaneo.items():
        try:
            conteudo_vivo = baixar(f"{SITE}/{nome}?v={int(time.time())}")
        except Exception:
            conteudo_vivo = b""
        if md5_bytes(conteudo_local) == md5_bytes(conteudo_vivo):
            continue
        status, atual = call("GET", f"/repos/{REPO}/contents/{nome}")
        corpo = {
            "message": f"Atualiza {nome} automaticamente pelo painel",
            "content": base64.b64encode(conteudo_local).decode(),
        }
        if status == 200 and isinstance(atual, dict) and atual.get("sha"):
            corpo["sha"] = atual["sha"]
        status, resposta = call("PUT", f"/repos/{REPO}/contents/{nome}", corpo)
        if status not in (200, 201):
            raise SystemExit(f"GitHub recusou {nome}: HTTP {status} {str(resposta)[:300]}")
        publicados.append(nome)

    # GitHub Pages pode levar alguns segundos para propagar.
    pendentes = []
    for tentativa in range(18):
        pendentes = []
        for nome, conteudo_local in instantaneo.items():
            try:
                vivo = baixar(f"{SITE}/{nome}?v={int(time.time())}-{tentativa}")
            except Exception:
                vivo = b""
            # Compara com o instantâneo publicado, não com o arquivo local:
            # outra tarefa pode mudar o local durante a propagação do Pages.
            if md5_bytes(conteudo_local) != md5_bytes(vivo):
                pendentes.append(nome)
        if not pendentes:
            break
        time.sleep(10)
    if pendentes:
        raise SystemExit("Publicado, mas Pages ainda não propagou: " + ", ".join(pendentes))
    return publicados


def main():
    parser = argparse.ArgumentParser(description="Sincroniza e publica o Painel do Matheus")
    parser.add_argument("--sem-publicar", action="store_true", help="só sincroniza dados.json")
    parser.add_argument("--verificar", action="store_true", help="sincroniza, publica se preciso e confere ao vivo")
    args = parser.parse_args()

    BASE.mkdir(parents=True, exist_ok=True)
    with open(BASE / ".sincronizar.lock", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        mudou, dados = sincronizar()
        instantaneo = {
            nome: (BASE / nome).read_bytes()
            for nome in ARQUIVOS_PUBLICOS if (BASE / nome).exists()
        }
        publicados = []
        if not args.sem_publicar:
            publicados = publicar_e_conferir(instantaneo)
        agora_tarefas = [t for t in dados["tarefas"] if t.get("categoria") == "agora"]
        print(json.dumps({
            "mudou": mudou,
            "publicados": publicados,
            "atualizado_em": dados.get("atualizado_em"),
            "tarefas_agora": [t["titulo"] for t in agora_tarefas],
            "rotinas": len(dados["rotinas"]),
            "site": SITE + "/?v=" + agora().strftime("%Y%m%d%H%M"),
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
