"""Write the OpenAPI spec to a file: python -m clinicflow_api.export_openapi <path>.

The web app's TypeScript types (packages/api-types) are generated from this file.
"""

import json
import sys
from pathlib import Path

from clinicflow_api.main import create_app


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python -m clinicflow_api.export_openapi <output.json>")
    spec = create_app().openapi()
    # Always LF so the CI drift check gives the same bytes on Windows and Linux.
    Path(sys.argv[1]).write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
