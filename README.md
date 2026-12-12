# AWS Serverless URL Shortener ve Tıklama İstatistiği Sistemi

**Ders:** Bulut Bilişim  
**Proje No:** 11 – Serverless URL Kısaltıcı  
**Öğrenci No:** 231118071  
**Ad Soyad:** Sudenur Yazıcı  

---
**YouTube Linki:** [https://www.youtube.com/watch?v=5vxbGSjB3vk](https://www.youtube.com/watch?v=5vxbGSjB3vk)

---

## 1. Proje Özeti ve Amacı

Bu proje, Amazon Web Services (AWS) bulut platformu üzerinde tamamen sunucusuz (serverless) ve olay güdümlü (event-driven) mimari kullanılarak geliştirilmiş bir **URL Kısaltma ve Tıklama İstatistiği Servisi**dir. Geleneksel sunucu tabanlı mimarilerin aksine sanal makine (EC2/VM) kiralama, işletim sistemi yamaları, web sunucusu yapılandırması veya trafik olmadığı zamanlarda dahi boşta çalışan sunucu maliyetleri bulunmamaktadır.

Sistem; **Amazon API Gateway**, **AWS Lambda** ve **Amazon DynamoDB** yönetilen servislerini uçtan uca entegre ederek aşağıdaki temel işlevleri kesintisiz ve otomatik ölçeklenebilir biçimde yerine getirir:

1. **Kısa URL Üretimi (`POST /shorten` ve `POST /`):** İstemciden JSON formatında alınan uzun web adresleri için çakışma kontrollü, benzersiz 6 karakterli alfanümerik kısa kodlar üretir.
2. **Gerçek Zamanlı Yönlendirme (`GET /{code}`):** Üretilen kısa bağlantılara yapılan istekleri `HTTP 302 Found` durum kodu ve `Location` başlığı ile asıl hedef adrese yönlendirir.
3. **Atomik Tıklama Sayacı (`clicks`):** Her yönlendirme işleminde ilgili kaydın tıklanma sayacını veritabanı seviyesinde atomik olarak artırır.
4. **Bağımsız Tıklama İstatistiği Sorgulama (`GET /stats/{code}`):** Herhangi bir kısa bağlantının kaç kez tıklandığını ve hedef adresini, yönlendirme tetiklemeden ve sayacı değiştirmeden JSON formatında raporlar.
5. **Girdi Doğrulama ve Hata Yönetimi:** Eksik URL, bozuk JSON gövdesi veya sistemde bulunmayan kısa kod gibi hatalı istekleri standart HTTP hata kodlarıyla (`400 Bad Request`, `404 Not Found`) güvenli biçimde karşılar.

Tüm bulut kaynakları **Europe (Stockholm) (`eu-north-1`)** bölgesinde konumlandırılmıştır.

---

## 2. Sistem Mimarisi ve Veri Akışı

Sistem mimarisi tamamen yönetilen (fully-managed) AWS servisleri üzerine inşa edilmiştir. İstemci ile veritabanı arasında doğrudan bir bağlantı bulunmaz; tüm trafik API Gateway üzerinden filtrelenerek AWS Lambda iş mantığı katmanına aktarılır.

```mermaid
flowchart LR
    User(["👤 İstemci / Kullanıcı<br/>(Web Tarayıcı / PowerShell / REST API)"])
    
    subgraph AWS ["☁️ AWS Bulut Ortamı — Europe (Stockholm) (eu-north-1)"]
        direction LR
        APIGW["🚪 Amazon API Gateway<br/>(HTTP API: url-shortener-api / eautjg6tog)<br/>• POST /shorten<br/>• GET /{code}<br/>• GET /stats/{code}"]
        
        Lambda["⚙️ AWS Lambda<br/>(Runtime: Python 3.15 — url-shortener-fn)<br/>• JSON & URL Doğrulama<br/>• 6 Haneli Kod Üretimi<br/>• HTTP 302 Yönlendirme<br/>• Atomik Sayaç & İstatistik"]
        
        DDB[("🗄️ Amazon DynamoDB<br/>(Tablo: UrlShortenerTable — On-Demand)<br/>• short_code (Partition Key - String)<br/>• long_url (String)<br/>• clicks (Number)")]
        
        IAM["🔐 AWS IAM<br/>(Yürütme Rolü ve Yetki Politikaları)"]
        
        CW["📊 Amazon CloudWatch & AWS Budgets<br/>(Yürütme Logları, Metrikler ve Bütçe Uyarısı)"]
    end

    User -- "1. HTTPS İsteği (JSON / URL)" --> APIGW
    APIGW -- "2. Proxy Event Tetikleme" --> Lambda
    Lambda <-- "3. GetItem / PutItem / UpdateItem" --> DDB
    IAM -. "Yetkilendirme" .-> Lambda
    Lambda -. "Log ve Metrik Akışı" .-> CW
    APIGW -- "4. HTTP 201 / 302 / 200 / 400 / 404" --> User
```

### İstek Yaşam Döngüsü (Request Lifecycle)

1. **Bağlantı Kısaltma Akışı (`POST /shorten`):**
   * İstemci, JSON gövdesinde `{"url": "https://..."}` bilgisini API Gateway uç noktasına gönderir.
   * API Gateway, HTTP isteğini JSON olay nesnesine (Proxy Event v2.0) dönüştürerek `url-shortener-fn` Lambda fonksiyonunu tetikler.
   * Lambda fonksiyonu gelen veriyi doğrular, başına şema (`https://`) eksikse ekler ve 6 karakterlik rastgele bir `short_code` üretir.
   * Üretilen kodun benzersiz olduğundan emin olmak için DynamoDB üzerinde `GetItem` kontrolü yapılır; çakışma yoksa kayıt `clicks: 0` değeriyle `PutItem` üzerinden tabloya yazılır ve `201 Created` yanıtı döndürülür.
2. **Yönlendirme ve Sayaç Artırma Akışı (`GET /{code}`):**
   * Kullanıcı tarayıcıda kısa URL'yi açtığında istek API Gateway üzerinden Lambda fonksiyonuna iletilir.
   * Lambda, URL yolundan `short_code` parametresini ayrıştırır ve `UrlShortenerTable` tablosunda arama yapar.
   * Kayıt bulunursa `UpdateExpression` ile `clicks` değeri 1 artırılır ve istemciye `302 Found` durum kodu ile `Location: <long_url>` başlığı gönderilir. Tarayıcı otomatik olarak hedef adrese yönlenir.
3. **İstatistik Sorgulama Akışı (`GET /stats/{code}`):**
   * İstemci veya yönetici `/stats/{code}` uç noktasına istek gönderdiğinde Lambda ilgili kaydı DynamoDB'den okur.
   * Sayaç değerinde herhangi bir artış yapmadan `short_code`, `long_url` ve `clicks` bilgilerini `200 OK` durum koduyla JSON olarak döndürür.

---

## 3. Kullanılan AWS Bileşenleri ve Yapılandırma Detayları

| Bulut Servisi | Kaynak Adı / Kimliği | Yapılandırma ve Sistemdeki Rolü |
| :--- | :--- | :--- |
| **Amazon API Gateway (HTTP API)** | `url-shortener-api` (`eautjg6tog`)<br>Aşama: `$default` | Dış dünyadan gelen HTTPS isteklerini karşılar. `POST /shorten`, `GET /{code}` ve `GET /stats/{code}` rotalarını yönetir; `$default` aşamasında otomatik dağıtım (Auto-deploy) aktif olarak çalışır. |
| **AWS Lambda** | `url-shortener-fn`<br>Runtime: `Python 3.15` | Sunucusuz hesaplama katmanıdır. Handler olarak `lambda_function.lambda_handler` tanımlanmıştır. `boto3` kütüphanesi ile DynamoDB işlemlerini yürütür ve `TABLE_NAME` ortam değişkenini okur. |
| **Amazon DynamoDB** | `UrlShortenerTable`<br>Kapasite Modu: `On-Demand` | Tam yönetilen NoSQL veritabanıdır. Birincil anahtar (Partition Key) olarak `short_code` (`String`) tanımlanmıştır. İsteğe bağlı kapasite modu sayesinde yalnızca okuma/yazma işlemi yapıldığında kaynak tüketir. |
| **AWS IAM** | Lambda Execution Role | Lambda fonksiyonunun DynamoDB ve CloudWatch servislerine erişim yetkilerini yönetir. |
| **Amazon CloudWatch** | `/aws/lambda/url-shortener-fn` | Lambda fonksiyonunun her çağrısına ait başlatma süresi (Init Duration), çalışma süresi (Duration), bellek kullanımı ve çalışma zamanı loglarını otomatik kaydeder. |
| **AWS Budgets** | Hesap Bütçe Uyarısı | Beklenmeyen trafik veya yapılandırma hatalarına karşı harcama limitini takip eden e-posta bildirimli bütçe alarmıdır. |

**Temel Erişim Adresi (Invoke URL):**
```text
[https://eautjg6tog.execute-api.eu-north-1.amazonaws.com](https://eautjg6tog.execute-api.eu-north-1.amazonaws.com)
```

---

## 4. Depo Yapısı ve Kod Mimarisi

```text
bulut_bili-im/
├── README.md              # Proje dokümantasyonu, mimari diyagram, test ve maliyet analizi
└── lambda_function.py     # AWS Lambda üzerinde çalışan Python 3.15 kaynak kodu
```

### Veri Modeli (DynamoDB Şeması)

`UrlShortenerTable` tablosunda her kısaltılan bağlantı aşağıdaki özniteliklerle (attributes) saklanır:

| Öznitelik Adı | Veri Tipi | Anahtar Rolü | Açıklama |
| :--- | :--- | :--- | :--- |
| `short_code` | `String` | Partition Key (PK) | 6 karakterli alfanümerik benzersiz kısa kod (örn. `0RLlNz`, `dKquN2`) |
| `long_url` | `String` | — | Yönlendirme yapılacak tam hedef web adresi (örn. `https://www.google.com`) |
| `clicks` | `Number` | — | Kısa bağlantının toplam ziyaret/yönlendirme sayısı (varsayılan: `0`) |

### `lambda_function.py` İşlevsel Ayrımı
* **`generate_code(length=6)`:** `string.ascii_letters` (52 harf) ve `string.digits` (10 rakam) kümesinden $62^6 \approx 56.8 \text{ milyar}$ farklı kombinasyon üretebilen rastgele kod üretecidir.
* **Atomik Sayaç Güncellemesi:** Eşzamanlı tıklamalarda veri kaybını (race condition) önlemek amacıyla okuma-yazma yerine doğrudan DynamoDB'nin `SET clicks = if_not_exists(clicks, :zero) + :inc` ifadesi kullanılmıştır.
* **Sayısal Tip Dönüşümü (`Decimal`):** DynamoDB'den dönen `Number` türündeki `clicks` verisi JSON serileştirme hatası vermemesi için `int` tipine dönüştürülerek istemciye sunulur.

---

## 5. Adım Adım Kurulum ve Dağıtım Rehberi

Sistemi sıfırdan AWS üzerinde ayağa kaldırmak için aşağıdaki adımlar uygulanmıştır:

### Adım 1: DynamoDB Tablosunun Oluşturulması
1. AWS Yönetim Konsolu'nda **DynamoDB** servisine girilir ve **Create table** butonuna tıklanır.
2. **Table name** alanına `UrlShortenerTable`, **Partition key** alanına `short_code` (`String`) yazılır.
3. Table settings kısmında kapasite modu **On-demand** olarak bırakılır ve tablo oluşturulur.

### Adım 2: Lambda Fonksiyonunun Oluşturulması ve Yapılandırılması
1. **AWS Lambda** servisinde **Create function** seçeneği ile **Author from scratch** seçilir.
2. Fonksiyon adı `url-shortener-fn`, çalışma zamanı **Python 3.15** olarak belirlenir.
3. Kod editörüne `lambda_function.py` içeriği yapıştırılır ve **Deploy** butonuna basılarak yayınlanır.
4. **Configuration > Environment variables** bölümünden anahtar `TABLE_NAME`, değer `UrlShortenerTable` olacak şekilde ortam değişkeni tanımlanır.

### Adım 3: API Gateway (HTTP API) Kurulumu ve Entegrasyonu
1. **API Gateway** servisinde **Create API > HTTP API** seçilir ve API adı `url-shortener-api` olarak belirlenir.
2. **Routes** sekmesinden aşağıdaki üç uç nokta tanımlanır ve her biri **Integrations** sekmesinden `url-shortener-fn` Lambda fonksiyonuna bağlanır:
   * `POST /shorten`
   * `GET /{code}`
   * `GET /stats/{code}`
3. `$default` aşamasında **Auto-deploy** aktif edilerek API dış erişime açılır.

---

## 6. Test Senaryoları ve Doğrulanan Sonuçlar

Sistemin tüm uç noktaları hem **PowerShell (`Invoke-RestMethod`)** hem de **web tarayıcısı** üzerinden canlı ortamda test edilmiş ve DynamoDB tablosundaki karşılıkları doğrulanmıştır.

### 6.1. Kısa URL Oluşturma (`POST /shorten`)

**Çalıştırılan Komut:**
```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "[https://eautjg6tog.execute-api.eu-north-1.amazonaws.com/shorten](https://eautjg6tog.execute-api.eu-north-1.amazonaws.com/shorten)" `
  -ContentType "application/json" `
  -Body '{"url": "[https://www.google.com](https://www.google.com)"}'
```

**Dönen Yanıt (`201 Created`):**
```json
{
  "short_code": "0RLlNz",
  "short_url": "[https://eautjg6tog.execute-api.eu-north-1.amazonaws.com/0RLlNz](https://eautjg6tog.execute-api.eu-north-1.amazonaws.com/0RLlNz)",
  "stats_url": "[https://eautjg6tog.execute-api.eu-north-1.amazonaws.com/stats/0RLlNz](https://eautjg6tog.execute-api.eu-north-1.amazonaws.com/stats/0RLlNz)",
  "long_url": "[https://www.google.com](https://www.google.com)",
  "clicks": 0
}
```

### 6.2. DynamoDB Kayıtları ve Bağımsız Sayaç Doğrulamaları

Test sürecinde oluşturulan kayıtların `UrlShortenerTable` üzerindeki güncel durumu ve tıklanma sayıları aşağıda özetlenmiştir:

| `short_code` | `long_url` | `clicks` | Doğrulama Durumu |
| :--- | :--- | :---: | :--- |
| `P5XIW0` | `https://docs.python.org/3/` | `3` | 3 farklı yönlendirme sonrası sayaç bağımsız olarak 3'e yükseldi. |
| `QWqSX9` | `https://github.com` | `2` | 2 yönlendirme sonrası sayaç 2 olarak doğrulandı. |
| `dKquN2` | `https://www.aws.amazon.com` | `1` | Yönlendirme ve `/stats/dKquN2` sorgusu ile 1 olarak doğrulandı. |
| `0RLlNz` | `https://www.google.com` | `1` | Oluşturma (`0`), yönlendirme ve `/stats/0RLlNz` sorgusu (`1`) doğrulandı. |
| `EzSUsY` | `https://hatali-url-degil` | `0` | Şemasız girdi testi kapsamında oluşturuldu, tıklanmadığı için `0` kaldı. |

### 6.3. Tıklanma İstatistiği Sorgulama (`GET /stats/{code}`)
Tarayıcı üzerinden `https://eautjg6tog.execute-api.eu-north-1.amazonaws.com/stats/dKquN2` adresine istek gönderildiğinde yönlendirme yapılmadan aşağıdaki JSON çıktısı alınmış ve ardışık sorgulamalarda `clicks` değerinin değişmediği görülmüştür:
```json
{
  "short_code": "dKquN2",
  "long_url": "[https://www.aws.amazon.com](https://www.aws.amazon.com)",
  "clicks": 1
}
```

### 6.4. Girdi Doğrulama ve Negatif Test Senaryoları

| Test Kodu | Senaryo | Gönderilen İstek | HTTP Kodu | Alınan Yanıt ve Değerlendirme |
| :--- | :--- | :--- | :---: | :--- |
| **T-01** | Geçerli URL kısaltma | `POST /shorten` (`{"url":"https://www.google.com"}`) | `201` | Benzersiz 6 haneli kod üretildi ve veritabanına yazıldı. |
| **T-02** | Geçerli kod yönlendirmesi | `GET /0RLlNz` | `302` | `Location` başlığı ile hedef siteye yönlendirildi, sayaç +1 arttı. |
| **T-03** | İstatistik sorgulama | `GET /stats/dKquN2` | `200` | Mevcut istatistik JSON olarak döndü, sayaç sabit kaldı. |
| **T-04** | Olmayan kısa kod sorgusu | `GET /yokboylekod` | `404` | `{"error": "Kisa kod bulunamadi"}` yanıtı döndü. |
| **T-05** | Boş URL gönderimi | `POST /shorten` (`{"url": ""}`) | `400` | `{"error": "url alani zorunludur"}` yanıtı döndü, kayıt açılmadı. |
| **T-06** | Şemasız metin girdisi | `POST /shorten` (`{"url":"hatali-url-degil"}`) | `201` | Kod otomatik `https://` öneki eklediği için kayıt açtı (`EzSUsY`). Sıkı alan adı (regex/TLD) doğrulaması ileri geliştirme olarak planlanmıştır. |

---

## 7. Performans Gözlemleri, Güvenlik ve Maliyet Analizi

### 7.1. Performans ve Soğuk Başlatma (Cold Start)
CloudWatch Logs üzerinden incelenen çalışma metriklerine göre:
* **Soğuk Başlatma (Cold Start):** Fonksiyon uzun süre çağrılmadığında ilk istekte Python 3.15 çalışma ortamının başlatılması ve `boto3` istemcisinin oluşturulması nedeniyle toplam yanıt süresi yaklaşık **250–400 ms** aralığında ölçülmüştür.
* **Sıcak Çalışma (Warm Execution):** Konteyner bellekte sıcak tutulduğu sürece sonraki yönlendirme ve istatistik sorgularında Lambda yürütme süresi **15–35 ms** aralığına düşmektedir.

### 7.2. Güvenlik Değerlendirmesi ve İyileştirme Planı
* **IAM En Az Yetki Prensibi (Least Privilege):** Geliştirme ve test aşamasında Lambda yürütme rolüne geniş kapsamlı (`PowerUserAccess`) yetki tanımlanmıştır. Üretim ortamına geçişte saldırı yüzeyini daraltmak amacıyla rol politikası yalnızca `arn:aws:dynamodb:eu-north-1:*:table/UrlShortenerTable` kaynağı üzerinde `dynamodb:GetItem`, `dynamodb:PutItem` ve `dynamodb:UpdateItem` izinleriyle sınırlandırılmalıdır.
* **Hız Sınırlama (Throttling):** Kötü niyetli bot trafiğini ve veritabanı şişmesini önlemek için API Gateway aşama ayarlarında saniye başına istek limiti (Rate & Burst Throttling) etkinleştirilmelidir.

### 7.3. Maliyet Analizi ve Kaynak Temizliği
Sunucusuz mimari sayesinde sistem yalnızca istek geldiğinde milisaniye bazında ücretlendirilir. AWS Ücretsiz Katman (Free Tier) kapsamında aylık 10.000 isteklik örnek bir kullanımın maliyet dökümü aşağıdadır:

| AWS Servisi | Ücretsiz Katman (Free Tier) Kapsamı | Örnek Aylık Kullanım (10.000 İstek) | Tahmini Maliyet |
| :--- | :--- | :--- | :---: |
| **AWS Lambda** | Aylık 1.000.000 istek ve 400.000 GB-sn işlem | 10.000 istek (~1.250 GB-sn) | **$0,00** |
| **Amazon API Gateway** | İlk 12 ay boyunca aylık 1.000.000 HTTP API çağrısı | 10.000 çağrı | **$0,00** |
| **Amazon DynamoDB** | 25 GB depolama, 25 WCU ve 25 RCU (Süresiz) | < 1 MB veri, düşük okuma/yazma | **$0,00** |
| **Amazon CloudWatch** | Aylık 5 GB log alımı ve depolama | < 50 MB log verisi | **$0,00** |
| **Toplam Aylık Maliyet** | — | — | **$0,00** |

* **Bütçe Kontrolü:** AWS Billing & Cost Management üzerinden beklenmeyen harcamalara karşı bütçe uyarısı tanımlanmıştır.
* **Kaynak Temizliği:** Ders değerlendirme ve demo süreci tamamlandıktan sonra oluşabilecek olası maliyetleri önlemek amacıyla `url-shortener-api` (API Gateway), `url-shortener-fn` (Lambda) ve `UrlShortenerTable` (DynamoDB) kaynakları konsol üzerinden silinecektir.

---

## 8. Yapay Zekâ Kullanım Beyanı

Bu projenin geliştirme ve dokümantasyon aşamalarında aşağıdaki kapsamda yapay zekâ desteğinden yararlanılmıştır:
* **Kullanılan Araç:** Google Gemini
* **Kullanım Kapsamı:** Python (`boto3`) Lambda fonksiyonuna tıklanma istatistiklerini döndüren `GET /stats/{code}` rotasının eklenmesi, HTTP durum kodlarının (`400`/`404`) hata yönetimi kontrolü, Mermaid sistem mimarisi diyagramının oluşturulması ve proje dokümantasyonunun yapılandırılması.
* **Öğrenci Katkısı:** AWS bulut kaynaklarının (`UrlShortenerTable`, `url-shortener-fn`, `url-shortener-api`, IAM izinleri ve bütçe uyarısı) oluşturulması, yapılandırılması, PowerShell ve tarayıcı üzerinden tüm canlı test senaryolarının yürütülmesi ve sistem doğrulaması öğrenci tarafından gerçekleştirilmiştir.