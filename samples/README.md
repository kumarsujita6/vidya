# Sample
The single canonical [mixtures asset](../app/src/main/assets/mixtures.json) is shared by the reader, quiz and JVM tests. Run `python tools/validate.py` from the root. The script also accepts a chapter path. The demo gate requires both languages. The reader additionally handles a missing block translation.

Order starts at 1. Each question has a zero-based correct index and is immediately followed by its answer. Reserve resume for navigation. Shared expressions use plain Unicode in shared. Table rows contain strings with the first row as column labels.
