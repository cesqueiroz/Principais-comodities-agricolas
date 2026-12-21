#!/usr/bin/env python3
"""Atualiza dados.json com as fontes que têm API pública.

- IBGE/SIDRA: LSPA (tabela 6588, mês mais recente) e PAM (tabela 1613, ano
  mais recente) para área, produtividade e produção.
- Secex/Comex Stat: peso exportado (kg) do ano corrente, de janeiro ao último
  mês publicado, pelas NCMs configuradas em cada cultura.

- Preços: CEPEA (açúcar, soja, milho, algodão, café, laranja) e Agrolink
  (cacau, limão), em scripts/precos.py. ATR da cana, borracha e números da
  Conab continuam editados à mão em dados.json. Se uma fonte falhar, os números anteriores ficam
como estão e a falha é registrada em dados.json -> automatico.mensagens.
Usa só a biblioteca padrão do Python.
"""
import datetime as dt
import json
import pathlib
import sys
import urllib.error
import urllib.request

from precos import atualizar_precos

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ARQ = RAIZ / "dados.json"
FUSO = dt.timezone(dt.timedelta(hours=-3))
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
UA = {"User-Agent": "painel-commodities/1.0", "Accept": "application/json"}

IBGE = {
    "6588": {"url": "https://servicodados.ibge.gov.br/api/v3/agregados/6588/periodos/-1/variaveis/109|216|35"
                    "?localidades=N1[all]&classificacao=48[{cats}]",
             "area": "109", "colhida": "216", "prod": "35"},
    "1613": {"url": "https://servicodados.ibge.gov.br/api/v3/agregados/1613/periodos/-1/variaveis/2313|216|214"
                    "?localidades=N1[all]&classificacao=82[{cats}]",
             "area": "2313", "colhida": "216", "prod": "214"},
}
COMEX = "https://api-comexstat.mdic.gov.br"


def pedir(url, corpo=None, tentativas=3):
    dados = None if corpo is None else json.dumps(corpo).encode()
    cab = dict(UA)
    if dados is not None:
        cab["Content-Type"] = "application/json"
    ultimo = None
    for _ in range(tentativas):
        try:
            req = urllib.request.Request(url, data=dados, headers=cab)
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            ultimo = e
    raise RuntimeError(f"{url.split('?')[0]}: {ultimo}")


