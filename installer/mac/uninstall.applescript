-- Uninstall Negative Converter (RPI Photo Club)
-- Compiled into "Uninstall Negative Converter.app" by installer/mac/build_pkg.sh
-- and installed in /Applications/Utilities.

set appName to "Negative Converter"
set appId to "edu.rpi.photoclub.negconverter"
set appPath to "/Applications/Negative Converter.app"
set selfPath to POSIX path of (path to me)
set dlgTitle to "Uninstall " & appName

display dialog "This removes " & appName & " from your Mac." & return & return & ¬
	"Your photos and the .negconv.json edit files next to them are never touched." ¬
	buttons {"Cancel", "Uninstall"} default button "Uninstall" cancel button "Cancel" ¬
	with title dlgTitle with icon caution
set wipe to button returned of (display dialog ¬
	"Also remove your settings, saved-edit backups and preview cache?" & return & return & ¬
	"Keep them if you might install " & appName & " again." ¬
	buttons {"Keep Them", "Remove Them"} default button "Keep Them" with title dlgTitle)

if application id appId is running then
	try
		tell application id appId to quit
	end try
	repeat 20 times
		if not (application id appId is running) then exit repeat
		delay 0.25
	end repeat
end if

try
	do shell script "rm -rf " & quoted form of appPath & " " & quoted form of selfPath & ¬
		"; pkgutil --forget " & appId & " >/dev/null 2>&1; true" ¬
		with administrator privileges with prompt appName & " Uninstaller wants to remove the app."
on error errMsg number errNum
	if errNum is -128 then return -- password dialog cancelled
	display dialog "Couldn't remove " & appName & ":" & return & errMsg ¬
		buttons {"OK"} default button "OK" with title dlgTitle with icon stop
	return
end try

if wipe is "Remove Them" then
	do shell script "S=\"$HOME/Library/Application Support/RPI Photo Club\"; C=\"$HOME/Library/Caches/RPI Photo Club\"; " & ¬
		"rm -rf \"$S/Negative Converter\" \"$C/Negative Converter\"; rmdir \"$S\" \"$C\" 2>/dev/null; " & ¬
		"defaults delete 'com.rpi-photo-club.Negative Converter' >/dev/null 2>&1; " & ¬
		"rm -f \"$HOME/Library/Preferences/com.rpi-photo-club.Negative Converter.plist\"; true"
end if

display dialog appName & " has been removed." buttons {"OK"} default button "OK" with title dlgTitle
