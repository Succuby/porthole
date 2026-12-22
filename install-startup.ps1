# Makes Porthole start when you log in: launcher.exe runs in the tray,
# starts the screen app and auto-fixes it. (Same as the launcher's "Start with Windows" box.)
# Remove: untick that box, or delete HKCU\...\Run\UltronScreen
$exe = Join-Path $PSScriptRoot 'launcher.exe'
Set-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name UltronScreen -Value "`"$exe`" --watchdog"
$old = Join-Path ([Environment]::GetFolderPath('Startup')) 'Ultron Screen.lnk'
if (Test-Path $old) { Remove-Item $old }
"Added: $exe --watchdog at login"
