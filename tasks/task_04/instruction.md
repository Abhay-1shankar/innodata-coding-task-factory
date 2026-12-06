Add a new utility function `parse_key_value_pairs` to the file `src/click/utils.py`.

The function signature and behavior are as follows:

```python
def parse_key_value_pairs(
    pairs: str,
    separator: str = ',',
    key_value_delim: str = '=',
    *,
    allow_empty_values: bool = False
) -> dict[str, str]:
```

- Parses a string containing key=value pairs separated by the specified `separator` into a dictionary.
- Strips whitespace around keys and values.
- Raises `ValueError` if any pair does not contain the `key_value_delim`.
- Raises `ValueError` if duplicate keys are found.
- Raises `ValueError` if empty values are found and `allow_empty_values` is False.
- Supports custom separators and key-value delimiters.

Examples:
- `parse_key_value_pairs('a=1,b=2')` returns `{'a': '1', 'b': '2'}`
- `parse_key_value_pairs('  a = 1 , b= 2 ')` trims whitespace correctly
- `parse_key_value_pairs('a=1;b=2', separator=';')` returns `{'a': '1', 'b': '2'}`
- `parse_key_value_pairs('a=1,b=')` raises `ValueError` when `allow_empty_values=False`
- `parse_key_value_pairs('a=1,b=', allow_empty_values=True)` returns `{'a': '1', 'b': ''}`
- `parse_key_value_pairs('a=1,b')` raises `ValueError` due to missing `=` in pair
- `parse_key_value_pairs('a=1,a=2')` raises `ValueError` due to duplicate key 'a'

This function must be pure, synchronous, and not use generators or decorators.
