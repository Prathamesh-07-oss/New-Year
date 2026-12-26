# Shrinks everything in photos\ and packs the story into one file: Our-Story.html
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$parts = $PSScriptRoot
$root = Split-Path $parts
$utf8 = New-Object Text.UTF8Encoding($false)
$max = 1200   # raised below when there are only a few photos
$codec = [Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$opt = New-Object Drawing.Imaging.EncoderParameters(1)
$opt.Param[0] = New-Object Drawing.Imaging.EncoderParameter([Drawing.Imaging.Encoder]::Quality, [long]80)

function Get-Caption([string]$name) {
  $c = ($name -replace '^\d+[\s._-]+', '' -replace '[_]+', ' ' -replace '\s*\(\d+\)$', '').Trim()
  if ($c -match '(?i)^(img|dsc|dscn|pxl|vid|whatsapp|screenshot|snapchat|photo|image|picture|fb|received|inshot|picsart|signal|telegram)\b|^(img|dsc|pxl|p)\s?-?\d|\d{5,}|^[0-9a-f-]{16,}$') { return '' }
  if ($c -notmatch '\p{L}{2,}') { return '' }
  return $c
}
# Finds plain black/white bars (as in screenshots). A side is trimmed only if the opposite side has a bar too.
function Get-Crop($img) {
  $sw = 120; $sh = [Math]::Max(8, [int](120.0 * $img.Height / $img.Width))
  $s = New-Object Drawing.Bitmap($sw, $sh)
  $sg = [Drawing.Graphics]::FromImage($s); $sg.InterpolationMode = 'HighQualityBilinear'
  $sg.DrawImage($img, (New-Object Drawing.Rectangle(0, 0, $sw, $sh))); $sg.Dispose()
  $px = New-Object 'int[,]' $sw, $sh
  for ($y = 0; $y -lt $sh; $y++) { for ($x = 0; $x -lt $sw; $x++) { $c = $s.GetPixel($x, $y); $px[$x, $y] = [int](($c.R + $c.G + $c.B) / 3) } }
  $s.Dispose()
  function Test-Plain($fixed, $row, $from, $to) {
    $lo = 255; $hi = 0
    for ($i = $from; $i -lt $to; $i++) { if ($row) { $v = $px[$i, $fixed] } else { $v = $px[$fixed, $i] }; if ($v -lt $lo) { $lo = $v }; if ($v -gt $hi) { $hi = $v } }
    return (($hi - $lo) -le 12) -and ($hi -le 24 -or $lo -ge 236)
  }
  $t = 0; while ($t -lt $sh * 0.42 -and (Test-Plain $t $true 2 ($sw - 2))) { $t++ }
  $b = 0; while ($b -lt $sh * 0.42 -and (Test-Plain ($sh - 1 - $b) $true 2 ($sw - 2))) { $b++ }
  if ($t -lt $sh * 0.03 -or $b -lt $sh * 0.03) { $t = 0; $b = 0 }
  $l = 0; while ($l -lt $sw * 0.35 -and (Test-Plain $l $false ($t + 2) ($sh - $b - 2))) { $l++ }
  $r = 0; while ($r -lt $sw * 0.35 -and (Test-Plain ($sw - 1 - $r) $false ($t + 2) ($sh - $b - 2))) { $r++ }
  if ($l -lt 3 -or $r -lt 3) { $l = 0; $r = 0 }
  # one extra sample inside each trimmed edge, so no thin line is left behind
  if ($t) { $t++; $b++ }; if ($l) { $l++; $r++ }
  $kx = $img.Width / $sw; $ky = $img.Height / $sh
  return New-Object Drawing.Rectangle([int]($l * $kx), [int]($t * $ky), [int](($sw - $l - $r) * $kx), [int](($sh - $t - $b) * $ky))
}
function Get-Jpeg([string]$path) {
  $img = [Drawing.Image]::FromFile($path)
  try {
    if ($img.PropertyIdList -contains 274) {
      switch ([BitConverter]::ToUInt16($img.GetPropertyItem(274).Value, 0)) {
        2 { $img.RotateFlip('RotateNoneFlipX') }
        3 { $img.RotateFlip('Rotate180FlipNone') }
        4 { $img.RotateFlip('Rotate180FlipX') }
        5 { $img.RotateFlip('Rotate90FlipX') }
        6 { $img.RotateFlip('Rotate90FlipNone') }
        7 { $img.RotateFlip('Rotate270FlipX') }
        8 { $img.RotateFlip('Rotate270FlipNone') }
      }
    }
    $crop = Get-Crop $img
    if ($crop.Height -lt $img.Height -or $crop.Width -lt $img.Width) { Write-Host "  trimmed plain borders from $([IO.Path]::GetFileName($path))" }
    $k = [Math]::Min([double]1, [double]$max / [Math]::Max($crop.Width, $crop.Height))
    $w = [Math]::Max(1, [int]($crop.Width * $k)); $h = [Math]::Max(1, [int]($crop.Height * $k))
    $bmp = New-Object Drawing.Bitmap($w, $h)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.InterpolationMode = 'HighQualityBicubic'
    $g.PixelOffsetMode = 'HighQuality'
    $g.DrawImage($img, (New-Object Drawing.Rectangle(0, 0, $w, $h)), $crop, [Drawing.GraphicsUnit]::Pixel)
    $ms = New-Object IO.MemoryStream
    $bmp.Save($ms, $codec, $opt)
    $g.Dispose(); $bmp.Dispose()
    return [Convert]::ToBase64String($ms.ToArray())
  } finally { $img.Dispose() }
}

$files = @(Get-ChildItem -LiteralPath "$root\photos" -File -Recurse |
  Sort-Object { [regex]::Replace($_.FullName, '\d+', { param($m) $m.Value.PadLeft(20, '0') }) })
if ($files.Count -le 16) { $max = 1800 }
$items = New-Object Collections.Generic.List[string]
$skipped = @()
$gathering = ''   # optional photos\gathering.jpg, used only by the story version
foreach ($f in $files) {
  try {
    $ext = $f.Extension.ToLower()
    if ($ext -in '.jpg', '.jpeg', '.jfif', '.png', '.bmp', '.gif') { $src = 'data:image/jpeg;base64,' + (Get-Jpeg $f.FullName) }
    elseif ($ext -eq '.webp') { $src = 'data:image/webp;base64,' + [Convert]::ToBase64String([IO.File]::ReadAllBytes($f.FullName)) }
    else { $skipped += $f.Name; continue }
    if ($f.BaseName -eq 'gathering') { $gathering = "`nconst GATHERING = `"$src`";"; Write-Host "  added $($f.Name) as the opening story"; continue }
    $cap = ConvertTo-Json (Get-Caption $f.BaseName) -Compress
    $items.Add('{"c":' + $cap + ',"s":"' + $src + '"}')
    Write-Host "  added $($f.Name)"
  } catch { $skipped += $f.Name }
}
if ($items.Count -eq 0) {
  Write-Host 'No usable photos found. Put JPG, PNG or WEBP photos in the "photos" folder, then run this again.'
  if ($skipped) { Write-Host ('Could not use: ' + ($skipped -join ', ')) }
  exit 1
}
$js = "const PHOTOS = [`n" + ($items -join ",`n") + "`n];"

$msg = [IO.File]::ReadAllText("$root\message.js").Replace('</', '<\/')
$story = [IO.File]::ReadAllText("$root\story.js").Replace('</', '<\/')
Write-Host ''
foreach ($style in @(,@('story.html', 'story-fonts.css', 'Our-Story.html'))) {
  $html = [IO.File]::ReadAllText("$parts\$($style[0])")
  $css = [IO.File]::ReadAllText("$parts\$($style[1])")
  $html = $html.Replace('<link rel="stylesheet" href="' + $style[1] + '">', "<style>$css</style>")
  $html = $html.Replace('<script src="message.js"></script>', "<script>$msg</script>")
  $html = $html.Replace('<script src="story.js"></script>', "<script>$story</script>")
  $extra = if ($style[0] -eq 'story.html') { $gathering } else { '' }
  $html = $html.Replace('<script src="photos.js"></script>', "<script>$js$extra</script>")
  $snd = "$parts\sound.mp3"
  $sound = if (Test-Path $snd) { 'const SOUND = "' + [Convert]::ToBase64String([IO.File]::ReadAllBytes($snd)) + '";' } else { '' }
  $html = $html.Replace('<script src="sound.js"></script>', "<script>$sound</script>")
  $out = "$root\$($style[2])"
  [IO.File]::WriteAllText($out, $html, $utf8)
  Write-Host ("Made {0}: {1} photos, {2:N1} MB" -f $style[2], $items.Count, ((Get-Item $out).Length / 1MB))
}
if ($skipped) { Write-Host ('Skipped (save these as JPG first): ' + ($skipped -join ', ')) }
