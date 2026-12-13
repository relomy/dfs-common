from dfs_common.sheets import normalize_range


def test_normalize_range_prefixes_sheet_name():
    assert normalize_range("A1:B2", "Sheet1") == "Sheet1!A1:B2"
    assert normalize_range("Sheet1!A1:B2", "Sheet1") == "Sheet1!A1:B2"
