Unicode true
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!ifdef QA
 !define ID "OpportunityRadar-Phase4-QA"
 !define TITLE "机会雷达 QA"
 OutFile "../../dist/Setup-QA.exe"
!else
 !define ID "OpportunityRadar"
 !define TITLE "机会雷达"
 OutFile "../../dist/Setup.exe"
!endif
!define REG "Software\Microsoft\Windows\CurrentVersion\Uninstall\${ID}"
!define LINK "${TITLE} (Windows)"
!define EXE "OpportunityRadar.exe"
Name "${TITLE}"
BrandingText "Opportunity Radar   /   1.10.0"
VIProductVersion "1.10.0.0"
VIAddVersionKey "ProductName" "Opportunity Radar"
VIAddVersionKey "FileDescription" "${TITLE} Windows 安装程序"
VIAddVersionKey "FileVersion" "1.10.0"
VIAddVersionKey "LegalCopyright" "Opportunity Radar contributors"
ShowInstDetails show
ShowUninstDetails show
!define MUI_ICON "../../build/radar.ico"
!define MUI_UNICON "../../build/radar.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "在这台电脑上安装${TITLE}"
!define MUI_WELCOMEPAGE_TEXT "安装后，双击桌面快捷方式即可打开科研和就业看板。$\r$\n$\r$\n仅为当前用户安装。程序默认只允许本机访问，手机连接需另行开启。$\r$\n$\r$\n升级会停止正在运行的雷达并备份本地数据，请先保存工作。"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\app\${EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "打开${TITLE}"
!define MUI_FINISHPAGE_TEXT "从桌面或开始菜单打开机会雷达。关闭浏览器后，后台服务会继续运行。要完全退出，请在控制中心选择「停止并退出」。"
!insertmacro MUI_PAGE_FINISH
!define MUI_UNCONFIRMPAGE_TEXT_TOP "将停止后台服务并移除程序和快捷方式。默认保留数据库、密钥、信源及备份。下一步可以选择是否永久删除这些数据。"
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "SimpChinese"

Var QADesktop
Var QAPrograms
Var Base
Var ProfileDir
Var LockHandle
Var Remaining
Var Purge

!macro Fail Text
 MessageBox MB_ICONSTOP|MB_OK "${Text}" /SD IDOK
 SetErrorLevel 2
 Abort
!macroend

!macro RequirePlain Path
 System::Call 'kernel32::GetFileAttributesW(w "${Path}") i.r0'
 ${If} $0 != -1
  IntOp $0 $0 & 0x400
  ${If} $0 != 0
   !insertmacro Fail "目标路径含有重定向链接，请检查安装目录。"
  ${EndIf}
 ${EndIf}
!macroend

!macro Common Prefix Init
Function "${Init}"
 SetShellVarContext current
 ${IfNot} ${RunningX64}
  !insertmacro Fail "请在 64 位 Windows 上安装。"
 ${EndIf}
 SetRegView 64
 StrCpy $Base "$LOCALAPPDATA"
 StrCpy $QADesktop "$DESKTOP"
 StrCpy $QAPrograms "$SMPROGRAMS"
 !ifdef QA
  StrCpy $Base "$LOCALAPPDATA\OR-Phase4-Sandbox"
  StrCpy $QADesktop "$Base\Desktop"
  StrCpy $QAPrograms "$Base\StartMenu"
  CreateDirectory "$QADesktop"
  CreateDirectory "$QAPrograms"
 !endif
 StrCpy $ProfileDir "$Base\OpportunityRadar"
 StrCpy $INSTDIR "$Base\Programs\OpportunityRadar"
 !insertmacro RequirePlain "$INSTDIR"
 !insertmacro RequirePlain "$INSTDIR\app"
 !insertmacro RequirePlain "$INSTDIR\stage"
 !insertmacro RequirePlain "$INSTDIR\previous"
 !insertmacro RequirePlain "$ProfileDir"
 !insertmacro RequirePlain "$ProfileDir\instance.lock"
 System::Call 'kernel32::SetEnvironmentVariableW(w "LOCALAPPDATA", w "$Base") i.r0'
 StrCmp $0 1 +2
   Abort
 System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\${ID}-Install") p.r0 ?e'
 Pop $1
 ${If} $1 == 183
 ${OrIf} $0 == 0
  !insertmacro Fail "已有安装或卸载任务正在进行，请稍后重试。"
 ${EndIf}
FunctionEnd

Function ${Prefix}CloseService
 DetailPrint "正在等待后台服务退出…"
 CreateDirectory "$ProfileDir"
 System::Call 'kernel32::GetFileAttributesW(w "$ProfileDir") i.r0'
 IntOp $0 $0 & 0x400
 ${If} $0 != 0
  !insertmacro Fail "数据目录为重定向链接或不可访问。未修改程序。"
 ${EndIf}
 StrCpy $Remaining 150
 retry:
 System::Call 'kernel32::CreateFileW(w "$ProfileDir\instance.lock", i 0xC0000000, i 0, p 0, i 4, i 0x00200000, p 0) p.r0 ?e'
 Pop $1
 StrCpy $LockHandle $0
 ${If} $LockHandle != -1
  Goto locked
 ${EndIf}
 ${If} $1 != 32
 ${OrIf} $Remaining == 0
  !insertmacro Fail "无法独占用户目录。请在控制中心停止服务，等待任务完成后重试。"
 ${EndIf}
 System::Call 'kernel32::CreateFileW(w "$ProfileDir\stop.request", i 0x40000000, i 7, p 0, i 4, i 0x00200000, p 0) p.r2'
 System::Call 'kernel32::CloseHandle(p r2)'
 Sleep 200
 IntOp $Remaining $Remaining - 1
 Goto retry
 locked:
 Delete "$ProfileDir\stop.request"
 Sleep 350
FunctionEnd

Function ${Prefix}Release
 System::Call 'kernel32::CloseHandle(p $LockHandle)'
 Delete "$ProfileDir\instance.lock"
 Delete "$ProfileDir\open.request"
 Delete "$ProfileDir\running.json"
 RMDir "$ProfileDir"
FunctionEnd
!macroend
!insertmacro Common "" ".onInit"
!insertmacro Common "un." "un.onInit"
!include "../../build/runtime-files.nsh"

Section "机会雷达"
 ${IfNot} ${FileExists} "$INSTDIR\radar.install"
  ${If} ${FileExists} "$INSTDIR\*.*"
  ${OrIf} ${FileExists} "$QADesktop\${LINK}.lnk"
  ${OrIf} ${FileExists} "$QAPrograms\${LINK}.lnk"
   !insertmacro Fail "安装目录或快捷方式已被占用，请检查后重试。"
  ${EndIf}
 ${EndIf}
 CreateDirectory "$INSTDIR"
 FileOpen $0 "$INSTDIR\radar.install" w
 FileWrite $0 "${ID}"
 FileClose $0
 ${If} ${FileExists} "$INSTDIR\stage\*.*"
  !insertmacro RemoveRuntime "stage"
  ${If} ${FileExists} "$INSTDIR\stage\*.*"
   !insertmacro Fail "暂存目录不为空。请先检查遗留文件。"
  ${EndIf}
 ${EndIf}
 SetOutPath "$INSTDIR\stage"
 File /r "../../dist/OpportunityRadar/*"
 SetOutPath "$INSTDIR"
 Call CloseService
 DetailPrint "正在校验并备份已有数据…"
 ClearErrors
 ExecWait '"$INSTDIR\stage\${EXE}" --setup-backup' $0
 ${If} ${Errors}
 ${OrIf} $0 != 0
  !insertmacro RemoveRuntime "stage"
  Call Release
  !insertmacro Fail "无法完成备份。请检查剩余空间和用户目录权限，原程序未替换。"
 ${EndIf}
 WriteUninstaller "$INSTDIR\Uninstall.new.exe"
 ${If} ${Errors}
  !insertmacro Fail "无法写入卸载程序，请检查磁盘空间。"
 ${EndIf}
 ${If} ${FileExists} "$INSTDIR\app\*.*"
  ClearErrors
  Rename "$INSTDIR\app" "$INSTDIR\previous"
  ${If} ${Errors}
   !insertmacro Fail "原程序正在使用，请退出后重试。"
  ${EndIf}
 ${EndIf}
 ClearErrors
 Rename "$INSTDIR\stage" "$INSTDIR\app"
 ${If} ${Errors}
  Rename "$INSTDIR\previous" "$INSTDIR\app"
  !insertmacro Fail "无法替换程序文件，请检查文件夹权限。"
 ${EndIf}
 System::Call 'kernel32::MoveFileExW(w "$INSTDIR\Uninstall.new.exe", w "$INSTDIR\Uninstall.exe", i 1) i.r0'
 ${If} $0 == 0
  Rename "$INSTDIR\app" "$INSTDIR\stage"
  Rename "$INSTDIR\previous" "$INSTDIR\app"
  !insertmacro Fail "无法注册卸载程序，请关闭旧窗口后重试。"
 ${EndIf}
 !insertmacro RemoveRuntime "previous"
 SetOutPath "$INSTDIR\app"
 ClearErrors
 CreateShortCut "$QADesktop\${LINK}.lnk" "$INSTDIR\app\${EXE}"
 CreateShortCut "$QAPrograms\${LINK}.lnk" "$INSTDIR\app\${EXE}"
 WriteRegStr HKCU "${REG}" "DisplayName" "${LINK}"
 WriteRegStr HKCU "${REG}" "DisplayVersion" "1.10.0"
 WriteRegStr HKCU "${REG}" "Publisher" "Opportunity Radar"
 WriteRegStr HKCU "${REG}" "InstallLocation" "$INSTDIR"
 WriteRegStr HKCU "${REG}" "DisplayIcon" "$INSTDIR\app\${EXE}"
 WriteRegStr HKCU "${REG}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
 WriteRegStr HKCU "${REG}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
 WriteRegDWORD HKCU "${REG}" "NoModify" 1
 WriteRegDWORD HKCU "${REG}" "NoRepair" 1
 ${If} ${Errors}
  !insertmacro Fail "无法创建快捷方式或卸载入口，请重新运行安装程序修复。"
 ${EndIf}
 Call Release
SectionEnd

Section "Uninstall"
 ${IfNot} ${FileExists} "$INSTDIR\radar.install"
  !insertmacro Fail "未找到当前用户的安装记录。"
 ${EndIf}
 StrCpy $Purge 0
 IfSilent keep
 MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "是否同时删除个人数据？$\r$\n$\r$\n选择「否」保留所有数据，下次安装仍可使用。选择「是」后还会再次确认。" IDNO keep
 StrCpy $Purge 1
 keep:
 Call un.CloseService
 ${If} $Purge == 1
  ClearErrors
  ExecWait '"$INSTDIR\app\${EXE}" --uninstall-personal-data' $0
  ${If} ${Errors}
  ${OrIf} $0 != 0
   !insertmacro Fail "未能完成数据清理，请检查目录权限。程序仍保留。"
  ${EndIf}
 ${EndIf}
 SetOutPath "$TEMP"
 !insertmacro RemoveRuntime "app"
 !insertmacro RemoveRuntime "stage"
 !insertmacro RemoveRuntime "previous"
 ${If} ${FileExists} "$INSTDIR\app\${EXE}"
  !insertmacro Fail "程序文件仍在使用，请关闭相关窗口后重试。"
 ${EndIf}
 Delete "$QADesktop\${LINK}.lnk"
 Delete "$QAPrograms\${LINK}.lnk"
 DeleteRegKey HKCU "${REG}"
 Delete "$INSTDIR\radar.install"
 Delete "$INSTDIR\Uninstall.new.exe"
 Delete "$INSTDIR\Uninstall.exe"
 RMDir "$INSTDIR"
 Call un.Release
SectionEnd
