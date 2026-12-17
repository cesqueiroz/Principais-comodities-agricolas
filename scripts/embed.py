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
    html_path = RAIZ / "index.html"
    html = html_path.read_text(encoding="utf-8")
    novo, n = re.subn(r"/\*DADOS_INICIO\*/.*?/\*DADOS_FIM\*/",
                      lambda _m: "/*DADOS_INICIO*/" + texto + "/*DADOS_FIM*/",
                      html, count=1, flags=re.S)
    if n != 1:
        print("Marcadores não encontrados no index.html", file=sys.stderr)
        return 1
    if novo != html:
        html_path.write_text(novo, encoding="utf-8")
        print("index.html atualizado com a cópia de dados.json")
    else:
        print("index.html já estava em dia")
    return 0


if __name__ == "__main__":
    sys.exit(main())
