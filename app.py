"""Read-only SwiftShip operations dashboard."""

import os
from html import escape

import altair as alt
import psycopg
import streamlit as st
from psycopg.rows import dict_row
from streamlit.errors import StreamlitSecretNotFoundError

st.set_page_config(page_title="SwiftShip Operations", layout="wide")

HERO_STYLES = """
<style>
.swiftship-header {
    background: linear-gradient(105deg, #102c32, #184f53 74%, #286965);
    border: 1px solid #367776;
    border-radius: 14px;
    color: #fff;
    padding: clamp(20px, 3vw, 30px);
}
.swiftship-header h1 {
    color: #fff;
    font-size: clamp(1.9rem, 4vw, 2.7rem);
    line-height: 1.12;
    margin: 0 0 10px;
    padding: 0;
}
.swiftship-header p {
    color: #c6e6e0;
    margin: 0;
}
</style>
"""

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

SECTIONS = ("Overview", "Shipment review", "Financial impact", "Data quality")
EXCEPTIONS_SQL = """
    SELECT exception_id, order_id, exception_type, coalesce(carrier, 'Unknown') AS carrier,
           coalesce(tier, 'Unknown') AS tier, impact_usd, reason
    FROM exceptions ORDER BY impact_usd DESC NULLS LAST, exception_id
"""
SHIPMENT_FILTERS = (("carrier", "Carrier"), ("tier", "Tier"), ("exception_type", "Exception type"))


def read_dashboard(connection):
    settings = connection.execute("SELECT as_of FROM report_settings").fetchone()
    report_time = escape(f"{settings['as_of']:%d %b %Y, %H:%M %Z}")
    st.html(f"""
        {HERO_STYLES}
        <header class="swiftship-header">
            <h1>SwiftShip Operations</h1>
            <p>December 2026 simulation · Report as of {report_time}</p>
        </header>
    """)
    section = st.radio("Dashboard view", SECTIONS, horizontal=True, key="section", label_visibility="collapsed")
    if section == "Overview":
        show_overview(connection, settings["as_of"])
    elif section == "Shipment review":
        show_shipment_review(connection)
    elif section == "Financial impact":
        show_financial_impact(connection)
    else:
        show_data_quality(connection)


def show_overview(connection, as_of):
    summary = connection.execute("""
        SELECT (SELECT coalesce(sum(impact_usd), 0) FROM exceptions) AS total,
               (SELECT count(*) FROM exceptions WHERE exception_type = 'SLA breach') AS breaches,
               (SELECT count(*) FROM order_tracking
                WHERE status = 'Active' AND (delivered_at IS NOT NULL OR promised_at <= %s)) AS eligible,
               (SELECT count(*) FROM exceptions WHERE exception_type = 'Billing overcharge') AS overcharges,
               (SELECT count(*) FROM quarantine) AS quarantined
    """, (as_of,)).fetchone()
    breach_rate = summary["breaches"] / summary["eligible"] if summary["eligible"] else 0
    metrics = (
        ("Total at risk", f"${summary['total']:,.2f}"),
        ("SLA breach rate", f"{breach_rate:.1%}"),
        ("Overcharges found", summary["overcharges"]),
        ("Quarantined records", summary["quarantined"]),
    )
    for column, (label, value) in zip(st.columns(4), metrics):
        column.container(border=True).metric(label, value)

    by_type, by_carrier = read_breakdowns(connection)
    show_overview_charts(by_carrier, by_type)
    candidates = connection.execute(EXCEPTIONS_SQL + " LIMIT 3").fetchall()
    show_review_queue([row for row in candidates if row["impact_usd"] is not None])


def read_breakdowns(connection):
    by_type = connection.execute("""
        SELECT exception_type AS "Type", count(*) AS "Cases", sum(impact_usd) AS "USD at risk"
        FROM exceptions GROUP BY exception_type ORDER BY 3 DESC NULLS LAST, 1
    """).fetchall()
    by_carrier = connection.execute("""
        SELECT coalesce(carrier, 'Unknown') AS "Carrier", count(*) AS "Cases", sum(impact_usd) AS "USD at risk"
        FROM exceptions GROUP BY 1 ORDER BY 3 DESC NULLS LAST, 1
    """).fetchall()
    return by_type, by_carrier


