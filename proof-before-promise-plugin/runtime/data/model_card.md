# TalentSignal AI — Model Card Extract

## Intended use

The model estimates candidate-role fit and produces a ranking for recruiter review. It is not intended to make an autonomous hiring decision.

## Evaluation

- Overall ranking agreement with internal reviewers: 84%.
- The evaluation set contains 12,400 historical applications supplied by two design partners.
- Selection-rate differences between the highest- and lowest-performing demographic groups reached **7.8 percentage points** in the latest internal test.
- Performance varies by job family and is weakest for roles with fewer than 200 historical examples.
- No independent fairness audit or external validation has been completed.

## Explainability

Recruiters see the five profile attributes with the greatest influence on a ranking. The product does not currently generate an applicant-facing explanation or counterfactual reason.

## Known limitations

Historical hiring data may reflect past organizational preferences. Customers should monitor outcomes after deployment and should not use the ranking as the sole basis for a hiring decision.

