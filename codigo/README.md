# Margem da aveia

Protótipo full stack que recomenda a dose de tratamento nitrogenado que **maximiza a margem
parcial** de uma lavoura de aveia, e mostra a matemática que sustenta a recomendação.

O sistema ajusta um modelo quadrático de rendimento a um ensaio real, monta a função de margem
`M(t) = p·Y(t) − c·D(t)`, deriva-a duas vezes, resolve `M'(t) = 0`, classifica o ponto crítico pela
segunda derivada e compara o resultado com as duas fronteiras do domínio experimental. A resposta
nunca esconde onde o ótimo caiu: interior do domínio, limite inferior ou limite superior.

> **Escopo.** A dose recomendada é uma simulação de preço e custo sobre um único ensaio histórico de
> 1931. Não é recomendação agronômica para uma safra atual.

## Persona e decisão

O usuário fictício é o responsável técnico de uma cooperativa que compara cenários de margem
por hectare para aveia. Ele informa dois valores simulados:

| Entrada | Significado | Unidade |
|---|---|---|
| `preco_aveia_rs_kg` | preço pago por quilo de aveia colhida | R$/kg |
| `custo_tratamento_rs_kg` | custo por quilo de tratamento nitrogenado, na escala do ensaio | R$/kg |

O site mostra a dose ótima, a margem parcial e a seção **Como a solução foi escolhida**, com
conversões, ajuste de produtividade, função de margem, derivadas e comparação dos candidatos.

A margem é **parcial**: receita do grão menos custo variável do tratamento. Não inclui custo fixo,
outros insumos, operação de máquinas nem risco climático.

## Requisitos

