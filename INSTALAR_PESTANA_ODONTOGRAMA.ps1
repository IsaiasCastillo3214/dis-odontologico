# DIS Odontologico - Odontograma 1.0
# Ejecutar desde cualquier ubicacion. Reutiliza el frontend instalado si
# el parche se extrajo directamente dentro del proyecto.
$ErrorActionPreference = 'Stop'
$projectRoot = 'C:\Annularity\dis-odontologico'
$frontend = Join-Path $projectRoot 'frontend'
$sourceFrontend = Join-Path $PSScriptRoot 'frontend'
$required = @(
    'src\components\OdontogramWorkspace.tsx',
    'src\components\ClinicalWorkspace.tsx',
    'src\lib\api.ts',
    'src\types.ts',
    'src\styles.css'
)

if (-not (Test-Path (Join-Path $frontend 'package.json') -PathType Leaf)) {
    throw "No se encontro package.json en $frontend. No se modifico ningun archivo."
}

if (-not (Test-Path $sourceFrontend -PathType Container)) {
    throw "No se encontro la carpeta frontend junto al instalador: $sourceFrontend"
}

foreach ($relative in $required) {
    $sourceFile = Join-Path $sourceFrontend $relative
    if (-not (Test-Path $sourceFile -PathType Leaf)) {
        throw "Falta el archivo del parche: $relative. No se modifico ningun archivo."
    }
}

$toCopy = @()
foreach ($relative in $required) {
    $sourceFile = [System.IO.Path]::GetFullPath((Join-Path $sourceFrontend $relative))
    $target = [System.IO.Path]::GetFullPath((Join-Path $frontend $relative))
    if ([string]::Equals($sourceFile, $target, [System.StringComparison]::OrdinalIgnoreCase)) {
        Write-Host "Ya esta instalado: $relative (origen y destino coinciden)" -ForegroundColor Yellow
        continue
    }
    $toCopy += [pscustomobject]@{ Relative = $relative; Source = $sourceFile; Target = $target }
}

if ($toCopy.Count -gt 0) {
    $backupDir = Join-Path $projectRoot ('respaldo_frontend_odontograma_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
    foreach ($file in $toCopy) {
        if (Test-Path $file.Target -PathType Leaf) {
            $backupFile = Join-Path $backupDir $file.Relative
            New-Item -ItemType Directory -Path (Split-Path $backupFile -Parent) -Force | Out-Null
            Copy-Item -LiteralPath $file.Target -Destination $backupFile -Force
        }
    }
    foreach ($file in $toCopy) {
        New-Item -ItemType Directory -Path (Split-Path $file.Target -Parent) -Force | Out-Null
        Copy-Item -LiteralPath $file.Source -Destination $file.Target -Force
        Write-Host "Instalado: $($file.Relative)" -ForegroundColor Green
    }
    Write-Host "Respaldo: $backupDir" -ForegroundColor Cyan
}

$workspace = Join-Path $frontend 'src\components\ClinicalWorkspace.tsx'
if (-not (Select-String -LiteralPath $workspace -Pattern 'OdontogramWorkspace' -Quiet)) {
    Write-Warning 'El componente existe, pero ClinicalWorkspace no contiene la referencia al odontograma.'
}
Write-Host 'Archivos listos. Ejecuta estos comandos:' -ForegroundColor Cyan
Write-Host "cd '$frontend'"
Write-Host 'npm run build'
Write-Host 'npm run dev'
