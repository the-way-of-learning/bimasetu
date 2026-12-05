# Generates the demo's audio with the built-in Windows speech engine (no downloads).
Add-Type -AssemblyName System.Speech
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$out = Join-Path $root "audio"

function Save-Speech($voice, $rate, $text, $file, $hz) {
  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
  $s.SelectVoice($voice)
  $s.Rate = $rate
  $fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo($hz, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
  $s.SetOutputToWaveFile((Join-Path $out $file), $fmt)
  $s.Speak($text)
  $s.Dispose()
}

# Customer (fake microphone input for the app): 16 kHz mono, what the app captures.
Save-Speech "Microsoft Zira Desktop" -1 "I am looking for life insurance for my family. If something happens to me, my husband and two children should get money. I want about fifty lakh rupees cover, and my budget is around ten thousand rupees a year." "needs.wav" 16000
Save-Speech "Microsoft Zira Desktop" -1 "Yes, I understood everything. It is all correct." "confirm.wav" 16000

# Narrator voice-over, one file per scene.
$vo = [ordered]@{
  "vo1" = "This is Sunita, a shopkeeper in Kanpur. Her family has no insurance. Her neighbour was promised money back from a term plan, and his B P never made it onto the form. When he claimed, it was his word against the agent's. India insures just three point seven percent of its G D P, and stories like his are why. What's missing is trust. Bima Setu puts it on record."
  "vo2" = "Amit starts a sale in Hinglish. With Sunita's consent, Bima Setu first records what she actually needs. That clip goes to the underwriter as proof behind the policy Amit recommends."
  "vo3" = "Now Bima Setu listens silently. Each sentence is transcribed and translated live, and the original audio stays as the record. Every must-explain point ticks when Amit explains it, and again when Sunita says it's clear. When he says, money back after twenty five years, it flags it in red, with the exact clause. When Sunita mentions B P tablets, it catches the form mismatch. And when Amit asks what's left, only he hears the answer. The A I never speaks to the customer."
  "vo4" = "Submission is locked on the server until every point is explained and every flag is fixed."
  "vo5" = "Sunita gets her policy in Hindi, in words the insurer approved. She hears each point again in Amit's own voice, and confirms in hers."
  "vo6" = "The underwriter sees it all in English. Her needs, every check with its clause, her voice, the whole conversation. The underwriter decides, not the A I. Then everything is sealed into one Trust Record, the same copy for both sides."
  "vo7" = "And insurers see where training is needed. Bima Setu. Bharosa, on record."
}
foreach ($k in $vo.Keys) { Save-Speech "Microsoft David Desktop" 0 $vo[$k] "$k.wav" 24000 }
Get-ChildItem $out | ForEach-Object { "{0} {1:N1}s" -f $_.Name, (($_.Length - 44) / ($(if ($_.Name -like 'vo*') {48000} else {32000}))) }
