@echo off
rem Builds ..\launcher.exe with the C# compiler that ships with Windows (.NET Framework 4).
cd /d "%~dp0"
set CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe
"%CSC%" /nologo /target:winexe /optimize+ /out:..\launcher.exe /win32icon:launcher.ico ^
  /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll /r:System.Core.dll ^
  Launcher.cs
if errorlevel 1 (echo BUILD FAILED & exit /b 1)
echo Built ..\launcher.exe
