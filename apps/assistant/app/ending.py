"""Conservative session controls. Only the latest user turn can authorize a close."""

import re

_EXPLICIT = re.compile(
    r"(?:nova )?(?:please |(?:can|could|would) you (?:please )?)?"
    r"(?:(?:close|end|exit|stop|finish)(?: out of)? (?:this |the |our |my )?"
    r"(?:voice |text |live )?(?:chat|session|conversation|call|window)|hang up|good ?bye|bye bye)"
    r"(?: now| please| nova| for now)*"
)
_WRAP_UP = re.compile(
    r"(?:ok |okay |great |perfect |thanks |thank you )*"
    r"(?:that'?s all (?:i needed|for now)|we'?re all done|we'?re done here|"
    r"i'?m all set (?:now|for now)|talk to you later|see you later|i'?ve got to go)"
    r"(?: thanks| thank you| nova)*"
)


def safe_model_wrap_up(text):
    """The model supplies semantic intent. Veto short courtesy, negation and interruptions."""
    words = (text or "").lower().replace("’", "'")
    return bool(
        len(words.split()) >= 3
        and "?" not in words
        and not re.search(
            r"\b(no|not|never|don't|wait|hold|but|except|before|why|what|if|example|meaning|instead)\b",
            words,
        )
        and re.search(
            r"\b(done|finished|all|later|go|going|leave|wrap|head|enough|bye|goodnight|night|set|sorted|good)\b",
            words,
        )
    )


def intent(text):
    words = " ".join(
        re.sub(r"[,!.?]+", " ", (text or "").lower().replace("’", "'")).split()
    )
    if _EXPLICIT.fullmatch(words) or words in {
        "bye",
        "bye nova",
        "thanks bye",
        "thank you bye",
    }:
        return "explicit"
    if text and not text.strip().endswith("?") and _WRAP_UP.fullmatch(words):
        return "wrap_up"
    return None
