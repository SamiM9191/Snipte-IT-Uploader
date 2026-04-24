import io
import re
from io import BytesIO
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional

import pandas as pd
import streamlit as st


st.set_page_config(page_title="Cirkulerad Snipe-IT Uploader v2", layout="wide")


# -----------------------------
# CONFIG
# -----------------------------
STANDARD_COLUMNS = [
    "asset_tag",
    "serial",
    "name",
    "model_number",
    "manufacturer",
    "category",
    "status",
    "purchase_date",
    "purchase_cost",
    "supplier",
    "location",
    "assigned_to",
    "notes",
]

COLUMN_LABELS = {
    "asset_tag": "Asset Tag",
    "serial": "Serial Number",
    "name": "Name",
    "model_number": "Model Number",
    "manufacturer": "Manufacturer",
    "category": "Category",
    "status": "Status",
    "purchase_date": "Purchase Date",
    "purchase_cost": "Purchase Cost",
    "supplier": "Supplier",
    "location": "Location",
    "assigned_to": "Assigned To",
    "notes": "Notes",
}

COLUMN_SYNONYMS: Dict[str, List[str]] = {
    "asset_tag": [
        "asset tag", "asset_tag", "assettag", "tag", "inventory id", "inventory_id",
        "device id", "device_id", "id", "inventarie id", "inventarie-id",
        "inventarienummer", "tagg", "assettag"
    ],
    "serial": [
        "serial", "serial number", "serial_number", "sn", "s/n",
        "serienummer", "serie nr", "serie nummer"
    ],
    "name": [
        "name", "asset name", "device name", "computer name", "hostname",
        "namn", "enhetsnamn", "datornamn"
    ],
    "model_number": [
        "model", "model number", "model_number", "model no", "model_no",
        "modell", "modellnummer", "modell nr"
    ],
    "manufacturer": [
        "manufacturer", "brand", "make", "vendor",
        "tillverkare", "fabrikat", "märke"
    ],
    "category": [
        "category", "asset type", "type", "device type",
        "kategori", "typ", "enhetstyp", "produkttyp"
    ],
    "status": [
        "status", "asset status", "state",
        "tillstand", "tillstånd", "state", "asset state"
    ],
    "purchase_date": [
        "purchase date", "purchase_date", "purchased", "date purchased", "invoice date",
        "inkopsdatum", "inköpsdatum", "inkops datum", "datum inkop", "fakturadatum"
    ],
    "purchase_cost": [
        "purchase cost", "purchase_cost", "cost", "price", "amount",
        "inkopspris", "inköpspris", "pris", "belopp", "kostnad"
    ],
    "supplier": [
        "supplier", "reseller", "seller", "vendor name",
        "leverantor", "leverantör", "aterforsaljare", "återförsäljare", "säljare"
    ],
    "location": [
        "location", "site", "office", "department location",
        "plats", "site", "kontor", "ort", "avdelning", "lokation"
    ],
    "assigned_to": [
        "assigned to", "assigned_to", "user", "owner", "employee", "assigned user",
        "tilldelad", "tilldelad till", "anvandare", "användare", "agare", "ägare",
        "medarbetare", "person", "e-post", "email"
    ],
    "notes": [
        "notes", "comment", "comments", "description", "remark", "remarks",
        "notering", "noteringar", "kommentar", "kommentarer", "beskrivning"
    ],
}

DEFAULT_VALUES = {
    "status": "Ready to Deploy",
    "category": "Laptop",
}

REQUIRED_FIELDS = ["serial", "name"]

STATUS_NORMALIZATION = {
    "ready": "Ready to Deploy",
    "ready to deploy": "Ready to Deploy",
    "deploy": "Ready to Deploy",
    "in use": "Deployed",
    "deployed": "Deployed",
    "active": "Deployed",
    "retired": "Retired",
    "disposed": "Retired",
    "repair": "Pending",
    "pending": "Pending",
}

