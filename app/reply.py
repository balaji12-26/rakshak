"""Build the reply the person sees and hears.

Shape: risk level, 2-3 reasons in simple spoken Telugu, a next step that matches
what was asked for, then the same in English. The word "s-a-f-e" is never used: a low result only says
that no warning signs were found yet.
"""
from . import config
from .signs import SIGNS, by_weight

HEAD = {
    "high": ("ప్రమాదం ఎక్కువ. ఇది మోసం కావచ్చు.", "High risk. This may be a scam."),
    "medium": ("జాగ్రత్త. ఇది అనుమానంగా ఉంది.", "Medium risk. This looks suspicious."),
    "low": ("ఇప్పటివరకు ప్రమాద సంకేతాలు కనిపించలేదు. అయినా ఒకసారి నిర్ధారించుకోండి.",
            "No warning signs found yet. Still verify."),
}
# What to refuse, by the sign that was found. Heaviest first; at most two are used.
REFUSE = {
    "E": ("డబ్బు పంపకండి.", "Do not send money."),
    "F": ("OTP, PIN లేదా కార్డ్ వివరాలు ఎవరికీ చెప్పకండి.", "Do not share the OTP, PIN or card details."),
    "G": ("యాప్ ఇన్‌స్టాల్ చేయకండి, లింక్ తెరవకండి.", "Do not install the app or open the link."),
}
# Money is the only thing asked for, and it reads like family or someone they know: it may
# well be real, so do not tell them to hang up. Tell them how to make sure.
CALL_FIRST = ("పంపే ముందు, మీ దగ్గర ఉన్న నంబర్‌కు మీరే ఫోన్ చేసి అడగండి.",
              "Before sending, call them yourself on the number you already have.")
END_CALL = ("ఫోన్ కట్ చేసి మీ కుటుంబ సభ్యులకు చెప్పండి.", "End the call and tell a family member.")
# Used when none of E, F, G was found.
NEXT = {
    "high": ("వాళ్లు చెప్పినట్టు చేయకండి. " + END_CALL[0], "Do not do what they ask. " + END_CALL[1]),
    "medium": ("తొందరపడకండి. అధికారిక నంబర్‌కు మీరే ఫోన్ చేసి అడగండి.",
               "Do not rush. Call the official number yourself and ask."),
    "low": ("అనుమానం ఉంటే అధికారిక నంబర్‌కు ఫోన్ చేసి అడగండి.",
            "If in doubt, call the official number and ask."),
}
MONEY_GONE = ("డబ్బు ఇప్పటికే పంపి ఉంటే వెంటనే 1930కి ఫోన్ చేయండి.",
              "If money already moved, call 1930 now.")


def family_money(codes, known: bool) -> bool:
    """True when the only sign is a money request and the sender reads like a known person."""
    return known and by_weight(codes) == ["E"]


def next_step(risk: str, codes, known: bool = False) -> tuple[list[str], list[str]]:
    """The advice lines (Telugu, English), matched to what was actually asked for.

    E, F or G found: the top one or two "do not ..." lines, then "End the call and
    tell a family member". Otherwise the general line for that risk level.
    The 1930 line is added only on high risk when money was asked for (sign E).
    Family asking for money and nothing else: "call them yourself first", and no "End the call".
    """
    if family_money(codes, known):
        return [CALL_FIRST[0]], [CALL_FIRST[1]]
    asks = [c for c in by_weight(codes) if c in REFUSE][:2]
    if asks:
        te = [REFUSE[c][0] for c in asks] + [END_CALL[0]]
        en = [REFUSE[c][1] for c in asks] + [END_CALL[1]]
    else:
        te, en = [NEXT[risk][0]], [NEXT[risk][1]]
    if risk == "high" and "E" in asks:
        te.append(MONEY_GONE[0])
        en.append(MONEY_GONE[1])
    return te, en


def sentences(risk: str, codes, known: bool = False) -> tuple[list[str], list[str]]:
    """The reply as lists of sentences (Telugu, English). The first one is the opening line."""
    top = by_weight(codes)[:3]
    step_te, step_en = next_step(risk, codes, known)
    te = [HEAD[risk][0]] + [SIGNS[c][2] for c in top] + step_te
    en = [HEAD[risk][1]] + [SIGNS[c][3] for c in top] + step_en
    return te, en


def build(risk: str, codes, known: bool = False) -> tuple[str, str]:
    """Return (reply in Telugu, reply in English)."""
    te, en = sentences(risk, codes, known)
    return " ".join(te), " ".join(en)


# ---- the spoken reply: shorter than the text, for an elderly listener ------------------
# Shorter wordings used only for speech, where the written sentence is long to listen to.
# Written sentence -> spoken sentence. Anything not listed is spoken as written.
SPOKEN = {
    SIGNS["F"][2]: "OTP లేదా PIN అడుగుతున్నారు.",
    SIGNS["G"][2]: "యాప్ లేదా లింక్ తెరవమని అడుగుతున్నారు.",
    SIGNS["A"][2]: "అధికారి అని చెప్పుకుంటున్నారు.",
    SIGNS["B"][2]: "మిమ్మల్ని బెదిరిస్తున్నారు.",
    SIGNS["I"][2]: "KYC గడువు ముగుస్తుందని అంటున్నారు.",
    REFUSE["F"][0]: "OTP ఎవరికీ చెప్పకండి.",
    REFUSE["G"][0]: "యాప్, లింక్ తెరవకండి.",
    # The helpline number is written as separate digit words. Written as "1930" the voice
    # reads it as "one thousand nine hundred and thirty", which nobody would dial.
    MONEY_GONE[0]: "డబ్బు పంపి ఉంటే ఒకటి, తొమ్మిది, మూడు, సున్నా నంబర్‌కు ఫోన్ చేయండి.",
    END_CALL[0]: "మీ కుటుంబానికి చెప్పండి.",
}
SAY_NO = "వాళ్లు చెప్పినట్టు చేయకండి."                    # high risk, nothing specific was asked for
CALL_OFFICIAL = "అధికారిక నంబర్‌కు మీరే ఫోన్ చేయండి."      # medium risk, nothing specific was asked for


