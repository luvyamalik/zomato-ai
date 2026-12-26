"""Streamlit host for the Python recommendation service.

This page is the Streamlit Community Cloud process. It initializes the
catalog, reads Groq settings from Streamlit secrets, and can run the same
recommendation path the JSON API uses. The Next.js screens stay on Vercel.
"""

from __future__ import annotations

import streamlit as st

from app.api import health_payload, recommend_payload
from app.catalog import CatalogError, locations
from app.streamlit_runtime import prepare_runtime, runtime_error

st.set_page_config(page_title="Zomato AI backend", page_icon="🍽️", layout="centered")


@st.cache_resource(show_spinner="Preparing the restaurant catalog…")
def boot() -> dict:
    return prepare_runtime()


def main() -> None:
    st.title("Zomato AI backend")
    st.caption(
        "Streamlit hosts the catalog, filters, and Groq ranking. "
        "The Vercel frontend calls the JSON routes on this app."
    )
    try:
        boot()
    except Exception:
        st.error(runtime_error() or "The catalog could not be prepared.")
        st.stop()

    status, health = health_payload()
    if status != 200:
        st.error("The catalog is unavailable.")
        st.stop()

    st.success(
        f"Catalog ready: {health['restaurants']} restaurants, "
        f"{health['locations']} locations."
    )
    st.markdown(
        "JSON routes: `GET /health`, `GET /api/health`, "
        "`GET /api/locations`, `POST /api/recommend`."
    )

    try:
        catalog_locations = list(locations())
    except CatalogError:
        st.error("Catalog locations could not be read.")
        st.stop()

    with st.form("recommend"):
        location = st.selectbox("Location", catalog_locations)
        notes = st.text_area(
            "Preference notes",
            placeholder="Quiet Italian dinner under 1500",
        )
        cuisine = st.text_input("Cuisine", placeholder="Optional catalog filter")
        budget = st.number_input(
            "Maximum cost for two",
            min_value=0,
            max_value=100000,
            value=0,
            step=100,
            help="Leave 0 to use the catalog maximum.",
        )
        min_rating = st.slider("Minimum rating", min_value=0.0, max_value=5.0, value=0.0, step=0.1)
        submitted = st.form_submit_button("Recommend")

    if not submitted:
        return

    payload = {
        "location": location,
        "cuisine": cuisine.strip(),
        "notes": notes.strip(),
    }
    if budget:
        payload["budget"] = budget
    if min_rating:
        payload["min_rating"] = min_rating

    with st.spinner("Finding restaurants…"):
        http_status, result = recommend_payload(payload, catalog_locations=tuple(catalog_locations))

    if http_status == 400:
        for field, message in (result.get("errors") or {}).items():
            st.error(f"{field}: {message}")
        return
    if http_status != 200:
        st.error(result.get("message") or "Recommendations are temporarily unavailable.")
        return
    if result.get("status") == "empty":
        st.info("No restaurants matched those catalog filters.")
        return
    if result.get("status") == "unranked":
        st.warning(result.get("message") or "The model did not rank this list.")
    elif result.get("summary"):
        st.write(result["summary"])

    for item in result.get("items") or []:
        cuisine_text = ", ".join(item.get("cuisine") or [])
        st.subheader(item.get("name") or "Restaurant")
        st.write(
            f"{item.get('rating')} · ₹{item.get('cost')} for two · "
            f"{cuisine_text} · {item.get('location')}"
        )
        if item.get("explanation"):
            st.write(item["explanation"])


main()
