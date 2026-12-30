CREATE TABLE IF NOT EXISTS orders (
    order_id text PRIMARY KEY,
    carrier text,
    tier text NOT NULL CHECK (tier IN ('Enterprise', 'Standard')),
    promised_at timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('Active', 'Cancelled', 'Duplicate')),
    order_value_usd numeric(14,2) NOT NULL,
    contracted_usd numeric(14,2) NOT NULL,
    sla_penalty_usd numeric(14,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS tracking_events (
    event_id text PRIMARY KEY,
    order_id text NOT NULL,
    carrier text NOT NULL,
    status text NOT NULL CHECK (status IN ('PickedUp', 'InTransit', 'Delayed', 'OutForDelivery', 'Delivered')),
    event_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id text PRIMARY KEY,
    order_id text NOT NULL,
    carrier text NOT NULL,
    invoiced_at timestamptz NOT NULL,
    original_amount numeric(14,2) NOT NULL,
    currency text NOT NULL CHECK (currency IN ('USD', 'EUR')),
    amount_usd numeric(14,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS quarantine (
    source text NOT NULL,
    raw_record jsonb NOT NULL,
    reason text NOT NULL,
    record_digest text NOT NULL,
    PRIMARY KEY (source, record_digest)
);

CREATE INDEX IF NOT EXISTS tracking_order_time_idx ON tracking_events (order_id, event_at DESC);
CREATE INDEX IF NOT EXISTS invoices_order_idx ON invoices (order_id);

CREATE TABLE IF NOT EXISTS report_settings (
    singleton boolean PRIMARY KEY CHECK (singleton),
    as_of timestamptz NOT NULL,
    tolerance_usd numeric(14,2) NOT NULL CHECK (tolerance_usd >= 0)
);

INSERT INTO report_settings VALUES (true, '2026-12-30 12:00Z', 2.00)
ON CONFLICT (singleton) DO NOTHING;

CREATE OR REPLACE VIEW order_tracking AS
SELECT o.*, delivery.delivered_at, latest.event_at AS last_update,
       latest.status AS last_status,
       COALESCE(o.carrier, latest.carrier) AS reporting_carrier
FROM orders o
CROSS JOIN report_settings s
LEFT JOIN LATERAL (
    SELECT min(event_at) AS delivered_at
    FROM tracking_events
    WHERE order_id = o.order_id AND status = 'Delivered' AND event_at <= s.as_of
) delivery ON true
LEFT JOIN LATERAL (
    SELECT event_at, status, carrier
    FROM tracking_events
    WHERE order_id = o.order_id AND event_at <= s.as_of
    ORDER BY event_at DESC, event_id DESC LIMIT 1
) latest ON true;

CREATE OR REPLACE VIEW exceptions AS
WITH ranked_invoices AS (
    SELECT i.*, row_number() OVER (
        PARTITION BY order_id ORDER BY invoiced_at, invoice_id
    ) AS invoice_rank
    FROM invoices i CROSS JOIN report_settings s
    WHERE i.invoiced_at <= s.as_of
)
SELECT 'sla:' || t.order_id AS exception_id, 'SLA breach' AS exception_type,
       t.order_id, t.reporting_carrier AS carrier, t.tier,
       t.sla_penalty_usd AS impact_usd,
       CASE WHEN t.delivered_at IS NULL THEN 'Past promise and still undelivered'
            ELSE 'Delivered after the promised deadline' END AS reason
FROM order_tracking t CROSS JOIN report_settings s
WHERE t.status = 'Active' AND COALESCE(t.delivered_at, s.as_of) > t.promised_at
UNION ALL
SELECT 'billing:' || i.invoice_id, 'Billing overcharge', i.order_id, i.carrier, o.tier,
       CASE WHEN o.status IN ('Cancelled', 'Duplicate') OR i.invoice_rank > 1
            THEN i.amount_usd ELSE i.amount_usd - o.contracted_usd END,
       CASE WHEN o.status = 'Cancelled' THEN 'Charge for cancelled shipment'
            WHEN o.status = 'Duplicate' THEN 'Charge for duplicate shipment'
            WHEN i.invoice_rank > 1 THEN 'Additional invoice for the same shipment'
            ELSE 'Invoice exceeds the contracted rate plus tolerance' END
FROM ranked_invoices i
JOIN orders o USING (order_id)
CROSS JOIN report_settings s
WHERE o.status IN ('Cancelled', 'Duplicate') OR i.invoice_rank > 1
      OR i.amount_usd - o.contracted_usd > s.tolerance_usd
UNION ALL
SELECT 'stall:' || t.order_id, 'Stalled shipment', t.order_id, t.reporting_carrier, t.tier,
       NULL, 'No in-transit tracking update for more than 48 hours'
FROM order_tracking t CROSS JOIN report_settings s
WHERE t.status = 'Active' AND t.delivered_at IS NULL
      AND t.last_status IN ('PickedUp', 'InTransit', 'Delayed', 'OutForDelivery')
      AND s.as_of - t.last_update > interval '48 hours'
UNION ALL
SELECT 'tracking-orphan:' || e.event_id, 'Orphan or conflict', e.order_id, e.carrier, NULL,
       NULL, 'Tracking event has no matching ERP order'
FROM tracking_events e CROSS JOIN report_settings s
WHERE e.event_at <= s.as_of
      AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.order_id = e.order_id)
UNION ALL
SELECT 'invoice-orphan:' || i.invoice_id, 'Orphan or conflict', i.order_id, i.carrier, NULL,
       NULL, 'Invoice has no matching ERP order or contract'
FROM ranked_invoices i
WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.order_id = i.order_id)
UNION ALL
SELECT 'conflict:' || t.order_id, 'Orphan or conflict', t.order_id, t.reporting_carrier, t.tier,
       NULL, CASE WHEN t.status <> 'Active' THEN 'Inactive ERP order has a Delivered event'
                 ELSE 'A non-delivery status occurs after delivery' END
FROM order_tracking t
WHERE t.delivered_at IS NOT NULL
      AND (t.status <> 'Active' OR EXISTS (
          SELECT 1 FROM tracking_events e CROSS JOIN report_settings s
          WHERE e.order_id = t.order_id AND e.status <> 'Delivered'
                AND e.event_at > t.delivered_at AND e.event_at <= s.as_of
      ));
