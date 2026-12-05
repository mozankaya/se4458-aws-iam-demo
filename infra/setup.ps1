# One-time setup of the IAM demo, run by a HUMAN (Emir), never by Claude Code.
# Steps: terraform plan + apply -> MFA device for admin-user -> two access keys
# per demo user -> AWS CLI profiles -> checks -> config.yaml check.
# Safe to run again: finished steps are skipped.
#
# Secrets never go into the repository:
#   - Emir's keys go straight into ~/.aws/credentials (aws configure set).
#   - Ozan's keys go into $HOME\iamdemo-ozan-profiles.ps1 (outside the repo,
#     not in OneDrive). Hand it to Ozan in person, then delete it.

$ErrorActionPreference = "Stop"
$env:AWS_PAGER = ""                      # no pager for aws output
Set-Location $PSScriptRoot               # the infra/ folder

$Region    = "eu-central-1"
$DemoUsers = @("ayse", "mehmet", "admin-user")
$OzanFile  = Join-Path $HOME "iamdemo-ozan-profiles.ps1"

function Step($text) { Write-Host "`n=== $text" -ForegroundColor Cyan }

# Run a native command and stop if it fails. Arguments are not echoed,
# because some of them are secrets.
function Run {
    $exe, $rest = $args
    & $exe @rest
    if ($LASTEXITCODE -ne 0) { throw "'$exe $($rest[0]) $($rest[1])' failed (exit code $LASTEXITCODE)" }
}

# --- 0. Tools and admin profile ---------------------------------------------------

Step "0. Checking tools"
if (-not (Get-Command terraform -ErrorAction SilentlyContinue)) {
    # winget puts Terraform here; PATH may not be refreshed yet in this window.
    $tf = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Hashicorp.Terraform*\terraform.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $tf) { throw "Terraform not found. Run: winget install Hashicorp.Terraform" }
    $env:Path = "$($tf.DirectoryName);$env:Path"
}
if (-not (Get-Command aws -ErrorAction SilentlyContinue)) {
    throw "AWS CLI not found. Run: winget install Amazon.AWSCLI  (then open a new window)"
}

$AdminProfile = Read-Host "Your admin AWS CLI profile (Enter = emir-admin)"
if (-not $AdminProfile) { $AdminProfile = "emir-admin" }
if ((Run aws configure list-profiles) -notcontains $AdminProfile) {
    throw "AWS CLI profile '$AdminProfile' not found. Create an admin IAM user's access key in the console, then run: aws configure --profile $AdminProfile"
}
$env:AWS_PROFILE = $AdminProfile
Run aws sts get-caller-identity --output table

# --- 1-2. Terraform ------------------------------------------------------------

Step "1. terraform init + plan"
Run terraform init -input=false
Run terraform plan -input=false -out demo.tfplan

Step "2. terraform apply"
$answer = Read-Host "Apply this plan? Type 'yes' to continue"
if ($answer -ne "yes") { Write-Host "Stopped. Nothing was applied."; exit 1 }
Run terraform apply -input=false demo.tfplan
Remove-Item demo.tfplan

# --- 3. MFA device for admin-user ------------------------------------------------

Step "3. MFA device for admin-user"
$existing = Run aws iam list-mfa-devices --user-name admin-user --query "MFADevices[].SerialNumber" --output text
if ($existing -and $existing.Trim()) {
    Write-Host "admin-user already has an MFA device: $existing (skipped)"
}
else {
    $account = Run aws sts get-caller-identity --query Account --output text
    $serial  = "arn:aws:iam::$($account.Trim()):mfa/admin-user"
    # A device left over from an earlier, unfinished run would block the name.
    $ErrorActionPreference = "Continue"
    & aws iam delete-virtual-mfa-device --serial-number $serial 2>$null | Out-Null
    $ErrorActionPreference = "Stop"

    $qr = Join-Path $env:TEMP "admin-user-mfa.png"
    Run aws iam create-virtual-mfa-device --virtual-mfa-device-name admin-user --bootstrap-method QRCodePNG --outfile $qr | Out-Null
    Start-Process $qr
    Write-Host "Scan the QR code with BOTH phones (Emir and Ozan), then close the image."
    $code1 = Read-Host "First 6-digit code"
    $code2 = Read-Host "NEXT code (wait until the app shows a new one)"
    Run aws iam enable-mfa-device --user-name admin-user --serial-number $serial --authentication-code1 $code1 --authentication-code2 $code2
    Remove-Item $qr                      # the QR code contains the MFA secret
    Write-Host "MFA enabled: $serial"
}

