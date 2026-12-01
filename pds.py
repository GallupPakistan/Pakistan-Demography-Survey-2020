import streamlit as st
import streamlit.components.v1 as components 
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os
import numpy as np
import warnings
from io import BytesIO

# --- 0. CONFIGURATION & STYLE ---
warnings.filterwarnings("ignore")
st.set_page_config(page_title="PDS 2020 Dashboard", layout="wide", page_icon="🇵🇰")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# =============================================================================
# ⚙️ DATA MAPPING CONFIGURATION
# =============================================================================
ROSTER_MAPPING = {
    "Age": "AGE_IN_YEARS",
    "Marital Status": "MARITAL_STATUS",
    "Education": "EDUCATION",
    "Can Read": "LITERACY_CAN_READ",
    "Can Write": "LITERACY_CAN_WRITE",
    "Relation to Head": "REL_TO_HEAD"
}
# =============================================================================

# --- JS HEARTBEAT ---
components.html("""
    <script>
        setInterval(function() {
            try { window.parent.dispatchEvent(new Event('resize')); } 
            catch(e) { window.dispatchEvent(new Event('resize')); }
        }, 500);
    </script>
""", height=0, width=0)

# --- CSS STYLING ---
st.markdown("""
    <style>
    .block-container { max-width: 100vw !important; padding: 1rem 2rem; }
    div[data-testid="metric-container"] {
        background-color: white; border: 1px solid #e0e0e0; padding: 15px; border-radius: 8px;
        box-shadow: 2px 2px 5px rgba(0,0,0,0.05);
    }
    .stTabs [data-baseweb="tab-list"] { gap: 20px; }
    .stTabs [data-baseweb="tab"] { height: 50px; background-color: #f0f2f6; border-radius: 5px; }
    .stTabs [aria-selected="true"] { background-color: #fff; border-bottom: 3px solid #0068c9; }
    h3 { border-bottom: 2px solid #f0f2f6; padding-bottom: 10px; margin-top: 20px; }
    .stPlotlyChart { width: 100% !important; display: block !important; }
    .info-box { background-color: #e8f4f8; padding: 15px; border-radius: 5px; margin-bottom: 20px; border-left: 5px solid #0068c9; }
    </style>
""", unsafe_allow_html=True)

st.title("📊 Pakistan Demographic Survey (PDS) 2020")
st.caption("Source: Pakistan Bureau of Statistics (PBS)")

