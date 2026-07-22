[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('status', 'validate', 'init-chapter', 'context', 'gate')]
    [string]$Command = 'status',

    [string]$Root = (Get-Location).Path,
    [int]$Volume = 1,
    [int]$Chapter = 1,
    [string]$Out = ''
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$Root = (Resolve-Path -LiteralPath $Root).Path
$StateDir = Join-Path $Root '创作系统\state'
$script:Errors = New-Object System.Collections.Generic.List[string]
$script:Warnings = New-Object System.Collections.Generic.List[string]

function Add-Error([string]$Message) {
    $script:Errors.Add($Message) | Out-Null
}

function Add-Warning([string]$Message) {
    $script:Warnings.Add($Message) | Out-Null
}

function Has-Property($Object, [string]$Name) {
    return $null -ne $Object -and $Object.PSObject.Properties.Name -contains $Name
}

function Read-Json([string]$Path) {
    try {
        return Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    catch {
        Add-Error "JSON 无法解析：$Path — $($_.Exception.Message)"
        return $null
    }
}

function Get-RelativePath([string]$Path) {
    $full = [System.IO.Path]::GetFullPath($Path)
    if ($full.StartsWith($Root, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $full.Substring($Root.Length).TrimStart('\')
    }
    return $full
}

function Reset-Findings {
    $script:Errors.Clear()
    $script:Warnings.Clear()
}

function Test-Project([switch]$Silent) {
    Reset-Findings

    $requiredFiles = @(
        'AGENTS.md',
        '创作系统\项目总控.md',
        '创作系统\裁决记录.md',
        '创作系统\文风宪法.md',
        '创作系统\state\story-state.json',
        '创作系统\state\conflicts.json',
        '创作系统\state\characters.json',
        '创作系统\state\numbers.json',
        '创作系统\state\achievements.json',
        '创作系统\state\foreshadowing.json',
        '创作系统\state\timeline.json',
        '创作系统\模板\章纲模板.md',
        '创作系统\模板\正文模板.md',
        'plugins\webnovel-production\.codex-plugin\plugin.json'
    )

    $requiredDirs = @('世界观', '角色', '大纲', '章纲', '正文', '创作系统\索引')
    foreach ($relative in $requiredFiles) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $relative) -PathType Leaf)) {
            Add-Error "缺少必需文件：$relative"
        }
    }
    foreach ($relative in $requiredDirs) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $relative) -PathType Container)) {
            Add-Error "缺少必需目录：$relative"
        }
    }

    if (Test-Path -LiteralPath $StateDir) {
        Get-ChildItem -LiteralPath $StateDir -File -Filter '*.json' | ForEach-Object {
            $json = Read-Json $_.FullName
            if ($null -ne $json -and (-not (Has-Property $json 'schema_version'))) {
                Add-Error "状态文件缺少 schema_version：$(Get-RelativePath $_.FullName)"
            }
        }
    }

    $storyPath = Join-Path $StateDir 'story-state.json'
    $conflictPath = Join-Path $StateDir 'conflicts.json'
    $achievementPath = Join-Path $StateDir 'achievements.json'
    $numbersPath = Join-Path $StateDir 'numbers.json'

    $story = if (Test-Path -LiteralPath $storyPath) { Read-Json $storyPath } else { $null }
    $conflicts = if (Test-Path -LiteralPath $conflictPath) { Read-Json $conflictPath } else { $null }
    $achievements = if (Test-Path -LiteralPath $achievementPath) { Read-Json $achievementPath } else { $null }
    $numbers = if (Test-Path -LiteralPath $numbersPath) { Read-Json $numbersPath } else { $null }

    if ($null -ne $achievements) {
        $quota = ($achievements.allocation | Measure-Object -Property quota -Sum).Sum
        if ([int]$quota -ne [int]$achievements.total_target) {
            Add-Error "成就配额合计为 $quota，但目标为 $($achievements.total_target)。"
        }
    }

    if ($null -ne $numbers) {
        if (@($numbers.volume_budget_baseline).Count -ne 10) {
            Add-Error '体量基线必须包含 10 卷。'
        }
        $wordTotal = ($numbers.volume_budget_baseline | Measure-Object -Property words_wan -Sum).Sum
        $chapterTotal = ($numbers.volume_budget_baseline | Measure-Object -Property chapters -Sum).Sum
        if ([int]$wordTotal -ne [int]$numbers.baseline_total.words_wan) {
            Add-Error "各卷字数基线合计 $wordTotal 万，与总计 $($numbers.baseline_total.words_wan) 万不符。"
        }
        if ([int]$chapterTotal -ne [int]$numbers.baseline_total.chapters) {
            Add-Error "各卷章节基线合计 $chapterTotal，与总计 $($numbers.baseline_total.chapters) 不符。"
        }
    }

    if ($null -ne $story -and $null -ne $conflicts) {
        $openBlocking = @($conflicts.conflicts | Where-Object { $_.status -eq 'open' -and $_.severity -eq 'blocking' } | ForEach-Object { $_.id })
        foreach ($id in @($story.open_blocking_conflicts)) {
            if ($id -notin $openBlocking) {
                Add-Error "story-state.json 引用了不存在或非 open/blocking 的冲突：$id"
            }
        }
        foreach ($id in $openBlocking) {
            if ($id -notin @($story.open_blocking_conflicts)) {
                Add-Warning "open/blocking 冲突未登记到 story-state.json：$id"
            }
        }
    }

    if ($null -ne $conflicts) {
        $duplicateConflictIds = $conflicts.conflicts | Group-Object id | Where-Object Count -gt 1
        foreach ($group in $duplicateConflictIds) {
            Add-Error "重复冲突 ID：$($group.Name)"
        }
        foreach ($conflict in $conflicts.conflicts | Where-Object status -eq 'open') {
            Add-Warning "$($conflict.id) 仍未裁决：$($conflict.subject)"
        }
    }

    if (-not $Silent) {
        Write-Host "结构校验：$($requiredFiles.Count) 个必需文件，$($requiredDirs.Count) 个必需目录"
        foreach ($warning in $script:Warnings) { Write-Host "WARN  $warning" -ForegroundColor Yellow }
        foreach ($error in $script:Errors) { Write-Host "ERROR $error" -ForegroundColor Red }
        if ($script:Errors.Count -eq 0) {
            Write-Host "PASS  项目结构与状态台账有效（$($script:Warnings.Count) 个待处理警告）。" -ForegroundColor Green
        }
    }

    return $script:Errors.Count -eq 0
}

