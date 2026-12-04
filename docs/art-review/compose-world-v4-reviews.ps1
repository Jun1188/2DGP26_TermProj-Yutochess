$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$Section=$env:WORLD_REVIEW_SECTION
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$assets = Join-Path $root 'docs/detailed-design/assets/pixel-v2'
$script:cache = @{}
$script:font = New-Object Drawing.Font('Malgun Gothic', 13, [Drawing.FontStyle]::Regular, [Drawing.GraphicsUnit]::Pixel)
$script:heading = New-Object Drawing.Font('Malgun Gothic', 21, [Drawing.FontStyle]::Bold, [Drawing.GraphicsUnit]::Pixel)
$script:brush = New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(246,238,220))
$script:small = New-Object Drawing.Font('Malgun Gothic', 11, [Drawing.FontStyle]::Regular, [Drawing.GraphicsUnit]::Pixel)

function Image-Asset([string]$name) {
    if (-not $script:cache.ContainsKey($name)) {
        $script:cache[$name] = [Drawing.Bitmap]::FromFile((Join-Path $assets ($name+'.png')))
    }
    return $script:cache[$name]
}

function Canvas([int]$w,[int]$h) {
    $script:bitmap = New-Object Drawing.Bitmap($w,$h)
    $script:g = [Drawing.Graphics]::FromImage($script:bitmap)
    $script:g.Clear([Drawing.Color]::FromArgb(24,30,46))
    $script:g.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
    $script:g.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::Half
    $script:g.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
}

function Label([string]$s,[int]$x,[int]$y,[switch]$title) {
    $f=$script:font
    if ($title) { $f=$script:heading }
    $script:g.DrawString($s,$f,$script:brush,[single]$x,[single]$y)
}

function Sprite([string]$name,[int]$x,[int]$y,[int]$fw,[int]$fh,[int]$frame=0,[int]$scale=3) {
    $img=Image-Asset $name
    $dest=New-Object Drawing.Rectangle($x,$y,($fw*$scale),($fh*$scale))
    $src=New-Object Drawing.Rectangle(($frame*$fw),0,$fw,$fh)
    $script:g.DrawImage($img,$dest,$src,[Drawing.GraphicsUnit]::Pixel)
}

function Stretch([string]$name,[int]$x,[int]$y,[int]$w,[int]$h) {
    $img=Image-Asset $name
    $dest=New-Object Drawing.Rectangle($x,$y,$w,$h)
    $src=New-Object Drawing.Rectangle(0,0,$img.Width,$img.Height)
    $script:g.DrawImage($img,$dest,$src,[Drawing.GraphicsUnit]::Pixel)
}

function NineSlice([string]$name,[int]$x,[int]$y,[int]$w,[int]$h,[int]$inset,[int]$opacity=255) {
    $img=Image-Asset $name
    $s=@(0,$inset,(48-$inset),48)
    $dx=@(0,($inset*3),($w-$inset*3),$w)
    $dy=@(0,($inset*3),($h-$inset*3),$h)
    $attr=New-Object Drawing.Imaging.ImageAttributes
    $matrix=New-Object Drawing.Imaging.ColorMatrix
    $matrix.Matrix33=$opacity/255.0
    $attr.SetColorMatrix($matrix)
    for ($r=0;$r -lt 3;$r++) {
        for ($c=0;$c -lt 3;$c++) {
            $dest=New-Object Drawing.Rectangle(($x+$dx[$c]),($y+$dy[$r]),($dx[$c+1]-$dx[$c]),($dy[$r+1]-$dy[$r]))
            $script:g.DrawImage($img,$dest,$s[$c],$s[$r],($s[$c+1]-$s[$c]),($s[$r+1]-$s[$r]),[Drawing.GraphicsUnit]::Pixel,$attr)
        }
    }
    $attr.Dispose()
}

function Save-New([string]$name) {
    $p=Join-Path $PSScriptRoot $name
    if (Test-Path -LiteralPath $p) { throw "기존 파일 보존: $p" }
    $script:bitmap.Save($p,[Drawing.Imaging.ImageFormat]::Png)
    $script:g.Dispose()
    $script:bitmap.Dispose()
}

