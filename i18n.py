"""Offline interface localization using Python's standard gettext module."""
import gettext
import logging
import struct
from pathlib import Path

DEFAULT_LANGUAGE = "en_US"
LANGUAGES = {
    "en_US": "English (United States)",
    "pt_BR": "Português (Brasil)",
}
LANGUAGE_CHOICES = {str(index): code for index, code in enumerate(LANGUAGES, start=1)}
LOCALES_DIRECTORY = Path(__file__).resolve().parent / "locales"
LOG = logging.getLogger("dragonic.i18n")

_language = DEFAULT_LANGUAGE
_translation = gettext.NullTranslations()


def is_supported(language):
    return isinstance(language, str) and language in LANGUAGES


def set_language(language):
    """Select an interface language; missing catalogs fall back to source English."""
    global _language, _translation
    _language = language if is_supported(language) else DEFAULT_LANGUAGE
    try:
        _translation = gettext.translation(
            "dragonic", localedir=LOCALES_DIRECTORY, languages=[_language], fallback=True,
        )
    except (OSError, ValueError, LookupError, struct.error):
        LOG.warning("Unable to read the %s translation catalog; using English.", _language)
        _translation = gettext.NullTranslations()
    return _language


def get_language():
    return _language


def tr(message):
    """Translate at call time so existing imports follow language changes."""
    return _translation.gettext(message)


def mark(message):
    """Mark an English message for extraction without translating it yet."""
    return message
