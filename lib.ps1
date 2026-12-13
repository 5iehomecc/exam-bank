# 试卷题库 · 索引核心逻辑（PowerShell 版，5.1 兼容）
# 被 build-index.ps1 与 serve.ps1 共用。

$script:QBAppDir = $PSScriptRoot

function Get-QBVersion {
    $p = Join-Path $PSScriptRoot 'VERSION'
    if (Test-Path -LiteralPath $p) {
        $v = ([IO.File]::ReadAllText($p, (New-Object Text.UTF8Encoding($false)))).Trim()
        if ($v) { return $v }
    }
    return '0.0.0'
}

function ConvertTo-QBPlainString {
    param([string]$Text)
    if ($null -eq $Text) { return '' }
    return $Text
}

function Unquote-QBValue {
    param([string]$Value)
    $s = $Value.Trim()
    if ($s.Length -ge 2) {
        $first = $s.Substring(0, 1); $last = $s.Substring($s.Length - 1, 1)
        if ($first -eq $last -and ($first -eq '"' -or $first -eq "'")) {
            return $s.Substring(1, $s.Length - 2)
        }
    }
    return $s
}

function Split-QBInlineList {
    param([string]$Inner)
    $out = New-Object System.Collections.ArrayList
    $buf = ''
    $quote = $null
    foreach ($ch in $Inner.ToCharArray()) {
        if ($quote) {
            $buf += $ch
            if ($ch -eq $quote) { $quote = $null }
        } elseif ($ch -eq '"' -or $ch -eq "'") {
            $quote = $ch
            $buf += $ch
        } elseif ($ch -eq ',') {
            [void]$out.Add($buf)
            $buf = ''
        } else {
            $buf += $ch
        }
    }
    [void]$out.Add($buf)
    return $out.ToArray()
}

function ConvertFrom-QBYamlLite {
    param([string]$Block)
    $data = @{}
    $cur = $null
    foreach ($raw in ($Block -split "`n")) {
        if (-not $raw.Trim()) { continue }
        if ($raw.TrimStart().StartsWith('#')) { continue }
        $line = $raw.TrimEnd()

        $itemMatch = [regex]::Match($line, '^\s*-\s+(.*)$')
        if ($itemMatch.Success -and $cur) {
            $val = Unquote-QBValue $itemMatch.Groups[1].Value.Trim()
            $existing = $data[$cur]
            if ($null -eq $existing) { $existing = @() }
            if ($existing -is [array]) {
                $data[$cur] = @($existing) + @($val)
            } else {
                $data[$cur] = @($val)
            }
            continue
        }

        $kv = [regex]::Match($line, '^([A-Za-z_][\w\-]*)\s*:\s*(.*)$')
        if (-not $kv.Success) { continue }
        $key = $kv.Groups[1].Value
        $val = $kv.Groups[2].Value.Trim()
        $cur = $key
        if ($val -eq '') {
            $data[$key] = @()
        } elseif ($val.StartsWith('[') -and $val.EndsWith(']')) {
            $inner = $val.Substring(1, $val.Length - 2).Trim()
            $list = @()
            foreach ($piece in (Split-QBInlineList $inner)) {
                if ($piece.Trim()) { $list += (Unquote-QBValue $piece.Trim()) }
            }
            $data[$key] = $list
        } else {
            $data[$key] = (Unquote-QBValue $val)
        }
    }
    return $data
}

function Split-QBFrontmatter {
    param([string]$Text)
    $t = $Text
    if ($t.Length -gt 0 -and [int]$t[0] -eq 0xFEFF) { $t = $t.Substring(1) }
    $t = $t.Replace("`r`n", "`n").Replace("`r", "`n")
    $m = [regex]::Match($t, '^---\n(.*?)\n---\n?', [Text.RegularExpressions.RegexOptions]::Singleline)
    if (-not $m.Success) { return @{ Yaml = $null; Body = $t } }
    return @{ Yaml = ($m.Groups[1].Value); Body = $t.Substring($m.Index + $m.Length) }
}

function Get-QBList {
    param($Value)
    if ($null -eq $Value) { return @() }
    if ($Value -is [array]) { return @($Value | Where-Object { $_ -ne '' -and $null -ne $_ }) }
    $s = [string]$Value
    if ($s.Trim()) { return @($s.Trim()) }
    return @()
}

function Convert-QBEntities {
    param([string]$s)
    if ($null -eq $s) { return '' }
    $s = [regex]::Replace($s, '&#x27;|&#39;', "'")
    $s = [regex]::Replace($s, '&lt;', '<')
    $s = [regex]::Replace($s, '&gt;', '>')
    $s = [regex]::Replace($s, '&nbsp;', ' ')
    $s = [regex]::Replace($s, '&amp;', '&')
    return $s
}

function Remove-QBTableMarks {
    param([string]$s)
    if ($null -eq $s) { return '' }
    $s = [regex]::Replace($s, '(?m)^\s*\|?[\s:|-]+\|[\s:|-]*\s*$', ' ')
    $s = $s.Replace('|', ' ')
    return $s
}

function Get-QBPlainText {
    param([string]$Md)
    $s = $Md
    $s = [regex]::Replace($s, '!\[[^\]]*\]\([^)]*\)', ' ')
    $s = [regex]::Replace($s, '\[\[([^\]|]+)(?:\|([^\]]+))?\]\]', {
        param($m)
        if ($m.Groups[2].Success -and $m.Groups[2].Value) { return $m.Groups[2].Value }
        return $m.Groups[1].Value
    })
    $s = [regex]::Replace($s, '\[([^\]]*)\]\([^)]*\)', '$1')
    $s = Convert-QBEntities $s
    # 表格分隔行整行判掉（不含数学内容，先做不影响公式段）
    $s = [regex]::Replace($s, '(?m)^\s*\|?[\s:|-]+\|[\s:|-]*\s*$', ' ')
    # 按行内 / 显示公式分段：数学段原样保留 > < _ | 及 LaTeX 源码，只解转义下划线；
    # 正文段才做 markdown 标记清洗，避免把不等式 a>b、绝对值 |a|、下标 P_{1} 清成空格。
    $parts = [regex]::Split($s, '(\$\$[^$]+\$\$|\$[^$]+\$)')
    $kept = New-Object System.Collections.ArrayList
    foreach ($p in $parts) {
        if ($null -eq $p) { continue }
        $isMath = $p.Length -gt 1 -and $p.StartsWith('$') -and $p.EndsWith('$')
        if ($isMath) {
            $q = $p
            if ($q.StartsWith('$$')) { $q = $q.Substring(2, $q.Length - 4) } else { $q = $q.Substring(1, $q.Length - 2) }
            [void]$kept.Add($q.Replace('\_', '_'))
            continue
        }
        $q = $p
        $q = $q.Replace('|', ' ')
        $q = [regex]::Replace($q, '(?m)^>\s*\[![^\]]*\][-+]?\s*', ' ')
        $q = [regex]::Replace($q, '(?m)^>\s?', ' ')
        $q = [regex]::Replace($q, '[#*_`>]', ' ')
        [void]$kept.Add($q)
    }
    $s = ($kept -join '')
    $s = [regex]::Replace($s, '\s+', ' ')
    return $s.Trim()
}

