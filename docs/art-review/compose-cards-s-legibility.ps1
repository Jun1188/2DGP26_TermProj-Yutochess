# 완성 리소스·기존 아이콘과 18px TTF를 합성한다. 아트 픽셀을 그리지 않는다.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$reviewRoot = if ($PSScriptRoot) { $PSScriptRoot } else { Join-Path (Get-Location) 'docs/art-review' }
$projectRoot = (Resolve-Path (Join-Path $reviewRoot '../..')).Path
$assetRoot = Join-Path $projectRoot 'docs/detailed-design/assets/pixel-v2'
$canvas = [System.Drawing.Bitmap]::new(744, 336)
$graphics = [System.Drawing.Graphics]::FromImage($canvas)
$graphics.Clear([System.Drawing.ColorTranslator]::FromHtml('#181E2E'))
$graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
$graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::Half
$graphics.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$cream = [System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml('#F6EEDC'))
$mint = [System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml('#ABE2B9'))
$font = [System.Drawing.Font]::new('Malgun Gothic', 18, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
$bold = [System.Drawing.Font]::new('Malgun Gothic', 18, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
$format = [System.Drawing.StringFormat]::GenericTypographic.Clone()
$format.Alignment = [System.Drawing.StringAlignment]::Center
$format.LineAlignment = [System.Drawing.StringAlignment]::Center
$format.FormatFlags = $format.FormatFlags -bor [System.Drawing.StringFormatFlags]::NoWrap
$names = @('card-face-s.png', 'card-face-s-selected.png', 'card-face-s-t2.png', 'card-face-s-t3.png', 'card-face-s-t4.png', 'card-face-s-joker.png', 'card-face-s-marked.png')
$labels = @('기본', '선택', '족보 2', '족보 3', '족보 4', '조커', '표식')
$line1 = @('나무', '대나무', '쌍둥이', '복주머니', '황룡', '조커', '표식')
$metrics = @()
for ($i = 0; $i -lt $names.Count; $i++) {
    $x = 30 + ($i % 6) * 120
    $y = 21 + [Math]::Floor($i / 6) * 168
    $image = [System.Drawing.Image]::FromFile((Join-Path $assetRoot $names[$i]))
    $graphics.DrawImage($image, [System.Drawing.Rectangle]::new($x, $y, 84, 126))
    $image.Dispose()
    $graphics.DrawString($line1[$i], $bold, $cream, [System.Drawing.RectangleF]::new($x + 6, $y + 4, 72, 30), $format)
    $graphics.DrawString('윷가락', $bold, $cream, [System.Drawing.RectangleF]::new($x + 6, $y + 31, 72, 30), $format)
    $iconName = if ($i -eq 5) { 'stick-joker.png' } elseif ($i -eq 6) { 'stick-marked.png' } else { 'stick-num-1.png' }
    $icon = [System.Drawing.Image]::FromFile((Join-Path $assetRoot $iconName))
    $graphics.DrawImage($icon, [System.Drawing.Rectangle]::new($x + 30, $y + 60, 24, 30))
    $icon.Dispose()
    $trait = if ($i -eq 5) { '만능' } elseif ($i -eq 6) { '빽도' } else { '앞 60%' }
    $traitBrush = if ($i -eq 5) { $cream } else { $mint }
    $graphics.DrawString($trait, $font, $traitBrush, [System.Drawing.RectangleF]::new($x + 6, $y + 88, 72, 30), $format)
    $graphics.DrawString($labels[$i], $font, $cream, [System.Drawing.RectangleF]::new($x - 10, $y + 128, 104, 24), $format)
    $measured = $graphics.MeasureString($line1[$i], $bold, 1000, $format)
    $metrics += [ordered]@{ file = $names[$i]; text = $line1[$i]; font = $bold.Name; pixel_size = 18; measured_width = [Math]::Round($measured.Width, 2); reserved_width = 72 }
}
# Reference back at the same 3x scale, for a direct visual comparison.
$back = [System.Drawing.Image]::FromFile((Join-Path $assetRoot 'card-back-s.png'))
$graphics.DrawImage($back, [System.Drawing.Rectangle]::new(150, 189, 84, 126))
$back.Dispose()
$graphics.DrawString('뒷면', $font, $cream, [System.Drawing.RectangleF]::new(140, 317, 104, 19), $format)
$canvas.Save((Join-Path $reviewRoot 'card-s-legibility.png'), [System.Drawing.Imaging.ImageFormat]::Png)
[System.IO.File]::WriteAllText((Join-Path $reviewRoot 'card-s-text-metrics.json'), ($metrics | ConvertTo-Json -Depth 4), [System.Text.UTF8Encoding]::new($true))
$format.Dispose(); $bold.Dispose(); $font.Dispose(); $mint.Dispose(); $cream.Dispose(); $graphics.Dispose(); $canvas.Dispose()
