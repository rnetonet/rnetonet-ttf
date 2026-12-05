# rnetonetmono

Duas famílias de fontes monoespaçadas para programar, escolhidas pelo hinting feito à mão para
Windows. Nenhum contorno é redesenhado e nenhum hinting é refeito.

| Família | Origem | Estilos |
|---|---|---|
| **rnetonetmono-one** | [Intel One Mono](https://github.com/intel/intel-one-mono), renomeado | Light, Regular, Medium, Bold, cada um com itálico |
| **rnetonetmono-cascadia** | [Cascadia Mono](https://github.com/microsoft/cascadia-code) variável, instanciado | Regular, Italic, Bold, Bold Italic |

```
sources/intel/              TTFs do Intel One Mono, copiados do original (SOURCES.md)
sources/cascadia/           Cascadia Mono variável (normal e itálico) e licença (SOURCES.md)
rnetonetmono-one/           rnetonetmono-one-Light.ttf ... -BoldItalic.ttf (8 arquivos)
rnetonetmono-cascadia/      rnetonetmono-cascadia-Regular.ttf ... -BoldItalic.ttf (4 arquivos)
pipeline/intel/             update_sources.py, build.py, validate.py
pipeline/cascadia/          update_sources.py, build.py, validate.py
```

## Instalar

As fontes de `rnetonetmono-one/` e `rnetonetmono-cascadia/` são o produto final, também
publicadas em zip (um por família) na página de [releases](../../releases). No VS Code:
`"editor.fontFamily": "rnetonetmono-one"` ou `"rnetonetmono-cascadia"`.

## rnetonetmono-one

O Intel One Mono com outro nome, e nada mais. Em cada registro da tabela `name`, "Intel One Mono"
e "IntelOneMono" viram "rnetonetmono-one"; a assinatura digital (`DSIG`) sai, porque a da Intel
deixa de valer quando qualquer byte muda. Contornos, hinting VTT da Intel, ligaduras, métricas,
pesos e bits de estilo continuam byte a byte iguais (`pipeline/intel/validate.py`).

A licença (SIL OFL 1.1) reserva o nome **"Intel"**: nenhum nome da fonte pode contê-lo, nem como
parte de outra palavra. Por isso "-one", e não "-intelone".

## rnetonetmono-cascadia

Quatro estáticos instanciados do Cascadia Mono variável, em pesos que a Microsoft nomeia:

| rnetonetmono-cascadia | Cascadia Mono |
|---|---|
| Regular / Italic | SemiLight (wght 350) |
| Bold / Bold Italic | Regular (wght 400) |

- **Hinting:** o da variável, feito pela Microsoft no VTT. O programa de hinting é o mesmo em todos
  os pesos e só os valores de controle (`cvt `) variam; o instanciador aplica a variação dos
  contornos e dos valores de controle no peso exato. (As estáticas do zip da Microsoft usam
  ttfautohint; por isso a origem é a variável.)
- **Zero cortado (ss19) de fábrica:** os glifos `zero` e `zero.zero` trocam de lugar (contorno,
  hinting e largura juntos), então o zero cortado é o padrão em qualquer programa, mesmo sem
  suporte a recursos OpenType. O ss19 e o recurso `zero` ficam vazios.
- **Metadados:** nomes do rnetonetmono-cascadia; peso 400/700 e bits de estilo de uma família
  Regular/Italic/Bold/Bold Italic; saem a marca registrada da Microsoft, os rótulos de eixos, a
  `STAT` e a `DSIG`. Copyright, versão, designer e licença ficam.

`pipeline/cascadia/validate.py` confere contra a variável: `fpgm`, `prep`, `gasp` e as instruções
de cada glifo byte a byte; o `cvt ` contra um segundo cálculo independente; a renderização com
hinting de cada caractere no FreeType, em vários tamanhos, em tons de cinza e ClearType; e o
shaping no HarfBuzz.

A licença (SIL OFL 1.1) reserva o nome **"Cascadia Code"**, que não aparece em nenhum nome.

## Build

```sh
uv run pipeline/intel/update_sources.py      # main do Intel One Mono -> sources/intel/
uv run pipeline/cascadia/update_sources.py   # último release do Cascadia -> sources/cascadia/
uv run pipeline/intel/build.py               # -> rnetonetmono-one/
uv run pipeline/cascadia/build.py            # -> rnetonetmono-cascadia/
uv run pipeline/intel/validate.py
uv run pipeline/cascadia/validate.py
```

Os builds são reprodutíveis. GitHub Actions: `release` regera a cada push em `main` que toque as
fontes de origem, o pipeline ou as fontes geradas, confere as fontes do repositório contra um
build novo, valida e publica um release datado (`vAAAA.MM.DD`) com um zip por família;
`update-sources` confere as duas origens toda segunda-feira e abre um pull request quando mudam.

Os releases até `v2026.12.04.3` são de versões anteriores (família única `rnetonetmono`, baseada
no Intel One Mono, no JetBrains Mono ou no Cascadia Mono); o histórico delas continua nos commits
de `main`.
