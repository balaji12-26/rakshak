"""Unit tests for the parts that must never change by accident:
scoring, masking, the four questions, the keyword fallback and reply wording.

    .venv/bin/python -m pytest tests -q
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

# keep test runs out of the real log
os.environ.setdefault("RAKSHAK_DB", os.path.join(tempfile.gettempdir(), "rakshak_test.db"))
os.environ["RAKSHAK_TTS"] = "off"        # unit tests never call Sarvam
os.environ["ANTHROPIC_API_KEY"] = ""     # unit tests never call the LLM: they exercise the keyword engine and the rules

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import keywords, pipeline, reply, tts  # noqa: E402


async def _no_network(text):
    raise AssertionError("a unit test tried to generate Sarvam audio")


tts._generate = _no_network              # belt and braces: even if TTS were on, tests cannot call Sarvam
from app.masking import mask  # noqa: E402
from app.signs import SIGNS, score  # noqa: E402


def by_weight_codes(found):
    from app.signs import by_weight
    return by_weight(found)


def answers_check(answers, source="test"):
    return asyncio.run(pipeline.check_answers(answers, source=source))


# ---- scoring ----------------------------------------------------------------

def test_weights():
    assert {c: SIGNS[c][0] for c in SIGNS} == {"E": 3, "F": 3, "G": 3, "A": 2, "B": 2, "C": 2, "D": 1, "H": 1, "I": 1}


def test_low_is_under_two():
    assert score([]) == (0, "low")
    assert score(["D"]) == (1, "low")


def test_sign_A_alone_scores_nothing():
    assert score(["A"]) == (0, "low")
    assert answers_check([True, False, False, False], source="test")["signs"] == []


def test_sign_A_counts_with_any_other_sign():
    for other in "BCDEFGHI":
        total, _ = score(["A", other])
        assert total == 2 + SIGNS[other][0]
    assert score(["A", "D"]) == (3, "medium")


def test_medium_is_two_to_four():
    assert score(["B"]) == (2, "medium")
    assert score(["E"]) == (3, "medium")
    assert score(["A", "B"]) == (4, "medium")
    assert score(["E", "D"]) == (4, "medium")


def test_high_at_five_or_more():
    assert score(["E", "D", "H"]) == (5, "high")
    assert score(["A", "B", "D"]) == (5, "high")


def test_high_when_an_ask_meets_pressure():
    for ask in "EFG":
        for pressure in "ABC":
            assert score([ask, pressure])[1] == "high"


def test_unknown_codes_are_ignored():
    assert score(["Z", "D"]) == (1, "low")


# ---- the four questions -------------------------------------------------------

def test_questions_map_to_A_C_B_E():
    result = answers_check([True, True, True, True], source="test")
    assert {s["code"] for s in result["signs"]} == {"A", "C", "B", "E"}
    assert result["risk"] == "high" and result["engine"] == "questions"


def test_all_no_is_low():
    assert answers_check([False] * 4, source="test")["risk"] == "low"


def test_only_money_is_medium():
    assert answers_check([False, False, False, True], source="test")["risk"] == "medium"


# ---- masking -------------------------------------------------------------------

def test_masks_each_kind():
    assert mask("call 9876543210 now") == "call [PHONE] now"
    assert mask("call +91 98765 43210") == "call [PHONE]"
    assert mask("your OTP is 482913") == "your OTP is [OTP]"
    assert mask("482913 is your OTP") == "[OTP] is your OTP"
    assert mask("Aadhaar 4821 7765 9034") == "Aadhaar [AADHAAR]"
    assert mask("card 4111 1111 1111 1111") == "card [CARD]"
    assert mask("account 50210004881234") == "account [ACCOUNT]"
    assert mask("to account 502100048812 now") == "to account [ACCOUNT] now"      # 12 digits, but called an account
    assert mask("A/c no. 123456789012") == "A/c no. [ACCOUNT]"
    assert mask("pay to ramesh@okaxis") == "pay to [UPI]"
    assert mask("PAN ABCDE1234F") == "PAN [PAN]"
    assert mask("mail me at ravi.k@example.com") == "mail me at [EMAIL]"


def test_keeps_amounts_and_link_domains():
    text = "Pay Rs 2,00,000 or Rs 250000 at http://kyc-update-bank.in/verify"
    assert mask(text) == text


# ---- keyword fallback ------------------------------------------------------------

def test_bank_warning_is_not_a_request():
    alert = "Rs 1,250.00 debited from A/c XX4521. The bank never asks for your OTP. Never share your OTP with anyone."
    assert keywords.match(alert) == {}


def test_real_request_is_caught():
    found = keywords.match("I am calling from the bank. Please share the OTP now.")
    assert "A" in found and "F" in found


def test_negative_word_only_cancels_its_own_verb():
    assert "E" in keywords.match("Don't delay, transfer now")
    assert "E" in keywords.match("Do not wait. Pay Rs 5,000 to this number.")
    assert "E" not in keywords.match("Do not transfer money to anyone who calls you.")
    assert "F" not in keywords.match("We will never ask for your OTP or PIN.")


def test_delivery_code_at_the_door_is_not_an_otp_request():
    assert "F" not in keywords.match("Share OTP [OTP] with the delivery agent at your door.")
    assert "F" in keywords.match("Share the OTP with me now.")


def test_power_cut_threat_is_sign_B_but_paying_a_bill_is_not():
    assert "B" in keywords.match("ఈ రోజు రాత్రి 9:30కి మీ కరెంట్ కట్ అవుతుంది.")
    assert "B" in keywords.match("Your electricity will be cut tonight.")
    assert "B" not in keywords.match("రేపు ఉదయం కరెంట్ బిల్లు కట్టడానికి వెళ్దాం.")      # "kattadaniki" = to pay


# ---- "it already happened" and "nothing to check" -----------------------------------------

def result_type(text):
    from app.signs import verdict
    from app.masking import mask as _mask
    return verdict(keywords.match(_mask(text)))[1]


def test_reported_loss_is_act_now_never_low():
    for text in ("I lost 15k as I unfortunately told otp to a scammer. what should I do now?",
                 "I sent Rs 20,000 to a man who said he was from the police.",
                 "I paid the fee they asked for.",
                 "I shared my screen and money gone from my account.",
                 "I installed the app they sent.",
                 "డబ్బు పోయింది. నేను OTP చెప్పేశాను.",
                 "నేను డబ్బు పంపేశాను."):
        assert result_type(text) == "act_now", text


def test_near_miss_is_not_act_now():
    assert result_type("I almost shared my OTP but didn't. Was that a scam call?") == "none"
    assert result_type("I did not send any money. He asked me to pay Rs 5,000 fee.") != "act_now"
    assert result_type("నేను OTP చెప్పలేదు.") != "act_now"


def test_sender_speaking_inside_a_message_is_not_act_now():
    assert result_type("I sent Rs 5,000 to your account by mistake. Please return it now.") != "act_now"


def test_greeting_or_question_gets_help_not_low():
    assert result_type("hello") == "none"
    assert result_type("is this app genuine?") == "none"
    assert result_type("Amma, I reached Hyderabad. Will call you after dinner. Did you take your tablets?") == "low"
    assert result_type("Share the OTP now.") != "none"                 # short, but it asks for something
    assert result_type("Amma, can you transfer 2,000 to my account when you are free?") != "none"   # family, not a question to us
    assert result_type("I clicked the link in the message and entered my card details and PIN on that page.") == "act_now"


def test_act_now_reply_and_spoken_version():
    result = asyncio.run(pipeline.check_text("I lost 15k as I unfortunately told otp to a scammer.", source="test"))
    assert result["risk"] == "act_now"
    assert {w["code"] for w in result["what_happened"]} == {"money_sent", "otp_or_pin_shared"}
    en = result["reply_en"].split("\n")
    assert en[0].startswith("ACT NOW") and len(en) == 7
    assert "1930" in en[1] and "bank" in en[2] and "cybercrime.gov.in" in en[5] and "family" in en[6]
    assert len(result["reply_te"].split("\n")) == 7
    assert len(reply.ACT_NOW_SPOKEN) == 3 and "1930" not in reply.ACT_NOW_SPOKEN[0]
    assert set(reply.ACT_NOW_SPOKEN) <= set(reply.all_spoken())


def test_help_reply_has_no_risk_wording():
    result = asyncio.run(pipeline.check_text("hello", source="test"))
    assert result["risk"] == "none" and result["signs"] == [] and result["audio_url"] is None
    assert "risk" not in result["reply_en"].lower() and "screenshot" in result["reply_en"]


def test_act_now_alerts_the_guardian_with_its_own_label():
    from app import alerts
    assert "act_now" in alerts.ALERT_ON and "low" not in alerts.ALERT_ON and "none" not in alerts.ALERT_ON
    text = alerts._text({"risk": "act_now", "ts": "t", "signs": [], "what_happened": [{"label": "Money was sent"}]}, "Amma", demo=False)
    assert "money may already be lost" in text and "Money was sent" in text


# ---- family asking for money, and wider sign A ------------------------------------------

def test_family_money_advice():
    te, en = reply.build("medium", ["E"], known=True)
    assert en.endswith("Before sending, call them yourself on the number you already have.")
    assert "End the call" not in en and "ఫోన్ కట్" not in te
    assert reply.spoken("medium", ["E"], known=True)[-1] == reply.CALL_FIRST[0]


def test_family_money_advice_needs_both_conditions():
    assert "End the call" in reply.build("medium", ["E"], known=False)[1]              # a stranger asking for money
    assert "End the call" in reply.build("high", ["E", "C", "D"], known=True)[1]       # "family" plus secrecy and rush
    assert score(["E"]) == (3, "medium")                                               # the risk level does not change


def test_keywords_spot_family_and_government_offices():
    from app.signs import KNOWN
    found = keywords.match("Nanna, please send Rs 2,000 to my PhonePe for the hostel mess fee.")
    assert KNOWN in found and by_weight_codes(found) == ["E"]
    assert "A" in keywords.match("I am calling from the telecom department. Your number will be disconnected.")
    assert "A" in keywords.match("Madam, we are from the pension office. Share your screen.")


# ---- spoken reply ---------------------------------------------------------------------

def test_tests_never_generate_audio():
    assert tts.enabled() is False
    assert answers_check([True, True, True, True])["audio_url"] is None


def test_spoken_reply_is_shorter_than_the_text():
    te, _ = reply.sentences("high", ["E", "F", "A", "B", "D"])
    say = reply.spoken("high", ["E", "F", "A", "B", "D"])
    assert len(say) == 5 and len(te) > len(say)          # opening, one reason, one action, family, 1930
    assert say[0] == reply.HEAD["high"][0] and say[-1] == reply.SPOKEN[reply.MONEY_GONE[0]]


def test_spoken_1930_only_with_sign_E():
    helpline = reply.SPOKEN[reply.MONEY_GONE[0]]
    assert helpline not in reply.spoken("high", ["F", "A"])
    assert helpline not in reply.spoken("medium", ["E"])
    assert helpline in reply.spoken("high", ["E", "A"])


def test_spoken_helpline_is_read_digit_by_digit():
    helpline = reply.SPOKEN[reply.MONEY_GONE[0]]
    assert "1930" not in helpline and "ఒకటి, తొమ్మిది, మూడు, సున్నా" in helpline
    assert "1930" in reply.MONEY_GONE[0] and "1930" in reply.MONEY_GONE[1]      # the text still shows the number


def test_spoken_medium_and_low_are_short():
    assert len(reply.spoken("medium", ["B", "D"])) == 3
    assert reply.spoken("low", []) == [reply.HEAD["low"][0]]


def test_every_spoken_sentence_is_pregenerated():
    ready = set(reply.all_spoken())
    for risk, codes in (("high", list(SIGNS)), ("high", ["A", "B"]), ("high", ["G", "C"]), ("medium", ["F"]),
                        ("medium", ["H", "D"]), ("medium", ["I", "D"]), ("low", [])):
        assert set(reply.spoken(risk, codes)) <= ready


# ---- reply wording -----------------------------------------------------------------

def test_replies_never_use_the_forbidden_word():
    for risk in ("low", "medium", "high"):
        te, en = reply.build(risk, list(SIGNS))
        assert "safe" not in (te + en).lower()
    for _, label, te, en in SIGNS.values():
        assert "safe" not in (label + te + en).lower()


def test_next_step_matches_the_sign():
    en = reply.build("high", ["F", "A"])[1]
    assert "Do not share the OTP, PIN or card details." in en and "Do not send money." not in en
    assert "End the call and tell a family member." in en and "1930" not in en      # no money was asked for
    en = reply.build("high", ["G", "B"])[1]
    assert "Do not install the app or open the link." in en and "1930" not in en
    en = reply.build("medium", ["E"])[1]
    assert "Do not send money. End the call and tell a family member." in en


def test_next_step_uses_at_most_two():
    en = reply.build("high", ["E", "F", "G", "A"])[1]
    assert "Do not send money. Do not share the OTP, PIN or card details. End the call" in en
    assert "Do not install" not in en and en.endswith("If money already moved, call 1930 now.")


def test_next_step_without_an_ask():
    assert "Do not do what they ask. End the call and tell a family member." in reply.build("high", ["A", "B", "D"])[1]
    assert "Call the official number yourself" in reply.build("medium", ["B", "D"])[1]


def test_low_wording_and_1930_line():
    assert reply.build("low", [])[1].startswith("No warning signs found yet. Still verify.")
    assert "If money already moved, call 1930 now." in reply.build("high", ["E", "A"])[1]
    assert "1930" not in reply.build("medium", ["E"])[1]
