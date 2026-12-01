# WinDev-DotNet




- For a manually created module this folder looks liks:


```text
.
├── LICENSE.txt
├── NuGet
│   ├── HttpCache
│   ├── Packages
│   │   ├── avalonia
│   │   ├── avalonia.angle.windows.natives
│   │   ├── avalonia.buildservices
│   │   ├── avalonia.desktop
│   │   ├── avalonia.freedesktop
│   │   ├── avalonia.freedesktop.atspi
│   │   ├── avalonia.harfbuzz
│   │   ├── avalonia.native
│   │   ├── avalonia.remote.protocol
│   │   ├── avalonia.skia
│   │   ├── avalonia.themes.fluent
│   │   ├── avalonia.win32
│   │   ├── avalonia.x11
│   │   ├── harfbuzzsharp
│   │   ├── harfbuzzsharp.nativeassets.linux
│   │   ├── harfbuzzsharp.nativeassets.macos
│   │   ├── harfbuzzsharp.nativeassets.webassembly
│   │   ├── harfbuzzsharp.nativeassets.win32
│   │   ├── microcom.runtime
│   │   ├── microsoft.aspnetcore.app.runtime.win-x64
│   │   ├── microsoft.netcore.app.runtime.win-x64
│   │   ├── microsoft.windowsdesktop.app.runtime.win-x64
│   │   ├── skiasharp
│   │   ├── skiasharp.nativeassets.linux
│   │   ├── skiasharp.nativeassets.macos
│   │   ├── skiasharp.nativeassets.webassembly
│   │   ├── skiasharp.nativeassets.win32
│   │   └── tmds.dbus.protocol
│   └── PluginsCache
├── ThirdPartyNotices.txt
├── dnx.cmd
├── dotnet.exe
├── host
│   └── fxr
│       └── 11.0.0
├── packs
│   ├── Microsoft.AspNetCore.App.Ref
│   │   └── 11.0.0
│   ├── Microsoft.NETCore.App.Host.win-x64
│   │   └── 11.0.0
│   ├── Microsoft.NETCore.App.Ref
│   │   └── 11.0.0
│   └── Microsoft.WindowsDesktop.App.Ref
│       └── 11.0.0
├── sdk
│   └── 11.0.100
│       ├── AppHostTemplate
│       ├── Azure.Core.dll
│       ├── Azure.Monitor.OpenTelemetry.Exporter.dll
│       ├── Containers
│       ├── Current
│       ├── DotnetTools
│       ├── Extensions
│       ├── FSharp
│       ├── KnownWorkloadManifests.txt
│       ├── MSBuild.deps.json
│       ├── MSBuild.dll
│       ├── MSBuild.exe
│       ├── MSBuild.runtimeconfig.json
│       ├── Microsoft
│       ├── Microsoft.AspNetCore.DeveloperCertificates.XPlat.dll
│       ├── Microsoft.Bcl.AsyncInterfaces.dll
│       ├── Microsoft.Build.Framework.dll
│       ├── Microsoft.Build.Framework.tlb
│       ├── Microsoft.Build.NuGetSdkResolver.dll
│       ├── Microsoft.Build.Tasks.Core.dll
│       ├── Microsoft.Build.Utilities.Core.dll
│       ├── Microsoft.Build.dll
│       ├── Microsoft.CSharp.CrossTargeting.targets
│       ├── Microsoft.CSharp.CurrentVersion.targets
│       ├── Microsoft.CSharp.targets
│       ├── Microsoft.CodeAnalysis.CSharp.dll
│       ├── Microsoft.CodeAnalysis.dll
│       ├── Microsoft.CodeCoverage.IO.dll
│       ├── Microsoft.Common.CrossTargeting.targets
│       ├── Microsoft.Common.CurrentVersion.targets
│       ├── Microsoft.Common.Test.targets
│       ├── Microsoft.Common.overridetasks
│       ├── Microsoft.Common.targets
│       ├── Microsoft.Common.tasks
│       ├── Microsoft.Deployment.DotNet.Releases.dll
│       ├── Microsoft.DotNet.Cli.CommandLine.dll
│       ├── Microsoft.DotNet.Cli.CoreUtils.dll
│       ├── Microsoft.DotNet.Cli.CoreUtils.xml
│       ├── Microsoft.DotNet.Cli.Definitions.dll
│       ├── Microsoft.DotNet.Cli.Definitions.xml
│       ├── Microsoft.DotNet.Cli.Utils.dll
│       ├── Microsoft.DotNet.Configurer.dll
│       ├── Microsoft.DotNet.InternalAbstractions.dll
│       ├── Microsoft.DotNet.NativeWrapper.dll
│       ├── Microsoft.DotNet.ProjectTools.dll
│       ├── Microsoft.DotNet.ProjectTools.xml
│       ├── Microsoft.DotNet.SdkResolver.dll
│       ├── Microsoft.DotNet.TemplateLocator.dll
│       ├── Microsoft.Extensions.Configuration.Binder.dll
│       ├── Microsoft.Extensions.Configuration.EnvironmentVariables.dll
│       ├── Microsoft.Extensions.Configuration.dll
│       ├── Microsoft.Extensions.DependencyInjection.dll
│       ├── Microsoft.Extensions.DependencyModel.dll
│       ├── Microsoft.Extensions.FileSystemGlobbing.dll
│       ├── Microsoft.Extensions.Logging.Configuration.dll
│       ├── Microsoft.Extensions.Logging.Console.dll
│       ├── Microsoft.Extensions.Logging.dll
│       ├── Microsoft.Extensions.Options.ConfigurationExtensions.dll
│       ├── Microsoft.Identity.Client.Extensions.Msal.dll
│       ├── Microsoft.Identity.Client.dll
│       ├── Microsoft.IdentityModel.Abstractions.dll
│       ├── Microsoft.Managed.After.targets
│       ├── Microsoft.Managed.Before.targets
│       ├── Microsoft.Managed.targets
│       ├── Microsoft.NET.HostModel.dll
│       ├── Microsoft.NET.Sdk.WorkloadMSBuildSdkResolver.dll
│       ├── Microsoft.NET.Sdk.WorkloadManifestReader.dll
│       ├── Microsoft.NET.StringTools.dll
│       ├── Microsoft.NET.props
│       ├── Microsoft.NETCoreSdk.BundledCliTools.props
│       ├── Microsoft.NETCoreSdk.BundledMSBuildInformation.props
│       ├── Microsoft.NETCoreSdk.BundledVersions.props
│       ├── Microsoft.NETFramework.CurrentVersion.props
│       ├── Microsoft.NETFramework.CurrentVersion.targets
│       ├── Microsoft.NETFramework.props
│       ├── Microsoft.NETFramework.targets
│       ├── Microsoft.TemplateEngine.Abstractions.dll
│       ├── Microsoft.TemplateEngine.Abstractions.xml
│       ├── Microsoft.TemplateEngine.Cli.dll
│       ├── Microsoft.TemplateEngine.Cli.xml
│       ├── Microsoft.TemplateEngine.Core.Contracts.dll
│       ├── Microsoft.TemplateEngine.Core.Contracts.xml
│       ├── Microsoft.TemplateEngine.Core.dll
│       ├── Microsoft.TemplateEngine.Core.xml
│       ├── Microsoft.TemplateEngine.Edge.dll
│       ├── Microsoft.TemplateEngine.Edge.xml
│       ├── Microsoft.TemplateEngine.Orchestrator.RunnableProjects.dll
│       ├── Microsoft.TemplateEngine.Orchestrator.RunnableProjects.xml
│       ├── Microsoft.TemplateEngine.Utils.dll
│       ├── Microsoft.TemplateEngine.Utils.xml
│       ├── Microsoft.TemplateSearch.Common.dll
│       ├── Microsoft.TemplateSearch.Common.xml
│       ├── Microsoft.TestPlatform.Build.dll
│       ├── Microsoft.TestPlatform.CommunicationUtilities.dll
│       ├── Microsoft.TestPlatform.CoreUtilities.dll
│       ├── Microsoft.TestPlatform.CrossPlatEngine.dll
│       ├── Microsoft.TestPlatform.PlatformAbstractions.dll
│       ├── Microsoft.TestPlatform.Utilities.dll
│       ├── Microsoft.TestPlatform.VsTestConsole.TranslationLayer.dll
│       ├── Microsoft.TestPlatform.targets
│       ├── Microsoft.VisualBasic.CrossTargeting.targets
│       ├── Microsoft.VisualBasic.CurrentVersion.targets
│       ├── Microsoft.VisualBasic.targets
│       ├── Microsoft.VisualStudio.SolutionPersistence.dll
│       ├── Microsoft.VisualStudio.TestPlatform.Client.dll
│       ├── Microsoft.VisualStudio.TestPlatform.Common.dll
│       ├── Microsoft.VisualStudio.TestPlatform.ObjectModel.dll
│       ├── Microsoft.Win32.Msi.dll
│       ├── NETCoreSdkRuntimeIdentifierChain.txt
│       ├── Newtonsoft.Json.dll
│       ├── NuGet.Build.Tasks.Console.dll
│       ├── NuGet.Build.Tasks.Console.runtimeconfig.json
│       ├── NuGet.Build.Tasks.Pack.dll
│       ├── NuGet.Build.Tasks.Pack.targets
│       ├── NuGet.Build.Tasks.dll
│       ├── NuGet.CommandLine.XPlat.deps.json
│       ├── NuGet.CommandLine.XPlat.dll
│       ├── NuGet.CommandLine.XPlat.runtimeconfig.json
│       ├── NuGet.Commands.dll
│       ├── NuGet.Common.dll
│       ├── NuGet.Configuration.dll
│       ├── NuGet.Credentials.dll
│       ├── NuGet.DependencyResolver.Core.dll
│       ├── NuGet.Frameworks.dll
│       ├── NuGet.LibraryModel.dll
│       ├── NuGet.Packaging.dll
│       ├── NuGet.ProjectModel.dll
│       ├── NuGet.Protocol.dll
│       ├── NuGet.RestoreEx.targets
│       ├── NuGet.Versioning.dll
│       ├── NuGet.props
│       ├── NuGet.targets
│       ├── OpenTelemetry.Api.ProviderBuilderExtensions.dll
│       ├── OpenTelemetry.Api.dll
│       ├── OpenTelemetry.Exporter.InMemory.dll
│       ├── OpenTelemetry.Exporter.OpenTelemetryProtocol.dll
│       ├── OpenTelemetry.Extensions.Hosting.dll
│       ├── OpenTelemetry.Instrumentation.Http.dll
│       ├── OpenTelemetry.Instrumentation.Runtime.dll
│       ├── OpenTelemetry.PersistentStorage.Abstractions.dll
│       ├── OpenTelemetry.PersistentStorage.FileSystem.dll
│       ├── OpenTelemetry.dll
│       ├── PortableRuntimeIdentifierGraph.json
│       ├── ProjectData
│       ├── PrunePackageData
│       ├── Roslyn
│       ├── RuntimeIdentifierGraph.json
│       ├── SdkResolvers
│       ├── Sdks
│       ├── Spectre.Console.dll
│       ├── System.ClientModel.dll
│       ├── System.CodeDom.dll
│       ├── System.CommandLine.StaticCompletions.dll
│       ├── System.CommandLine.StaticCompletions.xml
│       ├── System.CommandLine.dll
│       ├── System.Configuration.ConfigurationManager.dll
│       ├── System.Diagnostics.EventLog.dll
│       ├── System.Formats.Nrbf.dll
│       ├── System.IO.Hashing.dll
│       ├── System.Memory.Data.dll
│       ├── System.Reflection.MetadataLoadContext.dll
│       ├── System.Resources.Extensions.dll
│       ├── System.Security.Cryptography.Pkcs.dll
│       ├── System.Security.Cryptography.ProtectedData.dll
│       ├── System.Security.Cryptography.Xml.dll
│       ├── System.ServiceProcess.ServiceController.dll
│       ├── TestHostNetFramework
│       ├── cs
│       ├── datacollector.deps.json
│       ├── datacollector.dll
│       ├── datacollector.dll.config
│       ├── datacollector.runtimeconfig.json
│       ├── de
│       ├── dotnet-aot.dll
│       ├── dotnet.deps.json
│       ├── dotnet.dll
│       ├── dotnet.runtimeconfig.json
│       ├── es
│       ├── fr
│       ├── it
│       ├── ja
│       ├── ko
│       ├── minimumMSBuildVersion
│       ├── pl
│       ├── pt-BR
│       ├── redist.deps.json
│       ├── redist.runtimeconfig.json
│       ├── ref
│       ├── ru
│       ├── runtimes
│       ├── testhost-latest.runtimeconfig.json
│       ├── testhost.deps.json
│       ├── testhost.dll
│       ├── tr
│       ├── trustedroots
│       ├── vstest.console.deps.json
│       ├── vstest.console.dll
│       ├── vstest.console.dll.config
│       ├── vstest.console.runtimeconfig.json
│       ├── zh-Hans
│       └── zh-Hant
├── sdk-manifests
│   ├── 11.0.100
│   │   ├── microsoft.net.workload.emscripten.current
│   │   ├── microsoft.net.workload.emscripten.net10
│   │   ├── microsoft.net.workload.emscripten.net6
│   │   ├── microsoft.net.workload.emscripten.net7
│   │   ├── microsoft.net.workload.emscripten.net8
│   │   ├── microsoft.net.workload.emscripten.net9
│   │   ├── microsoft.net.workload.mono.toolchain.current
│   │   ├── microsoft.net.workload.mono.toolchain.net10
│   │   ├── microsoft.net.workload.mono.toolchain.net6
│   │   ├── microsoft.net.workload.mono.toolchain.net7
│   │   ├── microsoft.net.workload.mono.toolchain.net8
│   │   └── microsoft.net.workload.mono.toolchain.net9
│   └── 11.0.100-preview.6
│       ├── microsoft.net.sdk.android
│       ├── microsoft.net.sdk.ios
│       ├── microsoft.net.sdk.maccatalyst
│       ├── microsoft.net.sdk.macos
│       ├── microsoft.net.sdk.maui
│       └── microsoft.net.sdk.tvos
├── shared
│   ├── Microsoft.AspNetCore.App
│   │   └── 11.0.0
│   ├── Microsoft.NETCore.App
│   │   └── 11.0.0
│   └── Microsoft.WindowsDesktop.App
│       └── 11.0.0
└── templates
    └── 11.0.0
        ├── microsoft.dotnet.common.itemtemplates.11.0.100.nupkg
        ├── microsoft.dotnet.common.projecttemplates.11.0.11.0.100.nupkg
        ├── microsoft.dotnet.web.itemtemplates.11.0.11.0.0.nupkg
        ├── microsoft.dotnet.web.projecttemplates.11.0.11.0.0.nupkg
        ├── microsoft.dotnet.winforms.projecttemplates.11.0.0-rtm.26529.118.nupkg
        ├── microsoft.dotnet.wpf.projecttemplates.11.0.0-rtm.26529.118.nupkg
        └── microsoft.mcpserver.projecttemplates.11.0.11.0.0.nupkg

106 directories, 183 files
```



