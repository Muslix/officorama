# Legt „Officorama“ mit eigenem Symbol auf den Desktop, mit -Autostart auch in den Autostart.
#   powershell -ExecutionPolicy Bypass -File scripts\verknuepfung.ps1 [-Autostart]
# Eine Verknüpfung „Teambüro“ von früher ersetzt es, wenn sie dieses Büro startet, und übernimmt ihre Angaben,
# etwa --port 8790 (docs/adr/0085-name-officorama.md).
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
    $alt = Join-Path $ziel 'Teambüro.lnk'
    $frueher = $null
    if (Test-Path -LiteralPath $alt) { $frueher = $shell.CreateShortcut($alt) }
    $eigene = $frueher -and $frueher.TargetPath -eq (Join-Path $repo 'Teambüro starten.bat') -and
        $frueher.WorkingDirectory -eq $repo
    $datei = Join-Path $ziel 'Officorama.lnk'
    $verknuepfung = $shell.CreateShortcut($datei)
    $verknuepfung.TargetPath = Join-Path $repo 'Officorama starten.bat'
    $verknuepfung.WorkingDirectory = $repo
    if ($eigene -and -not $verknuepfung.Arguments) { $verknuepfung.Arguments = $frueher.Arguments }
    $verknuepfung.IconLocation = (Join-Path $PSScriptRoot 'teambuero.ico') + ',0'
    $verknuepfung.Description = 'Das Büro der Claude-Sitzungen'
    $verknuepfung.WindowStyle = 7  # Das Konsolenfenster der .bat bleibt klein in der Taskleiste.
    $verknuepfung.Save()
    Write-Output "Angelegt: $datei"
    if ($eigene) {
        Remove-Item -LiteralPath $alt
        Write-Output "Ersetzt: $alt"
    } elseif ($frueher) {
        Write-Output "Bleibt, denn sie startet etwas anderes: $alt"
    }
}