function Get-QBStemMarkdown {
    param([string]$Md, [int]$Limit = 230)
    $s = $Md
    $s = [regex]::Replace($s, '!\[[^\]]*\]\([^)]*\)', ' ')
    $s = [regex]::Replace($s, '\[\[([^\]|]+)(?:\|([^\]]+))?\]\]', {
        param($m)
        if ($m.Groups[2].Success -and $m.Groups[2].Value) { return $m.Groups[2].Value }
        return $m.Groups[1].Value
    })
    $s = [regex]::Replace($s, '\[([^\]]*)\]\([^)]*\)', '$1')

    # 按行内公式 $...$ 分段：数学段原样保留定界符 |、转义下划线 \_ 与 LaTeX 源码，
    # 避免被表格竖线清洗 / 下划线归一误伤；仅正文段做 markdown 清洗。
    $parts = [regex]::Split($s, '(\$[^$]*\$)')
    $kept = New-Object System.Collections.ArrayList
    foreach ($p in $parts) {
        if ($null -eq $p) { continue }
        $isMath = $p.Length -gt 1 -and $p.StartsWith('$') -and $p.EndsWith('$')
        if ($isMath) {
            [void]$kept.Add($p)
            continue
        }
        $q = $p
        $q = $q.Replace('\_', '_')
        $q = Remove-QBTableMarks $q
        $q = Convert-QBEntities $q
        $q = [regex]::Replace($q, '(?m)^>\s*\[![^\]]*\][-+]?\s*', ' ')
        $q = [regex]::Replace($q, '(?m)^>\s?', ' ')
        [void]$kept.Add($q)
    }
    $s = ($kept -join '')
    $s = [regex]::Replace($s, '\s+', ' ').Trim()
    if ($s.Length -gt $Limit) {
        $s = $s.Substring(0, $Limit)
        # 若截断点落在某个未闭合公式内部（花括号不配平 / 落在 _ ^ \ 上 / 下标上标后缺内容），
        # 回退到该残缺公式之前，避免 MathJax 解析残缺 LaTeX 报错；闭括号之后的正文不动。
        $lastDollar = $s.LastIndexOf('$')
        if ($lastDollar -ge 0) {
            $before = $s.Substring(0, $lastDollar)
            $openCount = ([regex]::Matches($before, '(?<!\\)\$')).Count
            if ($openCount % 2 -eq 0) {
                $tail = $s.Substring($lastDollar + 1)
                $ob = ([regex]::Matches($tail, '\{')).Count
                $cb = ([regex]::Matches($tail, '\}')).Count
                $incomplete = ($ob -ne $cb) -or ($tail -match '[\\_^]$') -or ($tail -match '[_^](?![{A-Za-z0-9\\])')
                if ($incomplete) { $s = $s.Substring(0, $lastDollar).TrimEnd() }
            }
        }
        $dollars = ([regex]::Matches($s, '(?<!\\)\$')).Count
        if ($dollars % 2 -ne 0) { $s += '$' }
    }
    return $s
}

function Get-QBSubject {
    param([string]$DocId, [string]$Paper, $Tags, [string]$Category)
    $subjectNames = @('数学', '物理', '化学', '生物', '英语', '语文', '历史', '地理', '道法', '几何')
    $byPrefix = @{ MAT = '数学'; GEO = '几何'; PHY = '物理'; CHE = '化学'; BIO = '生物'
                   ENG = '英语'; CHI = '语文'; HIS = '历史'; GEOG = '地理'; POL = '道法' }
    foreach ($name in $subjectNames) {
        if ($Category -and $Category.EndsWith($name)) { return $name }
    }
    $m = [regex]::Match([string]$DocId, '^([A-Za-z]{2,4})-')
    if ($m.Success) {
        $code = $m.Groups[1].Value.ToUpper()
        if ($byPrefix.ContainsKey($code)) { return $byPrefix[$code] }
    }
    foreach ($name in $subjectNames) {
        if ($Paper -and $Paper.Contains($name)) { return $name }
    }
    foreach ($t in $Tags) {
        foreach ($name in $subjectNames) {
            if ($t.EndsWith($name)) { return $name }
        }
    }
    return '其他'
}

function Get-QBGrade {
    param([string]$Paper, $Tags, [string]$DocId)
    $volumeLabel = @{ '上' = '上册'; '下' = '下册'; '全' = '全一册' }
    $tag0 = ''
    if ($Tags -and $Tags.Count -gt 0) { $tag0 = [string]$Tags[0] }
    $m = [regex]::Match($tag0, '([七八九])([上下全])')
    if (-not $m.Success) { $m = [regex]::Match([string]$Paper, '^([七八九])([上下全])') }
    if (-not $m.Success) { $m = [regex]::Match([string]$Paper, '([七八九])([上下全])') }
    if (-not $m.Success) {
        $mid = [regex]::Match([string]$DocId, '^[A-Za-z]{2,4}-([789])-')
        if ($mid.Success) {
            $gmap = @{ '7' = '七'; '8' = '八'; '9' = '九' }
            return @{ Grade = ($gmap[$mid.Groups[1].Value] + '年级'); Volume = ''; GradeTag = '' }
        }
        return @{ Grade = '其他'; Volume = ''; GradeTag = '' }
    }
    $g = $m.Groups[1].Value
    $v = $m.Groups[2].Value
    $vol = ''
    if ($volumeLabel.ContainsKey($v)) { $vol = $volumeLabel[$v] }
    return @{ Grade = ($g + '年级'); Volume = $vol; GradeTag = ($g + $v) }
}

function Get-QBType {
    param([string]$Body)
    if ([regex]::IsMatch($Body, '(?m)^\s*A\s*[.、．]\s*\S')) { return '选择题' }
    if ([regex]::IsMatch($Body, '_{3,}|＿{2,}|（\s*　*\s*）\s*$|\(\s*　*\s*\)', [Text.RegularExpressions.RegexOptions]::Multiline)) { return '填空题' }
    return '解答题'
}

function Get-QBAnchorNo {
    param([string]$Source, [string]$DocId)
    $m = [regex]::Match([string]$Source, '#\s*(\d+)')
    if ($m.Success) { return [int]$m.Groups[1].Value }
    $m = [regex]::Match([string]$DocId, '-Q(\d+)')
    if ($m.Success) { return [int]$m.Groups[1].Value }
    return 0
}

function Get-QBFileNo {
    param([string]$DocId)
    $m = [regex]::Match([string]$DocId, '-Q(\d+)')
    if ($m.Success) { return [int]$m.Groups[1].Value }
    return 0
}

function Get-QBPaperFromSource {
    param([string]$Source)
    $m = [regex]::Match([string]$Source, '\[\[([^\]|#]+)')
    if ($m.Success) { return $m.Groups[1].Value.Trim() }
    return ''
}