def spoken(risk: str, codes, known: bool = False) -> list[str]:
    """The Telugu sentences to SPEAK. The text reply stays complete; this is the short version.

    high    opening line + the single heaviest reason + one action + "tell your family"
            (+ the 1930 line only when money was asked for, sign E)       about 10-12 s
    medium  opening line + the heaviest reason + one action                about 8 s
    low     the opening line only                                          about 7 s
    The first item is always the opening line, so your own recording can replace it.
    """
    say = lambda text: SPOKEN.get(text, text)
    if risk == "low":
        return [HEAD["low"][0]]
    top = by_weight(codes)
    asks = [c for c in top if c in REFUSE]
    parts = [HEAD[risk][0]]
    if top:
        parts.append(say(SIGNS[top[0]][2]))
    if family_money(codes, known):
        return parts + [CALL_FIRST[0]]
    if asks:
        parts.append(say(REFUSE[asks[0]][0]))
    else:
        parts.append(SAY_NO if risk == "high" else CALL_OFFICIAL)
    if risk == "high":
        parts.append(say(END_CALL[0]))
        if "E" in top:
            parts.append(say(MONEY_GONE[0]))
    return parts


def all_spoken() -> list[str]:
    """Every sentence spoken() can return, so they can all be generated ahead of time."""
    texts = [te for te, _ in HEAD.values()]
    texts += [SPOKEN.get(s[2], s[2]) for s in SIGNS.values()]
    texts += [SPOKEN.get(te, te) for te, _ in REFUSE.values()]
    texts += [SAY_NO, CALL_OFFICIAL, CALL_FIRST[0], SPOKEN[END_CALL[0]], SPOKEN[MONEY_GONE[0]]]
    texts += ACT_NOW_SPOKEN
    return list(dict.fromkeys(texts))


# ---- ACT NOW: the person says it has already happened ----------------------------------
ACT_NOW_HEAD = ("వెంటనే చర్య తీసుకోండి. ఆలస్యం చేయకండి.", "ACT NOW. Do not wait.")
ACT_NOW_STEPS = [
    ("వెంటనే సైబర్ హెల్ప్‌లైన్ 1930కి ఫోన్ చేయండి. ఎంత త్వరగా చెబితే డబ్బు ఆపే అవకాశం అంత ఎక్కువ.",
     "Call the cyber helpline 1930 immediately. Faster reporting improves the chance of freezing the money."),
    ("మీ బ్యాంక్ అధికారిక నంబర్‌కు ఫోన్ చేసి ఖాతా లేదా కార్డ్ బ్లాక్ చేయమని అడగండి.",
     "Call your bank's official number and ask them to block the account or card."),
    ("యాప్ ఇన్‌స్టాల్ చేసి ఉంటే లేదా స్క్రీన్ షేర్ చేసి ఉంటే: ఇంటర్నెట్ ఆఫ్ చేసి, ఆ యాప్ తీసేయండి.",
     "If you installed an app or shared your screen: switch off internet, uninstall the app."),
    ("మెసేజ్‌లు, కాల్ వివరాలు తొలగించకండి. సమయం, మొత్తం, ట్రాన్సాక్షన్ ID రాసి పెట్టుకోండి.",
     "Do not delete the messages or call details; note the time, amount and transaction ID."),
    ("cybercrime.gov.in లో కూడా ఫిర్యాదు చేయవచ్చు.", "You can also report at cybercrime.gov.in."),
    ("ఇప్పుడే మీ కుటుంబ సభ్యులకు చెప్పండి.", "Tell a family member now."),
]
# Spoken ACT NOW: the helpline (as separate digit words), the bank, the family. About 12 seconds.
ACT_NOW_SPOKEN = [
    "వెంటనే ఒకటి, తొమ్మిది, మూడు, సున్నా నంబర్‌కు ఫోన్ చేయండి.",
    "మీ బ్యాంక్‌కు ఫోన్ చేసి ఖాతా బ్లాక్ చేయించండి.",
    SPOKEN[END_CALL[0]],
]
# Nothing to check (a greeting or a general question): a short help message, no risk level.
HELP = ("మీకు వచ్చిన మెసేజ్‌ను ఇక్కడ ఫార్వర్డ్ చేయండి, లేదా దాని స్క్రీన్‌షాట్ పంపండి, లేదా నాలుగు ప్రశ్నలకు జవాబివ్వండి (Telegram లో /check).",
        "Please forward the message you received, or send a screenshot of it, or answer the four questions (/check in Telegram).")


def act_now() -> tuple[str, str]:
    """The ACT NOW reply (Telugu, English): a heading and six numbered steps, one per line."""
    te = [ACT_NOW_HEAD[0]] + [f"{n}. {step[0]}" for n, step in enumerate(ACT_NOW_STEPS, 1)]
    en = [ACT_NOW_HEAD[1]] + [f"{n}. {step[1]}" for n, step in enumerate(ACT_NOW_STEPS, 1)]
    return "\n".join(te), "\n".join(en)


def audio_file(risk: str):
    """Path of the pre-recorded reply for this risk level, if someone has put one in /audio."""
    for ext in (".mp3", ".ogg", ".m4a", ".wav"):
        path = config.AUDIO_DIR / f"{risk}{ext}"
        if path.exists():
            return path
    return None
