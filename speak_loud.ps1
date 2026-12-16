param([string]$Text = "", [int]$Rate = 2, [int]$Volume = 100, [string]$OutFile = "", [string]$Voice = "", [switch]$NoPlay, [switch]$Play)
# Zira speaks LOUD: render TTS to WAV, amplify to near-full scale (max 3x),
# then play. Volume 100 alone leaves her quiet — this actually boosts her.
# With -OutFile, the amplified WAV is ALSO saved there (for the phone push)
# instead of being deleted.
# -Voice: legacy knob kept for manual testing — empty = Mira/Zira
# (Oct 9 revert: the two-mouth David contract is retired; Mira speaks
# every call, GET OUT included, and its "!" carries the urgency). A
# missing voice name falls back to the default female selection — never
# a silent call.
$ErrorActionPreference = "SilentlyContinue"
if (-not $Text) { exit }

Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voiceSet = $false
if ($Voice) {
    try { $s.SelectVoice($Voice); $voiceSet = $true } catch {}
}
if (-not $voiceSet) {
    try { $s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Female) } catch {}
}
$s.Volume = [Math]::Max(0, [Math]::Min(100, $Volume))
$s.Rate = $Rate

$wav = Join-Path $env:TEMP ("zira_" + $PID + ".wav")
$s.SetOutputToWaveFile($wav)
$s.Speak($Text)
$s.Dispose()

if (Test-Path $wav) {
    try {
        $fs = [System.IO.File]::OpenRead($wav)
        $br = New-Object System.IO.BinaryReader($fs)
        $null = $br.ReadBytes(12)  # RIFF + size + WAVE
        $dataOff = -1; $dataLen = 0
        while ($fs.Position + 8 -le $fs.Length) {
            $id = [System.Text.Encoding]::ASCII.GetString($br.ReadBytes(4))
            $sz = $br.ReadUInt32()
            if ($id -eq "data") { $dataOff = $fs.Position; $dataLen = $sz; break }
            if ($sz -gt 0) { $null = $br.ReadBytes($sz) }
        }
        if ($dataOff -ge 0 -and $dataLen -gt 4) {
            $fs.Position = $dataOff
            $n = [int]($dataLen / 2)
            $samples = New-Object 'int[]' $n
            $peak = 1
            for ($i = 0; $i -lt $n; $i++) {
                $v = $br.ReadInt16()
                $samples[$i] = $v
                $a = [Math]::Abs($v); if ($a -gt $peak) { $peak = $a }
            }
            # The volume dial scales the normalization TARGET (Sep 21):
            # 100 -> the historical 95% full-scale loudness, 50 -> half
            # that, 0 -> silence. Without this, every render was boosted
            # to full scale and the dial did nothing to the phone-push WAV.
            $volTarget = 0.95 * ($s.Volume / 100.0)
            if ($volTarget -le 0) {
                $gain = 0.0
            } else {
                $gain = $volTarget * 32767 / $peak
                if ($gain -gt 3.0) { $gain = 3.0 }
            }
            if ($gain -gt 1.05) {
                for ($i = 0; $i -lt $n; $i++) {
                    $v = [int]($samples[$i] * $gain)
                    if ($v -gt 32767) { $v = 32767 } elseif ($v -lt -32768) { $v = -32768 }
                    $samples[$i] = $v
                }
                $fs.Position = $dataOff
                for ($i = 0; $i -lt $n; $i++) { $br = $null; }  # no-op guard
                $bw = New-Object System.IO.BinaryWriter($fs)
                foreach ($v in $samples) { $bw.Write([int16]$v) }
                $bw.Flush()
            }
        }
        $fs.Close()
    } catch {}

    # Copy the finished render to OutFile BEFORE PlaySync: the scanner's
    # phone-push attach polls for this file the moment it spawns us —
    # the push shouldn't wait through the spoken playback.
    if ($OutFile) {
        try { Copy-Item $wav $OutFile -Force } catch {}
    }
    if ($Play -and (-not $NoPlay)) {
        $player = New-Object System.Media.SoundPlayer($wav)
        $player.PlaySync()
    }
    Remove-Item $wav
}
