Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")

BaseDir = FSO.GetParentFolderName(WScript.ScriptFullName)
PythonW = "C:\Users\Faari\AppData\Local\Programs\Python\Python312\pythonw.exe"
AppScript = FSO.BuildPath(BaseDir, "app.py")

If Not FSO.FileExists(PythonW) Then
    PythonW = "pythonw.exe"
End If

WshShell.CurrentDirectory = BaseDir
WshShell.Run Chr(34) & PythonW & Chr(34) & " " & Chr(34) & AppScript & Chr(34), 0, False
