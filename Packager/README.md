- To Package into .iso and iso.zst. Only iso.zst are provided to release section.
- This directory should have all built modules WinDev-{Base,MSYS2,Python,ToolChains,DotNet} before building.. 

- oscdimg.exe and zstd.exe are provided for that purpose
- mkisozst-oscdimg.cmd wraps mkisozst-oscdimg.PS1 for the packaging.
- checkgen.cmd is provided for checksum of generated iso and iso.zst

How To Run?
- WinDev.exe (kept in WinDevLauncherBuilder folder of the repo root) should be kept just next to these modules folders or isos to run.
- WinDev-Base is the entry point so it (folder or iso) should exist for the WInDev.exe to run.  

