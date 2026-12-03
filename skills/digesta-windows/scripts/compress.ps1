<#
.SYNOPSIS
  digesta の完成動画(1080p)から、配布用の 720p 版を作る。出力先は第2引数で渡せる(省くと同じフォルダに <元の名前>_720p.mp4)。
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File compress.ps1 "C:\meetings\digesta\20261014_team-meeting\output\20261014_team-meeting_digest.mp4"
#>
param(
    [Parameter(Mandatory = $true)][string]$InputPath,
    [string]$OutputPath = ""
)
$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $InputPath)) {
    Write-Error "入力ファイルが無い: $InputPath"
}
$src = (Resolve-Path -LiteralPath $InputPath).Path
$dir = [System.IO.Path]::GetDirectoryName($src)
$name = [System.IO.Path]::GetFileNameWithoutExtension($src)
$dst = if ($OutputPath) { $OutputPath } else { Join-Path $dir "${name}_720p.mp4" }

# yuv420p と +faststart は、Slack や Google ドライブのプレビューで再生できなくなるのを防ぐため
$ffArgs = @(
    "-v", "error", "-y", "-i", $src,
    "-vf", "scale=1280:720:flags=lanczos",
    "-c:v", "libx264", "-crf", "28", "-preset", "slow", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "128k", "-ac", "2",
    "-movflags", "+faststart",
    $dst
)
& ffmpeg @ffArgs
if ($LASTEXITCODE -ne 0) {
    Write-Error "ffmpeg が失敗した(終了コード $LASTEXITCODE)"
}
$mb = [math]::Round((Get-Item -LiteralPath $dst).Length / 1MB, 1)
Write-Output "$dst ($mb MB)"
