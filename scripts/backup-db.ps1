<#
.SYNOPSIS
  Free backup of the PFMS database with pg_dump, run from a developer machine with Docker.

.DESCRIPTION
  Reads the database URL from an env file kept OUTSIDE the repository (one line:
  PFMS_DATABASE_URL=<External Database URL>), so the password never appears on the command line
  or in shell history. Writes a compressed custom-format dump (pg_restore can read it) to -OutDir.
  Uses the same PostgreSQL 16 image as compose.yaml, so pg_dump matches the server's major version.

.EXAMPLE
  ./scripts/backup-db.ps1 -EnvFile $HOME/pfms-backup.env -OutDir $HOME/pfms-backups

.EXAMPLE
  # Restore a dump into an EMPTY database (for example a recreated pfms-db). Never into one with data.
  ./scripts/backup-db.ps1 -EnvFile $HOME/pfms-new-db.env -RestoreFrom $HOME/pfms-backups/pfms-20261216-120000Z.dump
#>
param(
  [Parameter(Mandatory)] [string] $EnvFile,
  [string] $OutDir = (Join-Path $HOME "pfms-backups"),
  [string] $Network,     # optional docker network, e.g. the Compose network for a local test
  [string] $RestoreFrom  # a .dump file: restore it instead of taking a backup
)
$ErrorActionPreference = "Stop"
$image = "postgres:16.16@sha256:ce81150802644ddfac1db4da9e63be6f2a3818aa6ee98a7a28838aeea65dc37a"

$EnvFile = (Resolve-Path $EnvFile).Path
$scripts = $PSScriptRoot

function Invoke-DbDump([string] $Mode, [string] $Dir, [string] $File) {
  $dockerArgs = @("run", "--rm", "--env-file", $EnvFile, "-v", "${Dir}:/backup", "-v", "${scripts}:/scripts:ro")
  if ($Network) { $dockerArgs += @("--network", $Network) }
  $dockerArgs += @($image, "sh", "/scripts/db-dump.sh", $Mode, $File)
  & docker @dockerArgs | Out-Host  # keep docker output out of the return value
  return $LASTEXITCODE
}

if ($RestoreFrom) {
  $dump = Get-Item (Resolve-Path $RestoreFrom)
  $code = Invoke-DbDump "restore" $dump.DirectoryName $dump.Name
  if ($code -ne 0) { throw "Restore failed (exit $code)." }
  Write-Host "Restored $($dump.FullName)"
  return
}

New-Item -ItemType Directory -Force $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
$name = "pfms-$((Get-Date).ToUniversalTime().ToString('yyyyMMdd-HHmmss'))Z.dump"
$code = Invoke-DbDump "backup" $OutDir $name
if ($code -ne 0) { throw "pg_dump failed (exit $code); no backup written." }
$file = Join-Path $OutDir $name
Write-Host "Backup written and verified readable: $file ($((Get-Item $file).Length) bytes)"