# --- 1. DATA LOADER ---
@st.cache_data(show_spinner="Processing PDS Data...", ttl=3600)
def load_dataset(file_type):
    files = {"Births": "BIRTH.csv", "Deaths": "DEATH.csv", "Fertility": "FERTILITY.csv"}
    codebooks = {"Births": "BIRTH_CODE_BOOK.csv", "Deaths": "DEATH_CODE_BOOK.csv", "Fertility": "FERTILITY_CODE_BOOK.csv"}
    
    main_path = os.path.join(BASE_DIR, files.get(file_type))
    cb_path = os.path.join(BASE_DIR, codebooks.get(file_type))
    roster_path = os.path.join(BASE_DIR, "ROSTER.csv")
    
    if not os.path.exists(main_path): return None
    
    # 1. Load Main Data
    df = pd.read_csv(main_path, dtype=str, encoding="utf-8-sig")
    df.columns = df.columns.str.strip().str.upper()
    
    # 2. Merge Roster (Demographics)
    # Deceased persons are not household roster members, so Deaths is not merged with the roster
    # (joining SR_NO to ID_CODE attached a living member's age/education to the deceased).
    if file_type != "Deaths" and os.path.exists(roster_path):
        try:
            roster = pd.read_csv(roster_path, dtype=str, encoding="utf-8-sig")
            roster.columns = roster.columns.str.strip().str.upper()
            
            # --- ROBUST KEY MATCHING LOGIC ---
            # 1. Standardize HCODE (The Household ID)
            if "HCODE" in df.columns and "HCODE" in roster.columns:
                df["HCODE"] = df["HCODE"].astype(str).str.strip()
                roster["HCODE"] = roster["HCODE"].astype(str).str.strip()
            
            # 2. Identify the Person ID in the Main File (Births/Deaths)
            possible_ids = ["ID_CODE", "WOMEN_ID", "M_ID", "MEMBER_ID"]
            main_id_col = next((c for c in possible_ids if c in df.columns), None)
            
            # 3. Identify the Person ID in the Roster (Usually ID_CODE)
            roster_id_col = "ID_CODE" if "ID_CODE" in roster.columns else next((c for c in roster.columns if "ID" in c), None)

            # 4. Execute Merge if keys found
            if main_id_col and roster_id_col:
                try:
                    df["JOIN_KEY_TEMP"] = pd.to_numeric(df[main_id_col], errors='coerce').fillna(-1).astype(int).astype(str)
                    roster["JOIN_KEY_TEMP"] = pd.to_numeric(roster[roster_id_col], errors='coerce').fillna(-1).astype(int).astype(str)
                except:
                    df["JOIN_KEY_TEMP"] = df[main_id_col].astype(str).str.strip()
                    roster["JOIN_KEY_TEMP"] = roster[roster_id_col].astype(str).str.strip()
                
                df = df.merge(
                    roster, 
                    left_on=["HCODE", "JOIN_KEY_TEMP"], 
                    right_on=["HCODE", "JOIN_KEY_TEMP"], 
                    how="left", 
                    suffixes=("", "_ROSTER")
                )
                df.drop(columns=["JOIN_KEY_TEMP"], inplace=True)
            else:
                print(f"Merge Failed: Could not identify ID columns. Main: {main_id_col}, Roster: {roster_id_col}")
            
        except Exception as e: print(f"Roster Merge Error: {e}")

    # 3. Province Logic
    if "HCODE" in df.columns:
        def get_prov(code):
            try:
                first = str(code).strip()[0]
                return {
                    '1': 'Khyber Pakhtunkhwa', '2': 'Punjab', '3': 'Sindh', '4': 'Balochistan', 
                    '5': 'Islamabad', '6': 'Khyber Pakhtunkhwa', '7': 'Gilgit-Baltistan', '8': 'Azad Kashmir'
                }.get(first, "Unknown")
            except: return "Unknown"
        df["Province"] = df["HCODE"].apply(get_prov)

    # 4. Apply Codebooks
    if os.path.exists(cb_path):
        try:
            try: cb = pd.read_csv(cb_path, encoding='utf-8')
            except: cb = pd.read_csv(cb_path, encoding='latin1')
            rename_dict = {}
            for _, row in cb.iterrows():
                c_col = next((c for c in cb.columns if "Variable_Name" in c), None)
                l_col = next((c for c in cb.columns if "Variable_Lable" in c), None)
                if c_col and l_col:
                    rename_dict[str(row[c_col]).strip()] = f"{str(row[l_col]).strip()} ({str(row[c_col]).strip()})"
            df.rename(columns=rename_dict, inplace=True)
        except: pass

    return df

def to_excel(df):
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=True, sheet_name='Sheet1')
    return output.getvalue()

# --- HELPER: FIXED COLUMN FINDER ---
def find_best_column(df, key, keywords):
    """Finds the best matching column for a variable (Direct -> Roster -> Fuzzy Search)."""
    
    # 1. Direct Check (Exact Code Match)
    if key in df.columns: return key
    
    # 2. Roster Suffix Check
    roster_key = f"{key}_ROSTER"
    if roster_key in df.columns: return roster_key
    
    # 3. Fuzzy Search (Strict)
    for col in df.columns:
        for k in keywords:
            if k in col:
                return col
    return None

@st.cache_data(show_spinner=False)
def load_health_microdata():
    """Raw birth/death records for the Health & Delivery charts (unweighted)."""
    def _read(fn, cols):
        path = os.path.join(BASE_DIR, fn)
        if not os.path.exists(path): return None
        return pd.read_csv(path, dtype=str, usecols=cols, encoding="utf-8-sig")
    return (_read("BIRTH.csv", ["BIRTH_PLACE", "PERSON_ASSIS_DELIVERY"]),
            _read("DEATH.csv", ["DEATH_PLACE"]))

def share_table(series, rename=None):
    s = series.dropna().astype(str).str.strip()
    s = s[s != ""].replace(rename or {})
    out = (s.value_counts(normalize=True) * 100).round(1).reset_index()
    out.columns = ["Category", "Percent"]
    return out

tab1, tab2 = st.tabs(["📑 Key Insights", "🔍 Microdata Explorer"])

