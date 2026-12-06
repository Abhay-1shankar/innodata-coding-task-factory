Feature: Add a write_table method to HelpFormatter for rendering tabular data in help output.

Subsystem: Help text / formatting
Primary File: src/click/formatting.py

Specification:
- Add a new method to the HelpFormatter class:

    def write_table(self, headers: list[str], rows: list[list[str]], align: list[str] | None = None, col_spacing: int = 2) -> None

  - headers: List of column header strings. Must not be empty.
  - rows: List of rows, each a list of strings. Each row must have the same number of columns as headers.
  - align: Optional list of alignment specifiers per column. Each value must be one of 'left', 'right', or 'center'. If None, all columns are left-aligned.
  - col_spacing: Number of spaces between columns (default 2).

- The method writes a formatted table to the help output buffer, with headers and rows aligned per the align spec.
- Column widths are automatically calculated to fit the widest cell in each column (considering both headers and all rows).
- If rows is empty, only the header row is printed.
- The table is rendered with the current indentation (self.current_indent).
- The output is visible in getvalue().
- The method must not break any existing HelpFormatter behavior or API.
- Edge cases:
    - If align is shorter than headers, missing values default to 'left'.
    - If align contains invalid values, raise ValueError.
    - If any row has a different number of columns than headers, raise ValueError.
    - If headers is empty, raise ValueError.

Type annotations and docstring must be provided. Follow Click's coding style and conventions.