if ($Section -ne 'map') {
Canvas 2300 4590
Label 'v5x 불꽃 | 모든 프레임 | 56×60 → 168×180 (3배 nearest)' 20 16 -title
Label '리뷰용 배경은 남색. 미감 판정 없음. 숫자 영역: x6 / y44 / 44×16. 프레임 순서: 왼쪽 → 오른쪽.' 20 48
$y=82
foreach ($kind in @('yut','cell')) {
    Label ($kind+' / '+$(if ($kind -eq 'yut') {'청록·민트'} else {'주황·금'})) 20 $y -title
    $y+=42
    foreach ($action in @('box','ignite','burn','settle')) {
        $tiers=1..3
        if ($action -eq 'box') { $tiers=@(0) }
        foreach ($tier in $tiers) {
            $name='scoremorph-v5x-'+$kind+'-'+$action
            if ($tier) { $name+='-t'+$tier }
            $count=(Image-Asset $name).Width/56
            Label ($action+$(if ($tier) {'-t'+$tier})+' | '+$count+'장') 20 ($y+15)
            Label '원본 56×60 / 화면 168×180' 20 ($y+42)
            for ($i=0;$i -lt $count;$i++) {
                Sprite $name (250+$i*169) $y 56 60 $i
                Label ('F'+('{0:00}' -f $i)) (250+$i*169) ($y+184)
            }
            $y+=216
        }
    }
    $y+=26
}
Save-New 'flame-v5x-sheet.png'

Canvas 1700 1435
Label 'v5 원본 ↔ v5x 확장 | 동일한 3배 화면 배율' 20 15 -title
Label '각 행은 t1 / t2 / t3. 숫자 120은 리뷰용 TTF 표시이며 PNG 리소스에는 들어 있지 않음.' 20 48
$number=New-Object Drawing.Font('Malgun Gothic',28,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Pixel)
$y=100
foreach ($kind in @('yut','cell')) {
    Label ($kind+' v5 / 56×56 → 168×168') 20 ($y-28)
    Label ($kind+' v5x / 56×60 → 168×180') 850 ($y-28)
    foreach ($tier in 1..3) {
        Label ('t'+$tier) 20 $y
        for ($i=0;$i -lt 4;$i++) {
            $x=80+$i*178
            Sprite ('scoremorph-v5-'+$kind+'-burn-t'+$tier) $x $y 56 56 ($i*2)
            $x2=910+$i*178
            Sprite ('scoremorph-v5x-'+$kind+'-burn-t'+$tier) $x2 $y 56 60 ($i*3)
            $script:g.DrawString('120',$number,$script:brush,[single]($x2+50),[single]($y+136))
        }
        $y+=205
    }
    $y+=50
}
$number.Dispose()
Save-New 'flame-v5x-compare.png'
}

Canvas 1260 1180
Label '맵 v4 | 칸 12×12 → 36×36 | 보드 248×200 → 744×600' 20 15 -title
Label '조립 예시: 게임 화면·실행 결과 아님. 모든 칸은 같은 사각형. 배경과 테두리 원화 별도 보존.' 20 45
Sprite 'map-v4-board' 24 80 248 200
# 길은 생성된 단색 조각만 늘려 조립한다.
for ($r=0;$r -lt 6;$r++) {
    for ($c=0;$c -lt 5;$c++) {
        Stretch 'map-v4-path-h' (142+$c*100) (167+$r*84) 64 6
    }
}
for ($c=0;$c -lt 6;$c++) {
    for ($r=0;$r -lt 5;$r++) {
        Stretch 'map-v4-path-v' (121+$c*100) (188+$r*84) 6 48
    }
}
for ($r=0;$r -lt 6;$r++) {
    for ($c=0;$c -lt 6;$c++) {
        $suffix='normal'
        if (($c -eq 0 -or $c -eq 5) -and ($r -eq 0 -or $r -eq 5)) { $suffix='corner' }
        if ($r -eq 5 -and $c -eq 0) { $suffix='start' }
        if ($r -eq 0 -and $c -eq 5) { $suffix='gate-finish' }
        if ($r -eq 2 -and $c -eq 2) { $suffix='center' }
        if ($r -eq 3 -and $c -eq 4) { $suffix='wall' }
        Sprite ('map-v4-cell-'+$suffix) (106+$c*100) (152+$r*84) 12 12
    }
}
Sprite 'map-v4-overlay-treasure' 306 236 12 12
Sprite 'map-v4-overlay-trap' 506 404 12 12
Sprite 'map-v4-overlay-bonus' 206 488 12 12
Sprite 'map-v4-destination-a' 406 320 12 12 2
Sprite 'map-v4-arrow-a-e' 360 320 12 12
Sprite 'map-v4-arrow-b-ne' 340 354 12 12
Sprite 'map-v4-arrow-c-se' 340 286 12 12
Label '칸·오버레이 (3배)' 805 83 -title
$tiles=@('cell-normal','cell-start','cell-center','cell-corner','cell-gate-finish','cell-wall','overlay-trap','overlay-treasure','overlay-bonus')
$labels=@('일반','출발','중앙','모서리','관문/완주','벽','함정','보물','보너스')
for ($i=0;$i -lt $tiles.Count;$i++) {
    $xx=805+($i%3)*146; $yy=128+[Math]::Floor($i/3)*86
    Sprite ('map-v4-'+$tiles[$i]) $xx $yy 12 12
    Label $labels[$i] $xx ($yy+40)
}
$dirs=@('e','se','s','sw','w','nw','n','ne')
$y=408
foreach ($route in @('a','b','c')) {
    Label ('경로 '+$route+' / E SE S SW W NW N NE') 805 $y
    for ($i=0;$i -lt 8;$i++) { Sprite ('map-v4-arrow-'+$route+'-'+$dirs[$i]) (805+$i*50) ($y+28) 12 12 }
    $y+=86
}
Label '단색 길 / 가로·세로·대각선' 24 720 -title
$j=0
foreach ($direction in @('h','v','ne','se')) { Sprite ('map-v4-path-'+$direction) (24+$j*92) 760 12 12; $j++ }
Label '예정 경로 / 세 가지 색' 24 820 -title
$y=860
foreach ($route in @('a','b','c')) {
    $j=0
    foreach ($direction in @('h','v','ne','se')) { Sprite ('map-v4-preview-'+$route+'-'+$direction) (24+$j*92) $y 12 12; $j++ }
    Label ('경로 '+$route) 425 $y
    $y+=64
}
Label '예정 도착지 / 각 4프레임 루프' 600 720 -title
$y=770
foreach ($route in @('a','b','c')) {
    Label ('경로 '+$route) 600 $y
    for ($i=0;$i -lt 4;$i++) { Sprite ('map-v4-destination-'+$route) (710+$i*74) $y 12 12 $i }
    $y+=90
}
Label '알파 0/255. 모든 게임용 색은 palette.json 16색 이내. 배경 원화와 리뷰 캔버스는 수치 집계에서 제외.' 24 1115
Save-New 'map-v4-sheet.png'

