# Enterprise Data Intelligence Portal - Streamlit in Snowflake entry point.
#
# Run it as a Streamlit app (Workspaces app Run / snowflake.yml). When this file is executed
# on a plain Python kernel (no Streamlit installed), it runs a backend health check instead
# of the UI so the deployment can still be verified.
import importlib.util
import os  # noqa: F401  (connection TTL is read from the environment in snowflake_session)

REPO = os.getenv("EDIP_REPO_DATABASE", "EDIP_POC_DB") + "." + os.getenv("EDIP_REPO_SCHEMA", "EDIP_META")


def health_check():
    """Verify the Snowflake objects the portal depends on (no Streamlit required)."""
    from snowflake.snowpark.context import get_active_session

    session = get_active_session()
    checks = [
        ("Session", "SELECT CURRENT_USER() || ' / ' || CURRENT_ROLE() || ' / ' || COALESCE(CURRENT_WAREHOUSE(), 'no warehouse')"),
        ("Repository KPIs", f"SELECT LISTAGG(METRIC_CODE || '=' || ROUND(METRIC_VALUE, 3), ', ') FROM {REPO}.V_APP_KPI"),
        ("Objects discovered", f"SELECT COUNT(*) FROM {REPO}.OBJECT_MASTER WHERE IS_ACTIVE"),
        ("Definition candidates", f"SELECT COUNT(*) FROM {REPO}.DEFINITION_MATCH_CANDIDATE"),
        ("Native lineage (CR_CAPITAL upstream)",
         "SELECT COUNT(*) FROM TABLE(SNOWFLAKE.CORE.GET_LINEAGE('EDIP_POC_DB.GCCT_TARGET.CR_CAPITAL', 'TABLE', 'UPSTREAM', 5))"),
        ("Semantic view rows", "SELECT COUNT(*) FROM (SELECT region_name, AGG(total_requested_capital) "
                               "FROM EDIP_POC_DB.GCCT_VIEWS.SV_CAPITAL_REPORTING GROUP BY region_name)"),
    ]
    failed = 0
    for name, sql in checks:
        try:
            print(f"OK    {name}: {session.sql(sql).collect()[0][0]}")
        except Exception as e:  # report every check, do not stop at the first failure
            failed += 1
            print(f"FAIL  {name}: {str(e)[:200]}")
    print(f"\n{len(checks) - failed}/{len(checks)} checks passed. "
          "Open the portal with the Workspaces Streamlit app Run button (snowflake.yml).")


def main():
    import streamlit as st

    st.set_page_config(page_title="Enterprise Data Intelligence Portal", page_icon="❄️", layout="wide",
                       initial_sidebar_state="expanded")

    from edip.components import shell, theme, ui
    from edip.services import snowflake_session as sf
    from edip.views import admin, analyst, explorer, governance, lineage, overview, sources, table_details

    pages = {
        "overview": overview.render,
        "explorer": explorer.render,
        "table": table_details.render,
        "lineage": lineage.render,
        "analyst": analyst.render,
        "sources": sources.render,
        "governance": governance.render,
        "admin": admin.render,
    }

    page = shell.current_page()
    if page not in pages:
        page = "overview"
    active_nav = "explorer" if page == "table" else page

    ctx = sf.context()
    app_id = sf.setting("DEFAULT_APP_ID") if ctx.connected else None
    st.session_state["app_id"] = app_id
    notes = shell.notifications(app_id) if ctx.connected else []

    theme.inject(active_nav, unread=len(notes))
    shell.header(app_id, notes)
    shell.sidebar(active_nav)

    if not ctx.connected:
        ui.page_header(["Home"], "Unable to connect to Snowflake", "The portal could not open its Snowflake session.")
        ui.show('<div class="err-box">The connection check failed. Confirm the app has a query warehouse and that the '
                'owner role can use it, then reload.</div>')
        st.stop()

    try:
        pages[page](app_id)
    except sf.PortalError as e:
        st.error(f"Something went wrong while loading this page: {e}")
    except Exception:  # never show stack traces to ordinary users
        st.error("Unexpected error while rendering this page. The details were written to the app log.")
        import logging

        logging.getLogger("edip").exception("Page render failed: %s", page)


if importlib.util.find_spec("streamlit") is None:
    print("Streamlit is not available on this Python kernel - running the EDIP backend health check instead.\n")
    health_check()
else:
    main()
