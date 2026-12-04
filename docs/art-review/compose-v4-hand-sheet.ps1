# 생성 PNG를 최근접 배율로 배치한다. 그림을 새로 만들지 않는다.
param([switch]$RefreshOwn)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$manifestPath = Join-Path $root 'docs/detailed-design/assets/pixel-v2/manifest-v4-hand.json'
$manifest = Get-Content -Encoding UTF8 -LiteralPath $manifestPath | ConvertFrom-Json
$outPath = Join-Path $PSScriptRoot 'v4-hand-slot-sheet.png'
if ((Test-Path -LiteralPath $outPath) -and -not $RefreshOwn) { throw "기존 파일 보존: $outPath" }
$canvas = [Drawing.Bitmap]::new(1850, 4300)
$g = [Drawing.Graphics]::FromImage($canvas)
$g.Clear([Drawing.ColorTranslator]::FromHtml('#181E2E'))
$g.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
$g.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::Half
$font = [Drawing.Font]::new('Malgun Gothic', 11, [Drawing.FontStyle]::Regular, [Drawing.GraphicsUnit]::Pixel)
$labelFont = [Drawing.Font]::new('Malgun Gothic', 15, [Drawing.FontStyle]::Regular, [Drawing.GraphicsUnit]::Pixel)
$titleFont = [Drawing.Font]::new('Malgun Gothic', 23, [Drawing.FontStyle]::Bold, [Drawing.GraphicsUnit]::Pixel)
$white = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml('#F6EEDC'))
$mint = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml('#ABE2B9'))
$shade = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml('#22304A'))
$script:y = 20

function Text([string]$s, [int]$x, [int]$y, $f=$font, $brush=$white) {
    $g.DrawString($s, $f, $brush, [single]$x, [single]$y)
}

function Load([string]$name) {
    $a = $manifest.assets | Where-Object { (Split-Path $_.path -Leaf) -eq $name } | Select-Object -First 1
    if (-not $a) { throw "목록에 없는 이미지: $name" }
    return [Drawing.Bitmap]::new((Join-Path $root $a.path))
}

function Image($b, [int]$x, [int]$y, [int]$w, [int]$h) {
    $g.DrawImage($b, [Drawing.Rectangle]::new($x,$y,$w,$h), 0,0,$b.Width,$b.Height,[Drawing.GraphicsUnit]::Pixel)
}

function Nine($b,[int]$x,[int]$y,[int]$w,[int]$h,[int[]]$corners,[int]$scale=1) {
    $l,$t,$r,$bot=$corners
    $sx=@(0,$l,($b.Width-$r),$b.Width)
    $sy=@(0,$t,($b.Height-$bot),$b.Height)
    $dx=@($x,($x+$l*$scale),($x+$w-$r*$scale),($x+$w))
    $dy=@($y,($y+$t*$scale),($y+$h-$bot*$scale),($y+$h))
    for($j=0;$j -lt 3;$j++) { for($i=0;$i -lt 3;$i++) {
        $g.DrawImage($b,[Drawing.Rectangle]::new($dx[$i],$dy[$j],($dx[$i+1]-$dx[$i]),($dy[$j+1]-$dy[$j])),
            $sx[$i],$sy[$j],($sx[$i+1]-$sx[$i]),($sy[$j+1]-$sy[$j]),[Drawing.GraphicsUnit]::Pixel)
    }}
}

function Section([string]$name) {
    Text $name 20 $script:y $labelFont $mint
    $script:y += 29
}

function Row([string[]]$names,[int]$gap=22) {
    $x=20; $rowHeight=0
    foreach($name in $names) {
        $a=$manifest.assets | Where-Object { (Split-Path $_.path -Leaf) -eq $name } | Select-Object -First 1
        $w=[int]$a.source_size[0]*[int]$a.display_scale
        $h=[int]$a.source_size[1]*[int]$a.display_scale
        if($x+$w -gt 1830) { $script:y += $rowHeight+45; $x=20; $rowHeight=0 }
        Text ($name -replace '^v4-','') $x $script:y
        $b=Load $name
        Image $b $x ($script:y+18) $w $h
        $b.Dispose()
        Text ("{0}x{1} / {2}f / x{3}" -f $a.frame_size[0],$a.frame_size[1],$a.frames,$a.display_scale) $x ($script:y+20+$h)
        $x += [Math]::Max($w,110)+$gap
        $rowHeight=[Math]::Max($rowHeight,$h)
    }
    $script:y += $rowHeight+55
}

Text '윷토체스 작업 A / v4 손패·슬롯·소지품' 20 $script:y $titleFont
$script:y += 34
Text '정적 리소스 조립 / 미감 판정 없음 / 모션은 왼쪽 → 오른쪽 / 게임 실행 화면 아님' 20 $script:y $labelFont
$script:y += 37

Section '01  옻칠 카드 8종 · 원본 126×122 · 1배'
$variants=@('base','joker','marked','selected','t2','t3','t4','recommended')
Row ($variants | ForEach-Object { "card-v4-$_.png" }) 45
Section '02  같은 카드의 126×60 compact 9-slice 표시 · 글자/아이콘 없는 바탕'
$x=20
foreach($v in $variants) {
    $b=Load "card-v4-$v.png"
    Text $v $x $script:y
    Nine $b $x ($script:y+18) 126 60 @(25,20,25,20)
    $b.Dispose(); $x+=171
}
$script:y+=93

