# Feature: RegexParamType for Regex-Validated Strings in Click

## Overview
Implement a new parameter type `RegexParamType` in `src/click/types.py` that allows Click options and arguments to validate string values against a user-supplied regular expression pattern. This enables direct enforcement of input formats (such as emails, phone numbers, or custom patterns) in Click commands.

## Implementation Details
- **File:** `src/click/types.py`
- **Class:** `RegexParamType(ParamType[str])`
- **Constructor:**
  - `def __init__(self, pattern: str, flags: int = 0, error_message: str | None = None) -> None`
    - `pattern`: Required regex pattern string (Python regex syntax).
    - `flags`: Optional regex flags (default 0, e.g., `re.IGNORECASE`).
    - `error_message`: Optional custom error message for mismatches. If not provided, a default message is used.
- **Method:**
  - `def convert(self, value: t.Any, param: Parameter | None, ctx: Context | None) -> str`
    - Converts the input to a string and validates it against the compiled regex pattern (using `fullmatch`).
    - If the value matches, returns the string.
    - If not, raises `BadParameter` with the custom or default error message.
- **Behavior:**
  - Accepts any value that matches the regex pattern.
  - Raises `BadParameter` if the value does not match.
  - Honors regex flags.
  - Can be used as `type=` in Click `Option` and `Argument`.
- **Export:**
  - Export `RegexParamType` in `click.__init__.py` for public API.

## Edge Cases
- If `pattern` is invalid, raise an appropriate error at construction.
- If `error_message` is provided, use it in the exception; otherwise, use a default message indicating the expected pattern.
- Always convert the value to string before matching.

## Example Usage
```python
@click.option('--email', type=RegexParamType(r'^\S+@\S+\.\S+$'))
def cli(email):
    ...
```

## Acceptance Criteria
- Values matching the regex are accepted and returned as strings.
- Values not matching raise `BadParameter` with the correct message.
- Regex flags are honored.
- Usable as `type=` in Click options/arguments.
- Exported in `click.__init__.py`.
