"""Small privacy helpers used when storing human-reviewed catalogue labels."""
import re


_ID_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){11,15}\d(?!\d)")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[ -]?){9,14}\d(?!\w)")


def redact(text):
    """Redact long identity-like numbers and phone-like sequences from excerpts."""
    value = str(text or "")
    value = _ID_NUMBER.sub("[REDACTED ID]", value)
    return _PHONE.sub("[REDACTED NUMBER]", value)
