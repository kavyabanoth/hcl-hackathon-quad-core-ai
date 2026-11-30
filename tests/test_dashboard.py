import pytest

from frontend.charts import build_figure
from frontend.common import ContractError
from frontend.comparison import table_rows, validate_comparison
from sample_data.mock_backends import DemoBackends, demo_workspace


@pytest.fixture(scope="module")
def catalog():
    return demo_workspace().catalog()


def raw(scenario="complete", metric="revenue"):
    return DemoBackends().compare(metric, [], scenario).data


def check(catalog, scenario="complete", metric="revenue"):
    return validate_comparison(raw(scenario, metric), metric, catalog)


def bars(figure):
    return [p for axis in figure.axes for p in axis.patches]


def test_D01_all_revenue_values_render_three_bars(catalog):
    result = check(catalog)
    assert result.r1_gaps() == [] and len(bars(build_figure(result))) == 3


def test_D02_missing_value_is_unavailable_not_zero(catalog):
    result = check(catalog, "missing_value")
    assert table_rows(result)[1]["Value"] == "Unavailable"
    assert len(bars(build_figure(result))) == 2
    assert result.r1_gaps()


def test_D02_company_omitted_by_backend_is_shown_as_unavailable(catalog):
    payload = raw()
    del payload["data"][2]
    result = validate_comparison(payload, "revenue", catalog)
    assert [p.status for p in result.points] == ["Available", "Available", "Unavailable"]


def test_D03_different_units_warn_and_use_separate_axes(catalog):
    result = check(catalog, "unit_mismatch")
    figure = build_figure(result)
    assert any("Units differ" in w for w in result.warnings)
    assert len(figure.axes) == 2 and "UNITS DIFFER" in figure.get_suptitle()


def test_D03_missing_company_is_named_on_a_split_chart(catalog):
    payload = raw("unit_mismatch")
    payload["data"][2]["value"] = None
    figure = build_figure(validate_comparison(payload, "revenue", catalog))
    assert "Sample Company C" in figure.get_supxlabel()


def test_D04_different_years_are_displayed(catalog):
    result = check(catalog, "year_mismatch")
    assert any("Financial years differ" in w for w in result.warnings)
    assert "FINANCIAL YEARS DIFFER" in build_figure(result).get_suptitle()


def test_year_formats_that_mean_the_same_do_not_warn(catalog):
    payload = raw()
    payload["data"][0]["financial_year"] = "FY2024-2025"
    payload["data"][1]["financial_year"] = "FY25"
    result = validate_comparison(payload, "revenue", catalog)
    assert not any("differ" in w for w in result.warnings)


def test_D05_missing_citation_is_flagged_and_hatched(catalog):
    result = check(catalog, "missing_citation")
    assert any("traceability" in w for w in result.warnings) and result.r1_gaps()
    assert bars(build_figure(result))[0].get_hatch() == "///"
    assert table_rows(result)[0]["Page"] == "Missing"


@pytest.mark.parametrize("page", [0, -4, 101, "abc", 2.5, True])
def test_D05_invalid_page_is_not_accepted(catalog, page):
    payload = raw()
    payload["data"][0]["page"] = page
    assert validate_comparison(payload, "revenue", catalog).points[0].page is None


def test_D05_report_of_another_company_is_rejected(catalog):
    payload = raw()
    payload["data"][0]["report"] = "SAMPLE_Report_B.pdf"
    point = validate_comparison(payload, "revenue", catalog).points[0]
    assert not point.cited and any("does not belong" in n for n in point.notes)


def test_D06_empty_data(catalog):
    result = check(catalog, "empty")
    assert result.points == [] and build_figure(result) is None
    assert any("no data" in w for w in result.warnings)


def test_D06_all_values_missing(catalog):
    payload = raw()
    for item in payload["data"]:
        item["value"] = None
    assert build_figure(validate_comparison(payload, "revenue", catalog)) is None


@pytest.mark.parametrize("value", ["1000", "N/A", True, float("nan"), float("inf"), [1], -5])
def test_D07_invalid_values_do_not_crash_or_plot(catalog, value):
    payload = raw()
    payload["data"][0]["value"] = value
    result = validate_comparison(payload, "revenue", catalog)
    assert result.points[0].status == "Invalid value" and result.points[0].value is None
    assert len(bars(build_figure(result))) == 2


