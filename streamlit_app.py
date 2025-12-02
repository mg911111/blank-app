import streamlit as st
import pandas as pd
import plotly.express as px
import re

# ==================================================
# PAGE SETTINGS
# ==================================================
st.set_page_config(page_title="Fashion Material Eco Score Dashboard", layout="wide")
st.title("👗 Fashion Material Eco Score Dashboard")
st.caption("Enter a product URL or paste material details to get eco scores and insights.")


# ==================================================
# LOAD + NORMALIZE CSV DATA
# ==================================================
@st.cache_data(ttl=0)
def load_data():
    df = pd.read_csv("EcoScores_v2_ALL.csv", quotechar='"', on_bad_lines='skip', engine='python')
    df.columns = df.columns.str.strip()

    # normalize columns
    df["Material"] = df["Material"].astype(str).str.strip().str.lower()
    df["Variant"] = df["Variant"].astype(str).str.strip().str.lower()

    # ---- MATERIAL NORMALIZATION ----
    def normalize_material_name(mat):
        mat = mat.lower().strip()

        if "nylon" in mat or "econyl" in mat or "polyamide" in mat:
            return "nylon"

        if "polyester" in mat or "rpet" in mat or "pet" in mat:
            return "polyester"

        if "tencel" in mat:
            return "lyocell"

        if "rayon" in mat:
            return "viscose"

        if "flax" in mat:
            return "linen"

        return mat

    df["Material"] = df["Material"].apply(normalize_material_name)
    return df


try:
    df = load_data()
    st.success("✅ CSV loaded successfully!")
except Exception as e:
    st.error(f"❌ Error loading CSV: {e}")
    st.stop()


# ==================================================
# MATERIAL + VARIANT DETECTION
# ==================================================
alias_map = {
    "polyamide": "nylon",
    "polyamide (nylon)": "nylon",
    "econyl": "nylon",
    "spandex": "elastane",
    "lycra": "elastane",
    "rpet": "polyester",
    "pet": "polyester",
    "viscose (rayon)": "viscose",
}


def normalize_user_material(text):
    text = text.lower().strip()
    for k, v in alias_map.items():
        text = text.replace(k, v)
    return text


def extract_materials_and_variants(text, df):
    text = normalize_user_material(text)
    text = re.sub(r"[&/]", ",", text)
    text = text.replace(" and ", ",")
    text = re.sub(r"\s*,\s*", ",", text)
    text = re.sub(r"\s+", " ", text)

    materials_csv = df["Material"].dropna().unique().tolist()
    variants_csv = df["Variant"].dropna().unique().tolist()

    found_materials = []
    found_variants = set()

    # --- MAIN MATERIAL REGEX ---
    pattern = r"(\d+)\s*%\s*([a-zA-Z\s\-]+?)(?=,|$|\Z)"
    matches = re.findall(pattern, text)

    for pct, mat_str in matches:
        mat_str = mat_str.strip()

        for m in materials_csv:
            if re.search(rf"\b{re.escape(m)}\b", mat_str):
                found_materials.append((m, float(pct)))
                break

    # fallback if user does “cotton wool nylon”
    if not matches:
        for m in materials_csv:
            if re.search(rf"\b{re.escape(m)}\b", text):
                found_materials.append((m, None))

    # detect variants
    for var in variants_csv:
        if isinstance(var, str) and re.search(rf"\b{re.escape(var)}\b", text):
            found_variants.add(var)

    # catch common variants
    extra = ["recycled", "organic", "conventional", "bci", "virgin"]
    for v in extra:
        if v in text:
            found_variants.add(v)

    return found_materials, list(found_variants)


# ==================================================
# WEIGHTED ECO SCORE
# ==================================================
def weighted_eco_score(materials, percentages, df, variants=None, mode="all"):
    total_score = 0
    total_weight = 0

    for mat, pct in zip(materials, percentages):

        subset = df[df["Material"] == mat]

        if variants:
            variant_matches = []
            for var in variants:
                variant_matches.append(subset[subset["Variant"].str.contains(var, case=False, na=False)])
            subset = pd.concat(variant_matches) if variant_matches else subset

        if subset.empty:
            continue

        score = subset["Eco_Score_1best_10worst"].min() if mode == "best" else subset["Eco_Score_1best_10worst"].mean()

        total_score += score * (pct / 100)
        total_weight += pct

    return round(total_score, 2) if total_weight > 0 else None


# ==================================================
# USER INPUT
# ==================================================
manual_input = st.text_area("🧵 Paste material details (e.g., '60% cotton, 30% wool, 10% nylon')", height=80)


# ==================================================
# MAIN LOGIC
# ==================================================
if manual_input:
    found_data, found_variants = extract_materials_and_variants(manual_input, df)

    if found_data:
        found_materials = [m for m, _ in found_data]
        found_percents = [p if p is not None else 0 for _, p in found_data]

        if sum(found_percents) != 100 and sum(found_percents) > 0:
            found_percents = [p / sum(found_percents) * 100 for p in found_percents]
        elif sum(found_percents) == 0:
            found_percents = [100 / len(found_data)] * len(found_data)

        st.info("🔍 Detected materials: " + ", ".join(found_materials))
        if found_variants:
            st.caption("Detected variants: " + ", ".join(found_variants))

        # FILTER CSV FOR DISPLAY
        subset = df[df["Material"].isin(found_materials)]

        view_option = st.radio(
            "View options:",
            ["Show all variants", "Show only best (lowest-impact) variant per material"],
            horizontal=True
        )
        mode = "best" if "best" in view_option else "all"

        if mode == "best":
            subset = subset.sort_values("Eco_Score_1best_10worst").drop_duplicates(subset=["Material"])

        st.dataframe(subset, use_container_width=True)

        # BAR CHART
        fig_bar = px.bar(
            subset,
            x="Material",
            y="Eco_Score_1best_10worst",
            color="Variant",
            text="Eco_Score_1best_10worst",
            title="Eco Scores for Detected Material Variants"
        )
        fig_bar.update_traces(textposition="outside")
        fig_bar.update_layout(yaxis_title="Eco Score (1 best – 10 worst)")
        st.plotly_chart(fig_bar, use_container_width=True)

        # PIE CHART
        fig_pie = px.pie(
            names=found_materials,
            values=found_percents,
            title="Detected Material Composition",
            color_discrete_sequence=px.colors.qualitative.Pastel
        )
        st.plotly_chart(fig_pie, use_container_width=True)

        # WEIGHTED ECO SCORE
        w_score = weighted_eco_score(found_materials, found_percents, df, variants=found_variants, mode=mode)

        st.subheader("🌿 Eco Recommendations")
        if w_score:
            if w_score <= 3:
                st.success("✅ Excellent! Low environmental impact materials.")
            elif w_score <= 6:
                st.warning("⚠️ Moderate impact — consider using more recycled or organic content.")
            else:
                st.error("🚨 High impact! Consider switching to sustainable alternatives.")

            st.metric("Weighted Eco Score", w_score)
        else:
            st.warning("⚠️ Could not calculate weighted eco score for detected materials.")

        with st.expander("💡 What affects Eco Scores?"):
            st.markdown("""
            **Main factors influencing eco scores:**
            - 🌾 Farming inputs (water, pesticides, fertilizers)
            - ⚡ Energy use during manufacturing
            - 🧪 Chemical use & pollution
            - 🌍 Recyclability & biodegradability
            - 🏷️ Certifications (GOTS, FSC, Fair Trade)
            """)

    else:
        st.warning("⚠️ No recognized materials found. Try rephrasing or check spelling.")
