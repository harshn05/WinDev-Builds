# Oh My Posh

This directory contains the Oh My Posh executable and its supporting fonts and themes used by the WinDev environment.

## Contents

| Directory / File | Description |
|---|---|
| `oh-my-posh.exe` | Oh My Posh executable |
| `_fonts/` | Selected Meslo Nerd Font files |
| `_themes/` | WinDev Oh My Posh theme configurations |

## Maintenance

The **WinDev-Base Builder** manages the Oh My Posh executable and selected Meslo Nerd Fonts.

- Oh My Posh is downloaded from the official [GitHub releases](https://github.com/JanDeDobbeleer/oh-my-posh/releases).
- The builder selects the Windows AMD64 executable and installs it as `oh-my-posh.exe`.
- Selected Meslo Nerd Font files are downloaded from [Nerd Fonts releases](https://github.com/ryanoasis/nerd-fonts/releases) and installed into `_fonts/`.
- Existing theme configurations under `_themes/` are preserved as part of the staged module.

See [WinDev-Base Builder](../../Builders/WinDev-Base/Build/README.md) for the automated maintenance process.

## Themes

- `peru.omp.json`: Modified for the WinDev-MSYS2 environment.
- `windev.omp.json`: Custom theme for other WinDev environments.

Theme configurations can be maintained independently of the downloaded executable and fonts.
