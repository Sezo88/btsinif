# BT Sınıf Asistanı - Windows Güvenlik Duvarı İnternet Engelleme Betiği (KVKK)
# Bu betiği PowerShell'i "Yönetici olarak çalıştır" diyerek bir kez çalıştırabilirsiniz.
# Uygulamanın kullandığı Python yorumlayıcısının dış ağa / internete çıkışını engeller,
# yalnızca bu bilgisayardaki (127.0.0.1) arayüz haberleşmesine izin verir.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$PyW = Join-Path $Root ".venv\Scripts\pythonw.exe"

foreach ($Exe in @($Py, $PyW)) {
    if (Test-Path $Exe) {
        $RuleName = "BTSinif_Internet_Engeli ($((Split-Path $Exe -Leaf)))"
        Remove-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
        # Yerel döngü (127.0.0.1) dışındaki tüm uzak adreslere giden bağlantıları engelle
        New-NetFirewallRule `
            -DisplayName $RuleName `
            -Direction Outbound `
            -Program $Exe `
            -Action Block `
            -RemoteAddress @("0.0.0.0-126.255.255.255", "128.0.0.0-255.255.255.255") `
            -Profile Any | Out-Null
        Write-Host "Kural eklendi: $RuleName -> $Exe" -ForegroundColor Green
    }
}
Write-Host "Tamamlandı. Uygulama artık yalnızca 127.0.0.1 (bu bilgisayar) ile konuşabilir." -ForegroundColor Cyan
