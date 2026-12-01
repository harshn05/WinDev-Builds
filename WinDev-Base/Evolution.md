# The Evolution of WinDev-Base

WinDev-Base is the oldest part of the WinDev environment. It did not begin as a formally designed product or as a carefully planned directory structure. It grew organically over more than a decade, through repeated use, experimentation, and the gradual accumulation of tools and configuration.

## From a Linux workflow to a Windows environment

I have long preferred the Linux way of working, especially its terminal-centred development workflow. At the same time, Windows offered conveniences and software that were useful for my work. WinDev began as a way to bring the parts of the Linux development experience that I valued into Windows, without giving up the Windows environment itself.

The initial setup was small. Over time, I kept adding terminals, command-line utilities, editors, development tools, fonts, themes, shell customisations, and helper scripts. The directory layout was very different in the beginning. It changed as the collection grew and as I learned better ways to organise and launch the tools.

Much of the early configuration was manual. Paths were adjusted, environment variables were set, shell startup files were customised, and small wrapper scripts were added whenever they made daily work easier. WinDev-Base became the layer that tied these pieces together.

## The EvoSim years

During my PhD work, I was developing EvoSim and needed a practical Windows environment for computational materials science. That work involved C++ development, scientific libraries, compilers, build tools, visualisation software, and Python-based workflows.

As those requirements became more substantial, the environment naturally began to include components that had their own installation and maintenance needs. MSYS2 became the main GNU development environment, while Python grew into a separate portable environment. These were useful enough to deserve their own modules rather than remain embedded in one large Base installation.

## From a collection of tools to a modular system

As WinDev grew, the original all-in-one arrangement became harder to maintain. Large runtimes and toolchains changed at different rates and had different installation procedures. The solution was to separate independently maintained environments while keeping a common entry point and a consistent terminal experience.

That led to the current modular arrangement:

- **WinDev-Base** provides the launcher integration, terminals, shell configuration, common utilities, and environment-loading scripts.
- **WinDev-MSYS2** provides the MSYS2 and UCRT64 development environment.
- **WinDev-Python** provides the dedicated WinPython environment.
- **WinDev-ToolChains** provides separately maintained native compiler toolchains.
- **WinDev-DotNet** provides the portable .NET SDK and its offline package cache.

The modules can be built and updated independently, while Base remains the common integration layer.

## The Builder era

The early setup depended heavily on manual installation and configuration. The Builder system turns those accumulated procedures into repeatable build processes. Builders use timestamped staging directories, persistent caches, manifests, status records, and validation before a completed build is published.

The build process is designed not to modify the existing runtime module while it is constructing a replacement. This makes it easier to test a new build and retain the previous working environment until the new one is ready.

Deployment is also kept separate from building. The deployment step selects completed module builds and creates a lightweight WinDev installation with a module map. Large module directories are referenced by path rather than copied again, avoiding unnecessary duplication.

## What WinDev-Base does today

WinDev-Base is now the common foundation for the complete environment. It contains the terminal and shell experience, shared command-line utilities, configuration, launcher integration, and scripts that load the required module environments.

Its role is deliberately narrower than it was in the early days. It does not need to own every compiler, SDK, or language runtime. Instead, it provides a stable place from which those independently maintained components can be discovered and used together.

## Design philosophy

The guiding idea has remained consistent: make Windows comfortable for terminal-oriented development, keep useful tools portable, and avoid making the setup dependent on a full conventional IDE installation wherever practical.

WinDev-Base is still evolving. Its current structure is not the structure with which it began; it is the result of years of real use and incremental refinement.