CATEGORY_NORMALIZATION = {
    "laptop": "Laptop",
    "notebook": "Laptop",
    "computer": "Laptop",
    "desktop": "Desktop",
    "workstation": "Workstation",
    "server": "Server",
    "storage": "Storage",
    "network": "Network",
    "network device": "Network",
    "phone": "Phone",
    "mobile": "Phone",
    "tablet": "Tablet",
    "monitor": "Monitor",
    "printer": "Printer",
    "accessory": "Accessory",
}

NULL_LIKE_VALUES = {"", "-", "--", "n/a", "na", "null", "none", "nan", "ej angivet", "okänd"}

PROFILE_OPTIONS = {
    "snipeit_assets_v1": {
        "label": "Snipe-IT Assets v1",
        "columns": STANDARD_COLUMNS,
        "required_fields": REQUIRED_FIELDS,
        "defaults": DEFAULT_VALUES,
    }
}


# -----------------------------
# DATA CLASSES
# -----------------------------
@dataclass
class LoadedSource:
    df: pd.DataFrame
    source_name: str
    sheet_name: Optional[str] = None


@dataclass
class MappingResult:
    mapped_df: pd.DataFrame
    matched_columns: Dict[str, str]
    unmatched_input_columns: List[str]
    missing_standard_columns: List[str]
    manual_overrides: Dict[str, str]


# -----------------------------
# HELPERS
# -----------------------------
def normalize_header(value: str) -> str:
    value = str(value).strip().lower()
    value = value.replace("å", "a").replace("ä", "a").replace("ö", "o")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def normalize_value(value) -> str:
    if pd.isna(value):
        return ""
    value = str(value).strip()
    value = re.sub(r"\s+", " ", value)
    if normalize_header(value) in NULL_LIKE_VALUES:
        return ""
    return value


def build_lookup() -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    for standard_name, synonyms in COLUMN_SYNONYMS.items():
        lookup[normalize_header(standard_name)] = standard_name
        for synonym in synonyms:
            lookup[normalize_header(synonym)] = standard_name
    return lookup


LOOKUP = build_lookup()


def prettify_field_name(field_name: str) -> str:
    return COLUMN_LABELS.get(field_name, field_name.replace("_", " ").title())


def build_template_dataframe() -> pd.DataFrame:
    return pd.DataFrame([{
        "asset_tag": "CIRK-1001",
        "serial": "ABC123456",
        "name": "Lenovo ThinkPad T14",
        "model_number": "T14 Gen 2",
        "manufacturer": "Lenovo",
        "category": "Laptop",
        "status": "Ready to Deploy",
        "purchase_date": "2025-04-01",
        "purchase_cost": "8500",
        "supplier": "Example Supplier AB",
        "location": "Stockholm",
        "assigned_to": "anna@example.com",
        "notes": "Imported via uploader template",
    }])


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


def dataframe_to_xlsx_bytes(df: pd.DataFrame, sheet_name: str = "Template") -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
        worksheet = writer.book[sheet_name]
        for idx, col in enumerate(df.columns, start=1):
            width = max(len(str(col)), 14)
            if len(df) > 0:
                sample_lengths = [len(str(x)) for x in df[col].astype(str).head(20)]
                width = min(max(width, max(sample_lengths, default=width) + 2), 30)
            worksheet.column_dimensions[chr(64 + idx)].width = width
    output.seek(0)
    return output.getvalue()


# -----------------------------
# FILE LOADING
# -----------------------------
def detect_csv_encoding(raw: bytes) -> str:
    for encoding in ["utf-8", "utf-8-sig", "cp1252", "latin1"]:
        try:
            raw.decode(encoding)
            return encoding
        except Exception:
            continue
    return "utf-8"


def read_csv_with_header_row(raw: bytes, header_row: int) -> pd.DataFrame:
    encoding = detect_csv_encoding(raw)
    df = pd.read_csv(io.BytesIO(raw), dtype=str, encoding=encoding, header=header_row)
    return df


