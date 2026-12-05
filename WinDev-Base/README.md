# WinDev-Base

**A Linux-inspired development environment for Windows.**

WinDev-Base is the foundation of my Windows development environment. It brings together portable terminals, command-line utilities, development tools, shell enhancements, environment configuration scripts, and workflow helpers.

But WinDev-Base did not start as a software project, nor was its current structure designed in one go. It is the outcome of more than a decade of manual setup, experimentation, learning, and practical use.

## 1. Background: A Linux Guy on Windows

I have always been a Linux person.

I was comfortable with the Linux way of working: terminals, command-line utilities, shell-based workflows, keyboard-driven tools, and an environment where development tasks could be performed efficiently without depending too much on graphical interfaces.

During my PhD research and the years that followed, Windows was also an important part of my computing environment. I needed Windows for software, development tools, compilers, applications, and workflows that were either Windows-specific or more convenient to use there.

However, I did not want to give up the working experience I was accustomed to on Linux.

I wanted the flexibility of Windows while retaining as much as possible of the terminal-centric development experience I enjoyed on Linux.

That is where the journey of WinDev-Base began.

The initial setup was very simple. It consisted of a small collection of useful terminals and tools that made working on Windows more comfortable. There was no long-term architecture, no formal module structure, and certainly no plan to build a portable development environment.

It was simply a personal collection of things that made my daily work easier.

## 2. More Than a Decade of Organic Evolution

Over the years, my requirements changed as I learned new technologies, explored different development tools, and worked on increasingly complex research and software projects.

Whenever I discovered something useful, I experimented with it and gradually incorporated it into my environment.

The collection grew naturally.

Some additions were new terminals or better command-line experiences. Others were utilities that made file management, searching, editing, building, debugging, or software development easier.

I experimented with different terminal applications, shell enhancements, command-line tools, fonts, themes, layouts, and environment configurations.

The tools were very few in the beginning. More were added over time as my requirements evolved.

The directory structure also changed considerably during this period. The layout that exists today is very different from the original arrangement. Files and tools were reorganized as the collection grew and as better ways of managing the environment were discovered.

There was never a single redesign that produced the current environment. It evolved through continuous use and repeated refinement.

In many ways, WinDev-Base is a reflection of how my own development workflow evolved.

## 3. The Manual Setup Era

For more than ten years, this environment was maintained manually.

I downloaded tools, extracted portable distributions, arranged directories, configured terminals, customized shell behaviour, managed paths, wrote batch scripts, and integrated different utilities into a common working environment.

Each component had to work with the rest of the setup.

A terminal was not useful merely because it could start. It had to launch the appropriate development environment. A command-line utility had to be accessible from the workflows where it was needed. Environment scripts had to configure paths and variables without interfering with other toolchains.

Over time, this resulted in a collection of reusable configurations and helper scripts.

Some components were kept as complete portable distributions, while others were standalone executables or lightweight command wrappers. Different environments could be initialized through dedicated loader scripts.

These decisions were not all made in advance. Most of them emerged from practical requirements and lessons learned while using the setup.

The present WinDev-Base module is therefore not just a collection of downloaded programs. It also contains years of configuration and integration work.

## 4. Bringing the Linux Workflow to Windows

The goal was never to turn Windows into Linux or to recreate an entire Linux distribution.

The idea was to combine the strengths of both environments.

I wanted to retain the convenience of Windows applications and native development tools while bringing in the command-line experience, utilities, and workflow patterns that made Linux comfortable for development.

This led to a combination of:

- Native Windows applications and portable software distributions.
- GNU-style command-line utilities.
- Multiple terminal applications and customized terminal configurations.
- Shell enhancements and customized prompts.
- Keyboard-oriented editors and terminal-based file management.
- Dedicated environment scripts for activating different development toolchains.
- Small helper programs and command wrappers that make everyday operations convenient.

The result is a Windows environment that feels much closer to the terminal-driven workflow I was accustomed to on Linux.

## 5. Current Organization

The current directory structure is the result of this gradual evolution. The major components are organized as follows:

| Directory | Purpose |
|---|---|
| `_GNU_Utils` | Collection of selected GNU-style utilities, including BusyBox and utilities sourced from MSYS2 |
| `_OhMyPosh` | Oh My Posh executable, themes, and associated fonts |
| `_Toolchains` | Environment loader scripts, helper programs, font loaders, and integration utilities |
| `_Tools` | Development applications, standalone command-line utilities, and lightweight command wrappers |
| `terminal` | Portable Windows Terminal configuration and settings |
| `conemu` | ConEmu distribution and customized configuration |
| `alacritty` | Alacritty and Zellij executables, configurations, layouts, and launch helpers |
| `clink` | Clink configuration and Oh My Posh integration |

### Terminals

I have experimented with multiple terminal applications over the years. The current environment retains three different terminal setups:

- **Windows Terminal:** A portable Windows Terminal installation with customized settings, fonts, and profiles.
- **ConEmu:** A customized terminal environment with its own configuration.
- **Alacritty + Zellij:** A GPU-accelerated terminal emulator combined with Zellij for terminal multiplexing and workspace layouts.

Keeping multiple terminal options allows me to use the environment that best suits a particular workflow.

### Shell Experience

A good terminal experience is not only about the terminal emulator itself.

Clink provides an enhanced command-line experience for `cmd.exe`, while Oh My Posh provides a customizable prompt. Fonts and themes are included to maintain a consistent visual experience across terminals.

### GNU Utilities

