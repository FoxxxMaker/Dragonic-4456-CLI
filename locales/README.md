# Interface translations

Dragonic uses the Python standard library's `gettext`. The source messages are
American English (`en_US`); the Brazilian Portuguese (`pt_BR`) translation is
in `pt_BR/LC_MESSAGES/dragonic.po` and its compiled `.mo` catalog.

Choose **Language / Idioma** from the main menu (option 6). The selected
interface language is saved as `language` in `Config.json`. A missing
translation falls back to English. The model's system prompt, saved chat
contents, command syntax, and MCP schemas are independent of the interface
language. Technical log event messages remain in English, although error details
may reflect the selected language. Installer and standalone diagnostic scripts remain in
English.

## Updating the catalog

Edit `dragonic.po`, keeping named format placeholders such as `{value}` intact.
Compile it with GNU gettext:

```sh
msgfmt -c locales/pt_BR/LC_MESSAGES/dragonic.po -o locales/pt_BR/LC_MESSAGES/dragonic.mo
```

Alternatively, install Babel in a development environment and run:

```sh
pybabel compile -d locales -D dragonic -l pt_BR
```

Babel and GNU gettext are development tools only. They are not required to run
Dragonic. In a clean checkout, extract Python messages with
`pybabel extract -k tr -k mark -k translate -o locales/dragonic.pot .`;
also maintain the display descriptions from `Commands.json` and common Python
arithmetic error strings in the catalog. Commit both the source and the compiled
catalog when updating a translation. To add a new language, register its code
and native display name in `i18n.LANGUAGES` and place its catalog under the
corresponding locale directory.
