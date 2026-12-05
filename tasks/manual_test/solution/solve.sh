#!/bin/bash
set -e

python3 - << 'EOF'
with open("src/click/utils.py", "a", encoding="utf-8") as f:
    f.write("\n\ndef echo_upper(message: str) -> None:\n    from .termui import echo\n    echo(str(message).upper())\n")

with open("src/click/__init__.py", "r", encoding="utf-8") as f:
    content = f.read()

content = content.replace(
    "from .utils import echo as echo",
    "from .utils import echo as echo\nfrom .utils import echo_upper as echo_upper"
)

with open("src/click/__init__.py", "w", encoding="utf-8") as f:
    f.write(content)
EOF
