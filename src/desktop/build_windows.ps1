param(
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [Parameter(Mandatory=$true)][string]$WorkDirectory
)
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$entry = Join-Path $PSScriptRoot 'app.py'
$macro = Join-Path $project 'normalized_ret\OffnerPixelTrace.ZPL'
$env:QT_API = 'pyside6'
$env:MPLBACKEND = 'QtAgg'
[void][IO.Directory]::CreateDirectory($WorkDirectory)
$command = @('-m','PyInstaller','--noconfirm','--onedir','--windowed','--name','Offner',
    '--distpath',$OutputDirectory,'--workpath',$WorkDirectory,'--specpath',$WorkDirectory,
    '--add-data',($macro+':normalized_ret'))
$assetsDir = Join-Path $PSScriptRoot 'assets'
$icon = Join-Path $assetsDir 'offner.ico'
if (Test-Path -LiteralPath $icon) {
    $command += @('--icon',$icon,'--add-data',($icon+':desktop/assets'))
} else {
    Write-Warning "Application icon missing ($icon); run assets/make_icon.py to regenerate it."
}
$fontsDir = Join-Path $PSScriptRoot 'fonts'
$fontRegular = Join-Path $fontsDir 'SourceHanSansSC-Regular.otf'
$fontBold = Join-Path $fontsDir 'SourceHanSansSC-Bold.otf'
if ((Test-Path -LiteralPath $fontRegular) -and (Test-Path -LiteralPath $fontBold)) {
    $command += @('--add-data',($fontsDir+':desktop/fonts'))
} else {
    Write-Warning "Bundled SourceHanSansSC Regular/Bold OTF missing under ($fontsDir); packaged app will fall back to system fonts."
}
$exclude = @('PyQt5','PyQt6','PySide2','tkinter','torch','torchvision','torchaudio','cv2',
    'pandas','transformers','accelerate','huggingface_hub','IPython','jupyter','debugpy','sympy')
foreach ($package in $exclude) { $command += @('--exclude-module',$package) }
& python @command $entry
if ($LASTEXITCODE -ne 0) { throw "Windows package build failed ($LASTEXITCODE)." }
$destination = Join-Path $OutputDirectory 'Offner'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '使用说明.md') -Destination (Join-Path $destination '使用说明.md')
