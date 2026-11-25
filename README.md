# BT Sınıfı Akıllı Kapı & Yapay Zeka Sınıf Asistanı

Bilişim Teknolojileri sınıfları için **tamamen yerel (çevrimdışı / KVKK uyumlu)** çalışan yüz tanıma, otomatik yoklama, ders programı ve sesli etkileşimli yapay zeka asistanı.

## Özellikler
- **Yüksek Doğruluklu Yüz Tanıma:** InsightFace `SCRFD-10G` (algılama) + `ArcFace ResNet100 / Glint360K` (tanıma), ONNX Runtime DirectML ile NVIDIA / AMD / Intel dahili GPU hızlandırmalı.
- **Akıllı Tahta (Kiosk) Yapay Zeka Ekranı:** Öğrencilerin kamera görüntüsünü yansıtmadan, ses şiddetine duyarlı 3B enerji küresi animasyonu, hoş geldin mesajları, doğum günü kutlaması ve canlı mikrofon durumu göstergesi.
- **Minik Neşeli Robot Sesi & Türkçe Konuşma Tanıma:** `Piper TTS` + özel çocuk dostu robot DSP efektleri ve `Vosk` ile çevrimdışı Türkçe sesli komut algılama.
- **Yerel Yapay Zeka Beyni (Ollama):** Canlı kamera ve sınıf yoklama bağlamıyla entegre; öğretmeni ("Kralım/Sultanım" modu) ve öğrencileri tanıyan esprili Türkçe sohbet.
- **Ders Programı & Otomatik Yoklama:** Zil saatleri, haftalık ders programı, gelmeyenleri tek bakışta görme / sesli okutma ve Excel'e aktarma.
- **KVKK & Gizlilik:** Yalnızca `127.0.0.1` üzerinde çalışır, otomatik saklama süresi temizliği ve Windows Güvenlik Duvarı internet engelleme betiği (`scripts/kvkk_guvenlik_duvari.ps1`) içerir.

## Kurulum (Yeni Bilgisayarda)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\kurulum.ps1
```
Ardından `baslat.bat` dosyasına çift tıklayarak çalıştırabilirsiniz.