if ($Section -ne 'map') {
Canvas 1260 1900
Label '게임마스터 각시탈 v4 | 48×48 → 144×144 | 전체 동작' 20 15 -title
Label '프레임 왼쪽 → 오른쪽. 미감·탈 형태·동작 의미는 사용자가 판단. 아래 패널 예시는 9-slice 조립.' 20 48
$actions=@('idle','talk','laugh','tile-adjust','piece-control','pair-seal','warning')
$labels=@('대기 / 4','말하기 / 4','웃음 / 4','칸 특성 조정 / 6','말 배치·조종 / 6','패 간섭·페어 봉인 / 6','화남·경고 / 4')
for ($r=0;$r -lt 7;$r++) {
    $name='gm-v4-'+$actions[$r]
    $count=(Image-Asset $name).Width/48
    $y=95+$r*190
    Label $labels[$r] 20 ($y+14)
    for ($i=0;$i -lt $count;$i++) { Sprite $name (240+$i*165) $y 48 48 $i; Label ('F'+$i) (240+$i*165) ($y+148) }
}
Label '이벤트 아이콘 | 24×24 → 72×72' 20 1430 -title
$icons=@('tile-adjust','piece-move','pair-seal','probability','reward')
$labels=@('칸 조정','말 이동','페어 봉인','확률 변화','보상')
for ($i=0;$i -lt 5;$i++) { Sprite ('gm-v4-icon-'+$icons[$i]) (20+$i*150) 1480 24 24; Label $labels[$i] (20+$i*150) 1560 }
Label '9-slice 패널 | 48×48 원본 / inset 16 / 표시 opacity 192' 20 1620
Sprite 'gm-v4-event-panel' 20 1650 48 48
NineSlice 'gm-v4-event-panel' 210 1650 420 180 16 192
Label '9-slice 말풍선 | inset 8 / 꼬리 별도' 695 1620
Sprite 'gm-v4-speech-bubble' 695 1650 48 48
NineSlice 'gm-v4-speech-bubble' 875 1650 340 180 8
Sprite 'gm-v4-speech-tail' 900 1825 12 12
Label 'PNG 알파는 0/255. 반투명은 패널 표시 시 전체 opacity=192 적용이 필요함. 게임 코드는 변경하지 않음.' 20 1865
Save-New 'gm-v4-sheet.png'
}

foreach ($img in $script:cache.Values) { $img.Dispose() }
$script:font.Dispose(); $script:heading.Dispose(); $script:small.Dispose(); $script:brush.Dispose()
