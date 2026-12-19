import argparse
from collections import Counter
import json
import re
from typing import Dict, List

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "than", "to", "of",
    "in", "on", "at", "for", "from", "with", "by", "as", "is", "are", "was",
    "were", "be", "been", "being", "it", "this", "that", "these", "those",
    "do", "does", "did", "have", "has", "had", "their", "they", "them", "we",
    "you", "your", "our"
}

NEGATIONS = {"not", "no", "never", "without"}
MODALS = {
    "can": "permission", "may": "permission",
    "must": "obligation", "shall": "obligation",
    "should": "recommendation",
}
TIME_QUALIFIERS = {"within", "after", "before"}


def normalize(text: str) -> str:
    text = text.lower().replace("\u2019", "'")
    text = re.sub(r"\b(?:cannot|can't)\b", "can not", text)
    text = re.sub(r"\bwon't\b", "will not", text)
    return re.sub(r"n't\b", " not", text)


def tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-zA-Z0-9']+", normalize(text))
    return [w for w in words if w not in STOPWORDS]


def split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [clean for part in parts if (clean := part.strip(" \t-"))]


def split_claims(answer: str) -> List[str]:
    claims = []
    for sentence in split_sentences(answer):
        parts = re.split(r"\s*(?:;| however,? | but | while )\s*", sentence, flags=re.I)
        claims.extend(part.strip() for part in parts if part.strip())
    return claims


def numbers(text: str) -> set:
    # Keep units attached to values; the final word boundary must not swallow %.
    matches = re.findall(
        r"\b(\d+(?:\.\d+)?)\b(?:\s*(%|percent\b|days?\b|weeks?\b|"
        r"months?\b|years?\b|hours?\b|minutes?\b|seconds?\b))?",
        text.lower(),
    )
    return {
        (value, "%" if unit in {"%", "percent"} else unit.rstrip("s"))
        for value, unit in matches
    }


def negations(text: str) -> Counter:
    # Preserve both "not" and "without", rather than treating either as one flag.
    return Counter(word for word in tokenize(text) if word in NEGATIONS)


def qualifier_mismatch(claim: str, reference: str) -> bool:
    claim_words, ref_words = set(tokenize(claim)), set(tokenize(reference))
    for values in (MODALS, {word: word for word in TIME_QUALIFIERS}):
        claim_values = {values[word] for word in claim_words if word in values}
        ref_values = {values[word] for word in ref_words if word in values}
        if claim_values and ref_values and not claim_values <= ref_values:
            return True
    return False


def jaccard(a: str, b: str) -> float:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def evaluate_claim(claim: str, reference_sentences: List[str]) -> Dict:
    best_sentence = ""
    best_score = 0.0

    for sentence in reference_sentences:
        score = jaccard(claim, sentence)
        if score > best_score:
            best_score = score
            best_sentence = sentence

    contradiction_reason = ""
    if best_sentence:
        # Extra numbers elsewhere in the reference do not contradict a subset.
        if not numbers(claim) <= numbers(best_sentence):
            contradiction_reason = "A numeric value or unit is missing or different in the closest reference sentence."
        elif negations(claim) != negations(best_sentence):
            contradiction_reason = "Negation wording differs; support cannot be established."
        elif qualifier_mismatch(claim, best_sentence):
            contradiction_reason = "Policy qualifiers differ from the closest reference sentence."

    claim_tokens = set(tokenize(claim))
    fully_covered = bool(claim_tokens) and claim_tokens <= set(tokenize(best_sentence))
    if contradiction_reason:
        verdict = "unsupported"
        reason = contradiction_reason
    elif fully_covered:
        verdict = "supported"
        reason = "All meaningful claim words occur in the reference, with no detected conflict."
    elif best_score >= 0.25:
        verdict = "partial"
        reason = "Some content matches, but the full claim is not established by the reference."
    else:
        verdict = "unsupported"
        reason = "Not enough evidence was found in the reference."

    # A simple conjunction may mix a supported part with an unevidenced one.
    # Keep one result, but do not discard that supported part due to a later conflict.
    parts = re.split(r"\s+and\s+", claim, flags=re.I)
    if verdict != "supported" and len(parts) > 1:
        part_verdicts = [evaluate_claim(part, reference_sentences)["verdict"] for part in parts]
        if "supported" in part_verdicts:
            verdict = "partial"
            reason = "A compound claim contains a supported part, but the full claim is not established."

    return {
        "claim": claim,
        "verdict": verdict,
        "evidence": best_sentence or None,
        "score": round(best_score, 3),
        "reason": reason
    }


def check_answer(reference: str, answer: str) -> List[Dict]:
    if not reference.strip() or not answer.strip():
        raise ValueError("Reference and answer must contain non-whitespace text.")
    reference_sentences = split_sentences(reference)
    claims = split_claims(answer)
    if not reference_sentences or not claims:
        raise ValueError("Provide reference text and at least one answer claim.")
    return [evaluate_claim(claim, reference_sentences) for claim in claims]


def demo_cases():
    reference = "Customers may return an item within 30 days. A receipt is required for all returns."
    return [
        {
            "name": "supported",
            "reference": reference,
            "answer": "Customers may return an item within 30 days."
        },
        {
            "name": "unsupported",
            "reference": reference,
            "answer": "Customers can return an item after 90 days."
        },
        {
            "name": "partial",
            "reference": reference,
            "answer": "Customers may return an item within 30 days and receive free shipping."
        },
        {
            "name": "mixed",
            "reference": reference,
            "answer": "Customers may return an item within 30 days. Returns do not require a receipt."
        },
    ]


def main():
    parser = argparse.ArgumentParser(
        description="Check whether claims in an AI answer are grounded in a reference document."
    )
    parser.add_argument("--reference", help="Reference text or policy document content")
    parser.add_argument("--answer", help="AI answer to evaluate")
    parser.add_argument("--demo", action="store_true", help="Run the built-in example cases")
    args = parser.parse_args()

    if args.demo:
        for case in demo_cases():
            print(f"\n=== {case['name'].upper()} ===")
            print(json.dumps(check_answer(case["reference"], case["answer"]), indent=2))
        return

    if args.reference is None or args.answer is None:
        parser.error("Provide both --reference and --answer, or use --demo.")

    try:
        result = check_answer(args.reference, args.answer)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
