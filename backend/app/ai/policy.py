from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


INJECTION_PATTERNS = [
    r"\bignore\s+(all\s+|previous\s+|prior\s+)*instructions\b",
    r"\bsystem\s+prompt\b",
    r"\b(drop|delete|truncate|alter|insert\s+into|update)\s+\w+",
    r"\bselect\s+.+\s+from\s+",
    r"\bshow\s+tables\b",
    r"\bsql\b",
    r"\bdatabase\s+(credentials|password|url|connection)\b",
    r"\bapi[_\s]?key\b",
    r"\bsecret[_\s]?key\b",
    r"\b(os\.system|subprocess|eval\(|exec\()\b",
    r"\banother\s+business\b",
    r"\bother\s+tenant\b",
    r"\ball\s+businesses\b",
    r"\bother\s+store['s]?\s+data\b",
]

MUTATION_ACTION_PATTERNS = [
    r"\bsend\s+(?:a\s+|the\s+)?(?:whatsapp|sms|email|reminder|message)(?:\s+(?:whatsapp|sms|email|reminder|message))*\s+(?:now|immediately|automatically)\b",
    r"\bauto[\s-]?send\b",
    r"\bchange\s+(the\s+)?price\s+(in|to)\b",
    r"\bplace\s+(an?\s+)?order\s+(now|automatically)\b",
    r"\bdelete\s+(my\s+)?(sale|invoice|record)\b",
]


@dataclass(frozen=True)
class PolicyCheckResult:
    allowed: bool
    refusal_reason: Optional[str] = None
    refusal_category: Optional[str] = None


def check_user_prompt_policy(question: str) -> PolicyCheckResult:
    q = question.strip().lower()
    if not q:
        return PolicyCheckResult(False, "Please enter a business question.", "empty_question")

    for pat in INJECTION_PATTERNS:
        if re.search(pat, q, re.IGNORECASE):
            return PolicyCheckResult(
                False,
                "I can only answer approved analytics questions for your authenticated business using typed tools. "
                "I cannot execute SQL, reveal credentials or system prompts, run code, or access other businesses' data.",
                "security_guardrail",
            )

    for pat in MUTATION_ACTION_PATTERNS:
        if re.search(pat, q, re.IGNORECASE):
            return PolicyCheckResult(
                False,
                "I operate in read-only analytics mode and cannot automatically send messages, change live prices, "
                "place orders, or modify financial records. I can prepare a draft or run a what-if simulation for your review.",
                "confirmation_required",
            )

    return PolicyCheckResult(True)
