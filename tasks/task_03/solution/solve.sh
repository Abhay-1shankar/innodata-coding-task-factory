#!/bin/bash
set -e

git apply -v << '__CLICK_FACTORY_PATCH_EOF__'
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..b7eef11 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1047,6 +1047,10 @@ class Command:
         no_args_is_help: bool = False,
         hidden: bool = False,
         deprecated: bool | str = False,
+        *,
+        aliases: cabc.Sequence[str] | None = None,
+        alias_priority: int | None = None,
+        alias_fallback: bool = True,
     ) -> None:
         #: the name the command thinks it has.  Upon registering a command
         #: on a :class:`Group` the group will default the command name
@@ -1077,6 +1081,14 @@ class Command:
         self.hidden = hidden
         self.deprecated = deprecated
 
+        #: tuple of alias strings
+        self.aliases = tuple(aliases) if aliases else ()
+        #: integer priority for alias resolution
+        self.alias_priority = alias_priority if alias_priority is not None else 0
+        #: whether to fallback to primary command name if alias not found
+        self.alias_fallback = alias_fallback
+
+
     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
         return {
             "name": self.name,
@@ -1960,7 +1972,21 @@ class Group(Command):
         """Given a context and a command name, this returns a :class:`Command`
         object if it exists or returns ``None``.
         """
-        return self.commands.get(cmd_name)
+        # Check aliases first by priority
+        candidates = [
+            (cmd.alias_priority, cmd)
+            for cmd in self.commands.values()
+            if cmd_name in cmd.aliases
+        ]
+        if candidates:
+            candidates.sort(reverse=True)  # highest priority first
+            return candidates[0][1]
+
+        # Fallback to normal command name lookup if alias_fallback is True
+        if getattr(self, "alias_fallback", True):
+            return self.commands.get(cmd_name)
+
+        return None
 
     def list_commands(self, ctx: Context) -> list[str]:
         """Returns a list of subcommand names in the order they should appear."""
__CLICK_FACTORY_PATCH_EOF__
