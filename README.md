# Principais commodities agrícolas do Brasil — 2026

Painel em uma única página HTML com dez culturas e produtos do agro brasileiro: açúcar, cana-de-açúcar, soja, milho, algodão, café, laranja, cacau, limão (lima ácida tahiti) e seringueira (borracha natural). Para cada um, a tabela mostra área plantada, produtividade, preço atual (com unidade, praça e data), produção anual, volume exportado em toneladas e o percentual exportado da produção, com as fontes e os links para conferência.

Como estamos em dezembro de 2026, vários números ainda são estimativas ou dados parciais do ano. Cada valor traz um selo: fechado, estimativa, projeção, parcial, defasado, lacuna ou não se aplica.

## Arquivos

- `index.html`: a página. Funciona servida pela web (lê `dados.json`) e também aberta direto do computador, usando a cópia dos dados que fica embutida no próprio arquivo.
- `dados.json`: todos os números, fontes, métodos e valores alternativos. É o único lugar onde os números são editados.
- `scripts/atualizar.py`: busca na API do IBGE (LSPA e PAM) área, produção e produtividade, e na API do Comex Stat o peso exportado do ano, e grava em `dados.json`.
- `scripts/embed.py`: copia `dados.json` para dentro do `index.html`.
- `.github/workflows/atualizar.yml`: roda os dois scripts toda segunda-feira às 8h17 (Brasília) e também sob demanda, na aba Actions, em "Atualizar números" → "Run workflow". Só grava um novo commit se algo mudou.

## O botão "Atualizar números"

Na página, o botão recarrega o `dados.json` publicado (sem cache) e consulta ao vivo a API pública do IBGE, que não exige chave. Se uma fonte não responder, a página avisa e mantém os números da última versão salva. Nenhuma senha ou chave fica exposta no navegador.

O Comex Stat não é consultado pelo navegador; as exportações chegam pela rotina automática do repositório. Preços do CEPEA, cotações de praça (Agrolink) e os levantamentos da Conab não têm API aberta: atualize-os editando `dados.json` (campos `valor`, `ref` e `status` de cada indicador) e rodando `python scripts/embed.py` antes do commit.

## Regras de leitura

- Açúcar e cana não se somam: o açúcar é produto industrial da cana, por isso aparece sem área e sem produtividade próprias, e a cana aparece sem exportação.
- Exportação sempre em toneladas. Jan–nov/2026 leva o selo "parcial" até o ano fechar. A laranja é medida em suco (suco exportado ÷ suco produzido) e a borracha em borracha seca equivalente (coágulo × 0,53).
- A coluna de preço ordena pelo equivalente em R$ por kg, só para comparação entre produtos.

## Para rodar localmente

```
python scripts/atualizar.py
python scripts/embed.py
python -m http.server 8000
```

Depois abra http://localhost:8000.