def num(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def br(x):
    return f"{x:,.0f}".replace(",", ".")


def ler_ibge(js):
    periodo, por_cat = None, {}
    for var in js or []:
        for res in var.get("resultados", []):
            cat = None
            for cl in res.get("classificacoes", []):
                ks = list((cl.get("categoria") or {}).keys())
                if ks:
                    cat = ks[0]
            for s in res.get("series", []):
                for per, val in (s.get("serie") or {}).items():
                    periodo = per
                    x = num(val)
                    if x is not None:
                        por_cat.setdefault(cat, {})[str(var.get("id"))] = x
    return periodo, por_cat


def atualizar_ibge(d, msgs):
    feitos = {}
    for tab, cfg in IBGE.items():
        culturas = [c for c in d["culturas"] if c.get("auto", {}).get("ibge", {}).get("tabela") == tab]
        cats = sorted({k for c in culturas for k in c["auto"]["ibge"]["categorias"]})
        if not cats:
            continue
        try:
            per, por_cat = ler_ibge(pedir(cfg["url"].format(cats=",".join(cats))))
        except Exception as e:  # noqa: BLE001
            msgs.append(f"IBGE {tab}: falhou ({e}); números anteriores mantidos")
            continue
        if not per:
            msgs.append(f"IBGE {tab}: resposta sem dados")
            continue
        ano = per[:4]
        rot = f"LSPA {MESES[int(per[4:6]) - 1]}/{ano}" if tab == "6588" else f"PAM {ano}"
        for c in culturas:
            area = colh = prod = 0.0
            ok = True
            for k in c["auto"]["ibge"]["categorias"]:
                x = por_cat.get(k, {})
                if x.get(cfg["area"]) is None or x.get(cfg["prod"]) is None:
                    ok = False
                    break
                area += x[cfg["area"]]
                colh += x.get(cfg["colhida"]) or x[cfg["area"]]
                prod += x[cfg["prod"]]
            if not ok or not colh:
                msgs.append(f"IBGE {tab}: {c['nome']} sem valor em {per}")
                continue
            rend = round(prod / colh * 1000)
            vals = {"area": round(area), "produtividade": rend, "volume": round(prod)}
            ind = c["indicadores"]
            if c["auto"]["ibge"]["modo"] == "primario":
                ano_atual = str(dt.datetime.now(FUSO).year)
                st = "estimativa" if tab == "6588" else ("fechado" if ano >= ano_atual else "defasado")
                ref = (f"Ano civil {ano} · IBGE {rot}" if tab == "6588" else f"Ano {ano} · IBGE {rot}")
                for k, v in vals.items():
                    ind[k].update(valor=v, status=st, ref=ref)
            else:
                for k, v in vals.items():
                    for a in ind[k].get("alt", []):
                        if a.get("chave") == f"ibge-{k}":
                            a["valor"] = v
                            base = a["rotulo"].split(" (IBGE")[0]
                            a["rotulo"] = f"{base} (IBGE {rot})"
        feitos[tab] = per
    return feitos


def ultimo_mes_comex():
    js = pedir(f"{COMEX}/general/dates/updated")
    dado = js.get("data", js)
    ano, mes = int(dado.get("year")), int(dado.get("monthNumber") or dado.get("month"))
    return ano, mes


def somar_kg(js):
    linhas = js.get("data", {}).get("list") if isinstance(js.get("data"), dict) else js.get("data")
    total = 0.0
    for l in linhas or []:
        for k, v in l.items():
            if k.lower() == "metrickg":
                total += num(v) or 0
    return total


def atualizar_comex(d, msgs):
    try:
        ano, mes = ultimo_mes_comex()
    except Exception as e:  # noqa: BLE001
        msgs.append(f"Comex Stat: não respondeu ({e}); exportações anteriores mantidas")
        return None
    ano_painel = 2026
    if ano > ano_painel:
        ano, mes = ano_painel, 12
    elif ano < ano_painel:
        msgs.append("Comex Stat ainda sem dados do ano do painel")
        return None
    periodo = f"Jan–{MESES[mes - 1]}/{ano}"
    st = "fechado" if mes == 12 else "parcial"
    for c in d["culturas"]:
        cfg = c.get("auto", {}).get("comex")
        if not cfg:
            continue
        corpo = {"flow": "export", "monthDetail": False,
                 "period": {"from": f"{ano}-01", "to": f"{ano}-{mes:02d}"},
                 "filters": [{"filter": "ncm", "values": cfg["ncm"]}],
                 "details": ["ncm"], "metrics": ["metricKG"]}
        try:
            t = round(somar_kg(pedir(f"{COMEX}/general", corpo)) / 1000, 1)
        except Exception as e:  # noqa: BLE001
            msgs.append(f"Comex Stat: {c['nome']} falhou ({e})")
            continue
        if not t:
            msgs.append(f"Comex Stat: {c['nome']} sem registro em {periodo}")
            continue
        ind = c["indicadores"]
        ncms = ", ".join(cfg["ncm"])
        if cfg.get("denominador") == "volume" and ind["volume"].get("valor"):
            ind["exportado_t"].update(valor=t, status=st, ref=f"{periodo} · Secex/Comex Stat (NCM {ncms})")
            base = ind["volume"]["valor"] * cfg.get("fator", 1)
            pct = round(t / base * 100, 1)
            conv = f" × {str(cfg['fator']).replace('.', ',')} (borracha seca)" if cfg.get("fator") else ""
            ind["exportado_pct"].update(
                valor=pct, ref=f"{periodo} ÷ produção ({ind['volume']['ref']})",
                metodo=(f"{br(t)} t exportadas em {periodo.lower()} ÷ {br(ind['volume']['valor'])} t de produção{conv}. "
                        "Exportação no ano civil comparada à produção do ano de referência da linha; "
                        "enquanto o ano não fecha, o percentual final tende a ser maior."))
            if ind["exportado_pct"].get("status") not in ("estimativa",):
                ind["exportado_pct"]["status"] = st
        else:
            alt = ind["exportado_t"].setdefault("alt", [])
            alt[:] = [a for a in alt if a.get("chave") != "comex"]
            alt.append({"chave": "comex", "rotulo": f"{cfg.get('rotulo', 'Peso exportado')} {periodo.lower()}, NCM {ncms} (Comex Stat)",
                        "valor": t, "unidade": "t", "status": st})
    return f"{ano}-{mes:02d}"


def main() -> int:
    d = json.loads(ARQ.read_text(encoding="utf-8"))
    antes = json.dumps(d["culturas"], ensure_ascii=False, sort_keys=True)
    msgs = []
    ibge = atualizar_ibge(d, msgs)
    comex = atualizar_comex(d, msgs)
    precos = atualizar_precos(d, msgs)
    agora = dt.datetime.now(FUSO).replace(microsecond=0).isoformat()
    d.setdefault("automatico", {}).update(
        ultima_execucao=agora, ibge=ibge or d["automatico"].get("ibge"),
        comex=comex or d["automatico"].get("comex"),
        precos=precos or d["automatico"].get("precos"), mensagens=msgs)
    if json.dumps(d["culturas"], ensure_ascii=False, sort_keys=True) != antes:
        d["atualizado_em"] = agora
        d["atualizado_por"] = "rotina automática (IBGE, Comex Stat, CEPEA e Agrolink)"
    ARQ.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for m in msgs:
        print("aviso:", m)
    print("IBGE:", ibge, "| Comex:", comex, "| Preços:", ", ".join(precos) or "nenhum")
    return 0


if __name__ == "__main__":
    sys.exit(main())