def get_excel_sheet_names(uploaded_file) -> List[str]:
    xls = pd.ExcelFile(uploaded_file)
    return xls.sheet_names


def read_excel_with_header_row(uploaded_file, sheet_name: str, header_row: int) -> pd.DataFrame:
    return pd.read_excel(uploaded_file, sheet_name=sheet_name, dtype=str, header=header_row)


def clean_source_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
    df = df.fillna("")
    for col in df.columns:
        df[col] = df[col].map(normalize_value)
    return df


# -----------------------------
# AUTO + MANUAL MAPPING
# -----------------------------
def suggest_auto_mapping(columns: List[str]) -> Tuple[Dict[str, str], List[str]]:
    matched_columns: Dict[str, str] = {}
    unmatched_input_columns: List[str] = []

    for original_col in columns:
        normalized_col = normalize_header(original_col)
        if normalized_col in LOOKUP:
            standard_name = LOOKUP[normalized_col]
            if standard_name not in matched_columns:
                matched_columns[standard_name] = original_col
            else:
                unmatched_input_columns.append(original_col)
        else:
            unmatched_input_columns.append(original_col)

    return matched_columns, unmatched_input_columns


def build_mapping_from_ui(
    available_columns: List[str],
    auto_mapping: Dict[str, str],
    mapping_prefix: str,
) -> Dict[str, str]:
    final_mapping: Dict[str, str] = {}
    options = ["— Ignorera —"] + available_columns

    for standard_col in STANDARD_COLUMNS:
        auto_value = auto_mapping.get(standard_col, "— Ignorera —")
        if auto_value not in options:
            auto_value = "— Ignorera —"

        selected = st.selectbox(
            f"{prettify_field_name(standard_col)}",
            options=options,
            index=options.index(auto_value),
            key=f"{mapping_prefix}_{standard_col}",
        )

        if selected != "— Ignorera —":
            final_mapping[standard_col] = selected

    return final_mapping


# -----------------------------
# STANDARDIZATION
# -----------------------------
def normalize_status(value: str) -> str:
    norm = normalize_header(value)
    if norm in STATUS_NORMALIZATION:
        return STATUS_NORMALIZATION[norm]
    return value


def normalize_category(value: str) -> str:
    norm = normalize_header(value)
    if norm in CATEGORY_NORMALIZATION:
        return CATEGORY_NORMALIZATION[norm]
    return value


def normalize_purchase_cost(value: str) -> str:
    value = normalize_value(value)
    if not value:
        return ""

    value = value.replace(" ", "")
    value = value.replace(",", ".")
    value = re.sub(r"[^0-9.]", "", value)

    if value.count(".") > 1:
        first = value.find(".")
        value = value[:first + 1] + value[first + 1:].replace(".", "")

    return value


def normalize_purchase_date(value: str) -> Tuple[str, bool]:
    raw = normalize_value(value)
    if not raw:
        return "", True

    parsed = pd.to_datetime(raw, errors="coerce", dayfirst=False)
    if pd.isna(parsed):
        parsed = pd.to_datetime(raw, errors="coerce", dayfirst=True)

    if pd.isna(parsed):
        return raw, False

    return parsed.strftime("%Y-%m-%d"), True


