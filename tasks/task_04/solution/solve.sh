#!/bin/bash
set -e

git apply -v << '__CLICK_FACTORY_PATCH_EOF__'
diff --git a/src/click/utils.py b/src/click/utils.py
index 617ff5e..b0b2e94 100644
--- a/src/click/utils.py
+++ b/src/click/utils.py
@@ -654,6 +654,71 @@ def _expand_args(
     return out
 
 
+def parse_key_value_pairs(
+    pairs: str,
+    separator: str = ',',
+    key_value_delim: str = '=',
+    *,
+    allow_empty_values: bool = False
+) -> dict[str, str]:
+    """
+    Parse a string containing key=value pairs separated by a separator into a dictionary.
+
+    Parameters:
+        pairs (str): The input string containing key=value pairs.
+        separator (str): The delimiter separating pairs in the string. Defaults to ','.
+        key_value_delim (str): The delimiter between key and value in each pair. Defaults to '='.
+        allow_empty_values (bool): If False (default), empty values are disallowed and raise ValueError.
+                                   If True, keys with empty values are accepted as empty strings.
+
+    Returns:
+        dict[str, str]: Dictionary mapping keys to values parsed from the input string.
+
+    Raises:
+        ValueError: If any pair does not contain the key_value_delim, if keys are duplicated,
+                    or if empty values are found when allow_empty_values is False.
+
+    Behavior:
+        - Strips whitespace around keys and values.
+        - Raises ValueError on malformed pairs (missing key_value_delim).
+        - Raises ValueError on duplicate keys.
+        - Supports custom separators and key-value delimiters.
+
+    Example:
+        parse_key_value_pairs('a=1, b=2') == {'a': '1', 'b': '2'}
+        parse_key_value_pairs('a=1;b=2', separator=';') == {'a': '1', 'b': '2'}
+    """
+    result = {}
+    if not pairs:
+        return result
+
+    # Split the string by the separator
+    raw_pairs = pairs.split(separator)
+
+    for pair in raw_pairs:
+        pair = pair.strip()
+        if not pair:
+            continue  # skip empty pairs
+        if key_value_delim not in pair:
+            raise ValueError(f"Malformed pair '{pair}': missing '{key_value_delim}' delimiter")
+        key, value = pair.split(key_value_delim, 1)
+        key = key.strip()
+        value = value.strip()
+
+        if not key:
+            raise ValueError(f"Empty key in pair '{pair}'")
+
+        if not allow_empty_values and value == "":
+            raise ValueError(f"Empty value for key '{key}' is not allowed")
+
+        if key in result:
+            raise ValueError(f"Duplicate key '{key}' found")
+
+        result[key] = value
+
+    return result
+
+
 def __getattr__(name: str) -> object:
     import warnings
 
__CLICK_FACTORY_PATCH_EOF__
