#!/usr/bin/env python3
"""Coleta de preços para dados.json.

- CEPEA/Esalq (cepea.org.br): indicadores diários de açúcar, soja, milho,
  algodão, café e laranja para indústria. Lê a primeira linha (dia mais
  recente) das tabelas "imagenet-indicadorN" de cada página.
- Agrolink (agrolink.com.br/cotacoes): cotações de praça do cacau (Bahia) e da
  lima ácida tahiti (SP), dia mais recente da lista.

Cana (ATR Consecana, área restrita) e borracha (IEA-SP, mensal) não têm fonte
aberta para leitura automática e continuam editadas à mão.

Se uma fonte falhar ou mudar de formato, o preço anterior fica como está e o
problema vai para automatico.mensagens. Usa só a biblioteca padrão do Python.
"""
import html as html_mod
import re
import statistics
import time
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
LIBRA_KG = 0.453597
LICENCA = "Licença de uso de dados: CEPEA (CC BY-NC 4.0)"


def baixar(url, tentativas=3):
    ultimo = None
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9",
                "Accept": "text/html,application/xhtml+xml"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError) as e:
            ultimo = e
            time.sleep(4 * (i + 1))
    raise RuntimeError(f"{url}: {ultimo}")


def num_br(s):
    s = s.strip().replace(".", "").replace(",", ".")
    return float(s)


def texto(fragmento):
    t = re.sub(r"<[^>]+>", " ", fragmento)
    return re.sub(r"\s+", " ", html_mod.unescape(t)).strip()


def data_br(s):
    """dd/mm/aaaa ou dd/mm/aa -> dd/mm/aaaa"""
    d, m, a = s.split("/")
    if len(a) == 2:
        a = "20" + a
    return f"{int(d):02d}/{int(m):02d}/{a}"


def ordem(data):
    d, m, a = data.split("/")
    return (int(a), int(m), int(d))


# ---------------------------------------------------------------- CEPEA

def cepea_tabela(pagina, n):
    """Linhas (data, valor) da tabela imagenet-indicadorN, mais recente primeiro."""
    m = re.search(r'<table[^>]*id="imagenet-indicador%d"[^>]*>(.*?)</table>' % n, pagina, re.S | re.I)
    if not m:
        raise ValueError(f"tabela imagenet-indicador{n} não encontrada")
    linhas = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S | re.I):
        tds = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(tds) >= 2 and re.fullmatch(r"\d{2}/\d{2}/\d{4}", tds[0]):
            try:
                v = num_br(tds[1])
            except ValueError:
                continue
            if v > 0:
                linhas.append((tds[0], v))
    if not linhas:
        raise ValueError(f"tabela imagenet-indicador{n} sem valores")
    return linhas


# (cultura, página, tabela principal, rótulo, alternativas [(tabela, rótulo)], conversão, kg por unidade)
CEPEA = [
    ("acucar", "acucar", 1, "Indicador CEPEA açúcar cristal, São Paulo",
     [(2, "Indicador CEPEA açúcar cristal, Santos (FOB)")], 1.0, 50),
    ("soja", "soja", 1, "Indicador CEPEA Paranaguá",
     [(2, "Indicador CEPEA Paraná (interior)")], 1.0, 60),
    ("milho", "milho", 1, "Indicador do milho ESALQ/B3 (Campinas-SP)", [], 1.0, 60),
    ("algodao", "algodao", 1, "Indicador CEPEA/ESALQ da pluma, pagamento em 8 dias",
     [], 0.01, LIBRA_KG),
    ("cafe", "cafe", 1, "Indicador CEPEA arábica, São Paulo",
     [(2, "Robusta CEPEA (ES)")], 1.0, 60),
    ("laranja", "citros", 1, "Indicador CEPEA laranja para indústria (SP), a prazo",
     [(2, "Laranja pera in natura CEPEA, na árvore")], 1.0, 40.8),
]