function Get-QBKnowledgeTree {
    param([string]$Vault, [string]$Sub)
    $base = Join-Path $Vault (Join-Path $Sub '试题题库\解析规则')
    $tree = @{}
    if (-not (Test-Path -LiteralPath $base)) { return $tree }
    $enc = New-Object Text.UTF8Encoding($false)
    $files = Get-ChildItem -LiteralPath $base -File -Force | Where-Object { $_.Name -like '*.md' } | Sort-Object Name
    foreach ($f in $files) {
        $m = [regex]::Match($f.Name, '【初中(数学|物理|化学|生物|英语|语文|历史|地理|道法)知识点体系')
        if (-not $m.Success) { continue }
        $subject = $m.Groups[1].Value
        $books = New-Object System.Collections.ArrayList
        $book = $null
        $chapter = $null
        $lines = ([IO.File]::ReadAllText($f.FullName, $enc)) -split "`n"
        foreach ($line in $lines) {
            if ($line.StartsWith('## ')) {
                $book = @{ book = $line.Substring(3).Trim(); chapters = (New-Object System.Collections.ArrayList) }
                [void]$books.Add($book)
                $chapter = $null
            } elseif ($line.StartsWith('### ')) {
                if ($null -eq $book) {
                    $book = @{ book = '未分册'; chapters = (New-Object System.Collections.ArrayList) }
                    [void]$books.Add($book)
                }
                $chapter = @{ title = $line.Substring(4).Trim(); points = (New-Object System.Collections.ArrayList) }
                [void]$book.chapters.Add($chapter)
            } elseif ($line.StartsWith('#### ')) {
                $title = $line.Substring(5).Trim()
                if (-not [regex]::IsMatch($title, '^\d+\s*-\s*\d+')) { continue }
                if ($null -eq $chapter) {
                    if ($null -eq $book) {
                        $book = @{ book = '未分册'; chapters = (New-Object System.Collections.ArrayList) }
                        [void]$books.Add($book)
                    }
                    $chapter = @{ title = '未分章'; points = (New-Object System.Collections.ArrayList) }
                    [void]$book.chapters.Add($chapter)
                }
                [void]$chapter.points.Add($title)
            }
        }
        if ($books.Count -gt 0) { $tree[$subject] = $books }
    }
    return $tree
}

function Get-QBPdfKind {
    # 原题卷 source / 独立答案册 answer / 整卷含答案 both（如“试卷及答案”“（含答案）”）
    param([string]$Name)
    if ($Name -notmatch '答案|解析|详解|answer') { return 'source' }
    if ($Name -match '含答案|及答案|含解析|原题[^-]*答案|答案[^-]*原题') { return 'both' }
    return 'answer'
}

function Get-QBPdfSubject {
    # 按路径学科目录 + 文件名前缀推断 PDF 学科；几何 GEO 归入数学
    param([string]$Rel, [string]$Name)
    $all = ($Rel + ' ' + $Name)
    if ($all -match '初中数学|数学|GEO-|MAT-') { return '数学' }
    if ($all -match '初中物理|物理|PHY-') { return '物理' }
    if ($all -match '初中语文|语文|CHI-') { return '语文' }
    if ($all -match '初中英语|英语|ENG-') { return '英语' }
    if ($all -match '初中小四门|地理|生物|历史|道法|政治') {
        if ($Name -match '地理') { return '地理' }
        if ($Name -match '生物') { return '生物' }
        if ($Name -match '历史') { return '历史' }
        if ($Name -match '道法|政治') { return '道法' }
        return '小四门'
    }
    return '其他'
}

function Test-QBEssayHeading {
    # 仅把“真正的作文大题标题”算作作文章节；排除阅读鉴赏里的“写作手法/写作目的”等。
    param([string]$Title)
    if ([string]::IsNullOrWhiteSpace($Title)) { return $false }
    if ($Title -notmatch '书面表达|文段表达|作文|写作|Writing') { return $false }
    if ($Title -match '写作手法|写作特点|写作技巧|写作赏析|写作背景|写作目的|写作要点') { return $false }
    return $true
}

function Get-QBEssayTopic {
    param([string]$AnswerMd)
    $m = [regex]::Match($AnswerMd, '【考点】\s*\**\s*([^\r\n>]+)')
    if ($m.Success) {
        $t = ($m.Groups[1].Value -replace '[*>`]', '')
        $t = ($t -replace '\s+', ' ').Trim()
        if ($t.Length -gt 80) { $t = $t.Substring(0, 80) }
        return $t
    }
    return ''
}

function Get-QBEssayTitle {
    param([string]$Subject, [string]$StemMd, [string]$AnswerMd)
    $plain = Get-QBPlainText $StemMd
    if ($Subject -eq '语文') {
        $m = [regex]::Match($StemMd, '请以\s*[“"「『]?\s*([^”"」』\n]{2,40}?)\s*[”"」』]?\s*为题')
        if ($m.Success) { return $m.Groups[1].Value.Trim() }
        if ($StemMd -match '在\s*[_＿]{2,}\s*中成长') { return '在 ___ 中成长（半命题）' }
        $m = [regex]::Match($StemMd, '题目\s*[①②③④⑤⑥⑦⑧⑨1-9一二三四五六七八九十]\s*[:：]?\s*([^\n]{2,40})')
        if ($m.Success) { return $m.Groups[1].Value.Trim() }
    } else {
        $m = [regex]::Match($AnswerMd, '【考点】\s*\**\s*([^\r\n>]+)')
        if ($m.Success) {
            $t = ($m.Groups[1].Value -replace '[*>`]', '')
            $t = ($t -replace '\s+', ' ').Trim()
            if ($t.Length -gt 40) { $t = $t.Substring(0, 40) }
            if ($t) { return $t }
        }
        $m = [regex]::Match($StemMd, '(假设你是|假如你是|假定你是)[^。\n]{0,60}')
        if ($m.Success) { return $m.Value.Trim() }
    }
    $s = ($plain -replace '^\s*\d{1,2}\s*[.、．]\s*', '').Trim()
    if ($s.Length -gt 48) { $s = $s.Substring(0, 48) }
    return $s
}

