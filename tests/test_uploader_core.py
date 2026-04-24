import pandas as pd

from config import PROFILE_OPTIONS
from uploader_core import (
    normalize_header,
    normalize_value,
    normalize_purchase_cost,
    normalize_purchase_date,
    suggest_auto_mapping,
    apply_mapping_to_dataframe,
    validate_mapped_dataframe,
    get_profile_seed_mapping,
)


def test_normalize_header_handles_swedish_characters():
    assert normalize_header("Inköpsdatum") == "inkopsdatum"
    assert normalize_header("Serienummer") == "serienummer"


def test_normalize_value_converts_null_like_to_empty():
    assert normalize_value("N/A") == ""
    assert normalize_value(" null ") == ""
    assert normalize_value(" Lenovo ") == "Lenovo"


def test_normalize_purchase_cost():
    assert normalize_purchase_cost("8 500,50 kr") == "8500.50"
    assert normalize_purchase_cost("1000") == "1000"


def test_normalize_purchase_date():
    value, ok = normalize_purchase_date("2025-04-01")
    assert ok is True
    assert value == "2025-04-01"

    value2, ok2 = normalize_purchase_date("2025/13/99")
    assert ok2 is False
    assert value2 == "2025/13/99"


def test_suggest_auto_mapping_generic_profile():
    columns = ["Serienummer", "Namn", "Inköpsdatum"]
    profile_columns = PROFILE_OPTIONS["snipeit_assets_v1"]["columns"]

    matched, confidence, unmatched = suggest_auto_mapping(columns, profile_columns)

    assert matched["serial"] == "Serienummer"
    assert matched["name"] == "Namn"
    assert matched["purchase_date"] == "Inköpsdatum"
    assert len(unmatched) == 0


def test_billigteknik_strict_seed_mapping():
    seed = get_profile_seed_mapping("billigteknik_import_spec_v1")

    assert seed["item_name"] == "Device Name"
    assert seed["category"] == "Product Group"
    assert seed["model_name"] == "Account Device Name"
    assert seed["manufacturer"] == "Manufacturer"
    assert seed["serial_number"] == "Serial Number"
    assert seed["notes"] == "Device Errors"
    assert seed["purchase_cost"] == "BT"


def test_billigteknik_strict_defaults_are_applied_when_missing():
    df = pd.DataFrame([{}])

    result = apply_mapping_to_dataframe(
        source_df=df,
        selected_mapping={},
        profile_name="billigteknik_import_spec_v1",
        auto_confidence={},
    )

    row = result.mapped_df.iloc[0]

    assert row["full_name"] == "Billigteknik - Test"
    assert row["email"] == "lovgren.andre@gmail.com"
    assert row["username"] == "andlov"
    assert row["company"] == "Billigteknik Sweden AB"
    assert row["status"] == "Pending Diagnostic"
    assert row["warranty"] == "30 days"
    assert row["supplier"] == "3Stepit Sweden"
    assert row["asset_tag"] == ""


def test_billigteknik_strict_profile_mapping():
    df = pd.DataFrame(
        [
            {
                "Device Name": "Dell Latitude 5420",
                "Product Group": "Laptop",
                "Account Device Name": "Latitude 5420",
                "Manufacturer": "Dell",
                "Serial Number": "ABC123456",
                "Device Errors": "Battery warning",
                "BT": "2500,00",
            }
        ]
    )

    selected_mapping = {
        "item_name": "Device Name",
        "category": "Product Group",
        "model_name": "Account Device Name",
        "manufacturer": "Manufacturer",
        "serial_number": "Serial Number",
        "notes": "Device Errors",
        "purchase_cost": "BT",
    }

    result = apply_mapping_to_dataframe(
        source_df=df,
        selected_mapping=selected_mapping,
        profile_name="billigteknik_import_spec_v1",
        auto_confidence={},
    )

    row = result.mapped_df.iloc[0]
    assert row["full_name"] == "Billigteknik - Test"
    assert row["company"] == "Billigteknik Sweden AB"
    assert row["status"] == "Pending Diagnostic"
    assert row["item_name"] == "Dell Latitude 5420"
    assert row["serial_number"] == "ABC123456"
    assert row["purchase_cost"] == "2500.00"
    assert row["asset_tag"] == ""


