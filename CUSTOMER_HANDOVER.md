# SwiftShip Operations Handover

*Working draft for the VP of Operations · December 2026 simulation*

## Where SwiftShip can save money

The December sample shows **$504 in quantified exposure across 19 exceptions**. Finance can review **$393 in potential billing recoveries**. Operations can target **$111 in SLA penalties** by acting earlier on shipments at risk of missing their promised delivery. Treat $504 as the opportunity observed in this sample month. Confirm a monthly forecast after reviewing actual invoices, contracts and delivery records.

| Finding | Sample impact | First action |
|---|---:|---|
| Six billing overcharges | $393 | Review duplicate bills, charges for cancelled or duplicate shipments, and differences from contracted rates before releasing payment. Three individual charges account for $300 of this exposure. |
| Six missed delivery promises | $111 | Put overdue Enterprise shipments at the top of the exception queue and assign an owner to follow up with the carrier. |
| Three stalled shipments and four unmatched or conflicting records | Unquantified | Confirm shipment status or match the record to its ERP order before assigning a financial impact. |

Start with the $100 repeat charge on **ORD-005**. The original NorthStar invoice already bills the contracted $100. Ask for a credit on the second invoice, **INV-005-EXTRA**, and record the credit when it arrives.

## Day 1 and the next 30 days

| When | What happens | Owner and access needed |
|---|---|---|
| Day 1 | Use the dashboard to sort cases by financial impact, open the source records and assign an owner to each case. Review the prepared NorthStar dispute and customer update before sending. Record disputes and operational follow-ups in a shared log. | Finance owns carrier disputes. Operations owns shipment follow-ups. The dashboard currently uses simulated records. |
| Week 2 | Load a controlled set of actual records and spot-check its order IDs, times, charges and totals against the source systems. Agree on how often each feed should arrive. | IT provides read access to ERP exports, carrier tracking feeds and the invoice ledger. Finance provides current carrier rate cards, SLA terms and billing tolerances. |
| Week 3 | Run the workflow alongside the existing process for one carrier. Compare flagged exceptions with the team’s manual review. Check that reloading a batch leaves counts unchanged. | Ops and Finance validate findings. IT confirms who receives feed alerts and who can rerun a batch. |
| Week 4 | Review credits received, late deliveries and open issues. Expand to other carriers after the pilot results are reconciled and each team has named a backup owner. | VP of Operations reviews the results with Finance and IT. |

## What Ops should do when something breaks

| Situation | Response |
|---|---|
| A carrier feed misses its agreed delivery time | The Ops lead opens an incident and records the carrier, the expected feed time and the last successful update. Check the carrier portal for active shipments and notify IT. If the feed is still missing after one more scheduled delivery, escalate to the carrier contact. For a threatened customer delivery, contact the carrier immediately. Once the feed is restored, have IT replay the missed batch and have Ops confirm the latest updates are visible. |
| Rejected records pile up | At the daily review, check the rejection reasons and group the records by source. Escalate the same day when a new batch repeats a rejection reason or blocks a billing dispute or SLA review. The source owner corrects the record and IT reruns the corrected batch. Verify the record appears in the dashboard and close the issue in the shared log. Keep the original rejected record as evidence. |

## Day-30 review

- **Confirmed credits recovered** — sum posted carrier credits and compare them with the dollars disputed. Use the sample’s $393 in flagged charges as a starting point for discussion.
- **Missed delivery promises** — compare the share of active orders that missed their promise with the pilot baseline. Review Enterprise shipments separately.
- **Unresolved rejected records** — count open items in the shared log and track the age of the oldest one. The dashboard’s quarantine count includes rejection history.
- **Carrier feed reliability** — track late or missed deliveries of data and the time from detection to verified recovery.

[SwiftShip Operations dashboard](https://swiftship-reconciliation-avw2aomhwxrvw5j9dkfkvc.streamlit.app/)
