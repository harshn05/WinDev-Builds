Run the focused lifecycle tests from the Build directory with:

    python -m unittest discover -s tests -p "test_build_lifecycle.py" -v

These tests use temporary directories and mocked package operations. They do not
perform network downloads or modify the real WinDev-Base source tree.
