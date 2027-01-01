# Legt „Officorama“ mit eigenem Symbol auf den Desktop, mit -Autostart auch in den Autostart.
#   powershell -ExecutionPolicy Bypass -File scripts\verknuepfung.ps1 [-Autostart]
# Gibt es sie schon, behält sie ihre Angaben, etwa --port 8790.
# Rückgängig: die Verknüpfung löschen. Den Ordner für den Autostart öffnet Win+R mit „shell:startup“.
# Diese Datei beginnt mit einem BOM, sonst liest Windows PowerShell 5.1 die Umlaute falsch.
param(
    [switch] $Autostart,
    # Andere Ordner braucht nur der Test.
    [string] $Desktop = [Environment]::GetFolderPath('Desktop'),
    [string] $Anmeldung = [Environment]::GetFolderPath('Startup')
)
$ErrorActionPreference = 'Stop'

$repo = Split-Path -Parent $PSScriptRoot
$ordner = @($Desktop)
if ($Autostart) { $ordner += $Anmeldung }

$shell = New-Object -ComObject WScript.Shell
foreach ($ziel in $ordner) {
    $datei = Join-Path $ziel 'Officorama.lnk'
    $verknuepfung = $shell.CreateShortcut($datei)
    $verknuepfung.TargetPath = Join-Path $repo 'start_officorama.bat'
    $verknuepfung.WorkingDirectory = $repo
    $verknuepfung.IconLocation = (Join-Path $PSScriptRoot 'officorama.ico') + ',0'
    $verknuepfung.Description = 'Das Büro der Claude-Sitzungen'
    $verknuepfung.WindowStyle = 7  # Das Konsolenfenster der .bat bleibt klein in der Taskleiste.
    $verknuepfung.Save()
    Write-Output "Angelegt: $datei"
}
