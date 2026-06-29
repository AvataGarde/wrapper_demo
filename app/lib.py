from __future__ import annotations

import pandas as pd
import streamlit as st

from src.db import get_conn, init_db, is_database_configured


@st.cache_data(ttl=60)
def query_df(sql: str, params: tuple | None = None) -> pd.DataFrame:
    if not is_database_configured():
        return pd.DataFrame()
    conn = get_conn()
    try:
        try:
            init_db(conn=conn)
        except Exception as exc:
            st.warning(f"Database schema is not ready: {exc}")
            return pd.DataFrame()
        try:
            return pd.read_sql_query(sql, conn, params=params)
        except Exception as exc:
            st.warning(f"Query failed: {exc}")
            return pd.DataFrame()
    finally:
        conn.close()


def require_db() -> bool:
    if is_database_configured():
        return True
    st.info("PostgreSQL is not configured.")
    return False
