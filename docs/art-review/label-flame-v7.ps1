# 비교 이미지의 설명 글자만 합성한다. 스프라이트에는 그리지 않는다.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$previewPath = Join-Path $PSScriptRoot 'flame-v7-preview.png'
$sourceImage = [System.Drawing.Image]::FromFile($previewPath)
$canvas = New-Object System.Drawing.Bitmap($sourceImage.Width, $sourceImage.Height)
$graphics = [System.Drawing.Graphics]::FromImage($canvas)
$graphics.DrawImageUnscaled($sourceImage, 0, 0)
$sourceImage.Dispose()
$font = New-Object System.Drawing.Font('Consolas', 22, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
$small = New-Object System.Drawing.Font('Consolas', 16, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
$cream = New-Object System.Drawing.SolidBrush([System.Drawing.ColorTranslator]::FromHtml('#F6EEDC'))
$mint = New-Object System.Drawing.SolidBrush([System.Drawing.ColorTranslator]::FromHtml('#82BB9D'))
$graphics.DrawString('v2.1 / shape reference', $font, $cream, 24, 15)
$graphics.DrawString('v6 / rejected', $font, $cream, 432, 15)
$graphics.DrawString('v7 / selected', $font, $cream, 864, 15)
$graphics.DrawString('Rows: t1 / t2 / t3     YUT + CELL     3x nearest     Static art comparison', $small, $mint, 24, 588)
$graphics.Dispose()
$canvas.Save($previewPath, [System.Drawing.Imaging.ImageFormat]::Png)
$canvas.Dispose()
$font.Dispose()
$small.Dispose()
$cream.Dispose()
$mint.Dispose()
