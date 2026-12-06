Modify the `Command` and `Group` classes in `src/click/core.py` to support command aliasing with priority and fallback resolution as follows:

1. Add new optional parameters to the `Command.__init__` method:
   - `aliases: cabc.Sequence[str] | None = None` (default None)
   - `alias_priority: int | None = None` (default None)
   - `alias_fallback: bool = True` (default True)

2. Store these parameters as instance attributes:
   - `self.aliases` as a tuple of strings (empty tuple if None)
   - `self.alias_priority` as an int (default 0 if None)
   - `self.alias_fallback` as a bool

3. Override `Group.get_command(self, ctx: Context, cmd_name: str) -> Command | None` to:
   - First check if `cmd_name` matches any alias of commands in the group.
   - If multiple commands share the alias, select the one with the highest `alias_priority`.
   - If no alias matches and `alias_fallback` is True on the group, fallback to normal command name lookup.
   - Otherwise, return None.

4. Ensure that commands without aliases behave identically to Click 8.5.1.

5. Alias resolution affects only command name lookup, not help, usage, or other metadata.

6. Maintain full backward compatibility and do not change existing behavior except for alias support.

Apply these changes only in the specified methods and constructor in `src/click/core.py` as per the provided code slices.
