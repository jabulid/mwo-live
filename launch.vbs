Option Explicit
' mwo-live launcher: start the local read-only board if needed and open an app window.
' Environment overrides: MWO_LIVE_PORT (default 17645), MWO_STATE, MWO_ROOT, MWO_LIVE_CONFIG.
Dim sh, fso, base, port, url, py, ok, http, chrome, edge, dir, sub, cand

Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)

port = Trim(sh.ExpandEnvironmentStrings("%MWO_LIVE_PORT%"))
If Len(port) = 0 Or Not IsNumeric(port) Then port = "17645"
url = "http://127.0.0.1:" & port & "/"

py = FindPythonw()
If Len(py) = 0 Then
  MsgBox "Python 3.10+ was not found. Install Python and add it to PATH, then try again.", 16, "mwo-live"
  WScript.Quit 1
End If

ok = False
On Error Resume Next
Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
http.setTimeouts 300, 300, 300, 500
http.Open "GET", url & "api/ping", False
http.Send
If Err.Number = 0 Then
  If http.Status = 200 Then ok = True
End If
Err.Clear
On Error GoTo 0

If Not ok Then
  sh.CurrentDirectory = base
  sh.Run """" & py & """ -m mwo_live", 0, False
  WScript.Sleep 900
End If

chrome = fso.BuildPath(sh.ExpandEnvironmentStrings("%ProgramFiles%"), "Google\Chrome\Application\chrome.exe")
edge = fso.BuildPath(sh.ExpandEnvironmentStrings("%ProgramFiles(x86)%"), "Microsoft\Edge\Application\msedge.exe")

If fso.FileExists(chrome) Then
  sh.Run """" & chrome & """ --app=" & url & " --window-size=1180,840 --window-position=120,60", 1, False
ElseIf fso.FileExists(edge) Then
  sh.Run """" & edge & """ --app=" & url & " --window-size=1180,840 --window-position=120,60", 1, False
Else
  sh.Run url, 1, False
End If

Function FindPythonw()
  Dim parts, d, localApp, progRoot
  parts = Split(sh.ExpandEnvironmentStrings("%PATH%"), ";")
  For Each d In parts
    If Len(Trim(d)) > 0 Then
      cand = fso.BuildPath(Trim(d), "pythonw.exe")
      If fso.FileExists(cand) Then FindPythonw = cand : Exit Function
    End If
  Next

  localApp = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%")
  If Len(localApp) > 0 Then
    progRoot = fso.BuildPath(localApp, "Programs\Python")
    If fso.FolderExists(progRoot) Then
      For Each sub In fso.GetFolder(progRoot).SubFolders
        cand = fso.BuildPath(sub.Path, "pythonw.exe")
        If fso.FileExists(cand) Then FindPythonw = cand : Exit Function
      Next
    End If
  End If

  For Each d In Array(sh.ExpandEnvironmentStrings("%ProgramFiles%"), sh.ExpandEnvironmentStrings("%ProgramFiles(x86)%"))
    If Len(d) > 0 And fso.FolderExists(d) Then
      For Each sub In fso.GetFolder(d).SubFolders
        If Left(sub.Name, 7) = "Python3" Then
          cand = fso.BuildPath(sub.Path, "pythonw.exe")
          If fso.FileExists(cand) Then FindPythonw = cand : Exit Function
        End If
      Next
    End If
  Next
  FindPythonw = ""
End Function
