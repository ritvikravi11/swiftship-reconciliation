# December 2026 sample diagnosis

The three highest individual exposures are tied at $100 each. All timestamps below are UTC. These are findings from synthetic SwiftShip records.

| Order | Root cause and evidence | Invoiced versus contracted | Action |
|---|---|---|---|
| ORD-005 | NorthStar billed the same fulfilled shipment twice. Tracking shows delivery on 7 Dec at 15:00. INV-005 was issued on 8 Dec at 17:00. INV-005-EXTRA was issued on 25 Dec at 10:00. The sample contract allows one invoice per order. | $100 + $100 invoiced against $100 contracted. **$100 excess.** | Dispute INV-005-EXTRA and retain the first invoice. |
| ORD-008 | Billing and tracking disagree with the ERP record. The ERP marks the order Cancelled and gives a promise of 10 Dec at 17:00. NorthStar reported delivery on 10 Dec at 15:00 and issued INV-008 on 11 Dec at 17:00. The ERP export provides the cancellation status without a cancellation timestamp. | $100 invoiced against a $100 base rate. The invoice is flagged in full while Ops resolves the cancellation. **$100 at risk.** | Ask NorthStar for proof of delivery and check the ERP cancellation history before releasing payment. |
| ORD-009 | ParcelJet billed a shipment flagged Duplicate in the ERP. The promise was 11 Dec at 17:00. No tracking events exist for this order. INV-009 was issued on 12 Dec at 17:00. | $100 invoiced against a $100 base rate. A duplicate ERP shipment is not payable under the demo rules. **$100 at risk.** | Dispute INV-009 and confirm the canonical shipment ID in the ERP. |

## Carrier dispute notice

**Subject: Duplicate invoice dispute for ORD-005**

Hello NorthStar Billing,

Please review INV-005-EXTRA, issued on 25 December 2026 at 10:00 UTC for ORD-005. You billed $100 for this shipment on INV-005, dated 8 December 2026 at 17:00 UTC. Your tracking feed shows delivery on 7 December 2026 at 15:00 UTC.

The contracted charge is $100 for the shipment. The two invoices total $200, so we are disputing the $100 on INV-005-EXTRA. Please issue a $100 credit against INV-005-EXTRA or send supporting records if it represents a separate shipment.

SwiftShip Operations

## Customer update

**Subject: Delivery update for ORD-013**

Hello,

Your shipment ORD-013 was due on 15 December 2026 at 17:00 UTC. The latest BlueLine update was on 14 December 2026 at 17:00 UTC and showed the shipment in transit. As of 30 December 2026 at 12:00 UTC, we still do not have a delivery confirmation.

Our next step is to ask BlueLine to confirm the shipment’s location and provide a revised delivery estimate. We’ll send another update by 31 December at 12:00 UTC, including any information we have from the carrier.

SwiftShip Operations
