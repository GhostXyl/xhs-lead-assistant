import re
import sys
from pathlib import Path


text = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
text = re.sub(r"\x1b\[[0-9;]*m", "", text)[-12000:]
escaped = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
print(f"::error title=Backend pytest diagnostics::{escaped}")
