The old Cloudflare Worker's server code (JavaScript), unchanged.

The tests in `test_compare_*.py` run it through Node on the same made-up data as the new Python code
and check that both give identical answers. It is never run by the app itself.
