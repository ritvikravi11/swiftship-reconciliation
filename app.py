"""Read-only SwiftShip operations dashboard."""

import os

import psycopg
import streamlit as st
from psycopg.rows import dict_row
from streamlit.errors import StreamlitSecretNotFoundError

st.set_page_config(page_title="SwiftShip Operations", layout="wide")
st.title("SwiftShip Operations")

FIXES_SQL = """
    SELECT CASE reason
        WHEN 'Charge for cancelled shipment' THEN 'Block carrier charges after cancellation'
        WHEN 'Charge for duplicate shipment' THEN 'Block billing for duplicate ERP shipments'
        WHEN 'Additional invoice for the same shipment' THEN 'Reject repeat carrier invoices'
        WHEN 'Invoice exceeds the contracted rate plus tolerance' THEN 'Validate invoices against contracted rates'
        ELSE 'Prevent missed delivery promises'
    END AS "Fix", sum(impact_usd) AS "USD at risk"
    FROM exceptions WHERE impact_usd IS NOT NULL
    GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 3
"""


def read_dashboard(connection):
    settings = connection.execute("SELECT as_of, tolerance_usd FROM report_settings").fetchone()
    summary = connection.execute("""
        SELECT (SELECT coalesce(sum(impact_usd), 0) FROM exceptions) AS total,
               (SELECT count(*) FROM exceptions WHERE exception_type = 'SLA breach') AS breaches,
               (SELECT count(*) FROM order_tracking
                WHERE status = 'Active' AND (delivered_at IS NOT NULL OR promised_at <= %s)) AS eligible,
               (SELECT count(*) FROM exceptions WHERE exception_type = 'Billing overcharge') AS overcharges,
               (SELECT count(*) FROM quarantine) AS quarantined
    """, (settings["as_of"],)).fetchone()
    st.caption(f"December 2026 simulation · Report as of {settings['as_of']:%d %b %Y, %H:%M %Z}")
    columns = st.columns(4)
    columns[0].metric("Total at risk", f"${summary['total']:,.2f}")
    breach_rate = summary["breaches"] / summary["eligible"] if summary["eligible"] else 0
    columns[1].metric("SLA breach rate", f"{breach_rate:.1%}")
    columns[2].metric("Overcharges found", summary["overcharges"])
    columns[3].metric("Quarantined records", summary["quarantined"])
    st.caption("KPIs and fix ranking cover the full sample. Use the filters to narrow the exception list.")

    with st.expander("Dollar impact and fix ranking", expanded=True):
        left, middle, right = st.columns(3)
        left.markdown("**By exception type**")
        left.dataframe(connection.execute("""
            SELECT exception_type AS "Type", count(*) AS "Cases", sum(impact_usd) AS "USD at risk"
            FROM exceptions GROUP BY exception_type ORDER BY 3 DESC NULLS LAST, 1
        """).fetchall(), hide_index=True)
        middle.markdown("**By carrier**")
        middle.dataframe(connection.execute("""
            SELECT coalesce(carrier, 'Unknown') AS "Carrier", count(*) AS "Cases", sum(impact_usd) AS "USD at risk"
            FROM exceptions GROUP BY 1 ORDER BY 3 DESC NULLS LAST, 1
        """).fetchall(), hide_index=True)
        right.markdown("**Top three fixes**")
        right.dataframe(connection.execute(FIXES_SQL).fetchall(), hide_index=True)
        st.caption("A blank dollar impact means the sample has no supported amount for that exception.")

    st.subheader("Shipment exceptions")
    rows = connection.execute("""
        SELECT exception_id, order_id, exception_type, coalesce(carrier, 'Unknown') AS carrier,
               coalesce(tier, 'Unknown') AS tier, impact_usd, reason
        FROM exceptions ORDER BY impact_usd DESC NULLS LAST, exception_id
    """).fetchall()
    filters = st.columns(3)
    selected = {
        key: column.multiselect(label, sorted({row[key] for row in rows}))
        for column, key, label in zip(
            filters, ("carrier", "tier", "exception_type"), ("Carrier", "Tier", "Exception type"),
        )
    }
    filtered = [row for row in rows if all(not values or row[key] in values for key, values in selected.items())]
    if not filtered:
        st.info("No exceptions match the selected filters.")
        return

    selection = st.dataframe(
        filtered, hide_index=True, on_select="rerun", selection_mode="single-row",
        column_config={
            "exception_id": None, "order_id": "Order", "exception_type": "Exception",
            "carrier": "Carrier", "tier": "Tier", "impact_usd": "USD at risk", "reason": "Evidence",
        },
    )
    if selection.selection.rows:
        row = filtered[selection.selection.rows[0]]
        show_evidence(connection, row)
    else:
        st.caption("Select an exception row to open its evidence.")

    with st.expander("Quarantine reasons"):
        st.dataframe(connection.execute("""
            SELECT source, reason, count(*) AS records
            FROM quarantine GROUP BY source, reason ORDER BY source, reason
        """).fetchall(), hide_index=True)


def show_evidence(connection, row):
    st.subheader(f"{row['order_id']} · {row['exception_type']}")
    st.write(row["reason"])
    queries = (
        ("ERP order", """
            SELECT order_id, carrier, tier, status, promised_at, order_value_usd, contracted_usd, sla_penalty_usd
            FROM orders WHERE order_id = %s
        """),
        ("Carrier tracking", """
            SELECT event_id, carrier, status, event_at FROM tracking_events
            WHERE order_id = %s ORDER BY event_at, event_id
        """),
        ("Billing ledger", """
            SELECT invoice_id, carrier, invoiced_at, original_amount, currency, amount_usd
            FROM invoices WHERE order_id = %s ORDER BY invoiced_at, invoice_id
        """),
    )
    for column, (heading, query) in zip(st.columns(3), queries):
        column.markdown(f"**{heading}**")
        records = connection.execute(query, (row["order_id"],)).fetchall()
        if records:
            column.dataframe(records, hide_index=True)
        else:
            column.info("No matching record.")


def main():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        try:
            database_url = st.secrets.get("DATABASE_URL")
        except (FileNotFoundError, StreamlitSecretNotFoundError):
            database_url = None
    if not database_url:
        st.error("The dashboard database connection has not been configured.")
        return
    try:
        with psycopg.connect(database_url, row_factory=dict_row, connect_timeout=5) as connection:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            connection.execute("SET LOCAL TIME ZONE 'UTC'")
            read_dashboard(connection)
    except psycopg.Error:
        st.error("The dashboard could not read PostgreSQL. Check the connection and run the data loader.")


if __name__ == "__main__":
    main()