def apply_mapping_to_dataframe(
    source_df: pd.DataFrame,
    selected_mapping: Dict[str, str],
    profile_name: str,
) -> MappingResult:
    profile = PROFILE_OPTIONS[profile_name]
    defaults = profile["defaults"]

    mapped_data = {}
    for standard_col in profile["columns"]:
        source_col = selected_mapping.get(standard_col)
        if source_col and source_col in source_df.columns:
            mapped_data[standard_col] = source_df[source_col].copy()
        else:
            mapped_data[standard_col] = ""

    mapped_df = pd.DataFrame(mapped_data)

    for col in mapped_df.columns:
        mapped_df[col] = mapped_df[col].map(normalize_value)

    for col, default_value in defaults.items():
        mapped_df[col] = mapped_df[col].apply(lambda x: default_value if normalize_value(x) == "" else x)

    mapped_df["status"] = mapped_df["status"].map(normalize_status)
    mapped_df["category"] = mapped_df["category"].map(normalize_category)
    mapped_df["purchase_cost"] = mapped_df["purchase_cost"].map(normalize_purchase_cost)

    normalized_dates = mapped_df["purchase_date"].map(normalize_purchase_date)
    mapped_df["purchase_date"] = [d[0] for d in normalized_dates]

    matched_columns = selected_mapping.copy()
    unmatched_input_columns = [c for c in source_df.columns if c not in selected_mapping.values()]
    missing_standard_columns = [c for c in profile["columns"] if c not in selected_mapping]

    return MappingResult(
        mapped_df=mapped_df,
        matched_columns=matched_columns,
        unmatched_input_columns=unmatched_input_columns,
        missing_standard_columns=missing_standard_columns,
        manual_overrides=selected_mapping,
    )


# -----------------------------
# VALIDATION
# -----------------------------
def validate_mapped_dataframe(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, int]]:
    issues = []

    for idx, row in df.iterrows():
        row_number = idx + 2  # header row = 1 in exported file

        serial = normalize_value(row.get("serial", ""))
        name = normalize_value(row.get("name", ""))
        purchase_cost = normalize_value(row.get("purchase_cost", ""))
        purchase_date = normalize_value(row.get("purchase_date", ""))
        assigned_to = normalize_value(row.get("assigned_to", ""))

        if not serial:
            issues.append({
                "row_number": row_number,
                "field": "serial",
                "severity": "error",
                "message": "Serial Number saknas."
            })

        if not name:
            issues.append({
                "row_number": row_number,
                "field": "name",
                "severity": "error",
                "message": "Name saknas."
            })

        if purchase_cost:
            try:
                float(purchase_cost)
            except ValueError:
                issues.append({
                    "row_number": row_number,
                    "field": "purchase_cost",
                    "severity": "warning",
                    "message": f"Purchase Cost är inte numeriskt: '{purchase_cost}'."
                })

        if purchase_date:
            parsed = pd.to_datetime(purchase_date, errors="coerce")
            if pd.isna(parsed):
                issues.append({
                    "row_number": row_number,
                    "field": "purchase_date",
                    "severity": "warning",
                    "message": f"Purchase Date kunde inte tolkas: '{purchase_date}'."
                })

        if assigned_to and "@" not in assigned_to and " " in assigned_to:
            issues.append({
                "row_number": row_number,
                "field": "assigned_to",
                "severity": "info",
                "message": "Assigned To verkar inte vara en e-postadress. Kontrollera om det är avsiktligt."
            })

    # Duplicate checks
    serial_series = df["serial"].map(normalize_value)
    duplicate_serial_mask = serial_series.ne("") & serial_series.duplicated(keep=False)

    for idx in df.index[duplicate_serial_mask]:
        issues.append({
            "row_number": idx + 2,
            "field": "serial",
            "severity": "error",
            "message": f"Dubblett av Serial Number: '{df.loc[idx, 'serial']}'."
        })

    asset_tag_series = df["asset_tag"].map(normalize_value)
    duplicate_asset_tag_mask = asset_tag_series.ne("") & asset_tag_series.duplicated(keep=False)

    for idx in df.index[duplicate_asset_tag_mask]:
        issues.append({
            "row_number": idx + 2,
            "field": "asset_tag",
            "severity": "warning",
            "message": f"Dubblett av Asset Tag: '{df.loc[idx, 'asset_tag']}'."
        })

    issues_df = pd.DataFrame(issues)

    summary = {
        "rows": len(df),
        "errors": int((issues_df["severity"] == "error").sum()) if not issues_df.empty else 0,
        "warnings": int((issues_df["severity"] == "warning").sum()) if not issues_df.empty else 0,
        "info": int((issues_df["severity"] == "info").sum()) if not issues_df.empty else 0,
        "rows_missing_serial": int(df["serial"].map(normalize_value).eq("").sum()),
        "rows_missing_name": int(df["name"].map(normalize_value).eq("").sum()),
        "duplicate_serials": int(duplicate_serial_mask.sum()),
        "duplicate_asset_tags": int(duplicate_asset_tag_mask.sum()),
    }

    return issues_df, summary