# --- 4-5. Access keys and profiles ---------------------------------------------------

Step "4. Two access keys per demo user (key 1: Emir, key 2: Ozan)"
$ozanLines = @()
foreach ($user in $DemoUsers) {
    $count = [int](Run aws iam list-access-keys --user-name $user --query "length(AccessKeyMetadata)" --output text)
    if ($count -gt 0) {
        Write-Host "$user already has $count access key(s): skipped. Secrets cannot be read again;"
        Write-Host "delete them (see README teardown) and run this script again if you need new ones."
        continue
    }
    $keys = 1..2 | ForEach-Object { (Run aws iam create-access-key --user-name $user --output json | Out-String | ConvertFrom-Json).AccessKey }

    # Key 1: Emir's own profile, written straight into ~/.aws/credentials.
    Run aws configure set aws_access_key_id $keys[0].AccessKeyId --profile $user
    Run aws configure set aws_secret_access_key $keys[0].SecretAccessKey --profile $user
    Run aws configure set region $Region --profile $user

    # Key 2: Ozan's profile, as commands he runs once on his machine.
    $ozanLines += "aws configure set aws_access_key_id $($keys[1].AccessKeyId) --profile $user"
    $ozanLines += "aws configure set aws_secret_access_key $($keys[1].SecretAccessKey) --profile $user"
    $ozanLines += "aws configure set region $Region --profile $user"
    Write-Host "$user`: 2 keys created, profile '$user' configured"
}

if ($ozanLines) {
    $header = @(
        "# AWS CLI profiles of the IAM demo users for Ozan. SECRET: never commit or send by chat/e-mail.",
        "# Run once:  powershell -ExecutionPolicy Bypass -File iamdemo-ozan-profiles.ps1   then DELETE this file."
    )
    Set-Content -Path $OzanFile -Value ($header + $ozanLines) -Encoding ASCII
    Write-Host "Ozan's keys: $OzanFile  (give it to him in person, then delete it)" -ForegroundColor Yellow
}

# --- 6. Checks ----------------------------------------------------------------

Step "5. Checks (new keys need a few seconds to work)"
Start-Sleep -Seconds 15
Remove-Item Env:AWS_PROFILE              # from now on only the demo profiles
foreach ($user in $DemoUsers) {
    Run aws sts get-caller-identity --profile $user --query Arn --output text
}

$roles = (Run terraform output -json roles) | Out-String | ConvertFrom-Json
Write-Host "ayse -> developer role (expected: allowed)"
Run aws sts assume-role --role-arn $roles.developer --role-session-name setup-check --profile ayse --query "AssumedRoleUser.Arn" --output text

Write-Host "mehmet -> admin role (expected: AccessDenied)"
$ErrorActionPreference = "Continue"
& aws sts assume-role --role-arn $roles.admin --role-session-name setup-check --profile mehmet 2>$null | Out-Null
$denied = $LASTEXITCODE -ne 0
$ErrorActionPreference = "Stop"
if ($denied) { Write-Host "AccessDenied, as expected" -ForegroundColor Green }
else { throw "mehmet could assume the admin role: check the group policies!" }

Step "6. config.yaml"
$config = Join-Path (Split-Path $PSScriptRoot) "config.yaml"
$text = Get-Content $config -Raw
if ($text -notmatch "iamdemo-[0-9a-f]{4}-dev" -or $text -notmatch "mfa/admin-user") {
    throw "config.yaml looks wrong: $config"
}
Write-Host "config.yaml OK: $config  (give it to Ozan, never commit it)" -ForegroundColor Green

Write-Host "`nSetup finished." -ForegroundColor Green
