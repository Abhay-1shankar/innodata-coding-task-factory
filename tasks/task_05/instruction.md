# ContextualTracebackException: Exception with Optional Traceback Display

Implement a new exception class `ContextualTracebackException` in `src/click/exceptions.py` as a subclass of `ClickException`. This exception allows optionally displaying a Python traceback in its output, controlled by a `show_traceback` attribute and an optional `exc_info` tuple.

## File: src/click/exceptions.py

- **Class:** `ContextualTracebackException(ClickException)`
- **Constructor:**
    - `def __init__(self, message: str, exc_info: tuple[type, BaseException, types.TracebackType] | None = None, show_traceback: bool = False) -> None`
        - `message`: The error message to display (required).
        - `exc_info`: Optional tuple as returned by `sys.exc_info()` (type, value, traceback). If not provided, no traceback is shown.
        - `show_traceback`: If True and `exc_info` is provided, the formatted traceback is shown after the message. Defaults to False.
- **Method:**
    - `def show(self, file: t.IO[t.Any] | None = None) -> None`
        - If `show_traceback` is True and `exc_info` is not None, prints the formatted traceback after the error message to the given file (or stderr if not provided).
        - Otherwise, behaves like `ClickException.show()` (shows only the message).
- The class must be catchable and usable like any other `ClickException`.
- If `exc_info` is None, only the message is shown, regardless of `show_traceback`.
- The implementation must not break any existing Click exception or error reporting behavior.

## Edge Cases
- If `show_traceback` is True but `exc_info` is None, only the message is shown (no traceback).
- If `show_traceback` is False, only the message is shown, regardless of `exc_info`.
- The traceback is formatted using the standard library (e.g., `traceback.print_exception`).

## Usage
- Raising `ContextualTracebackException` with `show_traceback=False` shows only the message.
- Raising with `show_traceback=True` and `exc_info` set shows the message and the formatted traceback.
- The exception can be caught and handled like any `ClickException`.
