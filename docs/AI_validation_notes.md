# Validation and AI judgment

- Raw rows: 340,249; distinct order IDs: 336,547; duplicate rows: 3,702.
- Distinct test order IDs: 900; test-flagged rows: 917.
- Clean rows: 335,647; no duplicate IDs; no test rows.
- Refund rows: 10,005; matched through original_order_id: 10,005; unmatched: 0.
- Launch window: 2026-09-28 through 2026-11-22 (56 calendar nights).
- Night-enabled stores: 16; store-night combinations: 896; empty store-nights: 0; fixed cost: ₹2,060,800.
- All launch-period delivered orders have an hourly rider-cost match: 0 missing.
- Experiment assignment: 21,098 treatment and 20,902 control; SRM p=0.339.
- Important SQL correction: DuckDB aggregate FILTER expressions require `FILTER (WHERE predicate)`. Several uploaded scripts omitted WHERE. Corrected in this repository.
- Important join correction: refunds use `original_order_id`, not the refund row's suffixed `order_id`.
- The Q12 experiment denominator includes all assigned users, including users with zero night orders.

- Experiment contribution per assigned user is computed on all assigned customers, including zero-night-order customers: free ₹-24.58, control ₹-5.41; difference ₹-19.17 (95% CI ₹-20.50 to ₹-17.84; p=4.9e-174).
