from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import dataclass
from io import BytesIO
from typing import Dict, List, Tuple, Optional, Any

import pandas as pd

from config import PROFILE_OPTIONS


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

    "full_name": "Full Name",
    "email": "Email",
    "username": "Username",
    "item_name": "Item Name",
    "model_name": "Model Name",
    "serial_number": "Serial Number",
    "company": "Company",
    "warranty": "Warranty",
}

COLUMN_SYNONYMS: Dict[str, List[str]] = {
    "asset_tag": [
        "asset tag", "asset_tag", "assettag", "tag", "inventory id",
        "inventory_id", "device id", "device_id", "id",
        "inventarie id", "inventarie-id", "inventarienummer", "tagg"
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
        "manufacturer", "brand", "make", "vendor", "bios make",
        "tillverkare", "fabrikat", "märke"
    ],
    "category": [
        "category", "asset type", "type", "device type", "product group",
        "kategori", "typ", "enhetstyp", "produkttyp"
    ],
    "status": [
        "status", "asset status", "state", "asset state",
        "tillstand", "tillstånd"
    ],
    "purchase_date": [
        "purchase date", "purchase_date", "purchased", "date purchased", "invoice date",
        "inkopsdatum", "inköpsdatum", "inkops datum", "datum inkop", "fakturadatum"
    ],
    "purchase_cost": [
        "purchase cost", "purchase_cost", "cost", "price", "amount", "bt",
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
        "device errors", "notering", "noteringar", "kommentar", "kommentarer", "beskrivning"
    ],

    "item_name": [
        "item name", "device name", "asset name", "name", "produktnamn"
    ],
    "model_name": [
        "model name", "account device name", "device model", "modellnamn"
    ],
    "serial_number": [
        "serial", "serial number", "serial_number", "sn", "s/n", "serienummer"
    ],
    "full_name": [
        "full name"
    ],
    "email": [
        "email", "e-post"
    ],
    "username": [
        "username", "user name", "anvandarnamn", "användarnamn"
    ],
    "company": [
        "company", "bolag", "företag"
    ],
    "warranty": [
        "warranty", "garanti"
    ],
}

STATUS_NORMALIZATION = {
    "ready": "Ready to Deploy",
    "ready to deploy": "Ready to Deploy",
    "deploy": "Ready to Deploy",
    "klar": "Ready to Deploy",
    "in use": "Deployed",
    "deployed": "Deployed",
    "active": "Deployed",
    "aktiv": "Deployed",
    "retired": "Retired",
    "disposed": "Retired",
    "utrangerad": "Retired",
    "pending": "Pending",
    "pending diagnostic": "Pending Diagnostic",
    "repair": "Pending",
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
    "smartphone": "Smartphone",
    "smartphones": "Smartphone",
    "tablet": "Tablet",
    "tablets": "Tablet",
    "monitor": "Monitor",
    "printer": "Printer",
    "accessory": "Accessory",
}

NULL_LIKE_VALUES = {
    "",
    "-",
    "--",
    "n/a",
    "n a",
    "na",
    "null",
    "none",
    "nan",
    "ej angivet",
    "okänd",
    "okand",
    "unknown",
    "undefined",
}


@dataclass
class MappingResult:
    mapped_df: pd.DataFrame
    matched_columns: Dict[str, str]
    unmatched_input_columns: List[str]
    missing_standard_columns: List[str]
    manual_overrides: Dict[str, str]
    mapping_confidence: Dict[str, str]
    defaults_applied_count: int
    defaults_applied_by_field: Dict[str, int]


@dataclass
class ValidationResult:
    issues_df: pd.DataFrame
    summary: Dict[str, Any]
    quality_score: int
    readiness_label: str
    readiness_reason: str


@dataclass
class SourceMetadata:
    file_name: str
    file_size_bytes: int
    file_sha256: str
    row_count: int
    column_count: int
    sheet_name: Optional[str]
    header_row: int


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

    normalized_raw = value.strip().lower()
    normalized_header_value = normalize_header(value)

    if normalized_raw in NULL_LIKE_VALUES or normalized_header_value in NULL_LIKE_VALUES:
        return ""

    return value


def prettify_field_name(field_name: str) -> str:
    return COLUMN_LABELS.get(field_name, field_name.replace("_", " ").title())


