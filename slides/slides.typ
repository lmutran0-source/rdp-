// Referência visual: klb2/beamer-presentation-template, tema Metropolis.
#let tinta = rgb("#222244")
#let papel = rgb("#fcfcff")
#let fundo = rgb("#ecf1fc")
#let cor-barra = rgb("#7ebdc2")
#let destaque = rgb("#22636a")
#let total = 9
#set page(
  paper: "presentation-16-9",
  margin: (x: 1.65cm, top: 2.55cm, bottom: 1.1cm),
  fill: papel,
  footer: context [
    #set text(size: 10pt)
    MARGEM DA AVEIA #h(1fr) #counter(page).get().first() / #total
  ],
)
#set document(title: "Aveia: dose de tratamento e margem parcial", author: "Lucas Multran")
#set text(font: "Noto Sans", size: 23pt, lang: "pt", fill: tinta)
#set par(leading: 0.6em, spacing: 0.92em)
#set table(
  inset: (x: 7pt, y: 5pt),
  stroke: (x: none, y: 0.45pt + rgb("#ccd4e1")),
  fill: (_, row) => if row == 0 { fundo },
)
#let faixa(titulo) = context {
  let pagina = counter(page).get().first()
  place(top + left, dx: -1.65cm, dy: -2.55cm, block(
    width: 29.7cm, inset: (x: 1.65cm, y: 0.44cm), fill: fundo,
    heading(level: 1, outlined: false, text(size: 27pt, weight: "bold", titulo)),
  ))
  place(top + left, dx: -1.65cm, dy: -0.98cm, rect(
    width: 29.7cm * pagina / total, height: 2.5pt, fill: cor-barra, stroke: none,
  ))
}
#let columns(esquerda, direita, ratio: (1fr, 1fr)) = grid(
  columns: ratio, column-gutter: 1cm, esquerda, direita,
)
#let nota(body) = block(width: 100%, fill: fundo, inset: 11pt, body)
#let menor(body) = text(size: 19pt, body)

#let dados = json("validacao.json")
#let entrada_ref = dados.cenarios.at(0).entrada
#let interior = dados.cenarios.at(0).resultado
#let semcusto = dados.cenarios.at(1).resultado
#let entrada_caro = dados.cenarios.at(2).entrada
#let caro = dados.cenarios.at(2).resultado

#let n(x, casas: 2) = {
  let escala = calc.pow(10, casas)
  let total = int(calc.round(float(x) * escala))
  let negativo = total < 0
  let t = calc.abs(total)
  let inteiro = calc.quo(t, escala)
  let resto = calc.rem(t, escala)
  let dec = str(resto)
  while dec.len() < casas { dec = "0" + dec }
  let inteiro_s = str(inteiro)
  let grupos = ()
  let i = inteiro_s.len()
  while i > 0 {
    let ini = calc.max(0, i - 3)
    grupos.insert(0, inteiro_s.slice(ini, i))
    i = ini
  }
  let corpo = if casas == 0 { grupos.join(".") } else { grupos.join(".") + "," + dec }
  if negativo { "−" + corpo } else { corpo }
}

#let limite = interior.candidatos.last()
#let d = 0.2 * 112 * 0.45359237 / 0.40468564224

// 1 · Abertura
#align(left + horizon)[
  #text(size: 46pt, weight: "bold")[Dose e margem da aveia]\
  #text(size: 27pt)[Ensaio de Rothamsted, 1931]
  #v(0.55em)
  #line(length: 100%, stroke: 2pt + cor-barra)
  #v(0.35em)
  #menor[Lucas Multran · Projeto do 2º bimestre]
]

#pagebreak()

// 2 · Motivação
#faixa[Produtividade e margem]

Na simulação, a cooperativa vende o grão a R\$ #n(entrada_ref.preco_aveia_rs_kg)/kg e paga R\$ #n(entrada_ref.custo_tratamento_rs_kg)/kg pelo tratamento.

#columns(
  [
    #text(size: 35pt, fill: destaque, weight: "bold")[#n(interior.dose_kg_ha) [kg/ha]]\
    Maior margem estimada
  ],
  [
    #text(size: 35pt, fill: destaque, weight: "bold")[#n(semcusto.dose_kg_ha) [kg/ha]]\
    Maior produtividade observada
  ],
)


#pagebreak()

// 3 · Origem dos dados
#faixa[As quatro doses do ensaio]

#columns(
  [
    #text(size: 32pt, fill: destaque, weight: "bold")[72 parcelas]\
    Seis blocos, três variedades e 18 parcelas por dose.

  ],
  [
    *Ajuste quadrático*

    A produtividade média subiu a cada dose, mas os acréscimos foram cada vez menores.

    #menor[Cada passo de 0,2 cwt/acre equivale a #n(d, casas: 2) kg/ha de tratamento. A unidade mede o produto aplicado, não o nitrogênio puro.]
  ],
)

#pagebreak()

// 4 · Modelo
#faixa[Margem parcial por hectare]

#align(center)[#text(size: 29pt)[$ M(t) = p dot Y(t) - c dot D(t) $]]
#line(length: 100%, stroke: 0.8pt + cor-barra)