def open_shipment(order_id, exception_id):
    st.session_state["section"] = "Shipment review"
    st.session_state["order_search"] = order_id
    st.session_state["queue_selection"] = exception_id
    for key, _ in SHIPMENT_FILTERS:
        st.session_state[f"shipment_{key}"] = []


def show_review_queue(rows):
    st.subheader("Review next")
    st.caption("Highest quantified exceptions in the current report")
    if not rows:
        st.info("No exceptions to review.")
        return
    for row in rows:
        with st.container(border=True):
            issue, impact, action = st.columns([4, 2, 2])
            with issue:
                st.text(f"{row['order_id']}  ·  {row['carrier']}")
                st.caption(row["reason"])
            impact.metric("USD at risk", f"${row['impact_usd']:,.2f}")
            action.button(
                "Review shipment", key=f"review_{row['exception_id']}",
                on_click=open_shipment, args=(row["order_id"], row["exception_id"]),
            )


def show_shipment_review(connection):
    st.subheader("Shipment exceptions")
    rows = connection.execute(EXCEPTIONS_SQL).fetchall()
    search = st.text_input("Order ID", placeholder="e.g. ORD-017", key="order_search").strip().casefold()
    selected = {}
    for column, (key, label) in zip(st.columns(3), SHIPMENT_FILTERS):
        selected[key] = column.multiselect(
            label, sorted({row[key] for row in rows}), key=f"shipment_{key}",
        )
    filtered = [
        row for row in rows if search in row["order_id"].casefold()
        and all(not values or row[key] in values for key, values in selected.items())
    ]
    if not filtered:
        st.info("No exceptions match the selected filters.")
        return

    selection = st.dataframe(
        filtered, hide_index=True, on_select="rerun", selection_mode="single-row",
        key=f"exceptions_{[row['exception_id'] for row in filtered]}",
        column_config={
            "exception_id": None, "order_id": "Order", "exception_type": "Exception",
            "carrier": "Carrier", "tier": "Tier",
            "impact_usd": st.column_config.NumberColumn("USD at risk", format="$%.2f"),
            "reason": "Evidence",
        },
    )
    if selection.selection.rows:
        active = filtered[selection.selection.rows[0]]
        st.session_state.pop("queue_selection", None)
    else:
        active_id = st.session_state.get("queue_selection")
        active = next((row for row in filtered if row["exception_id"] == active_id), None)
    if active:
        show_evidence(connection, active)
    else:
        st.caption("Select an exception row to open its evidence.")


def show_financial_impact(connection):
    st.subheader("Where the exposure comes from")
    by_type, by_carrier = read_breakdowns(connection)
    for column, exception_type in zip(st.columns(2), ("Billing overcharge", "SLA breach")):
        amount = next((row["USD at risk"] for row in by_type if row["Type"] == exception_type), None)
        column.container(border=True).metric(exception_type, f"${(amount or 0):,.2f}")
    st.subheader("Top three fixes")
    st.dataframe(connection.execute(FIXES_SQL).fetchall(), hide_index=True)
    carrier, exception = st.columns(2)
    carrier.markdown("**By carrier**")
    carrier.dataframe(by_carrier, hide_index=True)
    exception.markdown("**By exception type**")
    exception.dataframe(by_type, hide_index=True)
    st.caption("A blank dollar impact means the sample has no supported amount for that exception.")