- Python 3.12 (fixado em `.python-version`)
- [`uv`](https://docs.astral.sh/uv/)

## Início rápido (Windows, Linux e macOS)

Extraia o ZIP e abra o terminal na pasta `codigo`, onde está `pyproject.toml`.
Se estiver usando o repositório, abra o terminal na raiz. Com `uv` instalado, execute:

```sh
uv run --locked uvicorn app.main:app
```

Abra <http://127.0.0.1:8000/>. O comando prepara as dependências e inicia o servidor.
Na primeira execução, mantenha a conexão com a internet para o download.

## Base de dados experimental

A base `agridat::yates.oats` reúne 72 parcelas do ensaio de Yates (1931):
6 blocos × 3 variedades × 4 doses. Se o CSV estiver ausente, o projeto cria `var`
na pasta do código e grava `var/yates.oats.csv`. Não é preciso informar um caminho.
Com o CSV presente, o projeto valida o SHA-256 (`712a6479…c2b6`) e não acessa a rede.
Uma cópia alterada é rejeitada, não sobrescrita.

Opcional: para importar uma cópia local no Windows, use o caminho real entre aspas,
por exemplo: `uv run python -m app.dados importar "C:\Meus Dados\yates.oats.csv"`.

Unidades: `nitro` vem em cwt/acre e `yield` em quartos de libra por subparcela de 1/80 acre. A
conversão usa 1 cwt = 112 lb, 1 lb = 0,45359237 kg e 1 acre = 0,40468564224 ha, sem arredondamento
intermediário. Por isso a interface fala em "tratamento nitrogenado (escala do ensaio)", não em
"kg de N puro".

Fontes: [ficha `agridat::yates.oats`](https://kwstat.github.io/agridat/reference/yates.oats.html);
[relatório de Rothamsted de 1931, pp. 143–144](https://www.era.rothamsted.ac.uk/eradoc/article/ResReport1931-141-159)
(digitalização CC BY 4.0); [Yates, *Complex Experiments* (1935)](https://doi.org/10.2307/2983638).

## Execução

O comando da seção **Início rápido** usa o endereço <http://127.0.0.1:8000/>.
O serviço escuta apenas em loopback: não exponha sem autenticação,
porque o histórico é local e sem controle de acesso.

- `GET /` — formulário, histórico e link de exportação
- `POST /cenarios` — calcula, grava e redireciona (`303`) para o cenário; erro de campo devolve
  `422` com mensagem por campo, sem gravar
- `GET /cenarios/{id}` — cenário salvo (`404` se não existir)
- `GET /cenarios.csv` — histórico em CSV
- `GET /docs` — OpenAPI interativo

O cenário abre com o gráfico de margem. A demonstração usa fórmulas em LaTeX, renderizadas
sem internet, e mostra os candidatos e os dados das quatro doses medidas.
**Reutilizar estes valores** preenche o formulário com os dados do cenário. A análise de
sensibilidade segue na API e no relatório.

## API

```bash
curl -X POST http://127.0.0.1:8000/api/cenarios \
  -H 'content-type: application/json' \
  -d '{"preco_aveia_rs_kg": "1.00", "custo_tratamento_rs_kg": "8.00"}'
```

Resposta `201` com o cenário completo e cabeçalho `Location: /api/cenarios/1`. Consulta:
`GET /api/cenarios/1` (`200`) ou `404` com `{"detail": "Cenário não encontrado."}`. Entrada
inválida devolve `422` e **não** grava linha nenhuma. Falha de banco devolve `503` com mensagem
genérica; o detalhe fica no log do servidor.

Valores numéricos aceitam ponto ou vírgula como separador decimal, até quatro casas, e são
limitados a `1000` R$/kg. Sinal, expoente, separador de milhar, booleano e valor não finito são
recusados.

## Exportação e dados do usuário

Na página inicial, abra **Cenários salvos** e clique em **Baixar CSV**. O link
`GET /cenarios.csv` baixa `cenarios.csv` em UTF-8, com cabeçalho
`id,criado_em,preco_aveia_rs_kg,custo_tratamento_rs_kg,dose_kg_ha,margem_rs_ha,posicao`,
ordem do histórico (mais recente primeiro) e ponto decimal. Banco vazio exporta só o cabeçalho.

Duas direções distintas, de propósito:

- **entrada de dados do ensaio** — download automático ou importação local opcional (SHA conferido);
- **saída de dados do usuário** — `GET /cenarios.csv` (histórico do que o próprio usuário calculou).

## Banco e arquivos

| Caminho | Conteúdo | Versionado |
|---|---|---|
| `var/yates.oats.csv` | base experimental importada | não |
| `var/cenarios.sqlite3` | histórico de cenários | não |
| `entregas/validacao.json` | resultado medido da validação | sim |
| `entregas/uol/` | fontes LaTeX e dados gerados do relatório | sim |
| `entregas/*.pdf`, `entregas/slides.typ` | relatório e slides | sim |

Tabela única `cenario`:

```sql
CREATE TABLE cenario (
  id INTEGER PRIMARY KEY,
  criado_em TEXT NOT NULL,        -- ISO-8601 UTC
  modelo_versao TEXT NOT NULL,    -- 'yates-oats-v1'
  entrada_json TEXT NOT NULL,
  resultado_json TEXT NOT NULL
)
```

Cada linha guarda o resultado como **instantâneo**: reabrir um cenário antigo mostra os números da
época, não um recálculo com preços novos.

## Reprodução com SymPy

O cálculo interno é feito em aritmética racional exata, e o SymPy é o caminho de reprodução:

```bash
uv run python - <<'PY'
from sympy import Matrix, Rational, solve, symbols

from app.dados import BASE_PADRAO, ler

# médias de rendimento por dose (quartos de libra por subparcela), t = 0, 1, 2, 3
por_dose = {}
for parcela in ler(BASE_PADRAO):
    por_dose.setdefault(parcela.tratamento, []).append(parcela.rendimento)
medias = {t: sum(v) / len(v) for t, v in por_dose.items()}

t = symbols("t")
doses = sorted(medias)
X = Matrix([[Rational(d.numerator, d.denominator) ** 2,
             Rational(d.numerator, d.denominator), 1] for d in doses])
y = Matrix([Rational(medias[d].numerator, medias[d].denominator) for d in doses])
a, b, c = (X.T * X).LUsolve(X.T * y)          # mínimos quadrados exato

K = Rational("112") * Rational("0.45359237") / Rational("0.40468564224")
p, custo = Rational("1"), Rational("8")        # preço e custo do cenário padrão
Y = (Rational(20) * K / 112) * (a * t**2 + b * t + c)   # kg/ha
D = Rational("0.2") * K * t                             # kg/ha
M = p * Y - custo * D

print("M(t) =", [float(M.coeff(t, 2)), float(M.coeff(t, 1)), float(M.coeff(t, 0))])
print("M'  =", M.diff(t))
print("M'' =", M.diff(t, 2))
raiz = solve(M.diff(t), t)[0]
print("t*  =", float(raiz), "->", float(Rational("0.2") * K * raiz), "kg/ha")
PY
```

Saída esperada: `M(t) = [-57.910643070046895, 303.1528760453939, 1777.4208556896974]`,
`t* = 2.6174193548387095 -> 65.71572022661441 kg/ha`, com `M''` negativa. São exatamente os
coeficientes e a dose que o sistema reporta no cenário padrão (preço 1,00, custo 8,00) — a
aritmética é racional nos dois caminhos.

## Verificação

```bash
uv run pytest -q
uv run python -m app.validacao --saida entregas/validacao.json
```

Resultados medidos nesta revisão:

| Verificação | Resultado |
|---|---|
| cenário padrão (1,00 / 8,00) | dose 65,71572 kg/ha, margem 2.174,15996 R$/ha, ótimo interior |
| custo 0,00 | limite superior, dose 75,32120 kg/ha |
| custo 30,00 | limite inferior, dose 0 |
| sensibilidade (7,20 / 8,80) | 70,06977 e 61,36167 kg/ha |
| validação por bloco, MAE do modelo | 319,06896 kg/ha |
| validação por bloco, MAE da referência | 439,21798 kg/ha |

## Relatório e slides

O relatório usa o modelo LaTeX do anexo. Requer Python 3, TeX Live com LuaLaTeX, `latexmk`, `pgfplots` e Babel em português:

```bash
python3 entregas/uol/gerar_dados.py
tmp=$(mktemp -d)
(cd entregas/uol && latexmk -lualatex -halt-on-error -interaction=nonstopmode -outdir="$tmp" main.tex)
cp "$tmp/main.pdf" entregas/relatorio.pdf
```

`gerar_dados.py` lê `entregas/validacao.json` e materializa `dados.tex`, que fornece as tabelas, curvas e coeficientes usados no relatório. O pacote portátil `entregas/uol.zip` inclui `main.tex`, `dados.tex`, `volt.toml` e `volt.lock`; ele compila sem Python ou acesso à rede.

Para recompilar os slides, instale o grupo opcional com `uv sync --locked --group entregas`.
Os slides continuam em Typst:

```bash
uv run python -c 'import typst; from datetime import datetime, timezone; typst.compile("entregas/slides.typ", output="entregas/slides.pdf", timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc))'
pdfinfo entregas/relatorio.pdf
pdfinfo entregas/slides.pdf   # 9 páginas 16:9
```

`entregas/slides.typ` lê `entregas/validacao.json`; o roteiro de 12 minutos está em `entregas/roteiro.md`.

## Estrutura

```
app/
  contratos.py    # modelos Pydantic compartilhados (Entrada, Resultado, Cenario)
  dados.py        # importação e validação da base experimental (CLI)
  modelo.py       # ajuste exato, margem, derivadas, otimização
  validacao.py    # validação cruzada por bloco (CLI)
  repositorio.py  # SQLite: inicializar, salvar, obter, listar
  main.py         # FastAPI: formulário, API JSON, CSV
  templates/      # index.html, cenario.html
  static/         # estilo.css
tests/
  test_modelo.py  test_repositorio.py  test_http.py
entregas/
  relatorio.pdf  slides.typ  slides.pdf  roteiro.md  validacao.json
  uol/
    main.tex  gerar_dados.py  dados.tex  volt.toml  volt.lock
  uol.zip
```

## Licença

Código sob licença MIT — ver `LICENSE`.

A licença **não** abrange: o enunciado da disciplina, o conjunto de dados `yates.oats` do pacote R
`agridat` (citado, não redistribuído) nem qualquer material de terceiros referenciado no relatório.

## Publicação

Para o titular publicar em um repositório separado e privado, a partir da raiz deste projeto:

```bash
gh repo create margem-aveia --private --source=. --remote=origin --push
```