- Latest version of dot net is extracted here, Which is https://dotnet.microsoft.com/en-us/download/dotnet/thank-you/sdk-11.0.100-windows-x64-binaries-zip as of today 02|Dec|2026.
- The NuGet Folder is actually package cache such as Avalonic etc (For Portability)



## How WinDev-DontNet Builder is expected to handle it

Portable Windows x64 .NET SDK module used by WinDev.

The module is generated by the [WinDev-DotNet Builder documentation](https://github.com/harshn05/WinDev-Builds/blob/main/Builders/WinDev-DotNet/README.md). It contains the latest stable SDK matching the current target framework in [MicrostructureStudio](https://github.com/harshn05/MicrostructureStudio), plus a NuGet package cache populated from that project's dependency graph. The SDK channel is inferred from `TargetFramework` / `TargetFrameworks`; no SDK patch version or separate channel is pinned in the builder.

The NuGet package cache is intentionally project-oriented for MicrostructureStudio. It contains both the current project-as-authored dependency graph (including RID-specific assets) and the latest-stable updated graph resolved by the builder. Existing complete package versions are preserved across module builds. `NuGet/PackageInventory.json` records the baseline graph, latest-stable graph, and the package versions actually carried by the module. Framework/reference packs already supplied by the SDK remain in `packs/` and are recorded separately in the inventory.

`NuGet/HttpCache` is disposable and can be cleared. `NuGet/Packages` is the package store used by the portable .NET environment. `NuGet/PluginsCache` is created for NuGet plugin state. Scratch files remain in the user's local NuGet scratch directory.

The runtime is resolved through `WINDEV_MODULE_DOTNET_DIR` in path-based deployments. The loader also retains extracted-folder and ISO fallback support.