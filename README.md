# AWS Serverless URL Shortener

Bu proje, Amazon Web Services (AWS) üzerinde sunucusuz (serverless) mimariyle geliştirilmiş bir URL kısaltma ve tıklama sayacı (click counter) uygulamasıdır. Sanal makine (EC2/VM) yönetimine, web sunucusu kurulumuna veya sürekli açık tutulan sunucu süreçlerine ihtiyaç duymadan; API Gateway, AWS Lambda ve Amazon DynamoDB bileşenlerini olay tabanlı (event-driven) olarak bir araya getirir.

Tüm kaynaklar **Europe (Stockholm) (`eu-north-1`)** bölgesinde konumlandırılmıştır.

## Özellikler ve Çalışma Mantığı

### 1. Kısa URL Oluşturma (`POST /shorten` veya `POST /`)
- İstemciden JSON gövdesinde `url` alanı alır.
- Geçersiz JSON gelirse `400` (`{"error": "Gecersiz JSON govdesi"}`), `url` alanı boş veya eksikse `400` (`{"error": "url alani zorunludur"}`) döndürür.
- URL `http://` veya `https://` ile başlamıyorsa başına otomatik olarak `https://` ekler.
- `string.ascii_letters + string.digits` karakter kümesinden varsayılan 6 karakterlik rastgele `short_code` üretir ve DynamoDB'de çakışma (`Item` varlığı) kontrolü yapar.
- `short_code`, `long_url` ve `clicks: 0` değerlerini DynamoDB tablosuna kaydedip `201 Created` ile `short_code`, `short_url`, `long_url` ve `clicks` bilgilerini döner.

### 2. Yönlendirme ve Bağımsız Tıklama Sayacı (`GET /{code}`)
- İstenen `short_code` kaydını DynamoDB'de arar.
- Kayıt bulunamazsa `404` durum kodu ve `{"error": "Kisa kod bulunamadi"}` yanıtını döndürür.
- Kayıt varsa `UpdateExpression="SET clicks = if_not_exists(clicks, :zero) + :inc"` ile `clicks` sayacını atomik olarak 1 artırır ve `302` durum koduyla `Location` başlığı üzerinden `long_url` adresine yönlendirir.

### 3. Bilgi / Sağlık Yanıtı (`GET /` veya `GET /shorten`)
- Servisin aktif olduğunu ve kullanım bilgisini `200` durum koduyla döndürür.

## Mimari ve AWS Bileşenleri (`eu-north-1`)

| Bileşen | Kaynak Adı / Değeri | Görevi |
| --- | --- | --- |
| **Amazon API Gateway (HTTP API)** | `url-shortener-api` (`eautjg6tog`)<br>Stage: `$default` | Dış dünyadan gelen HTTP isteklerini karşılar ve `url-shortener-fn` Lambda fonksiyonuna iletir. |
| **AWS Lambda** | `url-shortener-fn` (Python 3.15)<br>Handler: `lambda_function.lambda_handler` | İstekleri işler, kısa kod üretir, girdi/hata kontrollerini yapar ve DynamoDB işlemlerini yönetir. |
| **Amazon DynamoDB** | `UrlShortenerTable` (On-demand)<br>Partition Key: `short_code` (String) | `short_code`, `long_url` ve `clicks` sayısal sayacını kalıcı olarak saklar. |

**Temel Adres (Invoke URL):**
```text
https://eautjg6tog.execute-api.eu-north-1.amazonaws.com
```

## Depo Yapısı

```text
bulut_bili-im/
├── README.md
└── lambda_function.py
```

## Kurulum ve Yapılandırma Özeti

- **DynamoDB Tablosu (`eu-north-1`):**
  - Tablo adı: `UrlShortenerTable`
  - Partition key: `short_code` (String)
  - Kapasite modu: `On-demand`
- **Lambda Fonksiyonu (`eu-north-1`):**
  - Fonksiyon adı: `url-shortener-fn`
  - Runtime: `Python 3.15`
  - Ortam değişkeni (isteğe bağlı): `TABLE_NAME = UrlShortenerTable` (varsayılan olarak kod içinde de `UrlShortenerTable` tanımlıdır)
  - Kaynak kod: `lambda_function.py` yapıştırılıp Deploy edilir.
- **API Gateway HTTP API (`eu-north-1`):**
  - API adı: `url-shortener-api` (`eautjg6tog`)
  - Rotalar: `POST /shorten` ve `GET /{code}` rotaları `url-shortener-fn` entegrasyonuna bağlanır.
  - Aşama: `$default` (Auto-deploy aktif).

## Test Senaryoları ve Doğrulanan Sonuçlar

### 1. Kısa URL Oluşturma (`POST /shorten`)

```powershell
Invoke-RestMethod -Method Post -Uri "https://eautjg6tog.execute-api.eu-north-1.amazonaws.com/shorten" -ContentType "application/json" -Body '{"url":"https://www.aws.amazon.com"}'
```

Örnek oluşturulan kayıtlar ve bağımsız sayaç doğrulamaları:
- `QWqSX9` → `https://github.com` (`clicks: 2`)
- `dKquN2` → `https://www.aws.amazon.com` (`clicks: 1`)
- `P5XlWO` → `https://docs.python.org/3/` (`clicks: 3`)

### 2. Yönlendirme ve Bağımsız `clicks` Artışı (`GET /{code}`)
Oluşturulan kısa bağlantılar tarayıcıda açıldığında ilgili hedef URL'e yönlendirme gerçekleşmiş ve her kaydın `clicks` değeri kendi ziyaret sayısına göre bağımsız artmıştır.

### 3. Girdi Doğrulama ve Hata Senaryoları
- **Var Olmayan Kısa Kod (`GET /olmayanKod`):** `404` ile `{"error": "Kisa kod bulunamadi"}` yanıtı dönmüştür.
- **Boş URL (`{"url":""}`):** `400` ile `{"error": "url alani zorunludur"}` yanıtı dönmüştür.
- **Şemasız / Hatalı Görünümlü Girdi (`{"url":"hatali-url-degil"}`):** Kod şema eksikliğinde `https://` eklediği için `201` ile `https://hatali-url-degil` kaydını oluşturmuştur (`EzSUsY`). Sıkı URL format/alan adı doğrulaması ileri geliştirme olarak not edilmiştir.

## Güvenlik ve İyileştirme Notları

- **IAM En Az Yetki (Least Privilege):** Mevcut kurulumda Lambda yürütme rolünde `PowerUserAccess` bağlı olduğu için izin kapsamı geniştir. Üretim veya en az yetki gereksinimi için yalnızca `UrlShortenerTable` kaynağına yönelik `dynamodb:GetItem`, `dynamodb:PutItem`, `dynamodb:UpdateItem` izinleri ve CloudWatch log izinleri verilmelidir.
- **API Koruması:** HTTP API üzerinde istek yoğunluğuna karşı hız sınırlama (Throttling) ayarları ve kötüye kullanım önleme mekanizmaları gözden geçirilmelidir.

## Maliyet ve Temizlik

- **Maliyet:** Geliştirme ve test çağrıları AWS ücretsiz katman (Free Tier) sınırları içinde kaldığı için ek ücret oluşmamıştır ($0,00).
- **Kaynak Temizliği:** Değerlendirme ve demo işlemleri tamamlandıktan sonra API Gateway (`url-shortener-api`), Lambda (`url-shortener-fn`) ve DynamoDB (`UrlShortenerTable`) kaynakları silinebilir.
