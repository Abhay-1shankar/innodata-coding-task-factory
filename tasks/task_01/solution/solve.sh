#!/bin/bash
set -e

git apply -v << '__CLICK_FACTORY_PATCH_EOF__'
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..347c61b 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -67,6 +67,7 @@ from .types import STRING as STRING
 from .types import Tuple as Tuple
 from .types import UNPROCESSED as UNPROCESSED
 from .types import UUID as UUID
+from .types import RegexParamType as RegexParamType
 from .utils import echo as echo
 from .utils import format_filename as format_filename
 from .utils import get_app_dir as get_app_dir
diff --git a/src/click/types.py b/src/click/types.py
index b6e98a9..4b362ec 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -11,6 +11,7 @@ import uuid
 from datetime import datetime
 from gettext import gettext as _
 from gettext import ngettext
+import re
 
 from ._compat import _get_argv_encoding
 from ._compat import open_stream
@@ -1430,6 +1431,30 @@ BOOL: t.Final[BoolParamType] = BoolParamType()
 UUID: t.Final[UUIDParameterType] = UUIDParameterType()
 
 
+class RegexParamType(ParamType[str]):
+    """Parameter type that validates string values against a regex pattern."""
+    name = "regex"
+
+    def __init__(self, pattern: str, flags: int = 0, error_message: str | None = None) -> None:
+        try:
+            self._regex = re.compile(pattern, flags)
+        except re.error as e:
+            raise ValueError(f"Invalid regex pattern: {pattern!r}: {e}")
+        self.pattern = pattern
+        self.flags = flags
+        self.error_message = error_message
+
+    def convert(self, value: t.Any, param: Parameter | None, ctx: Context | None) -> str:
+        s = str(value)
+        if self._regex.fullmatch(s):
+            return s
+        msg = self.error_message or _(f"{s!r} does not match the required pattern: {self.pattern!r}.")
+        self.fail(msg, param, ctx)
+
+    def __repr__(self) -> str:
+        return f"RegexParamType(pattern={self.pattern!r}, flags={self.flags}, error_message={self.error_message!r})"
+
+
 class OptionHelpExtra(t.TypedDict, total=False):
     envvars: tuple[str, ...]
     default: str
__CLICK_FACTORY_PATCH_EOF__
