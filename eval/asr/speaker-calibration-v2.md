# Frozen calibration v2

Development includes exactly the 65 Maleo podcast and talk show PCM hashes in speaker-transfer-v1.json. Five folds are assigned from the SHA-256 of each recording ID. No recording contributes a target to the model that scores it in cross-validation. This controls recording reuse but does not establish speaker disjointness across development folds.

Use one regularized logistic regression shared by all eight slots. Fit on every eighth 10 ms frame. Align manual reference labels to posterior channels only in the training folds. Use the two context scores, their disagreement, competing activity and local averages. Decode the corrected logit at zero. Baseline is the unchanged 0.45 two-context mean. Time excludes fitting and includes neural inference. The recording-wise validation predictions and the final fitted coefficients are published before the evaluation jobs begin.

The test partition takes 30 meeting IDs at positions floor(i * 79 / 30) in the sorted NOTSOFAR1 Eval inventory after removing all 50 sessions used for transfer v1. Use the same pinned corpus, far-field device policy and manual segment scoring as [v1](speaker-transfer-v1.md). Validate IDs and normalized audio against v1 before reporting. Speakers may recur across English evaluation sessions. Do not reuse either English partition or the v1 entertainment and movie examples to fit calibration. No ICSI data. No new independent Indonesian or bilingual test cohort in v2.

Report the fixed pair on all recordings with 5,000 paired bootstrap draws. A poorer DER, lower exact count or fewer recovered short voices on either development validation or test rules out replacement. Separate production gates still apply. No application configuration changes.