METODO_CEPEA = {
    "acucar": "Preço diário do açúcar cristal branco posto em São Paulo, saca de 50 kg, com ICMS (7%). Lido automaticamente no site do CEPEA.",
    "soja": "Preço diário da soja posta no porto de Paranaguá (PR), saca de 60 kg. Lido automaticamente no site do CEPEA.",
    "milho": "Indicador ESALQ/B3 do milho (região de Campinas-SP), saca de 60 kg, à vista. Lido automaticamente no site do CEPEA.",
    "algodao": "Indicador da pluma tipo 41-4 posta em São Paulo, pagamento em 8 dias, em reais por libra-peso (1 lp = 0,4536 kg). Lido automaticamente no site do CEPEA.",
    "cafe": "Preço diário do arábica tipo 6, bebida dura para melhor, posto em São Paulo. O robusta é cotado à parte, posto no Espírito Santo. Lido automaticamente no site do CEPEA.",
    "laranja": "Valor pago ao citricultor pela laranja posta na indústria (pera e tardias), caixa de 40,8 kg, a prazo, média móvel de cinco dias. Lido automaticamente no site do CEPEA.",
}


def coletar_cepea(d, msgs, por_id, hoje_fontes):
    feitos = []
    paginas = {}
    for cid, pag, n, rotulo, alts, fator, kg in CEPEA:
        c = por_id.get(cid)
        if not c:
            continue
        url = f"https://www.cepea.org.br/br/indicador/{pag}.aspx"
        try:
            if pag not in paginas:
                paginas[pag] = baixar(url)
            data, v = cepea_tabela(paginas[pag], n)[0]
            v = round(v * fator, 4)
        except Exception as e:  # noqa: BLE001 — qualquer falha mantém o preço anterior
            msgs.append(f"Preço de {c['nome']} (CEPEA) não atualizado: {e}")
            continue
        p = c["indicadores"]["preco"]
        p["valor"] = v
        p["porKg"] = round(v / kg, 4)
        p["status"] = "fechado"
        p["ref"] = f"{data} · {rotulo}"
        p["metodo"] = METODO_CEPEA[cid]
        chave = f"cepea-{pag}"
        p["fontes"] = [chave]
        hoje_fontes[chave] = {"nome": f"CEPEA/Esalq – indicadores de {pag.replace('acucar', 'açúcar').replace('algodao', 'algodão').replace('cafe', 'café')} ({data}). {LICENCA}",
                              "url": url}
        novas = []
        for na, ra in alts:
            try:
                da, va = cepea_tabela(paginas[pag], na)[0]
                novas.append({"rotulo": f"{ra}, {da}", "valor": round(va * fator, 4),
                              "unidade": p["unidade"], "status": "fechado"})
            except Exception as e:  # noqa: BLE001
                msgs.append(f"{ra} não atualizado: {e}")
        if novas or not alts:
            p["alt"] = novas
        if not p["alt"]:
            p.pop("alt", None)
        feitos.append(cid)
    return feitos


# ---------------------------------------------------------------- Agrolink

def agrolink_dia(pagina):
    """Dia mais recente da lista: (data, [(praça, preço, data da atualização)])."""
    corpo = re.search(r"<tbody[^>]*>(.*?)</tbody>", pagina, re.S | re.I)
    if not corpo:
        raise ValueError("tabela de cotações não encontrada")
    grupos = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo.group(1), re.S | re.I):
        tds = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        tds = [t for t in tds if t != ""]
        if len(tds) == 1 and re.fullmatch(r"\d{2}/\d{2}/\d{4}", tds[0]):
            grupos.append((tds[0], []))
            continue
        if grupos and len(tds) >= 4 and re.search(r"\([A-Z]{2}\)$", tds[0]):
            upd = next((t for t in tds[2:] if re.fullmatch(r"\d{2}/\d{2}/\d{2,4}", t)), None)
            try:
                preco = num_br(tds[1])
            except ValueError:
                continue
            grupos[-1][1].append((tds[0], preco, data_br(upd) if upd else grupos[-1][0]))
    grupos = [g for g in grupos if g[1]]
    if not grupos:
        raise ValueError("lista de cotações vazia ou em formato novo")
    return grupos[0]


