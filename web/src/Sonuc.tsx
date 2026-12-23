import { useMemo, useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  ChevronDown,
  CircleCheck,
  Database,
  FileText,
  FlaskConical,
  Globe,
  Info,
  Leaf,
  Package,
  ScanText,
  ShieldAlert,
  Sparkles,
  Wheat,
} from 'lucide-react'
import { sayi, tr, type Analiz, type BesinDuzeyi, type Harf, type Katki, type Vurgu } from './api'

export default function Sonuc({ r, geri }: { r: Analiz; geri: () => void }) {
  const ad = r.urun_adi ?? (r.ocr_metni ? 'Fotoğraftaki ürün' : 'Yapıştırılan içindekiler')
  return (
    <article className="sonuc" aria-label={`${ad} analizi`}>
      <header className="sonuc-ust">
        <button type="button" className="geri" onClick={geri} aria-label="Taramaya dön">
          <ArrowLeft size={20} />
        </button>
        <span>Ürün Analizi</span>
      </header>

      <UrunKarti r={r} ad={ad} />
      <Uygunluk r={r} />
      <NutriScoreSeridi ns={r.nutriscore} />
      {r.besin_duzeyleri.length > 0 && <Besinler duzeyler={r.besin_duzeyleri} />}
      {r.icindekiler && <Icindekiler metin={r.icindekiler} vurgular={r.vurgular} secildi={r.icindekiler_kaynagi === 'model'} />}
      <Katkilar katkilar={r.katkilar} />
      <Aciklama r={r} />
      <NasilBulundu r={r} />
      <p className="uyari-not">
        <ShieldAlert size={16} aria-hidden="true" />
        {r.aciklama.uyari}
      </p>
    </article>
  )
}

function UrunKarti({ r, ad }: { r: Analiz; ad: string }) {
  const [bozuk, setBozuk] = useState(false)
  const kaynak =
    r.urun_kaynagi === 'yerel'
      ? 'Proje veri kümesi'
      : r.urun_kaynagi === 'openfoodfacts'
        ? "Open Food Facts'ten bulundu"
        : r.ocr_metni
          ? 'Fotoğraftan okundu'
          : 'Elle girilen metin'
  return (
    <section className="urun-karti">
      <div className="urun-gorsel">
        {r.gorsel && !bozuk ? (
          <img src={r.gorsel} alt={`${ad} ambalajı`} onError={() => setBozuk(true)} />
        ) : (
          <div className="urun-gorsel-bos">
            {r.ocr_metni ? <ScanText size={36} aria-hidden="true" /> : <Package size={36} aria-hidden="true" />}
            <span>{r.gorsel ? 'Ürün fotoğrafı yüklenemedi' : 'Ürün fotoğrafı yok'}</span>
          </div>
        )}
      </div>
      <h2>{ad}</h2>
      <ul className="hap-liste" aria-label="Ürün bilgisi">
        {r.marka && <li>{r.marka.split(',')[0]}</li>}
        {r.barkod && <li>{r.barkod}</li>}
        <li>{kaynak}</li>
      </ul>
      <p className="ozet">{r.aciklama.ozet}</p>
    </section>
  )
}

