"""Keyword matcher: the fallback when the LLM is off, fails or returns bad JSON.

It is cruder than the LLM but follows the same rule: count only a REQUEST or
THREAT made to the user. A sentence that warns the user ("never share your
OTP", "the bank never asks for your PIN") is skipped for the "asks" signs.
The negative word has to sit right before the asking verb, so "don't delay,
transfer now" is still a money request.
Covers English plus common Telugu and Hindi words.
"""
import re

from .signs import ALREADY, KNOWN, NO_MESSAGE

_FLAGS = re.I

PATTERNS = {
    "A": r"\b(this is|i am|i'm|calling from|speaking from|we are from|we are)\b.{0,60}\b(police|cbi|customs|cyber ?crime|crime branch|court|rbi|bank|courier|income tax|officer|inspector"
         r"|department|ministry|government|govt|pension office|electricity board|telecom|municipal|collector)\b"
         r"|\b(call|contact|speak to|talk to) (our|the) (officer|department|office)\b"
         r"|పోలీస్|సీబీఐ|కస్టమ్స్|బ్యాంక్ నుండి|బ్యాంకు నుండి|కోర్టు నుండి|శాఖ నుండి|కార్యాలయం నుండి|पुलिस|सीबीआई|बैंक से|विभाग से",
    "B": r"arrest|legal action|case (is |has been )?(filed|registered)|will be (blocked|frozen|suspended|disconnected)"
         r"|(account|sim).{0,20}(freeze|block)|(power|electricity|gas|connection|supply).{0,30}(cut|disconnect)"
         r"|అరెస్ట్|కేసు నమోద|బ్లాక్ అవు|(కరెంట్|విద్యుత్|కనెక్షన్).{0,20}(కట్ (అవు|చేస్త|అయి)|నిలిపి)|बलॉक|ब्लॉक हो|गिरफ्तार|(बिजली|कनेक्शन).{0,20}(कट|काट)",
    "C": r"do not tell anyone|don'?t tell anyone|keep (this|it) (a )?secret|stay on the (call|line)|do not disconnect"
         r"|ఎవరికీ చెప్ప(కండి|వద్దు|కు)|किसी को (मत |न )?बता",
    "D": r"\b(immediately|urgent(ly)?|right now|within \d+ ?(hours?|hrs?|minutes?|mins?)|today itself|last chance|don'?t delay|do not delay|without delay|hurry)\b|వెంటనే|तुरंत|अभी",
    "E": r"\b(transfer|send|pay|deposit)\b.{0,40}(rs\.?|₹|rupees|money|amount|fee|charges?)|processing fee|registration fee"
         r"|\b(transfer|pay)\b,? (it )?(now|immediately|today|right away)\b"
         r"|పంపండి|డబ్బు పంప|पैसे भेज|ट्रांसफर कर",
    "F": r"\b(share|tell|give|send|enter|provide)\b.{0,30}\b(otp|pin|cvv|card (number|details)|aadhaar|password|code)\b|OTP చెప్ప|ओटीपी बता",
    "G": r"\b(install|download)\b.{0,30}\b(app|apk|anydesk|teamviewer)\b|anydesk|teamviewer|screen ?shar"
         r"|\b(click|open|visit|tap|update it at|update at)\b.{0,40}https?://|\b(click|open|tap)\b.{0,20}\blink\b"
         r"|యాప్ ఇన్‌స్టాల్|లింక్ (తెరవ|క్లిక్)|ऐप इंस्टॉल|इंस्टॉल करें|लिंक पर क्लिक",
    "H": r"\b(won|winner|lottery|lucky draw|prize|jackpot|double your money|guaranteed returns)\b|లాటరీ|బహుమతి గెలు|लॉटरी|इनाम",
    "I": r"\bkyc\b|\b(account|card|sim)\b.{0,20}\bexpir|కేవైసీ|केवाईसी",
}
_COMPILED = {code: re.compile(p, _FLAGS) for code, p in PATTERNS.items()}

# Advice to the user, not a request from a scammer: a negative word directly before
# an asking verb ("never share", "do not click", "will never ask").
_WARNING = re.compile(
    r"\b(never|do not|don'?t|does not|doesn'?t|will not|won'?t)\s+(ever\s+)?"
    r"(share|give|tell|send|pay|transfer|click|open|install|download|disclose|reveal|enter|provide|asks?|respond)\b", re.I)
