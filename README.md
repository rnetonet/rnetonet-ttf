# rnetonetmono

**rnetonetmono** é o [Cascadia Mono](https://github.com/microsoft/cascadia-code) da Microsoft,
instanciado da fonte variável com o hinting VTT original, em quatro estilos estáticos e com o zero
cortado de fábrica. Nenhum contorno é redesenhado e nenhum hinting é refeito.

| rnetonetmono | Cascadia Mono |
|---|---|
| Regular / Italic | SemiLight (wght 350) |
| Bold / Bold Italic | Regular (wght 400) |

```
sources/        Cascadia Mono variável (normal e itálico) e licença (ver sources/SOURCES.md)
rnetonetmono/   rnetonetmono-Regular.ttf, -Italic.ttf, -Bold.ttf, -BoldItalic.ttf
pipeline/       update_sources.py, build.py, validate.py
```

## Instalar

Os quatro `.ttf` de `rnetonetmono/` são o produto final, também publicados em zip na página de
[releases](../../releases). No VS Code: `"editor.fontFamily": "rnetonetmono"`.

## O que o build faz

- **Instancia a variável, não usa as estáticas do zip.** O hinting da fonte variável foi feito pela
  Microsoft no VTT; as estáticas que ela distribui usam ttfautohint. O programa de hinting é o mesmo
  em todos os pesos e só os valores de controle (`cvt `) variam; o instanciador aplica a variação
  dos contornos e dos valores de controle no peso exato.
- **Liga o zero cortado (ss19) de fábrica.** Os glifos `zero` e `zero.zero` trocam de lugar
  (contorno, hinting e largura juntos), então o zero cortado é o padrão em qualquer programa,
  mesmo sem suporte a recursos OpenType. O ss19 e o recurso `zero` ficam vazios.
- **Troca os metadados.** Nomes do rnetonetmono; peso 400/700 e bits de estilo de uma família
  Regular/Italic/Bold/Bold Italic; saem a marca registrada da Microsoft, os rótulos de eixos, a
  `STAT` e a `DSIG`. Copyright, versão, designer e licença ficam.

`pipeline/validate.py` confere contra a variável: `fpgm`, `prep`, `gasp` e as instruções de cada
glifo byte a byte; o `cvt ` contra um segundo cálculo independente (`varLib.mutator`); a
renderização com hinting de cada caractere no FreeType, de 11 a 28 px, em tons de cinza e
ClearType; e o shaping no HarfBuzz com o ss19.

## Licença

O Cascadia usa a **SIL Open Font License 1.1** com nome reservado **"Cascadia Code"**, que não
aparece em nenhum nome do rnetonetmono. O `sources/LICENSE` vai junto em todo zip de release.

## Build

```sh
uv run pipeline/update_sources.py   # último release do Cascadia -> sources/
uv run pipeline/build.py            # -> rnetonetmono/
uv run pipeline/validate.py
```

O build é reprodutível. GitHub Actions: `release` regera a cada push em `main` que toque as fontes
de origem, o pipeline ou as fontes geradas, confere as fontes do repositório contra um build novo,
valida e publica um release datado (`vAAAA.MM.DD`); `update-sources` confere o Cascadia toda
segunda-feira e abre um pull request quando sai um release novo.

Os releases até `v2026.12.05` são de versões anteriores (Intel One Mono, JetBrains Mono e outras
combinações do Cascadia); o histórico delas continua nos commits de `main`.
