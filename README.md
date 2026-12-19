# Grounded or Not

A small deterministic checker that compares claims in an AI-generated answer with a reference policy. It uses only the Python standard library: no external dependencies, models, or paid APIs.

Verdicts mean:

- `supported`: all meaningful claim words occur in the selected evidence sentence, with no detected numeric, qualifier, or negation conflict.
- `partial`: some content matches, but the full claim is not established. For example, a supported return rule with an added free-shipping promise.
- `unsupported`: there is a detected conflict or too little matching evidence.

These are explainable lexical heuristics, not proof of logical entailment.

## Run it

Python 3.9+ is enough. Run commands from the directory containing `checker.py`.

```bash
python checker.py --demo
```

To check your own text (one line works in Bash and PowerShell):

```bash
python checker.py --reference "Customers may return an item within 30 days." --answer "Customers may return an item within 30 days and receive free shipping."
```

Expected output:

```json
[
  {
    "claim": "Customers may return an item within 30 days and receive free shipping.",
    "verdict": "partial",
    "evidence": "Customers may return an item within 30 days.",
    "score": 0.7,
    "reason": "A compound claim contains a supported part, but the full claim is not established."
  }
]
```

The score is Jaccard word similarity, not a probability. Normal mode prints a JSON array. Missing, empty, or whitespace-only inputs exit with status 2 and an error on stderr; `check_answer()` raises `ValueError` for empty inputs.

## Demo cases

All four demos use this reference:

> Customers may return an item within 30 days. A receipt is required for all returns.

| Case | Answer | Expected verdicts, in order |
| --- | --- | --- |
| Supported | Customers may return an item within 30 days. | `supported` |
| Unsupported | Customers can return an item after 90 days. | `unsupported` |
| Partial | Customers may return an item within 30 days and receive free shipping. | `partial` |
| Mixed | Customers may return an item within 30 days. Returns do not require a receipt. | `supported`, `unsupported` |

Demo mode prints a heading and the full JSON results for each case.

## How it works

1. Split the reference into sentences and the answer into sentence-sized claims, also splitting at semicolons and a few contrast words.
2. Normalize case, curly apostrophes, and common negative contractions. Remove common stop words while retaining modal verbs such as `may` and `must`.
3. Select the reference sentence with the highest Jaccard word similarity. Ties keep the first sentence.
4. Check narrow conflicts: changed modal groups (`may`/`can`, `must`/`shall`, `should`), changed `within`/`after`/`before`, negation-word counts, and numeric values together with their units.
5. Numeric details in the claim must be a subset of those in the selected evidence. Extra reference numbers do not themselves create a contradiction. Recognized units are `%`/`percent`, seconds, minutes, hours, days, weeks, months, and years, with singular/plural normalization.
6. After conflict checks, return `supported` only when all meaningful claim words are covered. Otherwise, return `partial` for similarity of at least 0.25, or `unsupported` below that threshold.

Simple `and` compounds keep one output record. If the whole statement is not supported, its parts are checked separately: a supported part makes the combined verdict `partial`, including when another part adds a new numeric promise or obligation. This is a heuristic split, not a grammar parser.

## Tests

```bash
python -m unittest discover -s tests -v
```

Regression tests cover all three verdicts, mixed answers and claim order, changed policy qualifiers and time units, negation with `not` plus `without`, contractions, compound claims, valid numeric subsets, numeric/percentage mismatches, unrelated claims, demo verdicts, and CLI JSON/error behavior.

## Known limitations

- Word coverage cannot understand word order, subject/object roles, or logical implication. Shared words can still produce false support; different paraphrases can produce partial or unsupported verdicts.
- Only one evidence sentence is selected. Facts spread across sentences are not combined, and conflicting reference sentences are not reconciled.
- Negation checks compare words and counts, not grammatical scope. Equivalent wording such as `a receipt is required` and `returns are not accepted without a receipt` may be rejected conservatively.
- Qualifier rules recognize only the listed forms. Exceptions, omitted conditions, complex conjunctions, and other modal or comparative expressions need more reasoning than these rules provide.
- Numeric checks preserve recognized units but do not attach values to particular subjects or actions. Swapping existing values within a sentence may be missed. Unit conversions, spelled-out numbers, currencies, comma-separated numbers, and numeric formatting equivalence are not implemented.
- Claim splitting is heuristic and can mishandle abbreviations or complex sentences. The checker evaluates stated claims; it does not check whether an answer includes every required policy fact.

The intended scope is a small, inspectable baseline for straightforward policy text.
