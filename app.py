import os
from pathlib import Path
import tomllib

import pandas as pd
import streamlit as st

from config import (
    APP_TITLE,
    APP_SUBTITLE,
    APP_VERSION,
    DEFAULT_PROFILE,
    MAX_FILE_SIZE_BYTES,
    PROFILE_OPTIONS,
    VISIBLE_PROFILES,
)
from uploader_core import (
    build_template_dataframe,
    build_source_metadata,
    build_mapping_export_payload,
    dataframe_to_csv_bytes,
    dataframe_to_xlsx_bytes,
    json_to_bytes,
    prettify_field_name,
    read_csv_with_header_row,
    get_excel_sheet_names,
    read_excel_with_header_row,
    clean_source_dataframe,
    suggest_auto_mapping,
    apply_mapping_to_dataframe,
    validate_mapped_dataframe,
    get_profile_seed_mapping,
)
from api_client import SnipeITApiClient


def clear_working_session() -> None:
    keys_to_delete = [k for k in st.session_state.keys()]
    for key in keys_to_delete:
        del st.session_state[key]


def load_api_config() -> tuple[str | None, str | None]:
    secrets_dict = {}

    local_secrets_path = Path(".streamlit/secrets.toml")
    global_secrets_path = Path.home() / ".streamlit" / "secrets.toml"

    for path in [local_secrets_path, global_secrets_path]:
        if path.exists():
            try:
                with open(path, "rb") as f:
                    secrets_dict = tomllib.load(f)
                break
            except Exception:
                secrets_dict = {}

    base_url = secrets_dict.get("SNIPEIT_BASE_URL") or os.getenv("SNIPEIT_BASE_URL")
    api_key = secrets_dict.get("SNIPEIT_API_KEY") or os.getenv("SNIPEIT_API_KEY")

    return base_url, api_key


