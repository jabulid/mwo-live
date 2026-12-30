Option Explicit
' Double-click entry for mwo-live. Safe to run repeatedly.
Dim sh, fso, base
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
sh.Run "wscript.exe """ & fso.BuildPath(base, "launch.vbs") & """", 0, False