function Test-ConflictApplies($Conflict, [int]$TargetVolume, [int]$TargetChapter) {
    if (-not (Has-Property $Conflict 'scope')) { return $true }
    $scope = $Conflict.scope
    if (Has-Property $scope 'volume') {
        if ([int]$scope.volume -ne $TargetVolume) { return $false }
    }
    if (Has-Property $scope 'from_chapter') {
        if ($TargetChapter -lt [int]$scope.from_chapter) { return $false }
    }
    if (Has-Property $scope 'to_chapter') {
        if ($TargetChapter -gt [int]$scope.to_chapter) { return $false }
    }
    return $true
}

function Show-Status {
    $story = Read-Json (Join-Path $StateDir 'story-state.json')
    $conflicts = Read-Json (Join-Path $StateDir 'conflicts.json')
    if ($null -eq $story -or $null -eq $conflicts) { exit 1 }

    $markdownFiles = @(Get-ChildItem -LiteralPath $Root -Recurse -File -Filter '*.md')
    $manuscripts = @(Get-ChildItem -LiteralPath (Join-Path $Root '正文') -Recurse -File -Filter '*.md')
    $briefs = @(Get-ChildItem -LiteralPath (Join-Path $Root '章纲') -Recurse -File -Filter '*.md')
    $open = @($conflicts.conflicts | Where-Object status -eq 'open')
    $blocking = @($open | Where-Object severity -eq 'blocking')

    Write-Host "项目：$($story.project.working_title)"
    Write-Host "阶段：$($story.current.phase)"
    Write-Host "当前：卷 $($story.current.volume)，下一章 $($story.current.next_chapter)，最后 canon 章 $($story.current.last_canon_chapter)"
    Write-Host "文件：$($markdownFiles.Count) 个 Markdown；$($briefs.Count) 个标准章纲；$($manuscripts.Count) 个正文文件"
    Write-Host "冲突：$($open.Count) 个 open，其中 $($blocking.Count) 个 blocking"
    foreach ($item in $open) {
        Write-Host "  $($item.id) [$($item.severity)] $($item.subject)"
    }
}

