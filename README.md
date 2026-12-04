# rnetonetmono

**rnetonetmono** é o [Intel One Mono](https://github.com/intel/intel-one-mono) com outro nome, e
nada mais. Os oito estilos do original, com o hinting VTT feito à mão pela Intel:

| rnetonetmono | Arquivo do Intel One Mono |
|---|---|
| Light / Light Italic | `IntelOneMono-Light.ttf` / `-LightItalic.ttf` |
| **Regular** / Italic | `IntelOneMono-Regular.ttf` / `-Italic.ttf` |
| Medium / Medium Italic | `IntelOneMono-Medium.ttf` / `-MediumItalic.ttf` |
| **Bold** / Bold Italic | `IntelOneMono-Bold.ttf` / `-BoldItalic.ttf` |

```
sources/          TTFs do Intel One Mono, copiados do original (ver sources/SOURCES.md)
rnetonetmono/     rnetonetmono-Light.ttf ... rnetonetmono-BoldItalic.ttf (8 arquivos)
pipeline/         update_sources.py, build.py, validate.py
```

## Instalar

Os oito `.ttf` de `rnetonetmono/` são o produto final, também publicados em zip na página de
[releases](../../releases). No VS Code: `"editor.fontFamily": "rnetonetmono"` (ligaduras:
`"editor.fontLigatures": true`). Light e Medium aparecem como famílias `rnetonetmono Light` e
`rnetonetmono Medium` em programas mais antigos, como no original.

## O que muda

Só os nomes. Em cada registro da tabela `name`, "Intel One Mono" vira "rnetonetmono" e
"IntelOneMono" vira "rnetonetmono" (família, estilo, nome completo, nome PostScript, ID único,
família tipográfica). A assinatura digital (`DSIG`) sai, porque a da Intel deixa de valer quando
qualquer byte muda.

Contornos, hinting, ligaduras, métricas, pesos e bits de estilo continuam byte a byte iguais.
`pipeline/validate.py` falha se qualquer outra coisa mudar.

## Licença e nome

O Intel One Mono usa a **SIL Open Font License 1.1** com **nome reservado "Intel"**: uma versão
modificada não pode usar "Intel" no nome da fonte. Por isso o validador falha se "Intel" sobrar em
algum nome; o copyright e a licença, que citam a Intel, ficam como estão, como a OFL exige. O
`sources/OFL.txt` vai junto em todo zip de release.

## Build

```sh
uv run pipeline/update_sources.py   # main do Intel One Mono -> sources/
uv run pipeline/build.py            # renomeia -> rnetonetmono/
uv run pipeline/validate.py         # falha se algo além dos nomes mudou
```

O build é reprodutível. GitHub Actions: `release` regera a cada push em `main` que toque as fontes
de origem, o pipeline ou as fontes geradas, confere as fontes do repositório contra um build novo,
valida e publica um release datado (`vAAAA.MM.DD`); `update-sources` confere o Intel One Mono toda
segunda-feira e abre um pull request quando as fontes mudam.

Os releases até `v2026.12.04.2` são de versões anteriores, baseadas no JetBrains Mono e no Cascadia
Mono; o histórico delas continua nos commits de `main`.
