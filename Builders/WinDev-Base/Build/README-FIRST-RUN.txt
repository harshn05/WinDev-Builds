IMPORTANT: COMPLETE PYTHON BUILDER PACKAGE

This archive contains the complete Python builder, not only the bootstrap fix.

Extract the contents of this archive directly into:
  C:\Users\<you>\Downloads\Build\

The resulting layout must include:
  Build.cmd
  bootstrap.cmd
  build.py
  config\packages.toml
  windev_build\cli.py
  windev_build\installer.py
  windev_build\validator.py
  windev_build\archive.py

Then run:
  Build.cmd plan
  Build.cmd validate
  Build.cmd build

The first run downloads CPython 3.14.9 embeddable runtime using curl.exe and
extracts it using tar.exe. No system Python or PowerShell is needed.

The builder creates Build-Output next to the Build folder and copies the
existing WinDev-Base directory into a fresh staging directory. It does not
modify the original WinDev-Base.