def main() -> None:
    st.set_page_config(
        page_title=f"{APP_TITLE} – {APP_VERSION}",
        layout="wide",
    )

    st.title(APP_TITLE)
    st.caption(APP_SUBTITLE)

    top_col1, top_col2 = st.columns([5, 1])
    with top_col2:
        if st.button("Rensa session"):
            clear_working_session()
            st.rerun()

    with st.expander("Om lösningen", expanded=True):
        st.markdown(
            """
Den här applikationen är byggd för att:

- läsa in CSV- och Excel-filer
- standardisera kolumnstruktur mot en definierad importprofil
- validera kritiska fält innan export
- producera en färdig exportfil för manuell vidarehantering i Snipe-IT

Det primära arbetsläget i denna release är **Billigteknik Import Profile**, där affärsregler, standardvärden och validering är låsta enligt definierad importprocess.
            """
        )

    profile_name = DEFAULT_PROFILE
    profile = PROFILE_OPTIONS[profile_name]

    st.subheader("Aktiv importprofil")
    st.info(profile["label"])

    if len(VISIBLE_PROFILES) > 1:
        with st.expander("Byt profil"):
            selected_profile = st.selectbox(
                "Välj importprofil",
                options=VISIBLE_PROFILES,
                index=VISIBLE_PROFILES.index(DEFAULT_PROFILE),
                format_func=lambda x: PROFILE_OPTIONS[x]["label"],
            )
            profile_name = selected_profile
            profile = PROFILE_OPTIONS[profile_name]

    template_df = build_template_dataframe(profile_name=profile_name)

    st.subheader("Template")
    st.write("Ladda ner exempeltemplate för att se målformatet som exporten bygger på.")
    st.download_button(
        label="Ladda ner exempeltemplate (.xlsx)",
        data=dataframe_to_xlsx_bytes(template_df, sheet_name="Template"),
        file_name=f"{profile_name}_template.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    uploaded_file = st.file_uploader(
        "Ladda upp CSV- eller Excel-fil",
        type=["csv", "xlsx", "xls"],
    )

    if uploaded_file is None:
        st.info("Ladda upp en fil för att starta importflödet.")
        return

    if uploaded_file.size > MAX_FILE_SIZE_BYTES:
        st.error(f"Filen är för stor. Max tillåten storlek är {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB.")
        return

    file_name = uploaded_file.name.lower()
    sheet_name = None
    header_row_display = 1

    st.subheader("1. Inläst källdata")

    if file_name.endswith(".csv"):
        header_row_display = st.number_input(
            "Vilken rad innehåller kolumnrubrikerna?",
            min_value=1,
            max_value=20,
            value=1,
            step=1,
        )
        raw_bytes = uploaded_file.getvalue()
        try:
            raw_df = read_csv_with_header_row(raw_bytes, header_row=header_row_display - 1)
        except Exception as exc:
            st.error(f"Kunde inte läsa CSV-filen: {exc}")
            return

    elif file_name.endswith(".xlsx") or file_name.endswith(".xls"):
        raw_bytes = uploaded_file.getvalue()

        try:
            sheet_names = get_excel_sheet_names(uploaded_file)
        except Exception as exc:
            st.error(f"Kunde inte läsa Excel-filen: {exc}")
            return

        sheet_name = st.selectbox("Välj sheet", options=sheet_names)
        header_row_display = st.number_input(
            "Vilken rad innehåller kolumnrubrikerna?",
            min_value=1,
            max_value=30,
            value=1,
            step=1,
        )

        try:
            raw_df = read_excel_with_header_row(
                uploaded_file,
                sheet_name=sheet_name,
                header_row=header_row_display - 1,
            )
        except Exception as exc:
            st.error(f"Kunde inte läsa Excel-filen: {exc}")
            return
    else:
        st.error("Endast CSV och Excel stöds.")
        return

    raw_df = clean_source_dataframe(raw_df)

    if raw_df.empty:
        st.error("Filen lästes in men innehåller inga användbara rader.")
        return

    source_metadata = build_source_metadata(
        file_name=uploaded_file.name,
        raw_bytes=raw_bytes,
        df=raw_df,
        sheet_name=sheet_name,
        header_row=header_row_display,
    )

    st.write(f"Filnamn: **{source_metadata.file_name}**")
    st.write(f"Filstorlek: **{source_metadata.file_size_bytes} bytes**")
    st.write(f"SHA-256: **{source_metadata.file_sha256[:16]}...**")
    if sheet_name:
        st.write(f"Sheet: **{sheet_name}**")
    st.write(f"Headerrad: **{header_row_display}**")
    st.write(f"Antal rader: **{len(raw_df)}**")
    st.dataframe(raw_df.head(20), use_container_width=True)

    auto_mapping, auto_confidence, unmatched_auto = suggest_auto_mapping(
        list(raw_df.columns),
        profile["columns"],
    )
    seed_mapping = get_profile_seed_mapping(profile_name)

    st.subheader("2. Kolumnmappning")

    map_col1, map_col2 = st.columns([1, 1])

    with map_col1:
        st.markdown("**Auto-matchade kolumner**")
        if auto_mapping:
            auto_rows = pd.DataFrame(
                [
                    {
                        "Standardfält": prettify_field_name(k),
                        "Källkolumn": v,
                        "Confidence": auto_confidence.get(k, "unknown"),
                    }
                    for k, v in auto_mapping.items()
                ]
            )
            st.dataframe(auto_rows, use_container_width=True)
        else:
            st.warning("Inga kolumner kunde matchas automatiskt.")

    with map_col2:
        st.markdown("**Ej auto-matchade källkolumner**")
        if unmatched_auto:
            st.dataframe(pd.DataFrame({"Källkolumn": unmatched_auto}), use_container_width=True)
        else:
            st.success("Alla källkolumner fick en tydlig matchning eller ignorerades korrekt.")

    st.markdown("### Mappning")
    st.caption("Affärskritiska fält i denna profil är låsta enligt definierade importregler.")

    options = ["— Ignorera —"] + list(raw_df.columns)
    selected_mapping = {}

    mapping_cols = st.columns(2)
    for idx, standard_col in enumerate(profile["columns"]):
        target_col = mapping_cols[idx % 2]
        with target_col:
            default_value = auto_mapping.get(
                standard_col,
                seed_mapping.get(standard_col, "— Ignorera —")
            )

            if default_value not in options:
                default_value = "— Ignorera —"

            disabled_field = standard_col in profile.get("locked_defaults", [])

            selected = st.selectbox(
                prettify_field_name(standard_col),
                options=options,
                index=options.index(default_value),
                key=f"map_{standard_col}",
                disabled=disabled_field,
            )

            if (selected != "— Ignorera —") and not disabled_field:
                selected_mapping[standard_col] = selected

    reverse_map = {}
    for standard_field, source_col in selected_mapping.items():
        reverse_map.setdefault(source_col, []).append(standard_field)

    duplicate_mapping_conflicts = {
        source: fields for source, fields in reverse_map.items() if len(fields) > 1
    }

    if duplicate_mapping_conflicts:
        st.warning("Samma källkolumn har mappats till flera standardfält. Kontrollera detta innan export.")
        conflict_rows = pd.DataFrame(
            [
                {
                    "Källkolumn": source,
                    "Standardfält": ", ".join(prettify_field_name(f) for f in fields),
                }
                for source, fields in duplicate_mapping_conflicts.items()
            ]
        )
        st.dataframe(conflict_rows, use_container_width=True)

    result = apply_mapping_to_dataframe(
        raw_df,
        selected_mapping,
        profile_name=profile_name,
        auto_confidence=auto_confidence,
    )

    st.subheader("3. Resultat av mappning")
    res_col1, res_col2 = st.columns(2)

    with res_col1:
        st.markdown("**Aktiv mapping**")
        if result.matched_columns:
            mapping_rows = pd.DataFrame(
                [
                    {
                        "Standardfält": prettify_field_name(standard),
                        "Källkolumn": source,
                        "Confidence": result.mapping_confidence.get(standard, "unknown"),
                    }
                    for standard, source in result.matched_columns.items()
                ]
            )
            st.dataframe(mapping_rows, use_container_width=True)
        else:
            st.info("Profilen använder främst låsta fält och definierade standardvärden.")

    with res_col2:
        st.markdown("**Ej mappade standardfält**")
        if result.missing_standard_columns:
            st.dataframe(
                pd.DataFrame({"Standardfält": [prettify_field_name(c) for c in result.missing_standard_columns]}),
                use_container_width=True,
            )
        else:
            st.success("Alla relevanta standardfält är hanterade.")

    st.subheader("4. Import readiness")

    readiness_validation = validate_mapped_dataframe(
        result.mapped_df,
        required_fields=profile["required_fields"],
        allowed_statuses=profile.get("allowed_statuses", []),
        locked_defaults=profile.get("locked_defaults", []),
        strict_blank_fields=profile.get("strict_blank_fields", []),
    )

    summary = readiness_validation.summary
    issues_df = readiness_validation.issues_df
    quality_score = readiness_validation.quality_score

    r1, r2, r3 = st.columns([1, 1, 2])
    with r1:
        st.metric("Quality score", quality_score)
    with r2:
        st.metric("Readiness", readiness_validation.readiness_label)
    with r3:
        st.info(readiness_validation.readiness_reason)

    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Rader", summary["rows"])
    s2.metric("Errors", summary["errors"])
    s3.metric("Warnings", summary["warnings"])
    s4.metric("Info", summary["info"])

    s5, s6, s7, s8 = st.columns(4)
    s5.metric("Saknar obligatoriska", summary["rows_missing_required"])
    s6.metric("Ogiltig status", summary["rows_with_invalid_status"])
    s7.metric("Dubblett serial", summary["duplicate_serials"])
    s8.metric("Tomma celler %", summary["empty_cell_ratio"])

    s9, s10, s11 = st.columns(3)
    s9.metric("Defaults applicerade", result.defaults_applied_count)
    s10.metric("Dubblett asset tag", summary["duplicate_asset_tags"])
    s11.metric("Bryter blank-regel", summary["rows_violating_strict_blank"])

    if result.defaults_applied_count > len(result.mapped_df) * 4:
        st.warning("Många defaultvärden har applicerats. Kontrollera att exporten verkligen bygger på rätt källdata.")

    st.subheader("5. Valideringsrapport")
    if issues_df.empty:
        st.success("Inga radnivåfel eller varningar hittades.")
    else:
        severity_filter = st.multiselect(
            "Filtrera på severity",
            options=["error", "warning", "info"],
            default=["error", "warning", "info"],
        )
        filtered_issues = issues_df[issues_df["severity"].isin(severity_filter)]
        st.dataframe(filtered_issues, use_container_width=True)

    st.subheader("6. Standardiserad export")
    st.dataframe(result.mapped_df.head(20), use_container_width=True)

    csv_bytes = dataframe_to_csv_bytes(result.mapped_df)
    xlsx_bytes = dataframe_to_xlsx_bytes(result.mapped_df, sheet_name="SnipeIT_Import")

    mapping_export_payload = build_mapping_export_payload(
        profile_name=profile_name,
        result=result,
        validation_result=readiness_validation,
        metadata=source_metadata,
    )

    download_col1, download_col2, download_col3, download_col4 = st.columns(4)

    with download_col1:
        st.download_button(
            label="Ladda ner standardiserad CSV",
            data=csv_bytes,
            file_name=f"{profile_name}_standardized_import.csv",
            mime="text/csv",
        )

    with download_col2:
        st.download_button(
            label="Ladda ner standardiserad Excel",
            data=xlsx_bytes,
            file_name=f"{profile_name}_standardized_import.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    with download_col3:
        validation_export = issues_df if not issues_df.empty else pd.DataFrame([
            {
                "row_number": "",
                "field": "",
                "severity": "info",
                "message": "Inga fel hittades."
            }
        ])
        st.download_button(
            label="Ladda ner valideringsrapport",
            data=dataframe_to_csv_bytes(validation_export),
            file_name=f"{profile_name}_validation_report.csv",
            mime="text/csv",
        )

    with download_col4:
        st.download_button(
            label="Ladda ner mapping-konfiguration",
            data=json_to_bytes(mapping_export_payload),
            file_name=f"{profile_name}_mapping_config.json",
            mime="application/json",
        )

    st.subheader("7. Integrationsberedskap")
    st.caption("Verklig API-uppladdning kan aktiveras senare när rätt Snipe-IT-miljö och nycklar finns tillgängliga.")

    base_url, api_key = load_api_config()
    api_client = SnipeITApiClient(base_url=base_url, api_key=api_key)

    if api_client.is_configured():
        st.success("API-klient är konfigurerad. Nästa steg kan vara verklig upload-logik.")
    else:
        st.info("API-klient är ännu inte konfigurerad. Nuvarande release är optimerad för säker validering och export.")

    with st.expander("Status för denna release"):
        st.markdown(
            """
### Den här releasen är byggd för att:
- standardisera inventariefiler mot en definierad importprofil
- låsa affärskritiska fält enligt överenskommen process
- validera datakvalitet före export
- ge en tydlig readiness-bedömning innan vidare import

### Nästa steg efter godkänd genomgång
1. Bekräfta affärsregler och standardvärden
2. Låsa eventuella ytterligare profilregler
3. Implementera verklig API-upload
4. Utöka stöd för fler filtyper vid behov
            """
        )

    st.caption("Pilot Release – redo för strukturerad genomgång, manuell importberedning och vidare produktionsplanering.")


if __name__ == "__main__":
    main()