def test_billigteknik_passthrough_moves_invalid_status_to_notes():
    df = pd.DataFrame([
        {
            "Full Name": "SPN AB",
            "Email": "itad@cirkulerad.se",
            "Username": "eb_spnab",
            "Item Name": "iPhone 13",
            "Category": "Smartphones",
            "Model name": "iPhone 13 128GB",
            "Manufacturer": "Apple",
            "Model Number": "128",
            "Serial number": "ABC123",
            "Asset Tag": "C724",
            "Location": "Billigteknik AB",
            "Notes": "Class A",
            "Purchase Date": "01/22/2025",
            "Purchase Cost": "3425",
            "Company": "SPN AB",
            "Status": "Activation lock removed",
            "Warranty": "12",
            "Supplier": "3stepIT SWE",
        }
    ])

    selected_mapping = {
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

    result = apply_mapping_to_dataframe(
        source_df=df,
        selected_mapping=selected_mapping,
        profile_name="billigteknik_sample_passthrough_v1",
        auto_confidence={},
    )

    row = result.mapped_df.iloc[0]
    assert row["status"] == "Pending Diagnostic"
    assert "Class A" in row["notes"]
    assert "Activation lock removed" in row["notes"]


def test_billigteknik_strict_asset_tag_must_be_blank():
    df = pd.DataFrame([
        {
            "Device Name": "Laptop A",
            "Product Group": "Laptop",
            "Account Device Name": "Latitude 5420",
            "Manufacturer": "Dell",
            "Serial Number": "ABC123",
            "Device Errors": "",
            "BT": "1000",
        }
    ])

    result = apply_mapping_to_dataframe(
        source_df=df,
        selected_mapping={
            "item_name": "Device Name",
            "category": "Product Group",
            "model_name": "Account Device Name",
            "manufacturer": "Manufacturer",
            "serial_number": "Serial Number",
            "purchase_cost": "BT",
        },
        profile_name="billigteknik_import_spec_v1",
        auto_confidence={},
    )

    validation = validate_mapped_dataframe(
        result.mapped_df,
        required_fields=PROFILE_OPTIONS["billigteknik_import_spec_v1"]["required_fields"],
        allowed_statuses=PROFILE_OPTIONS["billigteknik_import_spec_v1"]["allowed_statuses"],
        locked_defaults=PROFILE_OPTIONS["billigteknik_import_spec_v1"]["locked_defaults"],
        strict_blank_fields=PROFILE_OPTIONS["billigteknik_import_spec_v1"]["strict_blank_fields"],
    )

    assert validation.summary["rows_violating_strict_blank"] == 0


def test_duplicate_serials_are_flagged():
    df = pd.DataFrame([
        {
            "full_name": "Billigteknik - Test",
            "email": "lovgren.andre@gmail.com",
            "username": "andlov",
            "item_name": "Laptop A",
            "category": "Laptop",
            "model_name": "Latitude 5420",
            "manufacturer": "Dell",
            "model_number": "",
            "serial_number": "ABC",
            "asset_tag": "",
            "location": "",
            "notes": "",
            "purchase_date": "",
            "purchase_cost": "",
            "company": "Billigteknik Sweden AB",
            "status": "Pending Diagnostic",
            "warranty": "30 days",
            "supplier": "3Stepit Sweden",
        },
        {
            "full_name": "Billigteknik - Test",
            "email": "lovgren.andre@gmail.com",
            "username": "andlov",
            "item_name": "Laptop B",
            "category": "Laptop",
            "model_name": "Latitude 5420",
            "manufacturer": "Dell",
            "model_number": "",
            "serial_number": "ABC",
            "asset_tag": "",
            "location": "",
            "notes": "",
            "purchase_date": "",
            "purchase_cost": "",
            "company": "Billigteknik Sweden AB",
            "status": "Pending Diagnostic",
            "warranty": "30 days",
            "supplier": "3Stepit Sweden",
        },
    ])

    validation = validate_mapped_dataframe(
        df,
        required_fields=PROFILE_OPTIONS["billigteknik_import_spec_v1"]["required_fields"],
        allowed_statuses=PROFILE_OPTIONS["billigteknik_import_spec_v1"]["allowed_statuses"],
        locked_defaults=PROFILE_OPTIONS["billigteknik_import_spec_v1"]["locked_defaults"],
        strict_blank_fields=PROFILE_OPTIONS["billigteknik_import_spec_v1"]["strict_blank_fields"],
    )

    assert validation.summary["duplicate_serials"] == 2
    assert validation.summary["errors"] >= 2