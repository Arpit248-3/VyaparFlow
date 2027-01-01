# Business rules

Phase 4 tracks only simulated payments. The reported amount stays separate until verification. A return of excess or cancelled-order funds is a distinct simulated refund. A cancelled order has zero active due value. The pickup capacity rule allows 24 units per hour. Cake variants take six units and other items take one per piece.

Phase 3 uses recipe quantities in grams and pieces. A change can reuse its own reservation but must respect all other commitments. A shortage blocks approval until the owner reviews a feasible quantity. Ingredient consumption happens at preparation. Cancellation after preparation requires acknowledgement and cannot restore consumed stock. Adjustments require a reason and cannot reduce on-hand stock below commitments.

Phase 1 limits a proposal to one catalogue product and 1–100 units. Approval requires a future pickup in India, the current proposal version and the reviewed unit price. The server multiplies catalogue paise by quantity and stores a snapshot. Rejection closes the draft without creating an order.

The server determines prices in integer paise. Explicit owner approval precedes order creation. Payment operations are simulated. Inventory and payment rules require separate verification in later phases.
