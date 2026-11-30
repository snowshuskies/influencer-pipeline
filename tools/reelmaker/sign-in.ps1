# Signs the Reel Maker in with your Model Hub email and password. Only a renewable sign-in key is saved, never the password.
. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'common.ps1')
$url = 'https://kzvkqrstxahhdygsxssn.supabase.co'
$key = 'sb_publishable_ybg370Q3v-6VJCBVOqnT7w_GiuT_iBJ'
Write-Host 'Sign in with the same email and password you use for the Model Hub.' -ForegroundColor Cyan
$email = Read-Host 'Email'
$sec = Read-Host 'Password' -AsSecureString
$pw = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
try {
  $body = @{ email = $email.Trim(); password = $pw } | ConvertTo-Json
  $r = Invoke-RestMethod -Method Post -Uri "$url/auth/v1/token?grant_type=password" -Headers @{ apikey = $key } -ContentType 'application/json' -Body $body
  @{ refresh_token = $r.refresh_token; email = $email.Trim() } | ConvertTo-Json | Set-Content (Join-Path $Here 'login.json')
  Write-Host 'Signed in. Reels will now attach to her posts by themselves.' -ForegroundColor Green
} catch {
  Write-Host 'That didn''t work. Check the email and password (the same ones as the Model Hub) and the internet, then try again.' -ForegroundColor Red
}
$pw = $null
Read-Host 'Press Enter to close'