# -----------------------------
# UI
# -----------------------------
st.title("Cirkulerad Snipe-IT Uploader")
st.caption(
    "v2 – läs kunders Excel/CSV-filer, mappa kolumner manuellt eller automatiskt, validera data och exportera en mer importredo fil för Snipe-IT."
)

with st.expander("Vad den här versionen gör", expanded=True):
    st.markdown(
        """
- Tar emot **CSV** eller **Excel** via drag-and-drop.
- Stöd för **sheet-val** och **val av headerrad**.
- Försöker **automatiskt matcha kolumnnamn** till en standardmall.
- Låter användaren **mappa kolumner manuellt** när auto-matchning inte räcker.
- Standardiserar data till ett **Snipe-IT-orienterat exportformat**.
- Kör **radnivå-validering**, **dubblettkontroll** och bygger en **felrapport**.
- Exporterar både **standardiserad CSV** och **valideringsrapport**.
        """
    )

with st.expander("Så fungerar flödet"):
    st.markdown(
        """
1. **Ladda upp** en kundfil i CSV- eller Excel-format.
2. Välj **sheet** och **headerrad** om det behövs.
3. Appen föreslår **automatisk mappning**.
4. Justera mappningen **manuellt i UI:t**.
5. Granska **valideringsfel och varningar**.
6. Ladda ner en **standardiserad CSV** och en **felrapport**.
        """
    )

profile_name = st.selectbox(
    "Målprofil",
    options=list(PROFILE_OPTIONS.keys()),
    format_func=lambda x: PROFILE_OPTIONS[x]["label"],
)

