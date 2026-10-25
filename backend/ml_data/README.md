# ML data

`sample_messages.csv` — 130 **synthetic** template messages. Use only to check that training and
deployment work. Its metrics are meaningless (templates repeat), so never report them.

For real training data, build `messages.csv` (`text,label`) from:

1. Public SMS-spam / phishing datasets (relabel to the four classes).
2. Items collected from authorized sources and user reports, labelled in the staff console
   (`POST /api/v1/items/{id}/label` stores `scam` / `not_scam`).
3. Team annotation of anonymized examples — remove phone numbers, UPI IDs and names first.

Keep a held-out test set and report accuracy, precision, recall, macro F1 and the confusion matrix
(SRS 10.8). Target: macro F1 ≥ 0.85, scam recall ≥ 0.90.
