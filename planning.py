import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime, timedelta
import requests
from io import BytesIO
import re
from supabase import create_client
import time
import random
import html as _html

CACHE_TTL = 3600

# ============================================================================
# AUTHENTICATION IMPORTS
# ============================================================================
from sup_outh import (
    require_auth, get_current_user, get_user_role,
    is_admin, logout, get_user_program_access,
    get_all_users, get_pending_users, approve_user, reject_user,
    update_user_role, toggle_user_active, update_user_program_access,
    update_user_tab_access, get_user_tab_access,
    change_password, update_user_profile, refresh_current_user,
    get_password_reset_requests, approve_password_reset,
    reject_password_reset, has_approved_password_reset,
    complete_password_reset
)

# ============================================================================
# FORECASTING CORE (integrated FSPT)
# ============================================================================
from forecast_core import (
    build_monthly_forecast_input,
    build_yearly_forecast_input,
    run_forecast,
)

# ============================================================================
# TAB CONSTANTS
# ============================================================================
TAB_OPTIONS = [
    "Action Plan Dashboard",
    "Historical Data",
    "Expert Action Plan",
    "AP Progress Review",
    "System Generated Action Plan",
]

# Users whose saved tab access still says "Action Plan Follow Up" keep their access
# to the renamed dashboard (and get the new review tab with it).
# Display names. The internal tab keys stay as they are, because they are what is stored in
# each user's tab access.
TAB_LABELS = {
    "Action Plan Dashboard": "AP Dashboard",
    "System Generated Action Plan": "System Action Plan",
}

_LEGACY_TAB_ALIASES = {"Action Plan Follow Up": ["Action Plan Dashboard", "AP Progress Review"]}


def _expand_legacy_tabs(tabs):
    out = []
    for t in (tabs or []):
        out.append(t)
        out.extend(_LEGACY_TAB_ALIASES.get(t, []))
    return out

# ============================================================================
# CUSTOM CSS (Sidebar & Tabs styling removed for standard buttons)
# ============================================================================
def inject_custom_css():
    st.markdown(
        '<link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">',
        unsafe_allow_html=True
    )
    st.markdown("""
    <style>
        .material-icons,
        .material-icons-outlined,
        .material-icons-round,
        .material-icons-sharp,
        .material-icons-two-tone,
        [class*="material-icons"],
        [data-testid="stIconMaterial"],
        [data-testid*="Icon"],
        [data-testid*="icon"],
        [data-testid="stSidebarCollapseButton"] span,
        [data-testid="stSidebarCollapsedControl"] span,
        button[kind] span {
            font-family: 'Material Icons', 'Material Icons Outlined', 'Material Icons Round' !important;
            font-weight: normal !important;
            font-style: normal !important;
            line-height: 1 !important;
            letter-spacing: normal !important;
            text-transform: none !important;
            white-space: nowrap !important;
            word-wrap: normal !important;
            direction: ltr !important;
            -webkit-font-feature-settings: 'liga' !important;
            -webkit-font-smoothing: antialiased !important;
            font-feature-settings: 'liga' !important;
        }

        .main { padding: 0rem 1rem; }
        .stApp { background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%); }

        .main p,
        .main span:not([class*="material-icons"]):not([data-testid*="Icon"]):not([data-testid*="icon"]),
        .main div, .main label, .main td, .main th, .main li {
            font-family: 'Times New Roman', Times, serif;
        }

        .css-1d391kg, .sidebar-content, .stSidebar, .stSidebar * { 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important; 
        }

        .streamlit-expanderHeader, .streamlit-expanderContent, 
        .streamlit-expanderHeader *, .streamlit-expanderContent * { 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important; 
        }

        .stTabs [data-baseweb="tab"], .stTabs [data-baseweb="tab-list"] button {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
        }

        .custom-card {
            background: white;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.08);
            margin: 10px 0;
            border-left: 4px solid #2e86c1;
            transition: transform 0.2s;
        }
        .custom-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 20px rgba(0,0,0,0.12);
        }

        .metric-card {
            background: linear-gradient(135deg, #1a5276 0%, #2e86c1 100%);
            border-radius: 12px;
            padding: 15px 20px;
            color: white;
            text-align: center;
            margin: 5px 0;
            box-shadow: 0 4px 15px rgba(26, 82, 118, 0.3);
        }
        .metric-card .metric-value { font-size: 28px; font-weight: 700; margin: 5px 0; }
        .metric-card .metric-label { font-size: 14px; opacity: 0.9; }

        .status-badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
        }
        .status-badge:hover { transform: scale(1.05); box-shadow: 0 2px 8px rgba(0,0,0,0.2); }
        .status-badge.completed { background: #28a745; color: white; }
        .status-badge.ongoing { background: #2e86c1; color: white; }
        .status-badge.partially-completed { background: #17a2b8; color: white; }
        .status-badge.pending { background: #ffc107; color: #333; }
        .status-badge.initiated { background: #6f42c1; color: white; }

        .clickable-row { cursor: pointer; transition: background-color 0.2s; }
        .clickable-row:hover { background-color: #eaf2f8; }

        .app-header {
            background: linear-gradient(135deg, #1a5276 0%, #2e86c1 50%, #1a5276 100%);
            padding: 20px 30px;
            border-radius: 12px;
            margin-bottom: 20px;
            color: white;
            animation: slideIn 1s ease-out;
            box-shadow: 0 4px 20px rgba(26, 82, 118, 0.3);
            border: 2px solid rgba(255,255,255,0.1);
        }

        @keyframes slideIn {
            0% { transform: translateX(-100%); opacity: 0; }
            100% { transform: translateX(0); opacity: 1; }
        }

        .app-header h1 { 
            margin: 0; 
            font-weight: 700; 
            color: #ffd700;
            font-family: 'Times New Roman', Times, serif !important;
            font-size: 2.2rem !important;
        }

        .dataframe-container {
            background: white;
            border-radius: 12px;
            padding: 15px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
            overflow-x: auto;
        }
        .dataframe-container th {
            background: linear-gradient(135deg, #1a5276 0%, #2e86c1 100%);
            color: white;
            padding: 12px;
            font-size: 14px;
        }
        .dataframe-container td {
            padding: 10px 12px;
            font-size: 14px;
        }

        /* Standard Buttons */
        .stButton > button {
            background: linear-gradient(135deg, #1a5276 0%, #2e86c1 100%);
            color: white;
            border: none;
            border-radius: 8px;
            font-weight: 500;
            transition: all 0.3s;
            font-family: 'Times New Roman', Times, serif !important;
            width: 100%;
        }
        .stButton > button:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 15px rgba(26, 82, 118, 0.4);
        }
        .stButton > button:disabled {
            background: #b0b0b0;
            cursor: not-allowed;
        }

        /* Main-panel tab bar */
        [class*="st-key-main_tabbar"] [role="radiogroup"] {
            gap: 0 !important;
            border-bottom: 2px solid #c9d6e2;
            flex-wrap: wrap;
        }
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label {
            padding: 10px 22px !important;
            margin: 0 !important;
            border-radius: 8px 8px 0 0;
            cursor: pointer;
            background: transparent;
            border-bottom: 3px solid transparent;
        }
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label > div:first-child { display: none !important; }
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label p {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
            font-size: 30px !important; font-weight: 900 !important; color: #4a5a6a;
        }
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label p,
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label span,
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label div[data-testid="stMarkdownContainer"] {
            font-size: 30px !important; font-weight: 900 !important;
        }
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label:hover { background: rgba(46,134,193,0.10); }
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label:has(input:checked) {
            background: #ffffff;
            border-bottom: 3px solid #d6336c;
        }
        [class*="st-key-main_tabbar"] [role="radiogroup"] > label:has(input:checked) p { color: #1a5276; }

        /* Sidebar Navigation Buttons */
        [data-testid="stSidebar"] [data-testid="stSidebarUserContent"],
        [data-testid="stSidebar"] > div > div { padding-left: 0.6rem !important; padding-right: 0.6rem !important; }
        /* narrower space between the boxes */
        [data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.25rem !important; }
        [data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] [data-testid="stVerticalBlock"] { gap: 0.2rem !important; }
        [data-testid="stSidebar"] .stButton { margin: 0 !important; width: 100% !important; }
        .stSidebar .stButton > button {
            background: #ffffff !important;
            color: #333 !important;
            border: 1px solid #d6e4f0 !important;
            border-radius: 8px !important;
            box-shadow: none !important;
            text-align: left !important;
            justify-content: flex-start !important;
            width: 100% !important;
            padding: 8px 10px !important;
            font-size: 14px !important;
            margin: 0 !important;
            /* wrap the text so labels never overflow when the sidebar is narrow */
            white-space: normal !important;
            word-wrap: break-word !important;
            overflow-wrap: anywhere !important;
            word-break: break-word !important;
            height: auto !important;
            min-height: 40px !important;
            line-height: 1.3 !important;
        }
        .stSidebar .stButton > button p,
        .stSidebar .stButton > button div,
        .stSidebar .stButton > button span {
            white-space: normal !important;
            overflow-wrap: anywhere !important;
            word-break: break-word !important;
            text-align: left !important;
            line-height: 1.3 !important;
            margin: 0 !important;
        }
        .stSidebar .stButton > button:hover {
            background: #eaf2f8 !important;
            border-color: #2e86c1 !important;
            color: #1a5276 !important;
        }
        /* Active (selected) sidebar tab: colorful */
        .stSidebar .stButton > button[kind="primary"],
        .stSidebar .stButton > button[data-testid="stBaseButton-primary"] {
            background: linear-gradient(135deg, #f59f00 0%, #f76707 35%, #d6336c 70%, #7048e8 100%) !important;
            color: #ffffff !important;
            border: 1px solid #ffd43b !important;
            font-weight: 700 !important;
            box-shadow: 0 3px 12px rgba(214, 51, 108, 0.40) !important;
            justify-content: flex-start !important;
            text-align: left !important;
        }
        .stSidebar .stButton > button[kind="primary"] *,
        .stSidebar .stButton > button[data-testid="stBaseButton-primary"] * { color: #ffffff !important; text-align: left !important; }
        .stSidebar .stButton > button[kind="primary"]:hover,
        .stSidebar .stButton > button[data-testid="stBaseButton-primary"]:hover {
            filter: brightness(1.08);
            border-color: #ffffff !important;
        }

        .streamlit-expanderHeader {
            background-color: white;
            border-radius: 8px;
            font-weight: 500;
            border-left: 4px solid #2e86c1;
            padding: 10px 15px !important;
            margin-bottom: 5px !important;
            position: relative !important;
            z-index: 1 !important;
        }
        .streamlit-expanderContent {
            background-color: white;
            border-radius: 8px;
            padding: 15px !important;
            border: 1px solid #e0e0e0;
            border-top: none;
            margin-top: 0 !important;
            position: relative !important;
            z-index: 0 !important;
        }

        .stSelectbox > div > div {
            background-color: white !important;
            color: #000000 !important;
            border-radius: 6px;
            border: 1px solid #ccc;
        }
        .stSelectbox > div > div > div { color: #000000 !important; }
        .stSelectbox label { color: #1a5276 !important; font-weight: 600 !important; }

        .stTextInput > div > div > input {
            background-color: white !important;
            color: #333 !important;
            border-radius: 6px;
        }
        .stTextArea > div > div > textarea {
            background-color: white !important;
            color: #333 !important;
            border-radius: 6px;
        }

        h1, h2, h3, h4, h5, h6 { 
            font-family: 'Times New Roman', Times, serif !important;
            color: #1a5276 !important;
        }

        ::-webkit-scrollbar { width: 8px; height: 8px; }
        ::-webkit-scrollbar-track { background: #f1f1f1; border-radius: 10px; }
        ::-webkit-scrollbar-thumb { background: #2e86c1; border-radius: 10px; }
        ::-webkit-scrollbar-thumb:hover { background: #1a5276; }

        .progress-status-card {
            border-radius: 12px;
            padding: 8px 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.08);
            cursor: pointer;
            transition: all 0.3s;
            text-align: center;
            border: 3px solid transparent;
            min-height: 60px;
        }
        .progress-status-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 20px rgba(0,0,0,0.15);
        }
        .progress-status-card.active {
            border-color: #ffd700;
            box-shadow: 0 4px 20px rgba(255,215,0,0.3);
        }
        .progress-status-card .status-number {
            font-size: 24px;
            font-weight: 700;
            color: white;
            line-height: 1.2;
        }
        .progress-status-card .status-label {
            font-size: 12px;
            color: rgba(255,255,255,0.9);
        }
        .progress-status-card .status-icon { font-size: 18px; }

        .progress-status-card.card-total { background: linear-gradient(135deg, #1a5276 0%, #2e86c1 100%); }
        .progress-status-card.card-completed { background: linear-gradient(135deg, #28a745 0%, #20c997 100%); }
        .progress-status-card.card-ongoing { background: linear-gradient(135deg, #2e86c1 0%, #4dabf7 100%); }
        .progress-status-card.card-partial { background: linear-gradient(135deg, #17a2b8 0%, #3bc9db 100%); }
        .progress-status-card.card-pending { background: linear-gradient(135deg, #fcc419 0%, #ff922b 100%); }
        .progress-status-card.card-initiated { background: linear-gradient(135deg, #6f42c1 0%, #cc5de8 100%); }

        /* Level of Urgency cards - white card with a coloured edge only
           (unlike Timeliness cards: horizontal layout, thick coloured left edge, share bar) */
        .progress-status-card.urg-card {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            text-align: left;
            padding: 10px 16px;
            min-height: 74px;
            background: #ffffff;
            border: 1px solid #e3e8ee;
            border-left: 8px solid var(--urg);
            position: relative;
            overflow: hidden;
        }
        .progress-status-card.urg-card .urg-left { display: flex; align-items: center; gap: 12px; }
        .progress-status-card.urg-card .urg-icon {
            font-size: 20px;
            width: 40px; height: 40px;
            display: flex; align-items: center; justify-content: center;
            border-radius: 50%;
            background: color-mix(in srgb, var(--urg) 14%, #ffffff);
        }
        .progress-status-card.urg-card .urg-label {
            font-size: 15px; font-weight: 700; color: var(--urg); letter-spacing: 0.5px; text-transform: uppercase;
        }
        .progress-status-card.urg-card .urg-sub { font-size: 11px; color: #666; }
        .progress-status-card.urg-card .urg-count {
            font-size: 32px; font-weight: 800; color: var(--urg); line-height: 1;
        }
        .progress-status-card.urg-card .urg-bar {
            position: absolute; left: 0; bottom: 0; height: 4px;
            background: var(--urg);
        }
        .progress-status-card.urg-card.active {
            box-shadow: 0 0 0 2px #ffd700, 0 4px 20px rgba(255,215,0,0.45);
        }
        .progress-status-card.urg-high   { --urg: #dc3545; }
        .progress-status-card.urg-medium { --urg: #f59f00; }
        .progress-status-card.urg-low    { --urg: #1971c2; }

        /* Criticality cards — same horizontal layout as urgency cards */
        .progress-status-card.crit-card {
            display: flex;
            align-items: center;
            justify-content: flex-start;
            gap: 10px;
            text-align: left;
            padding: 10px 16px;
            min-height: 74px;
            background: #ffffff;
            border: 1px solid #e3e8ee;
            border-left: 8px solid var(--crit);
            position: relative;
            overflow: hidden;
        }
        .progress-status-card.crit-card .urg-left { display: flex; align-items: center; gap: 12px; }
        .progress-status-card.crit-card .urg-icon {
            font-size: 20px;
            width: 40px; height: 40px;
            display: flex; align-items: center; justify-content: center;
            border-radius: 50%;
            background: color-mix(in srgb, var(--crit) 14%, #ffffff);
        }
        .progress-status-card.crit-card .urg-label {
            font-size: 15px; font-weight: 700; color: var(--crit); letter-spacing: 0.5px; text-transform: uppercase;
        }
        .progress-status-card.crit-card .urg-sub { font-size: 11px; color: #666; }
        .progress-status-card.crit-card .urg-count {
            font-size: 22px; font-weight: 800; color: var(--crit); line-height: 1;
        }
        .progress-status-card.crit-card .urg-bar {
            position: absolute; left: 0; bottom: 0; height: 4px;
            background: var(--crit);
        }
        .progress-status-card.crit-card.active {
            box-shadow: 0 0 0 2px #ffd700, 0 4px 20px rgba(255,215,0,0.45);
        }
        .progress-status-card.crit-critical { --crit: #dc3545; }
        .progress-status-card.crit-high     { --crit: #f59f00; }
        .progress-status-card.crit-moderate { --crit: #17a2b8; }
        .progress-status-card.crit-low      { --crit: #28a745; }
        .progress-status-card.crit-closed   { --crit: #6c757d; }

        .filter-row {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 15px;
            margin: 15px 0;
            background: white;
            padding: 15px;
            border-radius: 12px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
            border-left: 4px solid #2e86c1;
        }
        @media (max-width: 768px) { .filter-row { grid-template-columns: 1fr; } }

        .time-range-selector {
            background: white;
            padding: 15px 20px;
            border-radius: 12px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
            margin: 10px 0;
            border-left: 4px solid #2e86c1;
        }
        .time-range-selector label {
            font-weight: 600;
            color: #1a5276;
        }

        .progress-summary-container { margin-bottom: 10px; }
        .progress-summary-container .stColumns { gap: 5px; }

        .progress-summary-title {
            font-size: 16px;
            font-weight: 700;
            color: #ffffff !important;
            margin: 5px 0 5px 0;
            font-family: 'Times New Roman', Times, serif !important;
            background: linear-gradient(90deg, #1a5276 0%, #2e86c1 100%);
            border-left: 5px solid #e8f1f9;
            border-radius: 8px;
            padding: 8px 14px;
            box-shadow: 0 1px 4px rgba(0,0,0,0.12);
        }
        .progress-summary-title span, .progress-summary-title b { color: #ffffff !important; }

        /* No-background variant: blue text, transparent background (Status, Timeliness, Urgency & Criticality subtitles) */
        .progress-summary-title.title-inverted {
            color: #1a5276 !important;
            background: none !important;
            border: none;
            border-left: 5px solid #1a5276;
            box-shadow: none;
        }
        .progress-summary-title.title-inverted span,
        .progress-summary-title.title-inverted b { color: #1a5276 !important; }

        .js-plotly-plot .plotly .main-svg { overflow: visible !important; }
        .js-plotly-plot .plotly .xaxislayer-above, 
        .js-plotly-plot .plotly .yaxislayer-above {
            stroke: #333 !important;
            stroke-width: 1.5px !important;
        }

        .stSpinner { display: none !important; }
        .stAlert { border: none !important; background: transparent !important; }

        .admin-metric {
            background: linear-gradient(135deg, #1a5276 0%, #2e86c1 100%);
            border-radius: 12px;
            padding: 15px;
            color: white;
            text-align: center;
            box-shadow: 0 4px 15px rgba(26, 82, 118, 0.3);
        }
        .admin-metric .value { font-size: 28px; font-weight: 700; }
        .admin-metric .label { font-size: 14px; opacity: 0.9; }

        .info-box {
            background: #eaf2f8;
            border-radius: 10px;
            padding: 15px;
            border-left: 4px solid #2e86c1;
        }
        .info-box strong { color: #1a5276; }

        .card-view-container {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
            gap: 16px;
            margin: 10px 0;
        }

        .data-card {
            background: white;
            border-radius: 12px;
            padding: 16px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.08);
            border: 1px solid #e8e8e8;
            transition: all 0.3s ease;
        }
        .data-card:hover {
            transform: translateY(-3px);
            box-shadow: 0 6px 25px rgba(0,0,0,0.12);
            border-color: #2e86c1;
        }

        .data-card .card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 2px solid #2e86c1;
            padding-bottom: 8px;
            margin-bottom: 10px;
        }
        .data-card .card-title {
            font-size: 15px;
            font-weight: 700;
            color: #1a5276;
            font-family: 'Times New Roman', Times, serif !important;
        }
        .data-card .card-body {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 4px 12px;
            font-size: 13px;
        }
        .data-card .card-body .label { color: #666; font-weight: 500; }
        .data-card .card-body .value { color: #1a5276; font-weight: 600; text-align: right; }
        .data-card .card-body .full-width { grid-column: 1 / -1; }
        .data-card .card-body .problem {
            grid-column: 1 / -1;
            background: #fff3cd;
            padding: 6px 10px;
            border-radius: 6px;
            border-left: 3px solid #ffc107;
            font-size: 12px;
        }
        .data-card .card-body .action {
            grid-column: 1 / -1;
            background: #d1ecf1;
            padding: 6px 10px;
            border-radius: 6px;
            border-left: 3px solid #17a2b8;
            font-size: 12px;
        }
        .data-card .card-body .responsible {
            grid-column: 1 / -1;
            background: #f8f9fa;
            padding: 4px 10px;
            border-radius: 6px;
            font-size: 12px;
            display: flex;
            justify-content: space-between;
        }

        /* FSPT sidebar title */
        .fspt-sidebar-title {
            text-align: center;
            font-family: 'Times New Roman', Times, serif !important;
            font-size: 2.6rem;
            font-weight: 900;
            letter-spacing: 6px;
            color: #1a5276;
            margin: 0 0 4px 0;
            line-height: 1;
            padding-top: 4px;
        }

        [data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] {
            border: 1px solid #d6e4f0 !important;
            border-radius: 12px !important;
            background: #ffffff !important;
            box-shadow: 0 2px 8px rgba(26, 82, 118, 0.08);
            padding: 4px 6px 6px 6px;
            margin-bottom: 10px;
        }
        .sb-group-title {
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 1.2px;
            text-transform: uppercase;
            color: #1a5276;
            padding: 2px 0 6px 0;
            margin-bottom: 12px;
            border-bottom: 2px solid #2e86c1;
        }

        /* Main Tabs on the main panel: bold, full width, blue palette */
        [class*="st-key-main_tab_"] button {
            width: 100% !important;
            background: #eaf2f8 !important;
            border: 1px solid #aed6f1 !important;
            color: #1a5276 !important;
        }
        [class*="st-key-main_tab_"] button p {
            font-weight: 700 !important;
            font-size: 1rem !important;
            color: #1a5276 !important;
        }
        [class*="st-key-main_tab_"] button:hover {
            background: #d6eaf8 !important;
            border-color: #2e86c1 !important;
        }
        [class*="st-key-main_tab_"] button[kind="primary"],
        [class*="st-key-main_tab_"] button[data-testid="stBaseButton-primary"] {
            /* same colour as the active sidebar tab */
            background: linear-gradient(135deg, #f59f00 0%, #f76707 35%, #d6336c 70%, #7048e8 100%) !important;
            border: 1px solid #ffd43b !important;
            box-shadow: 0 3px 12px rgba(214, 51, 108, 0.40) !important;
        }
        [class*="st-key-main_tab_"] button[kind="primary"] p,
        [class*="st-key-main_tab_"] button[data-testid="stBaseButton-primary"] p {
            color: #ffffff !important;
        }

        /* Main Tabs in the sidebar: left-aligned labels */
        [class*="st-key-btn_nav_"] button {
            justify-content: flex-start !important;
            text-align: left !important;
        }
        [class*="st-key-btn_nav_"] button > div,
        [class*="st-key-btn_nav_"] button p {
            width: 100%;
            text-align: left !important;
            justify-content: flex-start !important;
        }

        /* Clickable summary cards: an invisible button is stretched over the (unchanged) card so a click toggles the table below it. */
        [class*="st-key-sumcard_"] { position: relative; }
        [class*="st-key-sumcard_"] [data-testid="stElementContainer"]:has(button),
        [class*="st-key-sumcard_"] .element-container:has(button) {
            position: absolute !important;
            inset: 0;
            z-index: 5;
            margin: 0 !important;
            width: 100% !important;
        }
        [class*="st-key-sumcard_"] .stButton,
        [class*="st-key-sumcard_"] .stButton > button {
            width: 100%;
            height: 100%;
        }
        [class*="st-key-sumcard_"] .stButton > button {
            opacity: 0;
            background: transparent !important;
            border: none !important;
            padding: 0 !important;
            min-height: 0 !important;
            cursor: pointer;
        }

        /* Floating chatbot */
        .st-key-fspt_chat_float {
            position: fixed !important;
            bottom: 24px;
            right: 24px;
            z-index: 99999;
            width: auto !important;
        }
        .st-key-fspt_chat_float button {
            border-radius: 30px !important;
            padding: 12px 22px !important;
            font-weight: 700 !important;
            background: linear-gradient(135deg, #1a5276 0%, #2e86c1 100%) !important;
            color: #ffffff !important;
            border: none !important;
            box-shadow: 0 6px 20px rgba(26, 82, 118, 0.45);
        }
        .st-key-fspt_chat_float button * { color: #ffffff !important; }
        [data-testid="stPopoverBody"] { width: min(440px, 92vw); max-height: 80vh; }

        [class*="st-key-sumcard_"]:hover .progress-status-card {
            transform: translateY(-2px);
            box-shadow: 0 4px 20px rgba(0,0,0,0.15);
        }
    </style>
    """, unsafe_allow_html=True)


# ============================================================================
# HELPERS
# ============================================================================
def sort_months_chronologically(month_list):
    def parse_month(month_str):
        try:
            return pd.to_datetime(month_str, format='%b-%Y')
        except:
            try:
                mon, year = month_str.split('-')
                month_map = {'Jan':1, 'Feb':2, 'Mar':3, 'Apr':4, 'May':5, 'Jun':6,
                            'Jul':7, 'Aug':8, 'Sep':9, 'Oct':10, 'Nov':11, 'Dec':12}
                return datetime(int(year), month_map.get(mon[:3], 1), 1)
            except:
                return datetime(1900, 1, 1)
    return sorted(month_list, key=parse_month)


def clean_dataframe_for_excel(df):
    df_clean = df.copy()
    for col in df_clean.select_dtypes(include=['object']).columns:
        df_clean[col] = df_clean[col].astype(str).str.replace(r'[\x00-\x08\x0B\x0C\x0E-\x1F]', '', regex=True)
        df_clean[col] = df_clean[col].str.replace('\x00', '')
    return df_clean


def compute_usable_nmos(raw_nmos, amc_value, expiry_batches):
    try:
        a = float(amc_value) if amc_value is not None and pd.notna(amc_value) else 0.0
    except Exception:
        a = 0.0
    try:
        raw = float(raw_nmos) if raw_nmos is not None and pd.notna(raw_nmos) else 0.0
    except Exception:
        raw = 0.0
    if a <= 0 or not expiry_batches:
        return round(raw, 2)
    now = datetime.now()
    lost_mos = 0.0
    for b in expiry_batches:
        try:
            q = float(b.get('quantity', 0) or 0)
            e = b.get('expiry_date')
        except Exception:
            continue
        if q <= 0 or e is None:
            continue
        rem = q / a
        mte = ((e.year - now.year) * 12 + (e.month - now.month) + (e.day - now.day) / 30.0)
        mte = max(0.0, mte)
        lost_mos += max(0.0, rem - mte)
    lost_mos = min(lost_mos, raw)
    usable = max(0.0, raw - lost_mos)
    return round(usable, 2)


def inject_javascript():
    st.markdown("""
    <script>
        document.addEventListener('click', function(e) {
            const badge = e.target.closest('.status-badge');
            if (badge) {
                window.parent.postMessage({
                    type: 'status_click',
                    status: badge.dataset.status,
                    material: badge.dataset.material
                }, '*');
            }
        });
        document.addEventListener('click', function(e) {
            const row = e.target.closest('.clickable-row');
            if (row) {
                window.parent.postMessage({
                    type: 'row_click',
                    material: row.dataset.material
                }, '*');
            }
        });
        document.addEventListener('click', function(e) {
            const card = e.target.closest('.progress-status-card');
            if (card) {
                window.parent.postMessage({
                    type: 'status_filter',
                    status: card.dataset.status
                }, '*');
            }
        });
    </script>
    """, unsafe_allow_html=True)


_SC_CSS = (
    "<style>"
    ".sc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:18px;margin:12px 0;}"
    ".sc-card{background:linear-gradient(135deg,#2e86c1 0%,#1a5276 100%);padding:3px;border-radius:14px;"
    "box-shadow:0 3px 10px rgba(26,82,118,0.18);transition:transform .15s ease,box-shadow .15s ease;}"
    ".sc-card:hover{transform:translateY(-3px);box-shadow:0 8px 18px rgba(26,82,118,0.28);}"
    ".sc-inner{background:#f0f0f0;padding:16px 16px 14px;border-radius:11px;height:100%;box-sizing:border-box;}"
    ".sc-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;}"
    ".sc-title{color:#1a5276;font-size:17px;font-weight:700;line-height:1.3;margin:0;}"
    ".sc-badge{color:#fff;padding:4px 12px;border-radius:20px;font-size:12px;font-weight:600;white-space:nowrap;}"
    ".sc-metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin:12px 0 6px;}"
    ".sc-metric{background:#fff;border-radius:8px;padding:7px 6px;text-align:center;}"
    ".sc-metric .k{display:block;font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:.4px;}"
    ".sc-metric .v{display:block;font-size:15px;font-weight:700;color:#1a5276;margin-top:2px;}"
    ".sc-metrics.inline .sc-metric .k,.sc-metrics.inline .sc-metric .v{display:inline;margin:0;}"
    ".sc-metrics.inline .sc-metric .k{text-transform:none;font-size:13px;letter-spacing:0;margin-right:5px;}"
    ".sc-metrics.inline .sc-metric .v{font-size:15px;}"
    ".sc-metrics.inline .sc-metric{text-align:left;padding:7px 12px;}"
    ".sc-block{background:#fff;border-radius:8px;padding:8px 12px;margin-top:6px;font-size:14px;line-height:1.45;"
    "border-left:4px solid #2e86c1;}"
    ".sc-block.problem{background:#fdecea;border-left-color:#dc3545;}"
    ".sc-block.action{border-left-color:#2e86c1;}"
    ".sc-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;}"
    ".sc-chip{background:#fff;border-radius:20px;padding:4px 11px;font-size:12px;color:#333;}"
    ".sc-chip b{color:#1a5276;}"
    ".sc-grid.flush{gap:0;margin:0;}"
    ".sc-grid.flush .sc-card{background:transparent;padding:0;border-radius:0;box-shadow:none;}"
    ".sc-grid.flush .sc-card:hover{transform:none;box-shadow:none;}"
    ".sc-grid.flush .sc-inner{border-radius:0;}"
    "</style>"
)


def _sc_val(v):
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except Exception:
        pass
    return _html.escape(str(v))


def _sc_badge(text, color):
    t = _sc_val(text)
    return f'<span class="sc-badge" style="background:{color};">{t}</span>' if t else ""


def _urgency_color(u):
    u = str(u or "").lower()
    if any(k in u for k in ("critical", "high", "urgent", "immediate")):
        return "#dc3545"   # red
    if "medium" in u or "moderate" in u:
        return "#fcc419"   # yellow
    if "low" in u:
        return "#1971c2"   # blue
    return "#6c757d"


def _urgency_badge_html(urgency_val):
    """Return a colored HTML badge for the Level of Urgency cell/chip."""
    u = str(urgency_val or "").strip()
    if not u:
        return ""
    color = _urgency_color(u)
    text_color = "#333" if _urgency_color(u) == "#fcc419" else "#fff"
    return (f'<span style="display:inline-block;padding:2px 10px;border-radius:12px;'
            f'background:{color};color:{text_color};font-size:12px;font-weight:600;">{_html.escape(u)}</span>')


def _timeliness_badge_html(timeliness_val):
    """Return a colored HTML badge for the Timeliness cell, matching the Status/Urgency style."""
    t = str(timeliness_val or "").strip()
    if not t:
        return ""
    tl = t.lower()
    if tl == "on time":
        color, text_color = "#28a745", "#fff"
    elif tl == "late":
        color, text_color = "#fcc419", "#333"
    elif tl == "overdue":
        color, text_color = "#dc3545", "#fff"
    elif tl == "not yet due":
        color, text_color = "#2e86c1", "#fff"
    else:
        color, text_color = "#6c757d", "#fff"
    return (f'<span style="display:inline-block;padding:2px 10px;border-radius:12px;'
            f'background:{color};color:{text_color};font-size:12px;font-weight:600;">{_html.escape(t)}</span>')


# ---------------------------------------------------------------------------
# FCEF — Follow-up Criticality & Escalation Framework
# Criticality = Urgency  ✕  Timeliness  (per the FCEF matrix)
# ---------------------------------------------------------------------------
_CRITICALITY_MATRIX = {
    # (urgency_norm, timeliness_norm) → criticality
    ('high',   'not yet due'): 'High',
    ('high',   'on time'):     'High',
    ('high',   'late'):        'Critical',
    ('high',   'overdue'):     'Critical',
    ('medium', 'not yet due'): 'Low',
    ('medium', 'on time'):     'Moderate',
    ('medium', 'late'):        'High',
    ('medium', 'overdue'):     'Critical',
    ('low',    'not yet due'): 'Low',
    ('low',    'on time'):     'Low',
    ('low',    'late'):        'Moderate',
    ('low',    'overdue'):     'High',
}

_CRITICALITY_COLOR = {
    'Critical': ('#dc3545', '#fff'),
    'High':     ('#f59f00', '#333'),
    'Moderate': ('#17a2b8', '#fff'),
    'Low':      ('#28a745', '#fff'),
    'Closed':   ('#6c757d', '#fff'),
}

_CRITICALITY_CSS = {
    'Critical': 'crit-critical',
    'High':     'crit-high',
    'Moderate': 'crit-moderate',
    'Low':      'crit-low',
    'Closed':   'crit-closed',
}

_CRITICALITY_ICON = {
    'Critical': '🔴',
    'High':     '🟠',
    'Moderate': '🔵',
    'Low':      '🟢',
    'Closed':   '⚫',
}


def compute_criticality(urgency_val, timeliness_label, status=None):
    """Return the FCEF criticality string.

    Rules:
      * Completed            -> 'Closed' (regardless of urgency / timeliness)
      * Initiated            -> new action point: timeliness is treated as 'Not Yet Due'
      * Partially Completed / Ongoing / Pending -> FCEF matrix (Urgency x Timeliness)
    """
    st_norm = str(status or '').strip().lower()
    if st_norm == 'completed':
        return 'Closed'
    u = str(urgency_val or '').strip().lower()
    t = str(timeliness_label or '').strip().lower()
    if st_norm == 'initiated':
        t = 'not yet due'
    # Normalise urgency to high / medium / low
    if u in ('high',):
        u_norm = 'high'
    elif u in ('medium',):
        u_norm = 'medium'
    elif u in ('low',):
        u_norm = 'low'
    else:
        return ''   # unknown urgency → no criticality
    return _CRITICALITY_MATRIX.get((u_norm, t), '')


def _criticality_badge_html(criticality_val):
    """Return a colored HTML badge for the Criticality cell."""
    c = str(criticality_val or '').strip()
    if not c:
        return ''
    color, text_color = _CRITICALITY_COLOR.get(c, ('#6c757d', '#fff'))
    icon = _CRITICALITY_ICON.get(c, '')
    return (f'<span style="display:inline-block;padding:2px 10px;border-radius:12px;'
            f'background:{color};color:{text_color};font-size:12px;font-weight:600;">'
            f'{icon} {_html.escape(c)}</span>')


def _stock_style_card_html(title, badge_html, metrics, problem, action, chips, chips_extra_html="",
                           inline_metrics=False, extra_metrics=None, title_icon="📦"):
    """One card in the same look as the Stock Info card (blue frame, grey body, white tiles)."""
    m_html = "".join(
        f'<div class="sc-metric"><span class="k">{_html.escape(str(k))}{":" if inline_metrics else ""}</span>'
        f'<span class="v">{_sc_val(v) or "-"}</span></div>' for k, v in metrics
    )
    out = (f'<div class="sc-card"><div class="sc-inner">'
           + (f'<div class="sc-head"><h4 class="sc-title">{title_icon + " " if title_icon else ""}{_sc_val(title)}</h4>{badge_html}</div>'
              if (title or badge_html) else '') +
           f'<div class="sc-metrics{" inline" if inline_metrics else ""}">{m_html}</div>')
    if extra_metrics:
        x_html = "".join(
            f'<div class="sc-metric"><span class="k">{_html.escape(str(k))}{":" if inline_metrics else ""}</span>'
            f'<span class="v">{_sc_val(v) or "-"}</span></div>' for k, v in extra_metrics
        )
        out += f'<div class="sc-metrics{" inline" if inline_metrics else ""}" style="margin-top:0;">{x_html}</div>'
    if _sc_val(problem):
        out += f'<div class="sc-block problem"><b>⚠️ Identified Problem:</b> {_sc_val(problem)}</div>'
    if _sc_val(action):
        out += f'<div class="sc-block action"><b>📌 Action Point:</b> {_sc_val(action)}</div>'
    chip_html = "".join(
        f'<span class="sc-chip">{icon} <b>{_html.escape(lbl)}:</b> {_sc_val(val) or "-"}</span>'
        for icon, lbl, val in chips
    )
    out += f'<div class="sc-chips">{chip_html}{chips_extra_html}</div></div></div>'
    return out


def _render_stock_style_cards(cards_html_list, full_width=False, flush=False):
    # full_width: one card per row, stretched across the whole panel
    # flush: no visible frame/gap, so the card touches the panel on all sides
    _grid_style = ' style="grid-template-columns:1fr;"' if full_width else ''
    st.markdown(_SC_CSS + f'<div class="sc-grid{" flush" if flush else ""}"{_grid_style}>'
                + "".join(cards_html_list) + '</div>', unsafe_allow_html=True)


_SC_STOCK_CSS = (
    "<style>"
    ".sc-row{display:flex;flex-wrap:wrap;gap:5px;margin-top:5px;}"
    ".sc-cell{flex:1 1 0;min-width:120px;background:#fff;border-radius:6px;padding:5px 12px;"
    "font-size:14px;line-height:1.3;color:#333;}"
    ".sc-cell b{color:#1a5276;}"
    ".sc-cell.warn{background:#fdecea;border-left:3px solid #dc3545;}"
    ".sc-cell.warn b{color:#dc3545;}"
    ".sc-metric.warn{background:#fdecea;}"
    ".sc-metric.warn .v{color:#dc3545;}"
    ".sc-sub{color:#1a5276;font-size:13px;font-weight:700;margin:12px 0 2px;}"
    ".sc-stock .sc-title{font-size:17px;}"
    ".sc-stock .sc-metric .k{font-size:15px;}"
    ".sc-stock .sc-metric .v{font-size:16px;}"
    ".sc-stock .sc-cell{font-size:16px;}"
    ".sc-stock .sc-cell b{font-size:15px;}"
    ".sc-stock .sc-sub{font-size:15px;}"
    ".sc-stock .sc-sys{font-size:14px;}"
    ".sc-stock .sc-sys .meta{font-size:14px;}"
    ".sc-sys{background:#fff;border-radius:8px;padding:7px 12px;margin-top:5px;font-size:13.5px;"
    "line-height:1.4;border-left:4px solid #2e86c1;}"
    ".sc-sys .meta{font-size:12px;color:#666;margin-top:2px;}"
    "</style>"
)


def _stock_info_card_html(title, rows, system_items):
    """Stock Info panel: card frame, short white rows.
    rows: list of rows; each row is a list of (label, value, is_warning) shown side by side.
    system_items: list of dicts (problem, action, responsible, due_date, urgency)
    """
    out = (f'<div class="sc-card sc-stock"><div class="sc-inner">'
           f'<div class="sc-head"><h4 class="sc-title">📦 {_sc_val(title)}</h4></div>')
    for row in rows:
        if len(row) > 1:
            # grouped short row -> same tiles as the card view (label above, bold value)
            tiles = "".join(
                f'<div class="sc-metric{" warn" if warn else ""}"><span class="k">{_html.escape(str(k))}</span>'
                f'<span class="v">{_sc_val(v) or "-"}</span></div>' for k, v, warn in row
            )
            out += (f'<div class="sc-metrics" style="grid-template-columns:repeat({len(row)},1fr);'
                    f'margin:5px 0 0;">{tiles}</div>')
        else:
            k, v, warn = row[0]
            out += (f'<div class="sc-row"><div class="sc-cell{" warn" if warn else ""}">'
                    f'<b>{_html.escape(str(k))}:</b> {_sc_val(v) or "-"}</div></div>')
    out += '<div class="sc-sub">System Generated Action Items</div>'
    if system_items:
        for i, it in enumerate(system_items, 1):
            _urg_raw = it.get("urgency") or ""
            _urg_badge = _urgency_badge_html(_urg_raw) if _urg_raw else "-"
            out += (f'<div class="sc-sys"><b>{i}. Identified Problem:</b> {_sc_val(it.get("problem"))}'
                    f'<br><b>Action Point:</b> {_sc_val(it.get("action"))}'
                    f'<div class="meta"><b>Responsible:</b> {_sc_val(it.get("responsible")) or "-"} &nbsp;|&nbsp; '
                    f'<b>Due:</b> {_sc_val(it.get("due_date")) or "-"} &nbsp;|&nbsp; '
                    f'<b>Urgency:</b> {_urg_badge}</div></div>')
    else:
        out += '<div class="sc-sys">None</div>'
    out += '</div></div>'
    return out


def _render_stock_info_card(card_html):
    st.markdown(_SC_CSS + _SC_STOCK_CSS + card_html, unsafe_allow_html=True)


def render_view_toggle(view_key, default_view="Table"):
    col1, col2, col3 = st.columns([1, 1, 4])
    with col1:
        if st.button("📋 Table", key=f"table_{view_key}", width='stretch',
                     type="primary" if st.session_state.get(view_key, default_view) == "Table" else "secondary"):
            st.session_state[view_key] = "Table"
            st.rerun()
    with col2:
        if st.button("📇 Cards", key=f"cards_{view_key}", width='stretch',
                     type="primary" if st.session_state.get(view_key, default_view) == "Cards" else "secondary"):
            st.session_state[view_key] = "Cards"
            st.rerun()
    return st.session_state.get(view_key, default_view)


@st.cache_data(ttl=3600, show_spinner=False)
def load_all_data_cached():
    df_national = load_national_data()
    df_issue = load_issue_data()
    df_deliveries = load_new_deliveries()
    df_ho_nsoh = load_ho_nsoh_snapshots()
    sheet_id = "14VvZ7IyOmpM4SZrY5_ArHDgLkeFN4inW"
    google_sheets = load_google_sheets(sheet_id)
    branch_amc = load_branch_amc("12Z5xqX32QIzjoN6tNvGbjutMheXx5US1")
    dos_tracking = load_dos_tracking()
    return {
        'national': df_national, 'issue': df_issue, 'deliveries': df_deliveries,
        'ho_nsoh': df_ho_nsoh, 'google_sheets': google_sheets,
        'branch_amc': branch_amc, 'dos_tracking': dos_tracking
    }


# ============================================================================
# ADMIN PAGE
# ============================================================================
def render_admin_page():
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("← Back to Tool", width='stretch', type="primary"):
            st.session_state.show_admin_page = False
            st.rerun()

    st.markdown("""
    <div class="app-header fade-in">
        <h1>🔐 Admin Panel</h1>
    </div>
    """, unsafe_allow_html=True)

    all_users = get_all_users()
    pending_users = get_pending_users()
    reset_requests = get_password_reset_requests()

    pending_reset_count = len([r for r in reset_requests if not r.get('password_reset_approved', False)])

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1: st.metric("👥 Total Users", len(all_users))
    with col2: st.metric("⏳ Pending Approvals", len(pending_users))
    with col3:
        approved = len([u for u in all_users if u.get('is_approved', False)])
        st.metric("✅ Approved", approved)
    with col4:
        active = len([u for u in all_users if u.get('is_active', True)])
        st.metric("🟢 Active", active)
    with col5: st.metric("🔑 Reset Requests", pending_reset_count)

    st.markdown("---")

    tab1, tab2, tab3, tab4 = st.tabs([
        "📋 Pending Approvals", "👥 All Users", "📊 User Statistics",
        f"🔑 Password Reset Requests ({pending_reset_count})"
    ])

    with tab1:
        st.markdown("### Pending Approvals")
        if pending_users:
            for user in pending_users:
                with st.container():
                    st.markdown(f"""
                    <div style="background: #f8f9fa; padding: 15px; border-radius: 10px; margin-bottom: 10px; border-left: 4px solid #ffc107;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <div>
                                <strong style="font-size: 16px;">{user.get('full_name', 'Unknown')}</strong><br>
                                <span style="color: #666;">📧 {user.get('email', '')}</span><br>
                                <span style="font-size: 12px; color: #999;">Registered: {user.get('created_at', '')[:19] if user.get('created_at') else 'Unknown'}</span>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
                    c1, c2, c3, c4 = st.columns([1, 1, 1, 1])
                    with c1:
                        if st.button("✅ Approve", key=f"approve_{user['id']}", width='stretch'):
                            if approve_user(str(user['id'])):
                                st.success("User approved!"); st.rerun()
                    with c2:
                        if st.button("❌ Reject", key=f"reject_{user['id']}", width='stretch'):
                            if reject_user(str(user['id'])):
                                st.success("User rejected!"); st.rerun()
                    with c3:
                        new_role = st.selectbox("Assign Role", ['viewer', 'editor', 'admin'], index=0,
                                                key=f"role_pending_{user['id']}", label_visibility="collapsed")
                    with c4:
                        if st.button("Assign", key=f"assign_role_{user['id']}", width='stretch'):
                            if update_user_role(str(user['id']), new_role):
                                st.success(f"Role set to {new_role}!"); st.rerun()
                    st.divider()
        else:
            st.info("✅ No pending approvals.")

    with tab2:
        st.markdown("### All Users")
        if all_users:
            user_data = []
            for user in all_users:
                tab_access = user.get('tab_access', '')
                if isinstance(tab_access, list):
                    tab_access = ', '.join(tab_access) if tab_access else 'All'
                elif tab_access == '' or tab_access is None:
                    tab_access = 'All'
                active_date = user.get('updated_at', user.get('created_at', ''))
                if active_date:
                    active_date = active_date[:10] if len(active_date) >= 10 else active_date
                else:
                    active_date = ''
                user_data.append({
                    "Name": user.get('full_name', ''), "Email": user.get('email', ''),
                    "Role": user.get('role', 'viewer'),
                    "Approved": "✅" if user.get('is_approved', False) else "❌",
                    "Active": "✅" if user.get('is_active', True) else "❌",
                    "Program Access": user.get('program_access', ''),
                    "Tab Access": tab_access,
                    "Active Date": active_date,
                    "Registered": user.get('created_at', '')[:10] if user.get('created_at') else '',
                    "ID": user.get('id', '')
                })
            df_users = pd.DataFrame(user_data)
            cols = ['Name', 'Email', 'Role', 'Approved', 'Active', 'Program Access', 'Tab Access', 'Active Date', 'Registered']
            cols = [c for c in cols if c in df_users.columns]
            st.dataframe(df_users[cols], width='stretch', hide_index=True)

            st.markdown("---")
            st.markdown("### Edit User")
            user_options = [f"{u.get('full_name', '')} ({u.get('email', '')})" for u in all_users]
            if user_options:
                selected_user_idx = st.selectbox("Select User to Edit", range(len(user_options)),
                                                  format_func=lambda x: user_options[x])
                if selected_user_idx is not None:
                    selected_user = all_users[selected_user_idx]
                    st.markdown("### User Management")
                    col_role, col_program, col_tab = st.columns(3)
                    with col_role:
                        st.markdown("#### 🔑 Role Management")
                        current_role = selected_user.get('role', 'viewer')
                        new_role = st.selectbox("Select Role", ['viewer', 'editor', 'admin'],
                                                index=['viewer', 'editor', 'admin'].index(current_role) if current_role in ['viewer', 'editor', 'admin'] else 0,
                                                key=f"edit_role_{selected_user['id']}")
                        if st.button("🔄 Update Role", key=f"update_role_{selected_user['id']}", width='stretch'):
                            if update_user_role(str(selected_user['id']), new_role):
                                st.success(f"Role updated to {new_role}!"); st.rerun()
                            else:
                                st.error("Failed to update role.")
                    with col_program:
                        st.markdown("#### 📋 Program Access")
                        current_programs = selected_user.get('program_access', '').split(',')
                        current_programs = [p.strip() for p in current_programs if p.strip()]
                        program_options = ["All", "Malaria", "HIV", "TB", "OI and Hepatitis","FP","CH","MH", "Nutrition","Lab Malaria", "Lab TB", "HIV Lab","Vaccine"]
                        new_programs = st.multiselect("Select Programs", program_options,
                                                      default=current_programs if current_programs else ['All'],
                                                      key=f"edit_programs_{selected_user['id']}")
                        if st.button("📋 Update Programs", key=f"update_programs_{selected_user['id']}", width='stretch'):
                            if update_user_program_access(str(selected_user['id']), new_programs):
                                st.success("Program access updated!"); st.rerun()
                            else:
                                st.error("Failed to update programs.")
                    with col_tab:
                        st.markdown("#### 📑 Tab Access")
                        current_tabs = selected_user.get('tab_access', '')
                        if isinstance(current_tabs, str) and current_tabs:
                            current_tabs = [t.strip() for t in current_tabs.split(',') if t.strip()]
                        elif isinstance(current_tabs, list):
                            current_tabs = current_tabs
                        else:
                            current_tabs = []
                        current_tabs = list(dict.fromkeys(
                            t for t in _expand_legacy_tabs(current_tabs) if t in TAB_OPTIONS + ["All"]))
                        if not current_tabs:
                            current_tabs = ['All']
                        new_tabs = st.multiselect("Select Tabs", TAB_OPTIONS + ["All"],
                                                  default=current_tabs,
                                                  format_func=lambda t: TAB_LABELS.get(t, t),
                                                  key=f"edit_tabs_{selected_user['id']}")
                        if st.button("📑 Update Tabs", key=f"update_tabs_{selected_user['id']}", width='stretch'):
                            if update_user_tab_access(str(selected_user['id']), new_tabs):
                                st.success("Tab access updated!"); st.rerun()
                            else:
                                st.error("Failed to update tab access.")

                    st.markdown("#### Account Status")
                    col3, col4 = st.columns(2)
                    with col3:
                        is_active = selected_user.get('is_active', True)
                        if st.button("🔴 Deactivate" if is_active else "🟢 Activate", width='stretch'):
                            if toggle_user_active(str(selected_user['id']), not is_active):
                                st.success(f"User {'deactivated' if is_active else 'activated'}!"); st.rerun()
                    with col4:
                        if st.button("🗑️ Delete User", width='stretch', type="secondary"):
                            if reject_user(str(selected_user['id'])):
                                st.success("User deleted!"); st.rerun()
        else:
            st.info("No users found.")

    with tab3:
        st.markdown("### User Statistics")
        if all_users:
            col1, col2 = st.columns(2)
            with col1:
                roles = {}
                for user in all_users:
                    role = user.get('role', 'viewer')
                    roles[role] = roles.get(role, 0) + 1
                fig_roles = go.Figure(data=[go.Pie(
                    labels=list(roles.keys()), values=list(roles.values()),
                    hole=0.3, marker=dict(colors=['#4DABF7', '#FCC419', '#FF6B6B']),
                    textinfo='label+percent')])
                fig_roles.update_layout(title="Role Distribution", height=350)
                st.plotly_chart(fig_roles, width='stretch')
            with col2:
                approved_count = len([u for u in all_users if u.get('is_approved', False)])
                pending_count = len([u for u in all_users if not u.get('is_approved', False)])
                fig_status = go.Figure(data=[go.Pie(
                    labels=['Approved', 'Pending'], values=[approved_count, pending_count],
                    hole=0.3, marker=dict(colors=['#2ED573', '#FF6B6B']),
                    textinfo='label+percent')])
                fig_status.update_layout(title="Approval Status", height=350)
                st.plotly_chart(fig_status, width='stretch')

    with tab4:
        st.markdown("### 🔑 Password Reset Requests")
        st.caption("Users who forgot their password submit a request here. Approve to let them log in and set a new password. Reject to clear the request.")
        if not reset_requests:
            st.success("✅ No password reset requests at this time.")
        else:
            pending = [r for r in reset_requests if not r.get('password_reset_approved', False)]
            approved = [r for r in reset_requests if r.get('password_reset_approved', False)]
            if pending:
                st.markdown(f"#### ⏳ Pending Approval ({len(pending)})")
                for req in pending:
                    requested_at = req.get('password_reset_requested_at', '')
                    requested_display = requested_at[:19].replace('T', ' ') if requested_at else 'Unknown'
                    st.markdown(f"""
                    <div style="background: #fff8e1; padding: 15px; border-radius: 10px; margin-bottom: 10px; border-left: 4px solid #ffc107;">
                        <div style="display:flex; justify-content:space-between; align-items:center;">
                            <div>
                                <strong style="font-size: 15px;">{req.get('full_name', 'Unknown')}</strong><br>
                                <span style="color: #666;">📧 {req.get('email', '')}</span><br>
                                <span style="font-size: 12px; color: #999;">Requested: {requested_display}</span>
                            </div>
                            <div style="font-size: 28px;">⏳</div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
                    c1, c2, c3 = st.columns([1, 1, 3])
                    with c1:
                        if st.button("✅ Approve", key=f"appr_reset_{req['id']}", width='stretch', type="primary"):
                            if approve_password_reset(str(req['id'])):
                                st.success(f"Approved reset for {req.get('email', '')}."); st.rerun()
                    with c2:
                        if st.button("❌ Reject", key=f"rej_reset_{req['id']}", width='stretch'):
                            if reject_password_reset(str(req['id'])):
                                st.success(f"Rejected reset for {req.get('email', '')}."); st.rerun()
                    st.divider()
            if approved:
                st.markdown(f"#### ✅ Approved — Awaiting User Reset ({len(approved)})")
                st.caption("These users can now log in with their old password. On next login they will be prompted to set a new password.")
                for req in approved:
                    approved_at = req.get('password_reset_approved_at', '')
                    approved_display = approved_at[:19].replace('T', ' ') if approved_at else 'Unknown'
                    st.markdown(f"""
                    <div style="background: #e8f5e9; padding: 15px; border-radius: 10px; margin-bottom: 10px; border-left: 4px solid #28a745;">
                        <div style="display:flex; justify-content:space-between; align-items:center;">
                            <div>
                                <strong style="font-size: 15px;">{req.get('full_name', 'Unknown')}</strong><br>
                                <span style="color: #666;">📧 {req.get('email', '')}</span><br>
                                <span style="font-size: 12px; color: #999;">Approved: {approved_display}</span>
                            </div>
                            <div style="font-size: 28px;">✅</div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
                    if st.button("↩️ Revoke Approval", key=f"revoke_reset_{req['id']}", width='stretch'):
                        if reject_password_reset(str(req['id'])):
                            st.success(f"Approval revoked for {req.get('email', '')}."); st.rerun()
                    st.divider()


# ============================================================================
# PROFILE PAGE
# ============================================================================
def render_profile_page():
    user = get_current_user()
    if not user:
        st.error("No user session found."); return
    col_back, _ = st.columns([1, 4])
    with col_back:
        if st.button("← Back to Tool", width='stretch', type="primary"):
            st.session_state.show_profile_page = False; st.rerun()
    st.markdown("""
    <div class="app-header fade-in"><h1>👤 My Profile</h1></div>
    """, unsafe_allow_html=True)
    role_icon = {"admin": "🛡️", "editor": "✏️", "viewer": "👁️"}.get(user.get('role', 'viewer'), "👤")
    status_icon = "🟢" if user.get('is_active', True) else "🔴"
    approved_icon = "✅" if user.get('is_approved', False) else "⏳"
    prog_display = user.get('program_access', '') or "None"
    tab_display = user.get('tab_access', 'All') or "All"
    st.markdown(f"""
    <div class="custom-card" style="padding: 25px; border-left: 6px solid #2e86c1;">
        <div style="display: flex; align-items: center; gap: 20px;">
            <div style="font-size: 4rem; line-height: 1;">{role_icon}</div>
            <div style="flex: 1;">
                <div style="font-size: 1.6rem; font-weight: 700; color: #1a5276; font-family: 'Times New Roman', Times, serif;">
                    {user.get('full_name', 'Unnamed User')}
                </div>
                <div style="color: #666; font-size: 1rem; margin-top: 4px;">📧 {user.get('email', '')}</div>
            </div>
            <div style="text-align: right;">
                <div style="font-size: 0.9rem; color: #555;">{status_icon} Active &nbsp; | &nbsp; {approved_icon} Approved</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #1a5276 0%, #2e86c1 100%);">
            <div class="metric-label">🔑 Role</div>
            <div class="metric-value" style="font-size: 1.4rem;">{user.get('role', 'viewer').title()}</div>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #1e8449 0%, #27ae60 100%);">
            <div class="metric-label">📋 Program Access</div>
            <div class="metric-value" style="font-size: 1.1rem; word-wrap: break-word;">{prog_display}</div>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #6f42c1 0%, #a569bd 100%);">
            <div class="metric-label">📑 Tab Access</div>
            <div class="metric-value" style="font-size: 1.1rem; word-wrap: break-word;">{tab_display}</div>
        </div>
        """, unsafe_allow_html=True)
    st.markdown("---")
    col_left, col_right = st.columns(2, gap="large")
    with col_left:
        st.markdown("### ✏️ Edit Profile")
        st.caption("You can update your display name. Email, role, program, and tab access are managed by the admin.")
        with st.form("edit_profile_form"):
            new_name = st.text_input("Full Name", value=user.get('full_name', ''), key="profile_name_input")
            st.text_input("Email (read-only)", value=user.get('email', ''), disabled=True, key="profile_email_readonly")
            st.text_input("Role (read-only)", value=user.get('role', 'viewer'), disabled=True, key="profile_role_readonly")
            save_profile = st.form_submit_button("💾 Save Profile", width='stretch', type="primary")
            if save_profile:
                if not new_name or not new_name.strip():
                    st.warning("Full name cannot be empty.")
                else:
                    ok, msg = update_user_profile(user['id'], full_name=new_name.strip())
                    if ok:
                        refresh_current_user(); st.success(msg); time.sleep(1); st.rerun()
                    else:
                        st.error(msg)
    with col_right:
        st.markdown("### 🔑 Change Password")
        st.caption("You must enter your current password to set a new one.")
        with st.form("change_password_form", clear_on_submit=True):
            old_pw = st.text_input("Current Password", type="password", key="cp_old")
            new_pw = st.text_input("New Password", type="password", key="cp_new")
            confirm_pw = st.text_input("Confirm New Password", type="password", key="cp_confirm")
            change_btn = st.form_submit_button("🔒 Change Password", width='stretch', type="primary")
            if change_btn:
                if not old_pw or not new_pw or not confirm_pw:
                    st.warning("Please fill all password fields.")
                elif new_pw != confirm_pw:
                    st.error("New passwords do not match.")
                elif len(new_pw) < 6:
                    st.error("Password must be at least 6 characters.")
                elif old_pw == new_pw:
                    st.error("New password must be different from current password.")
                else:
                    ok, msg = change_password(user['id'], old_pw, new_pw)
                    if ok:
                        st.success(msg); time.sleep(1.2); logout()
                    else:
                        st.error(msg)
    st.markdown("---")
    st.markdown("### 📋 Account Information")
    info_col1, info_col2 = st.columns(2)
    with info_col1:
        st.markdown(f"**Account Created:** {user.get('created_at', 'Unknown')[:19] if user.get('created_at') else 'Unknown'}")
        st.markdown(f"**Last Login:** {user.get('last_login', 'Unknown')[:19] if user.get('last_login') else 'Unknown'}")
    with info_col2:
        st.markdown(f"**User ID:** `{user.get('id', 'N/A')}`")
        st.markdown(f"**Last Updated:** {user.get('updated_at', 'Unknown')[:19] if user.get('updated_at') else 'Unknown'}")
    st.markdown("---")
    col_a, col_b, col_c = st.columns([2, 1, 2])
    with col_b:
        if st.button("🚪 Logout", width='stretch'):
            logout()


# ============================================================================
# FORCED PASSWORD RESET
# ============================================================================
def render_forced_password_reset():
    user = get_current_user()
    if not user:
        return False
    if not has_approved_password_reset(user['id']):
        st.session_state['force_password_reset'] = False
        return False
    st.markdown("""
    <div style="max-width: 600px; margin: 40px auto; background: white; border-radius: 16px; padding: 30px; box-shadow: 0 8px 30px rgba(0,0,0,0.15); border-top: 5px solid #2e86c1;">
        <h2 style="color: #1a5276; text-align: center;">🔑 Set Your New Password</h2>
        <p style="color: #555; text-align: center;">Your password reset request has been approved. Please set a new password to continue.</p>
    </div>
    """, unsafe_allow_html=True)
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        with st.form("forced_reset_form", clear_on_submit=True):
            new_pw = st.text_input("New Password", type="password", key="fr_new")
            confirm_pw = st.text_input("Confirm New Password", type="password", key="fr_confirm")
            submitted = st.form_submit_button("✅ Set New Password", type="primary", width='stretch')
            if submitted:
                if not new_pw or not confirm_pw:
                    st.warning("Please fill both fields.")
                elif new_pw != confirm_pw:
                    st.error("Passwords do not match.")
                elif len(new_pw) < 6:
                    st.error("Password must be at least 6 characters.")
                else:
                    ok, msg = complete_password_reset(user['id'], new_pw)
                    if ok:
                        st.success(msg); time.sleep(1.2); logout()
                    else:
                        st.error(msg)
        if st.button("🚪 Cancel & Logout", width='stretch'):
            logout()
    return True


def render_admin_password_resets_tab():
    st.markdown("### 🔑 Password Reset Requests")
    requests_list = get_password_reset_requests()
    if not requests_list:
        st.info("✅ No pending password reset requests."); return
    pending = [r for r in requests_list if not r.get('password_reset_approved', False)]
    approved = [r for r in requests_list if r.get('password_reset_approved', False)]
    if pending:
        st.markdown(f"#### ⏳ Pending Approval ({len(pending)})")
        for req in pending:
            st.markdown(f"""
            <div style="background: #fff8e1; padding: 15px; border-radius: 10px; margin-bottom: 10px; border-left: 4px solid #ffc107;">
                <strong>{req.get('full_name', 'Unknown')}</strong><br>
                <span style="color: #666;">📧 {req.get('email', '')}</span><br>
                <span style="font-size: 12px; color: #999;">Requested: {req.get('password_reset_requested_at', '')[:19]}</span>
            </div>
            """, unsafe_allow_html=True)
            c1, c2, c3 = st.columns([1, 1, 3])
            with c1:
                if st.button("✅ Approve", key=f"appr_reset_{req['id']}", width='stretch'):
                    if approve_password_reset(str(req['id'])):
                        st.success("Approved."); st.rerun()
            with c2:
                if st.button("❌ Reject", key=f"rej_reset_{req['id']}", width='stretch'):
                    if reject_password_reset(str(req['id'])):
                        st.success("Rejected."); st.rerun()
            st.divider()
    if approved:
        st.markdown(f"#### ✅ Approved (Awaiting User Reset) ({len(approved)})")
        for req in approved:
            st.markdown(f"""
            <div style="background: #e8f5e9; padding: 15px; border-radius: 10px; margin-bottom: 10px; border-left: 4px solid #28a745;">
                <strong>{req.get('full_name', 'Unknown')}</strong><br>
                <span style="color: #666;">📧 {req.get('email', '')}</span><br>
                <span style="font-size: 12px; color: #999;">Approved: {req.get('password_reset_approved_at', '')[:19]}</span>
            </div>
            """, unsafe_allow_html=True)
            if st.button("↩️ Revoke Approval", key=f"revoke_reset_{req['id']}", width='stretch'):
                if reject_password_reset(str(req['id'])):
                    st.success("Revoked."); st.rerun()
            st.divider()


# ============================================================================
# SUPABASE + DATA LOADING
# ============================================================================
@st.cache_resource
def init_supabase():
    try:
        supabase_url = st.secrets["SUPABASE_URL"]
        supabase_key = st.secrets["SUPABASE_KEY"]
        return create_client(supabase_url, supabase_key)
    except Exception as e:
        st.error(f"Supabase connection error: {e}")
        return None

_supabase = None

def get_supabase():
    global _supabase
    if _supabase is None:
        _supabase = init_supabase()
    return _supabase

RESPONSIBLE_BODIES = [
    "EPSS_CMD", "EPSS_DMD", "EPSS_PMD", "EPSS_Finance",
    "MOH_PMED", "MOH_Program", "MSH_SCS", "Other"
]


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_national_data_raw():
    supabase = get_supabase()
    if supabase is None: return pd.DataFrame()
    try:
        all_data = []; page = 0; page_size = 1000
        while True:
            response = supabase.table("health_data").select("*").range(page * page_size, (page + 1) * page_size - 1).execute()
            if not response.data: break
            all_data.extend(response.data)
            if len(response.data) < page_size: break
            page += 1
        if not all_data: return pd.DataFrame()
        df = pd.DataFrame(all_data)
        if 'id' in df.columns: df = df.drop(columns=['id'])
        return df
    except Exception as e:
        st.error(f"Error loading national data: {e}"); return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def process_national_data(df):
    if df.empty: return df
    column_mapping = {
        'material_description': 'Material Description',
        'adama_branch': 'Adama Branch', 'addis_ababa_branch_1': 'Addis Ababa Branch 1',
        'addis_ababa_branch_2': 'Addis Ababa Branch 2', 'arba_minch_branch': 'Arba Minch Branch',
        'assosa_branch': 'Assosa Branch', 'bahir_dar_branch': 'Bahir Dar Branch',
        'dessie_branch': 'Dessie Branch', 'dire_dawa_branch': 'Dire Dawa Branch',
        'gambela_branch': 'Gambela Branch', 'gondar_branch': 'Gondar Branch',
        'hawassa_branch': 'Hawassa Branch', 'jigjiga_branch': 'Jigjiga Branch',
        'jimma_branch': 'Jimma Branch', 'kebridahar_branch': 'Kebridahar Branch',
        'mekele_branch': 'Mekele Branch', 'negele_borena_branch': 'Negele Borena Branch',
        'nekemte_branch': 'Nekemte Branch', 'semera_branch': 'Semera Branch',
        'shire_branch': 'Shire Branch', 'head_office': 'Head Office', 'hubs': 'Hubs',
        'nsoh': 'NSOH', 'expiry': 'Expiry'
    }
    existing_mapping = {k: v for k, v in column_mapping.items() if k in df.columns}
    df = df.rename(columns=existing_mapping)
    df = df.loc[:, ~df.columns.str.contains("^Unnamed")]
    df.columns = df.columns.str.strip()
    for col in df.columns:
        if df[col].dtype == 'object':
            df[col] = df[col].fillna("")
    return df


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_national_data():
    df_raw = load_national_data_raw()
    if df_raw.empty: return pd.DataFrame()
    return process_national_data(df_raw)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_issue_data_raw():
    supabase = get_supabase()
    if supabase is None: return pd.DataFrame()
    try:
        all_data = []; page = 0; page_size = 1000
        while True:
            response = supabase.table("issue_data").select("material_descr, plant, delivery_date, region_descr, quantity").range(page * page_size, (page + 1) * page_size - 1).execute()
            if not response.data: break
            all_data.extend(response.data)
            if len(response.data) < page_size: break
            page += 1
        if not all_data: return pd.DataFrame()
        return pd.DataFrame(all_data)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def process_issue_data(df):
    if df.empty: return df
    df = df.rename(columns={
        'material_descr': 'Material Description', 'plant': 'Plant',
        'delivery_date': 'Delivery Date', 'region_descr': 'Region',
        'quantity': 'Quantity'
    })
    df['Quantity'] = pd.to_numeric(df['Quantity'], errors='coerce').fillna(0)
    if 'Delivery Date' in df.columns:
        df['Delivery Date'] = pd.to_datetime(df['Delivery Date'], errors='coerce')
    return df


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_issue_data():
    df_raw = load_issue_data_raw()
    if df_raw.empty: return pd.DataFrame()
    return process_issue_data(df_raw)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def compute_issue_pivot_cached(program_materials_tuple):
    if not program_materials_tuple: return pd.DataFrame()
    issue_data = load_issue_data()
    if issue_data.empty: return pd.DataFrame()
    filtered = issue_data[issue_data['Material Description'].isin(program_materials_tuple)]
    filtered = filtered[~filtered['Plant'].str.contains('Head Office|HO01', case=False, na=False)]
    if 'Delivery Date' in filtered.columns and not filtered.empty:
        monthly = filtered.copy()
        monthly['Month'] = monthly['Delivery Date'].dt.strftime('%b-%Y')
        pivot = monthly.groupby(['Material Description', 'Month'])['Quantity'].sum().reset_index()
        pivot = pivot.pivot_table(index='Material Description', columns='Month', values='Quantity', fill_value=0)
        if not pivot.empty:
            month_order = sort_months_chronologically(list(pivot.columns))
            pivot = pivot[month_order]
            pivot = pivot.reset_index()
            return pivot
    return pd.DataFrame()


def compute_issue_pivot(program_materials_tuple):
    return compute_issue_pivot_cached(program_materials_tuple)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_new_deliveries_raw():
    supabase = get_supabase()
    if supabase is None: return pd.DataFrame()
    try:
        all_data = []; page = 0; page_size = 1000
        while True:
            response = supabase.table("new_deliveries").select("*").range(page * page_size, (page + 1) * page_size - 1).execute()
            if not response.data: break
            all_data.extend(response.data)
            if len(response.data) < page_size: break
            page += 1
        if not all_data: return pd.DataFrame()
        return pd.DataFrame(all_data)
    except Exception as e:
        st.error(f"Error loading new_deliveries: {e}"); return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def process_new_deliveries(df):
    if df.empty: return df
    possible_material = ['material_description', 'material_descr', 'material', 'item_description', 'item']
    possible_date = ['posting_date', 'postingdate', 'date', 'delivery_date', 'deliverydate']
    possible_qty = ['quantity', 'qty', 'delivered_quantity', 'delivered_qty', 'order_qty']
    material_col = None; date_col = None; qty_col = None
    for col in df.columns:
        col_lower = col.lower().strip()
        if material_col is None and any(p in col_lower for p in possible_material): material_col = col
        if date_col is None and any(p in col_lower for p in possible_date): date_col = col
        if qty_col is None and any(p in col_lower for p in possible_qty): qty_col = col
    if material_col is None or date_col is None or qty_col is None: return pd.DataFrame()
    df = df.rename(columns={material_col: 'Material Description', date_col: 'Posting Date', qty_col: 'Quantity'})
    df['Quantity'] = pd.to_numeric(df['Quantity'], errors='coerce').fillna(0)
    df['Posting Date'] = pd.to_datetime(df['Posting Date'], errors='coerce')
    df = df.dropna(subset=['Posting Date'])
    df = df[['Material Description', 'Posting Date', 'Quantity']]
    return df


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_new_deliveries():
    df_raw = load_new_deliveries_raw()
    if df_raw.empty: return pd.DataFrame()
    return process_new_deliveries(df_raw)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_google_sheets_raw(sheet_id):
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
    try:
        session = requests.Session()
        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
        })
        session.trust_env = False
        response = session.get(url, timeout=30)
        response.raise_for_status()
        ctype = response.headers.get('Content-Type', '')
        if 'html' in ctype.lower():
            # Google returned a login / consent page instead of the xlsx
            raise RuntimeError("Google returned a web page instead of the spreadsheet "
                               "(sheet is not shared as 'Anyone with the link can view').")
        return response.content
    except Exception as e:
        # Re-raise so the failure is NOT cached; load_google_sheets handles it.
        raise RuntimeError(f"{type(e).__name__}: {e}") from e


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def process_google_sheets(content):
    if content is None: return {}
    # Errors propagate (st.cache_data never caches exceptions) so a parse failure is
    # reported by load_google_sheets and retried, instead of being cached as {}.
    sheets = pd.read_excel(BytesIO(content), sheet_name=None, header=2, engine='openpyxl')
    cleaned = {}
    for name, df in sheets.items():
        if df.empty:
            cleaned[name] = df; continue
        # astype(str): headers can be numbers/dates, which break the .str accessor
        df = df.loc[:, ~df.columns.astype(str).str.contains("^Unnamed")]
        df.columns = df.columns.astype(str).str.strip()
        for col in df.columns:
            # pandas 3 reads text as the dedicated "str" dtype, not "object"
            if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
                df[col] = df[col].fillna("")
        cleaned[name] = df
    return cleaned


def load_google_sheets_fallback():
    return {
        "Malaria": pd.DataFrame(), "HIV": pd.DataFrame(), "TB": pd.DataFrame(),
        "OI and Hepatitis": pd.DataFrame(), "Nutrition": pd.DataFrame(),
        "Lab TB": pd.DataFrame(), "HIV Lab": pd.DataFrame()
    }


def load_google_sheets(sheet_id):
    # Not cached itself: the raw download and the parsing are cached, but only on
    # success, so a transient failure is retried on the next rerun.
    try:
        content = load_google_sheets_raw(sheet_id)
    except Exception as e:
        st.session_state["_gs_error"] = str(e)
        return load_google_sheets_fallback()
    try:
        result = process_google_sheets(content)
    except Exception as e:
        st.session_state["_gs_error"] = f"Excel parsing error: {type(e).__name__}: {e}"
        return load_google_sheets_fallback()
    if not result:
        st.session_state["_gs_error"] = "The spreadsheet downloaded but contained no sheets."
        return load_google_sheets_fallback()
    st.session_state.pop("_gs_error", None)
    return result


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_branch_amc_raw(sheet_id):
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
    try:
        session = requests.Session()
        session.headers.update({'User-Agent': 'Mozilla/5.0'})
        session.trust_env = False
        response = session.get(url, timeout=45)
        response.raise_for_status()
        return response.content
    except Exception:
        return None


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def process_branch_amc(content):
    if content is None: return pd.DataFrame()
    try:
        df = pd.read_excel(BytesIO(content), header=0)
        df = df.loc[:, ~df.columns.str.contains("^Unnamed")]
        df.columns = df.columns.str.strip()
        for col in df.columns:
            if df[col].dtype == 'object':
                df[col] = df[col].fillna("")
        return df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_branch_amc(sheet_id):
    content = load_branch_amc_raw(sheet_id)
    if content is None: return pd.DataFrame()
    return process_branch_amc(content)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_ho_nsoh_snapshots_raw():
    supabase = get_supabase()
    if supabase is None: return pd.DataFrame()
    try:
        all_data = []; page = 0; page_size = 1000
        while True:
            response = supabase.table("ho_nsoh_snapshots").select("*").order("snapshot_date").range(page * page_size, (page + 1) * page_size - 1).execute()
            if not response.data: break
            all_data.extend(response.data)
            if len(response.data) < page_size: break
            page += 1
        if not all_data: return pd.DataFrame()
        return pd.DataFrame(all_data)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def process_ho_nsoh_snapshots(df):
    if df.empty: return df
    if 'snapshot_date' in df.columns:
        df['snapshot_date'] = pd.to_datetime(df['snapshot_date']).dt.date
    return df


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_ho_nsoh_snapshots():
    df_raw = load_ho_nsoh_snapshots_raw()
    if df_raw.empty: return pd.DataFrame()
    return process_ho_nsoh_snapshots(df_raw)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_dos_tracking_raw():
    supabase = get_supabase()
    if supabase is None: return {}
    try:
        response = supabase.table("dos_tracking").select("*").execute()
        if response.data:
            dos_tracking = {}
            for rec in response.data:
                material = rec['material_description']
                dos_tracking[material] = {
                    'days': rec.get('current_dos', 0),
                    'is_out_of_stock': rec.get('is_out_of_stock', False)
                }
            return dos_tracking
        return {}
    except Exception:
        return {}


def load_dos_tracking():
    return load_dos_tracking_raw()


def save_dos_tracking(dos_tracking):
    supabase = get_supabase()
    if supabase is None: return False
    try:
        records = []
        for material, data in dos_tracking.items():
            records.append({
                'material_description': material,
                'current_dos': data['days'],
                'is_out_of_stock': data['is_out_of_stock']
            })
        if records:
            supabase.table("dos_tracking").upsert(records).execute()
            return True
        return False
    except Exception:
        return False


# ============================================================================
# EXPERT PLAN RECORDS
# ============================================================================
def _user_programs_key():
    """Current user's assigned programs as a hashable tuple (empty = no restriction).
    NOT cached: it must be evaluated for every user on every run, and is passed
    into the cached loaders below so each program set gets its own cache entry."""
    try:
        progs = get_user_program_access()
    except Exception:
        progs = None
    if not progs or "All" in progs:
        return ()
    return tuple(sorted(str(p) for p in progs))


@st.cache_data(ttl=300, show_spinner=False)
def _load_expert_plan_records_cached(program, quarter, year, allowed_programs):
    supabase = get_supabase()
    if supabase is None: return []
    try:
        query = supabase.table("expert_plan_records").select("*")
        # Only return records of the program(s) assigned to the user
        if allowed_programs:
            query = query.in_("program", list(allowed_programs))
        if program:
            _pl = _prog_list(program)
            if _pl and len(_pl) > 1: query = query.in_("program", _pl)
            elif _pl: query = query.eq("program", _pl[0])
        if quarter: query = query.eq("quarter", quarter)
        if year: query = query.eq("year", year)
        response = query.order("created_at", desc=True).execute()
        if response.data:
            records = []
            for rec in response.data:
                records.append({
                    'record_id': rec.get('record_id'), 'Material': rec.get('material'),
                    'NSOH': rec.get('nsoh'), 'AMC': rec.get('amc'),
                    'PMOS': rec.get('pmos'), 'NMOS': rec.get('nmos'),
                    'TMOS': rec.get('tmos'), 'Purchase Order': rec.get('purchase_order'),
                    'Order Quantity': rec.get('order_quantity'),
                    'Identified Problem': rec.get('identified_problem'),
                    'Action Point': rec.get('action_point'),
                    'Responsible Body': rec.get('responsible_body'),
                    'Due Date': rec.get('due_date'), 'Level of Urgency': rec.get('level_of_urgency') or '',
                    'Completion Date': rec.get('completion_date'),
                    'Justification': rec.get('justification') or '',
                    'Corrective Action': rec.get('corrective_action') or '',
                    'Corrective Due Date': rec.get('corrective_due_date') or '',
                    'Corrective Responsible Body': rec.get('corrective_responsible_body') or '',
                    'Status': rec.get('status', 'Pending'), 'Quarter': rec.get('quarter'),
                    'Year': rec.get('year'), 'Program': rec.get('program'),
                    'Updated At': rec.get('updated_at'), 'Created At': rec.get('created_at'),
                })
            return records
        return []
    except Exception:
        return []


def load_expert_plan_records(program=None, quarter=None, year=None):
    return _load_expert_plan_records_cached(program, quarter, year, _user_programs_key())


# keep existing `load_expert_plan_records.clear()` calls working
load_expert_plan_records.clear = _load_expert_plan_records_cached.clear


def save_expert_plan_record(record):
    supabase = get_supabase()
    if supabase is None: return False
    try:
        data = {
            'record_id': record.get('record_id'), 'material': record.get('Material'),
            'nsoh': record.get('NSOH'), 'amc': record.get('AMC'),
            'pmos': record.get('PMOS'), 'nmos': record.get('NMOS'), 'tmos': record.get('TMOS'),
            'purchase_order': record.get('Purchase Order'),
            'order_quantity': record.get('Order Quantity'),
            'identified_problem': record.get('Identified Problem'),
            'action_point': record.get('Action Point'),
            'responsible_body': record.get('Responsible Body'),
            'due_date': record.get('Due Date'),
            'level_of_urgency': record.get('Level of Urgency'),
            'completion_date': record.get('Completion Date'),
            'status': record.get('Status', 'Pending'), 'quarter': record.get('Quarter'),
            'year': int(record.get('Year')) if record.get('Year') else None,
            'program': record.get('Program')
        }
        existing = supabase.table("expert_plan_records").select("record_id").eq("record_id", data['record_id']).execute()

        def _write(payload):
            if existing.data:
                supabase.table("expert_plan_records").update(payload).eq("record_id", payload['record_id']).execute()
            else:
                supabase.table("expert_plan_records").insert(payload).execute()

        try:
            _write(data)
        except Exception as _e:
            if 'level_of_urgency' in str(_e):
                # Column not created yet in Supabase: save everything else
                data.pop('level_of_urgency', None)
                _write(data)
                st.warning("⚠️ Level of Urgency was not saved: add a text column named "
                           "'level_of_urgency' to the 'expert_plan_records' table in Supabase.")
            else:
                raise
        load_expert_plan_records.clear()
        return True
    except Exception as e:
        st.error(f"Save failed: {e}"); return False


def save_ap_review_entry(record_id, justification, corrective_action, corrective_due_date=None,
                         corrective_body=""):
    """Save only the AP Progress Review fields of one record (never touches the plan itself)."""
    supabase = get_supabase()
    if supabase is None:
        return False
    payload = {
        "justification": (justification or "").strip(),
        "corrective_action": (corrective_action or "").strip(),
        "corrective_due_date": corrective_due_date.isoformat() if corrective_due_date else None,
    }
    try:
        try:
            supabase.table("expert_plan_records").update(
                {**payload, "corrective_responsible_body": (corrective_body or "").strip()}
            ).eq("record_id", record_id).execute()
        except Exception as e:
            if "corrective_responsible_body" not in str(e):
                raise
            # Column not created yet: still save the other review fields, and say what to add
            supabase.table("expert_plan_records").update(payload).eq("record_id", record_id).execute()
            if (corrective_body or "").strip():
                st.warning("Saved, but the Responsible Body could not be stored: add the column in Supabase "
                           "(SQL: alter table expert_plan_records add column if not exists "
                           "corrective_responsible_body text;).")
        load_expert_plan_records.clear()
        return True
    except Exception as e:
        if any(k in str(e) for k in ("justification", "corrective_action", "corrective_due_date")):
            st.error("The review fields could not be saved: add these columns to the 'expert_plan_records' "
                     "table in Supabase (SQL: alter table expert_plan_records add column if not exists "
                     "justification text, add column if not exists corrective_action text, "
                     "add column if not exists corrective_due_date date;).")
        else:
            st.error(f"Save failed: {e}")
        return False


def delete_expert_plan_record(record_id):
    supabase = get_supabase()
    if supabase is None: return False
    try:
        supabase.table("expert_plan_records").delete().eq("record_id", record_id).execute()
        load_expert_plan_records.clear()
        return True
    except Exception:
        return False


# ============================================================================
# CALCULATIONS
# ============================================================================
def calculate_dos(df):
    dos_tracking = load_dos_tracking()
    updated = {}
    for idx, row in df.iterrows():
        material = row.get('Material Description')
        if pd.isna(material): continue
        nmos = row.get('NMOS', 1)
        if pd.isna(nmos): nmos = 1
        is_out = nmos < 1
        if material not in dos_tracking:
            updated[material] = {'days': 1 if is_out else 0, 'is_out_of_stock': is_out}
        else:
            prev = dos_tracking[material]
            if is_out:
                days = prev.get('days', 0) + 1
                updated[material] = {'days': days, 'is_out_of_stock': True}
            else:
                updated[material] = {'days': 0, 'is_out_of_stock': False}
    save_dos_tracking(updated)
    return {material: data['days'] for material, data in updated.items()}


RISK_TYPE_LABELS = {
    'Risk of Stock out': 'Risk Stock Out',
    'Expiry Risk': 'Risk Expiry',
    'Critical Risk': 'Critical Risk',
    '': 'None',
}


DEFAULT_MIN_STOCK_MOS = 6
DEFAULT_MAX_STOCK_MOS = 18
VACCINE_MIN_STOCK_MOS = 4
VACCINE_MAX_STOCK_MOS = 10
STOCK_LIMITS_SHEET_ID = "14VvZ7IyOmpM4SZrY5_ArHDgLkeFN4inW"


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _vaccine_material_set():
    try:
        gs = load_google_sheets(STOCK_LIMITS_SHEET_ID)
        if gs and 'Vaccine' in gs and 'Material Description' in gs['Vaccine'].columns:
            return frozenset(gs['Vaccine']['Material Description'].dropna().astype(str).str.strip())
    except Exception:
        pass
    return frozenset()


def get_stock_limits(material=None):
    """Return (min_stock, max_stock) in months. Vaccine: 4 / 10. Everything else: 6 / 18."""
    try:
        if material is not None and str(material).strip() in _vaccine_material_set():
            return VACCINE_MIN_STOCK_MOS, VACCINE_MAX_STOCK_MOS
    except Exception:
        pass
    return DEFAULT_MIN_STOCK_MOS, DEFAULT_MAX_STOCK_MOS


def get_reorder_point(material=None):
    return get_stock_limits(material)[0] + 2   # 8 default (6+2), 6 for vaccine (4+2)


# Max stock level used for the "Mobilize & initiate purchase" quantity (all materials)
MOBILIZE_MAX_MOS = 18


def project_mobilize_event(nmos, pipeline_mos, min_s, amc, max_mos=MOBILIZE_MAX_MOS, horizon=12):
    """Same month-by-month projection as the NMOS trend chart. Each month consumes 1 MOS; pipeline
    stages (GIT, LC, WB, TMD) are expedited when NMOS falls below the minimum; once the pipeline is
    used up and NMOS falls below the reorder point (min + 2), a purchase must be initiated.
    Returns None when everything is OK, else {'month_offset', 'nmos_before', 'qty'} where
    nmos_before = NMOS of the month just before initiation and qty = (max_mos - nmos_before) x AMC."""
    try:
        running = float(nmos) if pd.notna(nmos) else 0.0
        amc = float(amc) if pd.notna(amc) else 0.0
    except Exception:
        return None
    if amc <= 0:
        return None
    reorder = float(min_s) + 2
    stages = [float(x) for x in pipeline_mos if x and float(x) > 0]
    idx = 0
    for i in range(1, horizon + 1):
        before = running
        after = running - 1.0
        fired = False
        if idx < len(stages) and (before < min_s or after < min_s):
            after += stages[idx]; idx += 1; fired = True
        if not fired and idx >= len(stages) and after < reorder:
            shortfall = max_mos - before
            if shortfall <= 0:
                return None
            return {'month_offset': i, 'nmos_before': before, 'qty': int(shortfall * amc)}
        running = max(0.0, after)
    return None


def build_purchase_action(row, nmos, amc, min_s):
    """Action text: Mobilize & initiate purchase request - (18 - NMOS of month before initiation) x AMC = qty.
    Returns None when everything is OK (no purchase initiation needed)."""
    def _f(k):
        v = row.get(k, 0)
        try: return float(v) if pd.notna(v) else 0.0
        except Exception: return 0.0
    ev = project_mobilize_event(nmos, [_f('GIT_MOS'), _f('LC_MOS'), _f('WB_MOS'), _f('TMD_MOS')], min_s, amc)
    if ev is None:
        return None
    month_lbl = (datetime.now().replace(day=1) + pd.DateOffset(months=ev['month_offset'])).strftime('%b-%Y')
    return (f"Mobilize resource and initiate purchase request (by {month_lbl}) - "
            f"({MOBILIZE_MAX_MOS:g} - {ev['nmos_before']:.1f}) x {int(float(amc)):,} = {ev['qty']:,} units")


def categorize_stock(nmos, material=None):
    min_s, max_s = get_stock_limits(material)
    try:
        if pd.isna(nmos): return ""
        x = float(nmos)
        if x < 1: return "Stock Out"
        elif x < min_s: return "Understock"
        elif x <= max_s: return "Normal Stock"
        else: return "Overstock"
    except:
        return ""


def calculate_coefficient_of_variation(values):
    values = pd.to_numeric(values, errors='coerce')
    values = values[values.notna() & (values > 0)]
    if len(values) > 1:
        mean = values.mean(); std = values.std()
        if mean > 0: return (std / mean) * 100
    return np.nan


def calculate_risk(row):
    try:
        nmos = row.get('NMOS', np.nan)
        _min_s, _max_s = get_stock_limits(row.get('Material Description'))
        if pd.isna(nmos) or nmos < 1: return ""
        git_mos = row.get('GIT_MOS', 0) or 0
        lc_mos = row.get('LC_MOS', 0) or 0
        wb_mos = row.get('WB_MOS', 0) or 0
        tmd_mos = row.get('TMD_MOS', 0) or 0
        if 1 <= nmos < 2: return "Risk of Stock out"
        if 2 <= nmos < 4 and git_mos == 0: return "Risk of Stock out"
        if 4 <= nmos < _min_s and git_mos == 0 and lc_mos == 0 and wb_mos == 0: return "Risk of Stock out"
        if _min_s <= nmos < _min_s + 1 and git_mos == 0 and lc_mos == 0 and wb_mos == 0 and tmd_mos == 0: return "Risk of Stock out"
        return ""
    except:
        return ""


def parse_multiple_expiry_batches(expiry_str, amc):
    try:
        if pd.isna(expiry_str) or expiry_str == "":
            return [], amc if pd.notna(amc) else 0
        expiry_str = str(expiry_str)
        pattern = r'(\d[\d,]*)\s*\(([A-Za-z]+)-(\d{4})\)'
        matches = re.findall(pattern, expiry_str)
        if not matches: return [], amc if pd.notna(amc) else 0
        batches = []
        month_map = {'Jan':1, 'Feb':2, 'Mar':3, 'Apr':4, 'May':5, 'Jun':6,
                    'Jul':7, 'Aug':8, 'Sep':9, 'Oct':10, 'Nov':11, 'Dec':12}
        for quantity_str, month, year in matches:
            quantity = float(quantity_str.replace(',', ''))
            month_num = month_map.get(month[:3], 1)
            expiry_date = datetime(int(year), month_num, 1)
            remaining_mos = quantity / amc if pd.notna(amc) and amc > 0 else 0
            batches.append({'quantity': quantity, 'expiry_date': expiry_date, 'remaining_mos': round(remaining_mos, 2)})
        batches.sort(key=lambda x: x['expiry_date'])
        if pd.isna(amc) or amc <= 0: return batches, 0
        cumulative_stock = 0; has_risk = False
        for batch in batches:
            months_until_expiry = max(0, (batch['expiry_date'].year - datetime.now().year) * 12 + (batch['expiry_date'].month - datetime.now().month))
            cumulative_stock += batch['quantity']
            stock_needed = amc * months_until_expiry
            if cumulative_stock > stock_needed:
                excess = cumulative_stock - stock_needed
                batch_risk = min(batch['quantity'], excess)
                if batch_risk > 0: has_risk = True
        return batches, has_risk
    except Exception:
        return [], amc if pd.notna(amc) else 0


def get_pipeline_recommendation(row):
    git_mos = row.get('GIT_MOS', 0); lc_mos = row.get('LC_MOS', 0)
    wb_mos = row.get('WB_MOS', 0); tmd_mos = row.get('TMD_MOS', 0)
    git_po = row.get('GIT_PO', ''); lc_po = row.get('LC_PO', '')
    wb_po = row.get('WB_PO', ''); tmd_po = row.get('TMD_PO', '')
    try:
        git_mos = float(git_mos) if pd.notna(git_mos) else 0
        lc_mos = float(lc_mos) if pd.notna(lc_mos) else 0
        wb_mos = float(wb_mos) if pd.notna(wb_mos) else 0
        tmd_mos = float(tmd_mos) if pd.notna(tmd_mos) else 0
    except:
        return "Review supply chain - invalid MOS values", "EPSS_DMD"
    if git_mos > 0 and git_po and str(git_po) != 'nan' and str(git_po) != '':
        return f"Expedite the shipment of PO: {str(git_po).strip()}", "EPSS_CMD"
    elif lc_mos > 0 and lc_po and str(lc_po) != 'nan' and str(lc_po) != '':
        return f"Expedite the LC opening process of PO: {str(lc_po).strip()}", "EPSS_CMD"
    elif wb_mos > 0 and wb_po and str(wb_po) != 'nan' and str(wb_po) != '':
        return f"Expedite budget transfer for PO: {str(wb_po).strip()}", "MOH"
    elif tmd_mos > 0 and tmd_po and str(tmd_po) != 'nan' and str(tmd_po) != '':
        return f"Expedite the tender process and request for PO: {str(tmd_po).strip()}", "EPSS_TMD"
    else:
        return "No pipeline stock - initiate procurement", "MOH"


def get_expiry_risk_action(row):
    cv_category = row.get('CV Category', 'Unknown')
    hubs_pct = row.get('Hubs%', 0); ho_pct = row.get('Head Office%', 0)
    try:
        hubs_pct = float(hubs_pct) if pd.notna(hubs_pct) else 0
        ho_pct = float(ho_pct) if pd.notna(ho_pct) else 0
    except:
        hubs_pct = 0; ho_pct = 0
    if cv_category == 'High variation':
        return "Redistribution required - high variation across hubs", "EPSS_DMD, Branch Managers"
    elif hubs_pct < ho_pct:
        return "Push stock to hubs - hubs have lower stock than head office", "EPSS_DMD, Logistics"
    else:
        return "Explore donation options - excess stock that may expire", "EPSS_DMD, MOH"


def get_total_pipeline_mos(row):
    git_mos = row.get('GIT_MOS', 0); lc_mos = row.get('LC_MOS', 0)
    wb_mos = row.get('WB_MOS', 0); tmd_mos = row.get('TMD_MOS', 0)
    try:
        return float(git_mos) + float(lc_mos) + float(wb_mos) + float(tmd_mos)
    except:
        return 0


def get_end_of_month_date(year, month):
    year = int(year); month = int(month)
    if month == 12: next_month = 1; next_year = year + 1
    else: next_month = month + 1; next_year = year
    last_day = (datetime(next_year, next_month, 1) - timedelta(days=1)).day
    return datetime(year, month, last_day)


def calculate_due_date_for_pipeline(tmos_value):
    current_date = datetime.now()
    if tmos_value < 8:
        return "IMMEDIATELY"
    else:
        months_until_need = tmos_value - 8
        if months_until_need <= 0.3:
            first_day = current_date.replace(day=1)
            return f"Beginning of this month ({first_day.strftime('%d %b %Y')})"
        elif months_until_need <= 0.7:
            last_day = get_end_of_month_date(current_date.year, current_date.month)
            return f"End of this month ({last_day.strftime('%d %b %Y')})"
        else:
            target_date = current_date + timedelta(days=int(months_until_need * 30))
            return f"By {target_date.strftime('%d %b %Y')}"


MULTI_SEP = " + "


def _prog_list(sheet_name):
    """None means 'All programs'; otherwise the list of selected program names."""
    if sheet_name in (None, "All", ""):
        return None
    return [p for p in str(sheet_name).split(MULTI_SEP) if p]


PROGRAM_ORDER_LIST = [
    "Malaria", "HIV", "OI and Hepatitis", "Hepatitis", "STI", "TB",
    "Drug Susceptible -TB Medicine (DS-TB)", "Drug Resisitance -TB Medicine (DR-TB)",
    "Leprosy Medicines", "Nutrition", "Lab TB", "TB diagnostics& Laboratory reagent",
    "TB Lab Supplies", "HIV Lab", "HIV VL Reagents", "CD4 ,AHD &HIV RTKs"
]


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def get_program_materials(sheet_name, user_programs_key=()):
    sheet_id = "14VvZ7IyOmpM4SZrY5_ArHDgLkeFN4inW"
    google_sheets = load_google_sheets(sheet_id)
    allowed = set(user_programs_key)  # empty = no restriction
    ordered = []
    if google_sheets:
        if sheet_name == "All":
            for prog in PROGRAM_ORDER_LIST:
                if allowed and prog not in allowed: continue
                if prog in google_sheets and 'Material Description' in google_sheets[prog].columns:
                    for mat in google_sheets[prog]['Material Description'].dropna().tolist():
                        if mat not in ordered: ordered.append(mat)
            for prog in google_sheets.keys():
                if allowed and prog not in allowed: continue
                if prog not in PROGRAM_ORDER_LIST and 'Material Description' in google_sheets[prog].columns:
                    for mat in google_sheets[prog]['Material Description'].dropna().tolist():
                        if mat not in ordered: ordered.append(mat)
        else:
            for prog in _prog_list(sheet_name):
                if allowed and prog not in allowed: continue
                if prog in google_sheets and 'Material Description' in google_sheets[prog].columns:
                    for mat in google_sheets[prog]['Material Description'].dropna().tolist():
                        if mat not in ordered: ordered.append(mat)
    return tuple(ordered)


def get_material_program(material_name, sheet_name):
    _sel = _prog_list(sheet_name)
    if _sel is not None and len(_sel) == 1: return _sel[0]
    sheet_id = "14VvZ7IyOmpM4SZrY5_ArHDgLkeFN4inW"
    google_sheets = load_google_sheets(sheet_id)
    if google_sheets and _sel is not None:
        for prog in _sel:
            if prog in google_sheets and 'Material Description' in google_sheets[prog].columns:
                if material_name in google_sheets[prog]['Material Description'].dropna().tolist():
                    return prog
    if google_sheets:
        for prog in PROGRAM_ORDER_LIST:
            if prog in google_sheets and 'Material Description' in google_sheets[prog].columns:
                if material_name in google_sheets[prog]['Material Description'].dropna().tolist():
                    return prog
        for prog in google_sheets.keys():
            if prog not in PROGRAM_ORDER_LIST and 'Material Description' in google_sheets[prog].columns:
                if material_name in google_sheets[prog]['Material Description'].dropna().tolist():
                    return prog
    return "Multiple Programs"


def order_df_by_program(df, ordered_materials_tuple, material_col='Material Description'):
    if df.empty or material_col not in df.columns: return df
    order_map = {mat: idx for idx, mat in enumerate(ordered_materials_tuple)}
    df['_order'] = df[material_col].map(order_map)
    df['_order'] = df['_order'].fillna(len(ordered_materials_tuple) + 1)
    df = df.sort_values('_order')
    df = df.drop(columns=['_order'])
    return df


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def compute_nsoh_pivot():
    df = load_ho_nsoh_snapshots()
    if df.empty: return pd.DataFrame()
    df['month_year'] = pd.to_datetime(df['snapshot_date']).dt.strftime('%b-%Y')
    pivot = df.pivot_table(index='material_description', columns='month_year', values='nsoh', aggfunc='first')
    month_cols_sorted = sort_months_chronologically(list(pivot.columns))
    pivot = pivot[month_cols_sorted]
    pivot = pivot.reset_index().rename(columns={'material_description': 'Material Description'})
    return pivot


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def compute_new_deliveries_pivot(program_materials_tuple):
    deliveries = load_new_deliveries()
    if deliveries.empty: return pd.DataFrame()
    if program_materials_tuple:
        filtered = deliveries[deliveries['Material Description'].isin(program_materials_tuple)]
        if 'Posting Date' in filtered.columns and not filtered.empty:
            monthly = filtered.copy()
            monthly['Month'] = monthly['Posting Date'].dt.strftime('%b-%Y')
            pivot = monthly.groupby(['Material Description', 'Month'])['Quantity'].sum().reset_index()
            pivot = pivot.pivot_table(index='Material Description', columns='Month', values='Quantity', fill_value=0)
            if not pivot.empty:
                month_order = sort_months_chronologically(list(pivot.columns))
                pivot = pivot[month_order]
                pivot = pivot.reset_index()
                return pivot
    return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def compute_consumption_pivot(program_materials_tuple):
    nsoh_raw = load_ho_nsoh_snapshots()
    deliveries_raw = load_new_deliveries()
    if nsoh_raw.empty or deliveries_raw.empty: return pd.DataFrame()
    if program_materials_tuple:
        nsoh_raw = nsoh_raw[nsoh_raw['material_description'].isin(program_materials_tuple)]
        deliveries_raw = deliveries_raw[deliveries_raw['Material Description'].isin(program_materials_tuple)]
    else:
        return pd.DataFrame()
    nsoh_raw['Month'] = pd.to_datetime(nsoh_raw['snapshot_date']).dt.strftime('%b-%Y')
    deliveries_raw['Month'] = deliveries_raw['Posting Date'].dt.strftime('%b-%Y')
    deliveries_agg = deliveries_raw.groupby(['Material Description', 'Month'])['Quantity'].sum().reset_index()
    nsoh_agg = nsoh_raw.groupby(['material_description', 'Month'])['nsoh'].first().reset_index()
    nsoh_agg.rename(columns={'material_description': 'Material Description', 'nsoh': 'NSOH'}, inplace=True)
    combined = pd.merge(nsoh_agg, deliveries_agg, on=['Material Description', 'Month'], how='outer')
    combined.fillna({'NSOH': 0, 'Quantity': 0}, inplace=True)
    combined['Month_dt'] = pd.to_datetime(combined['Month'], format='%b-%Y')
    combined.sort_values(['Material Description', 'Month_dt'], inplace=True)
    combined['Prev_NSOH'] = combined.groupby('Material Description')['NSOH'].shift(1)
    combined['Consumption'] = combined['Prev_NSOH'] - combined['NSOH'] + combined['Quantity']
    combined.loc[combined['Prev_NSOH'].isna(), 'Consumption'] = np.nan
    combined.loc[combined['Consumption'] < 0, 'Consumption'] = 0
    pivot = combined.pivot_table(index='Material Description', columns='Month', values='Consumption', aggfunc='first')
    month_order = sort_months_chronologically(list(pivot.columns))
    pivot = pivot[month_order]
    pivot = pivot.reset_index().rename(columns={'index': 'Material Description'})
    return pivot


# ============================================================================
# GET FILTERED DATA
# ============================================================================
@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def get_filtered_data(sheet_name, subcategory_filter, user_programs_key=()):
    df_national = load_national_data()
    sheet_id_amc = "14VvZ7IyOmpM4SZrY5_ArHDgLkeFN4inW"
    google_sheets = load_google_sheets(sheet_id_amc)
    branch_amc_data = load_branch_amc("12Z5xqX32QIzjoN6tNvGbjutMheXx5US1")
    # Taken from the cache key (not read inside) so users never share cached results
    user_programs = list(user_programs_key)

    _restricted = bool(user_programs and "All" not in user_programs)
    _progs = _prog_list(sheet_name)
    if _progs is None:
        _progs = list(user_programs) if _restricted else list(google_sheets.keys())
    elif _restricted:
        _denied = [p for p in _progs if p not in user_programs]
        if _denied:
            st.warning(f"You don't have access to the {', '.join(_denied)} program.")
        _progs = [p for p in _progs if p in user_programs]
    all_dfs = []
    for prog in _progs:
        if prog in google_sheets and not google_sheets[prog].empty:
            df_copy = google_sheets[prog].copy()
            df_copy.columns = df_copy.columns.astype(str)
            if df_copy.columns.duplicated().any():
                df_copy = df_copy.loc[:, ~df_copy.columns.duplicated()]
            all_dfs.append(df_copy)
    df_google = pd.concat(all_dfs, ignore_index=True, sort=False) if all_dfs else pd.DataFrame()

    if not df_google.empty and not df_national.empty:
        required_cols = ['Material Description', 'AMC', 'GIT_PO', 'GIT_Qty', 'GIT_MOS',
                         'LC_PO', 'LC_Qty', 'LC_MOS', 'WB_PO', 'WB_Qty', 'WB_MOS',
                         'TMD_PO', 'TMD_Qty', 'TMD_MOS', "Status"]
        available_cols = [c for c in required_cols if c in df_google.columns]
        df_google = df_google[available_cols]
        df_national = df_national.drop_duplicates(subset=['Material Description'], keep='first')
        df_google = df_google.drop_duplicates(subset=['Material Description'], keep='first')
        df = df_national.merge(df_google, on="Material Description", how="right")
        df = df.drop_duplicates(subset=['Material Description'], keep='first')
    else:
        df = df_national.copy()
    if df.empty: return pd.DataFrame()

    if user_programs and "All" not in user_programs:
        program_materials = []
        for prog in user_programs:
            if prog in google_sheets and 'Material Description' in google_sheets[prog].columns:
                program_materials.extend(google_sheets[prog]['Material Description'].dropna().tolist())
        if program_materials:
            df = df[df['Material Description'].isin(program_materials)]
        else:
            return pd.DataFrame()

    if 'S/N' in df.columns: df = df.drop(columns=['S/N'])

    text_columns = ['Status', 'Expiry', 'GIT_PO', 'LC_PO', 'WB_PO', 'TMD_PO']
    numeric_columns = [col for col in df.columns if col not in text_columns + ['Material Description']]
    for col in numeric_columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')

    if 'NSOH' in df.columns and 'AMC' in df.columns:
        df['NSOH'] = pd.to_numeric(df['NSOH'], errors='coerce')
        df['AMC'] = pd.to_numeric(df['AMC'], errors='coerce')
        mask = (df['AMC'] > 0) & (df['NSOH'].isna())
        df.loc[mask, 'NSOH'] = 0
        df['NSOH'] = df['NSOH'].fillna(0)

    if 'NSOH' in df.columns and 'AMC' in df.columns:
        nsoh = pd.to_numeric(df['NSOH'], errors='coerce')
        amc = pd.to_numeric(df['AMC'], errors='coerce')
        amc = amc.replace(0, np.nan)
        nmos = nsoh / amc
        nmos = nmos.replace([np.inf, -np.inf], np.nan)
        df['NMOS'] = nmos.round(2)

    dos_dict = calculate_dos(df)
    df['DOS'] = df['Material Description'].map(dos_dict).fillna(0).astype(int)

    mos_cols = ['NMOS', 'GIT_MOS', 'LC_MOS', 'WB_MOS', 'TMD_MOS']
    available_mos = []
    for col in mos_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
            available_mos.append(col)
    df['TMOS'] = df[available_mos].sum(axis=1) if available_mos else np.nan

    if 'NMOS' in df.columns:
        df['Stock Status'] = df.apply(lambda _r: categorize_stock(_r.get('NMOS'), _r.get('Material Description')), axis=1)

    if 'Hubs' in df.columns and 'Head Office' in df.columns and 'NSOH' in df.columns:
        hubs_vals = pd.to_numeric(df['Hubs'], errors='coerce').fillna(0)
        ho_vals = pd.to_numeric(df['Head Office'], errors='coerce').fillna(0)
        nsoh_vals = pd.to_numeric(df['NSOH'], errors='coerce')
        valid_mask = nsoh_vals.notna() & (nsoh_vals > 0)
        df['Hubs%'] = np.where(valid_mask, (hubs_vals / nsoh_vals * 100).round(1), np.nan)
        df['Head Office%'] = np.where(valid_mask, (ho_vals / nsoh_vals * 100).round(1), np.nan)
    else:
        df['Hubs%'] = np.nan
        df['Head Office%'] = np.nan

    if 'NMOS' in df.columns:
        df['Risk of Stock'] = df.apply(calculate_risk, axis=1)
        expiry_data = df.apply(lambda row: parse_multiple_expiry_batches(row.get('Expiry', ''), row.get('AMC', np.nan)), axis=1)
        df['Expiry Batches'] = expiry_data.apply(lambda x: x[0])
        df['Has Expiry Risk'] = expiry_data.apply(lambda x: x[1] if isinstance(x, tuple) and len(x) > 1 else False)

        def format_expiry_only(batches):
            if not batches: return ""
            parts = []
            for batch in batches:
                parts.append(f"{int(batch['quantity']):,} ({batch['expiry_date'].strftime('%b-%Y')})")
            return "; ".join(parts)

        def format_mos_with_expiry(batches):
            if not batches: return ""
            parts = []
            for batch in batches:
                mos_str = f"{batch['remaining_mos']:.2f}" if batch['remaining_mos'] > 0 else "0.00"
                expiry_str = batch['expiry_date'].strftime('%b-%Y') if batch.get('expiry_date') else ""
                parts.append(f"{mos_str} ({expiry_str})")
            return "; ".join(parts)

        df['Expiry'] = df['Expiry Batches'].apply(format_expiry_only)
        df['Expiry MOS'] = df['Expiry Batches'].apply(format_mos_with_expiry)

        risk_types = []
        for idx, row in df.iterrows():
            risk_of_stock = row.get('Risk of Stock', '') == 'Risk of Stock out'
            expiry_risk = row.get('Has Expiry Risk', False)
            if risk_of_stock and expiry_risk: risk_types.append("Critical Risk")
            elif risk_of_stock: risk_types.append("Risk of Stock out")
            elif expiry_risk: risk_types.append("Expiry Risk")
            else: risk_types.append("")
        df['Risk Type'] = risk_types

    if not branch_amc_data.empty and 'Material Description' in branch_amc_data.columns:
        branch_cols = [col for col in df.columns if 'Branch' in col or col == 'Material Description']
        if len(branch_cols) > 1:
            stock_data = df[branch_cols].copy()
            merged_cv = pd.merge(stock_data, branch_amc_data, on='Material Description', how='inner', suffixes=('_stock', '_amc'))
            if not merged_cv.empty:
                branch_cols_list = [col for col in stock_data.columns if col != 'Material Description']
                amc_cols = [col for col in branch_amc_data.columns if col != 'Material Description']
                cv_calc_data = {'Material Description': merged_cv['Material Description']}
                for i in range(min(len(branch_cols_list), len(amc_cols))):
                    stock_col = branch_cols_list[i]; amc_col = amc_cols[i]
                    stock_vals = pd.to_numeric(merged_cv[f"{stock_col}_stock"], errors='coerce')
                    amc_vals = pd.to_numeric(merged_cv[f"{amc_col}_amc"], errors='coerce')
                    with np.errstate(divide='ignore', invalid='ignore'):
                        mos_vals = np.where(amc_vals > 0, stock_vals / amc_vals, np.nan)
                    cv_calc_data[stock_col] = mos_vals
                cv_df = pd.DataFrame(cv_calc_data)
                mos_cols_for_cv = [col for col in cv_df.columns if col != 'Material Description']
                cv_df['CV (%)'] = cv_df[mos_cols_for_cv].apply(lambda row: calculate_coefficient_of_variation(row), axis=1)
                cv_df['CV (%)'] = cv_df['CV (%)'].round(1)
                def categorize_cv(cv_value):
                    if pd.isna(cv_value): return "Unknown"
                    elif cv_value < 50: return "Low variation"
                    elif cv_value <= 100: return "Moderate variation"
                    else: return "High variation"
                cv_df['CV Category'] = cv_df['CV (%)'].apply(categorize_cv)
                df = df.merge(cv_df[['Material Description', 'CV Category']], on='Material Description', how='left')
            else:
                df['CV Category'] = "Unknown"
        else:
            df['CV Category'] = "Unknown"
    else:
        df['CV Category'] = "Unknown"

    PROGRAM_HIERARCHY = {
        "OI and Hepatitis": {"subcategories": ["AHD", "Hepatitis", "OI", "STI"], "is_parent": True},
        "TB": {"subcategories": ["Drug Susceptible -TB Medicine (DS-TB)", "Drug Resisitance -TB Medicine (DR-TB)", "Leprosy Medicines", "Nutrition"], "is_parent": True},
        "Lab TB": {"subcategories": ["TB diagnostics& Laboratory reagent", "TB Lab Supplies"], "is_parent": True},
        "HIV Lab": {"subcategories": ["HIV VL Reagents", "CD4 ,AHD &HIV RTKs"], "is_parent": True}
    }
    subcategory_list = []
    for _p in (_prog_list(sheet_name) or []):
        if _p in PROGRAM_HIERARCHY:
            subcategory_list += PROGRAM_HIERARCHY[_p]["subcategories"]

    if subcategory_list:
        _names = df['Material Description'].astype(str).str.strip()
        # Header rows (AHD, OI, ...) group the materials listed under them.
        # Assign every material to its header BEFORE the header rows are removed.
        if subcategory_filter != "All" and len(_prog_list(sheet_name)) == 1:
            subcat_map = {}; current = None
            for raw, name in zip(df['Material Description'], _names):
                if name in subcategory_list: current = name
                elif current is not None: subcat_map[raw] = current
            df['Assigned Subcategory'] = df['Material Description'].map(subcat_map)
            df = df[df['Assigned Subcategory'] == subcategory_filter].copy()
            _names = df['Material Description'].astype(str).str.strip()
        df = df[~_names.isin(subcategory_list)].copy()

    if 'NMOS' in df.columns and 'NMOS_raw' not in df.columns:
        df['NMOS_raw'] = df['NMOS']

    if 'NMOS_raw' not in df.columns and 'NSOH' in df.columns and 'AMC' in df.columns:
        _nsoh_vals = pd.to_numeric(df['NSOH'], errors='coerce')
        _amc_vals = pd.to_numeric(df['AMC'], errors='coerce').replace(0, np.nan)
        df['NMOS_raw'] = (_nsoh_vals / _amc_vals).round(2)

    if 'Expiry Batches' in df.columns and 'AMC' in df.columns:
        df['NMOS'] = df.apply(
            lambda r: compute_usable_nmos(r.get('NMOS_raw', 0), r.get('AMC', 0), r.get('Expiry Batches', []) or []),
            axis=1
        )
        df['Stock Status'] = df.apply(lambda _r: categorize_stock(_r.get('NMOS'), _r.get('Material Description')), axis=1)
        _mos_cols = ['NMOS', 'GIT_MOS', 'LC_MOS', 'WB_MOS', 'TMD_MOS']
        _avail = [c for c in _mos_cols if c in df.columns]
        if _avail:
            df['TMOS'] = df[_avail].sum(axis=1)

    return df


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def compute_supply_plan(df_filtered):
    supply_plan = []; current_date = datetime.now()
    def get_future_date(months_from_now):
        target_date = current_date; months_int = int(months_from_now)
        new_year = target_date.year + ((target_date.month + months_int - 1) // 12)
        new_month = ((target_date.month + months_int - 1) % 12) + 1
        return target_date.replace(year=new_year, month=new_month, day=1)
    def get_readable_order_by(months_until_order):
        if months_until_order <= 0: return "Now"
        target_date = get_future_date(months_until_order)
        month_name = target_date.strftime('%B'); year = target_date.year
        period = "beginning" if target_date.day <= 15 else "end"
        if target_date.year == current_date.year: return f"{period} of {month_name}"
        else: return f"{period} of {month_name} {year}"

    for idx, row in df_filtered.iterrows():
        tmos = row.get('TMOS', 0); amc = row.get('AMC', 0); nmos = row.get('NMOS', 0)
        material = row['Material Description']
        git_mos = row.get('GIT_MOS', 0); lc_mos = row.get('LC_MOS', 0)
        wb_mos = row.get('WB_MOS', 0); tmd_mos = row.get('TMD_MOS', 0)
        try:
            tmos = float(tmos) if pd.notna(tmos) else 0
            amc = float(amc) if pd.notna(amc) else 0
            nmos = float(nmos) if pd.notna(nmos) else 0
            git_mos = float(git_mos) if pd.notna(git_mos) else 0
            lc_mos = float(lc_mos) if pd.notna(lc_mos) else 0
            wb_mos = float(wb_mos) if pd.notna(wb_mos) else 0
            tmd_mos = float(tmd_mos) if pd.notna(tmd_mos) else 0
        except:
            continue
        pipeline_mos = git_mos + lc_mos + wb_mos + tmd_mos
        _min_s, _max_s = get_stock_limits(material)
        _reorder = _min_s + 2
        mos_needed = _max_s - tmos
        if mos_needed > 0 and amc > 0:
            order_quantity = int(mos_needed * amc)
            if tmos <= _reorder:
                urgency = "🔴 CRITICAL"
                action = f"Place this {order_quantity:,} units IMMEDIATELY"
                order_by = "Now"
                expected_delivery = get_future_date(6)
            else:
                months_until_order = round(tmos - _reorder, 1)
                urgency = "🟡 PLAN"
                order_by_readable = get_readable_order_by(months_until_order)
                action = f"Place this {order_quantity:,} units by {order_by_readable}"
                order_by = order_by_readable
                expected_delivery = get_future_date(months_until_order + 6)
            pipeline_parts = []
            if git_mos > 0: pipeline_parts.append(f"GIT: {round(git_mos,1)}m")
            if lc_mos > 0: pipeline_parts.append(f"LC: {round(lc_mos,1)}m")
            if wb_mos > 0: pipeline_parts.append(f"WB: {round(wb_mos,1)}m")
            if tmd_mos > 0: pipeline_parts.append(f"TMD: {round(tmd_mos,1)}m")
            pipeline_status = ", ".join(pipeline_parts) if pipeline_parts else "No pipeline stock"
            supply_plan.append({
                'Material': material, 'Current TMOS': round(tmos, 2),
                'NMOS': round(nmos, 2), 'Pipeline': round(pipeline_mos, 2),
                'Pipeline Status': pipeline_status, 'AMC': int(amc),
                'MOS Needed': round(mos_needed, 2), 'Order Quantity': f"{order_quantity:,}",
                'Urgency': urgency, 'Action': action, 'Order By': order_by,
                'Expected Delivery': expected_delivery.strftime('%b %Y')
            })
    supply_df = pd.DataFrame(supply_plan).sort_values('Current TMOS', ascending=True) if supply_plan else pd.DataFrame()
    return supply_df, supply_plan


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def compute_action_plan(df_filtered):
    def get_total_pipeline_mos(row):
        git_mos = row.get('GIT_MOS', 0); lc_mos = row.get('LC_MOS', 0)
        wb_mos = row.get('WB_MOS', 0); tmd_mos = row.get('TMD_MOS', 0)
        try:
            return (float(git_mos) if pd.notna(git_mos) else 0) + (float(lc_mos) if pd.notna(lc_mos) else 0) + (float(wb_mos) if pd.notna(wb_mos) else 0) + (float(tmd_mos) if pd.notna(tmd_mos) else 0)
        except:
            return 0
    def has_pipeline(row): return get_total_pipeline_mos(row) > 0

    material_problems = {}
    for idx, row in df_filtered.iterrows():
        material = row['Material Description']
        if pd.isna(material): continue
        nmos = row.get('NMOS', 0); tmos = row.get('TMOS', 0)
        nsoh = row.get('NSOH', 0); amc = row.get('AMC', 0)
        risk_type = row.get('Risk Type', ''); has_expiry_risk = row.get('Has Expiry Risk', False)
        risk_of_stock = row.get('Risk of Stock', '')
        try:
            nmos = float(nmos) if pd.notna(nmos) else 0
            tmos = float(tmos) if pd.notna(tmos) else 0
            nsoh = float(nsoh) if pd.notna(nsoh) else 0
            amc = float(amc) if pd.notna(amc) else 0
        except:
            continue
        if amc == 0 and not has_expiry_risk: continue
        _min_s, _max_s = get_stock_limits(material)
        mos_needed_calc = max(0, _max_s - tmos)
        nsoh_formatted = f"{int(nsoh):,}" if nsoh > 0 else "0"
        amc_formatted = f"{int(amc):,}" if amc > 0 else "N/A"
        pmos = round(get_total_pipeline_mos(row), 2)
        current_date = datetime.now()
        end_of_month = get_end_of_month_date(current_date.year, current_date.month)

        if material not in material_problems:
            material_problems[material] = {
                'NSOH': nsoh_formatted, 'AMC': amc_formatted, 'PMOS': pmos,
                'NMOS': round(nmos, 2), 'TMOS': round(tmos, 2),
                'MOS Needed': round(mos_needed_calc, 2), 'problems': []
            }

        if nmos < 1:
            if has_pipeline(row): action_point, responsible_body = get_pipeline_recommendation(row)
            else:
                action_point = build_purchase_action(row, nmos, amc, _min_s) or "No purchase needed - stock is sufficient"
                responsible_body = "MOH"
            material_problems[material]['problems'].append({
                'Identified Problem': '🔴 Stock Out', 'Action Point': action_point,
                'Responsible Body': responsible_body, 'Due Date': 'IMMEDIATELY',
                'Level of Urgency': 'High'
            })

        elif nmos >= 1 and (risk_of_stock == 'Risk of Stock out' or risk_type == 'Risk of Stock out'):
            if has_pipeline(row): action_point, responsible_body = get_pipeline_recommendation(row)
            else:
                action_point = build_purchase_action(row, nmos, amc, _min_s) or "No purchase needed - stock is sufficient"
                responsible_body = "MOH"
            material_problems[material]['problems'].append({
                'Identified Problem': '🟡 Risk of Stock Out', 'Action Point': action_point,
                'Responsible Body': responsible_body,
                'Due Date': end_of_month.strftime('Before %d %b %Y'),
                'Level of Urgency': 'High'
            })

        if nmos > 0 and (has_expiry_risk or risk_type == 'Expiry Risk'):
            action_point, responsible_body = get_expiry_risk_action(row)
            material_problems[material]['problems'].append({
                'Identified Problem': '⚠️ Expiry Risk', 'Action Point': action_point,
                'Responsible Body': responsible_body, 'Due Date': 'ASAP',
                'Level of Urgency': 'Medium'
            })

        if 1 <= nmos < _min_s:
            if has_pipeline(row): action_point, responsible_body = get_pipeline_recommendation(row)
            else:
                action_point = build_purchase_action(row, nmos, amc, _min_s) or "No purchase needed - stock is sufficient"
                responsible_body = "MOH"
            material_problems[material]['problems'].append({
                'Identified Problem': '📉 Below Minimum Stock Level', 'Action Point': action_point,
                'Responsible Body': responsible_body,
                'Due Date': end_of_month.strftime('Before %d %b %Y'),
                'Level of Urgency': 'Medium'
            })

        if tmos < _max_s:
            action_point = build_purchase_action(row, nmos, amc, _min_s) or "No purchase needed - stock is sufficient"
            responsible_body = "MOH"
            due_date = calculate_due_date_for_pipeline(tmos)
            material_problems[material]['problems'].append({
                'Identified Problem': '📦 Pipeline Insufficient - Cannot Reach Max Stock',
                'Action Point': action_point, 'Responsible Body': responsible_body, 'Due Date': due_date,
                'Level of Urgency': 'Medium' if tmos < _min_s + 2 else 'Low'
            })

    for material, data in material_problems.items():
        if data['problems']:
            if any(p['Identified Problem'] == '🟡 Risk of Stock Out' for p in data['problems']):
                data['problems'] = [p for p in data['problems'] if p['Identified Problem'] != '📉 Below Minimum Stock Level']
    for material, data in material_problems.items():
        if data['problems']:
            if any(p['Identified Problem'] == '🔴 Stock Out' for p in data['problems']):
                data['problems'] = [p for p in data['problems'] if p['Identified Problem'] != '📉 Below Minimum Stock Level']
    for material, data in material_problems.items():
        if data['problems'] and data['PMOS'] == 0:
            if any(p['Identified Problem'] in ('🔴 Stock Out', '🟡 Risk of Stock Out', '📉 Below Minimum Stock Level') for p in data['problems']):
                data['problems'] = [p for p in data['problems'] if p['Identified Problem'] != '📦 Pipeline Insufficient - Cannot Reach Max Stock']

    action_plan_rows = []
    for material, data in material_problems.items():
        if data['problems']:
            for problem in data['problems']:
                action_plan_rows.append({
                    'Material': material, 'NSOH': data['NSOH'], 'AMC': data['AMC'],
                    'PMOS': data['PMOS'], 'NMOS': data['NMOS'], 'TMOS': data['TMOS'],
                    'MOS Needed': data['MOS Needed'],
                    'Identified Problem': problem['Identified Problem'],
                    'Action Point': problem['Action Point'],
                    'Responsible Body': problem['Responsible Body'],
                    'Due Date': problem['Due Date'],
                    'Level of Urgency': problem.get('Level of Urgency', 'Medium')
                })

    if action_plan_rows:
        action_df = pd.DataFrame(action_plan_rows)
        action_df = action_df.drop_duplicates(subset=['Material', 'Identified Problem'], keep='first')
        return material_problems, action_df
    return material_problems, pd.DataFrame()


def get_month_columns(df):
    pattern = re.compile(r'^[A-Za-z]{3}-\d{4}$')
    months = [col for col in df.columns if pattern.match(col)]
    return sort_months_chronologically(months)
def render_unified_historical_table(df_filtered, issue_pivot, nsoh_pivot, consumption_pivot, deliveries_pivot, ordered_materials_tuple, sheet_name):
    if df_filtered.empty:
        st.info("No data available.")
        return

    all_available_months = []
    if not nsoh_pivot.empty:
        all_available_months = sort_months_chronologically(list(get_month_columns(nsoh_pivot)))

    if not all_available_months:
        st.info("No month data available.")
        return

    st.markdown("""
    <div class="time-range-selector">
        <label>📅 Select Time Range</label>
    </div>
    """, unsafe_allow_html=True)

    col_start, col_end = st.columns(2)
    with col_start:
        start_month = st.selectbox("Start Month", all_available_months,
                                   index=max(0, len(all_available_months) - 12), key="hist_start_month")
    with col_end:
        end_month = st.selectbox("End Month", all_available_months, index=len(all_available_months) - 1, key="hist_end_month")

    if start_month and end_month:
        start_idx = all_available_months.index(start_month)
        end_idx = all_available_months.index(end_month)
        if start_idx <= end_idx:
            selected_months = all_available_months[start_idx:end_idx + 1]
        else:
            selected_months = all_available_months[start_idx:] + all_available_months[:end_idx + 1]
            selected_months = sort_months_chronologically(selected_months)
    else:
        selected_months = all_available_months

    material_list = df_filtered['Material Description'].dropna().unique().tolist()
    if not material_list:
        st.info("No materials found.")
        return

    if ordered_materials_tuple:
        order_map = {mat: idx for idx, mat in enumerate(ordered_materials_tuple)}
        material_list.sort(key=lambda x: order_map.get(x, len(ordered_materials_tuple) + 1))
    else:
        material_list.sort()

    selected_material = st.selectbox("🔍 Select Material to view historical data", material_list, key="historical_material_select")
    if not selected_material:
        return

    def get_row_data(df, material_col='Material Description'):
        if df.empty:
            return None
        row = df[df[material_col] == selected_material]
        if row.empty:
            return None
        return row.iloc[0]

    nsoh_row = get_row_data(nsoh_pivot)
    issue_row = get_row_data(issue_pivot) if not issue_pivot.empty else None
    cons_row = get_row_data(consumption_pivot) if not consumption_pivot.empty else None
    deliv_row = get_row_data(deliveries_pivot) if not deliveries_pivot.empty else None

    amc_value = 0
    material_row = df_filtered[df_filtered['Material Description'] == selected_material]
    if not material_row.empty:
        amc_value = material_row.iloc[0].get('AMC', 0)
        if pd.isna(amc_value):
            amc_value = 0

    all_months = selected_months
    if not all_months:
        st.info("No data available for the selected time range.")
        return

    data_rows = []

    nsoh_vals = []
    for month in all_months:
        if nsoh_row is not None and month in nsoh_row.index:
            val = nsoh_row[month]
            nsoh_vals.append(f"{int(val):,}" if pd.notna(val) and val > 0 else "0")
        else:
            nsoh_vals.append("0")
    data_rows.append({
        'Data Type': '📦 NSOH',
        **{month: nsoh_vals[i] for i, month in enumerate(all_months)}
    })

    amc_display = f"{int(amc_value):,}" if amc_value > 0 else "0"
    data_rows.append({
        'Data Type': '📊 AMC',
        **{month: amc_display for month in all_months}
    })

    nmos_vals = []
    for i, month in enumerate(all_months):
        nsoh_val = float(nsoh_vals[i].replace(',', '')) if nsoh_vals[i] else 0
        if amc_value > 0 and nsoh_val > 0:
            nmos_val = nsoh_val / amc_value
            nmos_vals.append(f"{nmos_val:.2f}")
        else:
            nmos_vals.append("0.00")
    data_rows.append({
        'Data Type': '📈 NMOS',
        **{month: nmos_vals[i] for i, month in enumerate(all_months)}
    })

    cons_vals = []
    for month in all_months:
        if cons_row is not None and month in cons_row.index:
            val = cons_row[month]
            if pd.notna(val):
                cons_vals.append(f"{int(val):,}" if val > 0 else "0")
            else:
                cons_vals.append("")
        else:
            cons_vals.append("")
    data_rows.append({
        'Data Type': '📊 Consumption',
        **{month: cons_vals[i] for i, month in enumerate(all_months)}
    })

    issue_vals = []
    for month in all_months:
        if issue_row is not None and month in issue_row.index:
            val = issue_row[month]
            issue_vals.append(f"{int(val):,}" if pd.notna(val) and val > 0 else "0")
        else:
            issue_vals.append("")
    data_rows.append({
        'Data Type': '📤 Issue',
        **{month: issue_vals[i] for i, month in enumerate(all_months)}
    })

    a_amc_vals = []
    for i, month in enumerate(all_months):
        month_dt = pd.to_datetime(month, format='%b-%Y')
        prev_1_dt = month_dt - pd.DateOffset(months=1)
        prev_2_dt = month_dt - pd.DateOffset(months=2)
        prev_1_month = prev_1_dt.strftime('%b-%Y')
        prev_2_month = prev_2_dt.strftime('%b-%Y')
        month_values = []

        if issue_row is not None and month in issue_row.index:
            val = issue_row[month]
            if pd.notna(val) and val > 0:
                month_values.append(float(val))

        if issue_row is not None and prev_1_month in issue_row.index:
            val = issue_row[prev_1_month]
            if pd.notna(val) and val > 0:
                month_values.append(float(val))

        if issue_row is not None and prev_2_month in issue_row.index:
            val = issue_row[prev_2_month]
            if pd.notna(val) and val > 0:
                month_values.append(float(val))

        if month_values:
            a_amc_val = sum(month_values) / len(month_values)
            a_amc_vals.append(f"{a_amc_val:.1f}")
        else:
            a_amc_vals.append("0.0")

    data_rows.append({
        'Data Type': '📊 A_AMC (3m avg)',
        **{month: a_amc_vals[i] for i, month in enumerate(all_months)}
    })

    amos_vals = []
    for i, month in enumerate(all_months):
        nsoh_val = float(nsoh_vals[i].replace(',', '')) if nsoh_vals[i] else 0
        a_amc_val = float(a_amc_vals[i]) if a_amc_vals[i] else 0
        if a_amc_val > 0 and nsoh_val > 0:
            amos_val = nsoh_val / a_amc_val
            amos_vals.append(f"{amos_val:.2f}")
        else:
            amos_vals.append("0.00")
    data_rows.append({
        'Data Type': '📈 AMOS',
        **{month: amos_vals[i] for i, month in enumerate(all_months)}
    })

    deliv_vals = []
    for month in all_months:
        if deliv_row is not None and month in deliv_row.index:
            val = deliv_row[month]
            deliv_vals.append(f"{int(val):,}" if pd.notna(val) and val > 0 else "0")
        else:
            deliv_vals.append("")
    data_rows.append({
        'Data Type': '📥 Received',
        **{month: deliv_vals[i] for i, month in enumerate(all_months)}
    })

    # RMOS = Received / AMC per month (blank when either is missing/zero)
    rmos_vals = []
    for i, month in enumerate(all_months):
        recv_str = deliv_vals[i].replace(',', '') if deliv_vals[i] else ""
        try:
            recv_num = float(recv_str) if recv_str else 0.0
        except (ValueError, TypeError):
            recv_num = 0.0
        if recv_num > 0 and amc_value > 0:
            rmos_vals.append(f"{recv_num / amc_value:.2f}")
        else:
            rmos_vals.append("")
    data_rows.append({
        'Data Type': '📦 RMOS',
        **{month: rmos_vals[i] for i, month in enumerate(all_months)}
    })

    unified_df = pd.DataFrame(data_rows)

    st.markdown(f"""
    <div class="custom-card">
        <h4 style='font-size: 16px; font-weight: 600; margin-bottom: 10px;'>📋 Historical Data for: {selected_material}</h4>
        <p style='font-size: 12px; color: #666;'>Showing {len(all_months)} months</p>
    </div>
    """, unsafe_allow_html=True)
    st.dataframe(unified_df, width='stretch', hide_index=True)

    with st.expander("ℹ️ Data type key (acronyms & formulas)", expanded=False):
        st.markdown(
            "| Data Type | Meaning | Formula |\n"
            "|---|---|---|\n"
            "| **NSOH** | National Stock On Hand | Units in stock at month end |\n"
            "| **AMC** | Average Monthly Consumption | Monthly demand used for planning |\n"
            "| **NMOS** | National Months Of Stock | NSOH ÷ AMC |\n"
            "| **Consumption** | Quantity consumed in the month | Previous month NSOH − current NSOH + Received (minimum 0) |\n"
            "| **Issue** | Quantity issued in the month | Units |\n"
            "| **A_AMC (3m avg)** | Rolling 3-month Average Monthly Consumption | Average of Issue for the month and 2 prior months (non-zero months only) |\n"
            "| **AMOS** | Months Of Stock on the A_AMC basis | NSOH ÷ A_AMC |\n"
            "| **Received** | Quantity received (delivered) in the month | Units |\n"
            "| **RMOS** | Received Months Of Stock | Received ÷ AMC |\n"
        )

    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        unified_df.to_excel(writer, index=False, sheet_name='Historical Data')
    excel_data = output.getvalue()

    st.download_button(
        label="📥 Download Historical Data (XLSX)",
        data=excel_data,
        file_name=f"historical_data_{selected_material}_{datetime.now().strftime('%Y%m%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width='stretch'
    )

    # ============================================================
    # 1) AMC vs ISSUE (FIRST comparison graph) - GRID LINES REMOVED
    # ============================================================
    st.markdown("---")
    st.markdown("""
    <div class="custom-card">
        <h4 style='font-size: 16px; font-weight: 600; margin-bottom: 5px;'>📊 AMC vs Issue Trends</h4>
    </div>
    """, unsafe_allow_html=True)

    plot_data_amc_issue = []
    for row in data_rows:
        data_type = row['Data Type']
        if data_type not in ['📊 AMC', '📤 Issue']:
            continue
        values = []
        has_data = False
        text_values = []
        for month in all_months:
            val_str = row.get(month, "0")
            if val_str == "" or val_str is None:
                values.append(None)
                text_values.append("")
            else:
                val_str = str(val_str).replace(',', '')
                try:
                    val = float(val_str) if val_str else 0
                    values.append(val)
                    if val > 0:
                        has_data = True
                        text_values.append(f"{val:,.0f}")
                    else:
                        text_values.append("")
                except:
                    values.append(0)
                    text_values.append("")

        if has_data:
            plot_data_amc_issue.append({
                'Data Type': data_type,
                'values': values,
                'months': all_months,
                'text_values': text_values
            })

    if plot_data_amc_issue:
        fig_amc_issue = go.Figure()

        amc_data = None
        issue_data_ai = None
        for data in plot_data_amc_issue:
            if data['Data Type'] == '📊 AMC':
                amc_data = data
            elif data['Data Type'] == '📤 Issue':
                issue_data_ai = data

        if amc_data is not None and issue_data_ai is not None:
            amc_vals = [v if v is not None else 0 for v in amc_data['values']]
            issue_vals_ai = [v if v is not None else 0 for v in issue_data_ai['values']]

            x_vals_ai = []
            y_upper_ai = []
            y_lower_ai = []
            for i, month in enumerate(all_months):
                a_val = amc_vals[i] if i < len(amc_vals) else 0
                i_val = issue_vals_ai[i] if i < len(issue_vals_ai) else 0
                if a_val > 0 or i_val > 0:
                    x_vals_ai.append(month)
                    y_upper_ai.append(max(a_val, i_val))
                    y_lower_ai.append(min(a_val, i_val))

            if x_vals_ai:
                fig_amc_issue.add_trace(go.Scatter(
                    x=x_vals_ai + x_vals_ai[::-1],
                    y=y_upper_ai + y_lower_ai[::-1],
                    fill='toself',
                    fillcolor='rgba(200, 200, 200, 0.4)',
                    line=dict(color='rgba(200, 200, 200, 0)'),
                    showlegend=False,
                    hoverinfo='skip',
                    name='Gap'
                ))

        colors_amc_issue = {
            '📊 AMC': '#CC5DE8',
            '📤 Issue': '#4DABF7',
        }

        for data in plot_data_amc_issue:
            fig_amc_issue.add_trace(go.Scatter(
                x=data['months'],
                y=data['values'],
                name=data['Data Type'],
                mode='lines+markers+text',
                line=dict(color=colors_amc_issue.get(data['Data Type'], '#666'), width=3),
                marker=dict(size=10, color=colors_amc_issue.get(data['Data Type'], '#666'),
                            line=dict(width=2, color='white')),
                text=data['text_values'],
                textposition='top center' if data['Data Type'] == '📊 AMC' else 'bottom center',
                textfont=dict(size=10, color='black'),
                hovertemplate='<b>%{x}</b><br>%{fullData.name}: %{y:,.0f}<extra></extra>'
            ))

        fig_amc_issue.update_layout(
            title=f"AMC vs Issue for {selected_material}",
            xaxis_title="Month",
            yaxis_title="Value",
            height=450,
            legend=dict(orientation='h', yanchor='bottom', y=1.02,
                        xanchor='center', x=0.5),
            hovermode='x unified',
            xaxis=dict(showgrid=False, showline=True, tickangle=45,
                       categoryorder='array', categoryarray=all_months),
            yaxis=dict(showgrid=False, showline=True),  # GRID REMOVED
            plot_bgcolor='white',
            margin=dict(l=60, r=40, t=60, b=60)
        )
        st.plotly_chart(
            fig_amc_issue,
            width='stretch',
            config={'displayModeBar': 'hover'}
        )
    else:
        st.info("No AMC / Issue data available for comparison.")

    # ============================================================
    # 2) A_AMC (3m avg) vs AMC - GRID LINES REMOVED
    # ============================================================
    st.markdown("---")
    st.markdown("""
    <div class="custom-card">
        <h4 style='font-size: 16px; font-weight: 600; margin-bottom: 5px;'>📊 A_AMC (3m avg) vs AMC</h4>
    </div>
    """, unsafe_allow_html=True)

    plot_data_aamc = []
    for row in data_rows:
        data_type = row['Data Type']
        if data_type not in ['📊 A_AMC (3m avg)', '📊 AMC']:
            continue
        values = []
        has_data = False
        text_values = []
        for month in all_months:
            val_str = row.get(month, "0")
            if val_str == "" or val_str is None:
                values.append(None)
                text_values.append("")
            else:
                val_str = str(val_str).replace(',', '')
                try:
                    val = float(val_str) if val_str else 0
                    values.append(val)
                    if val > 0:
                        has_data = True
                        text_values.append(f"{val:,.0f}")
                    else:
                        text_values.append("")
                except:
                    values.append(0)
                    text_values.append("")

        if has_data:
            plot_data_aamc.append({
                'Data Type': data_type,
                'values': values,
                'months': all_months,
                'text_values': text_values
            })

    if plot_data_aamc:
        fig_aamc = go.Figure()

        aamc_data = None
        amc_data_2 = None
        for data in plot_data_aamc:
            if data['Data Type'] == '📊 A_AMC (3m avg)':
                aamc_data = data
            elif data['Data Type'] == '📊 AMC':
                amc_data_2 = data

        if aamc_data is not None and amc_data_2 is not None:
            aamc_vals = [v if v is not None else 0 for v in aamc_data['values']]
            amc_vals_2 = [v if v is not None else 0 for v in amc_data_2['values']]

            x_vals_aamc = []
            y_upper_aamc = []
            y_lower_aamc = []
            for i, month in enumerate(all_months):
                a_val = aamc_vals[i] if i < len(aamc_vals) else 0
                m_val = amc_vals_2[i] if i < len(amc_vals_2) else 0
                if a_val > 0 and m_val > 0:
                    x_vals_aamc.append(month)
                    y_upper_aamc.append(max(a_val, m_val))
                    y_lower_aamc.append(min(a_val, m_val))

            if x_vals_aamc:
                fig_aamc.add_trace(go.Scatter(
                    x=x_vals_aamc + x_vals_aamc[::-1],
                    y=y_upper_aamc + y_lower_aamc[::-1],
                    fill='toself',
                    fillcolor='rgba(200, 200, 200, 0.4)',
                    line=dict(color='rgba(200, 200, 200, 0)'),
                    showlegend=False,
                    hoverinfo='skip',
                    name='Gap'
                ))

        colors_aamc = {
            '📊 A_AMC (3m avg)': '#FF922B',
            '📊 AMC': '#CC5DE8'
        }

        for data in plot_data_aamc:
            fig_aamc.add_trace(go.Scatter(
                x=data['months'],
                y=data['values'],
                name=data['Data Type'],
                mode='lines+markers+text',
                line=dict(color=colors_aamc.get(data['Data Type'], '#666'), width=3),
                marker=dict(size=10, color=colors_aamc.get(data['Data Type'], '#666'), line=dict(width=2, color='white')),
                text=data['text_values'],
                textposition='top center' if data['Data Type'] == '📊 AMC' else 'bottom center',
                textfont=dict(size=10, color='black'),
                hovertemplate='<b>%{x}</b><br>%{fullData.name}: %{y:,.1f}<extra></extra>'
            ))

        fig_aamc.update_layout(
            title=f"A_AMC (3m avg) vs AMC for {selected_material}",
            xaxis_title="Month",
            yaxis_title="Value",
            height=400,
            legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='center', x=0.5),
            hovermode='x unified',
            xaxis=dict(showgrid=False, showline=True, tickangle=45, categoryorder='array', categoryarray=all_months),
            yaxis=dict(showgrid=False, showline=True),  # GRID REMOVED
            plot_bgcolor='white',
            margin=dict(l=60, r=40, t=60, b=60)
        )
        st.plotly_chart(
            fig_aamc,
            width='stretch',
            config={'displayModeBar': 'hover'}
        )
    else:
        st.info("No A_AMC / AMC data available for comparison.")

    # ============================================================
    # 3) NSOH vs Consumption vs Issue - GRID LINES REMOVED
    # ============================================================
    st.markdown("---")
    st.markdown("""
    <div class="custom-card">
        <h4 style='font-size: 16px; font-weight: 600; margin-bottom: 5px;'>📊 NSOH vs Consumption vs Issue Trends</h4>
    </div>
    """, unsafe_allow_html=True)

    plot_data = []
    for row in data_rows:
        data_type = row['Data Type']
        if data_type not in ['📦 NSOH', '📊 Consumption', '📤 Issue']:
            continue
        values = []
        has_data = False
        text_values = []
        for month in all_months:
            val_str = row.get(month, "0")
            if val_str == "" or val_str is None:
                values.append(None)
                text_values.append("")
            else:
                val_str = str(val_str).replace(',', '')
                try:
                    val = float(val_str) if val_str else 0
                    values.append(val)
                    if val > 0:
                        has_data = True
                        text_values.append(f"{val:,.0f}")
                    else:
                        text_values.append("")
                except:
                    values.append(0)
                    text_values.append("")

        if has_data:
            plot_data.append({
                'Data Type': data_type, 
                'values': values, 
                'months': all_months,
                'text_values': text_values
            })

    if plot_data:
        fig = go.Figure()

        nsoh_data = None
        issue_data = None
        for data in plot_data:
            if data['Data Type'] == '📦 NSOH':
                nsoh_data = data
            elif data['Data Type'] == '📤 Issue':
                issue_data = data

        if nsoh_data is not None and issue_data is not None:
            nsoh_vals = [v if v is not None else 0 for v in nsoh_data['values']]
            issue_vals = [v if v is not None else 0 for v in issue_data['values']]

            x_vals = []
            y_upper = []
            y_lower = []
            for i, month in enumerate(all_months):
                n_val = nsoh_vals[i] if i < len(nsoh_vals) else 0
                i_val = issue_vals[i] if i < len(issue_vals) else 0
                if n_val > 0 and i_val > 0:
                    x_vals.append(month)
                    y_upper.append(max(n_val, i_val))
                    y_lower.append(min(n_val, i_val))

            if x_vals:
                fig.add_trace(go.Scatter(
                    x=x_vals + x_vals[::-1],
                    y=y_upper + y_lower[::-1],
                    fill='toself',
                    fillcolor='rgba(200, 200, 200, 0.4)',
                    line=dict(color='rgba(200, 200, 200, 0)'),
                    showlegend=False,
                    hoverinfo='skip',
                    name='Gap'
                ))

        colors = {
            '📦 NSOH': '#FF0000',
            '📊 Consumption': '#51CF66',
            '📤 Issue': '#4DABF7'
        }

        for data in plot_data:
            fig.add_trace(go.Scatter(
                x=data['months'],
                y=data['values'],
                name=data['Data Type'],
                mode='lines+markers+text',
                line=dict(color=colors.get(data['Data Type'], '#666'), width=3,
                          dash='dash' if data['Data Type'] == '📦 NSOH' else 'solid'),
                marker=dict(size=10, color=colors.get(data['Data Type'], '#666')),
                text=data['text_values'],
                textposition='top center' if data['Data Type'] != '📤 Issue' else 'bottom center',
                textfont=dict(size=10, color='black'),
                hovertemplate='<b>%{x}</b><br>%{fullData.name}: %{y:,.0f}<extra></extra>'
            ))

        fig.update_layout(
            title=f"NSOH vs Consumption vs Issue for {selected_material}",
            xaxis_title="Month",
            yaxis_title="Value",
            height=450,
            legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='center', x=0.5),
            hovermode='x unified',
            xaxis=dict(showgrid=False, showline=True, tickangle=45, categoryorder='array', categoryarray=all_months),
            yaxis=dict(showgrid=False, showline=True),  # GRID REMOVED
            plot_bgcolor='white',
            margin=dict(l=60, r=40, t=60, b=60)
        )
        st.plotly_chart(
            fig,
            width='stretch',
            config={'displayModeBar': 'hover'}
        )

    # ============================================================
    # 4) AMC vs Consumption vs Issue - GRID LINES REMOVED
    # ============================================================
    st.markdown("---")
    st.markdown("""
    <div class="custom-card">
        <h4 style='font-size: 16px; font-weight: 600; margin-bottom: 5px;'>📊 AMC vs Consumption vs Issue Trends</h4>
    </div>
    """, unsafe_allow_html=True)

    plot_data_amc = []
    for row in data_rows:
        data_type = row['Data Type']
        if data_type not in ['📊 AMC', '📊 Consumption', '📤 Issue']:
            continue
        values = []
        has_data = False
        text_values = []
        for month in all_months:
            val_str = row.get(month, "0")
            if val_str == "" or val_str is None:
                values.append(None)
                text_values.append("")
            else:
                val_str = str(val_str).replace(',', '')
                try:
                    val = float(val_str) if val_str else 0
                    values.append(val)
                    if val > 0:
                        has_data = True
                        text_values.append(f"{val:,.0f}")
                    else:
                        text_values.append("")
                except:
                    values.append(0)
                    text_values.append("")

        if has_data:
            plot_data_amc.append({
                'Data Type': data_type, 
                'values': values, 
                'months': all_months,
                'text_values': text_values
            })

    if plot_data_amc:
        fig2 = go.Figure()

        amc_data = None
        issue_data2 = None
        for data in plot_data_amc:
            if data['Data Type'] == '📊 AMC':
                amc_data = data
            elif data['Data Type'] == '📤 Issue':
                issue_data2 = data

        if amc_data is not None and issue_data2 is not None:
            amc_vals = [v if v is not None else 0 for v in amc_data['values']]
            issue_vals2 = [v if v is not None else 0 for v in issue_data2['values']]

            x_vals2 = []
            y_upper2 = []
            y_lower2 = []
            for i, month in enumerate(all_months):
                a_val = amc_vals[i] if i < len(amc_vals) else 0
                i_val2 = issue_vals2[i] if i < len(issue_vals2) else 0
                if a_val > 0 and i_val2 > 0:
                    x_vals2.append(month)
                    y_upper2.append(max(a_val, i_val2))
                    y_lower2.append(min(a_val, i_val2))

            if x_vals2:
                fig2.add_trace(go.Scatter(
                    x=x_vals2 + x_vals2[::-1],
                    y=y_upper2 + y_lower2[::-1],
                    fill='toself',
                    fillcolor='rgba(200, 200, 200, 0.4)',
                    line=dict(color='rgba(200, 200, 200, 0)'),
                    showlegend=False,
                    hoverinfo='skip',
                    name='Gap'
                ))

        colors_amc = {
            '📊 AMC': '#CC5DE8',
            '📊 Consumption': '#51CF66',
            '📤 Issue': '#4DABF7'
        }

        for data in plot_data_amc:
            fig2.add_trace(go.Scatter(
                x=data['months'],
                y=data['values'],
                name=data['Data Type'],
                mode='lines+markers+text',
                line=dict(color=colors_amc.get(data['Data Type'], '#666'), width=3),
                marker=dict(size=10, color=colors_amc.get(data['Data Type'], '#666')),
                text=data['text_values'],
                textposition='top center' if data['Data Type'] != '📤 Issue' else 'bottom center',
                textfont=dict(size=10, color='black'),
                hovertemplate='<b>%{x}</b><br>%{fullData.name}: %{y:,.0f}<extra></extra>'
            ))

        fig2.update_layout(
            title=f"AMC vs Consumption vs Issue for {selected_material}",
            xaxis_title="Month",
            yaxis_title="Value",
            height=450,
            legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='center', x=0.5),
            hovermode='x unified',
            xaxis=dict(showgrid=False, showline=True, tickangle=45, categoryorder='array', categoryarray=all_months),
            yaxis=dict(showgrid=False, showline=True),  # GRID REMOVED
            plot_bgcolor='white',
            margin=dict(l=60, r=40, t=60, b=60)
        )
        st.plotly_chart(
            fig2,
            width='stretch',
            config={'displayModeBar': 'hover'}
        )
    else:
        st.info("No AMC data available for comparison.")

def render_supply_planning_exercise(df_filtered, supply_df, supply_plan, ordered_materials_tuple, sheet_name, action_df):
    st.markdown(f"""
    <div class="custom-card">
        <h3 style='font-size: 24px; font-weight: bold; margin-bottom: 10px;'>📦 {sheet_name if sheet_name != 'All' else 'All Programs'} - System Action Plan</h3>
        <p style='color: #666; margin-bottom: 0;'>Automated supply planning based on stock levels and consumption</p>
    </div>
    """, unsafe_allow_html=True)

    with st.expander("📖 Parameters & Instructions", expanded=False):
        st.markdown("""
        **Supply Planning Parameters:**
        - Lead Time = 6 months
        - Safety Stock = 2 months
        - Minimum Stock Level = 6 months (Vaccine: 4 months)
        - Maximum Stock Level = 18 months (Vaccine: 10 months)
        - Reorder Point = Minimum + 2 months (8 months; Vaccine: 6 months)

        **Order Quantity Formula:**
        - Order Quantity = (Max Stock - TMOS) × AMC
        - MOS Needed = Max Stock - TMOS
        **TMOS = NMOS + Pipeline MOS**
        """)

    if 'TMOS' not in df_filtered.columns or 'AMC' not in df_filtered.columns:
        st.warning("Required columns for supply planning not found.")
        return

    if supply_df.empty:
        st.info("✅ No materials need ordering at this time.")
        return

    if not ordered_materials_tuple:
        ordered_materials_tuple = tuple(supply_df['Material'].unique())
    order_map = {mat: idx for idx, mat in enumerate(ordered_materials_tuple)}
    supply_df['_order'] = supply_df['Material'].map(order_map)
    supply_df['_order'] = supply_df['_order'].fillna(len(ordered_materials_tuple) + 1)
    supply_df = supply_df.sort_values('_order')
    supply_df = supply_df.drop(columns=['_order'])

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-label">📋 Materials to Order</div>
            <div class="metric-value">{len(supply_df)}</div>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        critical = len([s for s in supply_plan if s['Urgency'] == '🔴 CRITICAL'])
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #dc3545 0%, #c82333 100%);">
            <div class="metric-label">🔴 Critical</div>
            <div class="metric-value">{critical}</div>
            <div style="font-size: 12px; opacity: 0.8;">Order Now</div>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        plan = len([s for s in supply_plan if s['Urgency'] == '🟡 PLAN'])
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #fcc419 0%, #e67700 100%);">
            <div class="metric-label">🟡 Plan</div>
            <div class="metric-value">{plan}</div>
            <div style="font-size: 12px; opacity: 0.8;">Future Order</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("### Order Quantity Plan")
    st.dataframe(
        supply_df[['Material', 'Current TMOS', 'NMOS', 'Pipeline', 'AMC', 'MOS Needed', 'Order Quantity', 'Urgency', 'Action', 'Order By', 'Expected Delivery']],
        width='stretch',
        hide_index=True
    )

    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        supply_df.to_excel(writer, index=False, sheet_name='Order Quantity Plan')
    excel_data = output.getvalue()

    st.download_button(
        label="📥 Download Order Quantity Plan (XLSX)",
        data=excel_data,
        file_name=f"order_quantity_plan_{sheet_name}_{datetime.now().strftime('%Y%m%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width='stretch'
    )

    if action_df is not None and not action_df.empty:
        st.markdown("---")
        st.markdown("### 📊 Problem & Responsible Body Distribution")

        problem_counts = action_df['Identified Problem'].value_counts().reset_index()
        problem_counts.columns = ['Problem', 'Count']

        total_problems = problem_counts['Count'].sum()
        problem_counts['Text'] = problem_counts.apply(
            lambda row: f"{row['Count']} ({round(row['Count']/total_problems*100, 1)}%)", axis=1
        )

        fig_problem = go.Figure(data=[go.Pie(
            labels=problem_counts['Problem'],
            values=problem_counts['Count'],
            hole=0.3,
            text=problem_counts['Text'],
            textposition='inside',
            textfont=dict(size=12, color='white'),
            marker=dict(colors=['#FF6B6B', '#FCC419', '#FF922B', '#4DABF7', '#CC5DE8']),
            hoverinfo='label+value+percent',
            showlegend=True
        )])
        fig_problem.update_layout(
            title="Identified Problems",
            height=450,
            plot_bgcolor='white',
            paper_bgcolor='white',
            legend=dict(orientation='v', yanchor='middle', y=0.5, xanchor='left', x=1.05),
            margin=dict(l=40, r=200, t=60, b=40)
        )
        st.plotly_chart(fig_problem, width='stretch', config={'displayModeBar': True})

        st.markdown("---")

        all_bodies = []
        for body_str in action_df['Responsible Body'].dropna():
            bodies = [b.strip() for b in body_str.split(',') if b.strip()]
            all_bodies.extend(bodies)

        body_counts = pd.Series(all_bodies).value_counts().reset_index()
        body_counts.columns = ['Responsible Body', 'Count']

        total_bodies = body_counts['Count'].sum()
        body_counts['Text'] = body_counts.apply(
            lambda row: f"{row['Count']} ({round(row['Count']/total_bodies*100, 1)}%)", axis=1
        )

        fig_body = go.Figure(data=[go.Pie(
            labels=body_counts['Responsible Body'],
            values=body_counts['Count'],
            hole=0.3,
            text=body_counts['Text'],
            textposition='inside',
            textfont=dict(size=12, color='white'),
            marker=dict(colors=['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2']),
            hoverinfo='label+value+percent',
            showlegend=True
        )])
        fig_body.update_layout(
            title="Responsible Bodies",
            height=450,
            plot_bgcolor='white',
            paper_bgcolor='white',
            legend=dict(orientation='v', yanchor='middle', y=0.5, xanchor='left', x=1.05),
            margin=dict(l=40, r=200, t=60, b=40)
        )
        st.plotly_chart(fig_body, width='stretch', config={'displayModeBar': True})

def render_action_plan_graph(df_filtered, material_problems, action_df, nsoh_pivot, sheet_name):
    st.markdown(f"""
    <div class="custom-card">
        <h3 style='font-size: 24px; font-weight: bold; margin-bottom: 10px;'>📊 {sheet_name if sheet_name != 'All' else 'All Programs'} - Action Plan Graph</h3>
        <p style='color: #666; margin-bottom: 0;'>Visualize stock levels and identify action items</p>
    </div>
    """, unsafe_allow_html=True)

    material_list = df_filtered['Material Description'].dropna().unique()
    selected_material = st.selectbox("🔍 Select a Material to view its NMOS trend:", material_list, key="material_selector_graph")

    if selected_material:
        if not nsoh_pivot.empty:
            mat_row = df_filtered[df_filtered['Material Description'] == selected_material]
            amc_value = 0
            if not mat_row.empty:
                amc_value = float(mat_row.iloc[0].get('AMC', 0)) if pd.notna(mat_row.iloc[0].get('AMC', 0)) else 0

            nsoh_row = None
            if 'Material Description' in nsoh_pivot.columns:
                row = nsoh_pivot[nsoh_pivot['Material Description'] == selected_material]
                if not row.empty:
                    nsoh_row = row.iloc[0]

            if nsoh_row is not None:
                months = get_month_columns(nsoh_pivot)
                if months:
                    months = [m for m in months if pd.to_datetime(m, format='%b-%Y') >= pd.to_datetime('Jan-2026', format='%b-%Y')]

                    if months:
                        nmos_values = []
                        for month in months:
                            nsoh_val = nsoh_row[month] if month in nsoh_row.index else 0
                            if pd.notna(nsoh_val) and amc_value > 0 and nsoh_val > 0:
                                nmos_val = nsoh_val / amc_value
                                nmos_values.append(nmos_val)
                            else:
                                nmos_values.append(0)

                        fig = go.Figure()

                        fig.add_trace(go.Scatter(
                            x=months + months[::-1],
                            y=nmos_values + [0]*len(nmos_values),
                            fill='toself',
                            fillcolor='rgba(102, 126, 234, 0.15)',
                            line=dict(color='rgba(102, 126, 234, 0)'),
                            showlegend=False,
                            hoverinfo='skip'
                        ))

                        fig.add_trace(go.Scatter(
                            x=months,
                            y=nmos_values,
                            name='NMOS',
                            mode='lines+markers+text',
                            line=dict(color='#4DABF7', width=3),
                            marker=dict(size=12, color='#4DABF7', line=dict(width=2, color='white')),
                            text=[f"{v:.2f}" for v in nmos_values],
                            textposition='top center',
                            textfont=dict(size=10, color='#333'),
                            hovertemplate='<b>%{x}</b><br>NMOS: %{y:.2f} months<extra></extra>'
                        ))

                        _g_min, _g_max = get_stock_limits(selected_material)
                        thresholds = [
                            (2, 'Safety Stock (2m)', '#FF6B6B', 'dash'),
                            (_g_min, f'Min Stock ({_g_min}m)', '#FF922B', 'dash'),
                            (_g_min + 2, f'Reorder Point ({_g_min + 2}m)', '#CC5DE8', 'dash'),
                            (_g_max, f'Max Stock ({_g_max}m)', '#51CF66', 'dash')
                        ]

                        for threshold, label, color, dash in thresholds:
                            fig.add_hline(
                                y=threshold,
                                line_dash=dash,
                                line_color=color,
                                line_width=2,
                                annotation_text=label,
                                annotation_position='right',
                                annotation_font=dict(size=11, color=color)
                            )

                        current_nmos = nmos_values[-1] if nmos_values else 0
                        fig.add_trace(go.Scatter(
                            x=[months[-1]],
                            y=[current_nmos],
                            mode='markers',
                            marker=dict(symbol='star', size=20, color='#FCC419', line=dict(width=2, color='white')),
                            name=f'Current NMOS: {current_nmos:.2f}m',
                            hovertemplate='<b>Current NMOS</b><br>%{y:.2f} months<extra></extra>'
                        ))

                        if selected_material in material_problems:
                            data = material_problems[selected_material]
                            tmos_val = data['TMOS']
                            mos_needed = data['MOS Needed']
                            order_qty = int(mos_needed * amc_value) if amc_value > 0 and mos_needed > 0 else 0

                            if not action_df.empty:
                                mat_actions = action_df[action_df['Material'] == selected_material]
                                if not mat_actions.empty:
                                    first_problem = mat_actions.iloc[0]['Identified Problem']
                                    first_action = mat_actions.iloc[0]['Action Point']
                                    problem_text = f"{first_problem}: {first_action}"
                                else:
                                    problem_text = "✅ No action required"
                            else:
                                problem_text = "✅ No action required"

                            fig.add_annotation(
                                x=0.98, y=0.05,
                                xref='paper', yref='paper',
                                text=problem_text,
                                showarrow=False,
                                font=dict(size=11),
                                bgcolor='rgba(255, 255, 200, 0.9)',
                                bordercolor='#333',
                                borderwidth=1,
                                borderpad=6,
                                align='right'
                            )

                            order_text = f"Order Qty: {order_qty:,} units" if order_qty > 0 else "No order needed"
                            fig.add_annotation(
                                x=0.02, y=0.95,
                                xref='paper', yref='paper',
                                text=f"AMC: {int(amc_value):,} units/month  |  {order_text}",
                                showarrow=False,
                                font=dict(size=11),
                                bgcolor='rgba(255, 255, 255, 0.9)',
                                bordercolor='#333',
                                borderwidth=1,
                                borderpad=6,
                                align='left'
                            )

                        fig.update_layout(
                            title=f"NMOS Trend for {selected_material[:50]}",
                            xaxis_title='Month-Year',
                            yaxis_title='Months of Stock (NMOS)',
                            height=500,
                            margin=dict(l=60, r=140, t=60, b=60),
                            legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='center', x=0.5),
                            hovermode='x unified',
                            xaxis=dict(showgrid=False, showline=True, tickangle=45),
                            yaxis=dict(showgrid=False, showline=True),
                            plot_bgcolor='white'
                        )
                        st.plotly_chart(fig, width='stretch', config={'displayModeBar': True})
                    else:
                        st.info("No historical data available from Jan-2026 onward.")
                else:
                    st.info("No month columns found in the data.")
            else:
                st.info(f"No NSOH historical data found for {selected_material}.")
        else:
            st.info("No NSOH pivot data available.")

        return selected_material
    return None

# ============================================================================
# RENDER SYSTEM GENERATED ACTION PLAN - WITH VIEW TOGGLE (Requirement 10)
# ============================================================================
def render_system_generated_action_plan(action_df, material_problems, sheet_name):
    st.markdown(f"""
    <div class="custom-card">
        <h3 style='font-size: 20px; font-weight: bold; margin-bottom: 10px;'>📝 {sheet_name if sheet_name != 'All' else 'All Programs'} - System Action Plan</h3>
        <p style='color: #666; margin-bottom: 0;'>Automated action items based on stock analysis</p>
    </div>
    """, unsafe_allow_html=True)

    if action_df.empty:
        st.success("✅ No action items identified")
        st.balloons()
        return

    selected_tab_action = st.session_state.action_plan_tab
    col_filter1, col_filter2, col_filter3, col_filter4, col_filter5, col_filter6 = st.columns(6)
    with col_filter1:
        if st.button("📋 All Issues", width='stretch', type="primary" if selected_tab_action == "📋 All Issues" else "secondary"):
            st.session_state.action_plan_tab = "📋 All Issues"
            st.rerun()
    with col_filter2:
        if st.button("🔴 Stock Out", width='stretch', type="primary" if selected_tab_action == "🔴 Stock Out" else "secondary"):
            st.session_state.action_plan_tab = "🔴 Stock Out"
            st.rerun()
    with col_filter3:
        if st.button("🟡 Risk of SO", width='stretch', type="primary" if selected_tab_action == "🟡 Risk of Stock Out" else "secondary"):
            st.session_state.action_plan_tab = "🟡 Risk of Stock Out"
            st.rerun()
    with col_filter4:
        if st.button("⚠️ Expiry Risk", width='stretch', type="primary" if selected_tab_action == "⚠️ Expiry Risk" else "secondary"):
            st.session_state.action_plan_tab = "⚠️ Expiry Risk"
            st.rerun()
    with col_filter5:
        if st.button("📉 Below Min", width='stretch', type="primary" if selected_tab_action == "📉 Below Min Stock" else "secondary"):
            st.session_state.action_plan_tab = "📉 Below Min Stock"
            st.rerun()
    with col_filter6:
        if st.button("📦 Pipeline Insuff", width='stretch', type="primary" if selected_tab_action == "📦 Pipeline Insufficient" else "secondary"):
            st.session_state.action_plan_tab = "📦 Pipeline Insufficient"
            st.rerun()

    st.markdown("---")

    total_problems = len(action_df)
    problem_counts = {
        '🔴 Stock Out': 0,
        '🟡 Risk of Stock Out': 0,
        '⚠️ Expiry Risk': 0,
        '📉 Below Minimum Stock Level': 0,
        '📦 Pipeline Insufficient - Cannot Reach Max Stock': 0
    }
    for data in material_problems.values():
        for p in data['problems']:
            if p['Identified Problem'] in problem_counts:
                problem_counts[p['Identified Problem']] += 1

    col1, col2, col3, col4, col5, col6 = st.columns(6)
    with col1:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-label">📋 Materials with Issues</div>
            <div class="metric-value">{len(material_problems.keys())}</div>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #dc3545 0%, #c82333 100%);">
            <div class="metric-label">🔴 Stock Out</div>
            <div class="metric-value">{problem_counts['🔴 Stock Out']}</div>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #fcc419 0%, #e67700 100%);">
            <div class="metric-label">🟡 Risk of SO</div>
            <div class="metric-value">{problem_counts['🟡 Risk of Stock Out']}</div>
        </div>
        """, unsafe_allow_html=True)
    with col4:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #ff922b 0%, #e8590c 100%);">
            <div class="metric-label">⚠️ Expiry Risk</div>
            <div class="metric-value">{problem_counts['⚠️ Expiry Risk']}</div>
        </div>
        """, unsafe_allow_html=True)
    with col5:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #4dabf7 0%, #1864ab 100%);">
            <div class="metric-label">📉 Below Min</div>
            <div class="metric-value">{problem_counts['📉 Below Minimum Stock Level']}</div>
        </div>
        """, unsafe_allow_html=True)
    with col6:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #cc5de8 0%, #862e9c 100%);">
            <div class="metric-label">📦 Pipeline Insuff</div>
            <div class="metric-value">{problem_counts['📦 Pipeline Insufficient - Cannot Reach Max Stock']}</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("---")

    if selected_tab_action == "🔴 Stock Out":
        filtered_df = action_df[action_df['Identified Problem'].str.contains('🔴 Stock Out', na=False)]
    elif selected_tab_action == "🟡 Risk of Stock Out":
        filtered_df = action_df[action_df['Identified Problem'].str.contains('🟡 Risk of Stock Out', na=False)]
    elif selected_tab_action == "⚠️ Expiry Risk":
        filtered_df = action_df[action_df['Identified Problem'].str.contains('⚠️ Expiry Risk', na=False)]
    elif selected_tab_action == "📉 Below Min Stock":
        filtered_df = action_df[action_df['Identified Problem'].str.contains('📉 Below Minimum Stock Level', na=False)]
    elif selected_tab_action == "📦 Pipeline Insufficient":
        filtered_df = action_df[action_df['Identified Problem'].str.contains('📦 Pipeline Insufficient - Cannot Reach Max Stock', na=False)]
    else:
        filtered_df = action_df

    if selected_tab_action == "📋 All Issues":
        st.info(f"📌 Showing {len(filtered_df)} problem records for {len(filtered_df['Material'].unique())} materials (total {total_problems} problems identified)")
    else:
        st.info(f"📌 Showing {len(filtered_df)} problem records with {selected_tab_action}")

    # VIEW TOGGLE - Requirement 10
    view_mode = render_view_toggle("view_system_action", "Table")

    # ------------------------------------------------------------------
    # Inject table CSS once — natural column widths + horizontal scroll
    # ------------------------------------------------------------------
    st.markdown(
        "<style>"
        # Wrapper enables horizontal scrolling when table is wider than viewport
        ".sys-action-table-wrap{"
        "overflow-x:auto;"
        "overflow-y:visible;"
        "width:100%;"
        "margin-top:10px;"
        "border-radius:8px;"
        "box-shadow:0 1px 4px rgba(0,0,0,0.08);"
        "-webkit-overflow-scrolling:touch;"
        "}"
        # Table uses auto layout so columns take the width they need
        "table.sys-action-table{"
        "font-family:'Times New Roman',Times,serif;"
        "font-size:14px;"
        "border-collapse:collapse;"
        "table-layout:auto;"
        "width:max-content;"       # allow table to grow beyond container
        "min-width:100%;"          # but at least fill the container
        "background:#ffffff;"
        "}"
        "table.sys-action-table thead th{"
        "background:#f2f4f7;"
        "padding:10px 8px;"
        "border:1px solid #ddd;"
        "text-align:left;"
        "font-weight:700;"
        "white-space:nowrap;"
        "position:sticky;"
        "top:0;"
        "z-index:1;"
        "}"
        "table.sys-action-table tbody td{"
        "padding:8px;"
        "border:1px solid #e6e6e6;"
        "vertical-align:top;"
        "word-wrap:break-word;"
        "white-space:normal;"
        "}"
        "table.sys-action-table tbody tr:nth-child(even){background:#fafbfc;}"
        "table.sys-action-table tbody tr:hover{background:#eef4ff;}"
        # Numeric / date columns: keep compact
        "table.sys-action-table td.col-num{white-space:nowrap;text-align:right;}"
        "table.sys-action-table td.col-date{white-space:nowrap;}"
        # Material: don't wrap too aggressively, give it room
        "table.sys-action-table td.col-material{white-space:normal;min-width:180px;}"
        # Problem & Action: give them generous room so text is readable
        "table.sys-action-table th.col-problem, table.sys-action-table td.col-problem{"
        "min-width:260px;"
        "max-width:420px;"
        "}"
        "table.sys-action-table th.col-action, table.sys-action-table td.col-action{"
        "min-width:340px;"
        "max-width:560px;"
        "}"
        "table.sys-action-table th.col-responsible, table.sys-action-table td.col-responsible{"
        "min-width:110px;"
        "white-space:normal;"
        "}"
        # Custom scrollbar styling
        ".sys-action-table-wrap::-webkit-scrollbar{height:10px;}"
        ".sys-action-table-wrap::-webkit-scrollbar-track{background:#f1f1f1;border-radius:8px;}"
        ".sys-action-table-wrap::-webkit-scrollbar-thumb{background:#b0b7c3;border-radius:8px;}"
        ".sys-action-table-wrap::-webkit-scrollbar-thumb:hover{background:#8a94a6;}"
        "</style>",
        unsafe_allow_html=True
    )

    if view_mode == "Table":
        # --------------------------------------------------------------
        # TABLE VIEW - every row is one single line (no newlines/indent)
        # --------------------------------------------------------------
        rows_html_parts = []
        for _, row in filtered_df.iterrows():
            material    = row.get('Material', '') or ''
            nsoh        = row.get('NSOH', '') or ''
            amc         = row.get('AMC', '') or ''
            pmos        = row.get('PMOS', '') or ''
            nmos        = row.get('NMOS', '') or ''
            tmos        = row.get('TMOS', '') or ''
            mos_needed  = row.get('MOS Needed', '') or ''
            problem     = row.get('Identified Problem', '') or ''
            action      = row.get('Action Point', '') or ''
            responsible = row.get('Responsible Body', '') or ''
            due_date    = row.get('Due Date', '') or ''
            urgency     = row.get('Level of Urgency', '') or ''

            rows_html_parts.append(
                f'<tr>'
                f'<td class="col-material"><strong>{material}</strong></td>'
                f'<td class="col-num">{nsoh}</td>'
                f'<td class="col-num">{amc}</td>'
                f'<td class="col-num">{pmos}</td>'
                f'<td class="col-num">{nmos}</td>'
                f'<td class="col-num">{tmos}</td>'
                f'<td class="col-num">{mos_needed}</td>'
                f'<td class="col-problem">{problem}</td>'
                f'<td class="col-action">{action}</td>'
                f'<td class="col-responsible">{responsible}</td>'
                f'<td class="col-date">{due_date}</td>'
                f'<td class="col-status">{_urgency_badge_html(urgency)}</td>'
                f'</tr>'
            )

        rows_html = "".join(rows_html_parts)

        table_html = (
            '<div class="sys-action-table-wrap">'
            '<table class="sys-action-table">'
            '<thead>'
            '<tr>'
            '<th class="col-material">Material</th>'
            '<th class="col-num">NSOH</th>'
            '<th class="col-num">AMC</th>'
            '<th class="col-num">PMOS</th>'
            '<th class="col-num">NMOS</th>'
            '<th class="col-num">TMOS</th>'
            '<th class="col-num">MOS Needed</th>'
            '<th class="col-problem">Identified Problem</th>'
            '<th class="col-action">Action Point</th>'
            '<th class="col-responsible">Responsible Body</th>'
            '<th class="col-date">Due Date</th>'
            '<th class="col-status">Level of Urgency</th>'
            '</tr>'
            '</thead>'
            '<tbody>'
            + rows_html +
            '</tbody>'
            '</table>'
            '</div>'
        )

        st.markdown(table_html, unsafe_allow_html=True)

    else:
        # CARD VIEW - same look as the Stock Info card
        _cards = []
        for _, row in filtered_df.iterrows():
            _urg = row.get('Level of Urgency', '') or ''
            _cards.append(_stock_style_card_html(
                title=row.get('Material', ''),
                badge_html=_sc_badge(_urg, _urgency_color(_urg)),
                metrics=[('NSOH', row.get('NSOH', '')), ('AMC', row.get('AMC', '')),
                         ('PMOS', row.get('PMOS', '')), ('NMOS', row.get('NMOS', '')),
                         ('TMOS', row.get('TMOS', '')), ('MOS Needed', row.get('MOS Needed', ''))],
                problem=row.get('Identified Problem', ''),
                action=row.get('Action Point', ''),
                chips=[('👤', 'Responsible', row.get('Responsible Body', '')),
                       ('📅', 'Due', row.get('Due Date', '')),
                       ('🚦', 'Urgency', _urg)],
            ))
        _render_stock_style_cards(_cards)

    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        filtered_df.to_excel(writer, index=False, sheet_name='Action Plan')
    excel_data = output.getvalue()

    st.download_button(
        label="📥 Download Filtered View (XLSX)",
        data=excel_data,
        file_name=f"action_plan_filtered_{sheet_name}_{datetime.now().strftime('%Y%m%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width='stretch'
    )
# ============================================================================
# RENDER EXPERT ACTION PLAN — with Completion Date support
# ============================================================================
def render_expert_action_plan_with_status(df_filtered, material_problems, action_df,
                                          sheet_name, nsoh_pivot, selected_quarter, selected_year,
                                          deliveries_pivot=None):
    current_year = datetime.now().year

    # ------------------------------------------------------------------
    def get_current_quarter_from_records(records_df):
        if records_df is None or records_df.empty:
            return None, None
        if 'Quarter' not in records_df.columns or 'Year' not in records_df.columns:
            return None, None
        quarter_order = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}
        valid = records_df.dropna(subset=['Quarter', 'Year']).copy()
        if valid.empty:
            return None, None
        valid['_qsort'] = valid['Quarter'].map(quarter_order).fillna(0)
        valid['_ysort'] = pd.to_numeric(valid['Year'], errors='coerce').fillna(0)
        idx = (valid['_ysort'] * 10 + valid['_qsort']).idxmax()
        return valid.loc[idx, 'Quarter'], int(valid.loc[idx, 'Year'])

    # ------------------------------------------------------------------
    def compute_timeliness(status, due_date_val, completion_date_val):
        from datetime import date as _date
        today = datetime.now().date()

        def _parse_date(v):
            if v is None:
                return None
            try:
                if isinstance(v, _date) and not isinstance(v, datetime):
                    return v
                if isinstance(v, datetime):
                    return v.date()
                if isinstance(v, float) and pd.isna(v):
                    return None
                s = str(v).strip()
                if not s or s.lower() in ('nan', 'none', 'nat', '', 'null'):
                    return None
                if re.match(r'^\d{4}-\d{2}-\d{2}$', s):
                    return datetime.strptime(s, '%Y-%m-%d').date()
                for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S',
                            '%B %d, %Y', '%b %d, %Y', '%B %d %Y', '%b %d %Y',
                            '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%m-%d-%Y']:
                    try:
                        return datetime.strptime(s, fmt).date()
                    except Exception:
                        continue
            except Exception:
                pass
            return None

        due_date = _parse_date(due_date_val)
        completion_date = _parse_date(completion_date_val)
        status_norm = (str(status).strip() if status else '').lower()

        if status_norm == 'completed':
            if due_date is None or completion_date is None:
                return "🟢", "On Time"
            if completion_date <= due_date:
                return "🟢", "On Time"
            return "🟠", "Late"

        if due_date is None:
            return "🔵", "Not Yet Due"
        if due_date < today:
            return "🔴", "Overdue"
        return "🔵", "Not Yet Due"

    # ------------------------------------------------------------------
    if 'expert_plan_records' not in st.session_state:
        st.session_state.expert_plan_records = load_expert_plan_records(
            sheet_name if sheet_name != "All" else None,
            selected_quarter if selected_quarter != "All" else None,
            selected_year if selected_year != "All" else None
        )
    if 'edit_record_id' not in st.session_state:
        st.session_state.edit_record_id = None
    if 'clear_form' not in st.session_state:
        st.session_state.clear_form = False
    if 'selected_material_for_expert' not in st.session_state:
        st.session_state.selected_material_for_expert = None
    if 'show_material_info' not in st.session_state:
        st.session_state.show_material_info = False
    if 'show_change_list' not in st.session_state:
        st.session_state.show_change_list = False
    if 'adding_action_point' not in st.session_state:
        st.session_state.adding_action_point = False
    if 'show_custom_responsible' not in st.session_state:
        st.session_state.show_custom_responsible = False

    # ------------------------------------------------------------------
    def generate_record_id():
        return int(datetime.now().timestamp() * 1000) + random.randint(1, 1000)

    def format_due_date_display(date_str):
        if date_str is None:
            return ''
        try:
            if pd.isna(date_str):
                return ''
        except Exception:
            pass
        if not date_str or date_str == '' or str(date_str).strip().lower() in ('nan', 'none', 'nat', 'null'):
            return ''
        try:
            if isinstance(date_str, str):
                if re.match(r'^\d{4}-\d{2}-\d{2}$', date_str):
                    dt = datetime.strptime(date_str, '%Y-%m-%d')
                    return dt.strftime('%b %d, %Y')
                for fmt in ['%B %d, %Y', '%b %d, %Y', '%B %d %Y', '%b %d %Y',
                            '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%m-%d-%Y']:
                    try:
                        dt = datetime.strptime(date_str, fmt)
                        return dt.strftime('%b %d, %Y')
                    except:
                        continue
            if hasattr(date_str, 'strftime'):
                return date_str.strftime('%b %d, %Y')
        except:
            pass
        return str(date_str)

    def parse_date_for_input(date_str):
        if date_str is None:
            return None
        try:
            if pd.isna(date_str):
                return None
        except Exception:
            pass
        if str(date_str).strip().lower() in ('', 'nan', 'none', 'nat', 'null'):
            return None
        try:
            if isinstance(date_str, str):
                if re.match(r'^\d{4}-\d{2}-\d{2}$', date_str):
                    return datetime.strptime(date_str, '%Y-%m-%d').date()
                for fmt in ['%B %d, %Y', '%b %d, %Y', '%B %d %Y', '%b %d %Y',
                            '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%m-%d-%Y']:
                    try:
                        return datetime.strptime(date_str, fmt).date()
                    except:
                        continue
            if hasattr(date_str, 'date'):
                return date_str.date()
            if hasattr(date_str, 'year') and hasattr(date_str, 'month') and hasattr(date_str, 'day'):
                return date_str
        except:
            pass
        return None

    def _safe_val(v):
        if v is None:
            return ''
        try:
            if pd.isna(v):
                return ''
        except Exception:
            pass
        s = str(v).strip()
        if s.lower() in ('nan', 'none', 'nat', 'null'):
            return ''
        return v

    def compute_po_mos(status_str, amc):
        if not status_str or status_str == '' or status_str == 'N/A':
            return "N/A"
        if not amc or amc <= 0:
            return "N/A"
        status_str = str(status_str)
        pattern = re.compile(
            r'(?P<prefix>(?:PO\s*:?\s*)+)?'
            r'(?P<po>\d+)\s*'
            r'\(\s*(?P<qty>[\d,]+(?:\.\d+)?)\s*\)'
            r'(?P<suffix>[^\d]*)',
            re.IGNORECASE
        )
        def replacer(match):
            po_num = match.group('po')
            qty_str = match.group('qty').replace(',', '')
            suffix = match.group('suffix') or ''
            try:
                qty = float(qty_str)
                mos_val = qty / amc
                return f"PO:{po_num}({mos_val:.2f}){suffix}"
            except:
                return match.group(0)
        result = pattern.sub(replacer, status_str)
        return result if result != status_str else status_str

    # ------------------------------------------------------------------
    # calculate_usable_nmos
    # Guarantees: NMOS = NMOS_raw - Lost_MOS
    # ------------------------------------------------------------------
    def calculate_usable_nmos(expiry_batches, amc_value, nmos_value=None):
        try:
            a = float(amc_value) if amc_value is not None and pd.notna(amc_value) else 0.0
        except Exception:
            a = 0.0

        try:
            raw = float(nmos_value) if nmos_value is not None and pd.notna(nmos_value) else 0.0
        except Exception:
            raw = 0.0

        if not expiry_batches or a <= 0:
            return raw, raw, 0.0

        now = datetime.now()
        total_expiry_mos = 0.0
        lost_mos = 0.0
        for b in expiry_batches:
            try:
                q = float(b.get('quantity', 0) or 0)
                e = b.get('expiry_date')
            except Exception:
                continue
            if q <= 0 or e is None:
                continue
            rem = q / a
            total_expiry_mos += rem
            mte = (
                (e.year - now.year) * 12
                + (e.month - now.month)
                + (e.day - now.day) / 30.0
            )
            mte = max(0.0, mte)
            lost_mos += max(0.0, rem - mte)

        lost_mos = min(lost_mos, raw)
        usable = max(0.0, raw - lost_mos)
        return usable, total_expiry_mos, lost_mos

    # ------------------------------------------------------------------
    # get_material_base_info
    # nmos      = USABLE (NMOS_raw - Lost_MOS)
    # nmos_raw  = RAW    (NSOH / AMC)
    # tmos      = nmos + pmos   (recomputed from freshly calculated nmos)
    # ------------------------------------------------------------------
    def get_material_base_info(material):
        mat_row = df_filtered[df_filtered['Material Description'] == material]
        if mat_row.empty:
            return None
        row = mat_row.iloc[0]
        nsoh = row.get('NSOH', 0)
        amc = row.get('AMC', 0)
        status = row.get('Status', '')
        expiry = row.get('Expiry', '')
        expiry_batches = row.get('Expiry Batches', [])
        current_month_label = datetime.now().strftime('%b-%Y')

        # RAW NMOS
        if 'NMOS_raw' in mat_row.index and pd.notna(mat_row['NMOS_raw']):
            nmos = float(mat_row['NMOS_raw'])
        else:
            try:
                nsoh_f = float(nsoh) if pd.notna(nsoh) else 0.0
                amc_f = float(amc) if pd.notna(amc) and amc else 0.0
                nmos = (nsoh_f / amc_f) if amc_f > 0 else 0.0
            except Exception:
                nmos = 0.0

        if material in material_problems:
            pmos = material_problems[material]['PMOS']
            mos_needed = material_problems[material]['MOS Needed']
        else:
            pmos = row.get('PMOS', 0)
            if pd.isna(pmos):
                pmos = 0
            mos_needed = max(0, get_stock_limits(material)[1] - (nmos + pmos))

        expiry_formatted = ""
        exp_mos_formatted = ""
        amc_val = float(amc) if pd.notna(amc) and amc else 0
        po_mos_formatted = compute_po_mos(status, amc_val) if amc_val > 0 else "N/A"

        if expiry_batches and len(expiry_batches) > 0:
            expiry_parts = []
            exp_mos_parts = []
            for batch in expiry_batches:
                qty = int(batch['quantity'])
                exp_date = batch['expiry_date'].strftime('%b-%Y') if batch.get('expiry_date') else ""
                expiry_parts.append(f"{qty:,} ({exp_date})")
                if amc and amc > 0:
                    mos = qty / amc
                    exp_mos_parts.append(f"{mos:.2f} ({exp_date})")
                else:
                    exp_mos_parts.append(f"N/A ({exp_date})")
            expiry_formatted = "; ".join(expiry_parts)
            exp_mos_formatted = "; ".join(exp_mos_parts)

        usable_nmos_val, total_expiry_mos_val, lost_mos_val = calculate_usable_nmos(
            expiry_batches, amc_val, nmos
        )

        # TMOS = USABLE NMOS + PMOS   (computed here so it always matches the card)
        tmos = round(usable_nmos_val + pmos, 2)

        def _pipeline_line(stage):
            # "<PO>-<Qty> (<MOS>)-<STAGE>"  e.g. PO123-5,000 (1.5)-GIT
            po = row.get(f'{stage}_PO', '')
            po = '' if (po is None or (isinstance(po, float) and pd.isna(po)) or str(po).strip().lower() in ('nan', 'none')) else str(po).strip()
            po = re.sub(r'^(\d+)\.0+$', r'\1', po)   # PO numbers are text, not numbers: 11761.0 -> 11761
            qty = pd.to_numeric(row.get(f'{stage}_Qty', 0), errors='coerce')
            mos = pd.to_numeric(row.get(f'{stage}_MOS', 0), errors='coerce')
            qty = 0 if pd.isna(qty) else qty
            mos = 0 if pd.isna(mos) else mos
            if not po and qty <= 0 and mos <= 0:
                return None
            return f"{po or '-'}-{int(qty):,} ({mos:.2f})-{stage}"

        _pipe_parts = [x for x in (_pipeline_line(_st) for _st in ('GIT', 'LC', 'WB', 'TMD')) if x]
        pipeline_text = "; ".join(_pipe_parts) if _pipe_parts else "None"

        return {
            'pipeline': pipeline_text,
            'nsoh': f"{int(nsoh):,}" if nsoh > 0 else "0",
            'amc': f"{int(amc):,}" if amc > 0 else "N/A",
            'pmos': round(pmos, 2),
            'nmos': round(usable_nmos_val, 2),   # USABLE
            'nmos_raw': round(nmos, 2),          # RAW
            'total_expiry_mos': round(total_expiry_mos_val, 2),
            'lost_mos': round(lost_mos_val, 2),
            'tmos': tmos,
            'mos_needed': round(mos_needed, 2),
            'status': status if status else 'N/A',
            'expiry': expiry_formatted if expiry_formatted else (expiry if expiry else 'N/A'),
            'exp_mos': exp_mos_formatted if exp_mos_formatted else 'N/A',
            'po_mos': po_mos_formatted,
            'stock_status': (row.get('Stock Status', '') if pd.notna(row.get('Stock Status', '')) else '') or categorize_stock(usable_nmos_val, material) or 'N/A',
            'risk_type': RISK_TYPE_LABELS.get(str(row.get('Risk Type', '') if pd.notna(row.get('Risk Type', '')) else '').strip(), 'None'),
            'current_month_label': current_month_label
        }

    def get_system_generated_problems(material):
        if action_df.empty:
            return []
        mat_actions = action_df[action_df['Material'] == material]
        if mat_actions.empty:
            return []
        problems = []
        for _, row in mat_actions.iterrows():
            problems.append({
                'problem': row.get('Identified Problem', ''),
                'action': row.get('Action Point', ''),
                'due_date': row.get('Due Date', ''),
                'urgency': row.get('Level of Urgency', ''),
                'responsible': row.get('Responsible Body', '')
            })
        return problems

    # ------------------------------------------------------------------
    ordered_materials = get_program_materials(sheet_name, _user_programs_key())

    if sheet_name != "All":
        _sheet_id = "14VvZ7IyOmpM4SZrY5_ArHDgLkeFN4inW"
        _gs = load_google_sheets(_sheet_id)
        _allowed = set()
        for _p in _prog_list(sheet_name):
            if _p in _gs and 'Material Description' in _gs[_p].columns:
                _allowed |= set(_gs[_p]['Material Description'].dropna().tolist())
        if _allowed:
            material_list = [m for m in df_filtered['Material Description'].dropna().unique().tolist()
                             if m in _allowed]
        else:
            material_list = []
    else:
        material_list = df_filtered['Material Description'].dropna().unique().tolist()

    if ordered_materials:
        order_map = {mat: idx for idx, mat in enumerate(ordered_materials)}
        material_list.sort(key=lambda x: order_map.get(x, len(ordered_materials) + 1))
    else:
        material_list.sort()

    if not material_list:
        st.warning(f"No materials found for program **{sheet_name}**. Please check the Google Sheet.")
        return

    selected_material = st.selectbox("🔍 Select Material", material_list, key="expert_material_select")

    if selected_material:
        st.session_state.selected_material_for_expert = selected_material

    # =========================================================================
    # GRAPH
    # =========================================================================
    if selected_material and not nsoh_pivot.empty:
        st.markdown("---")
        st.markdown("### 📊 NMOS Trend with Pipeline Recommendation")

        mat_row = df_filtered[df_filtered['Material Description'] == selected_material]
        amc_value = 0
        git_mos = 0; lc_mos = 0; wb_mos = 0; tmd_mos = 0
        git_po = ""; lc_po = ""; wb_po = ""; tmd_po = ""
        nsoh_value = 0
        tmos_value = 0

        if not mat_row.empty:
            row_data = mat_row.iloc[0]
            _t = pd.to_numeric(row_data.get('TMOS', 0), errors='coerce')
            tmos_value = float(_t) if pd.notna(_t) else 0.0
            amc_value = float(row_data.get('AMC', 0)) if pd.notna(row_data.get('AMC', 0)) else 0
            git_mos = float(row_data.get('GIT_MOS', 0)) if pd.notna(row_data.get('GIT_MOS', 0)) else 0
            lc_mos = float(row_data.get('LC_MOS', 0)) if pd.notna(row_data.get('LC_MOS', 0)) else 0
            wb_mos = float(row_data.get('WB_MOS', 0)) if pd.notna(row_data.get('WB_MOS', 0)) else 0
            tmd_mos = float(row_data.get('TMD_MOS', 0)) if pd.notna(row_data.get('TMD_MOS', 0)) else 0
            git_po = row_data.get('GIT_PO', '')
            lc_po = row_data.get('LC_PO', '')
            wb_po = row_data.get('WB_PO', '')
            tmd_po = row_data.get('TMD_PO', '')
            nsoh_value = float(row_data.get('NSOH', 0)) if pd.notna(row_data.get('NSOH', 0)) else 0

        nsoh_row = None
        if 'Material Description' in nsoh_pivot.columns:
            row = nsoh_pivot[nsoh_pivot['Material Description'] == selected_material]
            if not row.empty:
                nsoh_row = row.iloc[0]

        if nsoh_row is not None:
            all_months = get_month_columns(nsoh_pivot)
            if all_months:
                all_months = sorted(all_months, key=lambda m: pd.to_datetime(m, format='%b-%Y'))

                if all_months:
                    nmos_values = []
                    nsoh_values = []
                    months_dt = []
                    for month in all_months:
                        month_dt = pd.to_datetime(month, format='%b-%Y')
                        months_dt.append(month_dt)
                        nsoh_val = nsoh_row[month] if month in nsoh_row.index else 0
                        nsoh_values.append(nsoh_val if pd.notna(nsoh_val) else 0)
                        if pd.notna(nsoh_val) and amc_value > 0 and nsoh_val > 0:
                            nmos_val = nsoh_val / amc_value
                            nmos_values.append(nmos_val)
                        else:
                            nmos_values.append(0)

                    HISTORY_WINDOW = 12
                    if len(all_months) > HISTORY_WINDOW:
                        selected_months = all_months[-HISTORY_WINDOW:]
                        selected_months_dt = months_dt[-HISTORY_WINDOW:]
                        selected_nmos = nmos_values[-HISTORY_WINDOW:]
                        selected_nsoh = nsoh_values[-HISTORY_WINDOW:]
                    else:
                        selected_months = all_months
                        selected_months_dt = months_dt
                        selected_nmos = nmos_values
                        selected_nsoh = nsoh_values

                    # Last point of the trend = NMOS from Stock Info, dated "now" (system date).
                    # Earlier points stay as historical NSOH / AMC values.
                    _stock_nmos = np.nan
                    if not mat_row.empty:
                        _stock_nmos = pd.to_numeric(mat_row.iloc[0].get('NMOS', np.nan), errors='coerce')
                    _stock_nmos_ok = bool(pd.notna(_stock_nmos))
                    if _stock_nmos_ok:
                        _now_month = pd.Timestamp.now().to_period('M').to_timestamp()
                        selected_months = list(selected_months)
                        selected_months_dt = list(selected_months_dt)
                        selected_nmos = list(selected_nmos)
                        selected_nsoh = list(selected_nsoh)
                        if selected_months_dt[-1] < _now_month:
                            selected_months.append(_now_month.strftime('%b-%Y'))
                            selected_months_dt.append(_now_month)
                            selected_nmos.append(float(_stock_nmos))
                            selected_nsoh.append(nsoh_value)
                            selected_months = selected_months[-HISTORY_WINDOW:]
                            selected_months_dt = selected_months_dt[-HISTORY_WINDOW:]
                            selected_nmos = selected_nmos[-HISTORY_WINDOW:]
                            selected_nsoh = selected_nsoh[-HISTORY_WINDOW:]
                        else:
                            # history already reaches the current month: its value is the stock-info NMOS
                            selected_nmos[-1] = float(_stock_nmos)
                            selected_nsoh[-1] = nsoh_value

                    _cur_mat_row_hist = df_filtered[df_filtered['Material Description'] == selected_material]
                    _hist_expiry_batches = []
                    if not _cur_mat_row_hist.empty:
                        _hist_expiry_batches = _cur_mat_row_hist.iloc[0].get('Expiry Batches', []) or []

                    last_selected_month = selected_months_dt[-1]
                    last_selected_nsoh = selected_nsoh[-1]
                    last_selected_nmos_raw = selected_nmos[-1]

                    if _stock_nmos_ok:
                        _cur_nmos_usable = float(_stock_nmos)
                    else:
                        # no Stock Info NMOS available: fall back to the historical-based usable NMOS
                        _cur_nmos_usable, _cur_exp_total, _cur_lost = calculate_usable_nmos(
                            _hist_expiry_batches, amc_value, last_selected_nmos_raw
                        )
                        selected_nmos[-1] = _cur_nmos_usable
                    last_selected_nmos = _cur_nmos_usable
                    current_display_nmos = _cur_nmos_usable
                    current_month_label = last_selected_month.strftime('%b-%Y')

                    _min_s, _max_s = get_stock_limits(selected_material)
                    _reorder_pt = _min_s + 2
                    if current_display_nmos < 1:
                        nmos_color = '#FF0000'; status_text = "🔴 STOCK OUT"
                    elif 1 <= current_display_nmos < 2:
                        nmos_color = '#FF4500'; status_text = "🟠 CRITICAL"
                    elif 2 <= current_display_nmos < _min_s:
                        nmos_color = '#FFD700'; status_text = "🟡 WARNING"
                    elif _min_s <= current_display_nmos <= _max_s:
                        nmos_color = '#32CD32'; status_text = "🟢 NORMAL"
                    else:
                        nmos_color = '#87CEEB'; status_text = "🔵 OVERSTOCK"

                    pipeline_queue = []
                    if git_mos > 0: pipeline_queue.append(('GIT', git_mos, git_po))
                    if lc_mos > 0: pipeline_queue.append(('LC', lc_mos, lc_po))
                    if wb_mos > 0: pipeline_queue.append(('WB', wb_mos, wb_po))
                    if tmd_mos > 0: pipeline_queue.append(('TMD', tmd_mos, tmd_po))

                    PROJECTION_WINDOW = 12
                    future_months = []
                    future_months_dt = []
                    projected_nmos_line = []
                    trigger_events = []
                    running_nmos = last_selected_nmos
                    pipeline_idx = 0
                    current_month_x_idx = len(selected_months) - 1
                    pending_mos_next_month = 0.0

                    for i in range(1, PROJECTION_WINDOW + 1):
                        next_month_dt = last_selected_month + pd.DateOffset(months=i)
                        future_months.append(next_month_dt.strftime('%b-%Y'))
                        future_months_dt.append(next_month_dt)
                        current_x_idx = len(selected_months) + i - 1

                        nmos_before_depletion = running_nmos
                        nmos_after_depletion = running_nmos - 1.0
                        if pending_mos_next_month > 0:
                            nmos_after_depletion += pending_mos_next_month
                            pending_mos_next_month = 0.0
                        triggered_this_month = False

                        if pipeline_idx < len(pipeline_queue):
                            fire_stage = False
                            x_trigger = None
                            crossing_threshold = None
                            if nmos_before_depletion < _min_s:
                                fire_stage = True
                                x_trigger = current_x_idx - 0.5
                                crossing_threshold = nmos_before_depletion
                            elif nmos_before_depletion >= _min_s and nmos_after_depletion < _min_s:
                                fire_stage = True
                                denom = nmos_before_depletion - nmos_after_depletion
                                t_frac = (nmos_before_depletion - float(_min_s)) / denom if denom > 0 else 0.5
                                x_trigger = (current_x_idx - 1) + t_frac
                                crossing_threshold = float(_min_s)
                            if fire_stage:
                                stage, stage_mos, stage_po = pipeline_queue[pipeline_idx]
                                pipeline_idx += 1
                                y_marker = float(_min_s)
                                trigger_events.append({
                                    'x_exact': x_trigger,
                                    'y_marker': y_marker,
                                    'month_prev': future_months[-2] if i > 1 else current_month_label,
                                    'month_curr': future_months[-1],
                                    'stage': stage,
                                    'stage_mos': stage_mos,
                                    'stage_po': stage_po,
                                    'nmos_before': nmos_before_depletion,
                                    'nmos_at_trigger': crossing_threshold,
                                    'nmos_after': nmos_after_depletion + stage_mos,
                                    'is_current_month': False,
                                })
                                nmos_after_depletion += stage_mos
                                triggered_this_month = True

                        if not triggered_this_month and pipeline_idx >= len(pipeline_queue) and nmos_after_depletion < _reorder_pt:
                            already_mobilized = any(ev['stage'] == 'Mobilize' for ev in trigger_events)
                            # qty = (max - NMOS of the month just before initiation) x AMC.
                            # Everything OK (that NMOS already at/above max, or no AMC) -> no purchase request
                            if not already_mobilized and (MOBILIZE_MAX_MOS - nmos_before_depletion) > 0 and amc_value > 0:
                                if nmos_before_depletion < _reorder_pt:
                                    x_trigger = current_x_idx - 0.5
                                    crossing_threshold = nmos_before_depletion
                                else:
                                    denom = nmos_before_depletion - nmos_after_depletion
                                    t_frac = (nmos_before_depletion - float(_reorder_pt)) / denom if denom > 0 else 0.5
                                    x_trigger = (current_x_idx - 1) + t_frac
                                    crossing_threshold = float(_reorder_pt)
                                shortfall = float(MOBILIZE_MAX_MOS - nmos_before_depletion)
                                qty = int(shortfall * amc_value) if amc_value > 0 else 0
                                trigger_events.append({
                                    'x_exact': x_trigger,
                                    'y_marker': float(_reorder_pt),
                                    'month_prev': future_months[-2] if i > 1 else current_month_label,
                                    'month_curr': future_months[-1],
                                    'stage': 'Mobilize',
                                    'stage_mos': shortfall,
                                    'stage_po': '',
                                    'nmos_before': nmos_before_depletion,
                                    'nmos_at_trigger': crossing_threshold,
                                    'nmos_after': float(MOBILIZE_MAX_MOS),
                                    'qty': qty,
                                    'is_current_month': False,
                                })
                                # purchase brings NMOS back up to the max stock level (18)
                                nmos_after_depletion = float(MOBILIZE_MAX_MOS)

                        running_nmos = max(0.0, nmos_after_depletion)
                        projected_nmos_line.append(running_nmos)

                    all_months_display = list(selected_months) + future_months
                    combined_nmos_values = list(selected_nmos) + list(projected_nmos_line)
                    x_indices_full = list(range(len(all_months_display)))
                    hist_count = len(selected_months)

                    fig = go.Figure()
                    total_points = len(all_months_display)

                    fig.add_hrect(y0=0, y1=1, fillcolor="rgba(255,0,0,0.06)", line_width=0, layer="below")
                    fig.add_hrect(y0=1, y1=2, fillcolor="rgba(255,69,0,0.06)", line_width=0, layer="below")
                    fig.add_hrect(y0=2, y1=6, fillcolor="rgba(255,215,0,0.06)", line_width=0, layer="below")
                    fig.add_hrect(y0=6, y1=18, fillcolor="rgba(50,205,50,0.06)", line_width=0, layer="below")

                    # V-LINES REMOVED AS REQUESTED

                    # Shadow between NMOS line and zero
                    fig.add_trace(go.Scatter(
                        x=x_indices_full, y=combined_nmos_values,
                        mode='lines', line=dict(width=0),
                        fill='tozeroy', fillcolor='rgba(128,128,128,0.25)',
                        showlegend=False, hoverinfo='skip'
                    ))

                    text_vals = [f"{v:.2f}" for v in combined_nmos_values]
                    custom = [[m, v] for m, v in zip(all_months_display, combined_nmos_values)]

                    fig.add_trace(go.Scatter(
                        x=x_indices_full, y=combined_nmos_values, name='NMOS',
                        mode='lines+markers+text',
                        line=dict(color='#8B0000', width=1, dash='dash'),
                        marker=dict(size=10, color='#8B0000', line=dict(width=2, color='white')),
                        text=text_vals, textposition='top center',
                        textfont=dict(size=9, color='#333'),
                        customdata=custom,
                        hovertemplate='<b>%{customdata[0]}</b><br>NMOS: %{y:.2f} months<extra></extra>'
                    ))

                    # Received sticks: solid vertical line from y=0 up to y=RMOS (Received / AMC).
                    # No on-chart label — tooltip only (month + RMOS).
                    deliv_row = None
                    if (deliveries_pivot is not None and not deliveries_pivot.empty
                            and 'Material Description' in deliveries_pivot.columns):
                        _dr = deliveries_pivot[deliveries_pivot['Material Description'] == selected_material]
                        if not _dr.empty:
                            deliv_row = _dr.iloc[0]

                    if deliv_row is not None and amc_value > 0:
                        recv_color = '#17a589'
                        _legend_done = False
                        for i_m, m_lbl in enumerate(selected_months):
                            qty = deliv_row[m_lbl] if m_lbl in deliv_row.index else 0
                            try:
                                qty = float(qty) if pd.notna(qty) else 0.0
                            except Exception:
                                qty = 0.0
                            if qty <= 0:
                                continue
                            rmos = qty / amc_value  # line length = RMOS
                            if rmos <= 0:
                                continue
                            # Plain solid vertical line from 0 → RMOS; no marker, no annotation
                            fig.add_trace(go.Scatter(
                                x=[i_m, i_m], y=[0, rmos],
                                mode='lines',
                                line=dict(color=recv_color, width=4),
                                name='Received (RMOS)', legendgroup='recv',
                                showlegend=not _legend_done,
                                customdata=[[m_lbl, rmos], [m_lbl, rmos]],
                                hovertemplate=(
                                    '<b>%{customdata[0]}</b><br>'
                                    'RMOS: %{customdata[1]:.2f}m<extra></extra>'
                                )
                            ))
                            _legend_done = True

                    stage_colors = {
                        'GIT': '#6f42c1', 'LC': '#2e86c1', 'WB': '#1e8449',
                        'TMD': '#e67e22', 'Mobilize': '#dc3545',
                    }
                    from collections import defaultdict
                    triggers_by_x = defaultdict(list)
                    for ev in trigger_events:
                        triggers_by_x[round(ev['x_exact'], 4)].append(ev)

                    for x_pos, evs in triggers_by_x.items():
                        evs_sorted = sorted(evs, key=lambda e: -e['stage_mos'])
                        for idx_ev, ev in enumerate(evs_sorted):
                            stage = ev['stage']
                            color = stage_colors.get(stage, '#333')
                            y_marker = float(ev['stage_mos'])   # length = GIT/LC/WB/TMD MOS
                            month_curr = ev.get('month_curr', '')
                            if stage == 'Mobilize':
                                rec_text = (f"Mobilize & initiate new purchase — "
                                            f"({MOBILIZE_MAX_MOS:g} − {ev['nmos_before']:.1f}) × {int(amc_value):,} = {ev['qty']:,} units")
                                stage_label = "🟠 Mobilize & Initiate"
                            else:
                                po_s = str(ev['stage_po']).strip() if ev['stage_po'] is not None else ''
                                po_s = po_s if po_s and po_s.lower() not in ('nan', 'none', '') else '(no PO)'
                                rec_text = f"Expedite {stage} — PO: {po_s}"
                                stage_label = f"🟣 {stage}"
                            header_html = (
                                f"<b>{stage_label}</b><br>"
                                f"Trigger month: {month_curr}<br>"
                                f"NMOS at trigger: {ev['nmos_before']:.2f}m<br>"
                                f"After adding {stage} (+{ev['stage_mos']:.2f}m): {ev['nmos_after']:.2f}m<br>"
                            )
                            hover_html = header_html + f"<br><b>📌 Recommendation:</b><br>{rec_text}"
                            x_draw = x_pos
                            fig.add_trace(go.Scatter(
                                x=[x_draw, x_draw], y=[0, y_marker],
                                mode='lines', line=dict(color=color, width=4),
                                name=stage, showlegend=False,
                                hovertemplate=hover_html + '<extra></extra>'
                            ))
                            fig.add_trace(go.Scatter(
                                x=[x_draw], y=[y_marker], mode='markers',
                                marker=dict(size=14, color=color, symbol='circle',
                                            line=dict(width=2, color='white')),
                                showlegend=False, hoverinfo='skip'
                            ))
                            _diamond_y = float(_reorder_pt) if stage == 'Mobilize' else float(_min_s)
                            if ev.get('nmos_at_trigger') == _diamond_y:
                                fig.add_trace(go.Scatter(
                                    x=[x_draw], y=[_diamond_y], mode='markers',
                                    marker=dict(size=9, color='white', symbol='diamond',
                                                line=dict(width=2, color=color)),
                                    showlegend=False, hoverinfo='skip'))

                    thresholds_lines = [
                        (1, 'Stock Out (1m)', '#FF0000'),
                        (2, 'Safety Stock (2m)', '#FF6B6B'),
                        (_min_s, f'Min Stock ({_min_s}m)', '#FF922B'),
                        (_reorder_pt, f'Reorder Point ({_reorder_pt}m)', '#CC5DE8'),
                        (_max_s, f'Max Stock ({_max_s}m)', '#51CF66'),
                    ]
                    for threshold, label, color in thresholds_lines:
                        fig.add_hline(
                            y=threshold, line_dash='dash', line_color=color,
                            line_width=1.5, annotation_text=label,
                            annotation_position='right',
                            annotation_font=dict(size=10, color=color),
                            opacity=0.7
                        )

                    _data_peak = max(list(combined_nmos_values)
                                     + [float(ev['stage_mos']) for ev in trigger_events] + [0])
                    y_max = max(20, _data_peak + 2)

                    tick_vals = x_indices_full
                    tick_text = all_months_display
                    max_marker_x = max([ev['x_exact'] for ev in trigger_events], default=total_points - 1)
                    chart_right = max(total_points - 0.5, max_marker_x + 0.5)
                    chart_left = -0.5
                    inner_chart_width = max(1100, int((chart_right - chart_left) * 80))

                    # ---- legend row under the title: NMOS and each pipeline MOS, coloured to match the chart ----
                    def _key(c, label, val):
                        return (f'<span style="color:{c}"><b>━━ {label}</b></span>'
                                f'<b>: {val:.2f}m</b>')
                    _top_items = [_key('#8B0000', 'NMOS', current_display_nmos)]
                    for _lbl, _val, _skey in (("GIT_MOS", git_mos, 'GIT'), ("LC_MOS", lc_mos, 'LC'),
                                              ("WB_MOS", wb_mos, 'WB'), ("TMD_MOS", tmd_mos, 'TMD')):
                        if _val and _val > 0:      # zero pipeline stages are not shown
                            _top_items.append(_key(stage_colors[_skey], _lbl, _val))
                    _top_txt = "      ".join(_top_items)
                    fig.add_annotation(
                        xref='paper', yref='paper', x=0, y=1, yshift=28,
                        xanchor='left', yanchor='top', showarrow=False,
                        text=_top_txt, align='left', font=dict(size=14, color='#222'))

                    fig.update_layout(
                        title=dict(text=f"NMOS Trend — {selected_material[:60]}",
                                   font=dict(size=15, color='#1a5276'),
                                   x=0.01, xref='container', xanchor='left',
                                   y=0.975, yref='container', yanchor='top'),
                        xaxis_title='Month', yaxis_title='Months of Stock (NMOS)',
                        height=540, width=inner_chart_width,
                        margin=dict(l=70, r=140, t=90, b=100),
                        showlegend=False,   # replaced by the HTML strips above / below the chart
                        hovermode='closest', dragmode=False,
                        xaxis=dict(showgrid=False, showline=True, tickmode='array',
                                   tickvals=tick_vals, ticktext=tick_text, tickangle=45,
                                   tickfont=dict(size=11),
                                   range=[chart_left, chart_right], fixedrange=True),
                        yaxis=dict(showgrid=False, showline=True,
                                   range=[0, y_max], tickmode='array',
                                   tickvals=[0, 2, 4, 6, 8, 10, 12, 14, 16, 18],
                                   ticktext=['0', '2', '4', '6', '8', '10', '12', '14', '16', '18'],
                                   tickfont=dict(size=11), fixedrange=True),
                        plot_bgcolor='white',
                        font=dict(family='Times New Roman, Times, serif')
                    )

                    st.markdown("""
                        <style>
                        .nmos-chart-scroll{
                            width:100%;overflow-x:auto;overflow-y:hidden;
                            padding-bottom:8px;border:1px solid #e6e6e6;
                            border-radius:8px;background:white;
                            -webkit-overflow-scrolling:touch;
                        }
                        .nmos-chart-scroll::-webkit-scrollbar{height:12px;}
                        .nmos-chart-scroll::-webkit-scrollbar-track{background:#f1f1f1;border-radius:8px;}
                        .nmos-chart-scroll::-webkit-scrollbar-thumb{background:#b0b7c3;border-radius:8px;}
                        .nmos-chart-scroll::-webkit-scrollbar-thumb:hover{background:#8a94a6;}
                        </style>
                    """, unsafe_allow_html=True)

                    st.markdown('<div class="nmos-chart-scroll">', unsafe_allow_html=True)
                    st.plotly_chart(
                        fig, width='content',
                        config={
                            'displayModeBar': False, 'scrollZoom': False,
                            'staticPlot': False, 'doubleClick': False,
                            'displaylogo': False,
                            'modeBarButtonsToRemove': [
                                'zoom', 'pan', 'select', 'lasso2d',
                                'zoomIn', 'zoomOut', 'autoScale', 'resetScale'
                            ]
                        },
                        key=f"nmos_chart_{selected_material}_{hist_count}"
                    )
                    st.markdown('</div>', unsafe_allow_html=True)

                    st.markdown("---")
                else:
                    st.info("No historical data available.")
            else:
                st.info("No month columns found in the data.")
        else:
            st.info(f"No NSOH historical data found for {selected_material}.")

    # =========================================================================
    # MATERIAL INFO PANEL
    # =========================================================================
    if st.session_state.show_material_info and selected_material:
        base_info = get_material_base_info(selected_material)
        system_problems = get_system_generated_problems(selected_material)

        if base_info:
            _render_stock_info_card(_stock_info_card_html(
                title=selected_material,
                rows=[
                    [("NSOH", base_info["nsoh"], False),
                     ("AMC", base_info["amc"], False),
                     ("NMOS_raw", f'{base_info["nmos_raw"]:.2f}', False)],
                    [("Expiry", base_info["expiry"], False)],
                    [("Expiry_MOS", base_info["exp_mos"], False)],
                    [("Lost MOS", f'{base_info["lost_mos"]:.2f}', True),
                     ("NMOS", f'{base_info["nmos"]:.2f}', False),
                     ("Stock Status", base_info["stock_status"], False)],
                    [("PMOS", f'{base_info["pmos"]:.2f}', False),
                     ("TMOS", f'{base_info["tmos"]:.2f}', False),
                     ("Risk Type", base_info["risk_type"], False)],
                    [("Pipeline", base_info["pipeline"], False)],
                    [("Status", base_info["status"], False)],
                    [("PO_MOS", base_info["po_mos"], False)],
                ],
                system_items=system_problems,
            ))

        if st.button("Hide Stock Info", width='stretch'):
            st.session_state.show_material_info = False
            st.rerun()

        st.markdown("---")

    # =========================================================================
    # ACTION BUTTONS
    # =========================================================================
    if selected_material:
        material_records = [r for r in st.session_state.expert_plan_records if r['Material'] == selected_material]
        has_records = len(material_records) > 0
        col_actions = st.columns(3)

        with col_actions[0]:
            if st.button("📊 Stock Info", width='stretch'):
                st.session_state.show_material_info = not st.session_state.show_material_info
                st.rerun()

        with col_actions[1]:
            if st.button("➕ Add New Action", width='stretch'):
                st.session_state.adding_action_point = True
                st.session_state.edit_record_id = None
                st.session_state.show_change_list = False
                st.session_state.show_custom_responsible = False
                st.rerun()

        with col_actions[2]:
            if has_records:
                button_label = "🔄 Hide Actions" if st.session_state.show_change_list else "🔄 Change"
                if st.button(button_label, width='stretch'):
                    st.session_state.show_change_list = not st.session_state.show_change_list
                    st.session_state.adding_action_point = False
                    st.session_state.edit_record_id = None
                    st.rerun()
            else:
                st.button("🔄 Change", width='stretch', disabled=True)

    st.markdown("---")

    # =========================================================================
    # CHANGE LIST
    # =========================================================================
    if selected_material and st.session_state.show_change_list:
        material_records = [r for r in st.session_state.expert_plan_records if r['Material'] == selected_material]

        if material_records:
            quarter_order = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}
            def _rec_sort_key(rec):
                q = rec.get('Quarter') or ''
                y = rec.get('Year') or 0
                try:
                    y = int(y)
                except:
                    y = 0
                return (y, quarter_order.get(q, 0))
            latest_key = max(_rec_sort_key(r) for r in material_records)
            material_records = [r for r in material_records if _rec_sort_key(r) == latest_key]

        if material_records:
            all_filtered = pd.DataFrame(st.session_state.expert_plan_records)
            if sheet_name != "All":
                all_filtered = all_filtered[all_filtered['Program'].isin(_prog_list(sheet_name))]
            if selected_quarter != "All":
                all_filtered = all_filtered[all_filtered['Quarter'] == selected_quarter]
            if selected_year != "All":
                all_filtered = all_filtered[all_filtered['Year'] == int(selected_year)]

            current_q, current_y = get_current_quarter_from_records(all_filtered)

            latest_rec = material_records[0]
            latest_q = latest_rec.get('Quarter', '')
            latest_y = latest_rec.get('Year', '')
            st.markdown(
                f"### 📋 Action Points for {selected_material} "
                f"<span style='font-size:14px; color:#666;'>(Latest: {latest_q} {latest_y})</span>",
                unsafe_allow_html=True
            )
            for idx, record in enumerate(material_records):
                rec_q = record.get('Quarter')
                rec_y = record.get('Year')
                try:
                    rec_y_int = int(rec_y) if rec_y is not None else None
                except:
                    rec_y_int = None
                is_current_quarter = (rec_q == current_q and rec_y_int == current_y)

                with st.container():
                    col1, col2, col3 = st.columns([3, 1, 1])
                    with col1:
                        completion_display = format_due_date_display(record.get('Completion Date', ''))
                        completion_line = f" | <strong>Completed:</strong> {completion_display}" if completion_display else ""
                        st.markdown(f"""
                        <div style="background: #f8f9fa; padding: 12px 15px; border-radius: 8px; margin-bottom: 5px; border-left: 4px solid #2e86c1;">
                            <div><strong>Action #{idx + 1}</strong></div>
                            <div><strong>Problem:</strong> {record.get('Identified Problem', '')}</div>
                            <div><strong>Action:</strong> {record.get('Action Point', '')}</div>
                            <div style="font-size: 12px; color: #666; margin-top: 3px;">
                                <strong>Responsible:</strong> {record.get('Responsible Body', '')} | 
                                <strong>Due:</strong> {format_due_date_display(record.get('Due Date', ''))}{completion_line} | 
                                <strong>Status:</strong> {record.get('Status', 'Pending')}
                            </div>
                        </div>
                        """, unsafe_allow_html=True)
                    with col2:
                        if is_current_quarter:
                            if st.button(f"Edit", key=f"change_edit_{record['record_id']}"):
                                st.session_state.edit_record_id = record['record_id']
                                st.session_state.adding_action_point = False
                                st.session_state.show_change_list = False
                                st.session_state.show_custom_responsible = False
                                st.rerun()
                        else:
                            st.button(f"🔒 Edit", key=f"change_edit_locked_{record['record_id']}",
                                      disabled=True,
                                      help=f"Past quarter ({rec_q} {rec_y}) — read-only")
                    with col3:
                        if is_current_quarter:
                            if st.button(f"Delete", key=f"change_delete_{record['record_id']}"):
                                if st.session_state.get(f'confirm_delete_{record["record_id"]}', False):
                                    delete_expert_plan_record(record['record_id'])
                                    st.session_state.expert_plan_records = load_expert_plan_records(
                                        sheet_name if sheet_name != "All" else None,
                                        selected_quarter if selected_quarter != "All" else None,
                                        selected_year if selected_year != "All" else None
                                    )
                                    st.session_state[f'confirm_delete_{record["record_id"]}'] = False
                                    st.session_state.show_change_list = False
                                    st.rerun()
                                else:
                                    st.session_state[f'confirm_delete_{record["record_id"]}'] = True
                                    st.warning(f"⚠️ Click Delete again to confirm")
                        else:
                            st.button(f"🔒 Delete", key=f"change_delete_locked_{record['record_id']}",
                                      disabled=True,
                                      help=f"Past quarter ({rec_q} {rec_y}) — read-only")
                    st.markdown("---")
        else:
            st.info(f"No action points for {selected_material}.")
            st.session_state.show_change_list = False

    # =========================================================================
    # ADD / EDIT FORM
    # =========================================================================
    is_editing = st.session_state.edit_record_id is not None
    is_adding = st.session_state.adding_action_point

    if is_editing or is_adding:
        edit_record = None
        if is_editing:
            for r in st.session_state.expert_plan_records:
                if r['record_id'] == st.session_state.edit_record_id:
                    edit_record = r
                    break

        if is_editing and edit_record:
            locked_material = edit_record.get('Material', selected_material)
            locked_program = edit_record.get('Program', '')
        else:
            locked_material = selected_material
            if _prog_list(sheet_name) is not None and len(_prog_list(sheet_name)) == 1:
                locked_program = sheet_name
            else:
                locked_program = get_material_program(selected_material, sheet_name) if selected_material else ""

        base_info = get_material_base_info(locked_material)
        material_program = locked_program

        if is_editing and edit_record:
            problem_val = edit_record.get('Identified Problem', '')
            action_val = edit_record.get('Action Point', '')
            resp_val = edit_record.get('Responsible Body', '') or ''
            due_val = edit_record.get('Due Date', '')
            urgency_val = edit_record.get('Level of Urgency', '') or 'Medium'
            completion_val = edit_record.get('Completion Date', '')
            status_val = edit_record.get('Status', 'Pending')
            purchase_order_val = edit_record.get('Purchase Order', '')
            order_quantity_val = edit_record.get('Order Quantity', '')
            quarter_val = edit_record.get('Quarter', selected_quarter if selected_quarter != "All" else "Q1")
            year_val = edit_record.get('Year', selected_year if selected_year != "All" else current_year)
        else:
            problem_val = ""
            action_val = ""
            resp_val = ""
            due_val = ""
            urgency_val = "Medium"
            completion_val = ""
            status_val = "Select Status"
            quarter_val = "Select Quarter"
            year_val = "Select Year"
            purchase_order_val = ""
            order_quantity_val = ""

        responsible_list = [b for b in RESPONSIBLE_BODIES if b != "Other"]
        existing_resp_parts = [p.strip() for p in str(resp_val).split(',') if p.strip()] if resp_val else []
        default_responsible_selection = [p for p in existing_resp_parts if p in responsible_list]
        default_custom_responsible = ", ".join([p for p in existing_resp_parts if p not in responsible_list])

        _due_default_for_picker = parse_date_for_input(due_val) if (is_editing and due_val) else None
        _completion_default_for_picker = parse_date_for_input(completion_val) if (is_editing and completion_val) else None

        st.markdown(f"### {'✏️ Edit Action Point' if is_editing else '➕ Add New Action Point'}")

        if is_editing:
            st.markdown(
                f"""
                <div style="background: #eaf2f8; padding: 10px 14px; border-radius: 8px;
                            border-left: 4px solid #2e86c1; margin-bottom: 12px;">
                    <div style="font-size: 12px; color: #555;">🔒 Locked (original record)</div>
                    <div style="font-size: 14px; color: #1a5276; margin-top: 4px;">
                        <strong>Material:</strong> {locked_material}<br>
                        <strong>Program:</strong> {locked_program or 'N/A'}
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

        with st.form(key=f"action_point_form_{locked_material}"):

            col_q, col_y = st.columns(2)
            with col_q:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Quarter</p>', unsafe_allow_html=True)
                quarter_options = ["Select Quarter", "Q1", "Q2", "Q3", "Q4"]
                quarter_index = quarter_options.index(quarter_val) if quarter_val in quarter_options else 0
                quarter = st.selectbox("", quarter_options, index=quarter_index,
                                       key="ap_quarter_in_form", label_visibility="collapsed")
            with col_y:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Year</p>', unsafe_allow_html=True)
                year_options = ["Select Year"] + list(range(2020, 2031))
                year_index = year_options.index(year_val) if year_val in year_options else 0
                year = st.selectbox("", year_options, index=year_index,
                                    key="ap_year_in_form", label_visibility="collapsed")

            col1, col2 = st.columns(2)
            with col1:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Purchase Order</p>', unsafe_allow_html=True)
                purchase_order = st.text_input("", value=purchase_order_val, key="ap_purchase_order", label_visibility="collapsed")
            with col2:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Order Quantity</p>', unsafe_allow_html=True)
                order_quantity = st.text_input("", value=order_quantity_val, key="ap_order_quantity", label_visibility="collapsed")

            col3, col4 = st.columns(2)
            with col3:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Identified Problem</p>', unsafe_allow_html=True)
                identified_problem = st.text_area("", value=problem_val, key="ap_problem", height=80, label_visibility="collapsed")
            with col4:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Action Point</p>', unsafe_allow_html=True)
                action_point = st.text_area("", value=action_val, key="ap_action", height=80, label_visibility="collapsed")

            _lbl_a, _lbl_b, _lbl_c = st.columns([2, 2, 1])
            with _lbl_a:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Responsible Body</p>', unsafe_allow_html=True)
            with _lbl_c:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Level of Urgency</p>', unsafe_allow_html=True)
            col_r1a, col_r1b, col_r1c = st.columns([2, 2, 1])
            with col_r1a:
                selected_responsible_list = st.multiselect(
                    "Select one or more",
                    options=responsible_list,
                    default=default_responsible_selection,
                    key="ap_responsible_multiselect",
                    label_visibility="collapsed"
                )
            with col_r1b:
                custom_responsible = st.text_input(
                    "",
                    value=default_custom_responsible,
                    key="ap_custom_responsible",
                    placeholder="Add custom responsible body (comma-separated)",
                    label_visibility="collapsed"
                )
            with col_r1c:
                urgency_options = ["Low", "Medium", "High"]
                level_of_urgency = st.selectbox(
                    "Level of Urgency",
                    urgency_options,
                    index=urgency_options.index(urgency_val) if urgency_val in urgency_options else 1,
                    key="ap_level_of_urgency",
                    label_visibility="collapsed"
                )

            final_responsible_parts = []
            for b in (selected_responsible_list or []):
                if b and b not in final_responsible_parts:
                    final_responsible_parts.append(b)
            if custom_responsible and custom_responsible.strip():
                for b in custom_responsible.split(','):
                    b = b.strip()
                    if b and b not in final_responsible_parts:
                        final_responsible_parts.append(b)
            final_responsible = ", ".join(final_responsible_parts)

            st.markdown("---")
            col_due, col_st, col_cd = st.columns(3)

            with col_due:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Due Date</p>', unsafe_allow_html=True)
                _today_d = datetime.now().date()
                # No back planning: earliest selectable date is today. When editing a record that
                # already has an older due date, that saved date stays selectable so the widget
                # does not crash (a changed date is still checked on save).
                _due_min = min(_today_d, _due_default_for_picker) if _due_default_for_picker else _today_d
                due_date_obj = st.date_input(
                    "",
                    value=_due_default_for_picker,
                    min_value=_due_min,
                    key=f"ap_due_date_picker_{locked_material}_{'edit' if is_editing else 'add'}",
                    label_visibility="collapsed",
                    format="YYYY-MM-DD"
                )
                due_date = due_date_obj.strftime('%Y-%m-%d') if due_date_obj else None

            with col_st:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Status</p>', unsafe_allow_html=True)
                status_options = ["Select Status"] + STATUS_ORDER_REVERSE
                status_index = status_options.index(status_val) if status_val in status_options else 0
                status = st.selectbox("", status_options, index=status_index,
                                      key="ap_status_in_form", label_visibility="collapsed")

            with col_cd:
                st.markdown('<p style="font-weight: bold; color: black; font-size: 15px; margin-bottom: 5px;">Completion Date</p>', unsafe_allow_html=True)
                completion_date_obj = st.date_input(
                    "",
                    value=_completion_default_for_picker,
                    key=f"ap_completion_date_{locked_material}_{'edit' if is_editing else 'add'}",
                    label_visibility="collapsed",
                    format="YYYY-MM-DD",
                    disabled=(status not in ("Completed", "Partially Completed")),
                    help="Required when Status = 'Completed' or 'Partially Completed'"
                )
                if status not in ("Completed", "Partially Completed"):
                    st.markdown('<p style="font-size: 12px; color: #999; margin-top: 2px;">Required when Status = Completed or Partially Completed</p>', unsafe_allow_html=True)

            if status in ("Completed", "Partially Completed") and completion_date_obj is not None:
                completion_date = completion_date_obj.strftime('%Y-%m-%d')
            else:
                completion_date = None

            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                submit_label = "💾 Update" if is_editing else "💾 Save"
                submit_clicked = st.form_submit_button(submit_label, width='stretch', type="primary")
            with col_btn2:
                cancel_clicked = st.form_submit_button("❌ Cancel", width='stretch', type="secondary")

            if submit_clicked:
                if quarter == "Select Quarter":
                    st.warning("Please select a Quarter.")
                elif year == "Select Year":
                    st.warning("Please select a Year.")
                elif status == "Select Status":
                    st.warning("Please select a Status.")
                elif not due_date:
                    st.warning("Please select a Due Date.")
                elif (due_date_obj < datetime.now().date()
                      and due_date_obj != _due_default_for_picker):
                    st.warning("Due Date cannot be in the past. Please select today or a later date.")
                elif status in ("Completed", "Partially Completed") and not completion_date:
                    st.warning("Please select a Completion Date (required when Status = Completed or Partially Completed).")
                elif identified_problem and action_point and due_date:
                    if is_editing and edit_record:
                        updated_record = {
                            'record_id': st.session_state.edit_record_id,
                            'Material': edit_record.get('Material', ''),
                            'Program': edit_record.get('Program', ''),
                            'NSOH': edit_record.get('NSOH', ''),
                            'AMC': edit_record.get('AMC', ''),
                            'PMOS': edit_record.get('PMOS', 0),
                            'NMOS': edit_record.get('NMOS', 0),
                            'NMOS_raw': edit_record.get('NMOS_raw', 0),
                            'TMOS': edit_record.get('TMOS', 0),
                            'Purchase Order': purchase_order,
                            'Order Quantity': order_quantity,
                            'Identified Problem': identified_problem,
                            'Action Point': action_point,
                            'Responsible Body': final_responsible,
                            'Due Date': due_date,
                            'Level of Urgency': level_of_urgency,
                            'Completion Date': completion_date,
                            'Status': status,
                            'Quarter': quarter,
                            'Year': int(year),
                        }
                        if save_expert_plan_record(updated_record):
                            st.session_state.expert_plan_records = load_expert_plan_records(
                                sheet_name if sheet_name != "All" else None,
                                quarter if quarter != "All" else None,
                                year if year != "All" else None
                            )
                            st.session_state.edit_record_id = None
                            st.session_state.adding_action_point = False
                            st.session_state.show_custom_responsible = False
                            st.success("✅ Updated successfully!")
                            st.rerun()
                        else:
                            st.error("❌ Update failed — see error above.")
                    else:
                        new_record = {
                            'record_id': generate_record_id(),
                            'Material': locked_material,
                            'NSOH': base_info['nsoh'] if base_info else "",
                            'AMC': base_info['amc'] if base_info else "",
                            'PMOS': base_info['pmos'] if base_info else 0,
                            'NMOS': base_info['nmos'] if base_info else 0,
                            'NMOS_raw': base_info['nmos_raw'] if base_info else 0,
                            'TMOS': base_info['tmos'] if base_info else 0,
                            'Purchase Order': purchase_order,
                            'Order Quantity': order_quantity,
                            'Identified Problem': identified_problem,
                            'Action Point': action_point,
                            'Responsible Body': final_responsible,
                            'Due Date': due_date,
                            'Level of Urgency': level_of_urgency,
                            'Completion Date': completion_date,
                            'Status': status,
                            'Quarter': quarter,
                            'Year': int(year),
                            'Program': material_program if material_program != "Multiple Programs" else (sheet_name if _prog_list(sheet_name) is not None and len(_prog_list(sheet_name)) == 1 else "Multiple Programs")
                        }
                        if save_expert_plan_record(new_record):
                            st.session_state.expert_plan_records = load_expert_plan_records(
                                sheet_name if sheet_name != "All" else None,
                                quarter if quarter != "All" else None,
                                year if year != "All" else None
                            )
                            st.session_state.adding_action_point = False
                            st.session_state.show_custom_responsible = False
                            st.success("✅ Saved successfully!")
                            st.rerun()
                        else:
                            st.error("❌ Save failed — see error above.")
                else:
                    st.warning("Please fill all required fields (Identified Problem, Action Point, Due Date).")

            if cancel_clicked:
                st.session_state.edit_record_id = None
                st.session_state.adding_action_point = False
                st.session_state.show_change_list = False
                st.session_state.show_custom_responsible = False
                st.rerun()

    st.markdown("---")

    # =========================================================================
    # RECORDS TABLE
    # =========================================================================
    if st.session_state.expert_plan_records:
        records_df = pd.DataFrame(st.session_state.expert_plan_records)

        if sheet_name != "All":
            records_df = records_df[records_df['Program'].isin(_prog_list(sheet_name))]
        if selected_quarter != "All":
            records_df = records_df[records_df['Quarter'] == selected_quarter]
        if selected_year != "All":
            records_df = records_df[records_df['Year'] == int(selected_year)]

        if not records_df.empty:
            if 'Quarter' in records_df.columns and 'Year' in records_df.columns:
                quarter_order = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}
                records_df['Quarter_Sort'] = records_df['Year'].astype(str) + records_df['Quarter'].map(quarter_order).astype(str)
                records_df = records_df.sort_values('Quarter_Sort', ascending=False)
                records_df = records_df.drop(columns=['Quarter_Sort'])

            records_df = records_df.sort_values('Material')

            def _parse_dt_expert(v):
                if v is None:
                    return None
                try:
                    if isinstance(v, float) and pd.isna(v):
                        return None
                except Exception:
                    pass
                s = str(v).strip()
                if not s or s.lower() in ('nan', 'none', 'nat', ''):
                    return None
                try:
                    if re.match(r'^\d{4}-\d{2}-\d{2}$', s):
                        return datetime.strptime(s, '%Y-%m-%d').date()
                    for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S',
                                '%B %d, %Y', '%b %d, %Y', '%B %d %Y', '%b %d %Y',
                                '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%m-%d-%Y']:
                        try:
                            return datetime.strptime(s, fmt).date()
                        except Exception:
                            continue
                    if hasattr(v, 'date') and not isinstance(v, str):
                        return v.date()
                except Exception:
                    pass
                return None

            def _timeliness_label_expert(status_val, due_val, comp_val):
                today_d = datetime.now().date()
                st_norm = (str(status_val).strip() if status_val else '').lower()
                dd = _parse_dt_expert(due_val)
                cd = _parse_dt_expert(comp_val)
                if st_norm == 'completed':
                    if dd is None or cd is None:
                        return "On Time"
                    return "On Time" if cd <= dd else "Late"
                if dd is None:
                    return "Not Yet Due"
                return "Overdue" if dd < today_d else "Not Yet Due"

            records_df['_Timeliness_Filter'] = records_df.apply(
                lambda r: _timeliness_label_expert(
                    r.get('Status', ''),
                    r.get('Due Date', ''),
                    r.get('Completion Date', '')
                ),
                axis=1
            )

            all_programs = sorted(records_df['Program'].unique().tolist()) if 'Program' in records_df.columns else []
            default_programs = ['Malaria'] if 'Malaria' in all_programs else all_programs[:1] if all_programs else []
            all_statuses = _sort_statuses_reverse(records_df['Status'].unique().tolist()) if 'Status' in records_df.columns else []

            col_filter1, col_filter2, col_filter3, col_filter4, col_filter5 = st.columns(5)
            with col_filter1:
                selected_programs = st.multiselect("Program", options=all_programs, default=default_programs, key="filter_program_expert")
            with col_filter2:
                nmos_filter_type = st.selectbox("NMOS Filter", ["All", "< 1", "1-4", "1-6", "< 6", "6-18", "> 18", "< 12"], key="nmos_filter_type_expert")
            with col_filter3:
                selected_statuses = st.multiselect("Status", options=all_statuses, default=[], key="filter_status_expert")
            with col_filter4:
                timeliness_options = ["All", "On Time", "Late", "Overdue", "Not Yet Due"]
                timeliness_filter_expert = st.selectbox(
                    "Timeliness",
                    timeliness_options,
                    key="timeliness_filter_expert"
                )
            with col_filter5:
                st.selectbox("Select View", ["Table", "Cards"], key="expert_view_mode")

            filtered_df = records_df.copy()

            if selected_programs:
                filtered_df = filtered_df[filtered_df['Program'].isin(selected_programs)]

            if nmos_filter_type != "All" and 'NMOS' in filtered_df.columns:
                filtered_df['NMOS'] = pd.to_numeric(filtered_df['NMOS'], errors='coerce')
                if nmos_filter_type == "< 1":
                    filtered_df = filtered_df[filtered_df['NMOS'] < 1]
                elif nmos_filter_type == "1-4":
                    filtered_df = filtered_df[(filtered_df['NMOS'] >= 1) & (filtered_df['NMOS'] <= 4)]
                elif nmos_filter_type == "1-6":
                    filtered_df = filtered_df[(filtered_df['NMOS'] >= 1) & (filtered_df['NMOS'] <= 6)]
                elif nmos_filter_type == "< 6":
                    filtered_df = filtered_df[filtered_df['NMOS'] < 6]
                elif nmos_filter_type == "6-18":
                    filtered_df = filtered_df[(filtered_df['NMOS'] >= 6) & (filtered_df['NMOS'] <= 18)]
                elif nmos_filter_type == "> 18":
                    filtered_df = filtered_df[filtered_df['NMOS'] > 18]
                elif nmos_filter_type == "< 12":
                    filtered_df = filtered_df[filtered_df['NMOS'] < 12]

            if selected_statuses:
                filtered_df = filtered_df[filtered_df['Status'].isin(selected_statuses)]

            if timeliness_filter_expert != "All" and '_Timeliness_Filter' in filtered_df.columns:
                filtered_df = filtered_df[filtered_df['_Timeliness_Filter'] == timeliness_filter_expert]

            if not filtered_df.empty:
                view_mode = st.session_state.get("expert_view_mode", "Table")

                st.markdown(
                    "<style>"
                    ".expert-action-table-wrap{"
                    "overflow-x:auto;overflow-y:visible;width:100%;"
                    "margin-top:10px;border-radius:8px;"
                    "box-shadow:0 1px 4px rgba(0,0,0,0.08);"
                    "-webkit-overflow-scrolling:touch;"
                    "}"
                    "table.expert-action-table{"
                    "font-family:'Times New Roman',Times,serif;font-size:14px;"
                    "border-collapse:collapse;table-layout:auto;"
                    "width:max-content;min-width:100%;background:#ffffff;"
                    "}"
                    "table.expert-action-table thead th{"
                    "background:#f2f4f7;padding:10px 8px;border:1px solid #ddd;"
                    "text-align:left;font-weight:700;white-space:nowrap;"
                    "position:sticky;top:0;z-index:1;"
                    "}"
                    "table.expert-action-table tbody td{"
                    "padding:8px;border:1px solid #e6e6e6;"
                    "vertical-align:top;word-wrap:break-word;white-space:normal;"
                    "}"
                    "table.expert-action-table tbody tr:nth-child(even){background:#fafbfc;}"
                    "table.expert-action-table tbody tr:hover{background:#eef4ff;}"
                    "table.expert-action-table td.col-num{white-space:nowrap;text-align:right;}"
                    "table.expert-action-table td.col-date{white-space:nowrap;}"
                    "table.expert-action-table td.col-material{white-space:normal;min-width:180px;}"
                    "table.expert-action-table th.col-problem, table.expert-action-table td.col-problem{"
                    "min-width:260px;max-width:420px;"
                    "}"
                    "table.expert-action-table th.col-action, table.expert-action-table td.col-action{"
                    "min-width:340px;max-width:560px;"
                    "}"
                    "table.expert-action-table th.col-responsible, table.expert-action-table td.col-responsible{"
                    "min-width:130px;white-space:normal;"
                    "}"
                    "table.expert-action-table th.col-status, table.expert-action-table td.col-status{"
                    "min-width:100px;white-space:nowrap;"
                    "}"
                    ".expert-action-table-wrap::-webkit-scrollbar{height:10px;}"
                    ".expert-action-table-wrap::-webkit-scrollbar-track{background:#f1f1f1;border-radius:8px;}"
                    ".expert-action-table-wrap::-webkit-scrollbar-thumb{background:#b0b7c3;border-radius:8px;}"
                    ".expert-action-table-wrap::-webkit-scrollbar-thumb:hover{background:#8a94a6;}"
                    "</style>",
                    unsafe_allow_html=True
                )

                def build_expert_html_table(df_in, cols):
                    rows_html_parts = []
                    for _, r in df_in.iterrows():
                        material = _safe_val(r.get('Material', '')) or ''
                        nsoh = _safe_val(r.get('NSOH', '')) or ''
                        amc = _safe_val(r.get('AMC', '')) or ''
                        pmos = _safe_val(r.get('PMOS', '')) or ''
                        nmos = _safe_val(r.get('NMOS', '')) or ''
                        tmos = _safe_val(r.get('TMOS', '')) or ''
                        po = _safe_val(r.get('Purchase Order', '')) or ''
                        oq = _safe_val(r.get('Order Quantity', '')) or ''
                        problem = _safe_val(r.get('Identified Problem', '')) or ''
                        action = _safe_val(r.get('Action Point', '')) or ''
                        resp = _safe_val(r.get('Responsible Body', '')) or ''
                        due_raw = r.get('Due Date', '')
                        urgency = _safe_val(r.get('Level of Urgency', '')) or ''
                        completion_raw = r.get('Completion Date', '')
                        status = _safe_val(r.get('Status', '')) or ''

                        due = format_due_date_display(due_raw)
                        completion_display = format_due_date_display(completion_raw)

                        t_icon, t_label = compute_timeliness(status, due_raw, completion_raw)
                        timeliness_html = f'{t_icon} {t_label}'
                        criticality = compute_criticality(urgency, t_label, status)

                        cell_map = {
                            'Material':           f'<td class="col-material"><strong>{material}</strong></td>',
                            'NSOH':               f'<td class="col-num">{nsoh}</td>',
                            'AMC':                f'<td class="col-num">{amc}</td>',
                            'PMOS':               f'<td class="col-num">{pmos}</td>',
                            'NMOS':               f'<td class="col-num">{nmos}</td>',
                            'TMOS':               f'<td class="col-num">{tmos}</td>',
                            'Purchase Order':     f'<td class="col-num">{po}</td>',
                            'Order Quantity':     f'<td class="col-num">{oq}</td>',
                            'Identified Problem': f'<td class="col-problem">{problem}</td>',
                            'Action Point':       f'<td class="col-action">{action}</td>',
                            'Responsible Body':   f'<td class="col-responsible">{resp}</td>',
                            'Due Date':           f'<td class="col-date">{due}</td>',
                            'Level of Urgency':   f'<td class="col-status">{_urgency_badge_html(urgency)}</td>',
                            'Completion Date':    f'<td class="col-date">{completion_display}</td>',
                            'Status':             f'<td class="col-status">{status}</td>',
                            'Timeliness':         f'<td class="col-status">{timeliness_html}</td>',
                            'Criticality':        f'<td class="col-status">{_criticality_badge_html(criticality)}</td>',
                        }
                        row_cells = "".join(cell_map[c] for c in cols if c in cell_map)
                        rows_html_parts.append(f'<tr>{row_cells}</tr>')

                    def _hdr_class(c):
                        if c == "Material": return "material"
                        if c in ["NSOH", "AMC", "PMOS", "NMOS", "TMOS", "Purchase Order", "Order Quantity"]: return "num"
                        if c == "Identified Problem": return "problem"
                        if c == "Action Point": return "action"
                        if c == "Responsible Body": return "responsible"
                        if c in ["Due Date", "Completion Date"]: return "date"
                        return "status"

                    header_cells = "".join(
                        f'<th class="col-{_hdr_class(c)}">{c}</th>' for c in cols
                    )

                    return (
                        '<div class="expert-action-table-wrap">'
                        '<table class="expert-action-table">'
                        '<thead>'
                        f'<tr>{header_cells}</tr>'
                        '</thead>'
                        '<tbody>'
                        + "".join(rows_html_parts) +
                        '</tbody>'
                        '</table>'
                        '</div>'
                    )

                if 'Quarter' in filtered_df.columns and 'Year' in filtered_df.columns:
                    quarters_years = filtered_df[['Quarter', 'Year']].drop_duplicates().values.tolist()
                    quarter_order = {'Q4': 0, 'Q3': 1, 'Q2': 2, 'Q1': 3}
                    quarters_years_sorted = sorted(quarters_years, key=lambda x: (-x[1], quarter_order.get(x[0], 4)))

                    for quarter, year in quarters_years_sorted:
                        quarter_df = filtered_df[(filtered_df['Quarter'] == quarter) & (filtered_df['Year'] == year)]

                        if sheet_name != "All":
                            program_display = sheet_name.replace(MULTI_SEP, ", ")
                        else:
                            if 'Program' in filtered_df.columns and not filtered_df.empty:
                                unique_programs = filtered_df['Program'].unique().tolist()
                                program_display = unique_programs[0] if len(unique_programs) == 1 else "All Programs"
                            else:
                                program_display = "All Programs"

                        if view_mode == "Table":
                            st.markdown(f"### 📋 {quarter}, {year} Supply Planning {program_display} Action Plan")
                            cols = ['Material', 'NSOH', 'AMC', 'PMOS', 'NMOS', 'TMOS',
                                    'Purchase Order', 'Order Quantity', 'Identified Problem',
                                    'Action Point', 'Responsible Body', 'Due Date', 'Level of Urgency',
                                    'Completion Date', 'Status', 'Timeliness', 'Criticality']
                            cols = [c for c in cols if c in quarter_df.columns or c in ('Timeliness', 'Completion Date', 'Level of Urgency', 'Criticality')]
                            table_html = build_expert_html_table(quarter_df, cols)
                            st.markdown(table_html, unsafe_allow_html=True)
                            st.markdown("---")
                        else:
                            st.markdown(f"### 📋 {quarter}, {year} Supply Planning {program_display} Action Plan")
                            _cards = []
                            for _, row in quarter_df.iterrows():
                                status = row.get('Status', 'Pending') or 'Pending'
                                _urg = row.get('Level of Urgency', '') or ''
                                due_display = format_due_date_display(row.get('Due Date', ''))
                                completion_display = format_due_date_display(row.get('Completion Date', ''))
                                t_icon, t_label = compute_timeliness(
                                    status,
                                    row.get('Due Date', ''),
                                    row.get('Completion Date', '')
                                )
                                _crit = compute_criticality(_urg, t_label, status)
                                chips = [
                                    ('👤', 'Responsible', row.get('Responsible Body', '')),
                                    ('📅', 'Due', due_display),
                                    ('🚦', 'Urgency', _urg),
                                    ('⏱️', 'Timeliness', f'{t_icon} {t_label}'),
                                    ('🎯', 'Criticality', _crit),
                                ]
                                if completion_display:
                                    chips.append(('✅', 'Completed', completion_display))
                                _cards.append(_stock_style_card_html(
                                    title=row.get('Material', ''),
                                    badge_html=_sc_badge(status, _SUMMARY_STATUS_COLORS.get(status, '#6c757d')),
                                    metrics=[
                                        ('NSOH', row.get('NSOH', '')),
                                        ('AMC', row.get('AMC', '')),
                                        ('PMOS', row.get('PMOS', '')),
                                        ('NMOS', row.get('NMOS', '')),
                                        ('TMOS', row.get('TMOS', '')),
                                        ('PO', row.get('Purchase Order', '')),
                                        ('Order Qty', row.get('Order Quantity', '')),
                                    ],
                                    problem=row.get('Identified Problem', ''),
                                    action=row.get('Action Point', ''),
                                    chips=chips,
                                ))
                            _render_stock_style_cards(_cards)
                            st.markdown("---")
                else:
                    if view_mode == "Table":
                        cols = ['Material', 'NSOH', 'AMC', 'PMOS', 'NMOS', 'TMOS',
                                'Purchase Order', 'Order Quantity', 'Identified Problem',
                                'Action Point', 'Responsible Body', 'Due Date', 'Level of Urgency',
                                'Completion Date', 'Status', 'Timeliness', 'Criticality']
                        cols = [c for c in cols if c in filtered_df.columns or c in ('Timeliness', 'Completion Date', 'Level of Urgency', 'Criticality')]
                        table_html = build_expert_html_table(filtered_df, cols)
                        st.markdown(table_html, unsafe_allow_html=True)
                    else:
                        _cards2 = []
                        for _, row in filtered_df.iterrows():
                            status = row.get('Status', 'Pending') or 'Pending'
                            _urg2 = row.get('Level of Urgency', '') or ''
                            due_display = format_due_date_display(row.get('Due Date', ''))
                            completion_display = format_due_date_display(row.get('Completion Date', ''))
                            t_icon, t_label = compute_timeliness(
                                status,
                                row.get('Due Date', ''),
                                row.get('Completion Date', '')
                            )
                            _crit2 = compute_criticality(_urg2, t_label, status)
                            chips2 = [
                                ('👤', 'Responsible', row.get('Responsible Body', '')),
                                ('📅', 'Due', due_display),
                                ('🚦', 'Urgency', _urg2),
                                ('⏱️', 'Timeliness', f'{t_icon} {t_label}'),
                                ('🎯', 'Criticality', _crit2),
                            ]
                            if completion_display:
                                chips2.append(('✅', 'Completed', completion_display))
                            _cards2.append(_stock_style_card_html(
                                title=row.get('Material', ''),
                                badge_html=_sc_badge(status, _SUMMARY_STATUS_COLORS.get(status, '#6c757d')),
                                metrics=[
                                    ('NSOH', row.get('NSOH', '')),
                                    ('AMC', row.get('AMC', '')),
                                    ('PMOS', row.get('PMOS', '')),
                                    ('NMOS', row.get('NMOS', '')),
                                    ('TMOS', row.get('TMOS', '')),
                                    ('PO', row.get('Purchase Order', '')),
                                    ('Order Qty', row.get('Order Quantity', '')),
                                ],
                                problem=row.get('Identified Problem', ''),
                                action=row.get('Action Point', ''),
                                chips=chips2,
                            ))
                        _render_stock_style_cards(_cards2)
            else:
                st.info("No records match the selected filters.")

            output = BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                export_df = filtered_df.copy()
                if 'Due Date' in export_df.columns:
                    export_df['Due Date'] = export_df['Due Date'].apply(format_due_date_display)
                if 'Completion Date' in export_df.columns:
                    export_df['Completion Date'] = export_df['Completion Date'].apply(format_due_date_display)
                if 'Status' in export_df.columns:
                    export_df['Timeliness'] = export_df.apply(
                        lambda r: " ".join(compute_timeliness(
                            r.get('Status', ''),
                            r.get('Due Date', ''),
                            r.get('Completion Date', '')
                        )),
                        axis=1
                    )
                export_df = export_df.replace({pd.NA: '', np.nan: ''})
                if 'Level of Urgency' in export_df.columns and 'Due Date' in export_df.columns:
                    _cols = [c for c in export_df.columns if c != 'Level of Urgency']
                    _cols.insert(_cols.index('Due Date') + 1, 'Level of Urgency')
                    export_df = export_df[_cols]
                if '_Timeliness_Filter' in export_df.columns:
                    export_df = export_df.drop(columns=['_Timeliness_Filter'])
                filtered_df_clean = clean_dataframe_for_excel(export_df)
                filtered_df_clean.to_excel(writer, index=False, sheet_name='Action Points')
            excel_data = output.getvalue()

            st.download_button(
                label="📥 Download All Action Points (XLSX)",
                data=excel_data,
                file_name=f"all_action_points_{sheet_name}_{datetime.now().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width='stretch'
            )
        else:
            st.info(f"No action points found for {sheet_name} with the selected filters.")
    else:
        if selected_material:
            st.info("No action points saved for this material.")
        else:
            st.info("No expert action plans saved yet.")

    st.session_state.expert_plan_records = load_expert_plan_records(
        sheet_name if sheet_name != "All" else None,
        selected_quarter if selected_quarter != "All" else None,
        selected_year if selected_year != "All" else None
    )

_PPT_ACTION_PLAN_COLS = [
    ('Material', 'Material', 1.55),
    ('NMOS', 'NMOS', 0.65),
    ('Purchase Order', 'Purchase Order', 1.0),
    ('Order Quantity', 'Order Qty', 0.85),
    ('Identified Problem', 'Identified Problem', 2.2),
    ('Action Point', 'Action Point', 2.2),
    ('Status', 'Status', 0.95),
    ('Timeliness', 'Timeliness', 0.95),
    ('Current NMOS', 'Current NMOS', 0.75),
    ('Current PMOS', 'Current PMOS', 0.75),
    ('Current TMOS', 'Current TMOS', 0.75),
]


# Expert Action Plan deck: Material ... Level of Urgency
_PPT_EXPERT_PLAN_COLS = [
    ('Material', 'Material', 1.55),
    ('NMOS', 'NMOS', 0.65),
    ('Purchase Order', 'Purchase Order', 1.0),
    ('Order Quantity', 'Order Qty', 0.85),
    ('Identified Problem', 'Identified Problem', 2.2),
    ('Action Point', 'Action Point', 2.2),
    ('Responsible Body', 'Responsible Body', 1.2),
    ('Due Date', 'Due Date', 1.0),
    ('Level of Urgency', 'Level of Urgency', 0.9),
]


def _ensure_pptx():
    """True when python-pptx is importable. If missing, try a one-off `pip install python-pptx`
    into the running environment (works on most self-hosted setups; on hosted platforms the
    package must be listed in requirements.txt instead)."""
    try:
        import pptx  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        import subprocess, sys, importlib
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "python-pptx"],
                       check=True, timeout=180, capture_output=True)
        importlib.invalidate_caches()
        import pptx  # noqa: F401
        return True
    except Exception:
        return False


def _set_cell_borders(cell, color="000000", width_pt=0.5):
    """Draw a border on all four sides of a table cell (python-pptx has no API for this).
    The <a:ln*> elements must come before the fill inside <a:tcPr>."""
    from pptx.oxml.ns import qn
    from lxml import etree
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB'):
        for old_ln in tcPr.findall(qn(tag)):
            tcPr.remove(old_ln)
    for idx, tag in enumerate(('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB')):
        ln = etree.SubElement(tcPr, qn(tag), w=str(int(width_pt * 12700)), cap='flat', cmpd='sng', algn='ctr')
        solid = etree.SubElement(ln, qn('a:solidFill'))
        etree.SubElement(solid, qn('a:srgbClr'), val=color)
        etree.SubElement(ln, qn('a:prstDash'), val='solid')
        tcPr.remove(ln)
        tcPr.insert(idx, ln)


def build_action_plan_pptx(df, program_title="All Programs", col_spec=None, deck_title="Update Action Plan",
                           urgency_row_color=False, timeliness_cell_color=False):
    """Action Plan Dashboard table as a PowerPoint (.pptx) file, returned as bytes.
    Long tables are split over several slides.

    urgency_row_color   – when True, each data row's background is tinted by its
                          Level of Urgency value (High=red, Medium=amber, Low=teal).
    timeliness_cell_color – when True, each Timeliness cell is coloured
                          (On Time=green, Late=amber, Overdue=red, Not Yet Due=blue).
    """
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

    cols = [(k, lbl, w) for k, lbl, w in (col_spec or _PPT_ACTION_PLAN_COLS) if k in df.columns]
    # Keep urgency column in source data for row colouring even if not displayed
    extra_cols = []
    if urgency_row_color and 'Level of Urgency' not in [k for k, _, _ in cols]:
        extra_cols = ['Level of Urgency']
    src_keys = [k for k, _, _ in cols] + [c for c in extra_cols if c in df.columns]
    data = clean_dataframe_for_excel(df[src_keys].copy()).fillna("")

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    # Use the whole slide: thin margins, compact title, table anchored top-left.
    margin, title_top, title_h, top, bottom = 0.2, 0.1, 0.4, 0.55, 0.15
    avail_h = 7.5 - top - bottom
    total_w = 13.333 - 2 * margin
    scale = total_w / sum(w for _, _, w in cols)
    widths = [w * scale for _, _, w in cols]
    font_pt, line_h, pad_h, header_h = 14, 0.225, 0.10, 0.34

    def row_height(values):
        lines = 1
        for v, w in zip(values, widths):
            chars_per_line = max(4, int(w * 9.6))
            n = sum(max(1, -(-len(part) // chars_per_line)) for part in str(v).split("\n"))
            lines = max(lines, n)
        return lines * line_h + pad_h

    heights = [row_height(r) for r in data.astype(str).values.tolist()]
    pages, cur, cur_h = [], [], header_h
    for i, h in enumerate(heights):
        if cur and cur_h + h > avail_h:
            pages.append(cur)
            cur, cur_h = [], header_h
        cur.append(i)
        cur_h += h
    if cur:
        pages.append(cur)
    if not pages:
        pages = [[]]

    NAVY, LIGHT, DARK = RGBColor(0x1E, 0x3C, 0x72), RGBColor(0xF2, 0xF5, 0xFA), RGBColor(0x22, 0x22, 0x22)

    def style(cell, text, bold=False, color=DARK, fill=None, center=False):
        cell.text = ""
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        run = p.add_run()
        run.text = str(text)
        run.font.size, run.font.bold, run.font.name = Pt(font_pt), bold, "Times New Roman"
        run.font.color.rgb = color
        p.alignment = PP_ALIGN.LEFT          # everything left-aligned
        cell.vertical_anchor = MSO_ANCHOR.TOP  # and top-aligned
        cell.margin_left = cell.margin_right = Inches(0.05)
        cell.margin_top = cell.margin_bottom = Inches(0.03)
        if fill is not None:
            cell.fill.solid()
            cell.fill.fore_color.rgb = fill
        _set_cell_borders(cell)

    centered = {'NMOS', 'Purchase Order', 'Order Quantity', 'Status', 'Timeliness',
                'Current NMOS', 'Current PMOS', 'Current TMOS', 'Due Date', 'Level of Urgency'}

    for pi, idxs in enumerate(pages, start=1):
        slide = prs.slides.add_slide(blank)
        tb = slide.shapes.add_textbox(Inches(margin), Inches(title_top), Inches(total_w), Inches(title_h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = tf.margin_bottom = 0
        tf.paragraphs[0].alignment = PP_ALIGN.LEFT
        r = tf.paragraphs[0].add_run()
        suffix = f" ({pi}/{len(pages)})" if len(pages) > 1 else ""
        r.text = f"{deck_title} - {program_title}{suffix}"
        r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(20), True, "Times New Roman", NAVY

        n_rows = len(idxs) + 1
        tbl_h = header_h + sum(heights[i] for i in idxs)
        gt = slide.shapes.add_table(n_rows, len(cols), Inches(margin), Inches(top),
                                    Inches(total_w), Inches(tbl_h))
        table = gt.table
        for j, w in enumerate(widths):
            table.columns[j].width = Inches(w)
        table.rows[0].height = Inches(header_h)
        for j, (k, lbl, _) in enumerate(cols):
            style(table.cell(0, j), lbl, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF), fill=NAVY, center=True)
        for ri, i in enumerate(idxs, start=1):
            table.rows[ri].height = Inches(heights[i])

            stripe_fill = LIGHT if ri % 2 == 0 else RGBColor(0xFF, 0xFF, 0xFF)

            for j, (k, _, _) in enumerate(cols):
                cell_text_color = DARK
                cell_fill = stripe_fill

                # --- Level of Urgency cell: colored text only (Expert PPT) ---
                if urgency_row_color and k == 'Level of Urgency':
                    urg_val = str(data.iloc[i][k]).strip().lower()
                    _urg_colors = {
                        'high':   RGBColor(0xC0, 0x00, 0x00),   # bold red
                        'medium': RGBColor(0xB8, 0x6E, 0x00),   # amber/orange
                        'low':    RGBColor(0x0C, 0x60, 0x40),   # dark green
                    }
                    cell_text_color = _urg_colors.get(urg_val, DARK)
                    style(table.cell(ri, j), data.iloc[i][k], bold=True,
                          color=cell_text_color, fill=cell_fill, center=(k in centered))

                # --- Timeliness cell: colored text only (Update PPT) ---
                elif timeliness_cell_color and k == 'Timeliness':
                    tim_val = str(data.iloc[i][k]).strip().lower()
                    _tim_colors = {
                        'on time':     RGBColor(0x28, 0xA7, 0x45),  # green
                        'late':        RGBColor(0xB8, 0x6E, 0x00),  # amber
                        'overdue':     RGBColor(0xC0, 0x00, 0x00),  # red
                        'not yet due': RGBColor(0x2E, 0x86, 0xC1),  # blue
                    }
                    cell_text_color = _tim_colors.get(tim_val, DARK)
                    style(table.cell(ri, j), data.iloc[i][k], bold=True,
                          color=cell_text_color, fill=cell_fill, center=(k in centered))

                else:
                    style(table.cell(ri, j), data.iloc[i][k], bold=(k == 'Material'),
                          color=cell_text_color, fill=cell_fill, center=(k in centered))

    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


_FOLLOWUP_XLSX_FONT = "Times New Roman"


def build_followup_xlsx(df, program_title="All Programs", period_label=""):
    """Action Plan Dashboard table as a smart, Times New Roman Excel workbook (bytes).

    Sheet 1 - Title row + Excel Table (filters, banded rows, frozen header), real dates and numbers,
              dropdown validation on Status / Urgency, colour rules on Status / Timeliness /
              Urgency, live 'Days to Due' formula and overdue highlighting.
    Sheet 2 - Summary with live COUNTIF formulas that follow the data sheet.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.formatting.rule import FormulaRule, DataBarRule

    FN = _FOLLOWUP_XLSX_FONT

    def _clean(v):
        if v is None:
            return ""
        try:
            if isinstance(v, float) and pd.isna(v):
                return ""
        except Exception:
            pass
        s_ = str(v).strip()
        return "" if s_.lower() in ("nan", "none", "nat", "null") else s_

    def _to_date(v):
        s_ = _clean(v)
        if not s_:
            return None
        d = _parse_any_date(s_)
        if d is None:
            try:
                d = pd.to_datetime(s_).date()
            except Exception:
                d = None
        return d

    def _to_num(v):
        s_ = _clean(v)
        if not s_ or s_.upper() == "N/A":
            return "N/A" if s_.upper() == "N/A" else ""
        try:
            return float(s_.replace(",", ""))
        except Exception:
            return s_

    # (header, kind, width)  - same order as the on-screen table, plus Completion Date and Days to Due
    spec = [
        ("Material", "text", 30), ("NMOS", "num", 9), ("Purchase Order", "text", 16),
        ("Order Quantity", "num", 12), ("Identified Problem", "wrap", 40), ("Action Point", "wrap", 40),
        ("Responsible Body", "wrap", 22), ("Due Date", "date", 13), ("Completion Date", "date", 15),
        ("Level of Urgency", "center", 12), ("Status", "center", 18), ("Timeliness", "center", 13),
        ("Days to Due", "formula", 11), ("Current NMOS", "num", 12), ("Current PMOS", "num", 12),
        ("Current TMOS", "num", 12),
    ]
    headers = [h for h, _, _ in spec]
    col_of = {h: i + 1 for i, h in enumerate(headers)}
    L = {h: get_column_letter(i) for h, i in col_of.items()}

    wb = Workbook()
    ws = wb.active
    ws.title = "AP Dashboard"
    ws.sheet_view.showGridLines = False

    navy, blue = "1A5276", "2E86C1"
    thin = Side(style="thin", color="BFC9D1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    n_cols = len(headers)
    last_col = get_column_letter(n_cols)

    # ---- title block
    ws.merge_cells(f"A1:{last_col}1")
    ws["A1"] = "AP Dashboard - " + str(program_title) + (f" ({period_label})" if period_label else "")
    ws["A1"].font = Font(name=FN, size=18, bold=True, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor=navy)
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 32
    hdr_row = 2
    first = hdr_row + 1

    # ---- header
    for h, i in col_of.items():
        c = ws.cell(row=hdr_row, column=i, value=h)
        c.font = Font(name=FN, size=11, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=blue)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
    ws.row_dimensions[hdr_row].height = 30

    # ---- body
    rows = df.to_dict("records")
    for r_i, rec in enumerate(rows):
        r = first + r_i
        status = _clean(rec.get("Status")) or "Pending"
        vals = {
            "Material": _clean(rec.get("Material")),
            "NMOS": _to_num(rec.get("NMOS")),
            "Purchase Order": _clean(rec.get("Purchase Order")),
            "Order Quantity": _to_num(rec.get("Order Quantity")),
            "Identified Problem": _clean(rec.get("Identified Problem")),
            "Action Point": _clean(rec.get("Action Point")),
            "Responsible Body": _clean(rec.get("Responsible Body")),
            "Due Date": _to_date(rec.get("Due Date")),
            "Completion Date": _to_date(rec.get("Completion Date")),
            "Level of Urgency": _clean(rec.get("Level of Urgency")).title(),
            "Status": status,
            "Timeliness": _clean(rec.get("Timeliness")),
            "Current NMOS": _to_num(rec.get("Current NMOS")),
            "Current PMOS": _to_num(rec.get("Current PMOS")),
            "Current TMOS": _to_num(rec.get("Current TMOS")),
        }
        due_ref, st_ref = f"{L['Due Date']}{r}", f"{L['Status']}{r}"
        vals["Days to Due"] = (f'=IF(OR({st_ref}="Completed",{st_ref}="Partially Completed",{due_ref}=""),"",'
                               f'{due_ref}-TODAY())')
        for h, kind, _w in spec:
            c = ws.cell(row=r, column=col_of[h], value=vals[h])
            c.font = Font(name=FN, size=11, bold=(h == "Material"))
            c.border = border
            if kind == "wrap":
                c.alignment = Alignment(wrap_text=True, vertical="top")
            elif kind == "date":
                c.number_format = "dd-mmm-yyyy"
                c.alignment = Alignment(horizontal="center", vertical="top")
            elif kind == "num":
                if isinstance(vals[h], float):
                    c.number_format = "#,##0.00" if h != "Order Quantity" else "#,##0"
                c.alignment = Alignment(horizontal="center", vertical="top")
            elif kind == "formula":
                c.number_format = '0;[Red]-0;0'
                c.alignment = Alignment(horizontal="center", vertical="top")
            elif kind == "center":
                c.alignment = Alignment(horizontal="center", vertical="top")
            else:
                c.alignment = Alignment(vertical="top", wrap_text=(h == "Material"))
        # row height heuristic for wrapped text
        longest = max(len(str(vals["Identified Problem"])), len(str(vals["Action Point"])))
        ws.row_dimensions[r].height = max(20, min(150, 15 * (longest // 42 + 1)))

    last = first + max(len(rows), 1) - 1

    for h, _k, w in spec:
        ws.column_dimensions[L[h]].width = w

    # ---- Excel table (filter buttons, banding)
    tbl = Table(displayName="ActionPlanDashboard", ref=f"A{hdr_row}:{last_col}{last}")
    tbl.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True,
                                        showFirstColumn=False, showLastColumn=False)
    ws.add_table(tbl)
    ws.freeze_panes = ws.cell(row=first, column=col_of["Material"] + 1)

    # ---- dropdowns
    rng = lambda h: f"{L[h]}{first}:{L[h]}{last}"
    dv_status = DataValidation(type="list", allow_blank=True, showErrorMessage=False,
                               formula1='"Pending,Initiated,Ongoing,Partially Completed,Completed"')
    dv_urg = DataValidation(type="list", allow_blank=True, showErrorMessage=False,
                            formula1='"High,Medium,Low"')
    ws.add_data_validation(dv_status)
    ws.add_data_validation(dv_urg)
    dv_status.add(rng("Status"))
    dv_urg.add(rng("Level of Urgency"))

    # ---- colour rules (Status / Timeliness / Urgency / overdue dates)
    def rule(h, text, fill, font_color="FFFFFF"):
        top = f"{L[h]}{first}"
        ws.conditional_formatting.add(
            rng(h),
            FormulaRule(formula=[f'{top}="{text}"'],
                        fill=PatternFill("solid", bgColor=fill, fgColor=fill),
                        font=Font(name=FN, bold=True, color=font_color)))

    for t, col, fc in [("Completed", "28A745", "FFFFFF"), ("Ongoing", "2E86C1", "FFFFFF"),
                       ("Partially Completed", "17A2B8", "FFFFFF"), ("Pending", "FFC107", "333333"),
                       ("Initiated", "6F42C1", "FFFFFF")]:
        rule("Status", t, col, fc)
    for t, col, fc in [("On Time", "28A745", "FFFFFF"), ("Late", "FCC419", "333333"),
                       ("Overdue", "DC3545", "FFFFFF"), ("Not Yet Due", "2E86C1", "FFFFFF")]:
        rule("Timeliness", t, col, fc)
    for t, col, fc in [("High", "DC3545", "FFFFFF"), ("Medium", "FCC419", "333333"), ("Low", "1971C2", "FFFFFF")]:
        rule("Level of Urgency", t, col, fc)
    dd = f"{L['Days to Due']}{first}"
    ws.conditional_formatting.add(
        rng("Days to Due"),
        FormulaRule(formula=[f'AND(ISNUMBER({dd}),{dd}<0)'],
                    font=Font(name=FN, bold=True, color="DC3545")))
    ws.conditional_formatting.add(
        rng("Due Date"),
        FormulaRule(formula=[f'AND(ISNUMBER(${L["Days to Due"]}{first}),${L["Days to Due"]}{first}<0)'],
                    font=Font(name=FN, bold=True, color="DC3545")))

    # ---- print setup
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{hdr_row}:{hdr_row}"
    ws.oddFooter.center.text = "Page &P of &N"

    # ================= Summary sheet (live formulas)
    sm = wb.create_sheet("Summary")
    sm.sheet_view.showGridLines = False
    sm.column_dimensions["A"].width = 26
    sm.column_dimensions["B"].width = 12
    sm.column_dimensions["C"].width = 14
    sm.merge_cells("A1:C1")
    sm["A1"] = f"Summary - {program_title}"
    sm["A1"].font = Font(name=FN, size=16, bold=True, color="FFFFFF")
    sm["A1"].fill = PatternFill("solid", fgColor=navy)
    sm["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    sm.row_dimensions[1].height = 28

    sheet_ref = "'AP Dashboard'!"
    total_cell = None
    row = 3

    def block(title, header_key, items):
        nonlocal row
        sm.cell(row=row, column=1, value=title).font = Font(name=FN, size=12, bold=True, color="FFFFFF")
        for ci in (1, 2, 3):
            sm.cell(row=row, column=ci).fill = PatternFill("solid", fgColor=blue)
        sm.cell(row=row, column=2, value="Count").font = Font(name=FN, bold=True, color="FFFFFF")
        sm.cell(row=row, column=3, value="% of total").font = Font(name=FN, bold=True, color="FFFFFF")
        sm.cell(row=row, column=2).alignment = Alignment(horizontal="center")
        sm.cell(row=row, column=3).alignment = Alignment(horizontal="center")
        row += 1
        start = row
        data_rng = f"{sheet_ref}${L[header_key]}${first}:${L[header_key]}${last}"
        for it in items:
            a = sm.cell(row=row, column=1, value=it)
            b = sm.cell(row=row, column=2, value=f'=COUNTIF({data_rng},A{row})')
            c = sm.cell(row=row, column=3, value=f'=IF(SUM($B${start}:$B${start + len(items) - 1})=0,0,B{row}/SUM($B${start}:$B${start + len(items) - 1}))')
            c.number_format = "0%"
            for cell in (a, b, c):
                cell.font = Font(name=FN, size=11)
                cell.border = border
            b.alignment = Alignment(horizontal="center")
            c.alignment = Alignment(horizontal="center")
            row += 1
        sm.conditional_formatting.add(f"B{start}:B{row - 1}", DataBarRule(
            start_type="num", start_value=0, end_type="max", color="2E86C1", showValue=True))
        row += 1

    block("Status", "Status", ["Completed", "Partially Completed", "Ongoing", "Pending", "Initiated"])
    block("Timeliness", "Timeliness", ["On Time", "Late", "Overdue", "Not Yet Due"])
    block("Level of Urgency", "Level of Urgency", ["High", "Medium", "Low"])

    sm.cell(row=row, column=1, value="Total action points").font = Font(name=FN, bold=True, size=11)
    t = sm.cell(row=row, column=2, value=f"=COUNTA({sheet_ref}${L['Material']}${first}:${L['Material']}${last})")
    t.font = Font(name=FN, bold=True, size=11)
    t.alignment = Alignment(horizontal="center")
    row += 1
    sm.cell(row=row, column=1, value="Completion rate").font = Font(name=FN, bold=True, size=11)
    cr = sm.cell(row=row, column=2, value=f"=IF(B{row - 1}=0,0,COUNTIF({sheet_ref}${L['Status']}${first}:${L['Status']}${last},\"Completed\")/B{row - 1})")
    cr.number_format = "0%"
    cr.font = Font(name=FN, bold=True, size=11, color="28A745")
    cr.alignment = Alignment(horizontal="center")
    row += 1
    sm.cell(row=row, column=1, value="On-time rate").font = Font(name=FN, bold=True, size=11)
    otr = sm.cell(row=row, column=2, value=f"=IF(B{row - 2}=0,0,COUNTIF({sheet_ref}${L['Timeliness']}${first}:${L['Timeliness']}${last},\"On Time\")/B{row - 2})")
    otr.number_format = "0%"
    otr.font = Font(name=FN, bold=True, size=11, color="28A745")
    otr.alignment = Alignment(horizontal="center")

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def render_progress_status_summary(sheet_name, selected_quarter, selected_year):
    """Progress Status / Timeliness / Urgency / Criticality summary cards (latest quarter).
    Rendered inside the Action Plan Dashboard tab, just above the table."""
    records = load_expert_plan_records(
        sheet_name if sheet_name != "All" else None,
        selected_quarter if selected_quarter != "All" else None,
        selected_year if selected_year != "All" else None
    )

    if records:
        df_records = pd.DataFrame(records)
        if 'Status' in df_records.columns and 'Quarter' in df_records.columns and 'Year' in df_records.columns:
            quarter_order = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}
            df_records['Quarter_Sort'] = df_records['Year'].astype(str) + df_records['Quarter'].map(quarter_order).astype(str)
            latest_quarter_val = df_records.loc[df_records['Quarter_Sort'].idxmax()]['Quarter']
            latest_year_val = df_records.loc[df_records['Quarter_Sort'].idxmax()]['Year']

            df_records = df_records[(df_records['Quarter'] == latest_quarter_val) & (df_records['Year'] == latest_year_val)]

            df_records = df_records.copy()
            df_records['_Timeliness'] = df_records.apply(
                lambda r: _timeliness_label(r.get('Status'), r.get('Due Date'), r.get('Completion Date')), axis=1)

            total = len(df_records)
            completed = len(df_records[df_records['Status'] == 'Completed'])
            ongoing = len(df_records[df_records['Status'] == 'Ongoing'])
            partial = len(df_records[df_records['Status'] == 'Partially Completed'])
            pending = len(df_records[df_records['Status'] == 'Pending'])
            initiated = len(df_records[df_records['Status'] == 'Initiated'])
            completion_rate = (completed / total * 100) if total else 0

            _on_time = int((df_records['_Timeliness'] == 'On Time').sum())
            _late = int((df_records['_Timeliness'] == 'Late').sum())
            _overdue = int((df_records['_Timeliness'] == 'Overdue').sum())
            _not_yet_due = int((df_records['_Timeliness'] == 'Not Yet Due').sum())

            on_time_rate = (_on_time / total * 100) if total else 0

            program_display = sheet_name if sheet_name != "All" else "All Programs"

            st.markdown(f"""
            <div class="progress-summary-container">
                <h3 class="progress-summary-title">📊 {program_display} - {latest_quarter_val} {latest_year_val} Progress Status and Timeliness Summary</h3>
            </div>
            """, unsafe_allow_html=True)

            def status_card_html(label, count, status, card_class, icon, is_active=False):
                active_class = "active" if is_active else ""
                return f"""
                <div class="progress-status-card {card_class} {active_class}" data-status="{status}">
                    <div class="status-icon">{icon}</div>
                    <div class="status-number">{count}</div>
                    <div class="status-label">{label}</div>
                </div>
                """

            _sel = st.session_state.get('summary_card_sel')

            # Status Summary — total + completion rate as plain text (no Total card)
            st.markdown(f"""
            <div class="progress-summary-container" style="margin-top: 5px;">
                <h4 class="progress-summary-title title-inverted" style="font-size: 14px;">📋 Status Summary
                    <span style="font-size: 13px; font-weight: 500; color: #555;">
                        — Total Action Points: <b style="color: #1a5276;">{total}</b>
                        &nbsp;|&nbsp; ✅ Completion Rate: <b style="color: #28a745;">{completion_rate:.0f}%</b> ({completed}/{total})
                    </span>
                </h4>
            </div>
            """, unsafe_allow_html=True)

            col1, col2, col3, col4, col5 = st.columns(5)
            _status_cards = [
                (col1, "Completed", completed, "card-completed", "✅"),
                (col2, "Partially Completed", partial, "card-partial", "🔶"),
                (col3, "Ongoing", ongoing, "card-ongoing", "🔄"),
                (col4, "Pending", pending, "card-pending", "⏳"),
                (col5, "Initiated", initiated, "card-initiated", "🚀"),
            ]
            for _col, _label, _count, _cls, _icon in _status_cards:
                with _col:
                    _clickable_card(
                        f"status_{_label.replace(' ', '_').lower()}",
                        status_card_html(_label, _count, _label, _cls, _icon, _sel == ('status', _label)),
                        'status', _label)

            st.markdown(f"""
            <div class="progress-summary-container" style="margin-top: 10px;">
                <h4 class="progress-summary-title title-inverted" style="font-size: 14px;">⏱️ Timeliness Summary
                    <span style="font-size: 13px; font-weight: 500; color: #555;">
                        — Total Action Points: <b style="color: #1a5276;">{total}</b>
                        &nbsp;|&nbsp; 🟢 On-Time Rate: <b style="color: #28a745;">{on_time_rate:.0f}%</b> ({_on_time}/{total})
                    </span>
                </h4>
            </div>
            """, unsafe_allow_html=True)

            def timeliness_card_html(icon, count, label, color, is_active=False):
                glow = " box-shadow: 0 4px 20px rgba(255,215,0,0.45);" if is_active else ""
                return f"""
                <div class="progress-status-card" style="background: #ffffff; border: 2px solid {color};{glow}">
                    <div class="status-icon">{icon}</div>
                    <div class="status-number" style="color: {color};">{count}</div>
                    <div class="status-label" style="color: #555;">{label}</div>
                </div>
                """

            tcol1, tcol2, tcol3, tcol4 = st.columns(4)
            _time_cards = [
                (tcol1, "On Time", _on_time, "🟢", "#28a745"),
                (tcol2, "Late", _late, "🟠", "#fcc419"),
                (tcol3, "Overdue", _overdue, "🔴", "#dc3545"),
                (tcol4, "Not Yet Due", _not_yet_due, "🔵", "#2e86c1"),
            ]
            for _col, _label, _count, _icon, _color in _time_cards:
                with _col:
                    _clickable_card(
                        f"time_{_label.replace(' ', '_').lower()}",
                        timeliness_card_html(_icon, _count, _label, _color, _sel == ('timeliness', _label)),
                        'timeliness', _label)

            st.markdown(f"""
            <div class="progress-summary-container" style="margin-top: 40px;">
                <h3 class="progress-summary-title">📊 {program_display} - {latest_quarter_val} {latest_year_val} Level of Urgency and Criticality Summary</h3>
            </div>
            """, unsafe_allow_html=True)

            # --- Level of Urgency summary — clickable cards (same pattern as Status & Timeliness) ---
            # Normalise urgency to Title-case for consistent matching
            if 'Level of Urgency' in df_records.columns:
                df_records['_Urgency'] = df_records['Level of Urgency'].apply(
                    lambda v: str(v).strip().title() if v and str(v).strip().lower() not in ('nan', 'none', '') else 'Unknown'
                )
            else:
                df_records['_Urgency'] = 'Unknown'

            _urg_high   = int((df_records['_Urgency'] == 'High').sum())
            _urg_medium = int((df_records['_Urgency'] == 'Medium').sum())
            _urg_low    = int((df_records['_Urgency'] == 'Low').sum())

            st.markdown(f"""
            <div class="progress-summary-container" style="margin-top: 10px;">
                <h4 class="progress-summary-title title-inverted" style="font-size: 14px;">🚦 Level of Urgency Summary
                    <span style="font-size: 13px; font-weight: 500; color: #555;">
                        — Total Action Points: <b style="color: #1a5276;">{total}</b>
                    </span>
                </h4>
            </div>
            """, unsafe_allow_html=True)

            def urgency_card_html(icon, count, label, css_class, total_n, is_active=False):
                # White card, coloured left edge only, horizontal layout + share bar -
                # intentionally different from the fully outlined Timeliness cards.
                active_class = "active" if is_active else ""
                share = (count / total_n * 100) if total_n else 0
                return f"""
                <div class="progress-status-card urg-card {css_class} {active_class}">
                    <div class="urg-left">
                        <div class="urg-icon">{icon}</div>
                        <div>
                            <div class="urg-label">{label} Urgency</div>
                            <div class="urg-sub">{share:.0f}% of action points</div>
                        </div>
                    </div>
                    <div class="urg-count">{count}</div>
                    <div class="urg-bar" style="width: {share:.0f}%;"></div>
                </div>
                """

            ucol1, ucol2, ucol3 = st.columns(3)
            _urg_cards = [
                (ucol1, "High",   _urg_high,   "🔥", "urg-high"),
                (ucol2, "Medium", _urg_medium, "⚡", "urg-medium"),
                (ucol3, "Low",    _urg_low,    "🌱", "urg-low"),
            ]
            for _col, _label, _count, _icon, _cls in _urg_cards:
                with _col:
                    _clickable_card(
                        f"urg_{_label.lower()}",
                        urgency_card_html(_icon, _count, _label, _cls, total,
                                          is_active=_sel == ('urgency', _label)),
                        'urgency', _label)

            # --- Criticality summary — computed from Urgency × Timeliness (FCEF) ---
            df_records['_Criticality'] = df_records.apply(
                lambda r: compute_criticality(r.get('Level of Urgency', ''), r.get('_Timeliness', ''), r.get('Status')), axis=1
            )
            _crit_critical = int((df_records['_Criticality'] == 'Critical').sum())
            _crit_high     = int((df_records['_Criticality'] == 'High').sum())
            _crit_moderate = int((df_records['_Criticality'] == 'Moderate').sum())
            _crit_low      = int((df_records['_Criticality'] == 'Low').sum())
            _crit_closed   = int((df_records['_Criticality'] == 'Closed').sum())

            st.markdown(f"""
            <div class="progress-summary-container" style="margin-top: 10px;">
                <h4 class="progress-summary-title title-inverted" style="font-size: 14px;">🎯 Criticality Summary
                    <span style="font-size: 13px; font-weight: 500; color: #555;">
                        — Urgency × Timeliness (FCEF) &nbsp;|&nbsp; Total: <b style="color: #1a5276;">{total}</b>
                    </span>
                </h4>
            </div>
            """, unsafe_allow_html=True)

            def criticality_card_html(icon, count, label, css_class, total_n, is_active=False):
                active_class = "active" if is_active else ""
                return f"""
                <div class="progress-status-card crit-card {css_class} {active_class}">
                    <div class="urg-left">
                        <div class="urg-icon">{icon}</div>
                        <div>
                            <div class="urg-label">{label}</div>
                            <div class="urg-count">{count}</div>
                        </div>
                    </div>
                </div>
                """

            ccol1, ccol2, ccol3, ccol4, ccol5 = st.columns(5)
            _crit_cards = [
                (ccol1, "Critical", _crit_critical, "🔴", "crit-critical"),
                (ccol2, "High",     _crit_high,     "🟠", "crit-high"),
                (ccol3, "Moderate", _crit_moderate, "🔵", "crit-moderate"),
                (ccol4, "Low",      _crit_low,      "🟢", "crit-low"),
                (ccol5, "Closed",   _crit_closed,   "⚫", "crit-closed"),
            ]
            for _col, _label, _count, _icon, _cls in _crit_cards:
                with _col:
                    _clickable_card(
                        f"crit_{_label.lower()}",
                        criticality_card_html(_icon, _count, _label, _cls, total,
                                              is_active=_sel == ('criticality', _label)),
                        'criticality', _label)

            # Table for the clicked card (same columns as the Action Plan Dashboard table)
            if _sel:
                st.markdown("---")
                render_summary_card_table(df_records, _sel[0], _sel[1])

            st.markdown("---")


_PPT_AP_REVIEW_COLS = [
    ('Material Description', 'Material Description', 1.6),
    ('NMOS', 'NMOS', 0.7),
    ('Purchase Order', 'Purchase Order', 1.0),
    ('Order Quantity', 'Order Quantity', 0.9),
    ('Identified Problem', 'Identified Problem', 2.2),
    ('Corrective Action', 'Corrective Action', 2.4),
    ('Responsible Body', 'Responsible Body', 1.3),
    ('Due Date', 'Due Date', 1.0),
    ('Current NMOS', 'Current NMOS', 0.8),
]


def build_ap_review_full_xlsx(view, program_title="All Programs"):
    """AP Progress Review table (all columns) as a Times New Roman Excel table (bytes)."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    FN = _FOLLOWUP_XLSX_FONT
    cols = list(view.columns)
    wb = Workbook()
    ws = wb.active
    ws.title = "AP Progress Review"
    ws["A1"] = f"AP Progress Review - {program_title}"
    ws["A1"].font = Font(name=FN, size=14, bold=True, color="1A5276")

    hdr_row = 3
    for j, c in enumerate(cols, start=1):
        cell = ws.cell(row=hdr_row, column=j, value=c)
        cell.font = Font(name=FN, size=12, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1A5276")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    tl_fill = {"On Time": "D4EDDA", "Late": "FFE8B3", "Overdue": "F8D7DA", "Not Yet Due": "D6EAF8"}
    for i, (_, r) in enumerate(view.iterrows(), start=hdr_row + 1):
        for j, c in enumerate(cols, start=1):
            v = r[c]
            if c == "Due Date":
                d = pd.to_datetime(v, errors="coerce")
                v = d.to_pydatetime() if not pd.isna(d) else None
            elif c == "NMOS":
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    pass
            cell = ws.cell(row=i, column=j, value=v)
            cell.font = Font(name=FN, size=11)
            cell.alignment = Alignment(vertical="top", wrap_text=True,
                                       horizontal="center" if c in ("NMOS", "Current NMOS", "Current PMOS", "Current TMOS", "Purchase Order", "Order Quantity",
                                                                    "Status", "Timeliness", "Due Date") else "left")
            if c == "Due Date" and v is not None:
                cell.number_format = "dd-mmm-yyyy"
            if c == "NMOS" and isinstance(v, float):
                cell.number_format = "0.00"
            if c == "Timeliness" and v in tl_fill:
                cell.fill = PatternFill("solid", fgColor=tl_fill[v])

    last = hdr_row + len(view)
    tbl = Table(displayName="APProgressReviewFull", ref=f"A{hdr_row}:{get_column_letter(len(cols))}{last}")
    tbl.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
    ws.add_table(tbl)
    ws.freeze_panes = ws.cell(row=hdr_row + 1, column=1)
    for j, c in enumerate(cols, start=1):
        longest = max([len(str(c))] + [len(str(x)) for x in view[c].tolist()])
        ws.column_dimensions[get_column_letter(j)].width = min(max(12, longest + 2), 45)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_ap_review_xlsx(view, program_title="All Programs", col_spec=None, subtitle=""):
    """AP Progress Review as a print-ready Excel sheet (bytes). Same columns, labels and order as the
    PowerPoint export (_PPT_AP_REVIEW_COLS): merged title row, header row, then the data, all with
    thin borders and Times New Roman 12. Set up for A4 landscape, one page wide, header rows repeated."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.page import PageMargins

    FN = _FOLLOWUP_XLSX_FONT
    SIZE = 12
    spec = [(k, lbl, w) for k, lbl, w in (col_spec or _PPT_AP_REVIEW_COLS) if k in view.columns]
    keys = [k for k, _, _ in spec]
    n_cols = max(len(spec), 1)
    side = Side(style="thin", color="000000")
    box = Border(left=side, right=side, top=side, bottom=side)

    wb = Workbook()
    ws = wb.active
    ws.title = "AP Progress Review"

    # Row 1: merged title
    ws["A1"] = program_title
    for j in range(1, n_cols + 1):
        c = ws.cell(row=1, column=j)
        c.fill = PatternFill("solid", fgColor="1A5276")
        c.border = box
    ws["A1"].font = Font(name=FN, size=SIZE, bold=True, color="FFFFFF")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=n_cols)
    ws.row_dimensions[1].height = 24

    # Row 2: column headers
    hdr_row = 2
    for j, (k, lbl, w) in enumerate(spec, start=1):
        cell = ws.cell(row=hdr_row, column=j, value=lbl)
        cell.font = Font(name=FN, size=SIZE, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1A5276")
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = box

    # Row 3+: data
    for i, (_, r) in enumerate(view.iterrows(), start=hdr_row + 1):
        for j, k in enumerate(keys, start=1):
            v = r[k]
            if k == "Due Date":
                d = pd.to_datetime(v, errors="coerce")
                v = d.to_pydatetime() if not pd.isna(d) else None
            elif k == "NMOS":
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    pass
            cell = ws.cell(row=i, column=j, value=v)
            cell.font = Font(name=FN, size=SIZE)
            cell.alignment = Alignment(vertical="top", wrap_text=True, horizontal="left")
            cell.border = box
            if k == "Due Date" and v is not None:
                cell.number_format = "dd-mmm-yyyy"
            if k == "NMOS" and isinstance(v, float):
                cell.number_format = "0.00"

    last = hdr_row + max(len(view), 1)
    widths = [max(12, round(w * 17)) for _, _, w in spec]
    for j, wd in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(j)].width = wd
    # Explicit row heights so wrapped text is never cut off when printed (Excel does not always auto-fit)
    for i, (_, r) in enumerate(view.iterrows(), start=hdr_row + 1):
        lines = 1
        for k, wd in zip(keys, widths):
            txt = "" if pd.isna(r[k]) else str(r[k])
            per_line = max(4, int(wd * 1.1))
            lines = max(lines, sum(max(1, -(-len(part) // per_line)) for part in txt.split("\n")))
        ws.row_dimensions[i].height = min(409, lines * 15.5 + 4)
    ws.row_dimensions[hdr_row].height = 34
    ws.freeze_panes = ws.cell(row=hdr_row + 1, column=1)

    # Print setup: A4 landscape, one page wide, title + header repeated on every page
    ws.print_area = f"A1:{get_column_letter(n_cols)}{last}"
    ws.print_title_rows = f"1:{hdr_row}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins = PageMargins(left=0.4, right=0.4, top=0.5, bottom=0.6, header=0.25, footer=0.3)
    ws.print_options.horizontalCentered = True
    ws.oddFooter.center.text = "Page &P of &N"
    ws.oddFooter.center.font = f"{FN},Regular"
    ws.oddFooter.center.size = 10

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _apr_delete_saved(rid, record_id):
    """Confirm-Delete callback: wipe the saved Justification, Corrective Action and
    Corrective Due Date in the database AND empty the three input widgets. Runs as a
    button callback so the widget values can be reset before the widgets are drawn."""
    if save_ap_review_entry(record_id, "", "", None):
        st.session_state[f"apr_just_{rid}"] = ""
        st.session_state[f"apr_corr_{rid}"] = ""
        st.session_state[f"apr_due_{rid}"] = None
        st.session_state[f"apr_body_{rid}"] = []
    st.session_state["apr_delete_id"] = None


def _apr_clear_fields(rid):
    """Empty the Justification / Corrective Action / Due Date input boxes of one card
    (button callback, so it runs before the widgets are drawn). Saved data is untouched
    until the user clicks Save."""
    st.session_state[f"apr_just_{rid}"] = ""
    st.session_state[f"apr_corr_{rid}"] = ""
    st.session_state[f"apr_due_{rid}"] = None
    st.session_state[f"apr_body_{rid}"] = []


def _render_ap_review_analysis(df, clean, to_date, current_mos):
    """Review analysis for the open action points of AP Progress Review: aging and slippage,
    priority list, stock impact, responsible-body performance and review coverage."""
    _F = "font-family: Times New Roman, Times, serif !important;"
    today = datetime.now().date()
    a = df.copy()
    if "Level of Urgency" not in a.columns:
        a["Level of Urgency"] = ""
    a["_mat"] = a["Material"].map(clean)
    a["_due"] = a["Due Date"].map(to_date)
    a["_corr"] = a["Corrective Due Date"].map(to_date)
    a["_days_over"] = [(today - r["_due"]).days if (r["Timeliness"] == "Overdue" and r["_due"]) else 0
                       for _, r in a.iterrows()]
    a["_has_j"] = a["Justification"].map(clean) != ""
    a["_has_c"] = a["Corrective Action"].map(clean) != ""
    a["_has_d"] = a["_corr"].notna()
    a["_has_any"] = a["_has_j"] | a["_has_c"] | a["_has_d"]
    cur = {m: current_mos(m) for m in a["_mat"].unique() if m}

    def _num(v):
        n = pd.to_numeric(v, errors="coerce")
        return None if pd.isna(n) else float(n)

    def _card(label, value, color, note=""):
        return (f'<div style="flex:1; min-width:150px; background:#ffffff; border:1px solid #d6dde5; '
                f'border-top:5px solid {color}; border-radius:8px; padding:10px 14px;">'
                f'<div style="font-size:0.85rem; color:#5d6d7e; font-weight:600;">{label}</div>'
                f'<div style="font-size:1.7rem; font-weight:700; color:{color}; line-height:1.2;">{value}</div>'
                f'<div style="font-size:0.75rem; color:#7f8c8d;">{note}&nbsp;</div></div>')

    def _cards(items):
        st.markdown('<div style="display:flex; gap:12px; flex-wrap:wrap; margin-bottom:10px;">'
                    + "".join(_card(*i) for i in items) + '</div>', unsafe_allow_html=True)

    def _table(headers, rows, wide=()):
        t = (f'<div class="dataframe-container"><table class="styled-table" '
             f'style="{_F} font-size: 14px; width: 100%;"><thead><tr>')
        for h in headers:
            t += f'<th style="{_F} font-size: 15px; text-align: left; vertical-align: top;">{_html.escape(h)}</th>'
        t += '</tr></thead><tbody>'
        for r in rows:
            t += '<tr>'
            for h, cell in zip(headers, r):
                sty = f"{_F} font-size: 14px; text-align: left; vertical-align: top;"
                if h in wide:
                    sty += (" min-width: 240px; max-width: 420px; white-space: pre-wrap;"
                            " overflow-wrap: anywhere; line-height: 1.45;")
                t += f'<td style="{sty}">{cell}</td>'
            t += '</tr>'
        t += '</tbody></table></div>'
        st.markdown(t, unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("### 📊 Review Analysis")
    # 1. Overdue aging and due-date slippage
    st.markdown("#### 1. Overdue Aging & Slippage")
    over = a[a["Timeliness"] == "Overdue"]
    d = over["_days_over"]
    slip = a[a["_due"].notna() & a["_corr"].notna()].copy()
    slip["_slip"] = [(r["_corr"] - r["_due"]).days for _, r in slip.iterrows()]
    slip = slip[slip["_slip"] > 0]
    _cards([
        ("Overdue 1-30 days", int(((d >= 1) & (d <= 30)).sum()), "#e67e22", "open action points"),
        ("Overdue 31-60 days", int(((d >= 31) & (d <= 60)).sum()), "#d35400", "open action points"),
        ("Overdue 60+ days", int((d > 60).sum()), "#c0392b", "open action points"),
        ("Average days overdue", f"{d.mean():.0f}" if len(d) else "0", "#7f8c8d", "overdue action points only"),
        ("Due date pushed back", len(slip), "#6f42c1",
         f"avg {slip['_slip'].mean():.0f} days later" if len(slip) else "corrective date later than due date"),
    ])

    # 2. Priority list: Critical / High criticality, with stock position
    st.markdown("#### 2. Priority & Escalation List")
    a["_crit"] = [compute_criticality(r["Level of Urgency"], r["Timeliness"], r["Status"])
                  for _, r in a.iterrows()]
    rank = {"Critical": 0, "High": 1}
    pri = a[a["_crit"].isin(rank)].copy()
    if pri.empty:
        st.caption("No Critical or High criticality action points. Criticality needs a Level of Urgency on the action point.")
    else:
        pri["_rank"] = pri["_crit"].map(rank)
        pri = pri.sort_values(["_rank", "_days_over"], ascending=[True, False]).head(10)
        rows = []
        for _, r in pri.iterrows():
            c = cur.get(r["_mat"], {})
            cn = _num(c.get("NMOS"))
            stock = categorize_stock(cn, r["_mat"]) if cn is not None else ""
            at_risk = "⚠️ Stockout risk" if stock in ("Stock Out", "Understock") else ""
            rows.append([
                _html.escape(r["_mat"]),
                _html.escape(clean(r["Action Point"])),
                _html.escape(clean(r["Level of Urgency"])),
                _criticality_badge_html(r["_crit"]),
                str(int(r["_days_over"])) if r["_days_over"] else "-",
                _html.escape(c.get("NMOS", "N/A")),
                _html.escape(stock) if stock else "-",
                at_risk,
            ])
        _table(["Material Description", "Action Point", "Urgency", "Criticality", "Days Overdue",
                "Current NMOS", "Stock Status", "Flag"], rows, wide=("Action Point",))
        st.caption("Top 10 Critical and High criticality action points (Urgency x Timeliness).")

    # 3. Stock impact: saved NMOS (plan creation) vs current NMOS, per material
    st.markdown("#### 3. Stock Impact (NMOS at plan creation vs now)")
    imp, same, worse, wrows = 0, 0, 0, []
    for m, g in a.groupby("_mat"):
        if not m:
            continue
        then = _num(g.iloc[0]["NMOS"])
        now = _num(cur.get(m, {}).get("NMOS"))
        if then is None or now is None:
            continue
        delta = now - then
        if delta > 0.1:
            imp += 1
        elif delta < -0.1:
            worse += 1
            wrows.append([_html.escape(m), f"{then:.2f}", f"{now:.2f}", f"{delta:+.2f}",
                          _html.escape(categorize_stock(now, m) or "-")])
        else:
            same += 1
    _cards([("Improved", imp, "#28a745", "materials, NMOS up by more than 0.1"),
            ("Unchanged", same, "#7f8c8d", "materials, within 0.1 months"),
            ("Worsened", worse, "#c0392b", "materials, NMOS down by more than 0.1")])
    if wrows:
        _table(["Material Description", "NMOS at Plan", "Current NMOS", "Change", "Stock Status"], wrows)

    # 4. Responsible body performance
    st.markdown("#### 4. Responsible Body Performance")

    def _org(b):
        b = (b or "").strip()
        return ("EPSS" if b.startswith("EPSS_") else "MOH" if b.startswith("MOH_")
                else "MSH_SCS" if b.startswith("MSH_") else "Other")

    stats = {}
    for _, r in a.iterrows():
        orgs = {_org(b) for b in clean(r["Responsible Body"]).split(",") if b.strip()} or {"Other"}
        for o in orgs:
            s_ = stats.setdefault(o, {"open": 0, "over": 0, "nyd": 0})
            s_["open"] += 1
            s_["over"] += r["Timeliness"] == "Overdue"
            s_["nyd"] += r["Timeliness"] == "Not Yet Due"
    brows = [[_html.escape(o), str(v["open"]), str(v["over"]), str(v["nyd"]),
              f"{v['over'] / v['open'] * 100:.0f}%"] for o, v in
             sorted(stats.items(), key=lambda kv: -kv[1]["over"])]
    _table(["Responsible Body", "Open", "Overdue", "Not Yet Due", "% Overdue"], brows)
    st.caption("An action point shared by several bodies is counted once for each body.")

    # 5. Review coverage
    st.markdown("#### 5. Review Coverage")
    n = len(a)
    pct = lambda x: f"{x / n * 100:.0f}%" if n else "0%"
    gap = a[(a["Timeliness"] == "Overdue") & (~a["_has_any"])]
    _cards([("With Justification", pct(int(a["_has_j"].sum())), "#2e86c1", f"{int(a['_has_j'].sum())} of {n}"),
            ("With Corrective Action", pct(int(a["_has_c"].sum())), "#2e86c1", f"{int(a['_has_c'].sum())} of {n}"),
            ("With Corrective Due Date", pct(int(a["_has_d"].sum())), "#2e86c1", f"{int(a['_has_d'].sum())} of {n}"),
            ("Overdue, not reviewed", len(gap), "#c0392b", "no Justification, Action or Date")])
    if len(gap):
        _table(["Material Description", "Action Point", "Days Overdue"],
               [[_html.escape(r["_mat"]), _html.escape(clean(r["Action Point"])), str(int(r["_days_over"]))]
                for _, r in gap.sort_values("_days_over", ascending=False).head(10).iterrows()],
               wide=("Action Point",))


def render_ap_progress_review(sheet_name, selected_quarter, selected_year, df_filtered=None):
    """AP Progress Review: one row per Expert Action Plan record, with the reviewer's
    Justification and Corrective Action captured next to the plan's own facts."""
    records = load_expert_plan_records(
        sheet_name if sheet_name != "All" else None,
        selected_quarter if selected_quarter != "All" else None,
        selected_year if selected_year != "All" else None
    )
    program_name = sheet_name if sheet_name != "All" else "All Programs"
    st.markdown(
        f'<div style="background: linear-gradient(90deg, #1a5276 0%, #2e86c1 100%); color: #ffffff; '
        f'padding: 14px 20px; border-radius: 10px; margin: 4px 0 14px 0; font-size: 1.6rem; '
        f'font-weight: 700;">📝 {_html.escape(program_name)} AP Progress Review</div>',
        unsafe_allow_html=True)

    if not records:
        st.info("No Expert Action Plan records available for this program with the selected filters.")
        return

    df = pd.DataFrame(records)
    for c in ("Material", "NMOS", "Purchase Order", "Order Quantity", "Identified Problem",
              "Justification", "Corrective Action", "Corrective Due Date", "Corrective Responsible Body",
              "Status", "Program",
              "Action Point", "Due Date", "Completion Date", "Responsible Body"):
        if c not in df.columns:
            df[c] = ""

    period_label = ""
    # Latest quarter/year of the selection (same rule as the dashboard)
    if "Quarter" in df.columns and "Year" in df.columns:
        _q = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}
        _key = (pd.to_numeric(df["Year"], errors="coerce").fillna(0).astype(int) * 10
                + df["Quarter"].map(_q).fillna(0).astype(int))
        latest = df.loc[_key.idxmax()]
        df = df[(df["Quarter"] == latest["Quarter"]) & (df["Year"].astype(str) == str(latest["Year"]))]
        period_label = f"{latest['Quarter']}, {latest['Year']}"

    def _to_date(v):
        d = pd.to_datetime(v, errors="coerce")
        return None if pd.isna(d) else d.date()

    def _timeliness(status, due, done):
        due_d, done_d = _to_date(due), _to_date(done)
        if str(status).strip().lower() == "completed":
            return "On Time" if (due_d is None or done_d is None or done_d <= due_d) else "Late"
        if due_d is not None and due_d < datetime.now().date():
            return "Overdue"
        return "Not Yet Due"

    df = df.copy()
    df["Timeliness"] = df.apply(lambda r: _timeliness(r["Status"], r["Due Date"], r["Completion Date"]), axis=1)
    # Review every action point that is not completed (Overdue and Not Yet Due)
    df = df[df["Status"].astype(str).str.strip().str.lower() != "completed"]
    n_ready = len(df)
    n_pending = int((df["Status"].astype(str).str.strip().str.lower() == "pending").sum())
    n_overdue = int((df["Timeliness"] == "Overdue").sum())
    n_not_yet_due = int((df["Timeliness"] == "Not Yet Due").sum())

    def _count_card(label, value, color, note=""):
        return (f'<div style="flex:1; min-width:150px; background:#ffffff; border:1px solid #d6dde5; '
                f'border-top:5px solid {color}; border-radius:8px; padding:10px 14px;">'
                f'<div style="font-size:0.85rem; color:#5d6d7e; font-weight:600;">{label}</div>'
                f'<div style="font-size:1.9rem; font-weight:700; color:{color}; line-height:1.2;">{value}</div>'
                f'<div style="font-size:0.75rem; color:#7f8c8d;">{note}&nbsp;</div></div>')

    st.markdown(
        '<div style="display:flex; gap:12px; flex-wrap:wrap; margin-bottom:14px;">'
        + _count_card("Ready for Review", n_ready, "#2e86c1", "Open action points")
        + _count_card("Pending", n_pending, "#e67e22", "of those ready for review")
        + _count_card("Overdue", n_overdue, "#c0392b", "of those ready for review")
        + _count_card("Not Yet Due", n_not_yet_due, "#7f8c8d", "of those ready for review")
        + '</div>', unsafe_allow_html=True)

    if df.empty:
        st.info("No action points are ready for review: every action point is completed.")
        return

    # Overall implementation risk: share of open action points that are overdue
    _risk = n_overdue / n_ready * 100
    _risk_color = "#e74c3c" if _risk >= 30 else "#e67e22" if _risk >= 15 else "#28a745"
    st.markdown(
        f'<div style="background:#ffffff; border:1px solid #d6dde5; border-radius:14px; '
        f'padding:16px 22px; margin-bottom:16px;">'
        f'<div style="font-size:1.15rem; font-weight:700; color:#1b2631;">Overall implementation risk</div>'
        f'<div style="font-size:2.6rem; font-weight:700; color:{_risk_color}; line-height:1.3; margin-top:6px;">'
        f'{_risk:.0f}%</div>'
        f'<div style="font-size:0.95rem; color:#5d6d7e; margin-bottom:10px;">'
        f'{n_overdue} overdue out of {n_ready} open action points</div>'
        f'<div style="background:#e5e8eb; border-radius:10px; height:14px; overflow:hidden;">'
        f'<div style="background:{_risk_color}; width:{_risk:.1f}%; height:100%; border-radius:10px;"></div></div>'
        f'<div style="display:flex; justify-content:space-between; margin-top:10px; font-size:1.05rem;">'
        f'<span style="color:{_risk_color}; font-weight:700;">{_risk:.0f}% Overdue</span>'
        f'<span style="color:#5d6d7e;">{100 - _risk:.0f}% Not yet due</span></div></div>',
        unsafe_allow_html=True)

    def _clean(v):
        return "" if v is None or pd.isna(v) or str(v).strip().lower() in ("nan", "none") else str(v).strip()

    df = df.sort_values("Material").reset_index(drop=True)
    # ------------------------------------------------------------------
    # Progress Update Data: pick a material, see its open action points as cards
    # ------------------------------------------------------------------
    st.markdown("### Progress Update Data")
    def _body_list(v):
        """A cell can hold several responsible bodies separated by commas."""
        return [b.strip() for b in _clean(v).split(",") if b.strip()]

    _body_opts = sorted({b for v in df["Responsible Body"] for b in _body_list(v)})

    materials = sorted({_clean(m) for m in df["Material"] if _clean(m)})
    _choice = st.selectbox("Material Description", ["Select Material"] + materials, index=0, key="apr_pick")
    material = None if _choice == "Select Material" else _choice
    mdf = (df[df["Material"].map(_clean) == material].reset_index(drop=True)
           if material else df.iloc[0:0])
    multi = len(mdf) > 1

    def _current_mos(mat):
        """Current NMOS / PMOS / TMOS of a material from the live stock data (same source as Stock Info)."""
        out = {"NMOS": "N/A", "PMOS": "N/A", "TMOS": "N/A"}
        if df_filtered is None or "Material Description" not in getattr(df_filtered, "columns", []):
            return out
        m = df_filtered[df_filtered["Material Description"] == mat]
        if m.empty:
            return out
        r = m.iloc[0]
        vals = {}
        for k in ("NMOS", "PMOS", "TMOS"):
            v = pd.to_numeric(r.get(k, np.nan), errors="coerce")
            vals[k] = None if pd.isna(v) else float(v)
        if vals["PMOS"] is None and vals["TMOS"] is not None and vals["NMOS"] is not None:
            vals["PMOS"] = vals["TMOS"] - vals["NMOS"]
        if vals["TMOS"] is None and vals["NMOS"] is not None and vals["PMOS"] is not None:
            vals["TMOS"] = vals["NMOS"] + vals["PMOS"]
        return {k: (f"{v:.2f}" if v is not None else "N/A") for k, v in vals.items()}

    cur = _current_mos(material) if material else {}

    for i in range(len(mdf)):
        row = mdf.iloc[i]
        rid = str(row["record_id"])
        nmos = f"{float(row['NMOS']):.2f}" if _clean(row["NMOS"]) != "" else "N/A"
        status = _clean(row["Status"])
        saved_j, saved_c = _clean(row["Justification"]), _clean(row["Corrective Action"])
        saved_d = _to_date(row["Corrective Due Date"])
        saved_b = _clean(row["Corrective Responsible Body"])
        has_saved = bool(saved_j or saved_c or saved_d or saved_b)

        with st.container():
            # Stock Info style card. Rows: NMOS/PO/Qty | Identified Problem | Action Point |
            # Responsible Body, Due Date, Status, Timeliness
            _ap_due = _to_date(row["Due Date"])
            _status_badge = _sc_badge(status, _SUMMARY_STATUS_COLORS.get(status, "#6c757d")) if status else "-"
            _render_stock_style_cards([_stock_style_card_html(
                title=f"Action Point {i + 1}" if multi else "",
                title_icon="",
                extra_metrics=[("Current NMOS", cur.get("NMOS", "N/A")),
                               ("Current PMOS", cur.get("PMOS", "N/A")),
                               ("Current TMOS", cur.get("TMOS", "N/A"))],
                badge_html="",
                metrics=[("NMOS", nmos),
                         ("Purchase Order", _clean(row["Purchase Order"])),
                         ("Order Quantity", _clean(row["Order Quantity"]))],
                problem=_clean(row["Identified Problem"]),
                action=_clean(row["Action Point"]),
                chips=[("👤", "Responsible Body", _clean(row["Responsible Body"])),
                       ("📅", "Due Date", _ap_due.strftime("%b %d, %Y") if _ap_due else "Not set")],
                chips_extra_html=(f'<span class="sc-chip">📊 <b>Status:</b> {_status_badge}</span>'
                                  f'<span class="sc-chip">⏱️ <b>Timeliness:</b> {_timeliness_badge_html(row["Timeliness"])}</span>'),
                inline_metrics=True,
            )], full_width=True, flush=True)

            # Row 1: Justification | Corrective Action. Row 2: Due Date | Responsible Body (prefilled when already saved)
            f1, f2 = st.columns(2)
            justification = f1.text_area("Justification", value=saved_j, key=f"apr_just_{rid}", height=110)
            corrective = f2.text_area("Corrective Action", value=saved_c, key=f"apr_corr_{rid}", height=110)
            # Second row: Corrective Action Due Date | Responsible Body
            f3, f4 = st.columns(2)
            _today_d = datetime.now().date()
            # No back planning (a previously saved older date stays selectable so the widget doesn't crash)
            _corr_min = min(_today_d, saved_d) if saved_d else _today_d
            corr_due = f3.date_input("Corrective Action Due Date", value=saved_d, min_value=_corr_min,
                                     key=f"apr_due_{rid}")
            # Responsible Body dropdown: any body found in this review (plus a previously saved one)
            _saved_bodies = _body_list(saved_b)
            _body_options = sorted(set(_body_opts) | set(_saved_bodies))
            corr_body_sel = f4.multiselect("Responsible Body", _body_options, default=_saved_bodies,
                                           key=f"apr_body_{rid}", placeholder="Select")
            corr_body = ", ".join(corr_body_sel)

            # Green "Saved" indicator: a fresh confirmation right after Save, and a quiet badge while saved data exists
            if st.session_state.get("apr_just_saved") == rid:
                st.markdown('<div style="background:#d4edda; color:#155724; border:1px solid #28a745; '
                            'border-radius:8px; padding:8px 14px; font-weight:700; margin:4px 0;">'
                            '✅ Saved</div>', unsafe_allow_html=True)
                st.session_state["apr_just_saved"] = None
            elif has_saved:
                st.markdown('<div style="color:#28a745; font-weight:700; margin:4px 0;">✅ Saved</div>',
                            unsafe_allow_html=True)

            if st.session_state.get("apr_delete_id") == rid:
                st.warning("Delete the saved Justification, Corrective Action, Due Date and Responsible Body of this action point? "
                           "The action plan record itself is not deleted.")
                d1, d2, _sp = st.columns([1, 1, 4])
                d1.button("✅ Confirm Delete", key=f"apr_delete_confirm_{rid}", type="primary", width="stretch",
                          on_click=_apr_delete_saved, args=(rid, row["record_id"]))
                if d2.button("✖ Cancel", key=f"apr_delete_cancel_{rid}", width="stretch"):
                    st.session_state["apr_delete_id"] = None
                    st.rerun()
            else:
                b1, b2, b3, _sp = st.columns([1, 1, 1, 3])
                if b1.button("💾 Save", key=f"apr_save_{rid}", type="primary", width="stretch"):
                    if not (_clean(justification) or _clean(corrective) or corr_due or corr_body):
                        st.warning("Enter a Justification, Corrective Action, Due Date or Responsible Body first.")
                    elif corr_due and corr_due < datetime.now().date() and corr_due != saved_d:
                        st.warning("Corrective Action Due Date cannot be in the past. Select today or a later date.")
                    elif save_ap_review_entry(row["record_id"], justification, corrective, corr_due, corr_body):
                        st.session_state["apr_just_saved"] = rid
                        st.rerun()
                if b2.button("🗑️ Delete", key=f"apr_delete_btn_{rid}", width="stretch", disabled=not has_saved):
                    st.session_state["apr_delete_id"] = rid
                    st.rerun()
                b3.button("🧹 Clear", key=f"apr_clear_{rid}", width="stretch",
                          on_click=_apr_clear_fields, args=(rid,))

    # ------------------------------------------------------------------
    # Table: only action points whose Justification / Corrective Action / Due Date were entered
    # ------------------------------------------------------------------
    _has_entry = ((df["Justification"].map(_clean) != "") | (df["Corrective Action"].map(_clean) != "")
                  | (df["Corrective Due Date"].map(_clean) != "")
                  | (df["Corrective Responsible Body"].map(_clean) != ""))
    rdf = df[_has_entry].reset_index(drop=True)
    if rdf.empty:
        _render_ap_review_analysis(df, _clean, _to_date, _current_mos)
        return
    # The Responsible Body chosen in the review (like the Corrective Due Date) replaces the plan's one in this table
    rdf["Responsible Body"] = [_clean(c) or _clean(b) for c, b in
                               zip(rdf["Corrective Responsible Body"], rdf["Responsible Body"])]
    st.markdown(f"### {' '.join(x for x in (program_name, period_label, 'Reviewed Action Points') if x)}")

    # Filters apply to this table only
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        _prog_opts = sorted(rdf["Program"].dropna().astype(str).unique().tolist())
        prog_f = st.multiselect("Program", _prog_opts,
                                default=["HIV"] if "HIV" in _prog_opts else [],
                                key="apr_program_filter", placeholder="All")
    with c2:
        mat_f = st.multiselect("Material Description", sorted(rdf["Material"].dropna().astype(str).unique().tolist()),
                               key="apr_material_filter", placeholder="All")
    with c3:
        stat_f = st.multiselect("Status", sorted(rdf["Status"].dropna().astype(str).unique().tolist()),
                                key="apr_status_filter", placeholder="All")

    def _bodies(v):
        """A cell can hold several responsible bodies separated by commas."""
        return [b.strip() for b in _clean(v).split(",") if b.strip()]

    with c4:
        _body_opts = sorted({b for v in rdf["Responsible Body"] for b in _bodies(v)})
        body_f = st.multiselect("Responsible Body", _body_opts,
                                key="apr_body_filter", placeholder="All")
    if body_f:
        rdf = rdf[rdf["Responsible Body"].map(lambda v: any(b in body_f for b in _bodies(v)))]
    if prog_f:
        rdf = rdf[rdf["Program"].astype(str).isin(prog_f)]
    if mat_f:
        rdf = rdf[rdf["Material"].astype(str).isin(mat_f)]
    if stat_f:
        rdf = rdf[rdf["Status"].astype(str).isin(stat_f)]
    rdf = rdf.reset_index(drop=True)
    if rdf.empty:
        st.info("No reviewed action points match the selected filters.")
        _render_ap_review_analysis(df, _clean, _to_date, _current_mos)
        return
    _cur_by_mat = {m: _current_mos(m) for m in rdf["Material"].map(_clean).unique()}
    view = pd.DataFrame({
        "Material Description": rdf["Material"].map(_clean),
        "NMOS": rdf["NMOS"].apply(lambda x: f"{float(x):.2f}" if _clean(x) != "" else "N/A"),
        "Purchase Order": rdf["Purchase Order"].map(_clean),
        "Order Quantity": rdf["Order Quantity"].map(_clean),
        "Identified Problem": rdf["Identified Problem"].map(_clean),
        "Action Point": rdf["Action Point"].map(_clean),
        "Status": rdf["Status"].map(_clean),
        "Timeliness": rdf["Timeliness"],
        "Justification": rdf["Justification"].map(_clean),
        "Corrective Action": rdf["Corrective Action"].map(_clean),
        "Responsible Body": rdf["Responsible Body"].map(_clean),
        "Due Date": rdf["Corrective Due Date"].apply(
            lambda v: _to_date(v).strftime("%b %d, %Y") if _to_date(v) else ""),

        "Current NMOS": rdf["Material"].map(lambda m: _cur_by_mat[_clean(m)]["NMOS"]),
        "Current PMOS": rdf["Material"].map(lambda m: _cur_by_mat[_clean(m)]["PMOS"]),
        "Current TMOS": rdf["Material"].map(lambda m: _cur_by_mat[_clean(m)]["TMOS"]),
    })

    # Force the on-screen / Excel column order: Current NMOS, PMOS, TMOS are always the LAST columns
    _cur_cols = ["Current NMOS", "Current PMOS", "Current TMOS"]
    view = view[[c for c in view.columns if c not in _cur_cols] + _cur_cols]

    # Smart table: same styled table as the Action Plan Dashboard (badges, Times New Roman)
    _F = "font-family: Times New Roman, Times, serif !important;"
    _center = {"NMOS", "Current NMOS", "Current PMOS", "Current TMOS", "Purchase Order", "Order Quantity", "Status", "Timeliness", "Due Date"}
    _wide = {"Identified Problem", "Action Point", "Responsible Body"}
    _long = {"Justification", "Corrective Action"}
    _t = (f'<div class="dataframe-container"><table class="styled-table" '
          f'style="{_F} font-size: 14px; width: 100%;"><thead><tr>')
    for col in view.columns:
        _t += f'<th style="{_F} font-size: 15px; text-align: left; vertical-align: top;">{_html.escape(col)}</th>'
    _t += '</tr></thead><tbody>'
    for _, r in view.iterrows():
        _t += '<tr>'
        for col in view.columns:
            v = r[col]
            if col == "Status":
                cell = _sc_badge(v, _SUMMARY_STATUS_COLORS.get(v, "#6c757d")) if v else ""
            elif col == "Timeliness":
                cell = _timeliness_badge_html(v)
            else:
                cell = _html.escape(str(v))
            # Top-aligned cells; long text wraps inside its column instead of stretching the table
            _st = f"{_F} font-size: 14px; vertical-align: top; text-align: left;"
            if col in _center:
                _st += " white-space: nowrap;"
            elif col in _long:
                # Justification / Corrective Action: paragraphs of text, so give them the most room
                _st += (" min-width: 340px; max-width: 560px; white-space: pre-wrap;"
                        " overflow-wrap: anywhere; word-break: break-word; line-height: 1.5;")
            elif col in _wide:
                _st += (" min-width: 240px; max-width: 380px; white-space: pre-wrap;"
                        " overflow-wrap: anywhere; word-break: break-word; line-height: 1.45;")
            elif col == "Material Description":
                _st += (" min-width: 180px; max-width: 260px; white-space: normal;"
                        " overflow-wrap: anywhere; font-weight: 500;")
            _t += f'<td style="{_st}">{cell}</td>'
        _t += '</tr>'
    _t += '</tbody></table></div>'
    st.markdown(_t, unsafe_allow_html=True)

    # Downloads: Excel (all columns) and PowerPoint (selected columns)
    _stamp = datetime.now().strftime("%Y%m%d")
    dl1, dl2, dl3 = st.columns(3)
    with dl1:
        try:
            st.download_button(
                label="📥 Download AP Progress Review (Excel - All Columns)",
                data=build_ap_review_full_xlsx(view, program_name),
                file_name=f"ap_progress_review_{program_name}_{_stamp}.xlsx".replace(" ", "_"),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch", key="dl_apr_xlsx")
        except Exception as _e:
            st.caption(f"Excel export unavailable: {_e}")
    # Title for the PPT-layout Excel, e.g. "HIV 4th Q, 2026 Action Plan Progress Review"
    _xl_prog = ", ".join(prog_f) if prog_f else program_name
    _xl_period = ""
    _m = re.match(r"Q([1-4]),\s*(\d{4})", period_label or "")
    if _m:
        _xl_period = f"{_m.group(1)}{ {'1': 'st', '2': 'nd', '3': 'rd', '4': 'th'}[_m.group(1)] } Q, {_m.group(2)}"
    with dl2:
        try:
            if not _ensure_pptx():
                raise ImportError("python-pptx")
            ppt_view = view.rename(columns={"Material Description": "Material Description"})
            st.download_button(
                label="📥 Download AP Progress Review (PowerPoint)",
                data=build_action_plan_pptx(ppt_view, program_name, col_spec=_PPT_AP_REVIEW_COLS,
                                            deck_title="AP Progress Review"),
                file_name=f"ap_progress_review_{program_name}_{_stamp}.pptx".replace(" ", "_"),
                mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                width="stretch", key="dl_apr_pptx")
        except ImportError:
            st.caption("PowerPoint export needs the `python-pptx` package (pip install python-pptx).")
    with dl3:
        try:
            st.download_button(
                label="📥 Download AP Progress Review (Excel - PPT Layout)",
                data=build_ap_review_xlsx(
                    view,
                    f"{_xl_prog} {_xl_period}  Action Plan Progress Review".replace("  ", " ").strip()
                    if _xl_period else f"{_xl_prog} Action Plan Progress Review"),
                file_name=f"ap_progress_review_ppt_layout_{program_name}_{_stamp}.xlsx".replace(" ", "_"),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch", key="dl_apr_xlsx_ppt")
        except Exception as _e:
            st.caption(f"Excel export unavailable: {_e}")

    # Review analysis of all open action points, below the table
    _render_ap_review_analysis(df, _clean, _to_date, _current_mos)


def render_ap_progress_follow_up(sheet_name, selected_quarter, selected_year, selected_status):
    records = load_expert_plan_records(
        sheet_name if sheet_name != "All" else None,
        selected_quarter if selected_quarter != "All" else None,
        selected_year if selected_year != "All" else None
    )

    if not records:
        st.info("No Expert Action Plan records available for this program with the selected filters. Please add some records in the Expert Action Plan section.")
        return

    df = pd.DataFrame(records)

    if 'Status' not in df.columns:
        df['Status'] = "Pending"

    # ========================================================================
    # NMOS is intentionally NOT refreshed here.
    # df['NMOS'] is the frozen usable NMOS snapshot taken at creation.
    # ========================================================================

    program_name = sheet_name if sheet_name != "All" else "All Programs"

    # ======================================================================
    # Compute Timeliness label per row
    # ======================================================================
    def _parse_date_val(v):
        if v is None:
            return None
        try:
            if isinstance(v, float) and pd.isna(v):
                return None
        except Exception:
            pass
        s = str(v).strip()
        if not s or s.lower() in ('nan', 'none', 'nat', ''):
            return None
        try:
            if re.match(r'^\d{4}-\d{2}-\d{2}$', s):
                return datetime.strptime(s, '%Y-%m-%d').date()
            for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S',
                        '%B %d, %Y', '%b %d, %Y', '%B %d %Y', '%b %d %Y',
                        '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%m-%d-%Y']:
                try:
                    return datetime.strptime(s, fmt).date()
                except Exception:
                    continue
            if hasattr(v, 'date') and not isinstance(v, str):
                return v.date()
        except Exception:
            pass
        return None

    def _compute_timeliness_followup(status, due_date_val, completion_date_val):
        today = datetime.now().date()
        due_date = _parse_date_val(due_date_val)
        completion_date = _parse_date_val(completion_date_val)
        status_norm = (str(status).strip() if status else '').lower()

        if status_norm == 'completed':
            if due_date is None or completion_date is None:
                return "On Time"
            if completion_date <= due_date:
                return "On Time"
            return "Late"

        if due_date is None:
            return "Not Yet Due"
        if due_date < today:
            return "Overdue"
        return "Not Yet Due"

    df['_Timeliness_Filter'] = df.apply(
        lambda r: _compute_timeliness_followup(
            r.get('Status', ''),
            r.get('Due Date', ''),
            r.get('Completion Date', '')
        ),
        axis=1
    )

    # ======================================================================
    # DETERMINE TARGET QUARTER/YEAR
    # ======================================================================
    target_quarter = None
    target_year = None

    if 'Quarter' in df.columns and 'Year' in df.columns:
        quarter_order = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}

        if selected_quarter != "All" and selected_year != "All":
            target_quarter = selected_quarter
            target_year = selected_year
        elif selected_year != "All":
            year_subset = df[df['Year'].astype(str) == str(selected_year)].copy()
            if year_subset.empty:
                st.info(f"No records found for year {selected_year}.")
                return
            year_subset['_qsort'] = year_subset['Quarter'].map(quarter_order).fillna(0)
            latest_row = year_subset.loc[year_subset['_qsort'].idxmax()]
            target_quarter = latest_row['Quarter']
            target_year = latest_row['Year']
        elif selected_quarter != "All":
            q_subset = df[df['Quarter'] == selected_quarter].copy()
            if q_subset.empty:
                st.info(f"No records found for {selected_quarter}.")
                return
            q_subset['_ysort'] = pd.to_numeric(q_subset['Year'], errors='coerce').fillna(0)
            latest_row = q_subset.loc[q_subset['_ysort'].idxmax()]
            target_quarter = latest_row['Quarter']
            target_year = latest_row['Year']
        else:
            df_tmp = df.copy()
            df_tmp['_qsort'] = (
                pd.to_numeric(df_tmp['Year'], errors='coerce').fillna(0).astype(int) * 10
                + df_tmp['Quarter'].map(quarter_order).fillna(0).astype(int)
            )
            latest_row = df_tmp.loc[df_tmp['_qsort'].idxmax()]
            target_quarter = latest_row['Quarter']
            target_year = latest_row['Year']

    # ======================================================================
    # PROGRESS STATUS / TIMELINESS / URGENCY / CRITICALITY SUMMARY
    # ======================================================================
    render_progress_status_summary(sheet_name, selected_quarter, selected_year)

    # White bar sits above the title
    st.markdown('<div class="filter-row">', unsafe_allow_html=True)

    # ======================================================================
    # HEADER
    # ======================================================================
    if target_quarter and target_year:
        st.markdown(f'<h3 class="progress-summary-title">📋 {target_quarter}, {target_year} - {program_name} Action Plan Summary Table</h3>', unsafe_allow_html=True)
    else:
        st.markdown(f'<h3 class="progress-summary-title">📋 {program_name} Action Plan Summary Table</h3>', unsafe_allow_html=True)

    # ======================================================================
    # FILTER ROW
    # ======================================================================

    col_filter0, col_filter_mat, col_filter1, col_filter2, col_filter3, col_filter_view = st.columns(6)

    with col_filter0:
        all_programs = sorted(df['Program'].unique().tolist()) if 'Program' in df.columns else []
        default_programs = ['Malaria'] if 'Malaria' in all_programs else all_programs[:1] if all_programs else []

        program_filter = st.multiselect(
            "Program",
            options=all_programs,
            default=default_programs,
            key="ap_program_filter"
        )

    with col_filter_mat:
        _mat_df = df
        if program_filter and 'Program' in _mat_df.columns:
            _mat_df = _mat_df[_mat_df['Program'].isin(program_filter)]
        if target_quarter and target_year and 'Quarter' in _mat_df.columns and 'Year' in _mat_df.columns:
            _mat_df = _mat_df[(_mat_df['Quarter'] == target_quarter)
                              & (_mat_df['Year'].astype(str) == str(target_year))]
        material_options = sorted(_mat_df['Material'].dropna().astype(str).unique().tolist()) \
            if 'Material' in _mat_df.columns else []
        # drop stale selections (e.g. after the program filter changed)
        if "ap_material_filter" in st.session_state:
            st.session_state["ap_material_filter"] = [
                m for m in st.session_state["ap_material_filter"] if m in material_options]
        material_filter = st.multiselect("Material", material_options, key="ap_material_filter",
                                         placeholder="All")

    with col_filter1:
        status_options = _sort_statuses_reverse(df['Status'].unique().tolist()) if 'Status' in df.columns else []
        status_filter = st.multiselect("Status", status_options, key="status_filter_dropdown_ap",
                                       placeholder="All")

    with col_filter2:
        all_responsible_bodies = []
        for body_str in df['Responsible Body'].dropna():
            bodies = [b.strip() for b in body_str.split(',') if b.strip()]
            all_responsible_bodies.extend(bodies)

        def get_organization(body):
            body = (body or '').strip()
            if body.startswith('EPSS_'):
                return 'EPSS'
            elif body.startswith('MOH_'):
                return 'MOH'
            elif body.startswith('MSH_'):
                return 'MSH_SCS'
            else:
                return 'Other'

        organization_groups = {}
        for body in set(all_responsible_bodies):
            org = get_organization(body)
            if org not in organization_groups:
                organization_groups[org] = []
            organization_groups[org].append(body)

        body_options = []
        for org in ['EPSS', 'MOH', 'MSH_SCS', 'Other']:
            if org in organization_groups and organization_groups[org]:
                body_options.append(org)

        body_filter = st.multiselect("Responsible Body", body_options, key="body_filter_dropdown",
                                     placeholder="All")

    with col_filter3:
        timeliness_options = ["On Time", "Late", "Overdue", "Not Yet Due"]
        timeliness_filter = st.multiselect(
            "Timeliness",
            timeliness_options,
            key="timeliness_filter_dropdown",
            placeholder="All"
        )

    with col_filter_view:
        _view_opts = ["Table", "Cards"]
        st.selectbox("Select View", _view_opts, key="followup_view_mode")

    st.markdown('</div>', unsafe_allow_html=True)

    # ======================================================================
    # APPLY FILTERS
    # ======================================================================
    filtered_df = df.copy()

    if program_filter:
        filtered_df = filtered_df[filtered_df['Program'].isin(program_filter)]

    if material_filter and 'Material' in filtered_df.columns:
        filtered_df = filtered_df[filtered_df['Material'].astype(str).isin(material_filter)]

    if status_filter and 'Status' in filtered_df.columns:
        filtered_df = filtered_df[filtered_df['Status'].isin(status_filter)]

    if body_filter and 'Responsible Body' in filtered_df.columns:
        def _row_matches_org(resp_str, org):
            parts = [b.strip() for b in str(resp_str).split(',') if b.strip()]
            for b in parts:
                if org == 'EPSS' and b.startswith('EPSS_'):
                    return True
                if org == 'MOH' and b.startswith('MOH_'):
                    return True
                if org == 'MSH_SCS' and b.startswith('MSH_'):
                    return True
                if org == 'Other' and not (b.startswith('EPSS_') or b.startswith('MOH_') or b.startswith('MSH_')):
                    return True
            return False

        filtered_df = filtered_df[filtered_df['Responsible Body'].apply(
            lambda x: any(_row_matches_org(x, _o) for _o in body_filter))]

    if timeliness_filter and '_Timeliness_Filter' in filtered_df.columns:
        filtered_df = filtered_df[filtered_df['_Timeliness_Filter'].isin(timeliness_filter)]

    if selected_status != "All" and 'Status' in filtered_df.columns:
        filtered_df = filtered_df[filtered_df['Status'] == selected_status]

    # ======================================================================
    # LOCK TO TARGET QUARTER/YEAR
    # ======================================================================
    if target_quarter and target_year and 'Quarter' in filtered_df.columns and 'Year' in filtered_df.columns:
        filtered_df = filtered_df[
            (filtered_df['Quarter'] == target_quarter)
            & (filtered_df['Year'].astype(str) == str(target_year))
        ]

    if filtered_df.empty:
        st.info(
            f"No records found for {target_quarter or 'the selected period'} "
            f"{target_year or ''} with the selected filters."
        )
        return

    filtered_df = filtered_df.sort_values('Material')

    total = len(filtered_df)
    completed = len(filtered_df[filtered_df['Status'] == 'Completed'])
    ongoing = len(filtered_df[filtered_df['Status'] == 'Ongoing'])
    partial = len(filtered_df[filtered_df['Status'] == 'Partially Completed'])
    pending = len(filtered_df[filtered_df['Status'] == 'Pending'])
    initiated = len(filtered_df[filtered_df['Status'] == 'Initiated'])

    not_completed = initiated + ongoing

    def status_badge_html(status, material):
        colors = {
            'Completed': '#28a745',
            'Ongoing': '#2e86c1',
            'Partially Completed': '#17a2b8',
            'Pending': '#ffc107',
            'Initiated': '#6f42c1'
        }
        color = colors.get(status, '#6c757d')
        return f'<span class="status-badge" style="background: {color}; color: white; padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: 600; cursor: pointer;" data-status="{status}" data-material="{material}">{status}</span>'

    display_df = filtered_df.copy()
    display_df['Status Display'] = display_df.apply(
        lambda row: status_badge_html(row.get('Status', 'Pending'), row.get('Material', '')),
        axis=1
    )

    # ======================================================================
    # CURRENT VALUES — LIVE (Current NMOS / Current PMOS / Current TMOS)
    # ======================================================================
    sheet_name_param = sheet_name if sheet_name != "All" else "All"
    subcategory_filter = st.session_state.get('selected_subcategory', 'All')
    df_filtered_current = get_filtered_data(sheet_name_param, subcategory_filter, _user_programs_key())

    current_lookup = {}
    if not df_filtered_current.empty:
        for _, row in df_filtered_current.iterrows():
            material = row.get('Material Description', '')
            if material:
                current_lookup[material] = {
                    'Current NMOS': row.get('NMOS', 'N/A'),
                    'Current TMOS': row.get('TMOS', 'N/A')
                }

    def get_current_value(material, key):
        if material in current_lookup:
            val = current_lookup[material].get(key, 'N/A')
            if pd.notna(val) and val != 'N/A':
                try:
                    return f"{float(val):.2f}"
                except:
                    return str(val)
            return 'N/A'
        return 'N/A'

    display_df['Current NMOS'] = display_df['Material'].apply(lambda x: get_current_value(x, 'Current NMOS'))
    display_df['Current TMOS'] = display_df['Material'].apply(lambda x: get_current_value(x, 'Current TMOS'))

    def _fmt_due(d):
        if d is None:
            return ''
        try:
            if isinstance(d, float) and pd.isna(d):
                return ''
        except Exception:
            pass
        s = str(d).strip()
        if not s or s.lower() in ('nan', 'none', 'nat'):
            return ''
        try:
            if re.match(r'^\d{4}-\d{2}-\d{2}$', s):
                return datetime.strptime(s, '%Y-%m-%d').strftime('%b %d, %Y')
            for fmt in ['%B %d, %Y', '%b %d, %Y', '%B %d %Y', '%b %d %Y',
                        '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%m-%d-%Y',
                        '%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S']:
                try:
                    return datetime.strptime(s, fmt).strftime('%b %d, %Y')
                except Exception:
                    continue
            if hasattr(d, 'strftime'):
                return d.strftime('%b %d, %Y')
        except Exception:
            pass
        return s

    if 'Due Date' in display_df.columns:
        display_df['Due Date'] = display_df['Due Date'].apply(_fmt_due)

    display_df['Timeliness'] = display_df.apply(
        lambda r: _compute_timeliness_followup(
            r.get('Status', ''),
            r.get('Due Date', ''),
            r.get('Completion Date', '')
        ),
        axis=1
    )

    display_df['Criticality'] = display_df.apply(
        lambda r: compute_criticality(
            r.get('Level of Urgency', ''), r.get('Timeliness', ''), r.get('Status', '')),
        axis=1
    )

    def calculate_current_pmos(row):
        tmos = row.get('Current TMOS', 'N/A')
        nmos = row.get('Current NMOS', 'N/A')

        if tmos == 'N/A' or nmos == 'N/A':
            return 'N/A'
        try:
            tmos_val = float(tmos)
            nmos_val = float(nmos)
            pmos_val = tmos_val - nmos_val
            return f"{pmos_val:.2f}"
        except:
            return 'N/A'

    display_df['Current PMOS'] = display_df.apply(calculate_current_pmos, axis=1)

    # ======================================================================
    # NMOS stays frozen — just format
    # ======================================================================
    if 'NMOS' in display_df.columns:
        display_df['NMOS'] = display_df['NMOS'].apply(
            lambda x: f"{float(x):.2f}" if pd.notna(x) and x != '' else "N/A"
        )
    else:
        display_df['NMOS'] = "N/A"

    if 'Purchase Order' not in display_df.columns:
        display_df['Purchase Order'] = ""
    if 'Order Quantity' not in display_df.columns:
        display_df['Order Quantity'] = ""

    display_df['Purchase Order'] = display_df['Purchase Order'].apply(
        lambda x: "" if pd.isna(x) or str(x).strip().lower() in ('nan', 'none') else str(x).strip()
    )
    display_df['Order Quantity'] = display_df['Order Quantity'].apply(
        lambda x: "" if pd.isna(x) or str(x).strip().lower() in ('nan', 'none') else str(x).strip()
    )

    # ======================================================================
    # COLUMN ORDER
    # ======================================================================
    cols_to_display = [
        'Material',
        'NMOS',
        'Purchase Order',
        'Order Quantity',
        'Identified Problem',
        'Action Point',
        'Responsible Body',
        'Due Date',
        'Level of Urgency',
        'Status Display',
        'Timeliness',
        'Criticality',
        'Current NMOS',
        'Current PMOS',
        'Current TMOS'
    ]
    cols_to_display = [c for c in cols_to_display if c in display_df.columns or c in ('Status Display', 'Timeliness', 'Criticality')]

    view_mode = st.session_state.get("followup_view_mode", "Table")

    if view_mode == "Table":
        html_table = '<div class="dataframe-container"><table class="styled-table" style="font-family: Times New Roman, Times, serif !important; font-size: 14px; width: 100%;"><thead><tr>'
        for col in cols_to_display:
            if col == 'Status Display':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 9%;">Status</th>'
            elif col == 'Timeliness':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 12%; text-align: center;">Timeliness</th>'
            elif col == 'Criticality':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 9%; text-align: center;">Criticality</th>'
            elif col == 'Material':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 12%;">Material</th>'
            elif col == 'NMOS':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 14px; width: 7%; text-align: center;">NMOS</th>'
            elif col == 'Purchase Order':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 14px; width: 8%; text-align: center;">Purchase Order</th>'
            elif col == 'Order Quantity':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 14px; width: 8%; text-align: center;">Order Quantity</th>'
            elif col == 'Identified Problem':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 18%;">Identified Problem</th>'
            elif col == 'Action Point':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 18%;">Action Point</th>'
            elif col == 'Responsible Body':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 11%;">Responsible Body</th>'
            elif col == 'Due Date':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 9%;">Due Date</th>'
            elif col == 'Level of Urgency':
                html_table += '<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px; width: 8%; text-align: center;">Level of Urgency</th>'
            elif col in ['Current NMOS', 'Current PMOS', 'Current TMOS']:
                html_table += f'<th style="font-family: Times New Roman, Times, serif !important; font-size: 13px; width: 7%; text-align: center;">{col}</th>'
            else:
                html_table += f'<th style="font-family: Times New Roman, Times, serif !important; font-size: 15px;">{col}</th>'
        html_table += '</tr></thead><tbody>'

        for _, row in display_df.iterrows():
            html_table += '<tr class="clickable-row" data-material="' + str(row.get('Material', '')) + '">'
            for col in cols_to_display:
                if col == 'Status Display':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; text-align: center;">{row[col]}</td>'
                elif col == 'Timeliness':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; text-align: center; white-space: nowrap;">{_timeliness_badge_html(row.get(col, ""))}</td>'
                elif col == 'Criticality':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; text-align: center; white-space: nowrap;">{_criticality_badge_html(row.get(col, ""))}</td>'
                elif col == 'Material':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; font-weight: 500;">{row.get(col, "")}</td>'
                elif col == 'NMOS':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; text-align: center;">{row.get(col, "N/A")}</td>'
                elif col in ['Purchase Order', 'Order Quantity']:
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; text-align: center;">{row.get(col, "")}</td>'
                elif col in ['Current NMOS', 'Current PMOS', 'Current TMOS']:
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; text-align: center;">{row.get(col, "N/A")}</td>'
                elif col == 'Identified Problem':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; min-width: 200px;">{row.get(col, "")}</td>'
                elif col == 'Action Point':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; min-width: 200px;">{row.get(col, "")}</td>'
                elif col == 'Due Date':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; text-align: center; white-space: nowrap;">{row.get(col, "")}</td>'
                elif col == 'Level of Urgency':
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px; text-align: center;">{_urgency_badge_html(row.get(col, "") or "")}</td>'
                else:
                    html_table += f'<td style="font-family: Times New Roman, Times, serif !important; font-size: 14px;">{row.get(col, "")}</td>'
            html_table += '</tr>'

        html_table += '</tbody></table></div>'
        st.markdown(html_table, unsafe_allow_html=True)

    else:
        _cards = []
        for _, row in display_df.iterrows():
            status = row.get('Status', 'Pending') or 'Pending'
            _urg = row.get('Level of Urgency', '') or ''
            _cards.append(_stock_style_card_html(
                title=row.get('Material', ''),
                badge_html=_sc_badge(status, _SUMMARY_STATUS_COLORS.get(status, '#6c757d')),
                metrics=[('NMOS', row.get('NMOS', 'N/A')),
                         ('Purchase Order', row.get('Purchase Order', '')),
                         ('Order Qty', row.get('Order Quantity', '')),
                         ('Current NMOS', row.get('Current NMOS', 'N/A')),
                         ('Current PMOS', row.get('Current PMOS', 'N/A')),
                         ('Current TMOS', row.get('Current TMOS', 'N/A'))],
                problem=row.get('Identified Problem', ''),
                action=row.get('Action Point', ''),
                chips=[('👤', 'Responsible', row.get('Responsible Body', '')),
                       ('📅', 'Due', row.get('Due Date', '')),
                       ('🚦', 'Urgency', _urg),
                       ('⏱️', 'Timeliness', row.get('Timeliness', ''))],
            ))
        _render_stock_style_cards(_cards)

    if 'Level of Urgency' not in display_df.columns:
        display_df['Level of Urgency'] = ''

    # --- Downloads side by side: Excel (smart, all columns) | Expert Action Plan PPT | Update Action Plan PPT ---
    _dl_excel_col, _dl_expert_col, _dl_update_col = st.columns(3)
    _ppt_title = ", ".join(program_filter) if program_filter else "All Programs"
    _ppt_stamp = datetime.now().strftime('%Y%m%d')
    _ppt_mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

    with _dl_excel_col:
        try:
            _xl_period = f"{target_quarter} {target_year}" if (target_quarter and target_year) else ""
            st.download_button(
                label="📥 Download AP Dashboard (Excel)",
                data=build_followup_xlsx(display_df, _ppt_title, _xl_period),
                file_name=f"action_plan_follow_up_{sheet_name}_{_ppt_stamp}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width='stretch',
                key="dl_followup_xlsx"
            )
        except Exception as _xl_err:
            st.caption(f"Excel export unavailable: {_xl_err}")

    try:
        if not _ensure_pptx():
            raise ImportError("python-pptx")
        with _dl_expert_col:
            st.download_button(
                label="📥 Download Expert Action Plan (PowerPoint)",
                data=build_action_plan_pptx(display_df, _ppt_title,
                                            col_spec=_PPT_EXPERT_PLAN_COLS,
                                            deck_title="Expert Action Plan",
                                            urgency_row_color=True),
                file_name=f"expert_action_plan_{sheet_name}_{_ppt_stamp}.pptx",
                mime=_ppt_mime,
                width='stretch',
                key="dl_expert_action_plan_pptx"
            )
        with _dl_update_col:
            st.download_button(
                label="📥 Download Update Action Plan (PowerPoint)",
                data=build_action_plan_pptx(display_df, _ppt_title,
                                            deck_title="Update Action Plan",
                                            timeliness_cell_color=True),
                file_name=f"update_action_plan_{sheet_name}_{_ppt_stamp}.pptx",
                mime=_ppt_mime,
                width='stretch',
                key="dl_update_action_plan_pptx"
            )
    except ImportError:
        st.caption("PowerPoint export needs the `python-pptx` package (pip install python-pptx).")

    st.markdown("---")

    # ======================================================================
    # STATUS + TIMELINESS DISTRIBUTION
    # ======================================================================
    selected_program_names = program_filter if program_filter else ["All Programs"]
    program_title = ", ".join(selected_program_names)

    st.markdown(f'<h3 class="progress-summary-title">📊 {program_title} Action Plan Status and Timeliness Distribution</h3>', unsafe_allow_html=True)

    status_labels = ['Pending', 'Not Completed', 'Partially Completed', 'Completed']
    status_values = [pending, not_completed, partial, completed]
    status_colors_pie = ['#ffc107', '#2e86c1', '#17a2b8', '#28a745']

    timeliness_series = display_df.get('Timeliness', pd.Series([], dtype=str))
    timeliness_order = ['On Time', 'Late', 'Overdue', 'Not Yet Due']
    timeliness_colors_map = {
        'On Time':     '#28a745',
        'Late':        '#fcc419',
        'Overdue':     '#dc3545',
        'Not Yet Due': '#2e86c1',
    }
    timeliness_values = [int((timeliness_series == lbl).sum()) for lbl in timeliness_order]
    timeliness_pairs = [(lbl, val) for lbl, val in zip(timeliness_order, timeliness_values) if val > 0]

    _total_status = sum(status_values)
    status_text_labels = []
    for _lbl, _val in zip(status_labels, status_values):
        _pct = (_val / _total_status * 100) if _total_status > 0 else 0
        status_text_labels.append(f"{_pct:.0f}% ({_val})")

    col_left, col_right = st.columns(2)

    with col_left:
        fig_pie = go.Figure(data=[go.Pie(
            labels=status_labels,
            values=status_values,
            hole=0.3,
            marker=dict(colors=status_colors_pie),
            text=status_text_labels,
            textinfo='text',
            textposition='inside',
            insidetextorientation='horizontal',
            textfont=dict(size=13, color='white', family='Times New Roman, Times, serif'),
            hoverinfo='label+value+percent',
            hovertemplate='<b>%{label}</b><br>Count: %{value}<br>Percentage: %{percent}<extra></extra>'
        )])
        fig_pie.update_layout(
            title=dict(
                text=f"Status Distribution — Total: {total}",
                font=dict(size=14, color='#1a5276', family='Times New Roman, Times, serif')
            ),
            height=420,
            font=dict(family='Times New Roman, Times, serif'),
            plot_bgcolor='white',
            paper_bgcolor='white',
            legend=dict(
                orientation='h',
                yanchor='top',
                y=-0.05,
                xanchor='center',
                x=0.5,
                font=dict(size=12, family='Times New Roman, Times, serif')
            ),
            margin=dict(l=40, r=40, t=60, b=90)
        )
        st.plotly_chart(
            fig_pie,
            width='stretch',
            config={'displayModeBar': 'hover'},
            key="ap_status_pie_followup"
        )

    with col_right:
        if timeliness_pairs:
            t_labels = [p[0] for p in timeliness_pairs]
            t_values = [p[1] for p in timeliness_pairs]
            t_colors = [timeliness_colors_map.get(lbl, '#6c757d') for lbl in t_labels]

            t_total = sum(t_values)
            t_text_labels = [
                f"{(v / t_total * 100):.0f}% ({v})" if t_total > 0 else f"0% ({v})"
                for v in t_values
            ]

            fig_t = go.Figure(data=[go.Pie(
                labels=t_labels,
                values=t_values,
                hole=0.3,
                marker=dict(colors=t_colors),
                text=t_text_labels,
                textinfo='text',
                textposition='inside',
                insidetextorientation='horizontal',
                textfont=dict(size=13, color='white', family='Times New Roman, Times, serif'),
                hoverinfo='label+value+percent',
                hovertemplate='<b>%{label}</b><br>Count: %{value}<br>Percentage: %{percent}<extra></extra>'
            )])
            fig_t.update_layout(
                title=dict(
                    text=f"Timeliness Distribution — Total: {t_total}",
                    font=dict(size=14, color='#1a5276', family='Times New Roman, Times, serif')
                ),
                height=420,
                font=dict(family='Times New Roman, Times, serif'),
                plot_bgcolor='white',
                paper_bgcolor='white',
                legend=dict(
                    orientation='h',
                    yanchor='top',
                    y=-0.05,
                    xanchor='center',
                    x=0.5,
                    font=dict(size=12, family='Times New Roman, Times, serif')
                ),
                margin=dict(l=40, r=40, t=60, b=90)
            )
            st.plotly_chart(
                fig_t,
                width='stretch',
                config={'displayModeBar': 'hover'},
                key="ap_timeliness_pie_followup"
            )
        else:
            st.markdown(
                '<div style="text-align:center; color:#888; padding:180px 0; '
                'font-family: Times New Roman, Times, serif; font-size: 14px;">'
                'No timeliness data available for this selection.</div>',
                unsafe_allow_html=True
            )

    st.markdown("---")

    # ======================================================================
    # BAR CHARTS — Program & Organization - GRID LINES REMOVED
    # ======================================================================
    st.markdown(f'<h3 class="progress-summary-title">📊 {program_title} Action Points by Program and Organization</h3>', unsafe_allow_html=True)

    col_bar1, col_bar2 = st.columns(2)

    with col_bar1:
        if 'Program' in filtered_df.columns:
            program_breakdown = filtered_df['Program'].value_counts().reset_index()
            program_breakdown.columns = ['Program', 'Count']
            program_breakdown['Percentage'] = (program_breakdown['Count'] / total * 100).round(1)

            if not program_breakdown.empty:
                program_breakdown = program_breakdown.sort_values('Count', ascending=False)

                fig_prog_bar = go.Figure()

                colors = ['#1a5276', '#2e86c1', '#4dabf7', '#1f77b4', '#9467bd', '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf']

                prog_tip_labels = [
                    f"{pct:.0f}% ({cnt})"
                    for pct, cnt in zip(program_breakdown['Percentage'], program_breakdown['Count'])
                ]

                fig_prog_bar.add_trace(go.Bar(
                    x=program_breakdown['Program'],
                    y=program_breakdown['Percentage'],
                    marker_color=colors[:len(program_breakdown)],
                    text=prog_tip_labels,
                    textposition='outside',
                    textfont=dict(size=11, color='#1a5276', family='Times New Roman, Times, serif', weight='bold'),
                    hovertemplate='<b>%{x}</b><br>Percentage: %{y:.1f}%<br>Count: %{customdata}<extra></extra>',
                    customdata=program_breakdown['Count'],
                    width=0.6,
                    cliponaxis=False
                ))

                fig_prog_bar.update_layout(
                    title=dict(
                        text="Action Points by Program",
                        font=dict(size=14, color='#1a5276', family='Times New Roman, Times, serif')
                    ),
                    xaxis_title=dict(text="Program", font=dict(size=12, family='Times New Roman, Times, serif')),
                    yaxis_title=dict(text="Percentage of Total (%)", font=dict(size=12, family='Times New Roman, Times, serif')),
                    height=400,
                    xaxis=dict(
                        tickfont=dict(size=11, family='Times New Roman, Times, serif'),
                        showgrid=False,
                        showline=True,
                        linecolor='#333',
                        linewidth=1.5
                    ),
                    yaxis=dict(
                        tickfont=dict(size=11, family='Times New Roman, Times, serif'),
                        showgrid=False, # GRID REMOVED
                        showline=True,
                        linecolor='#333',
                        linewidth=1.5,
                        range=[0, max(60, program_breakdown['Percentage'].max() + 15)] if not program_breakdown.empty else [0, 100],
                        tickformat='.0f',
                        ticksuffix='%'
                    ),
                    plot_bgcolor='white',
                    margin=dict(l=50, r=30, t=60, b=80),
                    font=dict(family='Times New Roman, Times, serif')
                )

                st.plotly_chart(
                    fig_prog_bar,
                    width='stretch',
                    config={'displayModeBar': 'hover'}
                )
            else:
                st.info("No program data available.")
        else:
            st.info("No program data available.")

    with col_bar2:
        all_bodies = []
        for body_str in filtered_df['Responsible Body'].dropna():
            bodies = [b.strip() for b in body_str.split(',') if b.strip()]
            all_bodies.extend(bodies)

        if all_bodies:
            def get_organization(body):
                body = (body or '').strip()
                if body.startswith('EPSS_'):
                    return 'EPSS'
                elif body.startswith('MOH_'):
                    return 'MOH'
                elif body.startswith('MSH_'):
                    return 'MSH_SCS'
                else:
                    return 'Other'

            org_counts = {}
            for body_str in filtered_df['Responsible Body'].dropna():
                bodies = [b.strip() for b in body_str.split(',') if b.strip()]
                seen_orgs = set()
                for body in bodies:
                    org = get_organization(body)
                    seen_orgs.add(org)
                for org in seen_orgs:
                    org_counts[org] = org_counts.get(org, 0) + 1

            org_df = pd.DataFrame(list(org_counts.items()), columns=['Organization', 'Count'])
            org_df['Percentage'] = (org_df['Count'] / total * 100).round(1)
            org_df = org_df.sort_values('Count', ascending=False)

            fig_org_bar = go.Figure()

            colors = ['#1a5276', '#2e86c1', '#4dabf7', '#d62728']

            org_tip_labels = [
                f"{pct:.0f}% ({cnt})"
                for pct, cnt in zip(org_df['Percentage'], org_df['Count'])
            ]

            fig_org_bar.add_trace(go.Bar(
                x=org_df['Organization'],
                y=org_df['Percentage'],
                marker_color=colors[:len(org_df)],
                text=org_tip_labels,
                textposition='outside',
                textfont=dict(size=11, color='#1a5276', family='Times New Roman, Times, serif', weight='bold'),
                hovertemplate='<b>%{x}</b><br>Percentage: %{y:.1f}%<br>Count: %{customdata}<extra></extra>',
                customdata=org_df['Count'],
                width=0.6,
                cliponaxis=False
            ))

            fig_org_bar.update_layout(
                title=dict(
                    text="Action Points by Organization",
                    font=dict(size=14, color='#1a5276', family='Times New Roman, Times, serif')
                ),
                xaxis_title=dict(text="Organization", font=dict(size=12, family='Times New Roman, Times, serif')),
                yaxis_title=dict(text="Percentage of Total (%)", font=dict(size=12, family='Times New Roman, Times, serif')),
                height=400,
                xaxis=dict(
                    tickfont=dict(size=12, family='Times New Roman, Times, serif'),
                    showgrid=False,
                    showline=True,
                    linecolor='#333',
                    linewidth=1.5
                ),
                yaxis=dict(
                    tickfont=dict(size=11, family='Times New Roman, Times, serif'),
                    showgrid=False, # GRID REMOVED
                    showline=True,
                    linecolor='#333',
                    linewidth=1.5,
                    range=[0, max(60, org_df['Percentage'].max() + 15)] if not org_df.empty else [0, 100],
                    tickformat='.0f',
                    ticksuffix='%'
                ),
                plot_bgcolor='white',
                margin=dict(l=50, r=30, t=60, b=80),
                font=dict(family='Times New Roman, Times, serif')
            )

            st.plotly_chart(
                fig_org_bar,
                width='stretch',
                config={'displayModeBar': 'hover'}
            )
        else:
            st.info("No responsible body data available.")

    st.markdown("---")

    # ======================================================================
    # ORG PIE CARDS
    # ======================================================================
    all_bodies = []
    for body_str in filtered_df['Responsible Body'].dropna():
        bodies = [b.strip() for b in body_str.split(',') if b.strip()]
        all_bodies.extend(bodies)

    def _org_of(body):
        body = (body or '').strip()
        if body.startswith('EPSS_'):
            return 'EPSS'
        elif body.startswith('MOH_'):
            return 'MOH'
        elif body.startswith('MSH_'):
            return 'MSH_SCS'
        return 'Other'

    def _compute_org_status_counts(org_name):
        completed_c = 0
        not_completed_c = 0
        pending_c = 0
        for _, row in filtered_df.iterrows():
            responsible = row.get('Responsible Body', '')
            parts = [b.strip() for b in str(responsible).split(',') if b.strip()]
            if any(_org_of(b) == org_name for b in parts):
                status = row.get('Status', 'Pending')
                if status == 'Completed':
                    completed_c += 1
                elif status in ('Initiated', 'Ongoing', 'Partially Completed'):
                    not_completed_c += 1
                elif status == 'Pending':
                    pending_c += 1
        return completed_c, not_completed_c, pending_c

    org_defs = [
        ('EPSS',    'EPSS'),
        ('MOH',     'MOH'),
        ('MSH_SCS', 'MSH_SCS'),
    ]

    org_has_data = any(_org_of(b) in ('EPSS', 'MOH', 'MSH_SCS') for b in all_bodies)

    if org_has_data:
        orgs_with_data = []
        for org_name, org_key in org_defs:
            completed_o, not_completed_o, pending_o = _compute_org_status_counts(org_key)
            total_o = completed_o + not_completed_o + pending_o
            if total_o > 0:
                orgs_with_data.append({
                    'org_name': org_name,
                    'org_key': org_key,
                    'completed': completed_o,
                    'not_completed': not_completed_o,
                    'pending': pending_o,
                    'total': total_o,
                })

        if orgs_with_data:
            st.markdown(f'<h3 class="progress-summary-title">🥧 {program_title} Organization Action Plan Status Distribution</h3>', unsafe_allow_html=True)
            pie_cols = st.columns(len(orgs_with_data))

            pie_colors = ['#28a745', '#2e86c1', '#ffc107']

            for col, od in zip(pie_cols, orgs_with_data):
                org_name = od['org_name']
                completed_o = od['completed']
                not_completed_o = od['not_completed']
                pending_o = od['pending']
                total_o = od['total']

                with col:
                    org_labels = ['Completed', 'Not Completed', 'Pending']
                    org_values = [completed_o, not_completed_o, pending_o]
                    org_text_labels = [
                        f"{(v/total_o*100):.0f}% ({v})" for v in org_values
                    ]

                    fig_org_pie = go.Figure(data=[go.Pie(
                        labels=org_labels,
                        values=org_values,
                        hole=0.3,
                        marker=dict(colors=pie_colors),
                        text=org_text_labels,
                        textinfo='text',
                        textposition='inside',
                        insidetextorientation='horizontal',
                        textfont=dict(size=12, color='white', family='Times New Roman, Times, serif'),
                        hovertemplate='<b>%{label}</b><br>Count: %{value}<br>Percentage: %{percent}<extra></extra>'
                    )])
                    fig_org_pie.update_layout(
                        title=dict(
                            text=f"{org_name} — Total: {total_o}",
                            font=dict(size=14, color='#1a5276', family='Times New Roman, Times, serif')
                        ),
                        height=420,
                        font=dict(family='Times New Roman, Times, serif'),
                        plot_bgcolor='white',
                        paper_bgcolor='white',
                        legend=dict(
                            orientation='h',
                            yanchor='top',
                            y=-0.05,
                            xanchor='center',
                            x=0.5,
                            font=dict(size=11, family='Times New Roman, Times, serif')
                        ),
                        margin=dict(l=20, r=20, t=50, b=80)
                    )
                    st.plotly_chart(
                        fig_org_pie,
                        width='stretch',
                        config={'displayModeBar': 'hover'},
                        key=f"org_pie_{org_name}"
                    )

        st.markdown("---")

    epss_body_set = sorted({b for b in all_bodies if _org_of(b) == 'EPSS'})
    epss_total = sum(
        1 for body_str in filtered_df['Responsible Body'].dropna()
        if any(_org_of(b.strip()) == 'EPSS' for b in body_str.split(',') if b.strip())
    )

    if epss_total > 0 and all_bodies:
        st.markdown("### 📊 EPSS Detailed Breakdown")

        epss_detail_data = []
        for body in epss_body_set:
            body_count = len([b for b in all_bodies if b == body])
            if body_count > 0:
                body_status_counts = {}
                for _, row in filtered_df.iterrows():
                    responsible = row.get('Responsible Body', '')
                    if body in [b.strip() for b in responsible.split(',') if b.strip()]:
                        status = row.get('Status', 'Pending')
                        body_status_counts[status] = body_status_counts.get(status, 0) + 1

                completed_body = body_status_counts.get('Completed', 0)
                not_completed_body = body_status_counts.get('Initiated', 0) + body_status_counts.get('Ongoing', 0) + body_status_counts.get('Partially Completed', 0)
                pending_body = body_status_counts.get('Pending', 0)

                epss_detail_data.append({
                    'Body': body,
                    'Total': body_count,
                    'Completed': completed_body,
                    'Completed %': (completed_body / body_count * 100) if body_count > 0 else 0,
                    'Not Completed': not_completed_body,
                    'Not Completed %': (not_completed_body / body_count * 100) if body_count > 0 else 0,
                    'Pending': pending_body,
                    'Pending %': (pending_body / body_count * 100) if body_count > 0 else 0
                })

        if epss_detail_data:
            epss_detail_df = pd.DataFrame(epss_detail_data)
            _TNR = 'Times New Roman, Times, serif'

            # ---- controls
            _ec1, _ec2 = st.columns(2)
            with _ec1:
                _epss_sort = st.selectbox(
                    "Sort bodies by",
                    ["Most action points", "Lowest completion rate", "Highest completion rate", "Most pending", "Name (A-Z)"],
                    key="epss_breakdown_sort")
            with _ec2:
                _epss_metric = st.radio("Show as", ["Percentage", "Count"], horizontal=True,
                                        key="epss_breakdown_metric")

            _sorters = {
                "Most action points":      (['Total', 'Body'], [False, True]),
                "Lowest completion rate":  (['Completed %', 'Total'], [True, False]),
                "Highest completion rate": (['Completed %', 'Total'], [False, False]),
                "Most pending":            (['Pending', 'Total'], [False, False]),
                "Name (A-Z)":              (['Body'], [True]),
            }
            _sk, _sa = _sorters[_epss_sort]
            epss_detail_df = epss_detail_df.sort_values(_sk, ascending=_sa).reset_index(drop=True)

            # ---- auto insight line
            _t_all = int(epss_detail_df['Total'].sum())
            _c_all = int(epss_detail_df['Completed'].sum())
            _p_all = int(epss_detail_df['Pending'].sum())
            _rate_all = (_c_all / _t_all * 100) if _t_all else 0
            _worst = epss_detail_df.sort_values(['Completed %', 'Total'], ascending=[True, False]).iloc[0]
            _best = epss_detail_df.sort_values(['Completed %', 'Total'], ascending=[False, False]).iloc[0]
            _most_pend = epss_detail_df.sort_values(['Pending', 'Total'], ascending=[False, False]).iloc[0]
            _insight = (
                f"<b>{_t_all}</b> EPSS action points across <b>{len(epss_detail_df)}</b> bodies &nbsp;|&nbsp; "
                f"overall completion <b style='color:#28a745;'>{_rate_all:.0f}%</b> ({_c_all}/{_t_all}) &nbsp;|&nbsp; "
                f"pending <b style='color:#b8860b;'>{_p_all}</b>"
            )
            _detail = []
            if len(epss_detail_df) > 1:
                _detail.append(f"🏆 Best: <b>{_html.escape(str(_best['Body']))}</b> ({_best['Completed %']:.0f}% completed)")
                _detail.append(f"⚠️ Needs attention: <b>{_html.escape(str(_worst['Body']))}</b> ({_worst['Completed %']:.0f}% completed)")
            if _most_pend['Pending'] > 0:
                _detail.append(f"⏳ Most pending: <b>{_html.escape(str(_most_pend['Body']))}</b> ({int(_most_pend['Pending'])})")
            st.markdown(
                f"<div style=\"background:#eaf2f8;border-left:5px solid #2e86c1;border-radius:8px;padding:10px 14px;"
                f"font-family:{_TNR};font-size:14px;margin-bottom:8px;\">{_insight}"
                + ("<br>" + " &nbsp;|&nbsp; ".join(_detail) if _detail else "") + "</div>",
                unsafe_allow_html=True)

            # ---- chart: horizontal stacked bars, labelled only where there is something to show
            _as_pct = (_epss_metric == "Percentage")
            _cats = [f"{b}  (n={t})" for b, t in zip(epss_detail_df['Body'], epss_detail_df['Total'])]
            statuses = ['Completed', 'Not Completed', 'Pending']
            status_colors_bar = {'Completed': '#28a745', 'Not Completed': '#2e86c1', 'Pending': '#ffc107'}
            label_colors = {'Completed': 'white', 'Not Completed': 'white', 'Pending': '#333'}

            fig_epss = go.Figure()
            for status in statuses:
                _cnt = epss_detail_df[status]
                _pct = epss_detail_df[f'{status} %']
                _vals = _pct if _as_pct else _cnt
                _txt = [
                    ("" if c == 0 else (f"{p:.0f}% ({c})" if _as_pct else f"{c}"))
                    for p, c in zip(_pct, _cnt)
                ]
                fig_epss.add_trace(go.Bar(
                    name=status,
                    y=_cats,
                    x=_vals,
                    orientation='h',
                    marker_color=status_colors_bar[status],
                    text=_txt,
                    textposition='inside',
                    insidetextanchor='middle',
                    textfont=dict(size=12, color=label_colors[status], family=_TNR),
                    customdata=list(zip(_cnt, _pct)),
                    hovertemplate='<b>%{y}</b><br>' + status + ': %{customdata[0]} (%{customdata[1]:.1f}%)<extra></extra>',
                ))

            fig_epss.update_layout(
                title=dict(text="EPSS Detailed Breakdown by Body",
                           font=dict(size=16, color='#1a5276', family=_TNR)),
                barmode='stack',
                height=max(280, 62 * len(_cats) + 140),
                legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='center', x=0.5,
                            font=dict(size=12, family=_TNR)),
                xaxis=dict(
                    title=dict(text="Percentage of action points" if _as_pct else "Number of action points",
                               font=dict(size=13, family=_TNR)),
                    tickfont=dict(size=11, family=_TNR),
                    showgrid=False, showline=True, linecolor='#333', linewidth=1.5,
                    **(dict(range=[0, 100], ticksuffix='%', tickformat='.0f') if _as_pct else dict(rangemode='tozero', dtick=1 if int(epss_detail_df['Total'].max()) <= 10 else None)),
                ),
                yaxis=dict(autorange='reversed', tickfont=dict(size=12, family=_TNR),
                           showline=True, linecolor='#333', linewidth=1.5),
                plot_bgcolor='white',
                margin=dict(l=20, r=30, t=80, b=50),
                font=dict(family=_TNR),
            )
            st.plotly_chart(fig_epss, width='stretch', config={'displayModeBar': 'hover'},
                            key="epss_breakdown_chart")

            # ---- table: progress bars, sortable, same order as the chart
            st.markdown("#### EPSS Summary Table")
            epss_display = epss_detail_df[['Body', 'Total', 'Completed', 'Completed %', 'Not Completed',
                                           'Not Completed %', 'Pending', 'Pending %']].copy()
            for _pc in ('Completed %', 'Not Completed %', 'Pending %'):
                epss_display[_pc] = epss_display[_pc].round(1)
            try:
                _pcfg = lambda label: st.column_config.ProgressColumn(label, min_value=0, max_value=100, format="%.0f%%")
                st.dataframe(
                    epss_display, width='stretch', hide_index=True,
                    column_config={
                        'Completed %': _pcfg("Completed %"),
                        'Not Completed %': _pcfg("Not Completed %"),
                        'Pending %': _pcfg("Pending %"),
                    })
            except Exception:
                st.dataframe(epss_display, width='stretch', hide_index=True)

            st.markdown("---")

    if all_bodies:
        combined_data = []

        def _org_summary(org_key):
            total_count = 0
            completed_c = 0
            not_completed_c = 0
            pending_c = 0
            for _, row in filtered_df.iterrows():
                responsible = row.get('Responsible Body', '')
                parts = [b.strip() for b in str(responsible).split(',') if b.strip()]
                if any(_org_of(b) == org_key for b in parts):
                    total_count += 1
                    status = row.get('Status', 'Pending')
                    if status == 'Completed':
                        completed_c += 1
                    elif status in ('Initiated', 'Ongoing', 'Partially Completed'):
                        not_completed_c += 1
                    elif status == 'Pending':
                        pending_c += 1
            return total_count, completed_c, not_completed_c, pending_c

        for org_key, org_label in [('EPSS', 'EPSS'), ('MOH', 'MOH'), ('MSH_SCS', 'MSH_SCS'), ('Other', 'Other')]:
            t, c, nc, p = _org_summary(org_key)
            if t > 0:
                combined_data.append({
                    'Organization': org_label,
                    'Total': t,
                    'Completed': c,
                    'Completed %': round(c / t * 100, 1),
                    'Not Completed': nc,
                    'Not Completed %': round(nc / t * 100, 1),
                    'Pending': p,
                    'Pending %': round(p / t * 100, 1)
                })

        if combined_data:
            st.markdown("### 📊 Organization Breakdown Summary Table")
            combined_df = pd.DataFrame(combined_data)
            combined_df = combined_df.sort_values('Organization')
            st.dataframe(combined_df, width='stretch', hide_index=True)
    else:
        st.info("No responsible body data available.")

    st.markdown("---")

    # ======================================================================
    # MULTI-PROGRAM MULTI-SHEET XLSX EXPORT
    # ======================================================================
    st.markdown("### 📥 Download Action Plan by Program (Multi-Sheet XLSX)")

    SHEET_NAME_MAP = {
        "Malaria":          "Malaria",
        "HIV":              "HIV",
        "OI and Hepatitis": "OIs and Hepatitis",
        "TB":               "TB",
    }

    EXPORT_COLUMNS = [
        'Material', 'NMOS', 'Purchase Order', 'Order Quantity',
        'Identified Problem', 'Action Point', 'Responsible Body', 'Due Date', 'Level of Urgency'
    ]

    FONT_FAMILY = 'Times New Roman'

    def _safe_cell(v):
        if v is None:
            return ''
        try:
            if isinstance(v, float) and pd.isna(v):
                return ''
        except Exception:
            pass
        s = str(v).strip()
        if s.lower() in ('nan', 'none', 'nat'):
            return ''
        return v

    def _clean_numeric_string(v):
        if v is None or v == '':
            return ''
        try:
            if isinstance(v, (int, float)) and not (isinstance(v, float) and pd.isna(v)):
                return v
        except Exception:
            pass
        s = str(v).strip()
        if s == '' or s.lower() in ('nan', 'none', 'nat', 'n/a'):
            return ''
        try:
            f = float(s.replace(',', ''))
            if f.is_integer():
                return int(f)
            return f
        except Exception:
            return s

    def _coerce_to_int_for_cell(v):
        if v is None:
            return None
        if isinstance(v, bool):
            return None
        if isinstance(v, int):
            return v
        if isinstance(v, float):
            try:
                if pd.isna(v):
                    return None
                return int(round(v))
            except Exception:
                return None
        s = str(v).strip()
        if s == '' or s.lower() in ('nan', 'none', 'nat', 'n/a', '-'):
            return None
        cleaned = re.sub(r'[,\s\u00A0]+', '', s)
        if not re.fullmatch(r'-?\d+(\.\d+)?', cleaned):
            return None
        try:
            return int(round(float(cleaned)))
        except Exception:
            return None

    def _to_ordinal_quarter(q):
        try:
            n = int(str(q).strip().upper().replace('Q', ''))
        except Exception:
            return str(q)
        suffix_map = {1: 'st', 2: 'nd', 3: 'rd', 4: 'th'}
        return f"{n}{suffix_map.get(n, 'th')} Q"

    def _build_program_export_df(program_key):
        try:
            prog_records = load_expert_plan_records(
                program_key,
                selected_quarter if selected_quarter != "All" else None,
                selected_year if selected_year != "All" else None
            )
        except Exception:
            prog_records = None

        if not prog_records:
            return pd.DataFrame(columns=EXPORT_COLUMNS)

        try:
            p_df = pd.DataFrame(prog_records)
        except Exception:
            return pd.DataFrame(columns=EXPORT_COLUMNS)

        if p_df.empty:
            return pd.DataFrame(columns=EXPORT_COLUMNS)

        if 'Quarter' in p_df.columns and 'Year' in p_df.columns:
            q_order = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}
            p_df['_qsort'] = (
                pd.to_numeric(p_df['Year'], errors='coerce').fillna(0).astype(int) * 10
                + p_df['Quarter'].map(q_order).fillna(0).astype(int)
            )
            latest_key = p_df['_qsort'].max()
            p_df = p_df[p_df['_qsort'] == latest_key].drop(columns=['_qsort'])

        if p_df.empty:
            return pd.DataFrame(columns=EXPORT_COLUMNS)

        if 'Material' in p_df.columns:
            p_df = p_df.sort_values('Material')

        export = pd.DataFrame()
        for col in EXPORT_COLUMNS:
            if col == 'Due Date':
                export['Due Date'] = (
                    p_df['Due Date'].apply(_fmt_due) if 'Due Date' in p_df.columns else ''
                )
            elif col == 'NMOS':
                if 'NMOS' in p_df.columns:
                    export['NMOS'] = p_df['NMOS'].apply(_clean_numeric_string)
                else:
                    export['NMOS'] = ''
            elif col == 'Order Quantity':
                if 'Order Quantity' in p_df.columns:
                    export['Order Quantity'] = p_df['Order Quantity']
                else:
                    export['Order Quantity'] = ''
            else:
                if col in p_df.columns:
                    export[col] = p_df[col].apply(_safe_cell)
                else:
                    export[col] = ''

        if 'Material' in export.columns:
            export = export[export['Material'].astype(str).str.strip() != '']

        export = export.reset_index(drop=True)
        return export

    def _write_beautiful_sheet(writer, df_to_write, sheet_name, program_label, quarter_label):
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter

        wb = writer.book
        ws = wb.create_sheet(title=sheet_name)

        n_cols = max(len(EXPORT_COLUMNS), 1)

        title_text = f"{quarter_label} {program_label} Medicines Action Plan"

        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=n_cols)
        title_cell = ws.cell(row=1, column=1)
        title_cell.value = title_text
        title_cell.font = Font(name=FONT_FAMILY, size=12, bold=True, color='FFFFFF')
        title_cell.fill = PatternFill(start_color='1A5276', end_color='1A5276', fill_type='solid')
        title_cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=False)
        ws.row_dimensions[1].height = 28

        thin = Side(border_style='thin', color='BFBFBF')
        medium = Side(border_style='medium', color='1A5276')
        for c in range(1, n_cols + 1):
            cell = ws.cell(row=1, column=c)
            cell.border = Border(
                left=medium if c == 1 else thin,
                right=medium if c == n_cols else thin,
                top=medium, bottom=medium
            )

        header_row_idx = 3
        header_font = Font(name=FONT_FAMILY, size=12, bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='2E86C1', end_color='2E86C1', fill_type='solid')
        header_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
        header_border = Border(left=thin, right=thin, top=thin, bottom=thin)

        for c_idx, col_name in enumerate(EXPORT_COLUMNS, start=1):
            cell = ws.cell(row=header_row_idx, column=c_idx)
            cell.value = str(col_name)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            cell.border = header_border
        ws.row_dimensions[header_row_idx].height = 26

        band_fill_even = PatternFill(start_color='F2F7FC', end_color='F2F7FC', fill_type='solid')
        body_font = Font(name=FONT_FAMILY, size=12, color='222222')
        body_border = Border(left=thin, right=thin, top=thin, bottom=thin)

        red_font    = Font(name=FONT_FAMILY, size=12, color='C0392B', bold=True)
        orange_font = Font(name=FONT_FAMILY, size=12, color='D35400', bold=True)
        blue_font   = Font(name=FONT_FAMILY, size=12, color='1F618D', bold=True)
        purple_font = Font(name=FONT_FAMILY, size=12, color='6F42C1', bold=True)
        yellow_font = Font(name=FONT_FAMILY, size=12, color='B7950B', bold=True)

        wrap_cols = {'Material', 'Identified Problem', 'Action Point', 'Responsible Body'}
        center_cols = {'NMOS', 'Purchase Order', 'Order Quantity', 'Due Date', 'Level of Urgency'}

        if df_to_write.empty:
            msg_row = header_row_idx + 1
            ws.merge_cells(start_row=msg_row, start_column=1,
                           end_row=msg_row, end_column=n_cols)
            msg_cell = ws.cell(row=msg_row, column=1)
            msg_cell.value = f"No action points recorded for {program_label} for the selected period."
            msg_cell.font = Font(name=FONT_FAMILY, size=12, italic=True, color='888888')
            msg_cell.alignment = Alignment(horizontal='center', vertical='center')
            ws.row_dimensions[msg_row].height = 30

            default_widths = {
                'Material': 40, 'NMOS': 10,
                'Purchase Order': 22, 'Order Quantity': 18,
                'Identified Problem': 40, 'Action Point': 55,
                'Responsible Body': 28, 'Due Date': 16, 'Level of Urgency': 16
            }
            for c_idx, col_name in enumerate(EXPORT_COLUMNS, start=1):
                ws.column_dimensions[get_column_letter(c_idx)].width = default_widths.get(col_name, 18)
            ws.freeze_panes = ws.cell(row=header_row_idx + 1, column=1)
            return

        df_work = df_to_write.copy()
        df_work['_MaterialKey'] = df_work['Material'].astype(str)
        material_order = list(dict.fromkeys(df_work['_MaterialKey'].tolist()))

        excel_row = header_row_idx + 1
        band_counter = 0
        merge_ops = []

        for mat in material_order:
            block = df_work[df_work['_MaterialKey'] == mat]
            if block.empty:
                continue

            n_block_rows = len(block)
            block_start_row = excel_row
            block_end_row = excel_row + n_block_rows - 1

            material_val = str(block.iloc[0].get('Material', '') or '')
            nmos_val = block.iloc[0].get('NMOS', '')
            if nmos_val == '' or nmos_val is None:
                nmos_val = ''

            for r_offset, (_, r) in enumerate(block.iterrows()):
                current_row = block_start_row + r_offset
                is_even_band = (band_counter % 2 == 0)

                for c_idx, col_name in enumerate(EXPORT_COLUMNS, start=1):
                    if col_name == 'Material':
                        cell_val = material_val if r_offset == 0 else ''
                    elif col_name == 'NMOS':
                        cell_val = nmos_val if r_offset == 0 else ''
                    else:
                        cell_val = r.get(col_name, '')
                        if cell_val is None:
                            cell_val = ''
                        try:
                            if isinstance(cell_val, float) and pd.isna(cell_val):
                                cell_val = ''
                        except Exception:
                            pass
                        if str(cell_val).strip().lower() in ('nan', 'none', 'nat'):
                            cell_val = ''

                    cell = ws.cell(row=current_row, column=c_idx)

                    if col_name == 'Order Quantity':
                        coerced = _coerce_to_int_for_cell(cell_val)
                        if coerced is not None:
                            cell.value = coerced
                            cell.data_type = 'n'
                            cell.number_format = '#,##0'
                        else:
                            cell.value = cell_val if cell_val is not None else ''
                    elif col_name == 'NMOS':
                        try:
                            if cell_val is not None and str(cell_val).strip() not in ('', 'nan', 'None', 'nat'):
                                fv = float(str(cell_val).replace(',', ''))
                                cell.value = fv
                                cell.data_type = 'n'
                                cell.number_format = '0.00'
                            else:
                                cell.value = cell_val if cell_val is not None else ''
                        except Exception:
                            cell.value = cell_val if cell_val is not None else ''
                    else:
                        cell.value = cell_val if cell_val is not None else ''

                    if col_name in center_cols:
                        cell.alignment = Alignment(horizontal='center', vertical='top', wrap_text=False)
                    elif col_name in wrap_cols:
                        cell.alignment = Alignment(horizontal='left', vertical='top', wrap_text=True)
                    else:
                        cell.alignment = Alignment(horizontal='left', vertical='top', wrap_text=False)

                    cell.font = body_font
                    cell.border = body_border
                    if is_even_band:
                        cell.fill = band_fill_even

                    val_txt = str(cell.value) if cell.value is not None else ''
                    lv = val_txt.strip().lower()
                    if col_name == 'Identified Problem':
                        if '🔴' in val_txt or lv == 'stock out':
                            cell.font = red_font
                        elif '🟡' in val_txt or 'risk of stock' in lv:
                            cell.font = yellow_font
                        elif '⚠️' in val_txt or 'expiry' in lv:
                            cell.font = orange_font
                        elif '📉' in val_txt or 'below minimum' in lv:
                            cell.font = blue_font
                        elif '📦' in val_txt or 'pipeline insuff' in lv:
                            cell.font = purple_font
                    elif col_name == 'Due Date':
                        if lv in ('immediately', 'asap'):
                            cell.font = red_font
                    elif col_name == 'Responsible Body':
                        if lv.startswith('epss'):
                            cell.font = Font(name=FONT_FAMILY, size=12, color='1F618D', bold=True)
                        elif lv.startswith('moh'):
                            cell.font = Font(name=FONT_FAMILY, size=12, color='6F42C1', bold=True)
                        elif lv.startswith('msh'):
                            cell.font = Font(name=FONT_FAMILY, size=12, color='1E8449', bold=True)

                ws.row_dimensions[current_row].height = 34

            if n_block_rows > 1:
                merge_ops.append((1, block_start_row, block_end_row))
                merge_ops.append((2, block_start_row, block_end_row))

            excel_row = block_end_row + 1
            band_counter += 1

        for (col_idx, s_row, e_row) in merge_ops:
            ws.merge_cells(
                start_row=s_row, start_column=col_idx,
                end_row=e_row, end_column=col_idx
            )
            merged_cell = ws.cell(row=s_row, column=col_idx)
            if col_idx == 2:
                merged_cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=False)
            else:
                merged_cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)

        last_body_row = excel_row - 1

        col_widths = {}
        for c_idx, col_name in enumerate(EXPORT_COLUMNS, start=1):
            max_len = len(str(col_name)) + 2
            for value in df_work[col_name].astype(str).fillna('').tolist():
                v = str(value)
                if col_name in wrap_cols:
                    max_len = max(max_len, min(len(v), 60))
                else:
                    max_len = max(max_len, len(v))

            if col_name == 'Material':
                col_widths[c_idx] = min(max(max_len, 20), 55)
            elif col_name in ('Identified Problem', 'Action Point'):
                col_widths[c_idx] = min(max(max_len, 30), 60)
            elif col_name == 'Responsible Body':
                col_widths[c_idx] = min(max(max_len, 18), 35)
            elif col_name == 'Order Quantity':
                col_widths[c_idx] = min(max(max_len, 14), 22)
            else:
                col_widths[c_idx] = min(max(max_len, 10), 30)

        for c_idx, width in col_widths.items():
            ws.column_dimensions[get_column_letter(c_idx)].width = width

        ws.freeze_panes = ws.cell(row=header_row_idx + 1, column=1)
        last_col_letter = get_column_letter(n_cols)
        ws.auto_filter.ref = f"A{header_row_idx}:{last_col_letter}{last_body_row}"

    try:
        multi_output = BytesIO()
        with pd.ExcelWriter(multi_output, engine='openpyxl') as writer:
            if 'Sheet' in writer.book.sheetnames:
                del writer.book['Sheet']

            effective_quarter = selected_quarter
            effective_year = selected_year

            if effective_quarter == "All" or effective_year == "All":
                try:
                    all_records = load_expert_plan_records() or []
                except Exception:
                    all_records = []

                if all_records:
                    _q_order = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}
                    def _key(rec):
                        try:
                            y = int(rec.get('Year') or 0)
                        except Exception:
                            y = 0
                        q = _q_order.get(str(rec.get('Quarter') or '').upper(), 0)
                        return (y, q)
                    latest = max(all_records, key=_key)
                    if effective_quarter == "All":
                        effective_quarter = latest.get('Quarter') or effective_quarter
                    if effective_year == "All":
                        effective_year = latest.get('Year') or effective_year

            if effective_quarter == "All" or effective_year == "All":
                _now = datetime.now()
                _q = (_now.month - 1) // 3 + 1
                if effective_quarter == "All":
                    effective_quarter = f"Q{_q}"
                if effective_year == "All":
                    effective_year = _now.year

            quarter_label = f"{_to_ordinal_quarter(effective_quarter)}, {effective_year}"

            if not program_filter:
                programs_in_scope = (
                    sorted(filtered_df['Program'].dropna().unique().tolist())
                    if 'Program' in filtered_df.columns
                    else list(SHEET_NAME_MAP.keys())
                )
            else:
                programs_in_scope = list(program_filter)

            sheets_to_export = {}
            for prog_key in programs_in_scope:
                if prog_key in sheets_to_export:
                    continue
                sheet_label = SHEET_NAME_MAP.get(prog_key, prog_key)
                safe_label = re.sub(r'[:\\/?*\[\]]', '-', str(sheet_label))[:31]
                base_label = safe_label
                counter = 2
                while safe_label in sheets_to_export.values():
                    suffix = f"_{counter}"
                    safe_label = (base_label[:31 - len(suffix)]) + suffix
                    counter += 1
                sheets_to_export[prog_key] = safe_label

            if not sheets_to_export:
                sheets_to_export = dict(SHEET_NAME_MAP)

            for prog_key, sheet_label in sheets_to_export.items():
                prog_df = _build_program_export_df(prog_key)
                if prog_df.empty:
                    prog_df = pd.DataFrame(columns=EXPORT_COLUMNS)
                prog_df_clean = clean_dataframe_for_excel(prog_df)
                _write_beautiful_sheet(
                    writer,
                    prog_df_clean,
                    sheet_label,
                    prog_key,
                    quarter_label,
                )

        multi_excel_data = multi_output.getvalue()

        _quarter_for_file = _to_ordinal_quarter(effective_quarter).replace(' ', '_')
        _year_for_file = str(effective_year)
        _date_stamp = datetime.now().strftime('%Y%m%d')

        selected_program_keys = list(sheets_to_export.keys())

        if (
            len(selected_program_keys) == 4
            and set(selected_program_keys) == set(SHEET_NAME_MAP.keys())
        ):
            programs_for_name = "Malaria_HIV_OI_and_TB"
            button_label = "📥 Malaria, HIV, OI and TB Medicines Action Plan"
        elif len(selected_program_keys) == 1:
            prog_only = selected_program_keys[0]
            programs_for_name = str(prog_only).replace(' ', '_').replace('/', '_')
            button_label = f"📥 {prog_only} Medicines Action Plan"
        else:
            programs_for_name = "_".join(
                str(p).replace(' ', '_').replace('/', '_')
                for p in selected_program_keys
            )
            button_label = (
                "📥 " + ", ".join(str(p) for p in selected_program_keys)
                + " Medicines Action Plan"
            )

        file_name = (
            f"{_quarter_for_file}_{_year_for_file}_"
            f"{programs_for_name}_Medicines_Action_Plan_{_date_stamp}.xlsx"
        )

        st.download_button(
            label=button_label,
            data=multi_excel_data,
            file_name=file_name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width='stretch',
            key="download_multi_program_xlsx_followup"
        )
    except Exception as _e:
        st.error(f"Could not build multi-program XLSX: {_e}")
# ============================================================================
# FSPT SECTION SWITCHER + FORECASTING RENDERERS
# ============================================================================
# Order used in Expert Action Plan and Action Plan Follow-up (Status Summary uses the opposite order)
STATUS_ORDER_REVERSE = ["Initiated", "Pending", "Ongoing", "Partially Completed", "Completed"]


def _sort_statuses_reverse(values):
    """Sort status values as Initiated, Pending, Ongoing, Partially Completed, Completed (unknowns last)."""
    vals = [v for v in values if v is not None and str(v).strip() != '']
    known = [v for v in STATUS_ORDER_REVERSE if v in vals]
    other = sorted(v for v in set(vals) if v not in STATUS_ORDER_REVERSE)
    return known + other


def _sb_group(icon, title):
    """Bordered sidebar group with a small title. Use as: with _sb_group('🗂️', 'Sub-Tools'):"""
    try:
        box = st.container(border=True)
    except TypeError:  # older Streamlit without border support
        box = st.container()
    with box:
        st.markdown(f'<div class="sb-group-title">{icon} {title}</div>', unsafe_allow_html=True)
    return box


def _render_section_switcher():
    """Top-of-sidebar switch between Supply Planning and Forecasting.
    Both sections are independent — rendered as plain buttons (no radio)."""
    if "active_section" not in st.session_state:
        st.session_state.active_section = "supply_planning"

    btn_sp_type = "primary" if st.session_state.active_section == "supply_planning" else "secondary"
    btn_fc_type = "primary" if st.session_state.active_section == "forecasting" else "secondary"

    if st.button("🧮 Supply Planning", key="btn_section_sp", width='stretch', type=btn_sp_type):
        if st.session_state.active_section != "supply_planning":
            st.session_state.active_section = "supply_planning"
            st.rerun()
    if st.button("📈 Forecasting", key="btn_section_fc", width='stretch', type=btn_fc_type):
        if st.session_state.active_section != "forecasting":
            st.session_state.active_section = "forecasting"
            st.rerun()
    return st.session_state.active_section


# ============================================================================
# MODEL SELECTION — SINGLE SOURCE OF TRUTH
# ============================================================================
def _pick_best_model_by_errors(trained: dict):
    """Return (best_model_name, score_table_df) using a composite error score.

    Composite score = mean of min-max–normalized MAE, RMSE, MAPE.
    MAPE entries that are NaN/Inf or >= 1000% are ignored.
    Lowest composite score wins (ties broken by raw MAE).
    """
    if not trained:
        return None, pd.DataFrame()

    rows = []
    for name, v in trained.items():
        try:
            mae = float(v.get("mae", np.nan))
        except Exception:
            mae = np.nan
        try:
            rmse = float(v.get("rmse", np.nan))
        except Exception:
            rmse = np.nan
        try:
            mape = float(v.get("mape", np.nan))
        except Exception:
            mape = np.nan
        try:
            r2 = float(v.get("r2", np.nan))
        except Exception:
            r2 = np.nan

        if not np.isfinite(mape) or mape >= 1000:
            mape = np.nan

        rows.append({
            "Model": name,
            "MAE": mae,
            "RMSE": rmse,
            "MAPE": mape,
            "R2": r2,
            "Parameters": v.get("params", "-"),
        })

    df = pd.DataFrame(rows)

    def _norm(col):
        c = df[col].astype(float)
        mn, mx = c.min(), c.max()
        if not np.isfinite(mn) or not np.isfinite(mx) or mx == mn:
            return pd.Series(0.0, index=df.index)
        return (c - mn) / (mx - mn)

    df["_nMAE"] = _norm("MAE")
    df["_nRMSE"] = _norm("RMSE")
    df["_nMAPE"] = _norm("MAPE")

    df["_score"] = df[["_nMAE", "_nRMSE", "_nMAPE"]].mean(axis=1, skipna=True)

    df = df.sort_values(["_score", "MAE"], ascending=[True, True]).reset_index(drop=True)
    best = df.iloc[0]["Model"]
    return best, df


def _fit_ses(y, alpha):
    """Return (one-step in-sample SSE, last level) for simple exponential smoothing."""
    level = y[0]
    sse = 0.0
    for v in y[1:]:
        sse += (v - level) ** 2
        level = alpha * v + (1 - alpha) * level
    return sse, level


def _fit_des(y, alpha, beta):
    """Return (one-step in-sample SSE, level, trend) for Holt's linear method."""
    level, trend = y[0], (y[1] - y[0])
    sse = 0.0
    for v in y[1:]:
        pred = level + trend
        sse += (v - pred) ** 2
        new_level = alpha * v + (1 - alpha) * (level + trend)
        trend = beta * (new_level - level) + (1 - beta) * trend
        level = new_level
    return sse, level, trend


def _best_ses(y):
    grid = np.arange(0.1, 1.0, 0.1)
    a = min(grid, key=lambda al: _fit_ses(y, al)[0])
    return a, _fit_ses(y, a)[1]


def _best_des(y):
    best = None
    for al in np.arange(0.1, 1.0, 0.1):
        for be in np.arange(0.1, 1.0, 0.1):
            sse, lv, tr = _fit_des(y, al, be)
            if best is None or sse < best[0]:
                best = (sse, al, be, lv, tr)
    return best[1], best[2], best[3], best[4]


def _ensure_ses_des(trained, af, hv, train_pct, horizon):
    """Make sure SES and DES appear in the error-metrics table (and in the
    forecasts) when the forecasting core did not return them."""
    trained = dict(trained or {})
    af = dict(af or {})
    y_all = np.asarray(hv, dtype=float) if hv is not None else np.array([])
    y_all = y_all[np.isfinite(y_all)]
    if len(y_all) < 4:
        return trained, af

    split = max(3, int(len(y_all) * train_pct / 100.0))
    split = min(split, len(y_all) - 1)
    y_tr, y_te = y_all[:split], y_all[split:]
    if len(y_tr) < 3 or len(y_te) < 1:
        return trained, af

    def _metrics(pred):
        err = y_te - pred
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        nz = y_te != 0
        mape = float(np.mean(np.abs(err[nz] / y_te[nz])) * 100) if nz.any() else np.nan
        sst = float(np.sum((y_te - y_te.mean()) ** 2))
        r2 = float(1 - np.sum(err ** 2) / sst) if sst > 0 else np.nan
        return mae, rmse, mape, r2

    def _forecast_dict(vals):
        vals = np.clip(np.asarray(vals, dtype=float), 0, None)
        return {"values": vals.tolist(), "total": float(vals.sum()),
                "avg": float(vals.mean()), "min": float(vals.min()), "max": float(vals.max())}

    h = int(horizon) if horizon else 12
    steps = np.arange(1, h + 1)

    if "SES" not in trained:
        try:
            a, _ = _best_ses(y_tr)
            lvl = _fit_ses(y_tr, a)[1]
            mae, rmse, mape, r2 = _metrics(np.full(len(y_te), lvl))
            trained["SES"] = {"mae": mae, "rmse": rmse, "mape": mape, "r2": r2,
                              "params": f"alpha={a:.2f}"}
            if "SES" not in af:
                a2, lvl2 = _best_ses(y_all)
                af["SES"] = _forecast_dict(np.full(h, lvl2))
        except Exception:
            pass

    if "DES" not in trained:
        try:
            a, b, lv, tr = _best_des(y_tr)
            pred = lv + tr * np.arange(1, len(y_te) + 1)
            mae, rmse, mape, r2 = _metrics(pred)
            trained["DES"] = {"mae": mae, "rmse": rmse, "mape": mape, "r2": r2,
                              "params": f"alpha={a:.2f}, beta={b:.2f}"}
            if "DES" not in af:
                a2, b2, lv2, tr2 = _best_des(y_all)
                af["DES"] = _forecast_dict(lv2 + tr2 * steps)
        except Exception:
            pass

    return trained, af


def _display_error_metrics_table(score_df: pd.DataFrame):
    if score_df.empty:
        st.info("No test data — increase Training % or add more history.")
        return

    show = score_df.copy()
    show["MAE"] = show["MAE"].map(lambda x: f"{x:,.1f}" if pd.notna(x) else "-")
    show["RMSE"] = show["RMSE"].map(lambda x: f"{x:,.1f}" if pd.notna(x) else "-")
    show["MAPE"] = show["MAPE"].map(lambda x: f"{x:.1f}%" if pd.notna(x) else "-")
    show["R²"] = show["R2"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "-")
    show = show.drop(
        columns=[c for c in ["R2"] + [c for c in show.columns if c.startswith("_")] if c in show.columns]
    )
    st.dataframe(show, width='stretch', hide_index=True)


# ============================================================================
# FORECASTING SECTION (Pattern A — per-material)
# ============================================================================
def _monthly_from_issue_pivot(issue_pivot, exclude_current_month=True):
    """Build the monthly forecast input directly from issue_pivot (the raw
    historical issue quantities). Rows = months (DatetimeIndex), columns =
    materials. The current calendar month is partial, so it is dropped."""
    if issue_pivot is None or issue_pivot.empty:
        return pd.DataFrame(), []
    month_cols = [c for c in issue_pivot.columns
                  if c not in ("Material Description", "A_AMC")]
    df = issue_pivot.set_index("Material Description")[month_cols].apply(
        pd.to_numeric, errors="coerce")
    df.columns = pd.to_datetime(df.columns, format="%b-%Y", errors="coerce")
    df = df.loc[:, df.columns.notna()].sort_index(axis=1)
    if exclude_current_month:
        current_month = pd.Timestamp.now().to_period("M").to_timestamp()
        df = df.loc[:, df.columns < current_month]
    monthly = df.T
    return monthly, list(monthly.columns)


def render_forecasting_section(issue_pivot, sheet_name):
    """Per-material forecasting (Pattern A). Source: issue_pivot (Supabase)."""
    import matplotlib.pyplot as plt

    program_label = sheet_name if sheet_name != "All" else "All Programs"
    st.markdown(f"## 📈 Forecasting — {program_label}")

    if issue_pivot is None or issue_pivot.empty:
        st.warning(
            f"No historical issue data available for **{program_label}**. "
            "The Forecasting section requires at least some monthly issues "
            "to have been recorded in Supabase. Please pick another program "
            "or add issue data first."
        )
        return

    # ---------- Build monthly inputs ----------
    monthly_df, materials = _monthly_from_issue_pivot(issue_pivot)
    if monthly_df.empty or not materials:
        st.error(
            "Could not build forecast input from the issue data. "
            "Possible reasons: no monthly columns, or no materials."
        )
        return

    # ---------- Month-range filter ----------
    st.markdown("#### 📅 Historical Range")
    all_months = list(monthly_df.index)
    if len(all_months) >= 2:
        colA, colB = st.columns(2)
        with colA:
            start_month = st.selectbox(
                "Start Month",
                options=all_months,
                index=0,
                format_func=lambda d: d.strftime("%b-%Y"),
                key="fc_start_month",
            )
        with colB:
            end_month = st.selectbox(
                "End Month",
                options=all_months,
                index=len(all_months) - 1,
                format_func=lambda d: d.strftime("%b-%Y"),
                key="fc_end_month",
            )
        if start_month > end_month:
            st.warning("Start month is after end month — swapping.")
            start_month, end_month = end_month, start_month

        mask = (monthly_df.index >= start_month) & (monthly_df.index <= end_month)
        monthly_df = monthly_df.loc[mask]

        if monthly_df.empty:
            st.error("The selected month range contains no data.")
            return
    else:
        start_month = end_month = all_months[0] if all_months else None

    materials = [m for m in materials if m in monthly_df.columns and monthly_df[m].notna().any()]
    if not materials:
        st.error("No material has data within the selected month range.")
        return

    st.caption(
        f"Using **{len(monthly_df)} months** of history "
        f"({monthly_df.index[0].strftime('%b-%Y')} → {monthly_df.index[-1].strftime('%b-%Y')})"
    )
    st.markdown("---")

    # ---------- Material dropdown ----------
    selected_material = st.selectbox(
        "🔍 Select Material",
        options=materials,
        key="fc_material_pick",
    )

    # ---------- Historical Issue Data chart (larger fonts, shorter height) ----------
    st.markdown(f"### 📊 Historical Issue Data — {selected_material}")
    hist_series = pd.to_numeric(
        monthly_df[selected_material], errors="coerce"
    ).fillna(0.0)

    fig_hist, ax_hist = plt.subplots(figsize=(15, 6.5))         # ← shorter height
    x_idx = np.arange(1, len(hist_series) + 1)
    y_vals = hist_series.values.astype(float)

    ax_hist.plot(
        x_idx, y_vals, "o-",
        linewidth=2.8, markersize=7,
        color="#1e3c72",
        label=f"Monthly Issue Quantity (n={len(y_vals)})",
    )

    # linear trend line
    if len(y_vals) >= 2:
        z = np.polyfit(x_idx, y_vals, 1)
        p = np.poly1d(z)
        ax_hist.plot(
            x_idx, p(x_idx), "--",
            linewidth=2.2, color="#e67e22",
            label=f"Trend (slope = {z[0]:,.1f} / month)",
        )

    # value labels — larger font
    for xi, yi in zip(x_idx, y_vals):
        ax_hist.annotate(
            f"{yi:,.0f}",
            xy=(xi, yi),
            xytext=(0, 9), textcoords="offset points",
            ha="center", va="bottom",
            fontsize=11, fontweight="bold", color="#1a5276",   # ← larger
        )

    # tick labels — larger font
    if len(hist_series) > 0:
        tick_labels = [d.strftime("%b-%Y") for d in hist_series.index]
        step = max(1, len(tick_labels) // 14)
        ax_hist.set_xticks(x_idx[::step])
        ax_hist.set_xticklabels(tick_labels[::step], rotation=45, ha="right", fontsize=12)

    ax_hist.set_xlabel("Month", fontsize=13)
    ax_hist.set_ylabel("Issue Quantity", fontsize=13)
    ax_hist.set_title(
        f"{selected_material} — Historical Monthly Issue Quantity",
        fontsize=15, fontweight="bold",
    )
    ax_hist.tick_params(axis="y", labelsize=12)
    ax_hist.legend(loc="upper left", fontsize=11)
    ax_hist.grid(False) # GRID REMOVED
    plt.tight_layout()
    st.pyplot(fig_hist)

    st.markdown("---")

    # ---------- Forecast Parameters ----------
    st.markdown("### ⚙️ Forecast Parameters")
    ctrl1, ctrl2, ctrl3 = st.columns([2, 2, 3])
    with ctrl1:
        forecast_type = st.radio(
            "Forecast type",
            ["Monthly", "Yearly"],
            horizontal=True,
            key="fc_type",
            help="Monthly: forecast month-by-month demand.\n"
                 "Yearly: aggregate monthly issues into the last 3 calendar "
                 "years and forecast future years.",
        )
    with ctrl2:
        if forecast_type == "Monthly":
            horizon = st.slider("Forecast months", 6, 36, 12, key="fc_horizon_m")
        else:
            horizon = st.slider("Forecast years", 1, 5, 3, key="fc_horizon_y")
    with ctrl3:
        train_pct = st.slider("Training data %", 50, 90, 70, key="fc_train_pct")

    # ---------- Build final forecast input ----------
    if forecast_type == "Monthly":
        fc_df = monthly_df
        fc_yearly_df = None
        fc_materials = materials
    else:
        fc_df = monthly_df
        fc_yearly_df, fc_materials = _yearly_from_monthly(monthly_df)

    if fc_df.empty or not fc_materials:
        st.error("Could not build forecast input — no materials or no monthly columns.")
        return

    if selected_material not in fc_materials:
        st.warning(
            f"Material **{selected_material}** is not available in "
            f"{forecast_type} mode. Please pick another material."
        )
        return

    if forecast_type == "Monthly":
        st.caption(f"🧮 Selected: **{selected_material}** · **{fc_df.shape[0]} months** of history")
    else:
        st.caption(f"🧮 Selected: **{selected_material}** · **last 3 calendar years** (aggregated)")

    # ---------- Run button ----------
    run_clicked = st.button(
        f"▶️ Run Forecast for {selected_material[:60]}",
        width='stretch',
        type="primary",
        key="fc_run_btn",
    )

    cache_key = (sheet_name, forecast_type, train_pct, horizon, selected_material,
                 str(start_month), str(end_month))
    cache = st.session_state.setdefault("forecast_cache_single", {})

    if run_clicked:
        with st.spinner(f"Training models for {selected_material}…"):
            if forecast_type == "Monthly":
                result = run_forecast(
                    fc_df[[selected_material]], [selected_material],
                    "Monthly", train_pct, horizon,
                )
            else:
                result = run_forecast(
                    fc_yearly_df.loc[[selected_material]], [selected_material],
                    "Yearly", train_pct, horizon,
                )
        cache[cache_key] = result
    elif cache_key not in cache:
        st.info("👆 Pick a material and click **Run Forecast** to generate results.")
        return

    result = cache.get(cache_key, {})
    if not result or selected_material not in result:
        st.warning("Forecast produced no result — try a longer history or different parameters.")
        return

    d = result[selected_material]
    if not d or "error" in d:
        st.error(f"⚠️ Could not forecast **{selected_material}**: {d.get('error', 'unknown error')}")
        return

    st.success(f"✅ Forecast complete for **{selected_material}**.")
    st.markdown("---")

    if forecast_type == "Monthly":
        _render_single_monthly_detail(d, selected_material)
    else:
        _render_single_yearly_detail(d, selected_material)


# ============================================================================
# YEARLY INPUT BUILDERS — shape (n_materials, 3)
# ============================================================================
def _yearly_from_monthly(monthly_df):
    """Build the (n_materials, 3) yearly frame from an already-filtered
    monthly_df. Each cell = total issue demand in that calendar year.
    Left-pads with zeros so we always get Year_1/Year_2/Year_3 columns."""
    if monthly_df is None or monthly_df.empty:
        return pd.DataFrame(), []

    materials = list(monthly_df.columns)
    yearly = monthly_df.groupby(monthly_df.index.year).sum().tail(3).T

    n_years = yearly.shape[1]
    if n_years < 3:
        pad = 3 - n_years
        zeros = pd.DataFrame(
            0.0, index=yearly.index,
            columns=[f"_pad_{i}" for i in range(pad)],
        )
        yearly = pd.concat([zeros, yearly], axis=1)

    yearly.columns = ["Year_1", "Year_2", "Year_3"]
    yearly.index.name = "Material Description"
    yearly = yearly.reindex(materials).fillna(0.0)
    return yearly, materials


def _build_yearly_inputs(issue_pivot):
    """Backward-compatible wrapper. Prefer `_yearly_from_monthly`."""
    monthly_df, materials = _monthly_from_issue_pivot(issue_pivot)
    if monthly_df.empty or not materials:
        return pd.DataFrame(), pd.DataFrame(), []
    yearly_df, mats = _yearly_from_monthly(monthly_df)
    return monthly_df, yearly_df, mats


# ============================================================================
# MONTHLY DETAIL  (order: metrics → All-Models table → forecast chart → breakdown)
# ============================================================================
_MODEL_INFO = {
    "SMA": ("Simple Moving Average",
            "Averages the last few periods with equal weight, so the forecast is a flat line at the recent average.",
            "stable demand with no clear trend or seasonality"),
    "EMA": ("Exponential Moving Average",
            "Like SMA but recent periods carry more weight, so it reacts faster to recent changes.",
            "demand that shifts gradually and recent months matter most"),
    "SES": ("Simple Exponential Smoothing",
            "Smooths the series into one level estimate (alpha controls how fast it adapts) and projects it flat.",
            "level demand with random noise, no trend or seasonality"),
    "DES": ("Double Exponential Smoothing (Holt)",
            "Smooths the level and the trend, so the forecast keeps rising or falling along the recent slope.",
            "demand with a steady upward or downward trend"),
    "TES": ("Triple Exponential Smoothing (Holt-Winters)",
            "Smooths level, trend and seasonal pattern, so the forecast repeats the seasonal shape.",
            "demand with a repeating seasonal cycle (needs enough history)"),
    "ARIMA": ("ARIMA",
              "Statistical model that forecasts from the series' own past values and past errors after removing trend by differencing.",
              "demand with autocorrelation or trend but no strong seasonality"),
    "SARIMA": ("Seasonal ARIMA",
               "ARIMA plus a seasonal component, so it captures both autocorrelation and a repeating seasonal cycle.",
               "demand with both autocorrelation and clear seasonality"),
}


def _render_model_interpretation(af, hv, best_model=None, period="month"):
    """Compact model key (abbreviation - full name) shown under 'All Models Forecast Comparison'."""
    if not af:
        return
    items = []
    for mn in af.keys():
        if mn in _MODEL_INFO:
            items.append(f"**{mn}** - {_MODEL_INFO[mn][0]}")
    if items:
        st.markdown("  \n".join(items))


def _render_single_monthly_detail(d, material):
    """Full per-material monthly forecast UI."""
    import matplotlib.pyplot as plt

    # ---- 1) Error metrics + single-source-of-truth model selection ----
    st.markdown("### 📊 Model Performance Comparison (Error Metrics)")
    af = d.get("all_forecasts", {})
    hs = d.get("data_series", pd.Series())
    hv = np.asarray(hs.values, dtype=float) if (hasattr(hs, "values") and len(hs) > 0) else np.array([])
    _h = max((len(f.get("values", [])) for f in af.values()), default=0) or st.session_state.get("fc_horizon_m", 12)
    trained, af = _ensure_ses_des(
        d.get("trained_models", {}), af, hv,
        st.session_state.get("fc_train_pct", 70), _h,
    )
    best_model, score_df = _pick_best_model_by_errors(trained)
    _display_error_metrics_table(score_df)
    if best_model:
        st.success(f"🏆 **Best Performing Model (lowest composite error):** {best_model}")
    else:
        best_model = d.get("recommended_model_criteria", "SES")

    # ---- 2) All Models Forecast Comparison (moved UP) ----
    st.markdown("### 🔍 All Models Forecast Comparison")
    if af:
        rows2 = []
        for mn, f in af.items():
            rows2.append({
                "Model": mn,
                "Total Forecast": f"{f.get('total', 0):,.0f}",
                "Monthly Avg": f"{f.get('avg', 0):,.0f}",
                "Min Month": f"{f.get('min', 0):,.0f}",
                "Max Month": f"{f.get('max', 0):,.0f}",
            })
        st.dataframe(pd.DataFrame(rows2), width='stretch', hide_index=True)
        _render_model_interpretation(af, hv, best_model, period="month")
    else:
        st.info("No forecasts available.")

    # ---- 3) Historical + All-models Forecast chart (shorter, larger fonts) ----
    st.markdown("### 📈 Historical Data + All-Models Forecast")
    hi = np.arange(1, len(hv) + 1)

    fig, ax = plt.subplots(figsize=(13, 5))                    # ← shorter
    if len(hv) > 0:
        ax.plot(hi, hv, "o-", linewidth=2.8, markersize=6,
                color="black", label=f"Historical (n={len(hv)})", zorder=5)
        # value labels on historical points — larger font
        for xi, yi in zip(hi, hv):
            ax.annotate(f"{yi:,.0f}", xy=(xi, yi),
                        xytext=(0, 8), textcoords="offset points",
                        ha="center", va="bottom",
                        fontsize=10, fontweight="bold", color="black")
    else:
        ax.text(0.5, 0.5, "No historical data",
                transform=ax.transAxes, ha="center", va="center",
                fontsize=13, color="#999")

    model_colors = {
        "SMA": "#1f77b4", "EMA": "#ff7f0e", "SES": "#2ca02c",
        "DES": "#d62728", "TES": "#9467bd",
        "ARIMA": "#8c564b", "SARIMA": "#e377c2",
    }
    for model_name, fdata in af.items():
        fv = fdata.get("values", [])
        if len(fv) == 0:
            continue
        fi = np.arange(len(hv) + 1, len(hv) + len(fv) + 1)
        ax.plot(fi, np.asarray(fv, dtype=float),
                "s--", linewidth=2.0, markersize=5,
                color=model_colors.get(model_name, "#666"),
                label=f"{model_name} (Total: {fdata.get('total', 0):,.0f})",
                alpha=0.9)

    ax.axvline(x=len(hv), linestyle="--", color="gray", alpha=0.7, label="Forecast Start")
    ax.set_xlabel("Time Period (Months)", fontsize=13)
    ax.set_ylabel("Demand Quantity", fontsize=13)
    ax.set_title(f"{material} — Historical + All-Models Forecast", fontsize=15, fontweight="bold")
    ax.tick_params(axis="both", labelsize=12)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=10, frameon=True)
    ax.grid(False) # GRID REMOVED
    plt.tight_layout()
    st.pyplot(fig)

    # ---- 4) Results Summary (uses SAME best_model) ----
    st.markdown("### 📋 Forecast Results Summary")
    rec = best_model or d.get("recommended_model_criteria", "SES")
    avg_hist = float(np.mean(hv)) if len(hv) > 0 else 0
    fdata = af.get(rec, {})
    fvals = fdata.get("values", [])
    results_table = pd.DataFrame([
        {"Metric": "Selected Model", "Value": rec},
        {"Metric": "Model Parameters",
         "Value": trained.get(rec, {}).get("params", "Auto-optimized") if trained else "Auto-optimized"},
        {"Metric": "Historical Avg Monthly", "Value": f"{avg_hist:,.0f} units"},
        {"Metric": "Forecast Horizon", "Value": f"{len(fvals)} months"},
        {"Metric": "Total Forecast Demand", "Value": f"{fdata.get('total', 0):,.0f} units"},
        {"Metric": "Average Monthly Forecast", "Value": f"{fdata.get('avg', 0):,.0f} units"},
    ])
    st.dataframe(results_table, width='stretch', hide_index=True)

    # ---- 5) Monthly Forecast Breakdown — models as columns ----
    if af:
        st.markdown("#### 📅 Monthly Forecast Breakdown (by Model)")
        max_len = max((len(f.get("values", [])) for f in af.values()), default=0)
        if max_len > 0:
            breakdown = {"Month": [f"Month {i + 1}" for i in range(max_len)]}
            for model_name, fdata in af.items():
                fv = fdata.get("values", [])
                col = [f"{fv[i]:,.0f}" if i < len(fv) else "" for i in range(max_len)]
                breakdown[model_name] = col
            br_df = pd.DataFrame(breakdown).set_index("Month")
            st.dataframe(br_df, width='stretch')

            # CSV export (models as columns, months as rows)
            csv_df = br_df.reset_index()
            st.download_button(
                "📥 Download Monthly Forecast by Model (CSV)",
                csv_df.to_csv(index=False),
                f"{material}_monthly_forecast_by_model.csv",
                "text/csv",
                key="fc_dl_monthly",
            )

    # ---- 6) Data Characteristics ----
    st.markdown("### 📊 Data Characteristics (Why this model was recommended)")
    ch = d.get("characteristics", {})
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("Stationary", "✓" if ch.get("is_stationary") else "✗")
        st.metric("Has Trend", "✓" if ch.get("has_trend") else "✗")
        st.metric("Trend Direction", ch.get("trend_direction", "none").upper())
    with c2:
        st.metric("Has Seasonality", "✓" if ch.get("has_seasonality") else "✗")
        st.metric("Seasonal Strength", f"{ch.get('seasonal_strength', 0):.2f}")
        st.metric("Trend Strength", f"{ch.get('trend_strength', 0):.2f}")
    with c3:
        st.metric("Volatility", ch.get("volatility_level", "N/A"))
        st.metric("CV", f"{ch.get('cv', 0):.3f}")
        st.metric("ADF p-value", f"{ch.get('adf_pvalue', 1):.4f}")


# ============================================================================
# YEARLY DETAIL
# ============================================================================
def _render_single_yearly_detail(d, material):
    """Full per-material yearly forecast UI."""
    import matplotlib.pyplot as plt

    ch = d.get("characteristics", {})
    af = d.get("all_forecasts", {})
    hv = d.get("historical_values", [])
    hy = d.get("historical_years", [])
    fy = d.get("forecast_years", [])
    trained = d.get("trained_models", {})

    # ---- Error metrics + model selection (single source of truth) ----
    st.markdown("### 📊 Model Performance Comparison")
    best_model, score_df = _pick_best_model_by_errors(trained)
    _display_error_metrics_table(score_df)
    if best_model:
        st.success(f"🏆 **Best Performing Model (lowest composite error):** {best_model}")
    else:
        best_model = d.get("recommended_model", None)

    # ---- Top metrics ----
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Trend", ch.get("trend_direction", "none").upper())
        st.metric("Trend Strength", f"{ch.get('trend_strength', 0):.2f}")
    with c2:
        st.metric("Volatility", ch.get("volatility_level", "N/A"))
        st.metric("CV", f"{ch.get('cv', 0):.3f}")
    with c3:
        st.metric("Mean", f"{ch.get('mean', 0):,.0f}")
        st.metric("Std", f"{ch.get('std', 0):,.0f}")
    with c4:
        st.metric("Recommended (rules)", d.get("recommended_model", "N/A"))
        st.metric("Best (errors)", best_model or "N/A")

    # ---- All Models Forecast Comparison (moved UP) ----
    st.markdown("### 🔍 All Models Forecast Comparison")
    if af:
        rows2 = []
        for mn, f in af.items():
            rows2.append({
                "Model": mn,
                "Total Forecast": f"{f.get('total', 0):,.0f}",
                "Yearly Avg": f"{f.get('avg', 0):,.0f}",
                "First Year": f"{f.get('first_year', 0):,.0f}",
                "Last Year": f"{f.get('last_year', 0):,.0f}",
                "Parameters": f.get("params", "-"),
            })
        st.dataframe(pd.DataFrame(rows2), width='stretch', hide_index=True)
        _render_model_interpretation(af, hv, best_model, period="year")
    else:
        st.info("No forecasts available.")

    # ---- Historical + All-models Forecast chart (shorter, larger fonts) ----
    st.markdown("### 📈 Historical + All-Models Forecast")
    hv_arr = np.asarray(hv, dtype=float) if len(hv) > 0 else np.array([])
    hy_arr = np.asarray(hy, dtype=float) if len(hy) > 0 else np.array([])
    fy_arr = np.asarray(fy, dtype=float) if len(fy) > 0 else np.array([])

    fig, ax = plt.subplots(figsize=(11, 5))                    # ← shorter
    if len(hv_arr) > 0:
        ax.plot(hy_arr, hv_arr, "o-", linewidth=2.8, markersize=10,
                color="black", label="Historical", zorder=5)
        for xi, yi in zip(hy_arr, hv_arr):
            ax.annotate(f"{yi:,.0f}", xy=(xi, yi),
                        xytext=(0, 9), textcoords="offset points",
                        ha="center", va="bottom",
                        fontsize=11, fontweight="bold", color="black")
    else:
        ax.text(0.5, 0.5, "No historical data",
                transform=ax.transAxes, ha="center", va="center",
                fontsize=13, color="#999")

    yearly_colors = {
        "Naive Forecast": "#1f77b4",
        "Simple Moving Average": "#ff7f0e",
        "Weighted Moving Average": "#2ca02c",
        "Simple Exponential Smoothing": "#d62728",
        "Linear Trend": "#9467bd",
        "CAGR Projection": "#8c564b",
        "Growth Rate Forecast": "#e377c2",
        "Holt Linear Trend": "#17becf",
    }
    for model_name, fdata in af.items():
        fv = fdata.get("values", [])
        if len(fv) == 0 or len(fy_arr) == 0:
            continue
        ax.plot(fy_arr, np.asarray(fv, dtype=float), "s--",
                linewidth=2.0, markersize=7,
                color=yearly_colors.get(model_name, "#666"),
                label=f"{model_name} (Total: {fdata.get('total', 0):,.0f})",
                alpha=0.9)

    if len(hy_arr) > 0:
        ax.axvline(x=hy_arr[-1], linestyle="--", color="gray", alpha=0.7)
    ax.set_xlabel("Year", fontsize=13)
    ax.set_ylabel("Demand", fontsize=13)
    ax.set_title(f"{material} — Historical + All-Models Forecast", fontsize=15, fontweight="bold")
    ax.tick_params(axis="both", labelsize=12)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=9, frameon=True)
    ax.grid(False) # GRID REMOVED
    plt.tight_layout()
    st.pyplot(fig)

    # ---- Year-by-Year Breakdown — models as columns ----
    if af and len(fy_arr) > 0:
        st.markdown("### 📅 Year-by-Year Forecast Breakdown (by Model)")
        max_len = max((len(f.get("values", [])) for f in af.values()), default=0)
        if max_len > 0:
            breakdown = {"Year": [int(fy_arr[i]) if i < len(fy_arr) else f"Year {i + 1}"
                                   for i in range(max_len)]}
            for model_name, fdata in af.items():
                fv = fdata.get("values", [])
                col = [f"{fv[i]:,.0f}" if i < len(fv) else "" for i in range(max_len)]
                breakdown[model_name] = col
            br_df = pd.DataFrame(breakdown).set_index("Year")
            st.dataframe(br_df, width='stretch')

            csv_df = br_df.reset_index()
            st.download_button(
                "📥 Download Yearly Forecast by Model (CSV)",
                csv_df.to_csv(index=False),
                f"{material}_yearly_forecast_by_model.csv",
                "text/csv",
                key="fc_dl_yearly",
            )

    # ---- Data Characteristics ----
    st.markdown("### 📊 Data Characteristics")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Has Trend", "✓" if ch.get("has_trend") else "✗")
        st.metric("Trend Direction", ch.get("trend_direction", "none").upper())
        st.metric("Trend Strength", f"{ch.get('trend_strength', 0):.3f}")
    with col2:
        st.metric("Volatility Level", ch.get("volatility_level", "N/A"))
        st.metric("CV", f"{ch.get('cv', 0):.3f}")
        st.metric("Data Points", ch.get("data_points", 0))
    with col3:
        st.metric("Mean", f"{ch.get('mean', 0):,.0f}")
        st.metric("Std", f"{ch.get('std', 0):,.0f}")
        st.metric("Min / Max", f"{ch.get('min', 0):,.0f} / {ch.get('max', 0):,.0f}")


# ============================================================================
# MAIN
# ============================================================================
# ============================================================================
# SUMMARY CARDS (clickable) + CHATBOT HELPERS
# ============================================================================
_SUMMARY_STATUS_COLORS = {
    'Completed': '#28a745', 'Ongoing': '#2e86c1', 'Partially Completed': '#17a2b8',
    'Pending': '#ffc107', 'Initiated': '#6f42c1'
}
_SUMMARY_TIMELINESS_ICONS = {'On Time': '🟢', 'Late': '🟠', 'Overdue': '🔴', 'Not Yet Due': '🔵'}


def _parse_any_date(v):
    if v is None:
        return None
    try:
        if isinstance(v, float) and pd.isna(v):
            return None
    except Exception:
        pass
    s = str(v).strip()
    if not s or s.lower() in ('nan', 'none', 'nat', 'null'):
        return None
    try:
        if re.match(r'^\d{4}-\d{2}-\d{2}$', s):
            return datetime.strptime(s, '%Y-%m-%d').date()
        for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S', '%B %d, %Y', '%b %d, %Y',
                    '%B %d %Y', '%b %d %Y', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%m-%d-%Y']:
            try:
                return datetime.strptime(s, fmt).date()
            except Exception:
                continue
    except Exception:
        pass
    return None


def _fmt_date_pretty(v):
    d = _parse_any_date(v)
    return d.strftime('%b %d, %Y') if d else ''


def _timeliness_label(status, due_val, comp_val):
    """Same rules as the Expert Action Plan / Follow Up tabs."""
    today = datetime.now().date()
    due = _parse_any_date(due_val)
    comp = _parse_any_date(comp_val)
    if (str(status).strip() if status else '').lower() == 'completed':
        if due is None or comp is None:
            return "On Time"
        return "On Time" if comp <= due else "Late"
    if due is None:
        return "Not Yet Due"
    return "Overdue" if due < today else "Not Yet Due"


def _toggle_summary_card(kind, value):
    cur = st.session_state.get('summary_card_sel')
    st.session_state.summary_card_sel = None if cur == (kind, value) else (kind, value)


def _close_summary_card():
    st.session_state.summary_card_sel = None


def _clickable_card(key, card_html, kind, value):
    """Renders the card exactly as before; an invisible button over it toggles the table."""
    try:
        box = st.container(key=f"sumcard_{key}")
    except TypeError:  # very old Streamlit without keyed containers
        box = st.container()
    with box:
        st.markdown(card_html, unsafe_allow_html=True)
        st.button(" ", key=f"sumcard_btn_{key}", width='stretch',
                  on_click=_toggle_summary_card, args=(kind, value))


_URGENCY_ICONS = {'High': '🔴', 'Medium': '🟡', 'Low': '🔵'}


def render_summary_card_table(df_records, kind, value):
    """Table (or cards, following the sidebar view) for the clicked summary card."""
    if kind == 'status':
        sub = df_records[df_records['Status'] == value]
        label = f"{value} Action Points"
    elif kind == 'urgency':
        sub = df_records[df_records['_Urgency'] == value]
        icon = _URGENCY_ICONS.get(value, '🚦')
        label = f"{icon} {value} Urgency Action Points"
    elif kind == 'criticality':
        # Ensure _Criticality is computed if the caller didn't add it yet
        if '_Criticality' not in df_records.columns:
            df_records = df_records.copy()
            df_records['_Criticality'] = df_records.apply(
                lambda r: compute_criticality(r.get('Level of Urgency', ''), r.get('_Timeliness', ''), r.get('Status')), axis=1)
        sub = df_records[df_records['_Criticality'] == value]
        icon = _CRITICALITY_ICON.get(value, '🎯')
        label = f"{icon} {value} Criticality Action Points"
    else:
        sub = df_records[df_records['_Timeliness'] == value]
        label = f"{_SUMMARY_TIMELINESS_ICONS.get(value, '')} {value} Action Points"
    sub = sub.sort_values('Material')

    c_title, c_close = st.columns([6, 1])
    with c_title:
        st.markdown(f'<h3 class="progress-summary-title">📋 {label} ({len(sub)})</h3>', unsafe_allow_html=True)
    with c_close:
        st.button("✖ Close", key="summary_card_close", width='stretch',
                  on_click=_close_summary_card)

    if sub.empty:
        st.info("No action points in this category.")
        return

    esc = lambda x: _html.escape('' if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))
    f = "font-family: Times New Roman, Times, serif !important; font-size: 14px;"

    def _badge(status):
        color = _SUMMARY_STATUS_COLORS.get(status, '#6c757d')
        return (f'<span style="background:{color}; color:white; padding:4px 12px; border-radius:20px; '
                f'font-size:12px; font-weight:600;">{esc(status)}</span>')

    if st.session_state.get("followup_view_mode", "Table") == "Cards":
        st.markdown('<div class="card-view-container">', unsafe_allow_html=True)
        for _, r in sub.iterrows():
            t = r['_Timeliness']
            st.markdown(f"""
            <div class="data-card">
                <div class="card-header">
                    <span class="card-title">{esc(r.get('Material'))}</span>
                    {_badge(r.get('Status'))}
                </div>
                <div class="card-body">
                    <span class="label">Program</span><span class="value">{esc(r.get('Program'))}</span>
                    <span class="label">NMOS</span><span class="value">{esc(r.get('NMOS'))}</span>
                    <span class="label">Purchase Order</span><span class="value">{esc(r.get('Purchase Order'))}</span>
                    <span class="label">Order Quantity</span><span class="value">{esc(r.get('Order Quantity'))}</span>
                    <div class="problem full-width"><strong>⚠️ Problem:</strong> {esc(r.get('Identified Problem'))}</div>
                    <div class="action full-width"><strong>📌 Action:</strong> {esc(r.get('Action Point'))}</div>
                    <div class="responsible full-width">
                        <span><strong>👤 Responsible:</strong> {esc(r.get('Responsible Body'))}</span>
                        <span><strong>📅 Due:</strong> {esc(_fmt_date_pretty(r.get('Due Date')))}</span>
                        <span><strong>🚦 Urgency:</strong> {_urgency_badge_html(r.get('Level of Urgency'))}</span>
                        <span><strong>⏱️ Timeliness:</strong> {_SUMMARY_TIMELINESS_ICONS.get(t, '')} {esc(t)}</span>
                        <span><strong>🎯 Criticality:</strong> {_criticality_badge_html(compute_criticality(r.get('Level of Urgency', ''), t, r.get('Status')))}</span>
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
    else:
        cols = ['Material', 'Program', 'NMOS', 'Purchase Order', 'Order Quantity', 'Identified Problem',
                'Action Point', 'Responsible Body', 'Due Date', 'Level of Urgency', 'Completion Date', 'Status', 'Timeliness', 'Criticality']
        head = ''.join(f'<th style="{f} font-size:15px;">{c}</th>' for c in cols)
        body = []
        for _, r in sub.iterrows():
            nmos = r.get('NMOS')
            try:
                nmos = f"{float(nmos):.2f}"
            except Exception:
                nmos = esc(nmos)
            t = r['_Timeliness']
            _crit_val = compute_criticality(r.get('Level of Urgency', ''), t, r.get('Status'))
            cells = [
                f'<td style="{f} font-weight:500;">{esc(r.get("Material"))}</td>',
                f'<td style="{f}">{esc(r.get("Program"))}</td>',
                f'<td style="{f} text-align:center;">{nmos}</td>',
                f'<td style="{f} text-align:center;">{esc(r.get("Purchase Order"))}</td>',
                f'<td style="{f} text-align:center;">{esc(r.get("Order Quantity"))}</td>',
                f'<td style="{f} min-width:200px;">{esc(r.get("Identified Problem"))}</td>',
                f'<td style="{f} min-width:200px;">{esc(r.get("Action Point"))}</td>',
                f'<td style="{f}">{esc(r.get("Responsible Body"))}</td>',
                f'<td style="{f} text-align:center; white-space:nowrap;">{esc(_fmt_date_pretty(r.get("Due Date")))}</td>',
                f'<td style="{f} text-align:center;">{_urgency_badge_html(r.get("Level of Urgency"))}</td>',
                f'<td style="{f} text-align:center; white-space:nowrap;">{esc(_fmt_date_pretty(r.get("Completion Date")))}</td>',
                f'<td style="{f} text-align:center;">{_badge(r.get("Status"))}</td>',
                f'<td style="{f} text-align:center; white-space:nowrap;">{_SUMMARY_TIMELINESS_ICONS.get(t, "")} {esc(t)}</td>',
                f'<td style="{f} text-align:center;">{_criticality_badge_html(_crit_val)}</td>',
            ]
            body.append('<tr>' + ''.join(cells) + '</tr>')
        st.markdown(
            '<div class="dataframe-container"><table class="styled-table" style="width:100%;">'
            f'<thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>',
            unsafe_allow_html=True
        )

    # Ensure _Criticality is on sub for export
    if '_Criticality' not in sub.columns:
        sub = sub.copy()
        sub['_Criticality'] = sub.apply(
            lambda r: compute_criticality(r.get('Level of Urgency', ''), r.get('_Timeliness', ''), r.get('Status')), axis=1)
    export_cols = ['Material', 'Program', 'NMOS', 'Purchase Order', 'Order Quantity', 'Identified Problem',
                   'Action Point', 'Responsible Body', 'Due Date', 'Level of Urgency', 'Completion Date', 'Status', '_Timeliness', '_Criticality']
    export_df = sub[[c for c in export_cols if c in sub.columns]].rename(
        columns={'_Timeliness': 'Timeliness', '_Criticality': 'Criticality'}).copy()
    for dc in ('Due Date', 'Completion Date'):
        if dc in export_df.columns:
            export_df[dc] = export_df[dc].apply(_fmt_date_pretty)
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        clean_dataframe_for_excel(export_df).to_excel(writer, index=False, sheet_name='Action Points')
    st.download_button(
        label=f"📥 Download {value} Action Points (XLSX)",
        data=buf.getvalue(),
        file_name=f"{kind}_{value.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width='stretch',
        key=f"dl_summary_card_{kind}_{value}"
    )


# ----------------------------------------------------------------------------
# CHATBOT
# ----------------------------------------------------------------------------
_CHAT_STOPWORDS = {
    'summary', 'summarize', 'summarise', 'status', 'action', 'actions', 'plan', 'points', 'point', 'about', 'what',
    'show', 'tell', 'give', 'overall', 'overdue', 'late', 'completed', 'complete', 'completion', 'pending', 'ongoing',
    'initiated', 'partially', 'timeliness', 'time', 'rate', 'program', 'programs', 'which', 'there', 'their', 'with',
    'from', 'that', 'this', 'have', 'many', 'much', 'please', 'stock', 'expiry', 'risk', 'responsible', 'body',
    'bodies', 'material', 'materials', 'items', 'list', 'quarter', 'most', 'least', 'highest', 'lowest', 'best',
    'worst', 'number', 'count', 'total', 'each', 'every', 'across', 'compare', 'comparison', 'percent', 'percentage',
    'trend', 'need', 'needs', 'should', 'priority', 'prioritize', 'urgent', 'critical', 'focus', 'attention',
    'details', 'detail', 'info', 'information', 'does', 'been', 'were', 'where', 'when', 'while', 'would', 'could',
    'than', 'then', 'them', 'these', 'those', 'your', 'into', 'over', 'under', 'also', 'whats', 'soon', 'upcoming',
    'done', 'finished', 'track', 'behind', 'ahead', 'progress', 'performing', 'performance', 'team', 'unit', 'owner',
    'understock', 'overstock', 'stocked', 'normal', 'nmos', 'tmos', 'nsoh', 'month', 'months', 'lowest', 'help',
    'hello', 'thanks', 'thank', 'problem', 'problems', 'issue', 'issues', 'system', 'generated', 'quarterly',
}

_STATUS_PATTERNS = [
    ('Partially Completed', r'partially completed|\bpartial(ly)?\b'),
    ('Completed', r'\b(completed|done|finished)\b'),
    ('Ongoing', r'\b(ongoing|in progress)\b'),
    ('Pending', r'\bpending\b'),
    ('Initiated', r'\binitiated\b'),
]
_TIME_PATTERNS = [
    ('Overdue', r'\boverdue\b|\bdelayed\b|\bbehind schedule\b|\bpast due\b'),
    ('Late', r'\bcompleted late\b|\bdone late\b|\bfinished late\b|\blate\b'),
    ('On Time', r'\bon[- ]?time\b|\bin time\b'),
    ('Not Yet Due', r'not yet due|\bupcoming\b|\bdue soon\b|\bnot due\b'),
]
_NEGATIVE_FILTERS = {'Overdue', 'Late', 'Pending', 'Initiated'}
_STOCK_RE = (r'stock ?out|stocked out|out of stock|under ?stock|over ?stock|normal stock|\bnmos\b|\btmos\b|'
             r'months of stock|\bamc\b|expir|stock (level|status|position)|\bnsoh\b|risk of stock|well stocked')


def _org_of(body):
    b = (body or '').strip()
    if b.startswith('EPSS_'):
        return 'EPSS'
    if b.startswith('MOH_'):
        return 'MOH'
    if b.startswith('MSH_'):
        return 'MSH_SCS'
    return 'Other'


def _split_bodies(s):
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return []
    return [b.strip() for b in str(s).split(',') if b.strip() and b.strip().lower() != 'nan']


def _explode_bodies(df):
    rows = []
    for _, r in df.iterrows():
        for b in (_split_bodies(r.get('Responsible Body')) or ['(none)']):
            d = r.copy()
            d['Body'] = b
            d['Org'] = _org_of(b)
            rows.append(d)
    return pd.DataFrame(rows) if rows else df.assign(Body='', Org='')


def _md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def _pct(n, d):
    return f"{(n / d * 100):.0f}%" if d else "0%"


def _quarter_progress(label):
    m = re.match(r'Q([1-4])\s+(\d{4})', label or '')
    if not m:
        return None
    qn, yr = int(m.group(1)), int(m.group(2))
    start = datetime(yr, 3 * (qn - 1) + 1, 1)
    end = datetime(yr + 1, 1, 1) if qn == 4 else datetime(yr, 3 * qn + 1, 1)
    frac = (datetime.now() - start).total_seconds() / (end - start).total_seconds()
    return min(max(frac, 0.0), 1.0), start, end


def _chat_prepare_data(sheet_name, selected_quarter, selected_year, action_df, df_filtered=None):
    """Everything the chatbot answers from: action-plan records + live stock data + system plan."""
    records = load_expert_plan_records(
        sheet_name if sheet_name != "All" else None,
        selected_quarter if selected_quarter != "All" else None,
        selected_year if selected_year != "All" else None
    ) or []
    data = {'df': pd.DataFrame(), 'all_df': pd.DataFrame(), 'stock': pd.DataFrame(),
            'scope': sheet_name if sheet_name != "All" else "All Programs",
            'quarter_label': '', 'system': {}}

    if records:
        all_df = pd.DataFrame(records)
        all_df['_Timeliness'] = all_df.apply(
            lambda r: _timeliness_label(r.get('Status'), r.get('Due Date'), r.get('Completion Date')), axis=1)
        df = all_df
        if 'Quarter' in all_df.columns and 'Year' in all_df.columns:
            qo = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}
            key = pd.to_numeric(all_df['Year'], errors='coerce').fillna(0) * 10 + all_df['Quarter'].map(qo).fillna(0)
            best = key.idxmax()
            lq, ly = all_df.loc[best, 'Quarter'], all_df.loc[best, 'Year']
            df = all_df[(all_df['Quarter'] == lq) & (all_df['Year'] == ly)].copy()
            data['quarter_label'] = f"{lq} {ly}"
            all_df['QLabel'] = all_df['Year'].astype(str) + " " + all_df['Quarter'].astype(str)
        data['df'] = df
        data['all_df'] = all_df

    if df_filtered is not None and not df_filtered.empty and 'Material Description' in df_filtered.columns:
        cols = [c for c in ['Material Description', 'NSOH', 'AMC', 'NMOS', 'TMOS', 'Stock Status', 'Risk Type']
                if c in df_filtered.columns]
        st_df = df_filtered[cols].copy().rename(columns={'Material Description': 'Material'})
        for c in ('NSOH', 'AMC', 'NMOS', 'TMOS'):
            if c in st_df.columns:
                st_df[c] = pd.to_numeric(st_df[c], errors='coerce')
        data['stock'] = st_df

    if action_df is not None and not action_df.empty:
        data['system'] = {
            'materials_with_issues': int(action_df['Material'].nunique()),
            'by_problem': action_df['Identified Problem'].value_counts().to_dict(),
        }
    return data


# ----------------------------------------------------------------------------
# LLM context (used when ANTHROPIC_API_KEY is configured)
# ----------------------------------------------------------------------------
def _chat_context_text(data, max_rows=250):
    df, all_df, stock = data['df'], data['all_df'], data['stock']
    cut = lambda x, n=110: ('' if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))[:n]
    L = [f"Scope: {data['scope']} | Latest quarter in records: {data['quarter_label'] or 'n/a'} | "
         f"Today: {datetime.now().strftime('%Y-%m-%d')}"]
    prog = _quarter_progress(data['quarter_label'])
    if prog:
        L.append(f"Share of the quarter elapsed: {prog[0] * 100:.0f}%")

    if df.empty:
        L.append("ACTION PLAN: no expert action plan records for this selection.")
    else:
        total = len(df)
        done = int((df['Status'] == 'Completed').sum())
        ontime = int((df['_Timeliness'] == 'On Time').sum())
        L.append(f"ACTION PLAN (latest quarter): total={total}; completion rate={done / total * 100:.1f}% ({done}/{total}); "
                 f"on-time rate={ontime / total * 100:.1f}% ({ontime}/{total})")
        L.append("Status counts: " + ", ".join(f"{k}={v}" for k, v in df['Status'].value_counts().items()))
        L.append("Timeliness counts: " + ", ".join(f"{k}={v}" for k, v in df['_Timeliness'].value_counts().items()))
        if 'Program' in df.columns:
            g = df.groupby('Program').agg(
                total=('Status', 'size'), done=('Status', lambda s: int((s == 'Completed').sum())),
                overdue=('_Timeliness', lambda s: int((s == 'Overdue').sum())),
                ontime=('_Timeliness', lambda s: int((s == 'On Time').sum())))
            L.append("By program: " + "; ".join(
                f"{p}: total {r.total}, completed {r.done}, on-time {r.ontime}, overdue {r.overdue}" for p, r in g.iterrows()))
        ex = _explode_bodies(df)
        g = ex.groupby('Body').agg(
            total=('Status', 'size'), done=('Status', lambda s: int((s == 'Completed').sum())),
            overdue=('_Timeliness', lambda s: int((s == 'Overdue').sum())))
        L.append("By responsible body: " + "; ".join(
            f"{b}: total {r.total}, completed {r.done}, overdue {r.overdue}" for b, r in g.iterrows()))
        if not all_df.empty and 'QLabel' in all_df.columns:
            g = all_df.groupby('QLabel').agg(total=('Status', 'size'),
                                             done=('Status', lambda s: int((s == 'Completed').sum())))
            L.append("Quarterly trend (all quarters in selection): " + "; ".join(
                f"{q}: {r.done}/{r.total} completed" for q, r in g.iterrows()))
        L.append("RECORDS (Material | Program | Status | Timeliness | Responsible | Due | Completed on | Problem | Action):")
        for _, r in df.head(max_rows).iterrows():
            L.append(" | ".join([cut(r.get('Material'), 60), cut(r.get('Program'), 25), cut(r.get('Status'), 20),
                                 r['_Timeliness'], cut(r.get('Responsible Body'), 40),
                                 _fmt_date_pretty(r.get('Due Date')), _fmt_date_pretty(r.get('Completion Date')),
                                 cut(r.get('Identified Problem')), cut(r.get('Action Point'))]))
        if len(df) > max_rows:
            L.append(f"(+{len(df) - max_rows} more records not shown)")

    if not stock.empty and 'Stock Status' in stock.columns:
        L.append("STOCK (live): " + ", ".join(f"{k}={v}" for k, v in stock['Stock Status'].value_counts().items()))
        prob = stock[stock['Stock Status'].isin(['Stock Out', 'Understock']) |
                     stock.get('Risk Type', pd.Series('', index=stock.index)).fillna('').ne('')]
        L.append("Stock problem materials (Material | NSOH | AMC | NMOS | TMOS | Status | Risk):")
        for _, r in prob.sort_values('NMOS').head(100).iterrows():
            f = lambda v: '' if pd.isna(v) else f"{v:,.2f}"
            L.append(" | ".join([cut(r.get('Material'), 60), f(r.get('NSOH')), f(r.get('AMC')), f(r.get('NMOS')),
                                 f(r.get('TMOS')), cut(r.get('Stock Status'), 15), cut(r.get('Risk Type'), 25)]))
    if data['system']:
        L.append(f"SYSTEM-GENERATED PLAN: {data['system']['materials_with_issues']} materials with issues. "
                 + ", ".join(f"{k}={v}" for k, v in data['system']['by_problem'].items()))
    return "\n".join(L)


_CHAT_SYSTEM = (
    "You are the analyst assistant inside the FSPT Supply Planning Tool used by Ethiopia's pharmaceutical supply chain "
    "team. Answer questions about the Expert Action Plan, its follow-up and the stock position using ONLY the DATA "
    "below. Think step by step, do the arithmetic (counts, percentages, rankings, comparisons) and give a direct answer "
    "first, then brief supporting evidence. You may reason about causes, risks and priorities, and recommend next "
    "steps, but label inferences as such. Never invent materials, dates or numbers; if the data cannot answer, say what "
    "is missing.\n"
    "Definitions: completion rate = Completed / total action points. On-time rate = action points with timeliness "
    "'On Time' / total. Timeliness: On Time = completed on/before due date; Late = completed after due date; Overdue = "
    "not completed and past due; Not Yet Due = not completed, due in the future. Stock: NMOS<1 Stock Out, 1-6 Understock, "
    "6-18 Normal, >18 Overstock; min 6 months, max 18, reorder point 8 (Vaccine program: min 4, max 10, reorder point 6).\n"
    "Format: concise Markdown (short paragraphs, bullets, a small table when comparing).\n\nDATA:\n"
)


def _chat_llm_answer(question, history, context_text):
    """Answer from Claude, or None if there is no API key / library / the call failed."""
    try:
        api_key = st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        return None
    try:
        import anthropic
        try:
            model = st.secrets["CHATBOT_MODEL"]
        except Exception:
            model = "claude-sonnet-5-5"
        client = anthropic.Anthropic(api_key=api_key)
        msgs = [{"role": m["role"], "content": m["content"]} for m in history[-10:]
                if m["role"] in ("user", "assistant")]
        while msgs and msgs[0]["role"] != "user":
            msgs.pop(0)
        msgs.append({"role": "user", "content": question})
        resp = client.messages.create(model=model, max_tokens=1500,
                                      system=_CHAT_SYSTEM + context_text, messages=msgs)
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip() or None
    except Exception:
        return None


# ----------------------------------------------------------------------------
# Built-in reasoning engine (used when there is no API key)
# ----------------------------------------------------------------------------
def _chat_help():
    return (
        "I can answer questions about the action plan and stock for the current selection. Try:\n"
        "- **Counts & rates:** “How many action points are overdue?”, “What is the on-time rate?”, "
        "“What percentage is completed for Malaria?”\n"
        "- **Rankings & comparisons:** “Which program has the most overdue?”, “Which body is performing best?”, "
        "“Compare EPSS and MOH”\n"
        "- **Lists:** “List pending action points for EPSS_CMD”, “Show late items”\n"
        "- **Material look-up:** “Tell me about Rapid Diagnostic Test”\n"
        "- **Stock:** “Which materials are stocked out?”, “Lowest NMOS”, “Expiry risk materials”\n"
        "- **Judgement:** “Are we on track?”, “What should we prioritize?”, “Summarize the overall status”"
    )


def _chat_material_detail(mats, df, stock):
    out = []
    for m in mats[:3]:
        lines = [f"**{m}**"]
        if not stock.empty:
            s = stock[stock['Material'] == m]
            if not s.empty:
                r = s.iloc[0]
                f = lambda v: 'n/a' if pd.isna(v) else f"{v:,.2f}"
                risk = f" — ⚠️ {r.get('Risk Type')}" if str(r.get('Risk Type') or '').strip() else ""
                lines.append(f"- Stock: NSOH {f(r.get('NSOH'))}, AMC {f(r.get('AMC'))}, NMOS {f(r.get('NMOS'))}, "
                             f"TMOS {f(r.get('TMOS'))} → **{r.get('Stock Status', 'n/a')}**{risk}")
        recs = df[df['Material'] == m] if not df.empty else pd.DataFrame()
        if recs.empty:
            lines.append("- No action points recorded for it this quarter.")
        else:
            for _, r in recs.iterrows():
                lines.append(f"- {r.get('Identified Problem', '')} → {r.get('Action Point', '')} "
                             f"({r.get('Responsible Body', '')}; due {_fmt_date_pretty(r.get('Due Date'))}; "
                             f"{r.get('Status', '')} / {r['_Timeliness']})")
        out.append("\n".join(lines))
    return "\n\n".join(out)


def _chat_stock_answer(q, stock, want_count):
    if stock.empty or 'Stock Status' not in stock.columns:
        return "Stock data isn't available for the current selection."
    s = stock.copy()
    risk = s.get('Risk Type', pd.Series('', index=s.index)).fillna('')
    f = lambda v: 'n/a' if pd.isna(v) else f"{v:,.2f}"
    title = None
    if re.search(r'risk of stock', q):
        s = s[risk.isin(['Risk of Stock out', 'Critical Risk'])]; title = "at risk of stock-out"
    elif re.search(r'expir', q):
        s = s[risk.isin(['Expiry Risk', 'Critical Risk'])]; title = "with expiry risk"
    else:
        wanted = [n for n, p in [('Stock Out', r'stock ?out|stocked out|out of stock'), ('Understock', r'under ?stock'),
                                 ('Overstock', r'over ?stock'), ('Normal Stock', r'normal stock|well stocked')]
                  if re.search(p, q)]
        if wanted:
            s = s[s['Stock Status'].isin(wanted)]; title = "in " + " / ".join(wanted)
    if title is None and re.search(r'\b(lowest|least|highest|most|top|worst|best)\b', q):
        desc = bool(re.search(r'\b(highest|most|best)\b', q))
        s = s.sort_values('NMOS', ascending=not desc).head(10)
        rows = [[r['Material'], f(r.get('NMOS')), f(r.get('TMOS')), f(r.get('AMC')), r.get('Stock Status', '')]
                for _, r in s.iterrows()]
        return (f"**{'Highest' if desc else 'Lowest'} NMOS — top {len(rows)} materials**\n\n" +
                _md_table(["Material", "NMOS", "TMOS", "AMC", "Status"], rows))
    if title is None:
        dist = stock['Stock Status'].value_counts()
        text = (f"**Stock position — {len(stock)} materials**\n" +
                "\n".join(f"- {k}: {v} ({_pct(v, len(stock))})" for k, v in dist.items()))
        low = stock.sort_values('NMOS').head(5)
        text += "\n\nLowest NMOS:\n" + "\n".join(f"- {r['Material']}: {f(r['NMOS'])} months" for _, r in low.iterrows())
        return text
    n = len(s)
    if n == 0:
        return f"No materials are {title} right now. ✅"
    desc = bool(re.search(r'\b(highest|most|largest)\b', q))
    s = s.sort_values('NMOS', ascending=not desc)
    head = f"**{n} material(s) {title}** ({_pct(n, len(stock))} of {len(stock)})."
    if want_count:
        return head
    rows = [[r['Material'], f(r.get('NMOS')), f(r.get('TMOS')), f(r.get('AMC')), r.get('Stock Status', '')]
            for _, r in s.head(15).iterrows()]
    more = f"\n\n…and {n - 15} more." if n > 15 else ""
    return head + "\n\n" + _md_table(["Material", "NMOS", "TMOS", "AMC", "Status"], rows) + more


def _chat_priority(df, stock):
    out = []
    if not df.empty:
        open_ = df[df['Status'] != 'Completed'].copy()
        open_['_due'] = open_['Due Date'].apply(_parse_any_date)
        od = open_[open_['_Timeliness'] == 'Overdue'].sort_values('_due')
        today = datetime.now().date()
        soon = open_[(open_['_Timeliness'] == 'Not Yet Due') & open_['_due'].apply(
            lambda d: d is not None and (d - today).days <= 14)].sort_values('_due')
        if len(od):
            out.append(f"**1. Clear the {len(od)} overdue action point(s)** (oldest first):\n" + "\n".join(
                f"- {r['Material']} — {r.get('Identified Problem', '')} (Responsible: {r.get('Responsible Body', '')}; "
                f"was due {_fmt_date_pretty(r['Due Date'])}, {(today - r['_due']).days} days ago)"
                for _, r in od.head(8).iterrows()) + (f"\n- …and {len(od) - 8} more." if len(od) > 8 else ""))
        if len(soon):
            out.append(f"**2. Due within 14 days ({len(soon)}):**\n" + "\n".join(
                f"- {r['Material']} — due {_fmt_date_pretty(r['Due Date'])} ({r.get('Responsible Body', '')})"
                for _, r in soon.head(6).iterrows()))
        stuck = open_[open_['Status'].isin(['Pending', 'Initiated']) & (open_['_Timeliness'] != 'Overdue')]
        if len(stuck):
            out.append(f"**3. {len(stuck)} action point(s) not yet moving** (Pending/Initiated) — worth a follow-up "
                       "before they become overdue.")
    if not stock.empty and 'Stock Status' in stock.columns:
        so = stock[stock['Stock Status'] == 'Stock Out']
        if len(so):
            out.append(f"**4. {len(so)} stocked-out material(s):** " + ", ".join(so['Material'].head(6)) +
                       ("…" if len(so) > 6 else ""))
    return "\n\n".join(out) if out else "Nothing urgent: no overdue items, nothing due in the next 14 days and no stock-outs. ✅"


def _chat_on_track(df, data):
    total = len(df)
    done = int((df['Status'] == 'Completed').sum())
    rate = done / total * 100
    ontime = int((df['_Timeliness'] == 'On Time').sum())
    od = int((df['_Timeliness'] == 'Overdue').sum())
    prog = _quarter_progress(data['quarter_label'])
    lines = []
    if prog:
        exp = prog[0] * 100
        gap = rate - exp
        verdict = ("✅ **On track**" if gap >= -5 else "🟡 **Slightly behind**" if gap >= -20 else "🔴 **Behind schedule**")
        if gap >= -5 and total and od / total >= 0.2:
            verdict = "🟡 **Mixed signals**"
        lines.append(f"{verdict} — {data['quarter_label']} is {exp:.0f}% elapsed and {rate:.0f}% of action points "
                     f"({done}/{total}) are completed ({gap:+.0f} pts vs. a straight-line pace).")
    else:
        lines.append(f"{rate:.0f}% of action points ({done}/{total}) are completed.")
    lines.append(f"- On-time rate: {_pct(ontime, total)} ({ontime}/{total})")
    lines.append(f"- Overdue: {od}" + (" — these are what is pulling the plan behind." if od else " — none."))
    return "\n".join(lines)


def _chat_group_answer(q, scope, data, group, statuses, times, is_rate, sup, scope_desc):
    """Breakdown by program / body / organization / status / timeliness / quarter / material."""
    if group == 'Quarter':
        d = scope(data['all_df']); key = 'QLabel'
    else:
        d = scope(data['df'])
        key = {'Program': 'Program', 'Material': 'Material', 'Status': 'Status', 'Timeliness': '_Timeliness'}.get(group)
        if group in ('Body', 'Org'):
            d = _explode_bodies(d); key = group
    if d.empty:
        return "No action points match that scope."

    if group in ('Status', 'Timeliness'):
        vc = d[key].value_counts()
        return (f"**{group} breakdown{scope_desc}** — {len(d)} action points\n" +
                "\n".join(f"- {k}: {v} ({_pct(v, len(d))})" for k, v in vc.items()))

    match = pd.Series(True, index=d.index)
    if statuses:
        match &= d['Status'].isin(statuses)
    if times:
        match &= d['_Timeliness'].isin(times)
    d = d.assign(_match=match)
    g = d.groupby(key).agg(
        Total=('Status', 'size'), Matching=('_match', 'sum'),
        Completed=('Status', lambda s: int((s == 'Completed').sum())),
        OnTime=('_Timeliness', lambda s: int((s == 'On Time').sum())),
        Overdue=('_Timeliness', lambda s: int((s == 'Overdue').sum()))).reset_index()
    g['Completion'] = g['Completed'] / g['Total'] * 100
    g['OnTimeRate'] = g['OnTime'] / g['Total'] * 100
    g['Share'] = g['Matching'] / g['Total'] * 100

    timey = bool(re.search(r'on[- ]?time|timel', q))
    if statuses or times:
        sort_col, label = ('Share', "share") if is_rate else ('Matching', "count")
    elif is_rate or sup:
        sort_col, label = ('OnTimeRate', "on-time rate") if timey else ('Completion', "completion rate")
    else:
        sort_col, label = 'Total', "total"

    negative = bool((set(statuses) | set(times)) & _NEGATIVE_FILTERS)
    ascending = False
    if sup == 'min':
        ascending = True
    elif sup == 'worst':
        ascending = not negative
    elif sup == 'best':
        ascending = negative
    g = g.sort_values([sort_col, 'Total'], ascending=[ascending, False]).reset_index(drop=True)

    if group == 'Quarter':
        g = g.sort_values(key)

    filt = " ".join(list(statuses) + list(times)).strip()
    head = f"**{group} breakdown{scope_desc}**"
    if sup and len(g):
        top = g.iloc[0]
        val = (f"{top[sort_col]:.0f}%" if sort_col in ('Share', 'Completion', 'OnTimeRate') else f"{int(top[sort_col])}")
        kind = {"max": "highest", "min": "lowest", "best": "best", "worst": "worst"}[sup]
        if statuses or times:
            num = int(top['Matching'])
        elif sort_col == 'OnTimeRate':
            num = int(top['OnTime'])
        elif sort_col == 'Completion':
            num = int(top['Completed'])
        else:
            num = int(top['Total'])
        head = (f"**{top[key]}** has the {kind} {filt.lower() + ' ' if filt else ''}{label} ({val}) "
                f"— {num} of {int(top['Total'])} action points{scope_desc}.")

    cols = ["Total"] + (["Matching"] if (statuses or times) else []) + ["Completed", "Completion", "On-time", "Overdue"]
    headers = [group] + [c if c != 'Matching' else f"Match: {filt}" for c in cols]
    rows = []
    for _, r in g.head(15).iterrows():
        row = [r[key], int(r['Total'])]
        if statuses or times:
            row.append(int(r['Matching']))
        row += [int(r['Completed']), f"{r['Completion']:.0f}%", f"{r['OnTimeRate']:.0f}%", int(r['Overdue'])]
        rows.append(row)
    return head + "\n\n" + _md_table(headers, rows)


def _chat_rule_based_answer(question, data, prev_question=None):
    """Understands filters (status, timeliness, program, body, material), intents (count, rate, list, rank,
    compare, stock, priority, on-track, material look-up) and follow-ups such as “and for MOH?”."""
    df, stock = data['df'], data['stock']
    q = question.lower().strip()
    if prev_question and re.match(r'^(and|also|what about|how about|then)\b', q):
        q = prev_question.lower() + ' ' + q

    if re.search(r'^(hi|hello|hey|good (morning|afternoon|evening))\b', q) and len(q.split()) <= 4:
        return "Hello! Ask me anything about the action plan or stock — for example *“Which program has the most overdue?”* or *“Are we on track?”*"
    if re.search(r'\bthank', q):
        return "You're welcome! Anything else you'd like to know?"
    if re.search(r'\bhelp\b|what can you (do|answer)|how (do|can) i (use|ask)', q):
        return _chat_help()

    # ---- stock questions (work even when there are no action-plan records)
    material_names = sorted(set(df['Material'].dropna()) | set(stock['Material'].dropna() if not stock.empty else []))
    is_count = bool(re.search(r'how many|number of|\bcount\b', q))
    stock_intent = bool(re.search(_STOCK_RE, q))

    # ---- filters
    statuses, tmp = [], q
    for name, pat in _STATUS_PATTERNS:
        if re.search(pat, tmp):
            statuses.append(name)
            tmp = re.sub(pat, ' ', tmp)
    times = [name for name, pat in _TIME_PATTERNS if re.search(pat, q)]
    if 'Late' in times and 'Overdue' in times:
        times.remove('Late')

    programs = []
    if not df.empty:
        programs = [p for p in df['Program'].dropna().unique() if re.search(r'\b' + re.escape(p.lower()) + r'\b', q)]
        programs = [p for p in programs if not any(p != o and p.lower() in o.lower() for o in programs)]
    all_bodies = sorted({b for s in (df['Responsible Body'].dropna() if not df.empty else []) for b in _split_bodies(s)})
    body_hits = [b for b in all_bodies if b.lower() in q or b.lower().replace('_', ' ') in q]
    org_hits = [] if body_hits else [o for o, pat in (('EPSS', r'\bepss\b'), ('MOH', r'\bmoh\b'),
                                                        ('MSH_SCS', r'\bmsh\b')) if re.search(pat, q)]
    extra_stop = {w for p in (df['Program'].dropna().unique() if not df.empty else []) for w in re.findall(r'[a-z]{4,}', p.lower())}
    extra_stop |= {w for b in all_bodies for w in re.findall(r'[a-z]{4,}', b.lower())}
    toks = [t for t in re.findall(r'[a-z0-9][a-z0-9\-/]{3,}', q) if t not in _CHAT_STOPWORDS and t not in extra_stop]
    mats = [m for m in material_names if toks and any(t in m.lower() for t in toks)]
    if len(mats) == len(material_names):
        mats = []

    wants_detail = bool(re.search(r'\b(about|detail|details|info|tell me|status of|what is|what\'s|how is|show me)\b', q)) or stock_intent

    if mats and len(mats) <= 3 and (wants_detail or not (statuses or times)) and not is_count:
        return _chat_material_detail(mats, df, stock)
    if stock_intent and not (statuses or times):
        return _chat_stock_answer(q, stock, is_count)

    if df.empty:
        return "There are no Expert Action Plan records for the current selection yet."

    # ---- scope
    def scope(d):
        d = d.copy()
        if programs:
            d = d[d['Program'].isin(programs)]
        if mats:
            d = d[d['Material'].isin(mats)]
        if body_hits:
            d = d[d['Responsible Body'].apply(lambda s: any(b in _split_bodies(s) for b in body_hits))]
        elif org_hits:
            d = d[d['Responsible Body'].apply(lambda s: any(_org_of(b) in org_hits for b in _split_bodies(s)))]
        return d

    scope_bits = programs + body_hits + org_hits + [f"“{m}”" if len(mats) == 1 else f"{len(mats)} matching materials" for m in mats[:1]]
    scope_desc = (" for " + ", ".join(scope_bits)) if scope_bits else ""
    base = scope(df)
    if base.empty:
        return f"No action points found{scope_desc}."
    match = pd.Series(True, index=base.index)
    if statuses:
        match &= base['Status'].isin(statuses)
    if times:
        match &= base['_Timeliness'].isin(times)
    sub = base[match]
    filt_txt = " & ".join(statuses + times)
    n_all, n_sub = len(base), len(sub)

    sup = None
    if re.search(r'\b(most|highest|largest|biggest|top|maximum|max|more)\b', q): sup = 'max'
    if re.search(r'\b(least|lowest|fewest|smallest|minimum|min|less)\b', q): sup = 'min'
    if re.search(r'\bbest\b', q): sup = 'best'
    if re.search(r'\bworst\b|\bweakest\b|\bstruggling\b', q): sup = 'worst'
    is_rate = bool(re.search(r'\brate\b|percent|percentage|proportion|share|how much|%|how well|performing|performance', q))

    group = None
    if re.search(r'\b(by|per|each|every|across|which|what)\s+(program|programme)s?\b|\bprograms?\b.*\b(compare|comparison|breakdown)\b', q) or \
            (sup and re.search(r'\bprograms?\b', q) and not programs):
        group = 'Program'
    elif re.search(r'\b(by|per|each|every|across|which|what)\s+(organi[sz]ation|org|institution|agency)s?\b', q):
        group = 'Org'
    elif re.search(r'\b(by|per|each|every|across|which|what)\s+(responsible|body|bodies|team|unit|owner)\b|\bwho\b.*\b(most|least|best|worst|highest|lowest|more|less)\b|\bresponsible bod', q) \
            and not re.search(r'\blist|show\b', q):
        group = 'Body'
    elif re.search(r'\b(compare|comparison|versus|vs)\b', q) and (len(body_hits) + len(org_hits) >= 2):
        group = 'Org' if org_hits else 'Body'
    elif re.search(r'\b(by|per)\s+status\b|status (breakdown|distribution)|breakdown of status', q):
        group = 'Status'
    elif re.search(r'\b(by|per)\s+timeliness\b|timeliness (breakdown|distribution)', q):
        group = 'Timeliness'
    elif re.search(r'\b(by|per|each|across)\s+quarter|\btrend\b|over time|quarter on quarter|previous quarters?', q):
        group = 'Quarter'
    elif re.search(r'\b(by|per|each|which|what)\s+materials?\b', q) and (sup or is_count):
        group = 'Material'

    # compare two named groups explicitly -> restrict to those groups
    if group in ('Org', 'Body') and (body_hits or org_hits) and re.search(r'\b(compare|versus|vs)\b', q):
        def scope(d, _b=body_hits, _o=org_hits):  # noqa: F811 - show every named group, not only intersection
            d = d.copy()
            if programs:
                d = d[d['Program'].isin(programs)]
            return d
        scope_desc = (" for " + ", ".join(programs)) if programs else ""
        res = _chat_group_answer(q, scope, data, group, statuses, times, is_rate, sup, scope_desc)
        keep = set(body_hits or org_hits)
        lines = [ln for i, ln in enumerate(res.split("\n")) if i < 4 or any(ln.startswith(f"| {k} ") for k in keep) or not ln.startswith("|")]
        return "\n".join(lines)

    # ---- judgement intents
    if re.search(r'on track|are we (behind|ahead|doing)|how are we doing|behind schedule|will we (finish|complete)|on schedule', q) and not group:
        return _chat_on_track(base, data)
    if re.search(r'priorit|urgent|most important|where (should|do) (we|i) (focus|start)|focus on|escalat|attention|what (should|needs?) (we|i|to)', q):
        return _chat_priority(base, stock)
    if group:
        return _chat_group_answer(q, scope, data, group, statuses, times, is_rate, sup, scope_desc)

    # ---- counts / rates / lists on the filtered set
    if (is_rate or is_count) and not (statuses or times):
        done = int((base['Status'] == 'Completed').sum())
        ontime = int((base['_Timeliness'] == 'On Time').sum())
        od = int((base['_Timeliness'] == 'Overdue').sum())
        if is_count and not is_rate:
            return f"There are **{n_all}** action points{scope_desc} in {data['quarter_label']}."
        if re.search(r'on[- ]?time|timel', q):
            return (f"**On-time rate{scope_desc}: {_pct(ontime, n_all)}** ({ontime} of {n_all}). "
                    f"{od} overdue, {int((base['_Timeliness'] == 'Late').sum())} completed late.")
        return (f"**Completion rate{scope_desc}: {_pct(done, n_all)}** ({done} of {n_all}). "
                f"On-time rate: {_pct(ontime, n_all)}; overdue: {od}.")

    if statuses or times:
        if is_rate:
            return f"**{_pct(n_sub, n_all)}** of action points{scope_desc} are {filt_txt} ({n_sub} of {n_all})."
        head = f"**{n_sub}** of {n_all} action point(s){scope_desc} are **{filt_txt}** ({_pct(n_sub, n_all)})."
        if is_count or n_sub == 0:
            return head if n_sub else f"No action points{scope_desc} are {filt_txt}. ✅"
        rows = [[r['Material'], r.get('Responsible Body', ''), _fmt_date_pretty(r.get('Due Date')),
                 r.get('Status', ''), r['_Timeliness']] for _, r in sub.head(12).iterrows()]
        more = f"\n\n…and {n_sub - 12} more." if n_sub > 12 else ""
        return head + "\n\n" + _md_table(["Material", "Responsible", "Due", "Status", "Timeliness"], rows) + more

    if re.search(r'\b(list|show|display|give me|which|what are|name)\b', q) and (programs or body_hits or org_hits or mats):
        rows = [[r['Material'], r.get('Identified Problem', ''), r.get('Responsible Body', ''),
                 _fmt_date_pretty(r.get('Due Date')), r.get('Status', '')] for _, r in base.head(12).iterrows()]
        more = f"\n\n…and {n_all - 12} more." if n_all > 12 else ""
        return f"**{n_all} action point(s){scope_desc}**\n\n" + _md_table(
            ["Material", "Problem", "Responsible", "Due", "Status"], rows) + more

    # ---- default: overall summary of the (scoped) data
    done = int((base['Status'] == 'Completed').sum())
    ontime = int((base['_Timeliness'] == 'On Time').sum())
    od = int((base['_Timeliness'] == 'Overdue').sum())
    out = (f"**{data['scope']}{scope_desc if scope_desc and scope_desc != ' for ' + data['scope'] else ''} — "
           f"{data['quarter_label']} summary**\n"
           f"- Total action points: **{n_all}**\n"
           f"- Completion rate: **{_pct(done, n_all)}** ({done}/{n_all})\n"
           f"- On-time rate: **{_pct(ontime, n_all)}** ({ontime}/{n_all})\n"
           "- Status: " + ", ".join(f"{k} {v}" for k, v in base['Status'].value_counts().items()) + "\n"
           "- Timeliness: " + ", ".join(f"{k} {v}" for k, v in base['_Timeliness'].value_counts().items()))
    if od:
        out += f"\n\n⚠️ {od} action point(s) are overdue. Ask *“What should we prioritize?”* for the plan of attack."
    if data['system']:
        out += (f"\n\n**System-generated plan:** {data['system']['materials_with_issues']} materials with issues.")
    if not re.search(r'summar|overview|overall|big picture', q):
        out += "\n\n*I wasn't sure what you meant, so here is the overall picture. Type “help” to see what I can answer.*"
    return out


def _chat_queue_prompt(text):
    st.session_state.chat_pending = text


def render_chatbot(sheet_name, selected_quarter, selected_year, action_df, df_filtered=None):
    if 'chat_messages' not in st.session_state:
        st.session_state.chat_messages = [{
            "role": "assistant",
            "content": "Hi! Ask me anything about the action plan or stock for the current selection — counts, "
                       "rates, rankings, comparisons, a material's status, or what to prioritize. "
                       "Try *“Which program has the most overdue?”* or *“Are we on track?”* (type **help** for more)."
        }]

    has_key = False
    try:
        has_key = bool(st.secrets["ANTHROPIC_API_KEY"])
    except Exception:
        pass

    try:
        float_box = st.container(key="fspt_chat_float")
    except TypeError:  # old Streamlit without keyed containers: falls back to inline
        float_box = st.container()
    with float_box, st.popover("💬 Chatbot"):
        st.markdown("**💬 FSPT Assistant** — ask a question, get an answer")
        st.caption("AI mode on — answers any question about your data." if has_key else
                   "Built-in analyst mode (add ANTHROPIC_API_KEY to secrets for free-form AI answers).")

        q1, q2 = st.columns(2)
        with q1:
            st.button("📊 Overall summary", key="chat_q1", width='stretch',
                      on_click=_chat_queue_prompt, args=("Summarize the overall status",))
        with q2:
            st.button("🎯 What to prioritize?", key="chat_q2", width='stretch',
                      on_click=_chat_queue_prompt, args=("What should we prioritize?",))
        q3, q4 = st.columns(2)
        with q3:
            st.button("⏱️ Are we on track?", key="chat_q3", width='stretch',
                      on_click=_chat_queue_prompt, args=("Are we on track?",))
        with q4:
            if st.button("🗑️ Clear chat", key="chat_clear", width='stretch'):
                st.session_state.pop('chat_messages', None)
                st.rerun()

        with st.form("fspt_chat_form", clear_on_submit=True):
            typed_text = st.text_input("Request", key="fspt_chat_text", label_visibility="collapsed",
                                       placeholder="Type your request here…")
            sent = st.form_submit_button("Send ➤", width='stretch', type="primary")
        typed = typed_text.strip() if (sent and typed_text) else None
        prompt = st.session_state.pop('chat_pending', None) or typed

        if prompt:
            data = _chat_prepare_data(sheet_name, selected_quarter, selected_year, action_df, df_filtered)
            history = list(st.session_state.chat_messages)
            prev_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), None)
            st.session_state.chat_messages.append({"role": "user", "content": prompt})
            answer = _chat_llm_answer(prompt, history, _chat_context_text(data)) if has_key else None
            if not answer:
                answer = _chat_rule_based_answer(prompt, data, prev_user)
            st.session_state.chat_messages.append({"role": "assistant", "content": answer})

        with st.container(height=360):
            for m in st.session_state.chat_messages:
                with st.chat_message(m["role"]):
                    st.markdown(m["content"])


# ============================================================================
# SELECTION PANEL (sidebar, below Main Tabs)
# ============================================================================
def _render_selection_panel(program_only=False):
    sheet_id_amc = "14VvZ7IyOmpM4SZrY5_ArHDgLkeFN4inW"
    google_sheets = load_google_sheets(sheet_id_amc)

    has_data = False
    if google_sheets:
        for key, df in google_sheets.items():
            if not df.empty:
                has_data = True
                break

    if not has_data:
        st.warning("⚠️ Could not load program data. Using fallback.")
        if st.session_state.get("_gs_error"):
            st.caption(f"Reason: {st.session_state['_gs_error']}")
        program_list = ["All", "Malaria", "HIV", "TB", "OI and Hepatitis", "Nutrition", "Lab TB", "HIV Lab"]
    else:
        program_list = ["All"] + list(google_sheets.keys()) if google_sheets else ["All"]

    if not is_admin():
        user_programs = get_user_program_access()
        if user_programs and "All" not in user_programs:
            program_list = [p for p in program_list if p in user_programs]
            if not program_list:
                st.warning("You don't have access to any programs.")
                st.stop()

    PROGRAM_HIERARCHY = {
        "OI and Hepatitis": {"subcategories": ["AHD", "Hepatitis", "OI", "STI"], "is_parent": True},
        "TB": {"subcategories": ["Drug Susceptible -TB Medicine (DS-TB)", "Drug Resisitance -TB Medicine (DR-TB)", "Leprosy Medicines", "Nutrition"], "is_parent": True},
        "Lab TB": {"subcategories": ["TB diagnostics& Laboratory reagent", "TB Lab Supplies"], "is_parent": True},
        "HIV Lab": {"subcategories": ["HIV VL Reagents", "CD4 ,AHD &HIV RTKs"], "is_parent": True}
    }

    with st.container(border=True):
        st.markdown('<div class="sb-group-title" style="border-bottom:none;padding-bottom:0;margin-bottom:14px;">🎯 Selection</div>', unsafe_allow_html=True)
        cols = [st.container() for _ in range(5)]  # stacked (lives in the sidebar)

        _prog_choices = [p for p in program_list if p != "All"]
        _prev = [p for p in (_prog_list(st.session_state.selected_program) or []) if p in _prog_choices]
        with cols[0]:
            _chosen = st.multiselect(
                "Select Program(s)",
                _prog_choices,
                default=_prev,
                placeholder="All programs",
                key="main_sel_program_multi",
            )
        if not _chosen or len(_chosen) == len(_prog_choices) and len(_prog_choices) > 1:
            sheet_name = "All"
        else:
            sheet_name = MULTI_SEP.join([p for p in _prog_choices if p in _chosen])
        st.session_state.selected_program = sheet_name

        if program_only:
            # Demand Forecasting Tool: Program is the only selector
            st.session_state.selected_subcategory = "All"
            return sheet_name, "All", "All", "All"

        col_idx = 1
        if len(_chosen) == 1 and _chosen[0] in PROGRAM_HIERARCHY and PROGRAM_HIERARCHY[_chosen[0]]["is_parent"]:
            subcategory_options = ["All"] + PROGRAM_HIERARCHY[_chosen[0]]["subcategories"]
            with cols[col_idx]:
                subcategory_filter = st.selectbox(
                    "Subcategory",
                    subcategory_options,
                    index=subcategory_options.index(st.session_state.selected_subcategory)
                          if st.session_state.selected_subcategory in subcategory_options else 0,
                    key="main_sel_subcategory"
                )
            col_idx += 1
            st.session_state.selected_subcategory = subcategory_filter
        else:
            subcategory_filter = "All"
            st.session_state.selected_subcategory = "All"

        quarter_options = ["All", "Q1", "Q2", "Q3", "Q4"]
        with cols[col_idx]:
            selected_quarter = st.selectbox(
                "Select Quarter",
                quarter_options,
                index=quarter_options.index(st.session_state.selected_quarter)
                      if st.session_state.selected_quarter in quarter_options else 0,
                key="main_sel_quarter"
            )
        st.session_state.selected_quarter = selected_quarter
        col_idx += 1

        current_year = datetime.now().year
        year_options = ["All"] + list(range(current_year - 5, current_year + 2))
        with cols[col_idx]:
            selected_year = st.selectbox(
                "Select Year",
                year_options,
                index=year_options.index(st.session_state.selected_year)
                      if st.session_state.selected_year in year_options else 0,
                key="main_sel_year"
            )
        st.session_state.selected_year = selected_year
        col_idx += 1

    return sheet_name, subcategory_filter, selected_quarter, selected_year


def main():
    _EMB = bool(st.session_state.get("_unified_shell"))   # embedded in app.py (one login, one sidebar)
    if not _EMB:
        st.set_page_config(
            page_title="FSPT – Forecasting and Supply Planning Tool",
            layout="wide",
            initial_sidebar_state="expanded"
        )

    # ============================================================
    # SESSION STATE INITIALIZATION
    # ============================================================
    if 'action_plan_tab' not in st.session_state:
        st.session_state.action_plan_tab = "📋 All Issues"
    if 'expert_plan_records' not in st.session_state:
        st.session_state.expert_plan_records = []
    if 'edit_record_id' not in st.session_state:
        st.session_state.edit_record_id = None
    if 'clear_form' not in st.session_state:
        st.session_state.clear_form = False
    if 'selected_program' not in st.session_state:
        st.session_state.selected_program = "All"
    if 'selected_subcategory' not in st.session_state:
        st.session_state.selected_subcategory = "All"
    if 'selected_material_for_expert' not in st.session_state:
        st.session_state.selected_material_for_expert = None
    if 'status_filter' not in st.session_state:
        st.session_state.status_filter = None
    if 'show_status_table' not in st.session_state:
        st.session_state.show_status_table = False
    if 'confirm_delete' not in st.session_state:
        st.session_state.confirm_delete = False
    if 'show_material_info' not in st.session_state:
        st.session_state.show_material_info = False
    if 'selected_quarter' not in st.session_state:
        st.session_state.selected_quarter = "All"
    if 'selected_year' not in st.session_state:
        st.session_state.selected_year = "All"
    if 'selected_status' not in st.session_state:
        st.session_state.selected_status = "All"
    if 'is_authenticated' not in st.session_state:
        st.session_state.is_authenticated = False
    if 'user' not in st.session_state:
        st.session_state.user = None
    if 'show_admin_page' not in st.session_state:
        st.session_state.show_admin_page = False
    if 'show_profile_page' not in st.session_state:
        st.session_state.show_profile_page = False
    if 'data_loaded' not in st.session_state:
        st.session_state.data_loaded = False
    if 'view_system_action' not in st.session_state:
        st.session_state.view_system_action = "Table"
    if 'force_password_reset' not in st.session_state:
        st.session_state.force_password_reset = False
    if 'summary_card_sel' not in st.session_state:
        st.session_state.summary_card_sel = None
    if 'current_page' not in st.session_state:
        st.session_state.current_page = "Action Plan Dashboard"

    inject_custom_css()
    inject_javascript()

    if not require_auth():
        return

    current_user = st.session_state.get('user') or {}
    needs_forced_reset = (
        st.session_state.get('force_password_reset', False)
        or has_approved_password_reset(current_user.get('id'))
    )
    if needs_forced_reset and not _EMB:
        if render_forced_password_reset():
            st.stop()

    if st.session_state.get('show_profile_page', False) and not _EMB:
        render_profile_page()
        st.stop()

    if st.session_state.get('show_admin_page', False) and is_admin() and not _EMB:
        render_admin_page()
        st.stop()

    # Small gap between sidebar and main panel — main tool only
    # (login, profile and admin pages keep their normal margins)
    st.markdown("""
    <style>
    [data-testid="stMainBlockContainer"], .block-container {
        padding-left: 3.2rem !important;
        padding-right: 1rem !important;
        padding-top: 0.5rem !important;
    }
    [data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-right: 0 !important; }
    </style>
    """, unsafe_allow_html=True)

    _u = st.session_state.get('user') or {}
    _welcome_name = _html.escape(str(_u.get('full_name') or _u.get('email') or '').strip())
    _welcome_html = (
        f'<div style="margin-top:6px; font-size:1.1rem; color:#ffffff;">'
        f'👋 Welcome, <b>{_welcome_name}</b></div>' if (_welcome_name and not _EMB) else ''
    )
    _app_title = ("📈 DEMAND FORECASTING TOOL"
                  if _EMB and st.session_state.get("active_section") == "forecasting"
                  else "📦 SUPPLY PLANNING TOOL")
    st.markdown(f"""
    <style>
        .app-header h1.app-title-animated {{
            color: #ffffff !important;
            display: inline-block;
            animation: titleFloat 3.5s ease-in-out infinite,
                       titleGlow 3.5s ease-in-out infinite;
        }}
        @keyframes titleFloat {{
            0%, 100% {{ transform: translateY(0); }}
            50%      {{ transform: translateY(-3px); }}
        }}
        @keyframes titleGlow {{
            0%, 100% {{ text-shadow: 0 0 4px rgba(255,255,255,0.20); }}
            50%      {{ text-shadow: 0 0 14px rgba(255,255,255,0.65); }}
        }}
        @media (prefers-reduced-motion: reduce) {{
            .app-header h1.app-title-animated {{ animation: none; }}
        }}
    </style>
    <div class="app-header fade-in">
        <h1 class="app-title-animated">{_app_title}</h1>
        {_welcome_html}
    </div>
    """, unsafe_allow_html=True)

    # ============================================================
    # SIDEBAR
    # ============================================================
    with (st.session_state.get("_sb_slot") if _EMB and st.session_state.get("_sb_slot") is not None else st.sidebar):
        # FSPT title (only word at top of sidebar)
        if not _EMB:
            st.markdown('<div class="fspt-sidebar-title">FSPT</div>',
                        unsafe_allow_html=True)
            st.markdown("---")

            # ---------------- GROUP 1: SUB-TOOLS ----------------
            with _sb_group("🗂️", "Sub-Tools"):
                active_section = _render_section_switcher()
        else:
            # the module is chosen in the shell's "Modules" list
            active_section = st.session_state.get("active_section", "supply_planning")

        # ---------------- GROUP 1a: MAIN TABS ----------------
        MAIN_TABS_ALL = [
            ("AP Dashboard", "Action Plan Dashboard"),
            ("Historical Data", "Historical Data"),
            ("Expert Action Plan", "Expert Action Plan"),
            ("AP Progress Review", "AP Progress Review"),
            ("System Action Plan", "System Generated Action Plan"),
        ]

        available_main_tabs = []
        if active_section == "supply_planning":
            _user_tabs = _expand_legacy_tabs(get_user_tab_access())
            if _user_tabs and "All" not in _user_tabs:
                available_main_tabs = [(l, k) for l, k in MAIN_TABS_ALL if k in _user_tabs]
            else:
                available_main_tabs = MAIN_TABS_ALL

            _valid_keys = [k for _l, k in available_main_tabs]
            if _valid_keys and st.session_state.get("current_page") not in _valid_keys:
                st.session_state.current_page = _valid_keys[0]

            with _sb_group("📑", "Main Tabs"):
                if available_main_tabs:
                    for label, key in available_main_tabs:
                        # Highlight the active tab
                        btn_type = "primary" if st.session_state.get("current_page") == key else "secondary"
                        if st.button(label, key=f"btn_nav_{key}", width='stretch', type=btn_type):
                            st.session_state.current_page = key
                            st.rerun()
                else:
                    st.caption("No tabs assigned. Contact your administrator.")
        else:
            st.session_state.current_page = "Forecasting"

        st.markdown('<div style="margin-top: 14px;"></div>', unsafe_allow_html=True)

        # ---------------- GROUP 1b: SELECTION (below Main Tabs) ----------------
        if _EMB and active_section == "forecasting":
            sheet_name, subcategory_filter, selected_quarter, selected_year = _render_selection_panel(program_only=True)
        else:
            sheet_name, subcategory_filter, selected_quarter, selected_year = _render_selection_panel()

        if not _EMB:
            # Spacer pushes Admin & Account toward the bottom of the sidebar
            st.markdown('<div style="height: max(40px, calc(100vh - 560px));"></div>', unsafe_allow_html=True)

            # ---------------- GROUP 2: ADMIN & ACCOUNT ----------------
            with _sb_group("⚙️", "Admin & Account"):
                if is_admin():
                    if st.button("🔐 Admin Panel", width='stretch', type="primary"):
                        st.session_state.show_admin_page = True
                        st.session_state.show_profile_page = False
                        st.rerun()
                    if st.session_state.get('show_admin_page', False):
                        st.info("📋 Admin Panel is open")
                        if st.button("← Back to Tool", width='stretch'):
                            st.session_state.show_admin_page = False
                            st.rerun()

                if st.button("🔄 Refresh Data", width='stretch', type="primary"):
                    st.cache_data.clear()
                    st.session_state.data_loaded = False
                    st.rerun()

                if st.button("👤 Profile", width='stretch', type="primary"):
                    st.session_state.show_profile_page = True
                    st.session_state.show_admin_page = False
                    st.rerun()

                if st.button("🚪 Logout", width='stretch'):
                    logout()

    # ============================================================
    # DATA LOADING
    # ============================================================
    if not st.session_state.data_loaded:
        with st.spinner(""):
            load_all_data_cached()
            st.session_state.data_loaded = True

    df_filtered = get_filtered_data(sheet_name, subcategory_filter, _user_programs_key())
    if df_filtered.empty:
        st.error("No data available for the selected filters.")
        st.stop()

    # ============================================================
    # DATA COMPUTATION
    # ============================================================
    ordered_materials_tuple = get_program_materials(sheet_name, _user_programs_key())

    issue_pivot = compute_issue_pivot(ordered_materials_tuple)
    nsoh_pivot = compute_nsoh_pivot()
    consumption_pivot = compute_consumption_pivot(ordered_materials_tuple)
    deliveries_pivot = compute_new_deliveries_pivot(ordered_materials_tuple)

    def move_avg_to_end(df, avg_col):
        if not df.empty and avg_col in df.columns:
            cols = [c for c in df.columns if c != avg_col] + [avg_col]
            return df[cols]
        return df

    issue_pivot = move_avg_to_end(issue_pivot, 'A_AMC')
    nsoh_pivot = move_avg_to_end(nsoh_pivot, 'A_NSOH')
    consumption_pivot = move_avg_to_end(consumption_pivot, 'A_Consumption')
    deliveries_pivot = move_avg_to_end(deliveries_pivot, 'A_Deliveries')

    issue_pivot = order_df_by_program(issue_pivot, ordered_materials_tuple, 'Material Description')
    nsoh_pivot = order_df_by_program(nsoh_pivot, ordered_materials_tuple, 'Material Description')
    consumption_pivot = order_df_by_program(consumption_pivot, ordered_materials_tuple, 'Material Description')
    deliveries_pivot = order_df_by_program(deliveries_pivot, ordered_materials_tuple, 'Material Description')

    supply_df, supply_plan = compute_supply_plan(df_filtered)
    material_problems, action_df = compute_action_plan(df_filtered)

    st.session_state.expert_plan_records = load_expert_plan_records(
        sheet_name if sheet_name != "All" else None,
        selected_quarter if selected_quarter != "All" else None,
        selected_year if selected_year != "All" else None
    )

    # ============================================================
    # CHATBOT
    # ============================================================
    render_chatbot(sheet_name, selected_quarter, selected_year, action_df, df_filtered)

    # ============================================================
    # RENDER — 2 INDEPENDENT SECTIONS
    # ============================================================
    if active_section == "supply_planning":
        if not available_main_tabs:
            st.warning("You don't have access to any Supply Planning tabs. Please contact your administrator.")
        else:
            _tab_keys = [_key for _lbl, _key in available_main_tabs]
            _tab_key = st.session_state.get("current_page")
            if _tab_key not in _tab_keys:
                _tab_key = _tab_keys[0]
                st.session_state.current_page = _tab_key

            # Main-panel tab bar: one bold button per tab, spread over the full width.
            # Shares st.session_state.current_page with the sidebar buttons.
            _tab_cols = st.columns(len(available_main_tabs))
            for _col, (_lbl, _key) in zip(_tab_cols, available_main_tabs):
                with _col:
                    if st.button(_lbl, key=f"main_tab_{_key}", width='stretch',
                                 type="primary" if _key == _tab_key else "secondary"):
                        st.session_state.current_page = _key
                        st.rerun()

            # Show the selected tab
            if _tab_key == "Historical Data":
                st.markdown(f"## 📊 {sheet_name if sheet_name != 'All' else 'All Programs'} Historical Data")
                render_unified_historical_table(
                    df_filtered, issue_pivot, nsoh_pivot, consumption_pivot, deliveries_pivot,
                    ordered_materials_tuple, sheet_name)

            elif _tab_key == "Expert Action Plan":
                st.markdown(f"## 📋 {sheet_name if sheet_name != 'All' else 'All Programs'} Expert Action Plan")
                render_expert_action_plan_with_status(
                    df_filtered, material_problems, action_df, sheet_name, nsoh_pivot,
                    selected_quarter, selected_year, deliveries_pivot=deliveries_pivot)

            elif _tab_key == "Action Plan Dashboard":
                render_ap_progress_follow_up(sheet_name, selected_quarter, selected_year,
                                             st.session_state.selected_status)

            elif _tab_key == "AP Progress Review":
                render_ap_progress_review(sheet_name, selected_quarter, selected_year, df_filtered)

            elif _tab_key == "System Generated Action Plan":
                render_supply_planning_exercise(
                    df_filtered, supply_df, supply_plan, ordered_materials_tuple, sheet_name, action_df)
                st.markdown("---")
                render_system_generated_action_plan(action_df, material_problems, sheet_name)
    else:
        render_forecasting_section(issue_pivot, sheet_name)


if __name__ == "__main__":
    main()