function Get-QBEssayIndex {
    # 语英整卷 MD（按用户规则不拆题、不建文件夹）中的作文/书面表达派生索引。
    # 只读取并解析源 MD，产出 questions.json 的 essays 数组；不修改、不拆分任何源文件。
    param([string]$RootFull, [string]$VaultFull, [string]$Sub, $Enc)

    $essays = New-Object System.Collections.Generic.List[object]
    $essaySeq = 0

    $mdFiles = Get-ChildItem -LiteralPath $RootFull -Recurse -File -Force -Filter '*.md' -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -notmatch '\\\.' -and $_.FullName -match '\\初中(语文|英语)\\' -and $_.Name -notmatch '-Q\d+\.md$' } |
        Sort-Object FullName

    foreach ($f in $mdFiles) {
        $text = ''
        try { $text = [IO.File]::ReadAllText($f.FullName, $Enc) } catch { continue }
        if (-not $text) { continue }

        $split = Split-QBFrontmatter $text
        $body = $split.Body
        $fm = $null
        if ($split.Yaml) { $fm = ConvertFrom-QBYamlLite $split.Yaml }
        $tags = @()
        if ($fm -and $fm.ContainsKey('tags')) { $tags = @(Get-QBList $fm['tags']) }

        $rel = $f.FullName.Substring($VaultFull.Length).TrimStart('\').Replace('\', '/')
        $paper = [IO.Path]::GetFileNameWithoutExtension($f.Name)
        $subject = '语文'
        if ($f.FullName -match '\\初中英语\\' -or $paper -match '^英语|ENG-') { $subject = '英语' }
        elseif ($f.FullName -match '\\初中语文\\' -or $paper -match '^语文|CHI-') { $subject = '语文' }

        $gradeInfo = Get-QBGrade -Paper $paper -Tags $tags -DocId $paper
        $grade = $gradeInfo.Grade
        $volume = $gradeInfo.Volume
        $gradeTag = $gradeInfo.GradeTag
        if ($paper -match '中考|初中学业|学业考试|学业水平') { $grade = '九年级'; $gradeTag = '中考' }

        # 年份/日期：优先前部考试年（如 2018北京四中），其次学年结束年，最后尾部 yyyyMMdd/yyyyMM
        $year = ''; $date = ''
        $tailM = [regex]::Match($paper, '-?(20\d{2})(\d{2})(\d{2})?$')
        if ($tailM.Success) {
            $ty = $tailM.Groups[1].Value
            if ($tailM.Groups[3].Success) { $date = "$ty-$($tailM.Groups[2].Value)-$($tailM.Groups[3].Value)" }
            elseif ($tailM.Groups[2].Success) { $date = "$ty-$($tailM.Groups[2].Value)" }
        }
        $examY = [regex]::Match($paper, '(20\d{2})\s*北京')
        if ($examY.Success) {
            $year = $examY.Groups[1].Value
        } else {
            $schY = [regex]::Match($paper, '(20\d{2})\s*[-–—]\s*(20\d{2})\s*学年')
            if ($schY.Success) {
                if ($date) { $year = $date.Substring(0, 4) } else { $year = $schY.Groups[2].Value }
            } elseif ($tailM.Success) {
                $year = $tailM.Groups[1].Value
            } else {
                $anyY = [regex]::Match($paper, '(20\d{2})')
                if ($anyY.Success) { $year = $anyY.Groups[1].Value }
            }
        }

        # 来源类型：练习/复习优先（“期末复习书面表达”是复习资料而非真题卷），否则按考试关键词归类
        $kind = '其他'; $isReal = $false
        if ($paper -match '复习|专项|练习|单元|Unit|仿真|早读|反馈|语法|完成句子|阅读练习|范文') {
            $kind = '练习/复习'; $isReal = $false
        } elseif ($paper -match '中考|初中学业|学业考试|学业水平') {
            $kind = '中考真题'; $isReal = $true
        } elseif ($paper -match '期末') {
            $kind = '期末真题'; $isReal = $true
        } elseif ($paper -match '期中') {
            $kind = '期中真题'; $isReal = $true
        } elseif ($paper -match '学段|诊断|月考|模拟|联考|统考|统一检测|检测') {
            $kind = '诊断/模拟'; $isReal = $true
        } else {
            $kind = '其他'; $isReal = $false
        }

        $body = $body.Replace("`r`n", "`n").Replace("`r", "`n")
        $lines = $body -split "`n"

        # 全部 markdown 标题（行号 / 级别 / 文本）
        $heads = New-Object System.Collections.ArrayList
        for ($i = 0; $i -lt $lines.Count; $i++) {
            $hm = [regex]::Match($lines[$i], '^(\s*)(#{1,6})\s+(.*?)\s*$')
            if ($hm.Success) {
                [void]$heads.Add([pscustomobject]@{ idx = $i; level = $hm.Groups[2].Value.Length; title = $hm.Groups[3].Value.Trim() })
            }
        }

        $cand = @($heads | Where-Object { Test-QBEssayHeading $_.title })
        foreach ($h in $cand) {
            # 章节范围：到下一个级别 <= 当前标题的标题，或下一个作文标题（截断嵌套作文大题，防重复）
            $end = $lines.Count
            foreach ($j in $heads) {
                if ($j.idx -le $h.idx) { continue }
                if ($j.level -le $h.level -or (Test-QBEssayHeading $j.title)) { $end = $j.idx; break }
            }
            $secLines = @($lines[$h.idx..($end - 1)])

            # 题边界：子题标题（#### 题目①）/ 普通子题行（题目一：）/ 数字题号（22. 38. 43.）
            $bounds = New-Object System.Collections.ArrayList
            for ($k = 0; $k -lt $secLines.Count; $k++) {
                $ln = $secLines[$k]
                $isSubHead = [regex]::IsMatch($ln, '^#{1,6}\s*题目\s*[\$]?\s*[①②③④⑤⑥⑦⑧⑨1-9一二三四五六七八九十]')
                $isSubLine = [regex]::IsMatch($ln, '^\s*题目\s*[①②③④⑤⑥⑦⑧⑨1-9一二三四五六七八九十]\s*[:：]')
                $isNum = [regex]::IsMatch($ln, '^\s*\d{1,2}\s*[.、．]\s*\S')
                if ($isSubHead -or $isSubLine -or $isNum) {
                    $bk = if ($isSubHead -or $isSubLine) { 'sub' } else { 'num' }
                    [void]$bounds.Add([pscustomobject]@{ rel = $k; kind = $bk })
                }
            }

            $blocks = New-Object System.Collections.ArrayList
            $subBounds = @($bounds | Where-Object { $_.kind -eq 'sub' })
            if ($subBounds.Count -gt 0) {
                # 有“题目一/题目①”子题：章首总说明并入第一个子题，避免“任选一题”引导段成空题
                $firstSub = $subBounds[0].rel
                $intro = ($secLines[0..([Math]::Max(0, $firstSub - 1))] -join "`n").Trim()
                for ($bi = 0; $bi -lt $subBounds.Count; $bi++) {
                    $start = $subBounds[$bi].rel
                    if ($bi + 1 -lt $subBounds.Count) { $stop = $subBounds[$bi + 1].rel } else { $stop = $secLines.Count }
                    $blk = @($secLines[$start..($stop - 1)])
                    if ($bi -eq 0 -and $intro) { $blk = @($intro -split "`n") + @('') + $blk }
                    [void]$blocks.Add($blk)
                }
            } elseif ($bounds.Count -gt 0) {
                for ($bi = 0; $bi -lt $bounds.Count; $bi++) {
                    $start = $bounds[$bi].rel
                    if ($bi + 1 -lt $bounds.Count) { $stop = $bounds[$bi + 1].rel } else { $stop = $secLines.Count }
                    [void]$blocks.Add(@($secLines[$start..($stop - 1)]))
                }
            } else {
                [void]$blocks.Add($secLines)
            }

            # 逐块分离题干与答案 callout，并做作文信号过滤（剔除音标/翻译/选择等非作文题块）
            $parsed = New-Object System.Collections.ArrayList
            foreach ($blk in $blocks) {
                $callStart = -1; $callEnd = -1
                for ($k = 0; $k -lt $blk.Count; $k++) {
                    if ($callStart -lt 0 -and $blk[$k] -match '^\s*>\s*\[!question\]') { $callStart = $k; $callEnd = $k; continue }
                    if ($callStart -ge 0 -and $blk[$k] -match '^\s*>') { $callEnd = $k }
                }
                if ($callStart -lt 0) { $stemLines = @($blk) }
                elseif ($callStart -gt 0) { $stemLines = @($blk[0..($callStart - 1)]) }
                else { $stemLines = @() }
                $stemMd = ($stemLines -join "`n").Trim()
                if ($callStart -ge 0) { $answerMd = ($blk[$callStart..$callEnd] -join "`n").Trim() } else { $answerMd = '' }

                $stemPlain = Get-QBPlainText $stemMd
                $ansPlain = Get-QBPlainText $answerMd
                # 去掉 markdown 标题行、题号与“题目①”标记后的实质题干，防止容器大标题（如“第四部分 书面表达”）被当成作文
                $stemCoreMd = [regex]::Replace($stemMd, '(?m)^\s*#{1,6}\s.*$', ' ')
                $stemCoreMd = [regex]::Replace($stemCoreMd, '(?m)^\s*\d{1,2}\s*[.、．]\s*', ' ')
                $stemCoreMd = [regex]::Replace($stemCoreMd, '题目\s*[\$]?\s*[①②③④⑤⑥⑦⑧⑨1-9一二三四五六七八九十]', ' ')
                $stemCore = (Get-QBPlainText $stemCoreMd).Trim()
                if ($stemCore.Length -lt 15) { continue }
                # 练习范文集里的“参考作文N / Sample N”是范文而非题目，默认不收录
                if ($stemCore -match '^(参考作文|范文|Sample)\s*\d' -and $stemMd -notmatch '假设你是|假如你是|假定你是|提示词语|内容提示') { continue }
                $isEssay = $false
                if ($stemPlain.Length -ge 12) {
                    if ($subject -eq '语文') {
                        if ($stemMd -match '请以[\s\S]{0,40}?为题' -or $stemMd -match '写一篇作文|写一篇文章|不少于\s*\d{3}\s*字|字数在?\s*\d{3}') { $isEssay = $true }
                    } else {
                        if ($stemMd -match '假设你是|假如你是|假定你是|Suppose you are|You are Li Hua|文段写作|书面表达|提示词语|提示问题|内容提示|征文|投稿') { $isEssay = $true }
                        if ($ansPlain -match '考点[\s\S]{0,30}(作文|书面表达|文段表达|图表作文|记叙文|说明文|应用文|征文|写作)') { $isEssay = $true }
                    }
                    if (-not $isEssay -and $stemCore.Length -ge 20 -and ($stemPlain -match '作文|书面表达|文段表达|写作|Writing|essay')) { $isEssay = $true }
                }
                if (-not $isEssay) { continue }

                [void]$parsed.Add([pscustomobject]@{ stemMd = $stemMd; answerMd = $answerMd; stemPlain = $stemPlain })
            }

            # 多子题共用一个 callout（如语文“任选一题”）：把唯一解析共享给缺答案的子题
            if ($parsed.Count -gt 1) {
                $withAns = @($parsed | Where-Object { $_.answerMd })
                $noAns = @($parsed | Where-Object { -not $_.answerMd })
                if ($noAns.Count -gt 0 -and $withAns.Count -eq 1) {
                    $shared = $withAns[0].answerMd
                    foreach ($p in $noAns) { $p.answerMd = $shared }
                }
            }

            foreach ($p in $parsed) {
                $essaySeq++
                $qno = 0
                $qm = [regex]::Match($p.stemMd, '(?m)^\s*(\d{1,2})\s*[.、．]')
                if ($qm.Success) { $qno = [int]$qm.Groups[1].Value }
                $subNo = ''
                $sm = [regex]::Match(($p.stemMd + "`n" + $h.title), '题目\s*[\$]?\s*([①②③④⑤⑥⑦⑧⑨1-9一二三四五六七八九十])')
                if ($sm.Success) { $subNo = $sm.Groups[1].Value }

                $title = Get-QBEssayTitle -Subject $subject -StemMd $p.stemMd -AnswerMd $p.answerMd
                $topic = Get-QBEssayTopic -AnswerMd $p.answerMd
                $stem = $p.stemPlain
                if ($stem.Length -gt 240) { $stem = $stem.Substring(0, 240) }
                $hasSample = $p.answerMd -match '范文|参考范文|Sample'
                $code = if ($subject -eq '语文') { 'CHI' } else { 'ENG' }
                $yr = if ($year) { $year } else { '0000' }

                [void]$essays.Add([pscustomobject]@{
                    id        = "ESS-$code-$yr-{0:D3}" -f $essaySeq
                    seq       = $essaySeq
                    rel       = $rel
                    file      = $f.Name
                    paper     = $paper
                    subject   = $subject
                    grade     = $grade
                    volume    = $volume
                    gradeTag  = $gradeTag
                    year      = $year
                    date      = $date
                    kind      = $kind
                    isReal    = $isReal
                    qno       = $qno
                    subNo     = $subNo
                    anchor    = $h.title
                    title     = $title
                    topic     = $topic
                    stem      = $stem
                    stemMd    = $p.stemMd
                    answerMd  = $p.answerMd
                    hasAnswer = [bool]$p.answerMd
                    hasSample = [bool]$hasSample
                    search    = (($title + ' ' + $stem + ' ' + $topic + ' ' + $paper + ' ' + $subject + ' ' + $grade + ' ' + $year + ' ' + $kind).ToLower())
                })
            }
        }
    }

    $subjOrder = @{ '语文' = 1; '英语' = 2 }
    $essays.Sort([System.Comparison[object]]{
        param($a, $b)
        $sa = 9; if ($subjOrder.ContainsKey($a.subject)) { $sa = $subjOrder[$a.subject] }
        $sb = 9; if ($subjOrder.ContainsKey($b.subject)) { $sb = $subjOrder[$b.subject] }
        if ($sa -ne $sb) { return [Math]::Sign($sa - $sb) }
        $ya = 0; if ($a.year) { $ya = [int]$a.year }
        $yb = 0; if ($b.year) { $yb = [int]$b.year }
        if ($ya -ne $yb) { return [Math]::Sign($yb - $ya) }
        $pc = [string]::CompareOrdinal($a.paper, $b.paper)
        if ($pc -ne 0) { return [Math]::Sign($pc) }
        return [Math]::Sign($a.seq - $b.seq)
    })

    return $essays
}

