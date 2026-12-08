"""Morbidity-based forecasting for malaria medicines and RDTs.
Defaults follow the 2026/27-2029/30 national quantification report."""
import pandas as pd
import streamlit as st

YEARS = ["2026/27", "2027/28", "2028/29", "2029/30"]

# key: (label, default). Keys ending in _pct are entered as percentages.
GROUPS = {
    "Cases": {
        "avg_cases": ("3-year average treated cases (DHIS2)", 7_840_033),
        "incomplete_pct": ("Report incompleteness %", 18.0),
        "special_cases": ("Special population cases", 549_738),
    },
    "Species and severity": {
        "pf_pct": ("P. falciparum %", 62.0), "pv_pct": ("P. vivax %", 33.0),
        "mix_pct": ("Mixed %", 5.0), "uncomp_pct": ("Uncomplicated %", 90.0),
        "ipd_pct": ("Severe, admitted %", 2.0), "eopd_pct": ("Severe, emergency OPD %", 8.0),
        "eopd_true_pct": ("Emergency cases counted as severe %", 50.0),
        "al62_pct": ("Pf + mixed treated with AL 6x2 %", 18.3),
        "u7_pct": ("P. vivax under 7 years %", 22.0),
    },
    "Treatment": {
        "vials": ("Artesunate vials per severe case", 10.0),
        "hp": ("Health posts", 15_531), "supp_packs": ("Suppository packs of 2 per HP", 2),
        "cq_tabs": ("Chloroquine tablets per vivax patient (confirm)", 10.0),
        "pq_pf_tabs": ("Primaquine tablets per Pf/mixed patient (confirm)", 2.0),
        "pq_pv_tabs": ("Primaquine tablets per vivax patient (confirm)", 28.0),
        "fail_pct": ("AL treatment failure %", 2.0),
        "dha_child_pct": ("DHA-PPQ paediatric share %", 18.7),
    },
    "Pregnancy": {
        "population": ("Total population", 111_666_526), "wcba_pct": ("Women of childbearing age %", 23.4),
        "preg_pct": ("Pregnancy rate %", 3.3), "mip_pct": ("Malaria prevalence in pregnancy %", 12.72),
        "preg_pv_pct": ("Vivax + mixed in pregnancy %", 38.0), "cq_preg_tabs": ("Prophylaxis tablets per woman", 104),
    },
    "Diagnosis": {
        "tpr_pct": ("Test positivity rate %", 35.0), "rdt_pct": ("Tests done by RDT %", 70.0),
        "special_tests": ("Special population suspected cases", 1_570_679),
    },
}

# Values that differ by year
YEARLY = {
    "Case reduction %": [10, 40, 70, 90],
    "Household members tested": [594_120, 892_080, 1_190_040, 1_388_680],
    "RDA population": [443_680, 460_720, 477_760, 489_120],
    "tMDA population": [339_825, 433_050, 526_275, 588_425],
}


def forecast(p, yearly):
    """p: dict of assumptions (percentages as 0-100). yearly: DataFrame, rows=YEARLY, cols=YEARS.
    Returns (cases summary, commodity quantities in packs)."""
    f = {k: (v / 100 if k.endswith("_pct") else v) for k, v in p.items()}
    baseline = f["avg_cases"] * (1 + f["incomplete_pct"]) + f["special_cases"]
    cases_out, qty = {}, {}
    for y in YEARS:
        col = yearly[y]
        cases = baseline * (1 - col["Case reduction %"] / 100)
        uncomp = cases * f["uncomp_pct"]
        pf_mix = uncomp * (f["pf_pct"] + f["mix_pct"])
        pv = uncomp * f["pv_pct"]
        pv_young = pv * f["u7_pct"]
        severe = cases * (f["ipd_pct"] + f["eopd_pct"] * f["eopd_true_pct"])
        pregnant = (f["population"] * f["wcba_pct"] * f["preg_pct"]
                    * f["mip_pct"] * f["preg_pv_pct"])
        dha = cases * f["fail_pct"] + col["RDA population"] + col["tMDA population"]
        general_tests = cases / f["tpr_pct"]
        rdt = ((general_tests + f["special_tests"]) * f["rdt_pct"]
               + col["Household members tested"])
        cases_out[y] = {"Total cases": cases, "Uncomplicated": uncomp,
                        "Severe (for artesunate)": severe, "RDT tests": rdt}
        qty[y] = {
            "AL 6x2 (pack of 30)": (pf_mix * f["al62_pct"] + pv_young) / 30,
            "AL 6x4 (pack of 30)": pf_mix * (1 - f["al62_pct"]) / 30,
            "Artesunate 60mg (vial)": severe * f["vials"],
            "Artesunate 100mg supp (pack of 2)": f["hp"] * f["supp_packs"],
            "Chloroquine 250mg (pack of 100)":
                ((pv - pv_young) * f["cq_tabs"] + pregnant * f["cq_preg_tabs"]) / 100,
            "Primaquine 7.5mg (pack of 100)":
                (pf_mix * f["pq_pf_tabs"] + (pv - pv_young) * f["pq_pv_tabs"]) / 100,
            "DHA/PPQ 20/160mg (pack of 6)": dha * f["dha_child_pct"],
            "DHA/PPQ 40/320mg (pack of 9)": dha * (1 - f["dha_child_pct"]),
            "Malaria RDT (kit of 25)": rdt / 25,
        }
    return pd.DataFrame(cases_out).round(), pd.DataFrame(qty).round()


