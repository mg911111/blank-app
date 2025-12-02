import streamlit as st
import pandas as pd
import requests
from bs4 import BeautifulSoup
import plotly.express as px
import re

# -----------------------------
# LOAD CSV SAFELY
# -----------------------------
@st.cache_data
def load_data(path):
    """Robust CSV loader that handles messy commas, quotes, and extra fields."""
    try:
        df = pd.read_csv(
            path,
            sep=",",
            quotechar='"',
            engine="python",
            skipinitialspace=True,
            encoding="utf-8-sig",
            on_bad_lines="skip"
        )
    except Exception as e:
        st.warning(f"⚠️ Standard parsing failed, trying relaxed mode... ({e})")
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.readlines()
        lines = [line.strip().split(",") for line in lines]
        df = pd.DataFrame(lines[1:], columns=lines[0])

    expected = ["Material", "Variant", "Category", "Eco_Score_1best_10worst",
                "Certifications", "Notes", "Source_URL"]
    if len(df.columns) > len(expected):
        df = df.iloc[:, :len(expected)]
    elif len(df.columns) < len(expected):
        df.columns = (list(df.columns) + expected[len(df.columns):])[:len(expected)]
    else:
        df.columns = expected

    return df

# -----------------------------
# EXTRACT MATERIALS
# -----------------------------
def extract_materials_from_text(text, df):
    text_lower = text.lower()
    materials_found = []
    for mat in df["Material"].str.lower().unique():
        if mat in text_lower:
            materials_found.append(mat)
    return materials_found

# -----------------------------
# WEIGHTED ECO SCORE
# -----------------------------
def weighted_eco_score(materials, percentages, df):
    scores = []
    for mat, pct in zip(materials, percentages):
        row = df[df["Material"].str.lower() == mat.lower()]
        if not row.empty:
            score = float(row["Eco_Score_1best_10worst"].iloc[0])
            scores.append(score * (pct / 100))
    return round(sum(scores), 2) if scores else None

# -----------------------------
# PARSE PERCENTAGES
# -----------------------------
def parse_percentages(text):
    """Extract material percentages like '90% cotton, 10% polyester'."""
    matches = re.findall(r"(\d+)%\s*([a-zA-Z]+)", text.lower())
    materials, percentages = [], []

    for pct, mat in matches:
        materials.append(mat.strip())
        percentages.append(float(pct))

    if sum(percentages) != 100 and sum(percentages) > 0:
        total = sum(percentages)
        percentages = [p * 100 / total for p in percentages]

    return materials, percentages

# -----------------------------
# STREAMLIT APP
# -----------------------------
st.set_page_config(page_title="Fashion Eco Score Dashboard 🌿", layout="centered")
st.title("👗 Fashion Material Eco Score Dashboard")
st.write("Enter a product URL or paste material details to get eco scores and insights.")

# --- Load data
CSV_PATH = "EcoScores_v2_ALL.csv"
df = load_data(CSV_PATH)
st.success("✅ CSV loaded successfully!")
st.write("📋 Columns detected:", list(df.columns))

# -----------------------------
# PRODUCT URL INPUT
# -----------------------------
url = st.text_input("Enter a product link (e.g., Zara, H&M, Uniqlo)")
if url:
    st.info("Scraping and analyzing the product page...")
    try:
        res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"})
        soup = BeautifulSoup(res.text, "html.parser")
        text = soup.get_text(separator=" ").lower()
        found = extract_materials_from_text(text, df)

        if found:
            subset = df[df["Material"].str.lower().isin(found)]
            st.success(f"Detected materials: {', '.join(found)}")

            avg_score = subset["Eco_Score_1best_10worst"].astype(float).mean()
            best_mat = subset.loc[subset["Eco_Score_1best_10worst"].astype(float).idxmin(), "Material"]
            worst_mat = subset.loc[subset["Eco_Score_1best_10worst"].astype(float).idxmax(), "Material"]

            col1, col2, col3 = st.columns(3)
            col1.metric("Avg Eco Score (1=Best,10=Worst)", round(avg_score, 2))
            col2.metric("Best Material", best_mat)
            col3.metric("Worst Material", worst_mat)

            fig = px.bar(
                subset,
                x="Material",
                y="Eco_Score_1best_10worst",
                color="Category",
                text="Eco_Score_1best_10worst",
                title="Eco Scores by Material (Scraped)"
            )
            fig.update_traces(textposition="outside")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("No materials detected. Try pasting the material info manually below.")
    except Exception as e:
        st.error(f"Error fetching page: {e}")

