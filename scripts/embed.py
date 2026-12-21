#!/usr/bin/env python3
"""Copia dados.json para dentro do index.html (entre os marcadores),
para que a página também funcione aberta direto do computador."""
import json
import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    dados = json.loads((RAIZ / "dados.json").read_text(encoding="utf-8"))
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
    # Impede que o conteúdo feche a tag <script> antes da hora.
    texto = texto.replace("</", "<\\/")
    erro = 0
    for nome in ("index.html", "celular.html"):
        html_path = RAIZ / nome
        if not html_path.exists():
            continue
        html = html_path.read_text(encoding="utf-8")
        novo, n = re.subn(r"/\*DADOS_INICIO\*/.*?/\*DADOS_FIM\*/",
                          lambda _m: "/*DADOS_INICIO*/" + texto + "/*DADOS_FIM*/",
                          html, count=1, flags=re.S)
        if n != 1:
            print(f"Marcadores não encontrados no {nome}", file=sys.stderr)
            erro = 1
            continue
        if novo != html:
            html_path.write_text(novo, encoding="utf-8")
            print(f"{nome} atualizado com a cópia de dados.json")
        else:
            print(f"{nome} já estava em dia")
    return erro


if __name__ == "__main__":
    sys.exit(main())