The `_GNU_Utils` directory contains selected utilities from BusyBox and the MSYS2 project.

These provide useful command-line functionality without requiring a complete MSYS2 installation just to access a small set of utilities.

### Development Tools

The `_Tools` directory contains a combination of portable applications, command-line executables, and wrapper scripts.

It includes tools for building, testing, code analysis, documentation, editing, searching, file management, compression, and general development tasks.

Examples include CMake, Conan, Cppcheck, Doxygen, SWIG, Neovim, Helix, Visual Studio Code, ripgrep, fd, fzf, Yazi, Ninja, and several other utilities.

The wrapper scripts provide convenient command entry points without requiring every executable's directory to be added individually to the system PATH.

### Environment Loaders

The `_Toolchains` directory contains scripts that initialize different development environments.

These scripts provide a common entry point for working with MSVC, MinGW, Clang, Python, .NET, MSYS2, and other integrated environments.

They also provide the integration layer between WinDev-Base and the independently maintained WinDev modules.

## 6. From Manual Setup to WinDev

For many years, WinDev-Base was maintained entirely through manual installation and configuration.

Eventually, the environment had grown large enough that maintaining it manually was becoming increasingly inconvenient.

I wanted a more structured way to reproduce the setup, update its components, preserve custom configurations, and prepare a portable distribution.

This led to the development of the WinDev project and, subsequently, the WinDev-Base Builder.

The builder was introduced much later than the original environment. It was designed to automate the maintenance of an existing collection, not to replace the history or redesign the environment from scratch.

The automated workflow now handles tasks such as:

- Resolving configured packages and upstream releases.
- Downloading and caching package archives.
- Extracting and installing selected tools.
- Preserving existing configurations and manually maintained components.
- Validating the resulting module.
- Generating a build manifest describing the completed output.

Build-time infrastructure is maintained separately from the runtime module. Builds are prepared in timestamped staging directories, leaving the original WinDev-Base source directory untouched.

This makes the environment easier to maintain and distribute while preserving the accumulated work that went into it.

See [WinDev-Base Builder](../Builders/WinDev-Base/README.md) for the automated build and maintenance workflow.

## 7. Role in the Current WinDev Architecture

Today, WinDev-Base is the shared foundation of the modular WinDev environment.

It provides the common utilities, terminal experience, configurations, environment loaders, and helper scripts used across the other WinDev modules.

The current architecture separates the development environment into independently maintained modules:

- **WinDev-Base:** Shared utilities, terminal configurations, and environment integration.
- **WinDev-MSYS2:** MSYS2 and its development packages.
- **WinDev-Python:** Dedicated WinPython environment.
- **WinDev-ToolChains:** Native compiler toolchains and associated development components.
- **WinDev-DotNet:** Portable .NET SDK and NuGet dependency environment.

This separation allows individual modules to evolve independently while WinDev-Base continues to provide the common foundation.

## 8. Design Philosophy

The principles behind WinDev-Base have evolved from years of practical use:

- **Linux-inspired workflow:** Retain the terminal-centric approach and command-line productivity that I value in Linux.
- **Windows compatibility:** Use native Windows applications and toolchains wherever they make sense.
- **Portability:** Prefer portable distributions and configurations that can live within the WinDev environment.
- **Practicality:** Include tools because they solve real problems in everyday development, not merely to increase the software inventory.
- **Integration:** Make independent tools work together through environment scripts, command wrappers, and consistent configurations.
- **Evolution:** Allow the environment to grow and change as development requirements evolve.
- **Reproducibility:** Use the builder system to make the accumulated environment easier to maintain and distribute.

## 9. Portability and Environment Activation

Portability is an important part of the WinDev design.

WinDev-Base is organized as a self-contained runtime module, with its tools, configurations, helper scripts, and supporting files maintained within its directory structure.

Rather than relying on every tool being installed system-wide or individually configured through Windows settings, WinDev uses dedicated environment loaders to make the required tools available when needed.

The environment loaders:

- Locate the relevant WinDev modules and their runtime directories.
- Configure environment variables such as `PATH`, compiler variables, and development include and library paths.
- Initialize the required compiler or language environment.
- Provide convenient entry points for activating different development workflows.

For example, the MSVC, MinGW, and Clang loaders initialize their respective compiler environments. The Python loader locates the WinDev-Python module and configures the bundled WinPython environment.

These scripts configure the active command environment rather than using the Windows system-wide PATH as their primary configuration mechanism. This keeps environment activation tied to the development session in which it is needed.

The exact portability of an individual component still depends on its upstream distribution and runtime requirements. WinDev's approach is to keep the environment's own configuration and integration logic together, while allowing independently maintained modules to be located through the WinDev module structure.

## 10. A Personal Development Environment, Built Over Time

WinDev-Base began as a small personal collection of terminals and useful tools.

It gradually grew through my PhD research, software development work, experimentation, and more than a decade of manually configuring and refining a Windows development environment.

Its current structure is only a snapshot of that journey. The original setup was smaller, organized differently, and built around the requirements I had at that time.

The builder system came later, when it became worthwhile to automate the maintenance of something that had already evolved through years of hands-on use.

For me, WinDev-Base represents more than a collection of utilities. It is the development environment I gradually built to bring the Linux working experience I preferred into Windows.

---

**WinDev-Base**

Part of [WinDev-Builds](https://github.com/harshn05/WinDev-Builds).

[GitHub Repository](https://github.com/harshn05/WinDev-Builds)