/* "Bana uygun mu?": önce kesin sonuçlar (içerir, vegan değil, glutensiz değil) */
function Uygunluk({ r }: { r: Analiz }) {
  const { icerir, icerebilir } = r.alerjenler
  const dikkat = r.aciklama.bolumler['Dikkat edilmesi gerekenler'] ?? []
  return (
    <section className="kart" aria-labelledby="uygunluk-baslik">
      <h3 id="uygunluk-baslik">Alerjenler ve uygunluk</h3>
      {icerir.length === 0 && icerebilir.length === 0 ? (
        <p className="bos-durum">
          <CircleCheck size={18} aria-hidden="true" />
          <span>
            Metinde yasal olarak bildirilmesi zorunlu 14 alerjenden hiçbiri bulunmadı.
            <small>Bu, ürünün alerjen içermediğini garanti etmez; alerjin varsa ambalajı kontrol et.</small>
          </span>
        </p>
      ) : (
        <div className="alerjen-gruplar">
          {icerir.length > 0 && (
            <div>
              <span className="grup-adi">İçerir</span>
              <ul className="hap-liste">
                {icerir.map((a) => (
                  <li key={a.alerjen} className="hap alerjen">
                    <AlertTriangle size={14} aria-hidden="true" />
                    {a.ad}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {icerebilir.length > 0 && (
            <div>
              <span className="grup-adi">Eser miktarda içerebilir</span>
              <ul className="hap-liste">
                {icerebilir.map((a) => (
                  <li key={a.alerjen} className="hap iz">
                    {a.ad}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
      {dikkat.length > 0 && (
        <ul className="dikkat-liste">
          {dikkat.map((d) => (
            <li key={d}>
              {/vegan/i.test(d) ? <Leaf size={18} aria-hidden="true" /> : /gluten|çölyak/i.test(d) ? <Wheat size={18} aria-hidden="true" /> : <Info size={18} aria-hidden="true" />}
              <span>{d}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

const NS_ANLAM: Record<Harf, string> = {
  A: 'Besin kalitesi en yüksek grupta',
  B: 'Besin kalitesi iyi',
  C: 'Besin kalitesi orta',
  D: 'Besin kalitesi düşük',
  E: 'Besin kalitesi en düşük grupta',
}

function NutriScoreSeridi({ ns }: { ns: Analiz['nutriscore'] }) {
  const tahmin = ns.kaynak === 'tahmin'
  const guven = tahmin && ns.deger && ns.olasiliklar ? Math.round(ns.olasiliklar[ns.deger] * 100) : null
  return (
    <section className="kart ns-kart" aria-labelledby="ns-baslik">
      <div className="kart-baslik">
        <h3 id="ns-baslik">{tahmin ? 'Nutri-Score tahmini' : 'Nutri-Score'}</h3>
        {guven !== null && <span className="ikincil">olasılık %{guven}</span>}
        {ns.kaynak === 'urun' && <span className="ikincil">ürün kaydından</span>}
      </div>
      {ns.deger ? (
        <>
          <div className="ns-serit" role="img" aria-label={`Nutri-Score ${ns.deger}${tahmin ? ', tahmin' : ''}`}>
            {(['A', 'B', 'C', 'D', 'E'] as Harf[]).map((h) => (
              <span key={h} className={`ns-${h.toLowerCase()} ${h === ns.deger ? 'secili' : ''}`}>
                {h}
              </span>
            ))}
          </div>
          <p className="ns-anlam">{NS_ANLAM[ns.deger]}</p>
          {tahmin && <p className="tahmin-notu">{ns.not}</p>}
        </>
      ) : (
        <p className="ikincil">İçindekiler metni olmadığı için hesaplanamadı.</p>
      )}
    </section>
  )
}

const BESIN_AD: Record<string, string> = {
  fat_100g: 'Yağ',
  saturated_fat_100g: 'Doymuş yağ',
  sugars_100g: 'Şeker',
  salt_100g: 'Tuz',
}

function Besinler({ duzeyler }: { duzeyler: BesinDuzeyi[] }) {
  return (
    <section className="kart" aria-labelledby="besin-baslik">
      <div className="kart-baslik">
        <h3 id="besin-baslik">Besin değerleri</h3>
        <span className="ikincil">100 g için</span>
      </div>
      <ul className="halkalar">
        {duzeyler.map((b) => (
          <li key={b.anahtar}>
            <Halka b={b} />
            <span className="halka-ad">{BESIN_AD[b.anahtar] ?? tr(b.ad)}</span>
            <span className={`duzey duzey-${b.duzey === 'düşük' ? 'dusuk' : b.duzey === 'yüksek' ? 'yuksek' : 'orta'}`}>
              {tr(b.duzey)}
            </span>
          </li>
        ))}
      </ul>
      <p className="ikincil kucuk">Düşük / orta / yüksek: Birleşik Krallık gıda ajansının (FSA) 100 g eşikleri.</p>
    </section>
  )
}

/* Halka, değeri "yüksek" eşiğinin 1,5 katına göre doldurur; eşik çizgisi halkanın üzerinde */
function Halka({ b }: { b: BesinDuzeyi }) {
  const tavan = b.esik_yuksek * 1.5
  const oran = Math.min(1, b.deger / tavan)
  const r = 26
  const cevre = 2 * Math.PI * r
  return (
    <svg className={`halka halka-${b.duzey === 'düşük' ? 'dusuk' : b.duzey === 'yüksek' ? 'yuksek' : 'orta'}`} viewBox="0 0 64 64" role="img" aria-label={`${BESIN_AD[b.anahtar] ?? b.ad}: 100 gramda ${sayi(b.deger)} gram, ${b.duzey}`}>
      <circle cx="32" cy="32" r={r} className="halka-zemin" />
      <circle
        cx="32"
        cy="32"
        r={r}
        className="halka-dolgu"
        strokeDasharray={`${cevre * oran} ${cevre}`}
        style={{ ['--cevre' as string]: `${cevre}` }}
        transform="rotate(-90 32 32)"
      />
      <text x="32" y="36" textAnchor="middle">
        {sayi(b.deger)}g
      </text>
    </svg>
  )
}

/* İçindekiler: üst düzey virgüllere göre parçalara ayrılır (parantez içi bölünmez); kuralların
   bulduğu ifadeler parçanın içinde vurgulanır */
function parcala(metin: string): string[] {
  const temiz = metin.replace(/^.*?i̇?[çc]i̇?ndeki̇?ler\s*[:.]\s*/i, '').replace(/^(ingredients?|zutaten)\s*:\s*/i, '')
  const parcalar: string[] = []
  let derinlik = 0
  let parca = ''
  for (const c of temiz) {
    if ('([{'.includes(c)) derinlik++
    if (')]}'.includes(c)) derinlik = Math.max(0, derinlik - 1)
    if ((c === ',' || c === ';') && derinlik === 0) {
      if (parca.trim()) parcalar.push(parca.trim())
      parca = ''
    } else parca += c
  }
  if (parca.trim()) parcalar.push(parca.trim().replace(/\.$/, ''))
  // Parantezleri dengesiz (çoğu zaman OCR'dan gelen) metinlerde parçalar paragrafa dönüşür:
  // uzun parçalar her virgülde ve cümle sonunda yeniden bölünür
  return parcalar.flatMap((p) =>
    p.length <= 90
      ? [p]
      : p.split(/[,;]|\.\s+/).map((x) => x.trim().replace(/\.$/, '')).filter((x) => x.length > 1),
  )
}

function Icindekiler({ metin, vurgular, secildi }: { metin: string; vurgular: Vurgu[]; secildi: boolean }) {
  const [hepsi, setHepsi] = useState(false)
  const parcalar = useMemo(() => parcala(metin), [metin])
  const desen = useMemo(() => {
    const ifadeler = [...new Set(vurgular.map((v) => v.ifade).filter((i) => i && i.length > 1))]
      .sort((a, b) => b.length - a.length)
      .map((i) => i.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    return ifadeler.length ? new RegExp(`(${ifadeler.join('|')})`, 'giu') : null
  }, [vurgular])
  const tur = useMemo(() => {
    const m = new Map<string, Vurgu['tur']>()
    for (const v of vurgular) {
      const k = v.ifade.toLocaleLowerCase('tr')
      if (m.get(k) !== 'alerjen') m.set(k, v.tur)
    }
    return m
  }, [vurgular])
  const gosterilen = hepsi ? parcalar : parcalar.slice(0, 18)

  return (
    <section className="kart" aria-labelledby="icindekiler-baslik">
      <div className="kart-baslik">
        <h3 id="icindekiler-baslik">İçindekiler</h3>
        <span className="lejant">
          <span className="nokta alerjen" aria-hidden="true" /> alerjen
          <span className="nokta katki" aria-hidden="true" /> katkı
        </span>
      </div>
      {secildi && (
        <p className="kart-not">
          Fotoğrafta "İçindekiler" başlığı bulunamadı. Okunan metinden içindekiler listesine benzeyen kısımlar seçildi; eksik ya da fazla olabilir.
        </p>
      )}
      <ul className="icerik-hap">
        {gosterilen.map((p, i) => {
          const bolum = desen ? p.split(desen) : [p]
          const turler = bolum.filter((_, j) => j % 2 === 1).map((b) => tur.get(b.toLocaleLowerCase('tr')))
          const sinif = turler.includes('alerjen') ? 'alerjen' : turler.includes('katki') ? 'katki' : ''
          return (
            <li key={i} className={sinif}>
              {bolum.map((b, j) =>
                j % 2 === 1 ? (
                  <mark key={j} className={tur.get(b.toLocaleLowerCase('tr')) ?? ''}>
                    {b}
                  </mark>
                ) : (
                  b
                ),
              )}
            </li>
          )
        })}
      </ul>
      {parcalar.length > 18 && (
        <button type="button" className="metin-dugme" onClick={() => setHepsi(!hepsi)} aria-expanded={hepsi}>
          <ChevronDown size={16} aria-hidden="true" className={hepsi ? 'ters' : ''} />
          {hepsi ? 'Daha az göster' : `Tümünü göster (${parcalar.length})`}
        </button>
      )}
    </section>
  )
}

function Katkilar({ katkilar }: { katkilar: Katki[] }) {
  const [hepsi, setHepsi] = useState(false)
  const gosterilen = hepsi ? katkilar : katkilar.slice(0, 5)
  return (
    <section className="kart" aria-labelledby="katki-baslik">
      <div className="kart-baslik">
        <h3 id="katki-baslik">Katkı maddeleri</h3>
        <span className="ikincil">{katkilar.length === 0 ? 'bulunmadı' : `${katkilar.length} adet`}</span>
      </div>
      {katkilar.length === 0 ? (
        <p className="bos-durum">
          <CircleCheck size={18} aria-hidden="true" />
          <span>İçindekiler metninde E kodlu katkı maddesi bulunmadı.</span>
        </p>
      ) : (
        <ul className="katki-liste">
          {gosterilen.map((k) => (
            <li key={k.kod}>
              <div className="katki-ust">
                <b>{tr(k.ad)}</b>
                <span className="kod">{k.kod}</span>
              </div>
              {k.aciklama ? <p>{k.aciklama}</p> : <p className="ikincil">Bu katkı için açıklama bilgi tabanında yok.</p>}
              {k.not && <p className="katki-not">{k.not}</p>}
              <div className="katki-etiketler">
                {k.vegan === 'değil' && <span className="mini uyari"><Leaf size={12} aria-hidden="true" /> Vegan değil</span>}
                {k.vegan === 'kaynağa bağlı' && <span className="mini"><Leaf size={12} aria-hidden="true" /> Kaynağı belirsiz</span>}
                {k.efsa_asiri_tuketim_riski === 'yüksek' && (
                  <span className="mini uyari" title="EFSA: bazı kişilerde günlük kabul edilebilir miktarın aşılma riski yüksek; tek bir ürüne değil toplam tüketime bağlıdır.">
                    <AlertTriangle size={12} aria-hidden="true" /> EFSA: aşırı tüketim riski
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {katkilar.length > 5 && (
        <button type="button" className="metin-dugme" onClick={() => setHepsi(!hepsi)} aria-expanded={hepsi}>
          <ChevronDown size={16} aria-hidden="true" className={hepsi ? 'ters' : ''} />
          {hepsi ? 'Daha az göster' : `${katkilar.length - 5} katkı daha`}
        </button>
      )}
    </section>
  )
}

function Aciklama({ r }: { r: Analiz }) {
  const a = r.aciklama
  const bolumler = Object.entries(a.bolumler).filter(([b]) => !b.startsWith('Katkı'))
  return (
    <section className="kart aciklama" aria-labelledby="aciklama-baslik">
      <div className="kart-baslik">
        <h3 id="aciklama-baslik">Sade açıklama</h3>
        <span className={`kaynak-rozet ${a.kaynak}`}>
          {a.kaynak === 'gemini' ? <Sparkles size={13} aria-hidden="true" /> : <FileText size={13} aria-hidden="true" />}
          {a.kaynak === 'gemini' ? 'Gemini yazdı' : 'Şablon'}
        </span>
      </div>
      {bolumler.map(([baslik, maddeler]) => (
        <div key={baslik} className="aciklama-bolum">
          <h4>{baslik}</h4>
          <ul>
            {maddeler.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </div>
      ))}
      {a.sablona_donus_sebebi && (
        <p className="ikincil kucuk">Gemini kullanılamadı, şablon gösteriliyor: {a.sablona_donus_sebebi}</p>
      )}
    </section>
  )
}

/* Değerlendirenler için: her sonucun kaynağı */
function NasilBulundu({ r }: { r: Analiz }) {
  const ns = r.nutriscore
  const satirlar: { ikon: React.ReactNode; baslik: string; metin: string }[] = [
    {
      ikon: r.urun_kaynagi === 'openfoodfacts' ? <Globe size={18} /> : r.ocr_metni ? <ScanText size={18} /> : <Database size={18} />,
      baslik: 'Ürün bilgisi',
      metin:
        r.urun_kaynagi === 'yerel'
          ? 'Projenin Open Food Facts Türkiye veri kümesinden.'
          : r.urun_kaynagi === 'openfoodfacts'
            ? "Yerel veride yoktu; Open Food Facts'ten canlı sorgulandı."
            : r.ocr_metni
              ? 'Fotoğraf bu bilgisayarda OCR ile okundu, içindekiler bölümü ayıklandı.'
              : 'Elle yapıştırılan içindekiler metni.',
    },
    {
      ikon: <FlaskConical size={18} />,
      baslik: 'Alerjen ve katkı',
      metin: `Kural tabanlı çıkarım (14 yasal alerjen, E kodları ve Türkçe / İngilizce adlar). Metinde ${r.vurgular.length} ifade bulundu.`,
    },
    {
      ikon: <Info size={18} />,
      baslik: 'Nutri-Score',
      metin:
        ns.kaynak === 'urun'
          ? 'Ürünün kendi kaydındaki değer.'
          : ns.kaynak === 'tahmin'
            ? 'Kayıtta yok; ürün adı ve içindekilerden TF-IDF + lojistik regresyon modeliyle tahmin edildi.'
            : 'Hesaplanmadı.',
    },
    {
      ikon: r.aciklama.kaynak === 'gemini' ? <Sparkles size={18} /> : <FileText size={18} />,
      baslik: 'Açıklama',
      metin:
        r.aciklama.kaynak === 'gemini'
          ? 'Bilgiler kurallardan geldi; Gemini yalnızca cümle kurdu ve cevabı kodla denetlendi.'
          : 'Şablonla yazıldı: her cümle kurallardan ve bilgi tabanından.',
    },
  ]
  return (
    <details className="kart nasil">
      <summary>
        <span>Bu sonuç nasıl bulundu?</span>
        <ChevronDown size={18} aria-hidden="true" />
      </summary>
      <ul>
        {satirlar.map((s) => (
          <li key={s.baslik}>
            <span className="nasil-ikon" aria-hidden="true">{s.ikon}</span>
            <span>
              <b>{s.baslik}</b>
              {s.metin}
            </span>
          </li>
        ))}
      </ul>
      {ns.kaynak === 'tahmin' && ns.olasiliklar && <Olasiliklar o={ns.olasiliklar} />}
      {r.ocr_metni && (
        <div className="ocr-metni">
          <b>Fotoğraftan okunan metin</b>
          <p>{r.ocr_metni}</p>
        </div>
      )}
    </details>
  )
}

function Olasiliklar({ o }: { o: Record<Harf, number> }) {
  return (
    <div className="olasilik">
      <b>Modelin sınıf olasılıkları</b>
      <ul>
        {(Object.keys(o) as Harf[]).map((h) => (
          <li key={h}>
            <span className={`ns-mini ns-${h.toLowerCase()}`}>{h}</span>
            <span className="olasilik-cubuk"><i style={{ width: `${o[h] * 100}%` }} /></span>
            <span className="olasilik-sayi">%{Math.round(o[h] * 100)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
