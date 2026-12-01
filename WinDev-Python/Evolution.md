# The Evolution of WinDev-Python

WinDev-Python emerged from the Python side of my research and development workflow. During my PhD work on computational materials science and EvoSim, Python was an important companion to C++: it supported scripting, data handling, visualisation, experimentation, and documentation.

## Why a separate Python environment

The goal was to have a portable Python installation that could travel with the WinDev environment and provide a useful collection of scientific and development packages.

WinPython Slim became the foundation. It offered a Windows-oriented portable distribution and included useful launchers and tools such as IDLE, JupyterLab, Jupyter Notebook, Spyder, and WinPython command prompts. This made it a practical starting point for both interactive work and scripting.

A separate Python module also kept the language environment independent from MSYS2. WinDev uses MSYS2 for its GNU development stack, but its Python packages are managed through WinPython rather than by mixing the two Python installations.

## Building the package collection

The package collection grew around the work I actually needed to do. It included scientific visualisation and application packages such as Mayavi, PyVista, and PySide6, along with tools for packaging, documentation, and general Python development.

The manually maintained installation included:

- `mayavi`
- `pyvista`
- `pyside6`
- `pyinstaller`
- `mkdocs-material`
- `art`
- `pytz`

The environment was kept intentionally focused rather than treated as a replacement for every possible Python setup. Projects with their own special dependencies can still use their own virtual environments where appropriate.

## Integration with WinDev-Base

WinDev-Base provides the environment-loading scripts that make the Python installation available from the common WinDev terminals. The loader configures the relevant Python paths and development variables so that Python can be used alongside the other WinDev tools.

The separation from MSYS2 is intentional. It avoids accidental mixing of package managers, interpreters, and binary dependencies between the two environments.

## From manual setup to a Builder

The original workflow involved downloading a suitable WinPython Slim archive, extracting it, upgrading pip, and installing the required packages. The WinDev-Python Builder now automates that process.

The Builder follows the Python 3.14 compatibility line, discovers a stable standard x64 Slim release from the official WinPython releases, and verifies the download against the corresponding official SHA-256 information. It then builds the environment in a timestamped staging directory and installs the required package set.

This moves the environment from a sequence of personal setup steps to a repeatable module build, while retaining WinPython as the underlying distribution.

## What WinDev-Python provides today

WinDev-Python is the dedicated portable Python environment in WinDev. It supports interactive scientific work, scripting, visualisation, GUI development, packaging, and documentation, while remaining independently maintainable from the MSYS2 runtime.

Its purpose has not changed: provide a ready-to-use Python environment that fits naturally into the broader WinDev development workflow.
