# Sits in front of Crimson's window on Windows, with the keyboard and the mouse: the menu, Windows' dialogs for projects and
# files, Explorer, and a key in the Credential Manager. For a computer that may be changed, such as one of GitHub's:
#   tests\test_window.ps1 [program] [folder for the pictures]
param([string]$Program = 'bin\crimson.exe', [string]$Out = 'out')
$ErrorActionPreference = 'Stop'
$Program = (Resolve-Path $Program).Path
$results = (New-Item -ItemType Directory $Out -Force).FullName
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
Add-Type -Namespace Native -Name User -MemberDefinition @'
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr window, System.Text.StringBuilder text, int room);
[DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
[DllImport("user32.dll")] public static extern void mouse_event(uint what, int x, int y, uint data, IntPtr extra);
'@
$ui = [System.Windows.Automation.AutomationElement]

function Save-Screen($name) {
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $img = [System.Drawing.Bitmap]::new($b.Width, $b.Height)
  [System.Drawing.Graphics]::FromImage($img).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
  $img.Save("$results\$name.png")
}
# What is in front: a dialog, when one is open.
function Get-Front { $t = [Text.StringBuilder]::new(256); [void][Native.User]::GetWindowText([Native.User]::GetForegroundWindow(), $t, 256); "$t" }
function Get-Title { $app.Refresh(); $app.MainWindowTitle }
function Wait-For($what, [scriptblock]$so) {
  $end = (Get-Date).AddSeconds(20)
  while ((Get-Date) -lt $end) { if (& $so) { "ok    $what" | Out-Host; return }; Start-Sleep -Milliseconds 200 }
  Save-Screen trouble
  throw "not so: $what. In front is '$(Get-Front)'."
}
# A dialog is ready for a name when its field has the keyboard.
function Wait-Dialog($title) {
  Wait-For "Windows asks: $title" { (Get-Front) -eq $title -and $ui::FocusedElement.Current.ControlType -eq [System.Windows.Automation.ControlType]::Edit }
  Start-Sleep 1
}
function Find($name) { $ui::FromHandle($main).FindFirst('Descendants', [System.Windows.Automation.PropertyCondition]::new($ui::NameProperty, $name)) }
function Push($name) {
  Wait-For "there is '$name'" { $script:it = Find $name; $it }
  $box = $it.Current.BoundingRectangle
  [void][Native.User]::SetCursorPos($box.X + $box.Width / 2, $box.Y + $box.Height / 2)
  Start-Sleep -Milliseconds 200
  foreach ($what in 2, 4) { [Native.User]::mouse_event($what, 0, 0, 0, 0) }
}
function Send($keys) { [System.Windows.Forms.SendKeys]::SendWait($keys); Start-Sleep -Milliseconds 300 }
function Write-Text($text) { Send ($text -replace '[+^%~(){}\[\]]', '{$0}') }
function Start-Crimson {
  $script:app = Start-Process $Program (@('app') + $args) -PassThru -NoNewWindow -RedirectStandardError "$results\app.log"
  $null = $app.Handle # or nobody knows how it ended
  Wait-For 'the window opens' { $app.Refresh(); $app.MainWindowHandle -ne 0 }
  $script:main = $app.MainWindowHandle
}
function Wait-End($what) {
  Wait-For $what { $app.HasExited }
  if ($app.ExitCode -or (Get-Item "$results\app.log").Length) { throw "It ended with $($app.ExitCode): $(Get-Content "$results\app.log")" }
}
function Get-Key { '{"account":"openai_api_key"}' | & $Program native secret }

# Not USERPROFILE: without the desktop in there, Windows' dialogs complain.
$person = "$env:PUBLIC\Jörg Test"
Remove-Item -Recurse -Force $person -ErrorAction SilentlyContinue
$videos = (New-Item -ItemType Directory "$person\Videos\Crimson").FullName
$env:LOCALAPPDATA = "$person\AppData\Local"
$env:CRIMSON_HOME = $videos
$harvest = "$videos\Ernte im März.crimson"

Start-Crimson
Wait-For 'the start screen is there' { Find 'New Project…' }
Push Menu
Push 'About Crimson'
Wait-For 'About says who made it' { Find 'Source code' }
Save-Screen about
Send '{ESC}'

Send '^n'
Wait-Dialog 'New Project'
Write-Text 'Ernte im März'
Save-Screen new
Send '~'
Wait-For 'it opens, and the window has its name' { (Get-Title) -eq 'Ernte im März - Crimson' }
Wait-For 'it is where it was put' { Test-Path "$harvest\projects\*\project.json" }

foreach ($name in 'Äpfel', 'Birnen') {
  $img = [System.Drawing.Bitmap]::new(640, 360)
  [System.Drawing.Graphics]::FromImage($img).Clear('IndianRed')
  $img.Save("$person\$name.png")
}
Send '^i'
Wait-Dialog 'Add footage, photos or sound'
Write-Text $person
Send '~'
Start-Sleep 2
Write-Text '"Äpfel.png" "Birnen.png"'
Save-Screen import
Send '~'
Wait-For 'both are clips now' { $p = Get-Content -Raw "$harvest\projects\*\project.json"; $p -match 'Äpfel' -and $p -match 'Birnen' }
Save-Screen project

Send '^+s'
Wait-Dialog 'Duplicate Project As'
Write-Text 'Zweite Fassung'
Save-Screen copy
Send '~'
Wait-For 'the copy opens' { (Get-Title) -eq 'Zweite Fassung - Crimson' }

Push Menu
Push 'Show in Explorer'
$shell = New-Object -ComObject Shell.Application
Wait-For 'Explorer shows it' { $shell.Windows() | ForEach-Object { $_.Document.SelectedItems() } | Where-Object Path -EQ "$videos\Zweite Fassung.crimson" }
Save-Screen explorer
$shell.Windows() | ForEach-Object { $_.Quit() }

Push Menu
Push 'Close Project Ctrl+W'
Wait-For 'the start screen has both' { (Find 'Show Ernte im März in Explorer') -and (Find 'Show Zweite Fassung in Explorer') }
Save-Screen recent
Send '^o'
Wait-Dialog 'Open Project'
Write-Text $harvest
Save-Screen open
Send '~'
Wait-For 'the first one opens again' { (Get-Title) -eq 'Ernte im März - Crimson' }

Send '^,'
Push 'Add key'
Wait-For 'a sheet asks for a key' { Find 'Save' }
Write-Text 'sk-one-of-a-test'
Save-Screen key
Send '~'
Wait-For 'Windows keeps the key' { (Get-Key) -eq 'sk-one-of-a-test' }
Push 'Manage'
Wait-For 'the sheet can forget it' { Find 'Forget saved key' }
Write-Text 'sk-two-of-a-test'
Send '~'
Wait-For 'another key takes its place' { (Get-Key) -eq 'sk-two-of-a-test' }
Save-Screen settings
Push 'Manage'
Push 'Forget saved key'
Wait-For 'it is forgotten' { !(Get-Key) }
Send '{ESC}'

Push Menu
Push 'About Crimson'
Push 'Source code'
Wait-For 'its link opens in the browser' { $script:browser = Get-CimInstance Win32_Process | Where-Object { $_.Name -ne 'rundll32.exe' -and $_.CommandLine -like '*github.com/designxdevelop/dxd-crimson*' }; $browser }
Stop-Process -Id $browser.ProcessId -Force -ErrorAction SilentlyContinue
[void]$app.CloseMainWindow()
Wait-End 'its close button closes it'

Start-Crimson "`"$harvest`""
Wait-For 'a command opens it with a project' { (Get-Title) -eq 'Ernte im März - Crimson' }
Push Menu
Send '^q'
Wait-End 'it quits'

# TEMPORARY: which way opens a file whose path has spaces, umlauts and forward slashes?
$there = "$person\Zwei Wörter"
New-Item -ItemType Directory $there | Out-Null
foreach ($n in 'rund vor', 'rund zurück', 'explorer') { Set-Content "$there\$n.txt" $n }
$run = "$env:SystemRoot\System32\rundll32.exe"
& $run 'url.dll,FileProtocolHandler' ("$there\rund vor.txt" -replace '\\', '/')
Start-Sleep 4
& $run 'url.dll,FileProtocolHandler' "$there\rund zurück.txt"
Start-Sleep 4
& "$env:SystemRoot\explorer.exe" "$there\explorer.txt"
Start-Sleep 5
Save-Screen opened
Get-Process | Where-Object MainWindowTitle | Format-Table Name, MainWindowTitle | Out-String | Out-Host
Get-CimInstance Win32_Process | Where-Object CommandLine -like '*Zwei W*' | Format-List Name, CommandLine | Out-String | Out-Host