template_df = build_template_dataframe()
st.subheader("Template")
st.write("Ladda ner en exempeltemplate för att se målformatet.")
st.download_button(
    label="Ladda ner exempeltemplate (.xlsx)",
    data=dataframe_to_xlsx_bytes(template_df),
    file_name="snipeit_template_example_v2.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

uploaded_file = st.file_uploader(
    "Dra in en CSV- eller Excel-fil här",
    type=["csv", "xlsx", "xls"],
)

if uploaded_file is None:
    st.info("Ladda upp en fil för att börja testa upload-flödet.")
    st.stop()

file_name = uploaded_file.name.lower()

st.subheader("1. Läs in källdata")

sheet_name = None
header_row_display = 1

if file_name.endswith(".csv"):
    header_row_display = st.number_input(
        "Vilken rad innehåller kolumnrubrikerna?",
        min_value=1,
        max_value=20,
        value=1,
        step=1,
        help="Använd 1 om filen har rubriker på första raden."
    )
    raw_bytes = uploaded_file.getvalue()
    try:
        raw_df = read_csv_with_header_row(raw_bytes, header_row=header_row_display - 1)
    except Exception as exc:
        st.error(f"Kunde inte läsa CSV-filen: {exc}")
        st.stop()

elif file_name.endswith(".xlsx") or file_name.endswith(".xls"):
    try:
        sheet_names = get_excel_sheet_names(uploaded_file)
    except Exception as exc:
        st.error(f"Kunde inte läsa Excel-filen: {exc}")
        st.stop()

    sheet_name = st.selectbox("Välj sheet", options=sheet_names)
    header_row_display = st.number_input(
        "Vilken rad innehåller kolumnrubrikerna?",
        min_value=1,
        max_value=30,
        value=1,
        step=1,
        help="Använd 1 om rubrikerna ligger på första raden i valt sheet."
    )

    try:
        raw_df = read_excel_with_header_row(uploaded_file, sheet_name=sheet_name, header_row=header_row_display - 1)
    except Exception as exc:
        st.error(f"Kunde inte läsa Excel-filen: {exc}")
        st.stop()
else:
    st.error("Endast CSV och Excel stöds.")
    st.stop()

raw_df = clean_source_dataframe(raw_df)

if raw_df.empty:
    st.error("Filen lästes in men innehåller inga användbara rader.")
    st.stop()

st.write(f"Filnamn: **{uploaded_file.name}**")
if sheet_name:
    st.write(f"Sheet: **{sheet_name}**")
st.write(f"Headerrad: **{header_row_display}**")
st.write(f"Antal rader: **{len(raw_df)}**")
st.dataframe(raw_df.head(20), use_container_width=True)

# Auto mapping
auto_mapping, unmatched_auto = suggest_auto_mapping(list(raw_df.columns))

st.subheader("2. Kolumnmappning")

map_col1, map_col2 = st.columns([1, 1])

with map_col1:
    st.markdown("**Auto-matchade kolumner**")
    if auto_mapping:
        auto_rows = pd.DataFrame([
            {"Standardfält": prettify_field_name(k), "Källkolumn": v}
            for k, v in auto_mapping.items()
        ])
        st.dataframe(auto_rows, use_container_width=True)
    else:
        st.warning("Inga kolumner kunde matchas automatiskt.")

with map_col2:
    st.markdown("**Ej auto-matchade källkolumner**")
    if unmatched_auto:
        st.dataframe(pd.DataFrame({"Källkolumn": unmatched_auto}), use_container_width=True)
    else:
        st.success("Alla källkolumner fick en automatisk matchning eller ignorerades.")

st.markdown("### Manuell mappning")
st.caption("Justera eller komplettera mappningen här innan export.")

mapping_cols = st.columns(2)
with mapping_cols[0]:
    selected_mapping_left = build_mapping_from_ui(
        available_columns=list(raw_df.columns),
        auto_mapping={k: v for i, (k, v) in enumerate(auto_mapping.items()) if i % 2 == 0},
        mapping_prefix="left"
    )
with mapping_cols[1]:
    selected_mapping_right = build_mapping_from_ui(
        available_columns=list(raw_df.columns),
        auto_mapping={k: v for i, (k, v) in enumerate(auto_mapping.items()) if i % 2 == 1},
        mapping_prefix="right"
    )

# Merge left/right manual mapping states from widget keys
selected_mapping = {}
for standard_col in STANDARD_COLUMNS:
    left_key = f"left_{standard_col}"
    right_key = f"right_{standard_col}"

    selected = None
    if left_key in st.session_state and st.session_state[left_key] != "— Ignorera —":
        selected = st.session_state[left_key]
    if right_key in st.session_state and st.session_state[right_key] != "— Ignorera —":
        selected = st.session_state[right_key]

    if selected:
        selected_mapping[standard_col] = selected

# Prevent duplicate same source col assigned to many standard fields unintentionally
reverse_map: Dict[str, List[str]] = {}
for standard_field, source_col in selected_mapping.items():
    reverse_map.setdefault(source_col, []).append(standard_field)

duplicate_mapping_conflicts = {
    source: fields for source, fields in reverse_map.items() if len(fields) > 1
}

if duplicate_mapping_conflicts:
    st.warning("Samma källkolumn har mappats till flera standardfält. Kontrollera detta:")
    conflict_rows = pd.DataFrame([
        {"Källkolumn": source, "Standardfält": ", ".join(prettify_field_name(f) for f in fields)}
        for source, fields in duplicate_mapping_conflicts.items()
    ])
    st.dataframe(conflict_rows, use_container_width=True)

result = apply_mapping_to_dataframe(raw_df, selected_mapping, profile_name=profile_name)

st.subheader("3. Mappningsresultat")
res_col1, res_col2 = st.columns(2)

with res_col1:
    st.markdown("**Använd mappning**")
    if result.matched_columns:
        mapping_rows = pd.DataFrame([
            {"Standardfält": prettify_field_name(standard), "Källkolumn": source}
            for standard, source in result.matched_columns.items()
        ])
        st.dataframe(mapping_rows, use_container_width=True)
    else:
        st.warning("Inga kolumner har valts för export.")

with res_col2:
    st.markdown("**Saknade standardfält**")
    if result.missing_standard_columns:
        st.dataframe(
            pd.DataFrame({"Standardfält": [prettify_field_name(c) for c in result.missing_standard_columns]}),
            use_container_width=True,
        )
    else:
        st.success("Alla standardfält har fått en mappning eller default-hantering.")

issues_df, validation_summary = validate_mapped_dataframe(result.mapped_df)

st.subheader("4. Valideringsöversikt")
v1, v2, v3, v4 = st.columns(4)
v1.metric("Rader", validation_summary["rows"])
v2.metric("Errors", validation_summary["errors"])
v3.metric("Warnings", validation_summary["warnings"])
v4.metric("Info", validation_summary["info"])

v5, v6, v7, v8 = st.columns(4)
v5.metric("Saknar serial", validation_summary["rows_missing_serial"])
v6.metric("Saknar name", validation_summary["rows_missing_name"])
v7.metric("Dubblett serial", validation_summary["duplicate_serials"])
v8.metric("Dubblett asset tag", validation_summary["duplicate_asset_tags"])

if validation_summary["errors"] > 0:
    st.error("Exporten innehåller fel som bör granskas innan import.")
elif validation_summary["warnings"] > 0:
    st.warning("Exporten innehåller varningar. Granska gärna innan import.")
else:
    st.success("Ingen uppenbar valideringsavvikelse hittades i exporten.")

st.subheader("5. Valideringsrapport per rad")
if issues_df.empty:
    st.success("Inga radnivåfel eller varningar hittades.")
else:
    st.dataframe(issues_df, use_container_width=True)

st.subheader("6. Standardiserad export")
st.dataframe(result.mapped_df.head(20), use_container_width=True)

csv_bytes = dataframe_to_csv_bytes(result.mapped_df)
xlsx_bytes = dataframe_to_xlsx_bytes(result.mapped_df, sheet_name="SnipeIT_Import")

download_col1, download_col2, download_col3 = st.columns(3)

with download_col1:
    st.download_button(
        label="Ladda ner standardiserad CSV",
        data=csv_bytes,
        file_name="snipeit_standardized_import_v2.csv",
        mime="text/csv",
    )

with download_col2:
    st.download_button(
        label="Ladda ner standardiserad Excel",
        data=xlsx_bytes,
        file_name="snipeit_standardized_import_v2.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

with download_col3:
    validation_export = issues_df if not issues_df.empty else pd.DataFrame([{
        "row_number": "",
        "field": "",
        "severity": "info",
        "message": "Inga fel hittades."
    }])
    st.download_button(
        label="Ladda ner felrapport",
        data=dataframe_to_csv_bytes(validation_export),
        file_name="snipeit_validation_report_v2.csv",
        mime="text/csv",
    )

with st.expander("Produktionsnoteringar / nästa steg"):
    st.markdown(
        """
**Det som nu finns i v2**
- Auto-map + manuell mappning
- Svenska och engelska synonymer
- Sheet-val och headerrad-val
- Dubblettkontroll
- Felrapport per rad
- Starkare datarensning

**Bra nästa steg för v3**
1. Spara mapping-profiler per kund eller filtyp
2. Stöd för flera Snipe-IT-importprofiler
3. Preview av exakt exportdiff mot målmall
4. Direktintegration mot API bakom separat “godkänn & skicka”-steg
5. Inloggning, audit trail och säkrare filhantering
        """
    )

st.caption("Demoapp – filer bearbetas i sessionen och sparas inte permanent av appen i denna version.")

# pip install streamlit pandas openpyxl
# py -m streamlit run snipeit_uploader_v2.py