# Ek command push: patch lagao, jaanch, commit, push.
# Chalao:  .\tools\push_batch.ps1 "$env:USERPROFILE\Downloads\batch.patch"
# Bina patch: .\tools\push_batch.ps1
param([string]$Patch = "", [string]$Message = "batch fix 20dec")
# PS5.1 mein native command ka stderr "Stop" par script gira deta
# hai, isliye Continue rakho aur har kadam ka exit code khud parkho.
$ErrorActionPreference = "Continue"
function Fail($m) { Write-Host "RUKA: $m" -ForegroundColor Red; exit 1 }
# Branch pakki: main par hi push hoga, galat branch par ruk jao.
$branch = (git rev-parse --abbrev-ref HEAD 2>$null)
if ($LASTEXITCODE -ne 0) { Fail "ye git repo nahi lagta" }
if ("$branch".Trim() -ne "main") { Fail "branch '$branch' hai, main par aao pehle" }
if ($Patch) {
  if (-not (Test-Path $Patch)) { Fail "patch nahi mila: $Patch" }
  git apply --check "$Patch" 2>$null; if ($LASTEXITCODE -ne 0) { Fail "patch nahi laga" }
  git apply "$Patch" 2>$null; if ($LASTEXITCODE -ne 0) { Fail "patch apply fail" }
  Write-Host "Patch lag gaya."
}
$env:PYTHONUTF8 = "1"
cmd /c "python tools\prepush_check.py > prepush.log 2>&1"
$checkCode = $LASTEXITCODE
Get-Content prepush.log -Tail 5
if ($checkCode -ne 0) { Fail "jaanch fail, push nahi hoga (prepush.log dekho)" }
Remove-Item prepush.log -ErrorAction SilentlyContinue
git add -A -- ':(exclude)prepush.log' 2>$null; if ($LASTEXITCODE -ne 0) { Fail "git add fail" }
git diff --cached --quiet 2>$null; if ($LASTEXITCODE -eq 0) { Fail "commit ke liye kuch nahi" } elseif ($LASTEXITCODE -ne 1) { Fail "git diff fail (exit $LASTEXITCODE)" }
git commit -m "$Message" 2>$null; if ($LASTEXITCODE -ne 0) { Fail "commit fail" }
git push origin main 2>$null; if ($LASTEXITCODE -ne 0) { Fail "push fail" }
# HO GAYA sirf tab jab remote main asal mein yahi commit dikhaye.
$local = (git rev-parse HEAD 2>$null)
$remoteLine = (git ls-remote origin refs/heads/main 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $remoteLine) { Fail "push parkha nahi gaya, GitHub par khud dekho" }
$remote = ("$remoteLine" -split "\s+")[0]
if ("$local".Trim() -ne "$remote".Trim()) { Fail "remote main local se nahi mila, push pakka nahi" }
Write-Host "HO GAYA: push land ($local)." -ForegroundColor Green