def render_morbidity_section():
    st.markdown("## 🦟 Morbidity-based forecasting: Malaria")
    st.caption("Defaults come from the national quantification report. Edit any value and results update.")

    p = {k: v[1] for g in GROUPS.values() for k, v in g.items()}
    up = st.file_uploader("Optional: DHIS2 annual cases (CSV with columns Year, Cases)", type="csv")
    if up is not None:
        try:
            data = pd.read_csv(up)
            p["avg_cases"] = int(round(pd.to_numeric(data["Cases"]).tail(3).mean()))
            st.success(f"Average of the last {min(3, len(data))} rows: {p['avg_cases']:,}")
        except (KeyError, ValueError):
            st.error("The file needs a numeric 'Cases' column. Using the default value.")

    for tab, (name, fields) in zip(st.tabs(list(GROUPS)), GROUPS.items()):
        with tab:
            cols = st.columns(3)
            for i, (key, (label, _)) in enumerate(fields.items()):
                # key includes the default so an uploaded file refreshes the box
                p[key] = cols[i % 3].number_input(
                    label, min_value=type(p[key])(0), value=p[key], key=f"mb_{key}_{p[key]}")

    st.markdown("#### Yearly assumptions")
    yearly = st.data_editor(pd.DataFrame(YEARLY, index=YEARS).T, width="stretch", key="mb_yearly")

    if abs(p["pf_pct"] + p["pv_pct"] + p["mix_pct"] - 100) > 0.01:
        st.error("P. falciparum, P. vivax and mixed must add up to 100%.")
        return
    if p["tpr_pct"] <= 0 or yearly.isna().any().any():
        st.error("Positivity rate must be above 0 and yearly values cannot be blank.")
        return

    cases, qty = forecast(p, yearly)
    st.markdown("#### Cases and tests")
    st.dataframe(cases.style.format("{:,.0f}"), width="stretch")
    st.markdown("#### Forecast quantities (packs)")
    st.dataframe(qty.style.format("{:,.0f}"), width="stretch")
    st.download_button("Download forecast CSV", qty.to_csv().encode("utf-8"),
                       "malaria_morbidity_forecast.csv", "text/csv")

    st.markdown("#### Compare with consumption forecast")
    year = st.selectbox("Year", YEARS, key="mb_year")
    comp = pd.DataFrame({"Morbidity": qty[year], "Consumption": float("nan")})
    if year == YEARS[0]:  # Holt-Winters results from the report
        for item, v in zip(comp.index[[0, 1, 2, 4, 5, 8]],
                           [88_232, 370_027, 1_271_581, 278_838, 593_807, 777_459]):
            comp.loc[item, "Consumption"] = v
    comp = st.data_editor(comp, disabled=["Morbidity"], width="stretch", key=f"mb_comp_{year}")
    result = comp.assign(**{"Difference %": (comp["Morbidity"] / comp["Consumption"].where(
        comp["Consumption"] > 0) - 1) * 100})
    st.dataframe(result.style.format("{:,.0f}", na_rep="-"), width="stretch")
