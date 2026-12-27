# CODEGA Phone Backup

Windows üzerinden iPhone fotoğraflarını ve videolarını USB ile tek yönlü olarak NAS’a, harici diske veya yerel bir klasöre arşivler. Telefonda silinen dosyalar arşivde kalır.

[Windows kurulum dosyası](https://github.com/codegatr/codegaphonebackup/releases/latest/download/CODEGA-Setup.exe) · [Sürümler](https://github.com/codegatr/codegaphonebackup/releases)

![Örnek verilerle yedekleme ekranı](docs/home.png)

Pencereyi ekranınıza göre büyütebilir, Tab ve Shift+Tab ile kontroller arasında gezinebilir, Enter ile seçim yapabilirsiniz. Doluluk halkaları kullanılan alanı gösterir. Yedek hedefi kartına tıklayarak klasörleri yeniden sayabilir, Geçmiş satırlarına tıklayarak işlem ayrıntılarını okuyabilirsiniz.

## İlk kullanım

1. Windows 64 bit üzerinde kurulum dosyasını açın. Yazabildiğiniz bir yedek klasörü seçin.
2. iPhone’un kilidini açıp USB ile bağlayın. İstenirse bilgisayara güvenin. Kurulumda tek bir telefon eşleştirin.
3. **Şimdi yedekle** düğmesiyle aktarım başlatın veya USB bağlantısında otomatik başlatmayı etkinleştirin.
4. **Geçmiş** üzerinden işlem sonucuna ve uyarılara bakın. **Araçlar** içinde medya doğrulama, kopya raporu, derin tarama ve içe aktarma seçenekleri bulunur.

![Arşiv araçları](docs/tools.png)

## Kapsam ve gizlilik

- USB aktarımı yalnızca Windows’a sunulan medyayı kapsar. Fotoğraflar ve AAE düzenlemeleri Resimler’e, videolar Videolar’a gider. Normal tarama dosya yolu, cihaz, boyut ve tarih bilgilerini kullanır. Derin tarama içeriği yeniden okur.
- Apple’ın [Veriler ve Gizlilik](https://privacy.apple.com/) sayfasından alınan ZIP paketlerini Araçlar bölümünden seçebilirsiniz. iCloud eşzamanlaması gerekmez. Diğer dosyalar Apple Verileri klasöründe tutulur. İç içe ZIP dosyaları açılmaz.
- Rehber için VCF seçin. Cihaz arşivi için önce Apple Aygıtları ile şifreli bilgisayar yedeği oluşturun. Bu program mevcut yerel yedeği arşivler. iCloud cihaz yedeğini indirmez.
- Dosyalar hedefte ayrıca şifrelenmez. Windows oturumunuzun erişim izinlerini kullanır. Hedef klasörün erişimini sınırlayın. Gizli .kayit klasörünü ve cihaz yedeğinizin parolasını koruyun.
- Bir dosyayı silmeden önce arşivden gerçekten açıldığını ve ikinci kopyanız olduğunu kontrol edin.
- Ekran görüntülerindeki değerler örnektir. Şu anda yalnızca iPhone desteklenir.

## Yarım kalan yedeklemeler

Kabloyu yeniden bağlayıp telefonu açın. Hızlı tarama daha önce kaydedilmiş ve boyutu eşleşen dosyaları atlar. Son dosya yarım kaldıysa baştan aktarılır. Kaynak dosya değişmiş ancak boyut ve tarih aynı kalmışsa **Derin tara** seçeneğini kullanın.

**Medyayı doğrula** kayıtlı medyayı SHA-256 ile karşılaştırır. Eksik veya değişmiş dosyalar için sonraki taramada telefondan yeni bir kopya alınmaya çalışılır. Çakışan dosyalar korunur. Telefondan silinen veya yalnızca Apple paketinden gelmiş öğeler için özgün kaynağı tekrar sağlamanız gerekebilir. Hataları Raporlar klasöründe ve .kayit/sorunlar.txt içinde inceleyin.

## Güncellemeler

![Animasyonlu güncelleme akışı, örnek paket boyutları](docs/update.gif)

**Daha sonra** pencereyi kapatır. **İşlem bitince güncelle** seçeneği aktif yedekleme işleminin sonlanmasını bekler. Pencereyi bekleme aşamasında kapatmak sıradaki güncellemeyi iptal eder. İndirme başladıktan sonra kapatırsanız güncelleme arka planda devam eder. Yeni sürümü kullanmak için uygulamayı kapatıp tekrar açın.


Açılışta GitHub Releases üzerinden son sürüm denetlenir. Ağ hatası yedeklemeyi engellemez. Sol alttaki sürüm satırı elle denetleme ve güncelleme içindir. Kullanıcı onayından sonra beklenen depoya ait paket indirilir. Boyutu ve GitHub'ın bildirdiği SHA-256 değeri doğrulanır. Yeni sürüm sonraki açılışta çalışır. Önceki uygulama dosyası yerelde CODEGA-previous.bak adıyla tutulur. Bu doğrulama bir yayıncı imzası değildir. Kurulum dosyası kod imzasızdır.

## Geliştirme

Windows ve Python 3.14 için temiz bir sanal ortamda aşağıdaki komutları çalıştırın.

~~~powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python qa_export.py
python build.py
~~~

Çıktı dist/CODEGA-Setup.exe dosyasıdır. Kurulum ve USB izleyicisi aynı çalıştırılabilir dosyayı kullanır. device.py bağlantı ve kapasite sorgularını, scan_worker.py uygulamadan ayrılmış USB işlemini yönetir. Yeni bir cihaz türü için bu arayüzün yanında algılama, kurulum ve aktarım akışları da uyarlanmalıdır.

Yeni sürüm için CHANGELOG.md ve version.py dosyalarını güncelleyin. main dalında version.py değiştiğinde GitHub Actions testleri çalıştırır, paketi üretir ve aynı etiket daha önce yayımlanmamışsa GitHub Releases’a ekler.