def safe_file_name(filename: str) -> str:
    filename = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)
    return filename[:150]


def compute_sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build_lookup_for_profile(profile_columns: List[str]) -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    for standard_name, synonyms in COLUMN_SYNONYMS.items():
        if standard_name not in profile_columns:
            continue

        lookup[normalize_header(standard_name)] = standard_name
        for synonym in synonyms:
            lookup[normalize_header(synonym)] = standard_name

    return lookup


def build_template_dataframe(profile_name: str = "snipeit_assets_v1") -> pd.DataFrame:
    if profile_name in {"billigteknik_import_spec_v1", "billigteknik_sample_passthrough_v1"}:
        return pd.DataFrame([
            {
                "full_name": "Billigteknik - Test",
                "email": "lovgren.andre@gmail.com",
                "username": "andlov",
                "item_name": "Dell Latitude 5420",
                "category": "Laptop",
                "model_name": "Latitude 5420",
                "manufacturer": "Dell",
                "model_number": "",
                "serial_number": "ABC123456",
                "asset_tag": "",
                "location": "",
                "notes": "Class A | Activation lock removed",
                "purchase_date": "",
                "purchase_cost": "2500",
                "company": "Billigteknik Sweden AB",
                "status": "Pending Diagnostic",
                "warranty": "30 days",
                "supplier": "3Stepit Sweden",
            }
        ])

    return pd.DataFrame([
        {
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
        }
    ])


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
                width = min(max(width, max(sample_lengths, default=width) + 2), 42)
            try:
                worksheet.column_dimensions[chr(64 + idx)].width = width
            except Exception:
                pass

    output.seek(0)
    return output.getvalue()


