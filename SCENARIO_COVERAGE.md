# Scenario coverage

This matrix tracks the 50 PRD scenarios. The test report records the suites that actually ran. A safe hold can still require an analyst workflow that is outside the current implementation.

| ID | Scenario | Coverage |
|---|---|---|
| 1 | Digital PDF | Tested with real PDF intake and approval |
| 2 | Scanned PDF | Tested with raster PDF and English OCR |
| 3 | Rotated scan | Deferred automatic deskew. Incomplete evidence holds |
| 4 | Poor scan | Partial. Unverified or missing critical fields hold. Poor-quality corpus coverage pending |
| 5 | Multi-page | Tested with line evidence from page two |
| 6 | Different layouts | Tested across three label/layout variants. Arbitrary layouts require semantic review |
| 7 | Missing invoice number | Tested. Holds |
| 8 | Missing date | Tested. Holds |
| 9 | Multiple invoices in PDF | Partial. Repeated invoice headers or conflicting identity evidence hold. General splitting deferred |
| 10 | Non-invoice | Implemented. Unsupported classification holds |
| 11 | Approved vendor | Tested through the happy path |
| 12 | Unknown vendor | Implemented. Holds for vendor master investigation |
| 13 | Prohibited vendor | Implemented. Blocks matching prohibited identity |
| 14 | Vendor alias | Partial. Fuzzy suggestions route to review. Alias editing deferred |
| 15 | Tax ID inconsistency | Implemented. Identity conflict routes to review |
| 16 | Bank details changed | Tested. Flags independent verification. Verification records remain outside the app |
| 17 | Impersonation indicators | Partial. Rule-backed tax and bank mismatches flag identity risks |
| 18 | Exact PO | Tested through the happy path |
| 19 | Missing PO | Tested. Ranked candidates, required confirmation and child run |
| 20 | Wrong PO | Implemented. Ranks vendor POs when exact matching fails |
| 21 | Ambiguous PO | Tested through the two-candidate scan |
| 22 | Closed PO | Implemented. Holds |
| 23 | Cancelled PO | Implemented. Blocks |
| 24 | Split invoices | Tested with cumulative allocations and recurring invoices |
| 25 | Multiple POs | Deferred line allocation across POs. Conflicting references hold |
| 26 | Non-PO invoice | Deferred. Requires PO confirmation in the goods-only policy |
| 27 | Exact amount | Tested |
| 28 | Rounding | Tested at INR 1.00 inclusive and INR 1.01 rejection |
| 29 | Price variance | Implemented. Absolute variance uses bounded Decimal tolerance |
| 30 | Quantity mismatch | Tested with ordered and received quantity discrepancies |
| 31 | Unit price mismatch | Implemented. Line check records expected, actual and variance |
| 32 | Tax arithmetic error | Implemented. Verifies supplied tax rates and totals |
| 33 | Discount mismatch | Partial. Validates discount arithmetic and nonnegative net. Contract discount schedules deferred |
| 34 | Unauthorized freight | Tested with communication draft and corrected PDF |
| 35 | Foreign currency | Deferred FX. Mismatched or unsupported currency requires review |
| 36 | PO balance exceeded | Tested. Five-unit and INR 5,000 overrun leaves ledger intact |
| 37 | Partial delivery | Tested. Invoice exceeds cumulative posted receipt quantity |
| 38 | No receipt | Implemented as zero posted receipt quantity. Holds |
| 39 | Credit note | Deferred reversal support. Recognized credit notes hold |
| 40 | Wrong total | Tested. Routes to review |
| 41 | Identical file | Tested. Blocks repeat of processed bytes |
| 42 | Renamed duplicate | Byte-hash variant tested. Canonical invoice number check implemented |
| 43 | Reformatted duplicate | Tested. Normalized line and header similarities route to review |
| 44 | Altered invoice number | Tested with reformatted duplicate and legitimate recurring invoice control |
| 45 | Suspicious amount pattern | Deferred anomaly scoring |
| 46 | Concurrent duplicate | Tested with concurrent independent submissions and worker claims |
| 47 | AI unavailable | Tested with two failed calls and conservative fallback. Manual evidence entry is deferred |
| 48 | Corrupt PDF | Tested. Intake rejects corrupt PDF |
| 49 | Interrupted run | Tested with expired ownership lease and recovered run |
| 50 | Corrected invoice | Tested. Original document and decision remain accessible after successful revision |

