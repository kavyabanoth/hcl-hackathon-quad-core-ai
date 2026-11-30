"""Streamlit entry point:  streamlit run app.py"""
import streamlit as st

from frontend import views

st.set_page_config(page_title="Annual Report Intelligence", layout="wide")
views.render()
