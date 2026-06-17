@echo off
echo กำลังค้นหาไฟล์ที่มีข้อความ llama3.2...
findstr /s "llama3.2" *.* > found_files.txt
echo รายชื่อไฟล์ที่พบ:
type found_files.txt
echo.
echo กำลังเปลี่ยนข้อความในไฟล์...
powershell -Command "Get-ChildItem -Recurse | ForEach-Object { (Get-Content $_.FullName) -replace 'llama3.2', 'qwen3:30b' | Set-Content $_.FullName }"
echo เปลี่ยนข้อความแล้วในไฟล์ทั้งหมด