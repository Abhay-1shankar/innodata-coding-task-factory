#!/bin/bash
set -e

git apply -v << '__CLICK_FACTORY_PATCH_EOF__'
diff --git a/src/click/exceptions.py b/src/click/exceptions.py
index 6272c38..e5946d6 100644
--- a/src/click/exceptions.py
+++ b/src/click/exceptions.py
@@ -10,6 +10,10 @@ from .globals import resolve_color_default
 from .utils import echo
 from .utils import format_filename
 
+import sys
+import types
+import traceback
+
 if t.TYPE_CHECKING:
     from .core import Command
     from .core import Context
@@ -65,6 +69,38 @@ class ClickException(Exception):
         )
 
 
+class ContextualTracebackException(ClickException):
+    """
+    An exception that can optionally display a Python traceback in addition to the error message.
+
+    :param message: The error message to display.
+    :param exc_info: Optional sys.exc_info() tuple (type, value, traceback) to display.
+    :param show_traceback: If True, show the traceback after the message if exc_info is provided.
+    """
+    def __init__(
+        self,
+        message: str,
+        exc_info: tuple[type, BaseException, types.TracebackType] | None = None,
+        show_traceback: bool = False,
+    ) -> None:
+        super().__init__(message)
+        self.exc_info = exc_info
+        self.show_traceback = show_traceback
+
+    def show(self, file: t.IO[t.Any] | None = None) -> None:
+        if file is None:
+            file = get_text_stderr()
+        echo(
+            _("Error: {message}").format(message=self.format_message()),
+            file=file,
+            color=self.show_color,
+        )
+        if self.show_traceback and self.exc_info is not None:
+            # Print a blank line before the traceback for clarity
+            print(file=file)
+            traceback.print_exception(*self.exc_info, file=file)
+
+
 class UsageError(ClickException):
     """An internal exception that signals a usage error.  This typically
     aborts any further handling.
__CLICK_FACTORY_PATCH_EOF__
