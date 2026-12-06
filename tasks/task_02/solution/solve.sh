#!/bin/bash
set -e

git apply -v << '__CLICK_FACTORY_PATCH_EOF__'
diff --git a/src/click/formatting.py b/src/click/formatting.py
index c4aa2de..cb58210 100644
--- a/src/click/formatting.py
+++ b/src/click/formatting.py
@@ -124,6 +124,69 @@ class HelpFormatter:
     current_indent: int
     buffer: list[str]
 
+    def write_table(
+        self,
+        headers: list[str],
+        rows: list[list[str]],
+        align: list[str] | None = None,
+        col_spacing: int = 2,
+    ) -> None:
+        """
+        Writes a formatted table with headers and rows into the buffer.
+
+        :param headers: List of column header strings. Must not be empty.
+        :param rows: List of rows, each a list of strings. Each row must have the same number of columns as headers.
+        :param align: Optional list of alignment specifiers ('left', 'right', 'center') per column. If None, all columns are left-aligned.
+        :param col_spacing: Number of spaces between columns (default 2).
+        :raises ValueError: If headers is empty, if any row has a different number of columns than headers, or if align contains invalid values.
+        """
+        if not headers:
+            raise ValueError("headers must not be empty")
+        ncols = len(headers)
+        for i, row in enumerate(rows):
+            if len(row) != ncols:
+                raise ValueError(f"Row {i} does not match header column count")
+        if align is None:
+            align = ["left"] * ncols
+        else:
+            align = list(align) + ["left"] * (ncols - len(align))
+        for i, a in enumerate(align):
+            if a not in ("left", "right", "center"):
+                raise ValueError(f"Invalid alignment '{a}' for column {i}")
+        # Compute column widths
+        columns = [list() for _ in range(ncols)]
+        for i, h in enumerate(headers):
+            columns[i].append(h)
+        for row in rows:
+            for i, cell in enumerate(row):
+                columns[i].append(cell)
+        col_widths = [max(term_len(cell) for cell in col) for col in columns]
+        indent = " " * self.current_indent
+        # Helper for alignment
+        def format_cell(text: str, width: int, align: str) -> str:
+            tlen = term_len(text)
+            if align == "left":
+                return text + " " * (width - tlen)
+            elif align == "right":
+                return " " * (width - tlen) + text
+            elif align == "center":
+                pad = width - tlen
+                left = pad // 2
+                right = pad - left
+                return " " * left + text + " " * right
+            else:
+                return text  # Should not happen
+        # Write header
+        header_cells = [format_cell(headers[i], col_widths[i], align[i]) for i in range(ncols)]
+        self.write(indent + (" " * col_spacing).join(header_cells) + "\n")
+        # Write separator line
+        sep_cells = ["-" * col_widths[i] for i in range(ncols)]
+        self.write(indent + (" " * col_spacing).join(sep_cells) + "\n")
+        # Write rows
+        for row in rows:
+            row_cells = [format_cell(row[i], col_widths[i], align[i]) for i in range(ncols)]
+            self.write(indent + (" " * col_spacing).join(row_cells) + "\n")
+
     def __init__(
         self,
         indent_increment: int = 2,
__CLICK_FACTORY_PATCH_EOF__
