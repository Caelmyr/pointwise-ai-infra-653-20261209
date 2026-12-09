# Catalog and publication contract

The catalog is UTF-8 JSON Lines. Each row has exactly `id`, `parent`, `role`, `text`, `label`, and `prediction`. Identifiers are nonempty printable strings. The catalog is immutable during a session. A provenance edge names one record in the same catalog. Variant families may have several levels and may be listed in any order. The published catalog has no cyclic ancestry. Only samples marked `train` or `holdout` are eligible for offers. A `null` role denotes provenance material that is neither exportable nor scored. Scores are signed 64-bit integers. Text is Unicode scalar data, including controls escaped in the JSON transport, with a 65,536-byte UTF-8 limit.

## Protocol

Each request is a UTF-8 JSON object on a line. A `seq` is a caller-side nonnegative signed 64-bit integer. The session serializes requests and emits and flushes one reply per request. Malformed request lines receive an error; unparseable requests have `seq: null`. No catalog state can change as a result of malformed input. An unknown operation is an error. Closing a pipe after valid exchanges ends the model session.

| op | payload | successful response fields |
|---|---|---|
| `prepare` | `ids`, array of distinct eligible record IDs | `offers`, in request order |
| `adopt` | `offers`, array of offers | `published` and `withheld`, each in offer order |
| `read` | `role`, one export role | `records`, `numerator`, `count`, `role` |

Each offer has `id`, `role`, `root`, and `sha256`. The `root` is the identifier of the original record reached by walking every `parent` edge to its `null` end; intermediate provenance records are never reported as the source. A content fingerprint covers the UTF-8 JSON rendering of all six original catalog fields, with lexical key order, no ASCII replacement of Unicode and separators comma and colon with no added whitespace. An empty offer is legal. The receiver checks an independently prepared offer against the immutable catalog, rejecting any manifest whose `root` is not the true original source before ledger state can change. Successful repeated adoption of a published record does not duplicate its contribution or change its position in that export. Holdouts and training exports operate on the same ledger, so an original source may be delivered to at most one of them: once a `root` is claimed by an export, later offers for that `root` aimed at the other export are withheld, while offers aimed at the owning export still publish. Within one manifest the first offer in request order claims an unowned root; every non-conflicting offer in the same manifest is published. The adoption receipt partitions the manifest in offer order into `published` and `withheld`, so a withheld record is named rather than silently dropped. Calls to `read` are non-destructive and contain the complete record body, no matter the JSON encoding overhead. Records appear in first publication order.

The train numerator is the sum of signed `label - prediction` residuals. The holdout numerator is the sum of each squared residual. Both use exact integer arithmetic and `count` is the number of records included in the corresponding sum. Empty views have count and numerator zero. These values summarize the actual currently published export and are never estimated from an offer.
