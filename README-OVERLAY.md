# WinDev Documentation PDF Website Integration Overlay

## Baseline

Prepared against the verified GitHub `main` HEAD:

`2301a6c63a58602cda911b819874327fa68721ea`

Repository: https://github.com/harshn05/WinDev-Builds

Verify locally before applying:

```cmd
git fetch origin
git rev-parse HEAD
git status --short
```

Expected HEAD:

```text
2301a6c63a58602cda911b819874327fa68721ea
```

The working tree must be clean. If `main` has advanced, do not apply this
overlay. Prepare a new cumulative overlay against the latest HEAD.

## Included repository-relative files

- `.github/workflows/docs.yml` (build and publish PDF with GitHub Pages)
- `mkdocs.yml` (Exporter plugin, disabled by default)
- `requirements-docs-pdf.txt` (PDF exporter dependency)
- `Build-PDF.cmd` (local PDF generation entry point)
- `tools/docs/README.md` (local and online PDF instructions)

## Apply

1. Confirm the exact baseline SHA.
2. Confirm the working tree is clean.
3. Extract this ZIP at the repository root, preserving paths and overwriting
   the listed files.
4. Review the complete diff.
5. Run the local tests below.
6. Commit and push only after the local checks pass.

## Local tests

From CMD at the repository root:

```cmd
Build-PDF.cmd
```

Confirm this output exists:

```text
site\pdf\WinDev-Documentation.pdf
```

Then verify the ordinary website build remains PDF-disabled:

```cmd
set MKDOCS_EXPORTER_PDF=
python tools/docs/build_docs.py
python -m mkdocs build --strict
```

The ordinary build should complete without PDF export.

## GitHub Actions behaviour

On every push to `main` and on manual workflow dispatch, GitHub Actions will:

1. Install MkDocs Material and the PDF exporter dependencies.
2. Install Playwright Chromium's headless shell and required Linux dependencies.
3. Stage repository Markdown.
4. Build the website with `MKDOCS_EXPORTER_PDF=true`.
5. Upload the complete `site/` directory, including the PDF, as the Pages artifact.
6. Deploy the website and PDF together.

Published PDF URL:

https://harshn05.github.io/WinDev-Builds/pdf/WinDev-Documentation.pdf

The PDF is generated during the workflow. It is not committed to Git and is
not uploaded as a separate binary release asset.

## Scope and safeguards

- Existing Pages deployment job and permissions are retained.
- No separate PDF deployment or release upload is introduced.
- Exporter remains disabled for ordinary local MkDocs builds unless explicitly
  enabled through `MKDOCS_EXPORTER_PDF`.
- `Build-PDF.cmd` provides the local opt-in path.
- Pip cache now tracks both documentation requirements files.
- Generated `docs/` and `site/` remain disposable build output.
- CMD entry point does not invoke PowerShell.
- The overlay itself has not been executed in the user's environment. Run
  the local checks and inspect the GitHub Actions result after pushing.
