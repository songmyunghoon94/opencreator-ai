# Check prerequisites without installing software or changing system settings.
$ErrorActionPreference = "Stop"
foreach ($tool in @("python", "ffmpeg", "ffprobe")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool was not found on PATH. Install it and reopen PowerShell."
    }
}
python -c "import sys; assert sys.version_info >= (3,10), 'Python 3.10+ required'"
if ($LASTEXITCODE -ne 0) { throw "Python version check failed." }
$encoders = (ffmpeg -hide_banner -encoders 2>&1 | Out-String)
$filters = (ffmpeg -hide_banner -filters 2>&1 | Out-String)
if ($encoders -notmatch '\blibx264\b' -or $encoders -notmatch '\baac\b') {
    throw "FFmpeg must support libx264 and AAC."
}
if ($filters -notmatch '\bsubtitles\b') {
    throw "FFmpeg must support the subtitles (libass) filter."
}
Write-Host "Prerequisites available. No additional Python packages required."
Write-Host "Run: python demo.py"
