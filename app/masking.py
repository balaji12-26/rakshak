"""Hide personal details before any text leaves this machine.

Plain regex, no LLM. Each match is replaced by a tag such as [PHONE].
Link domains and rupee amounts are kept because the signs depend on them.

Order matters: the most specific patterns run first, so a 16-digit card is
not half-eaten by the phone rule, and whatever long digit run is left at the
end is treated as a bank account number.
"""
import re

_AMOUNT_BEFORE = re.compile(r"(rs\.?|inr|₹|rupees)\s*$", re.I)


def _keep_amounts(tag: str):
    """Replacement function: leave the digits alone if they are a rupee amount."""
    def swap(m: re.Match) -> str:
        if _AMOUNT_BEFORE.search(m.string[max(0, m.start() - 8):m.start()]):
            return m.group(0)
        return tag
    return swap


_RULES = [
    # email first, so the UPI rule below does not catch it
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), lambda m: "[EMAIL]"),
    # UPI ID: name@bank, no dot after the @
    (re.compile(r"\b[\w.-]{2,}@[a-zA-Z]{2,}\b"), lambda m: "[UPI]"),
    # PAN: 5 letters, 4 digits, 1 letter
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), lambda m: "[PAN]"),
    # OTP: 4-8 digits within a few words of "OTP" or "code", either side
    (re.compile(r"(?i)(\b(?:otp|code)\b\D{0,20})(\d{4,8})\b"), lambda m: m.group(1) + "[OTP]"),
    (re.compile(r"(?i)\b(\d{4,8})(\D{0,20}\b(?:otp|code)\b)"), lambda m: "[OTP]" + m.group(2)),
    # a number that follows the word "account" is an account number, whatever its length
    (re.compile(r"(?i)(\b(?:account|acct|a/c)\b(?: (?:no|number))?\.?:? ?)(\d{9,18})\b"), lambda m: m.group(1) + "[ACCOUNT]"),
    # card: 13-19 digits written in groups of four, or exactly 16 digits together.
    # (Other long unbroken runs cannot be told apart from account numbers, so they fall to [ACCOUNT].)
    (re.compile(r"\b\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{1,7}\b|\b\d{16}\b"), _keep_amounts("[CARD]")),
    # Aadhaar: 12 digits, written 4-4-4 or together
    (re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b"), _keep_amounts("[AADHAAR]")),
    # Indian mobile: optional +91 or 0, then 10 digits starting 6-9
    (re.compile(r"(?<!\d)(?:\+91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}\b"), _keep_amounts("[PHONE]")),
    # bank account: any other run of 9-18 digits
    (re.compile(r"\b\d{9,18}\b"), _keep_amounts("[ACCOUNT]")),
]


def mask(text: str) -> str:
    """Return the text with personal details replaced by tags."""
    for pattern, swap in _RULES:
        text = pattern.sub(swap, text)
    return text
