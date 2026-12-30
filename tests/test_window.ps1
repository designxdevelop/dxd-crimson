# Sits in front of Crimson's window on Windows, with the keyboard and the mouse: the menu, Windows' dialogs for projects and
# files, Explorer, and a key in the Credential Manager. For a computer that may be changed, such as one of GitHub's:
#   tests\test_window.ps1 [console program] [folder for the pictures] [-WindowProgram path\to\Crimson.exe]
param([string]$Program = 'bin\crimson.exe', [string]$Out = 'out', [string]$WindowProgram = $Program)
$ErrorActionPreference = 'Stop'
$Program = (Resolve-Path $Program).Path
$WindowProgram = (Resolve-Path -LiteralPath $WindowProgram).Path
$results = (New-Item -ItemType Directory $Out -Force).FullName
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
Add-Type -Namespace Native -Name User -MemberDefinition @'
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr window, System.Text.StringBuilder text, int room);
[DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
[DllImport("user32.dll")] public static extern void mouse_event(uint what, int x, int y, uint data, IntPtr extra);
[StructLayout(LayoutKind.Sequential)] public struct Gui { public int size, flags; public IntPtr active, focus, capture, menu, move, caret; public int left, top, right, bottom; }
[DllImport("user32.dll")] public static extern bool GetGUIThreadInfo(int thread, ref Gui gui);
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr window, uint what, IntPtr room, System.Text.StringBuilder text);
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
function Wait-For($what, [scriptblock]$so, $seconds = 20) {
  $end = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $end) { if (& $so) { "ok    $what" | Out-Host; return }; Start-Sleep -Milliseconds 200 }
  Save-Screen trouble
  throw "not so: $what. In front is '$(Get-Front)'."
}
# What the field with the caret says, nothing at all without one.
function Get-Field {
  $gui = [Native.User+Gui]::new()
  $gui.size = [Runtime.InteropServices.Marshal]::SizeOf($gui)
  if (![Native.User]::GetGUIThreadInfo(0, [ref]$gui) -or $gui.caret -eq 0) { return }
  $t = [Text.StringBuilder]::new(1024); [void][Native.User]::SendMessage($gui.caret, 13, 1024, $t); "$t"
}
# A dialog is ready for a name when the caret is in its field.
function Wait-Dialog($title) { Wait-For "Windows asks: $title" { (Get-Front) -eq $title -and $null -ne (Get-Field) } }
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
# A dialog empties its field when it has read its folder, so perhaps in the middle of the name.
function Write-Name($text) { Wait-For "it takes $text" { Send '^a'; Write-Text $text; Start-Sleep 1; (Get-Field) -eq $text } }
function Start-Crimson {
  # In a package the console launcher opens the GUI and exits. Track the process that owns the window.
  $script:app = Start-Process $WindowProgram (@('app') + $args) -PassThru -NoNewWindow -RedirectStandardError "$results\app.log"
  $null = $app.Handle # or nobody knows how it ended
  Wait-For 'the window opens' {
    $app.Refresh()
    if ($app.HasExited) { throw "$WindowProgram exited before opening a window (exit $($app.ExitCode)). $(Get-Content "$results\app.log")" }
    $app.MainWindowHandle -ne 0
  }
  $script:main = $app.MainWindowHandle
}
function Wait-End($what) {
  Wait-For $what { $app.HasExited }
  if ($app.ExitCode -or (Get-Item "$results\app.log").Length) { throw "It ended with $($app.ExitCode): $(Get-Content "$results\app.log")" }
}
# The first Add key button belongs to Gemini, the default provider.
function Get-Key { '{"account":"gemini_api_key"}' | & $Program native secret }

# Not USERPROFILE: without the desktop in there, Windows' dialogs complain.
$person = "$env:PUBLIC\Jörg Test"
Remove-Item -Recurse -Force $person -ErrorAction SilentlyContinue
$videos = (New-Item -ItemType Directory "$person\Videos\Crimson").FullName
$env:LOCALAPPDATA = "$person\AppData\Local"
$env:CRIMSON_HOME = $videos
if ((Test-Path "$env:USERPROFILE\.local\bin\claude.exe") -or (Test-Path "$env:USERPROFILE\.claude\local\claude.exe")) {
  throw 'Run this test on a clean runner without Claude Code'
}
python -X utf8 "$PSScriptRoot\stand_in.py" --install $person
if ($LASTEXITCODE) { throw 'The local Claude stand-in could not be built' }
$env:Path = "$person;$env:Path"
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
Write-Name 'Ernte im März'
Save-Screen new
Send '~'
Wait-For 'it opens, and the window has its name' { (Get-Title) -eq 'Ernte im März - Crimson' }
Wait-For 'it is where it was put' { Test-Path "$harvest\projects\*\project.json" }

foreach ($name in 'Äpfel', 'Birnen') {
  $img = [System.Drawing.Bitmap]::new(640, 360)
  $color = if ($name -eq 'Äpfel') { 'IndianRed' } else { 'DarkSeaGreen' }
  [System.Drawing.Graphics]::FromImage($img).Clear($color)
  $img.Save("$person\$name.png")
}
Send '^i'
Wait-Dialog 'Import media, 3D models or HDR lighting'
Write-Name $person
Send '~'
Start-Sleep 2
Write-Name '"Äpfel.png" "Birnen.png"'
Save-Screen import
Send '~'
Wait-For 'both are clips now' { $p = Get-Content -Raw "$harvest\projects\*\project.json"; $p -match 'Äpfel' -and $p -match 'Birnen' }
Wait-For 'both are being made' { Find 'Making 2 clips' }
Wait-For 'both are made' { !(Find 'Making 2 clips') -and !(Find 'Making 1 clip') } 180
Save-Screen project

# Aim below the empty overlay lane, inside the first clip.
Wait-For 'the overlay lane is empty' { $script:lane = Find 'Add a video or picture on top'; $lane }
$bounds = $lane.Current.BoundingRectangle
[void][Native.User]::SetCursorPos($bounds.X + $bounds.Width / 2, $bounds.Bottom + 35)
foreach ($what in 8, 16) { [Native.User]::mouse_event($what, 0, 0, 0, 0) }
Wait-For 'right-click opens the clip menu' { Find 'Put on top of the video' }
Start-Sleep -Milliseconds 250 # allow the desktop to present the accessible controls
Save-Screen clip-menu
Send '{ESC}'
Wait-For 'Escape closes the clip menu' { !(Find 'Put on top of the video') }
Push 'Claude Code'
Wait-For 'Claude received the selected clip and its workspace' {
  (Test-Path "$person\agent.json") -and (Get-Content -Raw "$person\agent.json" | ConvertFrom-Json) -eq 'Ernte im März: Äpfel'
}
Wait-For 'the test terminal closed' { (Get-Front) -eq 'Ernte im März - Crimson' }
function Get-ClipCount { (Get-Content -Raw "$harvest\projects\*\project.json" | ConvertFrom-Json).shots.Count }
Send '^a'
Send '^d'
Wait-For 'both clips were duplicated' { (Get-ClipCount) -eq 4 }
Send '^z'
Wait-For 'one undo removed both copies' { (Get-ClipCount) -eq 2 }

Send '^+s'
Wait-Dialog 'Duplicate Project As'
Write-Name 'Zweite Fassung'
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
Write-Name $harvest
Send '~' # goes into the folder
Start-Sleep 2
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
# The viewer's FFmpeg ends a moment after Crimson.
Wait-For 'nothing is left of it' { Remove-Item -Recurse -Force $person -ErrorAction SilentlyContinue; !(Test-Path $person) } 120
