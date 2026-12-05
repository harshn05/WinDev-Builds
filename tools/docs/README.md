# Documentation Website

The repository is the source of truth. `tools/docs/build_docs.py` recursively
discovers `.md` files anywhere in the repository, preserving their relative
folder structure. The root `README.md` becomes the website home page. Nested
`README.md` files become section index pages.

The generated `docs/` directory is disposable build output. Never edit it
manually. Every build deletes and recreates it, so removed or renamed Markdown
files disappear from the next website build.

Locally referenced images and other assets are copied when their paths resolve
inside the repository. Remote URLs are left unchanged.

Generated directories and caches are excluded, including `.git`, `Build-Output`,
`site`, virtual environments and `node_modules`. Nested directories named `docs`
are still included.

## Local preview

```cmd
python -m pip install -r requirements-docs.txt
python tools/docs/build_docs.py
python -m mkdocs serve
```

## Generate a consolidated PDF locally

The PDF export uses `mkdocs-exporter` and Playwright Chromium. It is disabled
during ordinary MkDocs builds unless `MKDOCS_EXPORTER_PDF` is explicitly enabled.

Run this from CMD at the repository root:

```cmd
Build-PDF.cmd
```

The command installs the documentation and PDF Python requirements, ensures
Playwright Chromium is installed, stages the repository Markdown, and builds
the consolidated PDF.

Local output:

```text
site\pdf\WinDev-Documentation.pdf
```

## Online reference manual

The GitHub Actions documentation workflow also generates the consolidated PDF
during every successful documentation build and publishes it with the website.

Stable download URL:

https://harshn05.github.io/WinDev-Builds/pdf/WinDev-Documentation.pdf

The PDF is generated as part of the site build. It is not committed to the
repository and does not need to be uploaded separately.

## Tests

Run `Tests\Documentation\Run-Tests.cmd` from the repository root.

## Deployment

Every push to `main` triggers `.github/workflows/docs.yml`. The workflow stages
Markdown, builds the MkDocs Material site and reference PDF, and deploys both
to GitHub Pages.

Set repository Settings → Pages → Build and deployment → Source to **GitHub Actions**.
