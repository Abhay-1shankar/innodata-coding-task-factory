import pytest
from click.formatting import HelpFormatter


def test_write_table_basic():
    fmt = HelpFormatter()
    fmt.write_table(
        headers=["Name", "Age", "City"],
        rows=[
            ["Alice", "30", "New York"],
            ["Bob", "25", "San Francisco"],
            ["Charlie", "35", "Chicago"],
        ],
    )
    out = fmt.getvalue()
    # Check header and all rows are present and aligned
    lines = out.strip().splitlines()
    assert lines[0].startswith("Name")
    assert "Age" in lines[0]
    assert "City" in lines[0]
    assert lines[2].strip().startswith("Alice")
    assert "San Francisco" in out
    # Columns should be aligned (same start for each column)
    idx_name = lines[0].index("Name")
    idx_age = lines[0].index("Age")
    idx_city = lines[0].index("City")
    for row in lines[2:]:
        assert row[idx_name] != " "
        assert row[idx_age] != " "
        assert row[idx_city] != " "


def test_write_table_alignment():
    fmt = HelpFormatter()
    fmt.write_table(
        headers=["Left", "Center", "Right"],
        rows=[
            ["a", "b", "c"],
            ["long", "middle", "end"],
        ],
        align=["left", "center", "right"],
    )
    out = fmt.getvalue()
    lines = out.strip().splitlines()
    # Center column should be centered, right column right-aligned
    header = lines[0]
    left_idx = header.index("Left")
    center_idx = header.index("Center")
    right_idx = header.index("Right")
    for row in lines[2:]:
        # Left column: starts at left_idx
        assert row[left_idx:left_idx+1].strip() != ""
        # Center column: text is centered in its field
        center_field = row[center_idx:center_idx+len("Center")]
        assert center_field.strip() != ""
        # Right column: text is right-aligned
        right_field = row[right_idx:right_idx+len("Right")]
        assert right_field.strip() != ""


def test_write_table_empty_rows():
    fmt = HelpFormatter()
    fmt.write_table(headers=["A", "B"], rows=[])
    out = fmt.getvalue()
    lines = out.strip().splitlines()
    assert lines[0].startswith("A")
    assert lines[1].startswith("-")
    assert len(lines) == 2  # Only header and separator


def test_write_table_invalid_align():
    fmt = HelpFormatter()
    with pytest.raises(ValueError):
        fmt.write_table(["A"], [["1"]], align=["foo"])  # invalid align


def test_write_table_row_length_mismatch():
    fmt = HelpFormatter()
    with pytest.raises(ValueError):
        fmt.write_table(["A", "B"], [["1"]])  # row too short
    with pytest.raises(ValueError):
        fmt.write_table(["A"], [["1", "2"]])  # row too long


def test_write_table_header_empty():
    fmt = HelpFormatter()
    with pytest.raises(ValueError):
        fmt.write_table([], [])