Section '03  카드 미니 버튼 · 19×9 → 57×27 · 글자는 코드 오버레이'
foreach($state in @('','-hot','-disabled')) {
    Row (@('select','reroll','lock','unlock') | ForEach-Object { "v4-hand-btn-$_$state.png" }) 55
}
Row @('v4-icon-lock.png','v4-icon-unlock.png','v4-icon-joker-knot.png') 65

Section '04  조합 바탕 예시 · 6개 이름은 리뷰용 글자 오버레이 · 3등급 공유'
$comboNames=@('페어','투페어','트리플','스트레이트','포카드','조커 포함')
$tiers=@(1,1,2,2,3,3)
foreach($mode in @('current','recommended')) {
    $x=20
    for($i=0;$i -lt 6;$i++) {
        $b=Load "v4-combo-$mode-g$($tiers[$i]).png"
        Text "$mode / g$($tiers[$i])" $x $script:y
        Image $b $x ($script:y+18) 288 72
        $textFont=[Drawing.Font]::new('Malgun Gothic',18,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Pixel)
        $textBrush=[Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml('#181E2E'))
        Text $comboNames[$i] ($x+70) ($script:y+41) $textFont $textBrush
        $textFont.Dispose(); $textBrush.Dispose(); $b.Dispose(); $x+=301
    }
    $script:y+=105
}
Section '05  현재/추천 조합 등장 · 각 6프레임 · 96×24 → 288×72'
foreach($mode in @('current','recommended')) { foreach($tier in 1..3) {
    Row @("v4-combo-$mode-g$tier-enter.png")
}}

Section '06  슬롯 정적 조립 · 몸체 486×156 (할당 488×156) · 릴 63×96'
$slotY=$script:y
$body=Load 'v4-slot-body.png'
$bodyInfo=$manifest.assets | Where-Object { $_.path -like '*/v4-slot-body.png' }
$holes=@($bodyInfo.reel_windows_native)
for($i=0;$i -lt $holes.Count;$i++) {
    $reel=Load @('v4-slot-front-o.png','v4-slot-back-x.png','v4-slot-locked.png','v4-slot-empty.png')[$i]
    $hole=$holes[$i]
    Image $reel (20+[int]$hole[0]*3) ($slotY+[int]$hole[1]*3) ([int]$hole[2]*3) ([int]$hole[3]*3)
    $reel.Dispose()
}
Image $body 20 $slotY 486 156
$body.Dispose()
$lever=Load 'v4-slot-lever-idle.png'
Image $lever (20+390) ($slotY+6) 72 144
$lever.Dispose()
Text '창 좌표는 manifest의 reel_windows_native 참조' 540 ($slotY+16) $labelFont
Text '오른쪽 레버는 별도 레이어 / 좌표는 왼쪽 위 기준' 540 ($slotY+45) $labelFont
Text '스크린샷이 아닌 리소스 조립 예시' 540 ($slotY+74) $labelFont
$script:y+=177
Row @('v4-slot-empty.png','v4-slot-filled.png','v4-slot-locked.png','v4-slot-front-o.png','v4-slot-back-x.png') 55
Row @('v4-slot-reel-spin.png')

Section '07  레버 · 대기 / 잡기 / 당김 8f / 복귀 2f / 사용 가능 4f · 프레임 24×48, 3배'
Row @('v4-slot-lever-idle.png','v4-slot-lever-grab.png','v4-slot-lever-pull.png','v4-slot-lever-return.png','v4-slot-lever-ready.png')

Section '08  인벤토리 패널 9-slice / 아이템 칸 / 소지품 16×16·상점 32×32, 모두 3배'
Row @('v4-inventory-panel.png','v4-inventory-slot.png','v4-item-potion-shop.png','v4-item-potion-large-shop.png','v4-item-luck-shop.png','v4-item-attack-charm-shop.png','v4-item-defense-charm-shop.png')
Row @('v4-item-potion.png','v4-item-potion-large.png','v4-item-luck.png','v4-item-attack-charm.png','v4-item-defense-charm.png') 50

Section '09  소지품 사용 · 회복 / 행운 / 공격 · 각 6프레임, 32×32, 3배'
Row @('v4-fx-use-heal.png','v4-fx-use-luck.png','v4-fx-use-attack.png') 20
Section '10  추천 연결 리본 6f / 카드 착지 6f · 3배'
Row @('v4-fx-recommend-ribbon.png')
Row @('v4-fx-card-land.png')
Section '11  덱 클릭 강조 4f · 프레임 102×138, 1배 · 덱 커버 94×130용'
Row @('v4-fx-deck-ready.png')
Text '치수·팔레트·알파 수치는 manifest-v4-hand.json / 전체 파일 목록은 v4-hand-files.md' 20 $script:y $labelFont
$script:y+=30
Text '재생·루프 연결·실제 코드 글자·compact 가독성·게임 통합 확인은 사용자에게 맡깁니다.' 20 $script:y $labelFont
$script:y+=35
if($script:y -gt $canvas.Height) { throw "리뷰 시트 높이 초과: $script:y" }
$final=$canvas.Clone([Drawing.Rectangle]::new(0,0,$canvas.Width,$script:y),[Drawing.Imaging.PixelFormat]::Format32bppArgb)
$final.Save($outPath,[Drawing.Imaging.ImageFormat]::Png)
$final.Dispose(); $g.Dispose(); $canvas.Dispose()
$font.Dispose(); $labelFont.Dispose(); $titleFont.Dispose(); $white.Dispose(); $mint.Dispose(); $shade.Dispose()
Write-Output "리뷰 시트: $outPath / 1850 x $script:y"