def fmt(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def coletar_cacau(c, pagina):
    dia, linhas = agrolink_dia(pagina)
    frescas = [x for x in linhas if x[2] == dia] or linhas
    ref = next((x for x in frescas if x[0].startswith("Ilhéus")), None) or \
        next((x for x in frescas if x[0].startswith("Itabuna")), None)
    if not ref:
        raise ValueError("praça de Ilhéus/Itabuna ausente no dia mais recente")
    mesmo = [x[0].split(" (")[0] for x in frescas if x[1] == ref[1] and x[0].split(" (")[0] in ("Ilhéus", "Itabuna")]
    p = c["indicadores"]["preco"]
    p["valor"] = ref[1]
    p["porKg"] = round(ref[1] / 15, 4)
    p["status"] = "fechado"
    p["ref"] = f"{ref[2]} · {' e '.join(mesmo) or ref[0].split(' (')[0]}-BA (Agrolink)"
    precos = [x[1] for x in frescas]
    p["metodo"] = (f"Cotação de praça por arroba de amêndoa (arroba de 15 kg, padrão do mercado baiano). "
                   f"Em {dia} as praças da Bahia iam de R$ {fmt(min(precos))} a R$ {fmt(max(precos))}, "
                   f"conforme qualidade e local; o Agrolink não audita os preços. Lido automaticamente.")
    alts = [{"rotulo": f"{x[0].replace(' (BA)', '-BA')}, {x[2]}", "valor": x[1], "unidade": p["unidade"], "status": "fechado"}
            for x in frescas if not x[0].startswith(("Ilhéus", "Itabuna"))]
    p["alt"] = alts[:4]
    return dia


def coletar_limao(c, pagina):
    dia, linhas = agrolink_dia(pagina)
    frescas = [x for x in linhas if x[2] == dia] or linhas
    precos = [x[1] for x in frescas]
    moda = statistics.multimode(precos)
    principal = moda[0] if len(moda) == 1 and precos.count(moda[0]) > 1 else statistics.median(precos)
    p = c["indicadores"]["preco"]
    p["valor"] = round(principal, 2)
    p["porKg"] = round(principal / 27, 4)
    p["status"] = "fechado"
    qual = "maioria das praças de SP" if precos.count(principal) > 1 else "mediana das praças"
    p["ref"] = f"{dia} · {qual} (Agrolink)"
    p["metodo"] = (f"Cotação de praça da lima ácida tahiti, caixa de 27 kg. Em {dia}, {len(frescas)} praças informaram "
                   f"preços de R$ {fmt(min(precos))} a R$ {fmt(max(precos))}; o valor principal é o preço mais frequente "
                   f"(ou a mediana, se nenhum se repetir). O Agrolink não audita os preços. Lido automaticamente.")
    destaque = [x for x in frescas if x[1] != principal]
    destaque.sort(key=lambda x: -abs(x[1] - principal))
    p["alt"] = [{"rotulo": f"{x[0].replace(' (SP)', '-SP')}, {x[2]}", "valor": x[1], "unidade": p["unidade"], "status": "fechado"}
                for x in destaque[:3]]
    return dia


AGROLINK = [
    ("cacau", "https://www.agrolink.com.br/cotacoes/cacau-1/ba", "agrolink-cacau",
     "Agrolink – cacau, arroba, praças da Bahia", coletar_cacau),
    ("limao", "https://www.agrolink.com.br/cotacoes/lima-acida-tahiti-cx-27kg", "agrolink-limao",
     "Agrolink – lima ácida tahiti, caixa 27 kg, praças de SP", coletar_limao),
]


def coletar_agrolink(d, msgs, por_id, hoje_fontes):
    feitos = []
    for cid, url, chave, nome, func in AGROLINK:
        c = por_id.get(cid)
        if not c:
            continue
        try:
            dia = func(c, baixar(url))
        except Exception as e:  # noqa: BLE001
            msgs.append(f"Preço de {c['nome']} (Agrolink) não atualizado: {e}")
            continue
        c["indicadores"]["preco"]["fontes"] = [chave]
        hoje_fontes[chave] = {"nome": f"{nome} ({dia})", "url": url}
        if not c["indicadores"]["preco"].get("alt"):
            c["indicadores"]["preco"].pop("alt", None)
        feitos.append(cid)
    return feitos


def atualizar_precos(d, msgs):
    por_id = {c["id"]: c for c in d["culturas"]}
    novas_fontes = {}
    feitos = coletar_cepea(d, msgs, por_id, novas_fontes) + coletar_agrolink(d, msgs, por_id, novas_fontes)
    d["fontes"].update(novas_fontes)
    # Fontes antigas de preço que nenhuma cultura usa mais saem da lista.
    usadas = {f for c in d["culturas"] for ind in c["indicadores"].values() for f in ind.get("fontes", [])}
    for k in ("cepea-cafe-acucar-milho", "conab-mercado", "agrolink-laranja"):
        if k in d["fontes"] and k not in usadas:
            del d["fontes"][k]
    return feitos