#columns(
  [
    *Receita por hectare*

    $p$: preço do grão [R\$/kg]\
    $Y(t)$: rendimento [kg/ha]
  ],
  [
    *Custo por hectare*

    $c$: custo do tratamento [R\$/kg]\
    $D(t)$: dose [kg/ha]
  ],
)

#v(0.7em)
#menor[$t$ conta os passos de dose, de 0 a 3. A margem [R\$/ha] desconta apenas o tratamento; outros custos e o risco climático ficam fora.]

#pagebreak()

// 5 · Derivadas
#faixa[Máximo da margem estimada]

#align(center)[$ M'(t) = 2 a t + b, quad M''(t) = 2 a < 0, quad t^* = frac(-b, 2 a) $]

#columns(
  [
    #set text(size: 18pt)
    #table(
      columns: (1.05fr, 1fr, 1.25fr), align: (left, right, right),
      table.header([*Candidato*], [*Dose* \ [kg/ha]], [*Margem* \ [R\$/ha]]),
      ..interior.candidatos.zip(([Inferior], [*Raiz*], [Superior])).map(((c, nome)) => (
        nome, [#n(c.dose_kg_ha)], [#n(c.margem_rs_ha)],
      )).flatten(),
    )
  ],
  [
    #menor[A raiz de $M'(t)$ fica entre as duas fronteiras. Como a curva é côncava, esse ponto dá a maior margem.]

    #menor[A dose de #n(interior.dose_kg_ha) kg/ha não foi testada. Sua vantagem sobre #n(limite.dose_kg_ha) kg/ha é de R\$ #n(interior.margem_rs_ha - limite.margem_rs_ha)/ha na curva.]
  ],
  ratio: (1.35fr, 1fr),
)

#pagebreak()

// 6 · Validação
#faixa[Erro absoluto médio na previsão da produtividade]

#columns(
  [
    #text(size: 33pt, fill: destaque, weight: "bold")[#n(dados.mae_modelo_kg_ha) [kg/ha]]\
    Curva quadrática
  ],
  [
    #text(size: 33pt, weight: "bold")[#n(dados.mae_baseline_kg_ha) [kg/ha]]\
    Média do treino, igual para todas as doses
  ],
)

Em cada rodada, cinco dos seis blocos serviram para prever as quatro médias do bloco restante. Duas rodadas têm quatro blocos de treino em comum; seus erros não são independentes.

#nota[#menor[A curva errou menos em cinco blocos e empatou em B4. Esse teste avalia a produtividade; o ganho em margem continua sem confirmação em campo.]]

#pagebreak()

// 7 · Sensibilidade
#faixa[Dose ótima por custo do tratamento]

#columns(
  [
    #set text(size: 19pt)
    #table(
      columns: 2, align: right,
      table.header([*Custo [R\$/kg]*], [*Dose ótima [kg/ha]*]),
      [#n(interior.sensibilidade.first().custo_rs_kg)], [#n(interior.sensibilidade.first().dose_kg_ha)],
      [*#n(entrada_ref.custo_tratamento_rs_kg)*], [*#n(interior.dose_kg_ha)*],
      [#n(interior.sensibilidade.last().custo_rs_kg)], [#n(interior.sensibilidade.last().dose_kg_ha)],
    )
    #menor[Preço do grão fixo: #n(entrada_ref.preco_aveia_rs_kg) [R\$/kg].]
  ],
  [
    *Nos extremos*

    #menor[Custo zero: #n(semcusto.dose_kg_ha) [kg/ha], maior dose ensaiada.]

    #menor[A R\$ #n(entrada_caro.custo_tratamento_rs_kg)/kg, a maior margem ocorre sem tratamento.]
  ],
  ratio: (1.2fr, 1fr),
)

#pagebreak()

// 8 · Demonstração
#faixa[Demonstração no simulador]

+ Calcular e salvar o cenário: grão a R\$ #n(entrada_ref.preco_aveia_rs_kg)/kg e tratamento a R\$ #n(entrada_ref.custo_tratamento_rs_kg)/kg.
+ Subir o custo para R\$ #n(entrada_caro.custo_tratamento_rs_kg)/kg e comparar as doses.
+ Reabrir o primeiro cenário no histórico e exportar o CSV.

#pagebreak()

// 9 · Limites e fontes
#faixa[Teste em campo]

Para verificar a diferença de margem, seria preciso testar doses próximas de #n(interior.dose_kg_ha) kg/ha e a dose de #n(limite.dose_kg_ha) kg/ha em outras safras e locais, com preços e custos da época de cada ensaio.

#line(length: 100%, stroke: 0.8pt + cor-barra)

#menor[
  *Fontes*\
  Rothamsted (1931): #link("https://www.era.rothamsted.ac.uk/eradoc/article/ResReport1931-141-159")[era.rothamsted.ac.uk/eradoc/article/ResReport1931-141-159]\
  Yates (1935): #link("https://doi.org/10.2307/2983638")[doi.org/10.2307/2983638]\
  Dados e unidades: #link("https://kwstat.github.io/agridat/reference/yates.oats.html")[kwstat.github.io/agridat/reference/yates.oats.html]\
  Modelo visual: #link("https://github.com/klb2/beamer-presentation-template")[github.com/klb2/beamer-presentation-template]
]
