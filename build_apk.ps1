# Build dist\SabljaVestiSrbija-<version>.apk (Android 7+, 64-bit ARM phones)
#   .\build_apk.ps1
# Needs: pip install -r requirements.txt flet-cli==1.1.2   Flet downloads the JDK, Flutter and Android SDK if they are missing.
# Signed with this PC's debug key (~\.android\debug.keystore): keep it, an APK signed with another key can't update the app.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$ver = (Select-String -Path vesti\__init__.py -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
$v = [version]$ver
$number = $v.Major * 10000 + $v.Minor * 100 + $v.Build      # must grow with every release: 1.0.0 -> 10000
Write-Host "Building Sablja Vesti Srbija $ver for Android"
$env:PYTHONUTF8 = "1"
$tmp = "$HOME\.gradle\tmp"                                    # Gradle: "Unable to establish loopback connection" without it
New-Item -ItemType Directory -Force -Path $tmp, dist | Out-Null
$env:JAVA_TOOL_OPTIONS = "-Djdk.net.unixdomain.tmpdir=$tmp"
$py = if (Test-Path .venv\Scripts\python.exe) { ".venv\Scripts\python.exe" } else { "python" }
& $py -m flet_cli.cli build apk --arch arm64-v8a --build-version $ver --build-number $number --yes --no-rich-output -o build\apk
if ($LASTEXITCODE -ne 0) { throw "flet build apk failed" }
Copy-Item -Force build\apk\sablja-vesti-srbija.apk "dist\SabljaVestiSrbija-$ver.apk"
Write-Host "Done: dist\SabljaVestiSrbija-$ver.apk" -ForegroundColor Green