# -----------------------------
# MANUAL MATERIAL INPUT
# -----------------------------
st.divider()
manual = st.text_area("🧵 Paste material details (e.g., '90% cotton, 10% polyester')")

if manual:
    found_manual = extract_materials_from_text(manual, df)

    if found_manual:
        st.info(f"Detected: {', '.join(found_manual)}")
        subset2 = df[df["Material"].str.lower().isin(found_manual)]
        subset2["Eco_Score_1best_10worst"] = subset2["Eco_Score_1best_10worst"].astype(float)

        avg_score = subset2["Eco_Score_1best_10worst"].mean()
        best_mat = subset2.loc[subset2["Eco_Score_1best_10worst"].idxmin(), "Material"]
        worst_mat = subset2.loc[subset2["Eco_Score_1best_10worst"].idxmax(), "Material"]

        col1, col2, col3 = st.columns(3)
        col1.metric("Avg Eco Score (1=Best,10=Worst)", round(avg_score, 2))
        col2.metric("Best Material", best_mat)
        col3.metric("Worst Material", worst_mat)

        st.dataframe(subset2, use_container_width=True)

        fig2 = px.bar(
            subset2,
            x="Material",
            y="Eco_Score_1best_10worst",
            color="Category",
            text="Eco_Score_1best_10worst",
            title="Eco Scores (Manual Input)"
        )
        fig2.update_traces(textposition="outside")
        st.plotly_chart(fig2, use_container_width=True)

        # --- Parse and visualize percentages ---
        materials, percentages = parse_percentages(manual)

        if materials:
            st.write(f"Detected materials with percentages: {dict(zip(materials, percentages))}")

            material_counts = pd.DataFrame({
                "Material": materials,
                "Share": percentages
            })
            fig_pie = px.pie(
                material_counts,
                names="Material",
                values="Share",
                title="Detected Material Composition",
                color_discrete_sequence=px.colors.qualitative.Safe
            )
            st.plotly_chart(fig_pie, use_container_width=True)

            w_score = weighted_eco_score(materials, percentages, df)
            if w_score is not None:
                st.metric("Weighted Eco Score", w_score)
        else:
            st.warning("Couldn't find numeric percentages. Showing equal share for materials.")
            material_counts = pd.DataFrame({
                "Material": found_manual,
                "Share": [100 / len(found_manual)] * len(found_manual)
            })
            fig_pie = px.pie(material_counts, names="Material", values="Share", title="Detected Material Composition")
            st.plotly_chart(fig_pie, use_container_width=True)

        # --- Recommendations
        st.subheader("🌱 Eco Recommendations")
        if avg_score <= 3:
            st.success("✅ Excellent! These materials are very sustainable.")
        elif avg_score <= 5:
            st.info("👍 Good! Consider more recycled or certified materials.")
        elif avg_score <= 7:
            st.warning("⚠️ Moderate impact. Replace conventional fibers with organic/recycled versions.")
        else:
            st.error("🚫 High impact! Switch to natural or circular options.")

        # --- Info box
        with st.expander("💡 What affects Eco Scores?"):
            st.markdown("""
            **Main factors that influence eco scores:**
            - 🌾 Farming inputs (water, pesticides, fertilizers)
            - ⚡ Energy use during manufacturing
            - 🧪 Chemical use & pollution
            - 🔄 Recyclability & biodegradability
            - 📦 Certifications (GOTS, FSC, Fair Trade, etc.)
            """)

    else:
        st.warning("No recognized materials found in text.")