# A delivery code handed to the delivery person at the door is normal, not sign F.
_DELIVERY = re.compile(r"delivery (agent|partner|person|executive|boy)|at (your|the) door|at the time of delivery", re.I)
_ASKS = {"E", "F", "G"}
# The sender presents as family or someone the person knows (changes the advice, not the score).
_KNOWN = re.compile(r"\b(amma|nanna|anna|akka|tammudu|chelli|thatha|ammamma|nanamma|mummy|daddy|mom|dad|papa|bhaiya|didi|beta|grandma|grandpa)\b"
                    r"|అమ్మ|నాన్న|అన్నయ్య|అక్క|తమ్ముడు|చెల్లి|తాత|माँ|पापा|भैया|दीदी|बेटा", re.I)

# ---- "it has already happened": the person reports their own loss ---------------------
# What happened -> first-person, past-tense phrases (English, then Telugu).
_ALREADY = {
    "money_sent": r"\b(i|we)\b.{0,25}\b(lost|sent|paid|transferred|deposited)\b|\bmoney (is |has |got )?gone\b"
                  r"|\b(got |was |were )?(debited|deducted) (after|from my)\b|\bmy money\b.{0,20}\b(gone|lost|taken)\b"
                  r"|డబ్బు పోయింది|డబ్బులు పోయాయి|పంపేశాను|పంపించేశాను|డబ్బు కట్ అయ్యింది",
    "otp_or_pin_shared": r"\b(i|we)\b.{0,25}\b(told|shared|gave|sent|entered)\b.{0,25}\b(otp|pin|cvv|password|card (number|details))\b"
                         r"|(OTP|ఓటీపీ|PIN|పిన్) చెప్పేశాను|(OTP|ఓటీపీ) ఇచ్చేశాను",
    "app_installed_or_screen_shared": r"\b(i|we)\b.{0,25}\b(installed|downloaded)\b|\b(i|we)\b.{0,25}\bshared (my|the|our) screen\b"
                                      r"|\bmade me install\b|ఇన్‌స్టాల్ చేశాను|ఇన్‌స్టాల్ చేసేశాను",
    "link_details_entered": r"\b(i|we)\b.{0,60}\b(entered|typed|filled|submitted)\b.{0,30}\b(details|card|account|password|form)\b|వివరాలు ఇచ్చేశాను",
}
_ALREADY = {k: re.compile(v, re.I) for k, v in _ALREADY.items()}
# It did not actually happen, or it is the sender of a message speaking, not the person.
_NOT_YET = re.compile(r"\b(almost|nearly|about to|was going to|did ?n[o']t|didnt|have ?n[o']t|not yet|refused|but i did not)\b"
                      r"|\b(to|into) your\b|చెప్పలేదు|పంపలేదు|ఇవ్వలేదు|చేయలేదు", re.I)
# Nothing to check: a greeting, or a question put to the assistant.
_QUESTION = re.compile(r"\b(is (this|it|that)|was (this|it|that)|what should i|how do i|what is this|who are you)\b", re.I)

# Split on sentence ends, but not on the dots inside links or amounts.
_SENTENCE = re.compile(r"(?<=[.!?।])\s+|\n+")


def match(text: str) -> dict[str, str]:
    """Return {sign code: quoted evidence} for every sign found."""
    found: dict[str, str] = {}
    for sentence in _SENTENCE.split(text):
        is_warning = bool(_WARNING.search(sentence))
        for code, pattern in _COMPILED.items():
            if code in found or (is_warning and code in _ASKS):
                continue
            if code == "F" and _DELIVERY.search(sentence):
                continue
            m = pattern.search(sentence)
            if m:
                found[code] = m.group(0).strip()
    if _KNOWN.search(text):
        found[KNOWN] = ""
    # Checked before scoring (see signs.verdict): has it already happened, or is there nothing to check?
    happened = [what for sentence in _SENTENCE.split(text) if not _NOT_YET.search(sentence)
                for what, pattern in _ALREADY.items() if pattern.search(sentence)]
    if happened:
        found[ALREADY] = ",".join(dict.fromkeys(happened))
    elif not any(code in PATTERNS for code in found) and KNOWN not in found and (len(text.split()) <= 6 or _QUESTION.search(text)):
        found[NO_MESSAGE] = ""
    return found
