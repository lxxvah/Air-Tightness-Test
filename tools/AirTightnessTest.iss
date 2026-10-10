; ============================================================
;  AirTightnessTest 安装程序脚本
;  用途：把 dist\AirTightnessTest\ 文件夹打成 Windows 安装包
; ============================================================

#define MyAppName        "泄气充气压力性能测试"
#define MyAppNameEn      "AirTightnessTest"
#define MyAppVersion     "1.1.0"
#define MyAppPublisher   "得鹿梦鱼"
#define MyAppExeName     "AirTightnessTest.exe"
#define MySourceDir      "dist\AirTightnessTest"
#define MyIconFile       "AirTightnessTest.ico"

[Setup]
AppId={{B8F2A3C1-4D5E-6F70-8A9B-0C1D2E3F4A5B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppNameEn}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename={#MyAppNameEn}_Setup_v{#MyAppVersion}
SetupIconFile={#MyIconFile}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyIconFile}
UninstallDisplayName={#MyAppName}
MinVersion=10.0

[Languages]
Name: "chinese"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标:"; Flags: checkedonce

[Files]
; 1. 整个 dist 文件夹原样复制到安装目录
Source: "{#MySourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; 2. 显式复制图标文件，供快捷方式使用（PyInstaller 默认不会把 .ico 复制进 dist）
Source: "{#MyIconFile}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; 开始菜单
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyIconFile}"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"

; 桌面
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyIconFile}"; Tasks: desktopicon

[Run]
; 安装完成后可选启动
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 卸载时把运行日志也删掉（用户数据，按需保留可删掉这段）
Type: filesandordirs; Name: "{app}\logs"