"""The rulebook: nine warning signs, their weights, and the scoring rule.

The LLM (or the keyword matcher) only says which signs are present.
The risk level is always decided here, in plain Python, so it is the same
every time and can be unit tested.
"""

# code: (weight, short label, reason in Telugu, reason in English)
SIGNS = {
    "E": (3, "Asks to move money", "డబ్బు పంపమని అడుగుతున్నారు.", "They ask you to send money."),
    "F": (3, "Asks for OTP, PIN or card details", "OTP, PIN లేదా కార్డ్ వివరాలు అడుగుతున్నారు.", "They ask for an OTP, PIN or card details."),
    "G": (3, "Asks to install an app or open a link", "యాప్ ఇన్‌స్టాల్ చేయమని లేదా లింక్ తెరవమని అడుగుతున్నారు.", "They ask you to install an app or open a link."),
    "A": (2, "Claims to be an authority", "పోలీస్, బ్యాంక్ లేదా ప్రభుత్వ అధికారి అని చెప్పుకుంటున్నారు.", "They claim to be police, bank or government."),
    "B": (2, "Threat", "అరెస్ట్ చేస్తామని, ఖాతా ఆపేస్తామని లేదా కనెక్షన్ కట్ చేస్తామని బెదిరిస్తున్నారు.", "They threaten arrest, a case, a block or a cut-off."),
    "C": (2, "Demands secrecy", "ఎవరికీ చెప్పవద్దని అంటున్నారు.", "They want you to keep it secret."),
    "D": (1, "Urgency", "వెంటనే చేయమని తొందరపెడుతున్నారు.", "They are rushing you."),
    "H": (1, "Too-good offer", "నమ్మలేనంత పెద్ద లాభం ఆశ చూపుతున్నారు.", "The offer is too good to be true."),
    "I": (1, "KYC or expiry notice", "KYC లేదా ఖాతా గడువు ముగుస్తుందని అంటున్నారు.", "They say your KYC or account is expiring."),
}

# Not a sign and never scored: a marker the engines add next to the signs when the sender
# presents as family or someone the person knows. It only changes the advice (see reply.py).
KNOWN = "_known_person"
# Two more markers, checked BEFORE scoring (see verdict()):
#   ALREADY     the person says the harm has already happened to them. The value lists what:
#               money_sent, otp_or_pin_shared, app_installed_or_screen_shared, link_details_entered
#   NO_MESSAGE  there is no message or call to check: a greeting, a general question, chit-chat
ALREADY = "_already_affected"
NO_MESSAGE = "_no_message"
HAPPENED = {
    "money_sent": "Money was sent",
    "otp_or_pin_shared": "An OTP or PIN was shared",
    "app_installed_or_screen_shared": "An app was installed or the screen was shared",
    "link_details_entered": "Details were entered on a link",
}

ASKS = {"E", "F", "G"}        # they want something from you
PRESSURE = {"A", "B", "C"}    # they lean on you to get it

# The four yes/no questions, in order, and the sign each "yes" stands for.
QUESTIONS = [
    ("A", "Did they claim to be police, bank or government?", "వాళ్లు పోలీస్, బ్యాంక్ లేదా ప్రభుత్వం అని చెప్పారా?"),
    ("C", "Did they tell you not to tell anyone?", "ఎవరికీ చెప్పవద్దని అన్నారా?"),
    ("B", "Did they threaten you or say it is urgent?", "బెదిరించారా లేదా వెంటనే చేయమన్నారా?"),
    ("E", "Did they ask for money, an OTP or an app install?", "డబ్బు, OTP లేదా యాప్ ఇన్‌స్టాల్ అడిగారా?"),
]


def counted(codes) -> set[str]:
    """The signs that count towards the score.

    Sign A (claims to be police, bank, ...) counts only when at least one other
    sign is present. A sender name or signature on a routine alert is not
    impersonation, so A on its own scores 0 and is dropped.
    """
    codes = {c for c in codes if c in SIGNS}
    return set() if codes == {"A"} else codes


def score(codes) -> tuple[int, str]:
    """Return (total points, risk) for a set of sign codes.

    high   = total >= 5, or any of E/F/G together with any of A/B/C
    medium = total 2 to 4
    low    = under 2
    Sign A alone scores 0 (see counted()).
    """
    codes = counted(codes)
    total = sum(SIGNS[c][0] for c in codes)
    if total >= 5 or (codes & ASKS and codes & PRESSURE):
        return total, "high"
    if total >= 2:
        return total, "medium"
    return total, "low"


def by_weight(codes) -> list[str]:
    """The signs that count, heaviest first, in a stable order."""
    order = list(SIGNS)
    return sorted(counted(codes), key=lambda c: (-SIGNS[c][0], order.index(c)))


def verdict(found: dict) -> tuple[int, str]:
    """The final result for what an engine found: (points, result type).

    Checked in this order, before any scoring:
      "act_now"  the person reports that it has already happened. Never low or medium.
      "none"     nothing to check (a greeting or a general question) and no signs: a help reply.
    Otherwise the scored risk: "high", "medium" or "low".
    """
    total, risk = score(found)
    if ALREADY in found:
        return total, "act_now"
    if NO_MESSAGE in found and not counted(found):
        return 0, "none"
    return total, risk
