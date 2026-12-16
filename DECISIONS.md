# Decisions

- PostgreSQL is the deployment database. SQLite provides a single-host fallback for development and automated tests.
- The demo uses the PRD's fictional INR policy. PO value uses net amounts and gross approval limits include tax.
- A restricted evidence-backed parser handles recognized layouts when a model is unavailable. Unverified fields require review.
- All approved allocations remain attached to the original run. A corrected PDF cannot replace an approved invoice.
- Tax arithmetic uses explicit amounts and supplied rates. No statutory tax interpretation is performed.
- The automated policy requires zero discounts and zero separately billed charges until purchase orders support contract discount terms and cumulative charge allocations. These exceptions route to review.
- When a line's printed net and calculated net differ within rounding tolerance, the greater amount is reserved against PO capacity.
- The web MVP uses custom accessible React components and delegated PDF rendering in the browser. Source locations are displayed beside the PDF.