function Initialize-Chapter {
    $volume2 = '{0:D2}' -f $Volume
    $chapter4 = '{0:D4}' -f $Chapter
    $briefDir = Join-Path $Root "章纲\卷$volume2"
    $draftDir = Join-Path $Root "正文\卷$volume2"
    $briefPath = Join-Path $briefDir "第$chapter4`章.md"
    $draftPath = Join-Path $draftDir "第$chapter4`章.md"
    $briefTemplate = Join-Path $Root '创作系统\模板\章纲模板.md'
    $draftTemplate = Join-Path $Root '创作系统\模板\正文模板.md'

    New-Item -ItemType Directory -Force -Path $briefDir, $draftDir | Out-Null
    $created = New-Object System.Collections.Generic.List[string]

    if (-not (Test-Path -LiteralPath $briefPath)) {
        $content = Get-Content -LiteralPath $briefTemplate -Raw -Encoding UTF8
        $content = $content.Replace('{{volume}}', [string]$Volume).Replace('{{chapter}}', [string]$Chapter).Replace('{{volume2}}', $volume2).Replace('{{chapter4}}', $chapter4)
        Set-Content -LiteralPath $briefPath -Value $content -Encoding UTF8
        $created.Add((Get-RelativePath $briefPath)) | Out-Null
    }
    else {
        Add-Warning "已存在，未覆盖：$(Get-RelativePath $briefPath)"
    }

    if (-not (Test-Path -LiteralPath $draftPath)) {
        $content = Get-Content -LiteralPath $draftTemplate -Raw -Encoding UTF8
        $content = $content.Replace('{{volume}}', [string]$Volume).Replace('{{chapter}}', [string]$Chapter).Replace('{{volume2}}', $volume2).Replace('{{chapter4}}', $chapter4)
        Set-Content -LiteralPath $draftPath -Value $content -Encoding UTF8
        $created.Add((Get-RelativePath $draftPath)) | Out-Null
    }
    else {
        Add-Warning "已存在，未覆盖：$(Get-RelativePath $draftPath)"
    }

    foreach ($path in $created) { Write-Host "CREATED $path" -ForegroundColor Green }
    foreach ($warning in $script:Warnings) { Write-Host "WARN    $warning" -ForegroundColor Yellow }
}

function Add-ContextSection([System.Text.StringBuilder]$Builder, [string]$Title, [string]$Path, [string]$Content = '') {
    [void]$Builder.AppendLine("## $Title")
    [void]$Builder.AppendLine()
    if ($Path) {
        [void]$Builder.AppendLine("来源：$(Get-RelativePath $Path)")
        [void]$Builder.AppendLine()
    }
    if (-not $Content -and $Path -and (Test-Path -LiteralPath $Path)) {
        $Content = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    }
    [void]$Builder.AppendLine($Content.Trim())
    [void]$Builder.AppendLine()
}

