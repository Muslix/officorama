# Lizenzen

Officorama steht unter der [MIT-Lizenz](../../LICENSE). Nachgesehen am 31.12.2026 in den Paketen selbst (`uv.lock`), alles passt dazu. Wer eine Abhängigkeit, ein Bild, einen Klang oder fremden Code dazunimmt, trägt es hier ein.

## Im Repo und im Release

| Was | Lizenz | Woher |
| --- | --- | --- |
| Schrift Bricolage Grotesque, auf lateinische Zeichen gekürzt | SIL OFL 1.1, kein reservierter Name | [ateliertriay/bricolage](https://github.com/ateliertriay/bricolage), Text in `static/fonts/OFL-BricolageGrotesque.txt` |
| Schrift Onest, ebenso gekürzt | SIL OFL 1.1, kein reservierter Name | [googlefonts/onest](https://github.com/googlefonts/onest), Text in `static/fonts/OFL-Onest.txt` |
| Raum, Personen, Symbole, `officorama.ico` | MIT | selbst gemacht |
| Bilder, Klänge und Filme unter `vorfuehrung/` | MIT | selbst gemacht; die `CREDITS.md` dort ist erfunden |

Fremder Code ist nicht dabei. Von anderen Projekten sind nur Methoden übernommen ([Vorbilder](../vorbilder.md)), auch von werkbuch (MIT).

## Pakete, die das Programm braucht

Sie liegen nicht im Repo und nicht im Release: `uv` lädt sie beim Einrichten von PyPI, jedes mit seiner Lizenz.

| Lizenz | Pakete |
| --- | --- |
| MIT | fastapi, pydantic, pydantic-core, annotated-doc, annotated-types, anyio, h11, tinytag, typing-inspection |
| MIT-CMU | pillow |
| BSD-3-Clause | click, idna, psutil, starlette, uvicorn, colorama (nur Windows) |
| Apache-2.0 | opentelemetry-api |
| PSF-2.0 | typing-extensions |

## Nur zum Entwickeln und Prüfen

Sie gehören nicht zum Programm. Die meisten stehen unter MIT, BSD oder Apache-2.0. Drei haben andere Lizenzen, die nur für sie selbst gelten: hypothesis und das in axe-playwright-python enthaltene axe-core unter MPL-2.0, text-unidecode wahlweise unter der Artistic License oder der GPL.
