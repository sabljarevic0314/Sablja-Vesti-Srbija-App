# Build dist\SabljaVestiSrbija-<version>.apk from the Flutter phone app (64-bit ARM phones)
#   .\phone\build.ps1
# The version is in pubspec.yaml: 1.0.0+10000. The number after + must never get smaller, or phones refuse the update.
# Signed with this PC's debug key (~\.android\debug.keystore), as the Python app was: keep it, an APK signed with
# another key can't update the installed app.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$ver = (Select-String -Path pubspec.yaml -Pattern '^version:\s*([^+\s]+)').Matches[0].Groups[1].Value
$tmp = "$HOME\.gradle\tmp"                                    # Gradle: "Unable to establish loopback connection" without it
New-Item -ItemType Directory -Force -Path $tmp, ..\dist | Out-Null
$env:JAVA_TOOL_OPTIONS = "-Djdk.net.unixdomain.tmpdir=$tmp"
# The Flutter, JDK and Android SDK that Flet installed: another Flutter on the PATH may be a version this was not tested with
function Find-Newest($pattern) { (Get-ChildItem $pattern -ErrorAction SilentlyContinue | Sort-Object { [version](($_.FullName -replace '^.*?(\d+(\.\d+)+).*$', '$1')) } | Select-Object -Last 1).FullName }
$flutter = Find-Newest "$HOME\flutter\*\bin\flutter.bat"
if (-not $flutter) { $flutter = (Get-Command flutter).Source }
if (Test-Path "$HOME\Android\sdk") { $env:ANDROID_HOME = "$HOME\Android\sdk"; $env:ANDROID_SDK_ROOT = $env:ANDROID_HOME }
$java = Find-Newest "$HOME\java\*\bin\java.exe"
if ($java) { $env:JAVA_HOME = Split-Path (Split-Path $java) }
Write-Host "Flutter: $flutter`nJava: $env:JAVA_HOME"
& $flutter build apk --release --target-platform android-arm64
if ($LASTEXITCODE -ne 0) { throw "flutter build apk failed" }
Copy-Item -Force build\app\outputs\flutter-apk\app-release.apk "..\dist\SabljaVestiSrbija-$ver.apk"
Write-Host "Done: dist\SabljaVestiSrbija-$ver.apk" -ForegroundColor Green
