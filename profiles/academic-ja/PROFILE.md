# Japanese economics writing profile

Profile family: academic-ja. Language: Japanese.

## Use

Form conventions for Japanese research documents and slides. [WRITING](../../runtime/WRITING.md) governs expression, exemplars and completion. Use the [genre registry](../../registry/genre_structures.json) for structural defaults that both languages share.

## 1. Characters and punctuation

- Papers, notes and briefs: 「，．」. Slides: 「、」, with sentence endings taken from the selected slide passages.
- Half-width Latin letters, numerals, operators and intervals; full-width Japanese parentheses. Space between a number and a Latin unit; 年・月・人・件・円・% follow the number directly.
- Quantities in digits; grouping commas from 4 digits, minus 「−」, range 「–」.

## 2. Numbers

- Estimates, standard errors and intervals share scale and decimals; each table column has one precision. Round each value once from the saved figure, and write p < 0.001 when the p-value falls below that threshold.
- Proportion changes in percentage points; give a monetary result's currency, price base year and scale at first use.

## 3. Terms

- Use one standard term for each concept across all output; introduce a needed abbreviation once as 「日本語術語（原語，略語）」.
- Use 推定値 for a number, 推定結果 for results and 推定量 for an estimator; 処置群, 対照群, 識別, 厚生. Retain software and variable spellings; use データ, モデル, パラメータ, クラスター.

## 4. Symbols and equations

- Use standard notation; define work-specific symbols at first use. Number equations throughout and cite 式(1), 表1, 図1, 第2節.

## 5. Tables and figures

- Tables use numbered titles, aligned decimals and labelled panels. Regression tables show coefficients, standard errors, observations and specifications. Set orientation, columns and marks for the specifications shown according to the outlet’s settings.
- Put the selected estimator and standard-error type in table headers; put the saved interval level and type in figure labels.
- Figures: quantity and unit on axes, labelled intervals, vector PDF, panels a/b/c; common scales for comparisons.

## 6. Citations and references

- 著者（年） as subject, （著者 年） for attribution; two Japanese authors joined by ・, three or more by first author and ほか. List every author in references.
- Articles: author, year, title, journal, volume, issue, pages, DOI. Books: author, year, title, publisher. Working papers: author, year, title, series, number, institution, URL.

## 7. Layout

- Papers use `tex/paper`, econsocart, LuaLaTeX, Harano Aji and centred footer page numbers. Place exhibits according to the outlet’s settings.
- Slides use `tex/slides`, 16:9, metropolis and Waseda colours. Type sizes and the body-frame title form follow [S2](../../skills/econ-writing/references/artifact-writing.md#s2-compose-slides) and [S3](../../skills/econ-writing/references/artifact-writing.md#s3-type-sizes-and-templates) of artifact writing.

## 8. Genres

- [Papers](../../skills/econ-writing/references/paper-workflow.md), [talks and materials](../../skills/econ-writing/references/artifact-writing.md), [proposals and pre-analysis plans](../../skills/econ-writing/references/proposals.md).
- Choose a Japanese model by use and research type from the [model index](../../skills/econ-writing/references/models/README.md).
- Use the registry defaults for reading materials, policy memos, meetings and public columns. Write public columns in everyday language.