def test_zero_is_a_real_value_and_negative_margin_is_valid(catalog):
    payload = raw(metric="operating_margin")
    payload["data"][0]["value"] = 0
    payload["data"][1]["value"] = -3.5
    result = validate_comparison(payload, "operating_margin", catalog)
    assert [row["Value"] for row in table_rows(result)] == ["0", "-3.5", "10"]
    assert len(bars(build_figure(result))) == 3


def test_D08_all_values_have_chart_and_source_table(catalog):
    rows = table_rows(check(catalog))
    assert [r["Page"] for r in rows] == ["11", "13", "15"]
    assert all(r["Report"].startswith("SAMPLE_Report_") for r in rows)


def test_conflicting_duplicates_are_not_shown(catalog):
    payload = raw()
    payload["data"].append(dict(payload["data"][0], value=999))
    result = validate_comparison(payload, "revenue", catalog)
    assert result.points[0].status == "Conflicting values" and len(result.points) == 3


def test_identical_duplicates_are_merged(catalog):
    payload = raw()
    payload["data"].append(dict(payload["data"][0]))
    result = validate_comparison(payload, "revenue", catalog)
    assert len(result.points) == 3 and result.points[0].value == 1000


def test_unknown_company_value_is_withheld(catalog):
    payload = raw()
    payload["data"][0]["company"] = "Unuploaded Corp"
    result = validate_comparison(payload, "revenue", catalog)
    assert result.points[0].status == "Unknown company" and result.points[0].value is None


def test_basis_and_definition_mismatch_warn(catalog):
    payload = raw()
    payload["data"][0].update(basis="Consolidated", definition="Total income")
    payload["data"][1].update(basis="Standalone", definition="Revenue from operations")
    text = " ".join(validate_comparison(payload, "revenue", catalog).warnings)
    assert "consolidated/standalone" in text and "Metric definitions differ" in text


def test_missing_unit_is_not_charted(catalog):
    payload = raw()
    del payload["unit"]
    result = validate_comparison(payload, "revenue", catalog)
    assert build_figure(result) is None and any("No unit" in w for w in result.warnings)


@pytest.mark.parametrize("payload", [None, [], {"metric": "Revenue"},
                                     {"metric": "Headcount", "data": []}, {"data": []}])
def test_malformed_comparison_is_a_contract_error(catalog, payload):
    with pytest.raises(ContractError):
        validate_comparison(payload, "revenue", catalog)


@pytest.mark.parametrize("metric, name", [
    ("headcount", "Employee attrition"), ("revenue", "Revenue growth"),
    ("revenue", "Revenue per employee"), ("operating_margin", "Net profit margin"),
])
def test_similar_but_different_metric_is_rejected(catalog, metric, name):
    with pytest.raises(ContractError):
        validate_comparison(dict(raw(metric=metric), metric=name), metric, catalog)


def test_metric_name_with_unit_suffix_is_accepted(catalog):
    payload = dict(raw(metric="operating_margin"), metric="Operating Margin (%)")
    assert validate_comparison(payload, "operating_margin", catalog).points


def test_invalid_item_unit_is_not_replaced_by_response_unit(catalog):
    payload = raw()
    payload["data"][0]["unit"] = {"x": "million"}
    assert validate_comparison(payload, "revenue", catalog).points[0].unit is None


def test_unidentified_company_values_are_withheld(catalog):
    import copy
    partial = copy.deepcopy(catalog)
    partial[2].company = None
    result = validate_comparison(raw(), "revenue", partial)
    assert result.points[2].value is None and result.r1_gaps()


def test_numpy_and_huge_values(catalog):
    import numpy as np
    payload = raw()
    payload["data"][0].update(value=np.int64(5), page=np.int64(11))
    payload["data"][1]["value"] = 10**5000
    result = validate_comparison(payload, "revenue", catalog)
    assert (result.points[0].value, result.points[0].page) == (5, 11)
    assert result.points[1].status == "Invalid value"


def test_small_values_do_not_display_as_zero():
    from frontend.comparison import format_value
    assert [format_value(v) for v in (0.004, -0.004, -0.0)] == ["0.004", "-0.004", "0"]