# =============================================================================
# TAB 1: EXECUTIVE SUMMARY
# =============================================================================
with tab1:
    try:
        st.link_button("📥 Download Questionnaire (PDF)", "https://www.pbs.gov.pk/wp-content/uploads/2020/07/QUESTIONNAIRE.pdf")
        st.markdown("---")
        
        st.markdown("### 🇵🇰 1. National Vital Rates (2020)")
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Crude Birth Rate", "27.0", "Per 1000")
        k2.metric("Crude Death Rate", "6.7", "Per 1000")
        k3.metric("Growth Rate", "2.0%", "Natural")
        k4.metric("Total Fertility", "3.7", "Kids/Woman")
        k5.metric("Life Expectancy", "65.0", "Years")
        st.caption("PBS PDS-2020: Tables 3.6 (CBR), 3.4 (CDR), 3.7 (natural increase), 3.2 (TFR), 3.12 (life expectancy).")
        st.markdown("---")

        st.markdown("### 📈 2. Population Dynamics")
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Natural Growth Rate")
            fig_growth = go.Figure(go.Indicator(
                mode="gauge+number", value=2.0, number={'valueformat': '.1f'}, title={'text': "Rate (%)"},
                gauge={'axis': {'range': [0, 4]}, 'bar': {'color': "#00CC96"},
                       'steps': [{'range': [0, 1.5], 'color': "#e6f9f3"}, {'range': [1.5, 3.0], 'color': "#b3eddb"}]}
            ))
            fig_growth.update_layout(height=280, margin=dict(t=30, b=10, l=30, r=30))
            st.plotly_chart(fig_growth, use_container_width=True)
        with c2:
            st.subheader("Sex Ratio")
            fig_sex = go.Figure(go.Indicator(mode="number+delta", value=103, title={"text": "Males per 100 Females"}, delta={'reference': 100, 'relative': False, 'suffix': " (Excess Males)"}))
            fig_sex.update_layout(height=300)
            st.plotly_chart(fig_sex, use_container_width=True)
            st.caption("PBS Table 3.14: Pakistan 103, Urban 104, Rural 102.")
        st.markdown("---")

        st.markdown("### 🏠 3. Household & Fertility")
        r3_1, r3_2 = st.columns([2, 1])
        with r3_1:
            st.subheader("Household Size (Urban vs Rural)")
            hh_data = pd.DataFrame({"Persons": ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10+"], "Urban": [1.3, 5.9, 9.1, 15.0, 19.1, 17.9, 12.9, 7.5, 4.2, 7.1], "Rural": [1.2, 6.2, 9.3, 13.4, 16.6, 16.2, 13.1, 9.2, 5.5, 9.4]})
            fig_hh = px.bar(hh_data.melt(id_vars="Persons", var_name="Region", value_name="Percentage"), x="Persons", y="Percentage", color="Region", barmode="group", text="Percentage", color_discrete_map={"Urban": "#1f77b4", "Rural": "#2ca02c"})
            fig_hh.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
            # Treat household sizes as categories so "10+" is drawn (otherwise 1-9 become numbers and 10+ is dropped)
            fig_hh.update_xaxes(type="category", categoryorder="array", categoryarray=list(hh_data["Persons"]))
            st.plotly_chart(fig_hh, use_container_width=True)
            st.caption("PBS Table 3.17, % of households by size.")
        with r3_2:
            st.subheader("Fertility Curve (ASFR)")
            fig_asfr = px.area(pd.DataFrame({"Age Group": ["15-19", "20-24", "25-29", "30-34", "35-39", "40-44", "45-49"], "Rate": [41, 176, 215, 164, 94, 38, 16]}), x="Age Group", y="Rate", markers=True)
            fig_asfr.update_traces(line_color="#AB63FA", fillcolor="rgba(171, 99, 250, 0.2)")
            fig_asfr.update_layout(height=400, yaxis_title="Births per 1000 Women")
            st.plotly_chart(fig_asfr, use_container_width=True)
            st.caption("PBS Table 3.1, Pakistan (national) ASFR per 1,000 women.")
        st.markdown("---")

        st.markdown("### 🏥 4. Health & Delivery Statistics")
        st.caption("These three charts are not published in the PBS PDS-2020 report. They are calculated from the "
                   "PDS-2020 microdata files (births and deaths reported for 2018–2020) as unweighted sample shares.")
        births_raw, deaths_raw = load_health_microdata()
        r4_1, r4_2, r4_3 = st.columns(3)
        with r4_1:
            st.subheader("Place of Delivery")
            if births_raw is not None:
                bp = share_table(births_raw["BIRTH_PLACE"], {
                    "Privatet Hospital/Facility": "Private Hospital",
                    "Government Hospital/Facility": "Govt Hospital",
                })
                fig_del = px.pie(bp, names="Category", values="Percent", hole=0.5, color_discrete_sequence=px.colors.qualitative.Pastel)
                fig_del.update_traces(textposition='inside', textinfo='percent+label')
                st.plotly_chart(fig_del, use_container_width=True)
                st.caption(f"n = {len(births_raw):,} births in sample")
            else: st.info("BIRTH.csv not found.")
        with r4_2:
            st.subheader("Birth Assistance")
            if births_raw is not None:
                ba = share_table(births_raw["PERSON_ASSIS_DELIVERY"], {
                    "Midwife/Trained Dai/Traditional Birth Attendant": "Midwife/Dai/TBA",
                    "Family Member/Relative/Neighbor": "Family/Relative",
                })
                fig_assist = px.pie(ba, names="Category", values="Percent", hole=0.6, color_discrete_sequence=px.colors.sequential.RdBu)
                fig_assist.update_traces(textposition='inside', textinfo='percent+label')
                st.plotly_chart(fig_assist, use_container_width=True)
                st.caption(f"n = {len(births_raw):,} births in sample")
            else: st.info("BIRTH.csv not found.")
        with r4_3:
            st.subheader("Place of Death")
            if deaths_raw is not None:
                dp = share_table(deaths_raw["DEATH_PLACE"], {
                    "Hospital/Clinic/Dispensary": "Hospital/Clinic",
                    "Others (Specify)": "Other",
                })
                fig_death = px.bar(dp, x="Category", y="Percent", text="Percent", color="Category")
                fig_death.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
                fig_death.update_layout(showlegend=False, xaxis_title="Location")
                st.plotly_chart(fig_death, use_container_width=True)
                st.caption(f"n = {len(deaths_raw):,} deaths in sample")
            else: st.info("DEATH.csv not found.")
        st.markdown("---")

        st.markdown("### 📋 5. Regional Vital Rates Summary")
        st.table(pd.DataFrame({
            "Indicator": ["Crude Birth Rate", "Crude Death Rate", "Infant Mortality Rate", "Natural Growth Rate"],
            "Urban":    ["23.0", "6.6", "50", "1.64%*"],
            "Rural":    ["29.0", "6.7", "59", "2.23%*"],
            "Pakistan": ["27.0", "6.7", "56", "2.0%"],
        }))
        st.caption("Source: PBS PDS-2020 Tables 3.6, 3.4, 3.9 and 3.7. "
                   "*PBS publishes natural growth for Pakistan only; urban and rural values are derived here as (CBR − CDR) / 10.")
    except Exception as e: st.error(f"Error loading charts: {e}")

# =============================================================================
# TAB 2: MICRODATA EXPLORER
# =============================================================================
with tab2:
    st.sidebar.markdown("# 📌 START HERE")
    dataset_choice = st.sidebar.radio("Choose Category:", ["Births", "Deaths", "Fertility"])
    
    # --- IMPORTANT NOTE ---
    st.markdown("""
        <div class="info-box">
            <h4>ℹ️ About These Numbers (Sample vs. Population)</h4>
            <p>The numbers shown below are <b>Sample Counts</b> from the households interviewed during the survey. 
            They are <b>NOT</b> total population figures for the entire province or country. 
            <br><i>(e.g., A count of 8,000 births represents the sample, not the millions of actual births).</i></p>
        </div>
    """, unsafe_allow_html=True)
    
    df = load_dataset(dataset_choice)
    
    if df is not None:
        # --- FILTERS ---
        st.sidebar.markdown("---")
        st.sidebar.header("🔍 Filter Data")
        
        all_provs = sorted(df["Province"].unique()) if "Province" in df.columns else []
        sel_prov = st.sidebar.multiselect("Select Province:", all_provs, default=all_provs,
                                          help="PDS-2020 covers the four provinces only (ICT, AJK and GB are not in the survey).")
        mask = df["Province"].isin(sel_prov) if "Province" in df.columns else np.ones(len(df), dtype=bool)
        
        st.sidebar.markdown("### 👤 Demographic Filters")
        
        # --- DYNAMIC DEMOGRAPHIC FINDER ---
        demo_cols = {}
        for label, key in ROSTER_MAPPING.items():
            # Smart Keywords
            if "WRITE" in key: keywords = ["WRITE"]
            elif "READ" in key: keywords = ["READ"]
            else: keywords = [key, key.split('_')[0], label.upper()]
            
            found_col = find_best_column(df, key, keywords)
            if found_col:
                demo_cols[label] = found_col
                
                if label == "Age":
                    try:
                        df[found_col] = pd.to_numeric(df[found_col], errors='coerce')
                        valid_ages = df[found_col].dropna()
                        if not valid_ages.empty:
                            min_age, max_age = int(valid_ages.min()), int(valid_ages.max())
                            age_label = {"Births": "Mother's Age", "Fertility": "Woman's Age", "Deaths": "Age at Death"}.get(dataset_choice, label)
                            age_range = st.sidebar.slider(f"{age_label} Range:", min_value=min_age, max_value=max_age, value=(min_age, max_age),
                                                          help="Defaults to the full range found in the data. Records with no age are kept until you narrow the range.")
                            if age_range != (min_age, max_age):
                                mask = mask & (df[found_col] >= age_range[0]) & (df[found_col] <= age_range[1])
                    except: pass
                else:
                    unique_vals = df[found_col].unique()
                    clean_options = sorted([str(x) for x in unique_vals if str(x).lower() not in ['nan', 'none', '', ' ']])
                    sel_demo = st.sidebar.multiselect(f"{label}:", clean_options, key=f"filter_{label}")
                    if sel_demo:
                        mask = mask & df[found_col].astype(str).isin(sel_demo)
        
        filtered_df = df[mask]
        
        m1, m2, m3 = st.columns(3)
        m1.metric("Filtered Records", f"{len(filtered_df):,.0f}")
        m2.metric("Dataset Type", dataset_choice)
        m3.metric("Coverage", f"{len(sel_prov)} Regions")
        st.markdown("---")
        
        # --- COLUMN SELECTION ---
        exclude = ["HCODE", "SR_NO", "WOMEN_ID", "ID_CODE", "Province", "PROVINCE", "M_ID", "JOIN_KEY"]
        cols = [c for c in df.columns if not any(x in c.upper() for x in exclude)]
        
        # Defaults
        def_idx = 0
        if dataset_choice == "Births":
            def_idx = next((i for i, c in enumerate(cols) if "PERSON_ASSIS_DELIVERY" in c), 0)
        elif dataset_choice == "Deaths":
            def_idx = next((i for i, c in enumerate(cols) if "DEATH_CAUSE" in c), 0)

        # =================================================================
        # SECTION 1: OVERVIEW & GENERAL MAP
        # =================================================================
        c_left, c_right = st.columns([1, 1])
        
        with c_left:
            st.subheader("1️⃣ Variable Analysis")
            target_col = st.selectbox("Select Variable to Analyze:", cols, index=def_idx)
            
            if not filtered_df.empty:
                counts = filtered_df[target_col].value_counts(normalize=True).reset_index()
                counts.columns = [target_col, "Proportion"]
                counts["Percent"] = (counts["Proportion"] * 100).round(1)
                
                val_options = counts[target_col].tolist()
                
                if len(counts) > 15:
                    fig = px.bar(counts.head(15), x="Percent", y=target_col, orientation='h', text="Percent", color="Percent")
                else:
                    fig = px.pie(counts, names=target_col, values="Percent", hole=0.4)
                st.plotly_chart(fig, use_container_width=True)
            else: st.info("No data.")

        with c_right:
            st.subheader("🗺️ General Geographic Distribution")
            if "Province" in filtered_df.columns and not filtered_df.empty:
                prov_counts = filtered_df["Province"].value_counts().reset_index()
                prov_counts.columns = ["Province", "Count"]
                prov_counts["Percent"] = (prov_counts["Count"] / prov_counts["Count"].sum() * 100).round(1)
                
                fig_map = px.treemap(
                    prov_counts, path=["Province"], values="Count", color="Count",
                    color_continuous_scale="Blues", title=f"Total {dataset_choice} by Province",
                    custom_data=["Count", "Percent"]
                )
                fig_map.update_traces(
                    texttemplate="%{label}<br>Count: %{customdata[0]:,}<br>%{customdata[1]}%",
                    textinfo="none"
                )
                st.plotly_chart(fig_map, use_container_width=True)
            else: st.warning("No data for map.")

        # =================================================================
        # SECTION 2: DEEP DIVE DRILL-DOWN
        # =================================================================
        if not filtered_df.empty and 'val_options' in locals():
            st.markdown("---")
            st.subheader("2️⃣ Deep Dive: Specific Category Analysis")
            
            target_val = st.selectbox(f"Select a category from '{target_col}' to drill down:", val_options)
            filtered_df["IS_TARGET"] = filtered_df[target_col].astype(str) == str(target_val)
            st.info(f"Showing detailed breakdown for: **{target_val}**")

            # ROW A: Drill-Down Map
            prov_grp = filtered_df[filtered_df["IS_TARGET"] == True]["Province"].value_counts().reset_index()
            prov_grp.columns = ["Province", "Count"]
            
            prov_totals = filtered_df["Province"].value_counts().reset_index()
            prov_totals.columns = ["Province", "Total"]
            
            prov_final = prov_totals.merge(prov_grp, on="Province", how="left").fillna(0)
            prov_final["Rate"] = (prov_final["Count"] / prov_final["Total"] * 100).round(1)
            prov_final["Count"] = prov_final["Count"].astype(int)
            
            fig_deep_map = px.treemap(
                prov_final, path=["Province"], values="Count", color="Rate",
                color_continuous_scale="Viridis", custom_data=["Count", "Rate"],
                title=f"Where is '{target_val}' most common? (Size=Total, Color=Rate%)"
            )
            fig_deep_map.update_traces(
                texttemplate="%{label}<br>Count: %{customdata[0]:,}<br>Rate: %{customdata[1]}%",
                textinfo="none"
            )
            st.plotly_chart(fig_deep_map, use_container_width=True)

            # --- DYNAMIC LABELS ---
            context_label = "Mother's" if dataset_choice in ["Births", "Fertility"] else "Deceased's"
            clean_label = context_label.lower().replace("'s", "")
            
            def plot_rate_by_cat(df, cat_col, title, color_seq):
                if cat_col in df.columns:
                    grp = df.groupby(cat_col)["IS_TARGET"].agg(['sum', 'count']).reset_index()
                    grp["Percent"] = (grp["sum"] / grp["count"] * 100).round(1)
                    grp = grp.sort_values("Percent", ascending=False).head(10)
                    
                    fig = px.bar(grp, x=cat_col, y="Percent", text="Percent", title=title,
                                 color="Percent", color_continuous_scale=color_seq)
                    fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
                    fig.update_layout(height=350, yaxis_title="% Share")
                    return fig
                return None

            # ROW B: 3 Charts
            r1c1, r1c2, r1c3 = st.columns(3)

            # Chart 1: Education
            edu_col = demo_cols.get("Education")
            if edu_col:
                fig1 = plot_rate_by_cat(filtered_df, edu_col, f"By {context_label} Education", "Blues")
                r1c1.plotly_chart(fig1, use_container_width=True)
                r1c1.caption(f"Shows the education level of the {clean_label} for this category.")
            elif dataset_choice == "Deaths": r1c1.info("Education is not recorded for deceased persons.")
            else: r1c1.warning("Education data missing (Check if Roster Merged)")

            # Chart 2: Age
            age_col = demo_cols.get("Age")
            if age_col:
                try:
                    temp_df = filtered_df.copy()
                    temp_df["AGE_NUM"] = pd.to_numeric(temp_df[age_col], errors='coerce')
                    temp_df["Age Group"] = pd.cut(temp_df["AGE_NUM"], bins=[0,15,25,35,45,60,200], right=False, labels=["0-14","15-24","25-34","35-44","45-59","60+"])
                    fig2 = plot_rate_by_cat(temp_df, "Age Group", f"By {context_label} Age", "Reds")
                    r1c2.plotly_chart(fig2, use_container_width=True)
                    r1c2.caption(f"Shows the age group of the {clean_label} for this category.")
                except: r1c2.warning("Age data error")
            else: r1c2.warning("Age data missing")

            # Chart 3: Marital Status
            mar_col = demo_cols.get("Marital Status")
            if mar_col:
                fig3 = plot_rate_by_cat(filtered_df, mar_col, f"By {context_label} Marital Status", "Purples")
                r1c3.plotly_chart(fig3, use_container_width=True)
                r1c3.caption(f"Marital status breakdown.")
            else: r1c3.info("Marital data missing")

            # ROW C: 3 Charts
            r2c1, r2c2, r2c3 = st.columns(3)

            # Chart 4: Can Read
            read_col = demo_cols.get("Can Read")
            if read_col:
                fig4 = plot_rate_by_cat(filtered_df, read_col, f"By Literacy (Reading)", "Teal")
                r2c1.plotly_chart(fig4, use_container_width=True)
                r2c1.caption(f"Literacy (Reading ability).")
            else: r2c1.info("Literacy data missing")

            # Chart 5: Can Write
            write_col = demo_cols.get("Can Write")
            if write_col:
                fig5 = plot_rate_by_cat(filtered_df, write_col, f"By Literacy (Writing)", "Oranges")
                r2c2.plotly_chart(fig5, use_container_width=True)
                r2c2.caption(f"Literacy (Writing ability).")
            else: r2c2.info("Writing data missing")

            # Chart 6: Relation to Head
            rel_col = demo_cols.get("Relation to Head")
            if rel_col:
                fig6 = plot_rate_by_cat(filtered_df, rel_col, f"Relation to Household Head", "Magenta")
                r2c3.plotly_chart(fig6, use_container_width=True)
                r2c3.caption(f"Relationship to the head of the household.")
            else: r2c3.info("Relation data missing")

        # =================================================================
        # SECTION 3: CROSS TABULATION
        # =================================================================
        st.markdown("---")
        st.subheader("⚔️ Cross-Tabulation Analysis")
        ct_1, ct_2, ct_3 = st.columns(3)
        
        idx_r, idx_c = 0, 1
        if dataset_choice == "Births":
            idx_r = next((i for i, c in enumerate(cols) if "BIRTH_NATURE" in c), 0)
            idx_c = next((i for i, c in enumerate(cols) if "PERSON_ASSIS_DELIVERY" in c), 1)
        elif dataset_choice == "Deaths":
            idx_r = next((i for i, c in enumerate(cols) if "DEATH_PLACE" in c), 0)
            idx_c = next((i for i, c in enumerate(cols) if "GENDER" in c), 1)
        elif dataset_choice == "Fertility":
            idx_r = next((i for i, c in enumerate(cols) if "AGE_AT_FIRST_MARRIAGE" in c), 0)
            idx_c = next((i for i, c in enumerate(cols) if "GIVEN_LIVE_BIRTH" in c), 1)
        
        row_v = ct_1.selectbox("Row Variable", cols, index=idx_r, key="ct_row")
        col_v = ct_2.selectbox("Column Variable", cols, index=idx_c, key="ct_col")
        calc = ct_3.radio("Calculation", ["Counts", "Row %", "Column %"], index=1, horizontal=True)
        
        if row_v and col_v and not filtered_df.empty:
            if row_v == col_v: st.warning("⚠️ Please select different variables.")
            else:
                try:
                    ct_raw = filtered_df[[row_v, col_v]].copy()
                    bad = ["#NULL!", "nan", "None", "Unknown", "DK", "NR"]
                    ct_raw = ct_raw[~ct_raw[row_v].astype(str).isin(bad)]
                    ct_raw = ct_raw[~ct_raw[col_v].astype(str).isin(bad)]
                    
                    if ct_raw.empty: st.warning("No data found.")
                    elif ct_raw[row_v].nunique() > 100 or ct_raw[col_v].nunique() > 20: st.warning("⚠️ Table too large.")
                    else:
                        if calc == "Counts": ct = pd.crosstab(ct_raw[row_v], ct_raw[col_v])
                        elif calc == "Row %": ct = pd.crosstab(ct_raw[row_v], ct_raw[col_v], normalize='index') * 100
                        else: ct = pd.crosstab(ct_raw[row_v], ct_raw[col_v], normalize='columns') * 100
                        
                        hm_color = "RdYlGn" if dataset_choice == "Fertility" else "Purples"
                        fig_h = px.imshow(ct, text_auto=True if calc=="Counts" else ".1f", aspect="auto", color_continuous_scale=hm_color)
                        st.plotly_chart(fig_h, use_container_width=True)
                        st.download_button("📥 Download Excel", to_excel(ct), "crosstab.xlsx")
                        st.dataframe(ct.style.format("{:,.0f}" if calc == "Counts" else "{:.1f}%"), use_container_width=True)
                except Exception as e: st.error(f"Error: {e}")
    else: st.error(f"⚠️ File '{dataset_choice.upper()}.csv' not found.")