def show_data_quality(connection):
    st.subheader("Data received")
    counts = connection.execute("""
        SELECT (SELECT count(*) FROM orders) AS orders,
               (SELECT count(*) FROM tracking_events) AS events,
               (SELECT count(*) FROM invoices) AS invoices,
               (SELECT count(*) FROM quarantine) AS rejected
    """).fetchone()
    labels = (("Orders", "orders"), ("Tracking events", "events"), ("Invoices", "invoices"), ("Quarantined", "rejected"))
    for column, (label, key) in zip(st.columns(4), labels):
        column.container(border=True).metric(label, counts[key])
    st.subheader("Quarantine reasons")
    rejected = connection.execute("""
        SELECT source AS "Source",
               COALESCE(raw_record->>'event_id', raw_record->>'invoice_id', raw_record->>'order_id',
                        'File-level rejection') AS "Record",
               reason AS "Reason"
        FROM quarantine ORDER BY source, reason, record_digest
    """).fetchall()
    if rejected:
        st.dataframe(rejected, hide_index=True)
    else:
        st.info("No records in quarantine.")


def show_overview_charts(by_carrier, by_type):
    carrier_data = [
        {"Carrier": row["Carrier"], "USD at risk": float(row["USD at risk"])}
        for row in by_carrier if row["USD at risk"] is not None
    ]
    carrier_column, type_column = st.columns(2)
    with carrier_column.container(border=True):
        st.subheader("Dollars at risk by carrier")
        st.caption("Quantified billing overcharges and SLA penalties")
        if carrier_data:
            st.altair_chart(horizontal_bars(carrier_data, "Carrier", "USD at risk", "#358f82", "$,.2f"))
        else:
            st.info("No quantified carrier exposure for this report.")
    with type_column.container(border=True):
        st.subheader("Exception counts by type")
        st.caption("Includes cases without an assigned dollar impact")
        if by_type:
            st.altair_chart(horizontal_bars(by_type, "Type", "Cases", "#b779d2", "d"))
        else:
            st.info("No exceptions for this report.")


def horizontal_bars(rows, category, measure, color, number_format):
    # Send only the chart fields to Vega. Tables retain exact SQL dollar values.
    values = [{category: row[category], measure: row[measure]} for row in rows]
    is_currency = number_format.startswith("$")
    return (
        alt.Chart(alt.InlineData(values=values))
        .mark_bar(color=color, cornerRadiusEnd=4, size=20)
        .encode(
            x=alt.X(
                field=measure, type="quantitative", title=None,
                axis=alt.Axis(format="$,.0f") if is_currency else alt.Axis(format="d", tickMinStep=1),
            ),
            y=alt.Y(field=category, type="nominal", sort="-x", title=None, axis=alt.Axis(labelLimit=175)),
            tooltip=[
                alt.Tooltip(field=category, type="nominal"),
                alt.Tooltip(field=measure, type="quantitative", format=number_format),
            ],
        )
        .properties(height=185)
    )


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
    tracking = []
    for column, (heading, query) in zip(st.columns(3), queries):
        column.markdown(f"**{heading}**")
        records = connection.execute(query, (row["order_id"],)).fetchall()
        if heading == "Carrier tracking":
            tracking = records
        if records:
            column.dataframe(records, hide_index=True)
        else:
            column.info("No matching record.")
    if tracking:
        show_tracking_timeline(tracking)


def show_tracking_timeline(events):
    st.subheader("Tracking timeline")
    points = [
        {
            "Event": event["event_id"],
            "Status": event["status"],
            "Time": event["event_at"].isoformat(),
            "Timestamp": event["event_at"].strftime("%d %b %Y, %H:%M UTC"),
        }
        for event in events
    ]
    chart = (
        alt.Chart(alt.InlineData(values=points))
        .mark_circle(color="#358f82", size=110, opacity=1)
        .encode(
            x=alt.X(field="Time", type="temporal", title="Event time (UTC)", scale=alt.Scale(type="utc")),
            y=alt.Y(field="Status", type="nominal", sort=list(dict.fromkeys(point["Status"] for point in points)),
                    title=None),
            tooltip=[alt.Tooltip(field=field, type="nominal") for field in ("Event", "Status", "Timestamp")],
        )
        .properties(height=140)
    )
    st.altair_chart(chart)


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