function New-QBIndex {
    param([string]$Vault, [string]$Sub, [string]$Out)

    $version = Get-QBVersion
    $root = Join-Path $Vault $Sub
    if (-not (Test-Path -LiteralPath $root)) { throw "找不到目录：$root" }

    # 先取磁盘签名（在扫描前），与本次写入的索引配对，供下次启动判断是否需要重建
    $srcSig = Get-QBSourceSig -Vault $Vault -Sub $Sub

    $rootFull = (Resolve-Path -LiteralPath $root).Path.TrimEnd('\')
    $vaultFull = (Resolve-Path -LiteralPath $Vault).Path.TrimEnd('\')
    $enc = New-Object Text.UTF8Encoding($false)

    $items = New-Object System.Collections.Generic.List[object]
    $skipped = 0
    $sw = [Diagnostics.Stopwatch]::StartNew()

    $files = Get-ChildItem -LiteralPath $rootFull -Recurse -File -Force |
             Where-Object { $_.Name -match '-Q\d+\.md$' -and $_.DirectoryName -notmatch '\\\.' -and $_.FullName -notmatch '\\【待处理】\\' -and $_.FullName -notmatch '\\backup(?:_deblock)?\\' } |
             Sort-Object FullName

    foreach ($f in $files) {
        $text = ''
        try { $text = [IO.File]::ReadAllText($f.FullName, $enc) }
        catch { $skipped++; continue }

        $split = Split-QBFrontmatter $text
        if ($null -eq $split.Yaml) { $skipped++; continue }
        $fm = ConvertFrom-QBYamlLite $split.Yaml
        $body = $split.Body

        $docId = ''
        if ($fm.ContainsKey('id') -and $fm['id']) { $docId = [string]$fm['id'] } else { $docId = [IO.Path]::GetFileNameWithoutExtension($f.Name) }
        $source = ''
        if ($fm.ContainsKey('source') -and $fm['source']) { $source = [string]$fm['source'] }
        $knowledge = @(Get-QBList $fm['knowledge'])
        $tags = @(Get-QBList $fm['tags'])

        $paper = $f.Directory.Name
        $relDir = $f.Directory.FullName.Substring($rootFull.Length).TrimStart('\')
        $category = ''
        if ($relDir) { $category = ($relDir -split '\\')[0] }

        $subject = Get-QBSubject -DocId $docId -Paper $paper -Tags $tags -Category $category
        $gradeInfo = Get-QBGrade -Paper $paper -Tags $tags -DocId $docId
        $anchorNo = Get-QBAnchorNo -Source $source -DocId $docId
        $fileNo = Get-QBFileNo $docId

        # 题干 = 第一个 callout 之前的部分；判题型只看题干，
        # 免得答案/解析里恰好出现「A.」把解答题判成选择题（题干本身不截断）
        $stemSrc = ($body -split '> \[!question\]', 2)[0]
        $qtype = Get-QBType $stemSrc

        $plainAll = Get-QBPlainText $body
        $stem = Get-QBPlainText $stemSrc
        if ($stem.Length -gt 260) { $stem = $stem.Substring(0, 260) }
        $stemTex = Get-QBStemMarkdown $stemSrc

        $plainHead = $plainAll
        if ($plainHead.Length -gt 1200) { $plainHead = $plainHead.Substring(0, 1200) }
        $search = ($plainHead + ' ' + $paper + ' ' + ($knowledge -join ' ')).ToLower()

        $rel = $f.FullName.Substring($vaultFull.Length).TrimStart('\').Replace('\', '/')

        [void]$items.Add([pscustomobject]@{
            id          = $docId
            rel         = $rel
            paper       = $paper
            paperSrc    = (Get-QBPaperFromSource $source)
            subject     = $subject
            grade       = $gradeInfo.Grade
            volume      = $gradeInfo.Volume
            gradeTag    = $gradeInfo.GradeTag
            tags        = $tags
            type        = $qtype
            qno         = $fileNo
            anchorNo    = $anchorNo
            category    = $category
            knowledge   = $knowledge
            stem        = $stem
            stemTex     = $stemTex
            search      = $search
            hasImg      = $body.Contains('![')
            hasAnswer   = $body.Contains('> [!question]')
        })
    }

    # 排序：年级 → 试卷名（序数比较，与 Python 一致）→ 题号
    $gradeOrder = @{ '七年级' = 1; '八年级' = 2; '九年级' = 3; '其他' = 9 }
    $comparison = [System.Comparison[object]]{
        param($a, $b)
        $ga = 9; if ($gradeOrder.ContainsKey($a.grade)) { $ga = $gradeOrder[$a.grade] }
        $gb = 9; if ($gradeOrder.ContainsKey($b.grade)) { $gb = $gradeOrder[$b.grade] }
        if ($ga -ne $gb) { return [Math]::Sign($ga - $gb) }
        $pc = [string]::CompareOrdinal($a.paper, $b.paper)
        if ($pc -ne 0) { return [Math]::Sign($pc) }
        return [Math]::Sign($a.qno - $b.qno)
    }
    $items.Sort($comparison)

    # ===== 全局 PDF 索引：递归扫描题库层全部 PDF（含语英/小四门等未拆题整卷）=====
    $pdfIndex = New-Object System.Collections.Generic.List[object]
    $pdfByDir = @{}
    $pdfFiles = Get-ChildItem -LiteralPath $rootFull -Recurse -File -Force -Filter '*.pdf' -ErrorAction SilentlyContinue |
                Where-Object { $_.FullName -notmatch '\\\.' -and $_.FullName -notmatch '\\【待处理】\\' -and $_.FullName -notmatch '\\backup(?:_deblock)?\\' } |
                Sort-Object FullName
    foreach ($p in $pdfFiles) {
        $relPdf = $p.FullName.Substring($vaultFull.Length).TrimStart('\').Replace('\', '/')
        $dirPdf = $relPdf.Substring(0, $relPdf.LastIndexOf('/'))
        $rec = [pscustomobject]@{
            rel     = $relPdf
            name    = $p.Name
            dir     = $dirPdf
            subject = (Get-QBPdfSubject -Rel $relPdf -Name $p.Name)
            paper   = $p.Directory.Name
            kind    = (Get-QBPdfKind -Name $p.Name)
            size    = [int64]$p.Length
        }
        [void]$pdfIndex.Add($rec)
        if (-not $pdfByDir.ContainsKey($dirPdf)) { $pdfByDir[$dirPdf] = New-Object System.Collections.ArrayList }
        [void]$pdfByDir[$dirPdf].Add($rec)
    }

    # ===== 题目 → PDF 精准关联：仅“卷目录”内同目录关联（拆题卷的原题/答案）；
    # 学科根目录（试题题库/<学科>）下的散题不做目录级挂载——该层混放多卷 PDF，同目录不等于同卷，
    # 强行关联会把无关 PDF 挂到题上；散题可通过“全部 PDF”库浏览。不做跨目录模糊匹配，避免误挂。 =====
    $itemPdfs = [ordered]@{}
    $pdfKindOrder = @{ source = 0; both = 1; answer = 2 }
    $subPrefix = $Sub + '/'
    foreach ($it in $items) {
        $itemDir = $it.rel.Substring(0, $it.rel.LastIndexOf('/'))
        $relToRoot = $it.rel
        if ($relToRoot.StartsWith($subPrefix)) { $relToRoot = $relToRoot.Substring($subPrefix.Length) }
        $dirToRoot = $relToRoot.Substring(0, $relToRoot.LastIndexOf('/'))
        $depthToRoot = ($dirToRoot -split '/').Count
        if ($depthToRoot -le 2) { continue }
        if (-not $pdfByDir.ContainsKey($itemDir)) { continue }
        $list = @($pdfByDir[$itemDir] | Sort-Object @{ Expression = { $pdfKindOrder[$_.kind] } }, @{ Expression = { $_.name } })
        if ($list.Count -gt 0) {
            $itemPdfs[$it.id] = @($list | ForEach-Object { [pscustomobject]@{ rel = $_.rel; name = $_.name; kind = $_.kind } })
        }
    }

    # ===== 语英作文派生索引：解析整卷 MD 的作文/书面表达章节（不拆题、不改源文件）=====
    $essays = Get-QBEssayIndex -RootFull $rootFull -VaultFull $vaultFull -Sub $Sub -Enc $enc

    $kpCount = @{}
    $kpSubj = @{}
    $papers = @{}
    foreach ($it in $items) {
        $papers[$it.paper] = 1
        foreach ($k in $it.knowledge) {
            if ($kpCount.ContainsKey($k)) { $kpCount[$k] = $kpCount[$k] + 1 } else { $kpCount[$k] = 1 }
            if (-not $kpSubj.ContainsKey($k)) { $kpSubj[$k] = @() }
            if ($kpSubj[$k] -notcontains $it.subject) { $kpSubj[$k] = @($kpSubj[$k]) + @($it.subject) }
        }
    }

    $kpTree = Get-QBKnowledgeTree -Vault $Vault -Sub $Sub

    $covered = @{}
    foreach ($subject in $kpTree.Keys) {
        foreach ($b in $kpTree[$subject]) {
            foreach ($ch in $b.chapters) {
                foreach ($p in $ch.points) { $covered[$p] = 1 }
            }
        }
    }
    $orphans = @{}
    foreach ($k in $kpCount.Keys) {
        if ($covered.ContainsKey($k)) { continue }
        $subj = '其他'
        if ($kpSubj.ContainsKey($k) -and $kpSubj[$k].Count -gt 0) { $subj = $kpSubj[$k][0] }
        if (-not $orphans.ContainsKey($subj)) { $orphans[$subj] = @() }
        $orphans[$subj] = @($orphans[$subj]) + @($k)
    }
    foreach ($subj in $orphans.Keys) {
        if (-not $kpTree.ContainsKey($subj)) { $kpTree[$subj] = (New-Object System.Collections.ArrayList) }
        # 按「章-节」编号排序，保证每次重建顺序稳定
        $pts = $orphans[$subj] | Sort-Object @{ Expression = {
                if ($_ -match '^(\d+)\s*-\s*(\d+)') { return ([int]$Matches[1]) * 1000 + ([int]$Matches[2]) }
                return 999999
            } }, @{ Expression = { $_ } }
        [void]$kpTree[$subj].Add(@{
            book     = '未归入知识点体系'
            chapters = @(@{ title = '待归类'; points = @($pts) })
        })
    }

    $generatedAt = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    $elapsedMs = [int]$sw.ElapsedMilliseconds

    # meta 不写本机绝对路径：vault 只存库名，source 只存题库层名（相对库根），
    # 供服务端判断「这份索引是不是别的题库建的」，随仓库分享时不泄露本机路径。
    $meta = [ordered]@{
        version        = $version
        generatedAt    = $generatedAt
        vault          = (Split-Path -Leaf $vaultFull)
        source         = $Sub
        srcSig         = $srcSig
        count          = $items.Count
        papers         = $papers.Count
        pdfCount       = $pdfIndex.Count
        itemsWithPdf   = $itemPdfs.Count
        essayCount     = $essays.Count
        essayRealCount = @($essays | Where-Object { $_.isReal }).Count
        knowledgeCount = $kpCount.Count
        skipped        = $skipped
        elapsedMs      = $elapsedMs
    }

    $payload = [ordered]@{
        meta             = $meta
        knowledgeCounts  = $kpCount
        knowledgeSubjects = $kpSubj
        kpTree           = $kpTree
        pdfIndex         = $pdfIndex
        itemPdfs         = $itemPdfs
        essays           = $essays
        items            = $items
    }

    $json = $payload | ConvertTo-Json -Depth 20 -Compress
    [IO.File]::WriteAllText($Out, $json, (New-Object Text.UTF8Encoding($false)))
    return $payload
}

function Get-QBNewestMd {
    param([string]$Vault, [string]$Sub)
    $root = Join-Path $Vault $Sub
    $newest = [datetime]::MinValue
    if (-not (Test-Path -LiteralPath $root)) { return $newest }
    Get-ChildItem -LiteralPath $root -Recurse -File -Force -Filter '*-Q*.md' -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '-Q\d+\.md$' -and $_.DirectoryName -notmatch '\\\.' -and $_.FullName -notmatch '\\【待处理】\\' -and $_.FullName -notmatch '\\backup(?:_deblock)?\\' } |
        ForEach-Object { if ($_.LastWriteTime -gt $newest) { $newest = $_.LastWriteTime } }
    return $newest
}

function Get-QBSourceSig {
    # 题库签名 = 文件数 | 最大修改时间 | 路径·大小·时间哈希。
    # 相比「只看最新 *-Q*.md 的 mtime」，可感知新增、删除、改名、跨卷移动与内容修改——
    # 移动/改名不改 mtime，正是归档到学科目录后索引不更新的漏判原因。
    # 只统计参与索引的 .md/.pdf；【Rules…】【…知识点体系】等文档与 README 改版本说明不触发重建。
    param([string]$Vault, [string]$Sub)
    $root = Join-Path $Vault $Sub
    if (-not (Test-Path -LiteralPath $root)) { return '' }
    $files = @(Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue |
        Where-Object {
            ($_.Extension -eq '.md' -or $_.Extension -eq '.pdf') -and
            $_.DirectoryName -notmatch '\\\.' -and
            $_.FullName -notmatch '\\【待处理】\\' -and
            $_.FullName -notmatch '\\backup(?:_deblock)?\\' -and
            $_.Name -notmatch '^【' -and
            $_.Name -ne 'README.md' -and
            $_.Name -ne '试卷网站.md'
        })
    if ($files.Count -eq 0) { return '0|0|' }
    # 必须用序数排序：PowerShell 5.1 与 7 的默认排序文化不同，会算出不同签名，
    # 导致 build-index（5.1）建好后 serve（7）每次启动都误判「有变动」。
    $map = @{}
    foreach ($f in $files) { $map[$f.FullName] = $f }
    $paths = New-Object 'System.Collections.Generic.List[string]'
    foreach ($k in $map.Keys) { [void]$paths.Add($k) }
    $paths.Sort([StringComparer]::Ordinal)
    $maxTicks = [long]0
    $sb = New-Object Text.StringBuilder
    foreach ($p in $paths) {
        $f = $map[$p]
        $rel = $p.Substring($root.Length).TrimStart('\').Replace('\', '/')
        $t = $f.LastWriteTimeUtc.Ticks
        if ($t -gt $maxTicks) { $maxTicks = $t }
        [void]$sb.Append($rel).Append('|').Append($f.Length).Append('|').Append($t).Append("`n")
    }
    $md5 = [Security.Cryptography.MD5]::Create()
    try {
        # 版本号也进签名：改 VERSION 后必须重生索引，否则前端会显示旧版本
        $verFile = Join-Path $script:QBAppDir 'VERSION'
        if (Test-Path -LiteralPath $verFile) {
            [void]$sb.Append('VERSION|').Append(([IO.File]::ReadAllText($verFile)).Trim()).Append("`n")
        }
        $hash = [BitConverter]::ToString($md5.ComputeHash([Text.Encoding]::UTF8.GetBytes($sb.ToString()))).Replace('-', '').ToLower()
    } finally { $md5.Dispose() }
    return ([string]$files.Count + '|' + [string]$maxTicks + '|' + $hash)
}

function Test-QBIndexFresh {
    # 索引是否与题库现状一致。返回 @{ Fresh; Reason }
    # 顺序：索引缺失 → 属于别的题库 → 旧版无签名（v2.13.0 及更早）→ 签名比对
    param([string]$IndexPath, [string]$Vault, [string]$Sub)
    if (-not (Test-Path -LiteralPath $IndexPath)) { return @{ Fresh = $false; Reason = '索引不存在' } }
    $sigInIndex = ''
    $srcInIndex = ''
    try {
        $fs = [IO.File]::OpenRead($IndexPath)
        try {
            $buf = New-Object byte[] 16384
            $n = $fs.Read($buf, 0, $buf.Length)
        } finally { $fs.Close() }
        $head = [Text.Encoding]::UTF8.GetString($buf, 0, $n)
        $m = [regex]::Match($head, '"srcSig":"([^"]*)"')
        if ($m.Success) { $sigInIndex = $m.Groups[1].Value }
        $m2 = [regex]::Match($head, '"source":"([^"]*)"')
        if ($m2.Success) { $srcInIndex = $m2.Groups[1].Value.Replace('\\', '\').TrimEnd('\') }
    } catch { }
    if ($srcInIndex -and ($srcInIndex -ne $Sub)) { return @{ Fresh = $false; Reason = '索引是别的题库建的（' + $srcInIndex + '）' } }
    if (-not $sigInIndex) { return @{ Fresh = $false; Reason = '旧版索引没有签名' } }
    $now = Get-QBSourceSig -Vault $Vault -Sub $Sub
    if ($now -ne $sigInIndex) { return @{ Fresh = $false; Reason = '题库有变动' } }
    return @{ Fresh = $true; Reason = '' }
}

# ============ 题库路径配置（可自定义，便于分享给别人） ============
# 读取顺序：命令行参数 > config.json > Obsidian 库自动探测 > 提示用户填写

function Get-QBConfigPath {
    return (Join-Path $script:QBAppDir 'config.json')
}

function Read-QBConfig {
    $path = Get-QBConfigPath
    $cfg = @{ vault = ''; sub = ''; port = 0; idleExit = 0; exists = $false }
    if (Test-Path -LiteralPath $path) {
        try {
            $raw = [IO.File]::ReadAllText($path, (New-Object Text.UTF8Encoding($false)))
            $j = $raw | ConvertFrom-Json
            if ($j) {
                if ($j.vault) { $cfg.vault = [string]$j.vault }
                if ($j.sub) { $cfg.sub = [string]$j.sub }
                if ($j.port) { $cfg.port = [int]$j.port }
                if ($j.idleExit) { $cfg.idleExit = [int]$j.idleExit }
                $cfg.exists = $true
            }
        } catch { }
    }
    return $cfg
}

function Save-QBConfig {
    param([string]$Vault, [string]$Sub, [int]$Port = 8787, [int]$IdleExit = 300)
    $path = Get-QBConfigPath
    $obj = [ordered]@{
        '_说明'    = '题库路径配置。vault = Obsidian 库根目录（可写相对路径，相对本程序目录）；sub = 库内存放试卷解析的子文件夹；port = 端口；idleExit = 无心跳多少秒后自动退出。'
        vault      = [string]$Vault
        sub        = [string]$Sub
        port       = [int]$Port
        idleExit   = [int]$IdleExit
    }
    $json = $obj | ConvertTo-Json -Depth 4
    [IO.File]::WriteAllText($path, $json, (New-Object Text.UTF8Encoding($false)))
    return $path
}

function Resolve-QBPath {
    param([string]$Path)
    if (-not $Path) { return '' }
    if ([IO.Path]::IsPathRooted($Path)) { return $Path }
    return [IO.Path]::Combine($script:QBAppDir, $Path)
}

function Test-QBQuestionFolder {
    # 判断一个文件夹是不是「拆好题的题库」：里面有 *-Q*.md（抽查即可，不遍历全盘）
    param([string]$Dir)
    if (-not $Dir -or -not (Test-Path -LiteralPath $Dir -PathType Container)) { return $false }
    $hit = Get-ChildItem -LiteralPath $Dir -Recurse -File -Force -Filter '*-Q*.md' -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '-Q\d+\.md$' -and $_.DirectoryName -notmatch '\\\.' -and $_.FullName -notmatch '\\【待处理】\\' -and $_.FullName -notmatch '\\backup(?:_deblock)?\\' } |
        Select-Object -First 1
    return [bool]$hit
}

function Select-QBFolder {
    # 弹系统文件夹选择框，返回选中路径；取消或这台机器弹不出框时返回 ''
    param([string]$Initial = '')
    try { Add-Type -AssemblyName System.Windows.Forms -ErrorAction Stop | Out-Null } catch { return '' }
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = '选择题库存放的文件夹（里面有拆好的 *-Q*.md；名字随意，例如 12-试卷解析 / 我的数学题库）'
    $dlg.ShowNewFolderButton = $false
    $start = ''
    if ($Initial) {
        if (Test-Path -LiteralPath $Initial -PathType Container) {
            $start = $Initial
        } else {
            $parent = Split-Path -Parent $Initial
            if ($parent -and (Test-Path -LiteralPath $parent -PathType Container)) { $start = $parent }
        }
    }
    if ($start) { $dlg.SelectedPath = $start }
    $ok = $dlg.ShowDialog()
    if ($ok -eq [System.Windows.Forms.DialogResult]::OK) { return $dlg.SelectedPath }
    return ''
}

function Find-QBVault {
    # 从 Obsidian 的 vault 列表里找题库，找不到返回 $null。
    # 第一步按名字猜（含「试卷解析」）；猜不到再按内容认（子目录里有 *-Q*.md），所以文件夹叫什么都行。
    param([string]$RootHint = '')
    $roots = @()
    if ($RootHint) {
        if (Test-Path -LiteralPath $RootHint -PathType Container) { $roots += $RootHint }
    } else {
        $obs = Join-Path $env:APPDATA 'obsidian\obsidian.json'
        if (-not (Test-Path -LiteralPath $obs)) { return $null }
        try {
            $j = (Get-Content -LiteralPath $obs -Raw -Encoding UTF8) | ConvertFrom-Json
            foreach ($k in @($j.vaults.PSObject.Properties.Name)) {
                $p = $j.vaults.$k.path
                if ($p -and (Test-Path -LiteralPath $p)) { $roots += $p }
            }
        } catch { return $null }
    }

    foreach ($root in $roots) {
        $dirs = @(Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue)
        # 1) 名字里带「试卷解析」
        foreach ($d in $dirs) {
            if ($d.Name -like '*试卷解析*') { return @{ vault = $root; sub = $d.Name } }
        }
        # 2) 名字随意，但目录里确实有拆好的试题
        foreach ($d in $dirs) {
            if ($d.Name -match '^[\.\$_]') { continue }
            if (Test-QBQuestionFolder $d.FullName) { return @{ vault = $root; sub = $d.Name } }
        }
    }
    return $null
}