function Build-Context {
    if (-not (Test-Project -Silent)) {
        foreach ($error in $script:Errors) { Write-Host "ERROR $error" -ForegroundColor Red }
        exit 1
    }

    $volume2 = '{0:D2}' -f $Volume
    $chapter4 = '{0:D4}' -f $Chapter
    $builder = New-Object System.Text.StringBuilder
    [void]$builder.AppendLine("# 卷 $Volume 第 $Chapter 章上下文包")
    [void]$builder.AppendLine()
    [void]$builder.AppendLine("生成时间：$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')")
    [void]$builder.AppendLine('用途：写作临时上下文；不是新的事实源。冲突时回到原始来源与裁决记录。')
    [void]$builder.AppendLine()

    $common = @(
        @('项目总控', '创作系统\项目总控.md'),
        @('文风宪法', '创作系统\文风宪法.md'),
        @('有效裁决', '创作系统\裁决记录.md'),
        @('当前运行状态', '创作系统\state\story-state.json'),
        @('覆盖本章的冲突与风险', '创作系统\state\conflicts.json'),
        @('世界观速查', '创作系统\索引\世界观速查.md'),
        @('角色速查', '创作系统\索引\角色速查.md'),
        @('全书路线速查', '创作系统\索引\全书路线速查.md'),
        @('伏笔台账', '创作系统\state\foreshadowing.json'),
        @('成就台账', '创作系统\state\achievements.json')
    )
    foreach ($item in $common) {
        $path = Join-Path $Root $item[1]
        Add-ContextSection $builder $item[0] $path
    }

    $volumeOutlineDir = Join-Path $Root '大纲\卷详细设计'
    $volumeOutline = Get-ChildItem -LiteralPath $volumeOutlineDir -File | Where-Object { $_.Name -like "卷$Volume-*" } | Select-Object -First 1
    if ($null -ne $volumeOutline) {
        Add-ContextSection $builder '本卷设计' $volumeOutline.FullName
    }

    if ($Volume -eq 1) {
        $fineOutline = Join-Path $Root '大纲\卷1细纲.md'
        $fineText = Get-Content -LiteralPath $fineOutline -Raw -Encoding UTF8
        $escapedChapter = [regex]::Escape([string]$Chapter)
        $match = [regex]::Match($fineText, "(?ms)^####\s+第\s*$escapedChapter\s*章\b.*?(?=^####\s+第\s*\d+\s*章\b|\z)")
        if ($match.Success) {
            Add-ContextSection $builder '旧细纲中的本章片段' $fineOutline $match.Value
        }
        else {
            Add-Warning "卷 1 旧细纲中未找到第 $Chapter 章的独立片段。"
        }
    }

    $briefPath = Join-Path $Root "章纲\卷$volume2\第$chapter4`章.md"
    if (Test-Path -LiteralPath $briefPath) {
        Add-ContextSection $builder '当前标准章纲' $briefPath
    }
    else {
        Add-Warning "尚无标准章纲：$(Get-RelativePath $briefPath)"
    }

    $recapDir = Join-Path $Root "创作系统\回顾\卷$volume2"
    if (Test-Path -LiteralPath $recapDir) {
        Get-ChildItem -LiteralPath $recapDir -File -Filter '*.md' |
            Sort-Object Name -Descending |
            Select-Object -First 3 |
            Sort-Object Name |
            ForEach-Object { Add-ContextSection $builder '最近章节回顾' $_.FullName }
    }

    if (-not $Out) {
        $Out = Join-Path $Root "创作系统\上下文包\卷$volume2-第$chapter4`章.md"
    }
    $outParent = Split-Path -Parent $Out
    New-Item -ItemType Directory -Force -Path $outParent | Out-Null
    Set-Content -LiteralPath $Out -Value $builder.ToString() -Encoding UTF8

    Write-Host "CREATED $(Get-RelativePath $Out)" -ForegroundColor Green
    Write-Host "SIZE    $($builder.Length) characters"
    foreach ($warning in $script:Warnings) { Write-Host "WARN    $warning" -ForegroundColor Yellow }
}

