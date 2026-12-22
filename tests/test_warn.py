# <wtl> project: watchthelight-labs.github.io | file: tests/test_warn.py | author: watchthelight </wtl>
import contextlib
import io
import unittest

from sitegen.warn import WARNINGS, warn


class Warn(unittest.TestCase):
    def test_a_warning_is_one_command_for_the_runner(self):
        """the text can hold a file name from a repo; a line break in it would start a second workflow command"""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            warn("a.md\r\n::error::b 100%")
        self.assertEqual(out.getvalue(), "::warning::a.md%0D%0A::error::b 100%25\n")
        self.assertEqual(WARNINGS.pop(), "a.md\r\n::error::b 100%")


if __name__ == "__main__":
    unittest.main()
