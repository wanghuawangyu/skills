<#
.SYNOPSIS
    为当前技能仓库中的每个技能目录在 ~/.agents/skills 下创建目录链接。

.DESCRIPTION
    扫描脚本所在目录（或 -SourceDir 指定目录）下所有不以 "." 开头且包含 SKILL.md 的顶级目录。
    对每个技能目录，在目标目录（默认 ~/.agents/skills）下创建同名 Junction（非 Windows 使用符号链接）。
    - 目标不存在：创建链接。
    - 目标已是正确的链接：跳过。
    - 目标是指向其他位置的链接：删除链接后重新创建。
    - 目标是普通文件夹：递归删除该文件夹后，从源目录重新创建链接。

.PARAMETER SourceDir
    技能仓库目录，默认为脚本所在目录。

.PARAMETER TargetDir
    链接输出目录，默认为 ~/.agents/skills。
#>
[CmdletBinding()]
param(
    [string]$SourceDir = $PSScriptRoot,
    [string]$TargetDir = (Join-Path $HOME '.agents\skills')
)

$ErrorActionPreference = 'Stop'

$sourceRoot = (Resolve-Path -LiteralPath $SourceDir).Path.TrimEnd('\', '/')
$targetRoot = [System.IO.Path]::GetFullPath($TargetDir).TrimEnd('\', '/')

if ($sourceRoot -ieq $targetRoot) {
    throw '源目录与目标目录不能相同。'
}

if (-not (Test-Path -LiteralPath $targetRoot -PathType Container)) {
    New-Item -ItemType Directory -Path $targetRoot -Force | Out-Null
}

function Test-IsLink {
    param([System.IO.FileSystemInfo]$Item)
    return ($Item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0
}

function Test-SamePath {
    param([string]$Left, [string]$Right)
    if ([string]::IsNullOrWhiteSpace($Left) -or [string]::IsNullOrWhiteSpace($Right)) {
        return $false
    }
    try {
        $leftFull = [System.IO.Path]::GetFullPath($Left).TrimEnd('\', '/')
        $rightFull = [System.IO.Path]::GetFullPath($Right).TrimEnd('\', '/')
        return $leftFull -ieq $rightFull
    }
    catch {
        return $false
    }
}

function Remove-LinkOnly {
    param([string]$Path)
    # 删除符号链接/Junction 本身，不递归，避免误删链接指向的真实目录内容
    [System.IO.Directory]::Delete($Path, $false)
}

function New-DirectoryLink {
    param([string]$Path, [string]$Target)
    if ($env:OS -eq 'Windows_NT') {
        New-Item -ItemType Junction -Path $Path -Target $Target | Out-Null
    }
    else {
        New-Item -ItemType SymbolicLink -Path $Path -Target $Target | Out-Null
    }
}

function Get-LinkTargetFullPath {
    param([System.IO.FileSystemInfo]$Item)
    $rawTarget = @($Item.Target)
    if ($rawTarget.Count -eq 0 -or [string]::IsNullOrWhiteSpace($rawTarget[0])) {
        return $null
    }
    $t = $rawTarget[0]
    if (-not [System.IO.Path]::IsPathRooted($t)) {
        $t = Join-Path $Item.Parent.FullName $t
    }
    return [System.IO.Path]::GetFullPath($t).TrimEnd('\', '/')
}

$linked = 0
$relinked = 0
$unchanged = 0
$failures = [System.Collections.Generic.List[string]]::new()

$skillDirs = Get-ChildItem -LiteralPath $sourceRoot -Directory -Force |
    Where-Object { -not $_.Name.StartsWith('.') } |
    Sort-Object Name

foreach ($dir in $skillDirs) {
    if (-not (Test-Path -LiteralPath (Join-Path $dir.FullName 'SKILL.md') -PathType Leaf)) {
        Write-Host "[SKIP] $($dir.Name)（不含 SKILL.md，不是技能目录）"
        continue
    }

    $src = $dir.FullName
    $dest = Join-Path $targetRoot $dir.Name

    try {
        if (Test-Path -LiteralPath $dest) {
            $existing = Get-Item -LiteralPath $dest -Force

            if (Test-IsLink -Item $existing) {
                $currentTarget = Get-LinkTargetFullPath -Item $existing
                if (Test-SamePath -Left $currentTarget -Right $src) {
                    Write-Host "[OK]   $($dir.Name) -> 已存在正确链接"
                    $unchanged++
                    continue
                }

                Remove-LinkOnly -Path $dest
                New-DirectoryLink -Path $dest -Target $src
                Write-Host "[LINK] $($dir.Name) -> 已重建为指向源目录的链接"
                $relinked++
                continue
            }

            if ($existing.PSIsContainer) {
                Remove-Item -LiteralPath $dest -Recurse -Force
                New-DirectoryLink -Path $dest -Target $src
                Write-Host "[LINK] $($dir.Name) -> 已删除原文件夹并创建链接"
                $relinked++
                continue
            }

            throw "目标位置存在非目录文件：$dest"
        }

        New-DirectoryLink -Path $dest -Target $src
        Write-Host "[LINK] $($dir.Name) -> 新创建链接"
        $linked++
    }
    catch {
        $failures.Add("$($dir.Name): $($_.Exception.Message)")
        Write-Warning "[FAIL] $($dir.Name): $($_.Exception.Message)"
    }
}

Write-Host ''
Write-Host "源目录：$sourceRoot"
Write-Host "目标目录：$targetRoot"
Write-Host "完成：新建 $linked，覆盖/重建 $relinked，保持 $unchanged，失败 $($failures.Count)"

if ($failures.Count -gt 0) {
    exit 1
}