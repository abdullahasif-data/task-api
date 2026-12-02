import os
import tempfile

# main.py creates its database on import, so point it at a throwaway file before anything imports it.
os.environ.setdefault("TASKS_DB", os.path.join(tempfile.mkdtemp(), "import.db"))