def json_to_bytes(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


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
    return pd.read_csv(io.BytesIO(raw), dtype=str, encoding=encoding, header=header_row)


def get_excel_sheet_names(uploaded_file) -> List[str]:
    uploaded_file.seek(0)
    xls = pd.ExcelFile(uploaded_file)
    return xls.sheet_names


def read_excel_with_header_row(uploaded_file, sheet_name: str, header_row: int) -> pd.DataFrame:
    uploaded_file.seek(0)
    return pd.read_excel(uploaded_file, sheet_name=sheet_name, dtype=str, header=header_row)


def clean_source_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
    df = df.fillna("")
    for col in df.columns:
        df[col] = df[col].map(normalize_value)
    return df


def build_source_metadata(
    file_name: str,
    raw_bytes: bytes,
    df: pd.DataFrame,
    sheet_name: Optional[str],
    header_row: int,
) -> SourceMetadata:
    return SourceMetadata(
        file_name=safe_file_name(file_name),
        file_size_bytes=len(raw_bytes),
        file_sha256=compute_sha256(raw_bytes),
        row_count=len(df),
        column_count=len(df.columns),
        sheet_name=sheet_name,
        header_row=header_row,
    )


def get_profile_seed_mapping(profile_name: str) -> Dict[str, str]:
    if profile_name == "billigteknik_import_spec_v1":
        return {
            "item_name": "Device Name",
            "category": "Product Group",
            "model_name": "Account Device Name",
            "manufacturer": "Manufacturer",
            "serial_number": "Serial Number",
            "notes": "Device Errors",
            "purchase_cost": "BT",
        }

    if profile_name == "billigteknik_sample_passthrough_v1":
        return {
            "full_name": "Full Name",
            "email": "Email",
            "username": "Username",
            "item_name": "Item Name",
            "category": "Category",
            "model_name": "Model name",
            "manufacturer": "Manufacturer",
            "model_number": "Model Number",
            "serial_number": "Serial number",
            "asset_tag": "Asset Tag",
            "location": "Location",
            "notes": "Notes",
            "purchase_date": "Purchase Date",
            "purchase_cost": "Purchase Cost",
            "company": "Company",
            "status": "Status",
            "warranty": "Warranty",
            "supplier": "Supplier",
        }

    return {}


def suggest_auto_mapping(
    columns: List[str],
    profile_columns: List[str],
) -> Tuple[Dict[str, str], Dict[str, str], List[str]]:
    lookup = build_lookup_for_profile(profile_columns)

    matched_columns: Dict[str, str] = {}
    mapping_confidence: Dict[str, str] = {}
    unmatched_input_columns: List[str] = []

    for original_col in columns:
        normalized_col = normalize_header(original_col)
        if normalized_col in lookup:
            standard_name = lookup[normalized_col]
            if standard_name not in matched_columns:
                matched_columns[standard_name] = original_col
                mapping_confidence[standard_name] = (
                    "exact" if normalized_col == normalize_header(standard_name) else "synonym"
                )
            else:
                unmatched_input_columns.append(original_col)
        else:
            unmatched_input_columns.append(original_col)

    return matched_columns, mapping_confidence, unmatched_input_columns


def normalize_status(value: str) -> str:
    norm = normalize_header(value)
    return STATUS_NORMALIZATION.get(norm, value)


def normalize_category(value: str) -> str:
    norm = normalize_header(value)
    return CATEGORY_NORMALIZATION.get(norm, value)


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


def merge_note_values(left: str, right: str) -> str:
    left = normalize_value(left)
    right = normalize_value(right)

    if left and right:
        if left == right:
            return left
        return f"{left} | {right}"
    return left or right


def apply_profile_specific_rules(mapped_df: pd.DataFrame, profile_name: str) -> pd.DataFrame:
    profile = PROFILE_OPTIONS[profile_name]
    status_notes_mode = profile.get("status_notes_mode", False)
    default_status = profile.get("defaults", {}).get("status", "")
    allowed_statuses = set(profile.get("allowed_statuses", []))
    strict_blank_fields = profile.get("strict_blank_fields", [])

    # 1. Flytta fria status-texter till notes och sätt riktig systemstatus
    if status_notes_mode and "status" in mapped_df.columns and "notes" in mapped_df.columns:
        new_status_values = []
        new_notes_values = []

        for _, row in mapped_df.iterrows():
            status_value = normalize_value(row.get("status", ""))
            notes_value = normalize_value(row.get("notes", ""))

            if status_value and status_value not in allowed_statuses:
                combined_notes = merge_note_values(notes_value, status_value)
                new_notes_values.append(combined_notes)
                new_status_values.append(default_status)
            else:
                new_notes_values.append(notes_value)
                new_status_values.append(status_value or default_status)

        mapped_df["notes"] = new_notes_values
        mapped_df["status"] = new_status_values

    # 2. Tvinga vissa fält att vara tomma enligt profilregler
    for field_name in strict_blank_fields:
        if field_name in mapped_df.columns:
            mapped_df[field_name] = ""

    # 3. Smart fallback: om Model Name saknas men Item Name finns,
    #    använd Item Name som fallback
    if "model_name" in mapped_df.columns and "item_name" in mapped_df.columns:
        mapped_df["model_name"] = mapped_df.apply(
            lambda row: row["item_name"]
            if normalize_value(row.get("model_name", "")) == "" and normalize_value(row.get("item_name", "")) != ""
            else row["model_name"],
            axis=1,
        )

    return mapped_df


def apply_mapping_to_dataframe(
    source_df: pd.DataFrame,
    selected_mapping: Dict[str, str],
    profile_name: str,
    auto_confidence: Optional[Dict[str, str]] = None,
) -> MappingResult:
    auto_confidence = auto_confidence or {}
    profile = PROFILE_OPTIONS[profile_name]
    profile_columns = profile["columns"]
    profile_defaults = profile["defaults"]
    locked_defaults = set(profile.get("locked_defaults", []))

    mapped_data = {}
    mapping_confidence: Dict[str, str] = {}
    defaults_applied_by_field: Dict[str, int] = {}
    defaults_applied_count = 0

    row_count = max(len(source_df), 1)
    empty_series = pd.Series([""] * row_count, dtype="string")

    for target_col in profile_columns:
        source_col = selected_mapping.get(target_col)

        if target_col in locked_defaults:
            mapped_data[target_col] = empty_series.copy()
            mapping_confidence[target_col] = "locked_default"
            continue

        if source_col and source_col in source_df.columns:
            series = source_df[source_col].copy()
            if len(series) == 0:
                series = empty_series.copy()
            mapped_data[target_col] = series.reset_index(drop=True)
            mapping_confidence[target_col] = auto_confidence.get(target_col, "manual")
        else:
            mapped_data[target_col] = empty_series.copy()
            mapping_confidence[target_col] = "default"

    mapped_df = pd.DataFrame(mapped_data)

    for col in mapped_df.columns:
        mapped_df[col] = mapped_df[col].map(normalize_value)

    for col, default_value in profile_defaults.items():
        if col in mapped_df.columns:
            before_empty = int(mapped_df[col].map(normalize_value).eq("").sum())
            mapped_df[col] = mapped_df[col].apply(
                lambda x: default_value if normalize_value(x) == "" else x
            )
            defaults_applied_by_field[col] = before_empty
            defaults_applied_count += before_empty

    if "status" in mapped_df.columns:
        mapped_df["status"] = mapped_df["status"].map(normalize_status)

    if "category" in mapped_df.columns:
        mapped_df["category"] = mapped_df["category"].map(normalize_category)

    if "purchase_cost" in mapped_df.columns:
        mapped_df["purchase_cost"] = mapped_df["purchase_cost"].map(normalize_purchase_cost)

    if "purchase_date" in mapped_df.columns:
        normalized_dates = mapped_df["purchase_date"].map(normalize_purchase_date)
        mapped_df["purchase_date"] = [d[0] for d in normalized_dates]

    mapped_df = apply_profile_specific_rules(mapped_df, profile_name=profile_name)

    matched_columns = selected_mapping.copy()
    unmatched_input_columns = [c for c in source_df.columns if c not in selected_mapping.values()]
    missing_standard_columns = [c for c in profile_columns if c not in selected_mapping and c not in locked_defaults]

    return MappingResult(
        mapped_df=mapped_df,
        matched_columns=matched_columns,
        unmatched_input_columns=unmatched_input_columns,
        missing_standard_columns=missing_standard_columns,
        manual_overrides=selected_mapping,
        mapping_confidence=mapping_confidence,
        defaults_applied_count=defaults_applied_count,
        defaults_applied_by_field=defaults_applied_by_field,
    )


def calculate_quality_score(summary: Dict[str, int]) -> int:
    score = 100
    score -= summary.get("errors", 0) * 10
    score -= summary.get("warnings", 0) * 1
    score -= summary.get("duplicate_serials", 0) * 5
    score -= summary.get("rows_missing_required", 0) * 5
    score -= summary.get("rows_with_invalid_status", 0) * 2
    score -= summary.get("rows_violating_strict_blank", 0) * 5
    return max(0, min(100, score))


def classify_readiness(summary: Dict[str, int], quality_score: int) -> Tuple[str, str]:
    if summary.get("errors", 0) > 0:
        return "Not ready", "Exporten innehåller blockerande fel."
    if summary.get("warnings", 0) > 0 or quality_score < 80:
        return "Needs review", "Exporten fungerar men bör granskas innan import."
    return "Ready for manual import", "Exporten ser tillräckligt bra ut för manuell importgranskning."


def validate_mapped_dataframe(
    df: pd.DataFrame,
    required_fields: Optional[List[str]] = None,
    allowed_statuses: Optional[List[str]] = None,
    locked_defaults: Optional[List[str]] = None,
    strict_blank_fields: Optional[List[str]] = None,
) -> ValidationResult:
    required_fields = required_fields or ["serial", "name"]
    allowed_statuses = allowed_statuses or []
    locked_defaults = locked_defaults or []
    strict_blank_fields = strict_blank_fields or []
    issues = []

    rows_with_invalid_status = 0
    rows_with_empty_nondefault_required = 0
    rows_violating_strict_blank = 0

    for idx, row in df.iterrows():
        row_number = idx + 2

        for field in required_fields:
            value = normalize_value(row.get(field, ""))
            if not value:
                issues.append({
                    "row_number": row_number,
                    "field": field,
                    "severity": "error",
                    "message": f"{prettify_field_name(field)} saknas."
                })
                if field not in locked_defaults:
                    rows_with_empty_nondefault_required += 1

        for field in strict_blank_fields:
            value = normalize_value(row.get(field, ""))
            if value:
                rows_violating_strict_blank += 1
                issues.append({
                    "row_number": row_number,
                    "field": field,
                    "severity": "error",
                    "message": f"{prettify_field_name(field)} ska vara tom enligt profilregeln."
                })

        purchase_cost = normalize_value(row.get("purchase_cost", ""))
        purchase_date = normalize_value(row.get("purchase_date", ""))
        status_value = normalize_value(row.get("status", ""))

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

        if allowed_statuses and status_value and status_value not in allowed_statuses:
            rows_with_invalid_status += 1
            issues.append({
                "row_number": row_number,
                "field": "status",
                "severity": "warning",
                "message": f"Status '{status_value}' finns inte i tillåten lista."
            })

    serial_field = "serial_number" if "serial_number" in df.columns else "serial"
    if serial_field in df.columns:
        serial_series = df[serial_field].map(normalize_value)
        duplicate_serial_mask = serial_series.ne("") & serial_series.duplicated(keep=False)
        for idx in df.index[duplicate_serial_mask]:
            issues.append({
                "row_number": idx + 2,
                "field": serial_field,
                "severity": "error",
                "message": f"Dubblett av Serial Number: '{df.loc[idx, serial_field]}'."
            })
        duplicate_serials = int(duplicate_serial_mask.sum())
    else:
        duplicate_serials = 0

    asset_tag_field = "asset_tag"
    if asset_tag_field in df.columns:
        asset_tag_series = df[asset_tag_field].map(normalize_value)
        duplicate_asset_tag_mask = asset_tag_series.ne("") & asset_tag_series.duplicated(keep=False)
        for idx in df.index[duplicate_asset_tag_mask]:
            issues.append({
                "row_number": idx + 2,
                "field": asset_tag_field,
                "severity": "warning",
                "message": f"Dubblett av Asset Tag: '{df.loc[idx, asset_tag_field]}'."
            })
        duplicate_asset_tags = int(duplicate_asset_tag_mask.sum())
    else:
        duplicate_asset_tags = 0

    total_cells = int(df.shape[0] * df.shape[1]) if not df.empty else 0

    if not df.empty:
        empty_mask_df = df.apply(lambda col: col.map(lambda x: normalize_value(x) == ""))
        empty_cells = int(empty_mask_df.sum().sum())
    else:
        empty_cells = 0

    empty_cell_ratio = round((empty_cells / total_cells) * 100, 1) if total_cells else 0.0

    issues_df = pd.DataFrame(issues)

    summary = {
        "rows": len(df),
        "errors": int((issues_df["severity"] == "error").sum()) if not issues_df.empty else 0,
        "warnings": int((issues_df["severity"] == "warning").sum()) if not issues_df.empty else 0,
        "info": int((issues_df["severity"] == "info").sum()) if not issues_df.empty else 0,
        "rows_missing_required": sum(
            int(df[field].map(normalize_value).eq("").sum())
            for field in required_fields if field in df.columns
        ),
        "rows_with_empty_nondefault_required": rows_with_empty_nondefault_required,
        "rows_with_invalid_status": rows_with_invalid_status,
        "rows_violating_strict_blank": rows_violating_strict_blank,
        "duplicate_serials": duplicate_serials,
        "duplicate_asset_tags": duplicate_asset_tags,
        "empty_cell_ratio": empty_cell_ratio,
    }

    quality_score = calculate_quality_score(summary)
    readiness_label, readiness_reason = classify_readiness(summary, quality_score)

    return ValidationResult(
        issues_df=issues_df,
        summary=summary,
        quality_score=quality_score,
        readiness_label=readiness_label,
        readiness_reason=readiness_reason,
    )


def build_mapping_export_payload(
    profile_name: str,
    result: MappingResult,
    validation_result: ValidationResult,
    metadata: SourceMetadata,
) -> dict:
    return {
        "profile": profile_name,
        "source_metadata": {
            "file_name": metadata.file_name,
            "file_size_bytes": metadata.file_size_bytes,
            "file_sha256": metadata.file_sha256,
            "row_count": metadata.row_count,
            "column_count": metadata.column_count,
            "sheet_name": metadata.sheet_name,
            "header_row": metadata.header_row,
        },
        "matched_columns": result.matched_columns,
        "mapping_confidence": result.mapping_confidence,
        "missing_standard_columns": result.missing_standard_columns,
        "defaults_applied_count": result.defaults_applied_count,
        "defaults_applied_by_field": result.defaults_applied_by_field,
        "validation_summary": validation_result.summary,
        "quality_score": validation_result.quality_score,
        "readiness_label": validation_result.readiness_label,
        "readiness_reason": validation_result.readiness_reason,
    }