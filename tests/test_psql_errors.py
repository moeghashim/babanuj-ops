"""psql exits 0 after an SQL error unless ON_ERROR_STOP is set."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Its loop runs several small statements; it needs its own review before it can stop early.
EXCEPTIONS = {"apply-settings-worker.sh"}


class PsqlErrorTests(unittest.TestCase):
    def test_every_write_stops_on_sql_error(self):
        checked = 0
        for path in [*ROOT.glob("*.py"), *ROOT.glob("*.sh"), *ROOT.glob("lib/*.py")]:
            if path.name in EXCEPTIONS:
                continue
            for line in path.read_text().splitlines():
                # -i means SQL arrives on stdin; a single -c command already reports errors
                if re.search(r"docker exec -i \S+ psql", line):
                    checked += 1
                    with self.subTest(file=path.name):
                        self.assertIn("ON_ERROR_STOP=1", line)
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
