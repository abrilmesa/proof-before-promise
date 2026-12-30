# ProofBeforePromise

## One-line concept

ProofBeforePromise is an evidence-first decision room that helps organizations evaluate AI vendors before purchase by testing whether each important promise is supported by the documents provided.

## The business problem

Buying an AI product is unusually difficult. Vendor decks make broad claims about accuracy, fairness, security, privacy, and compliance, but decision-makers often lack the time or technical expertise to verify those claims across contracts, security documents, model cards, and internal policies.

The result is a dangerous gap between what a vendor promises and what the available evidence proves.

## The solution

The user uploads or selects:

- a vendor pitch;
- security and privacy documentation;
- contract terms;
- the proposed business use case; and
- the buyer's internal AI policy.

ProofBeforePromise then creates a structured claim ledger, runs an adversarial review, and produces a cited executive recommendation.

## Demonstration scenario

A fictional recruitment-AI vendor claims that its screening model is "completely unbiased," secure, privacy-preserving, and ready for automated hiring decisions. The evidence package is intentionally incomplete and contains contradictions. ProofBeforePromise must distinguish marketing language from documented evidence and recommend appropriate safeguards.

## Decision outputs

1. Claim-and-evidence matrix
2. Evidence status for every material claim:
   - supported
   - partially supported
   - unsupported
   - contradicted
   - missing information
3. Risks across fairness, privacy, security, transparency, and human oversight
4. Questions the buyer should send to the vendor
5. Conditions required before approval
6. Final recommendation:
   - Approve
   - Approve with conditions
   - Reject
7. Explicit limitations and unresolved uncertainty

## Why this project is distinctive

This is not another chatbot that summarizes documents. It stages a traceable decision process:

- an **Advocate** builds the strongest evidence-based case for the vendor;
- a **Skeptic** challenges every unsupported inference and searches for contradictions;
- a **Decision Officer** compares both positions, requires citations, and refuses to turn missing evidence into certainty.

## Success criteria

The MVP succeeds only if it can:

- identify every material claim in the demonstration package;
- attach each conclusion to a source and exact excerpt;
- distinguish absence of evidence from evidence of absence;
- flag the unsupported "completely unbiased" claim;
- surface at least one contradiction and one missing document;
- generate a reproducible structured report;
- show the same results when the verification workflow is rerun; and
- communicate limitations honestly.

## Responsible-use boundary

ProofBeforePromise is decision support, not legal advice, certification, or an autonomous procurement authority. A qualified human remains responsible for the final decision.