function Test-ChapterGate {
    $projectValid = Test-Project -Silent
    $volume2 = '{0:D2}' -f $Volume
    $chapter4 = '{0:D4}' -f $Chapter
    $briefPath = Join-Path $Root "章纲\卷$volume2\第$chapter4`章.md"
    $draftPath = Join-Path $Root "正文\卷$volume2\第$chapter4`章.md"
    $conflicts = Read-Json (Join-Path $StateDir 'conflicts.json')

    if ($null -ne $conflicts) {
        foreach ($conflict in $conflicts.conflicts | Where-Object { $_.status -eq 'open' -and $_.severity -eq 'blocking' }) {
            if (Test-ConflictApplies $conflict $Volume $Chapter) {
                Add-Error "$($conflict.id) 阻断本章：$($conflict.subject)"
            }
        }
    }

    if (-not (Test-Path -LiteralPath $briefPath)) {
        Add-Error "缺少章纲：$(Get-RelativePath $briefPath)"
    }
    else {
        $brief = Get-Content -LiteralPath $briefPath -Raw -Encoding UTF8
        if ($brief -notmatch '(?m)^status:\s*approved\s*$') {
            Add-Error '章纲 YAML 状态不是 approved。'
        }
        if ($brief -match '(?m)^- 批准状态:\s*(pending|$)') {
            Add-Error '章纲尚无人类批准记录。'
        }
    }

    if (-not (Test-Path -LiteralPath $draftPath)) {
        Add-Error "缺少正文：$(Get-RelativePath $draftPath)"
    }
    else {
        $draft = Get-Content -LiteralPath $draftPath -Raw -Encoding UTF8
        if ($draft -notmatch '(?m)^status:\s*(audited|accepted)\s*$') {
            Add-Error '正文状态必须为 audited 或 accepted 才能通过封版前门禁。'
        }
        if ($draft -match '\[在此写正文\]|\{\{[^}]+\}\}') {
            Add-Error '正文仍包含模板占位符。'
        }
        $cjkCount = [regex]::Matches($draft, '[\u4e00-\u9fff]').Count
        if ($cjkCount -lt 2500) {
            Add-Error "正文仅约 $cjkCount 个中文字符，低于 2500 字硬下限。"
        }
        elseif ($cjkCount -lt 3500 -or $cjkCount -gt 4800) {
            Add-Warning "正文约 $cjkCount 个中文字符，偏离当前 4000 字目标。"
        }

        $styleMarkers = @('综上所述', '值得注意的是', '命运的齿轮', '空气仿佛凝固', '嘴角勾起一抹')
        foreach ($marker in $styleMarkers) {
            $count = ([regex]::Matches($draft, [regex]::Escape($marker))).Count
            if ($count -gt 0) { Add-Warning "检测到通用表达“$marker” $count 次，请人工确认。" }
        }
    }

    foreach ($warning in $script:Warnings) { Write-Host "WARN  $warning" -ForegroundColor Yellow }
    foreach ($error in $script:Errors) { Write-Host "ERROR $error" -ForegroundColor Red }
    if ($projectValid -and $script:Errors.Count -eq 0) {
        Write-Host "PASS  卷 $Volume 第 $Chapter 章通过确定性门禁；仍需人工连续性审读与接受。" -ForegroundColor Green
        return $true
    }
    Write-Host "FAIL  卷 $Volume 第 $Chapter 章未通过门禁。" -ForegroundColor Red
    return $false
}

switch ($Command) {
    'status' {
        Show-Status
    }
    'validate' {
        if (-not (Test-Project)) { exit 1 }
    }
    'init-chapter' {
        Initialize-Chapter
    }
    'context' {
        Build-Context
    }
    'gate' {
        if (-not (Test-ChapterGate)) { exit 1 }
    }
}
