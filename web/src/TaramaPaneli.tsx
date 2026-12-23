import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  Barcode,
  Camera,
  CameraOff,
  ClipboardType,
  FileText,
  ImageUp,
  Loader2,
  Search,
  Sparkles,
  X,
} from 'lucide-react'
import { api, ORNEKLER, type AramaSonucu, type Saglik } from './api'

export type Istek =
  | { tur: 'barkod'; barkod: string }
  | { tur: 'metin'; metin: string }
  | { tur: 'foto'; dosya: File }

type Sekme = 'barkod' | 'ad' | 'foto'

const SEKMELER: { id: Sekme; ad: string }[] = [
  { id: 'barkod', ad: 'Barkod' },
  { id: 'ad', ad: 'Ürün adı' },
  { id: 'foto', ad: 'Etiket foto' },
]

interface Props {
  saglik: Saglik | null
  llm: boolean
  setLlm: (v: boolean) => void
  yukleniyor: boolean
  hata: string | null
  okunan: string | null
  gonder: (istek: Istek) => void
  hatayiTemizle: () => void
  ilkBarkod: string | null
}

type Kamera = 'kapali' | 'acik' | 'hata'

export default function TaramaPaneli({ saglik, llm, setLlm, yukleniyor, hata, okunan, gonder: gonderUst, hatayiTemizle, ilkBarkod }: Props) {
  const [sekme, setSekmeHam] = useState<Sekme>('barkod')
  const [barkod, setBarkod] = useState(ilkBarkod ?? '')
  const [metinModu, setMetinModuHam] = useState(false)
  const [metin, setMetin] = useState('')
  const [dosya, setDosyaHam] = useState<File | null>(null)
  const [uyari, setUyari] = useState<string | null>(null)
  const [kamera, setKamera] = useState<Kamera>('kapali')
  const sekmeDugmeleri = useRef<(HTMLButtonElement | null)[]>([])

  // Sekme, mod ya da dosya değişince eski uyarı ve hata kalmasın
  const setSekme = (s: Sekme) => {
    setSekmeHam(s)
    setUyari(null)
    hatayiTemizle()
  }
  const setMetinModu = (m: boolean) => {
    setMetinModuHam(m)
    setUyari(null)
  }
  const setDosya = (f: File | null) => {
    setDosyaHam(f)
    setUyari(null)
    hatayiTemizle()
  }
  // Gönderince kamera kapanır (sonuç ekranında arkada açık kalmasın)
  const gonder = (istek: Istek) => {
    setKamera('kapali')
    gonderUst(istek)
  }

  // Sekmeler arasında ok tuşlarıyla geçiş (WAI-ARIA tablist)
  const sekmeTusu = (e: React.KeyboardEvent, i: number) => {
    const yon = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    const hedef = e.key === 'Home' ? 0 : e.key === 'End' ? SEKMELER.length - 1 : yon ? (i + yon + SEKMELER.length) % SEKMELER.length : -1
    if (hedef < 0) return
    e.preventDefault()
    setSekme(SEKMELER[hedef].id)
    sekmeDugmeleri.current[hedef]?.focus()
  }

  const barkodGonder = (kod = barkod) => {
    const temiz = kod.replace(/\D/g, '')
    if (temiz.length < 6 || temiz.length > 14) {
      setUyari('Barkod 6-14 haneli bir sayı olmalı. Ürünün arkasındaki çizgilerin altındaki numarayı yaz.')
      return
    }
    setBarkod(temiz)
    gonder({ tur: 'barkod', barkod: temiz })
  }

  const fotoGonder = () => {
    if (metinModu) {
      if (metin.trim().length < 3) return setUyari('İçindekiler metnini yapıştır ya da yaz.')
      return gonder({ tur: 'metin', metin: metin.trim() })
    }
    if (!dosya) return setUyari('Önce etiketin içindekiler kısmının fotoğrafını seç.')
    gonder({ tur: 'foto', dosya })
  }

  return (
    <section className="tarama" aria-label="Ürün tara">
      <div className="tarama-ust">
        <div className="marka">
          <span className="marka-isaret" aria-hidden="true">
            <svg viewBox="13 14 38 38">
              <path d="M20 18h17l9 9v19a3 3 0 0 1-3 3H20a3 3 0 0 1-3-3V21a3 3 0 0 1 3-3z" fill="currentColor" />
              <rect x="23" y="33" width="18" height="3.5" rx="1.75" fill="#E8833A" />
              <rect x="23" y="40" width="12" height="3.5" rx="1.75" fill="#9C86E8" />
            </svg>
          </span>
          <div>
            <h1>Akıllı Gıda Etiketi</h1>
            <p>İçindekileri senin yerine okur</p>
          </div>
        </div>

        <div className="sekmeler" role="tablist" aria-label="Arama yöntemi">
          {SEKMELER.map((s, i) => (
            <button
              key={s.id}
              ref={(el) => {
                sekmeDugmeleri.current[i] = el
              }}
              role="tab"
              type="button"
              tabIndex={sekme === s.id ? 0 : -1}
              onKeyDown={(e) => sekmeTusu(e, i)}
              aria-selected={sekme === s.id}
              aria-controls={`panel-${s.id}`}
              id={`sekme-${s.id}`}
              onClick={() => setSekme(s.id)}
            >
              {s.ad}
            </button>
          ))}
        </div>

        <Vizor sekme={sekme} kamera={kamera} setKamera={setKamera} onBarkod={(kod) => { setBarkod(kod); barkodGonder(kod) }} dosya={dosya} />
      </div>

      <div className="sayfa-alt" role="tabpanel" id={`panel-${sekme}`} aria-labelledby={`sekme-${sekme}`}>
        <span className="tutamac" aria-hidden="true" />

        {sekme === 'barkod' && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              barkodGonder()
            }}
          >
            <label className="alan-etiketi" htmlFor="barkod">Barkod numarası</label>
            <div className="girdi-kutu">
              <Barcode aria-hidden="true" size={20} />
              <input
                id="barkod"
                inputMode="numeric"
                autoComplete="off"
                placeholder="Ör. 13 haneli numara"
                value={barkod}
                onChange={(e) => setBarkod(e.target.value)}
              />
              {barkod && (
                <button type="button" className="temizle" aria-label="Barkodu sil" onClick={() => setBarkod('')}>
                  <X size={16} />
                </button>
              )}
            </div>
            <Ornekler onSec={(kod) => { setBarkod(kod); barkodGonder(kod) }} disabled={yukleniyor} />
            <Alt llm={llm} setLlm={setLlm} saglik={saglik} yukleniyor={yukleniyor} uyari={uyari} hata={hata}>
              İçeriği analiz et
            </Alt>
          </form>
        )}

        {sekme === 'ad' && (
          <AdArama
            onSec={(kod) => { setBarkod(kod); gonder({ tur: 'barkod', barkod: kod }) }}
            yukleniyor={yukleniyor}
            hata={hata}
            yerelSayi={saglik?.yerel_urun_sayisi}
          />
        )}

        {sekme === 'foto' && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              fotoGonder()
            }}
          >
            {metinModu ? (
              <>
                <label className="alan-etiketi" htmlFor="metin">İçindekiler metni</label>
                <textarea
                  id="metin"
                  rows={5}
                  maxLength={10000}
                  placeholder="Buğday unu, şeker, yağsız süt tozu, koruyucu (potasyum sorbat). Fındık içerebilir."
                  value={metin}
                  onChange={(e) => setMetin(e.target.value)}
                />
              </>
            ) : (
              <FotoSec dosya={dosya} setDosya={setDosya} ocr={saglik?.ocr} />
            )}
            {okunan && !metinModu && (
              <button
                type="button"
                className="metin-dugme"
                onClick={() => {
                  setMetin(okunan)
                  setMetinModu(true)
                }}
              >
                <FileText size={16} aria-hidden="true" /> Okunan metni düzenleyip analiz et
              </button>
            )}
            <button type="button" className="metin-dugme" onClick={() => setMetinModu(!metinModu)}>
              {metinModu ? <ImageUp size={16} aria-hidden="true" /> : <ClipboardType size={16} aria-hidden="true" />}
              {metinModu ? 'Fotoğraf yükle' : 'Fotoğraf yerine metni yapıştır'}
            </button>
            <Alt llm={llm} setLlm={setLlm} saglik={saglik} yukleniyor={yukleniyor} uyari={uyari} hata={hata}>
              {metinModu ? 'Metni analiz et' : 'Fotoğrafı oku ve analiz et'}
            </Alt>
          </form>
        )}
      </div>
    </section>
  )
}

/* Vizör: barkod sekmesinde kamera (tarayıcı destekliyorsa), fotoğraf sekmesinde seçilen görsel */
function Vizor({ sekme, kamera, setKamera, onBarkod, dosya }: { sekme: Sekme; kamera: Kamera; setKamera: (k: Kamera) => void; onBarkod: (kod: string) => void; dosya: File | null }) {
  const video = useRef<HTMLVideoElement>(null)
  const destek = typeof window !== 'undefined' && 'BarcodeDetector' in window && !!navigator.mediaDevices
  const onizleme = useOnizleme(dosya)
  const geriCagir = useRef(onBarkod)
  useEffect(() => {
    geriCagir.current = onBarkod
  })

  useEffect(() => {
    if (kamera !== 'acik' || sekme !== 'barkod') return
    let akis: MediaStream | null = null
    let zamanlayici = 0
    let bitti = false
    ;(async () => {
      try {
        akis = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
        // Kamera izni gelene kadar sekme değiştiyse ya da kapatıldıysa akış hemen durdurulur
        if (bitti || !video.current) {
          akis.getTracks().forEach((t) => t.stop())
          return
        }
        video.current.srcObject = akis
        await video.current.play()
        // @ts-expect-error BarcodeDetector her tarayıcıda tanımlı değil
        const dedektor = new window.BarcodeDetector({ formats: ['ean_13', 'ean_8', 'upc_a', 'upc_e'] })
        const tara = async () => {
          if (bitti || !video.current) return
          const kodlar = await dedektor.detect(video.current).catch(() => [])
          if (kodlar.length) {
            setKamera('kapali')
            geriCagir.current(kodlar[0].rawValue)
            return
          }
          zamanlayici = window.setTimeout(tara, 250)
        }
        tara()
      } catch {
        if (!bitti) setKamera('hata')
      }
    })()
    return () => {
      bitti = true
      clearTimeout(zamanlayici)
      akis?.getTracks().forEach((t) => t.stop())
    }
  }, [kamera, sekme, setKamera])

  if (sekme === 'ad') return null

  if (sekme === 'foto') {
    return (
      <div className="vizor vizor-foto">
        {onizleme ? (
          <img src={onizleme} alt="Seçilen etiket fotoğrafı" />
        ) : (
          <div className="vizor-bos">
            <ImageUp size={28} aria-hidden="true" />
            <p>İçindekiler kısmı düz, net ve tek parça görünsün</p>
          </div>
        )}
        <Koseler />
      </div>
    )
  }

  return (
    <div className="vizor">
      {kamera === 'acik' ? (
        <video ref={video} muted playsInline aria-label="Kamera görüntüsü" />
      ) : (
        <div className="vizor-bos">
          <BarkodCizimi />
          <p>
            {kamera === 'hata'
              ? 'Kameraya erişilemedi. Barkod numarasını aşağıya yazabilirsin.'
              : destek
                ? 'Barkodu kameraya göster ya da numarasını aşağıya yaz'
                : 'Barkod numarasını aşağıya yaz'}
          </p>
        </div>
      )}
      <Koseler />
      {kamera === 'acik' && <span className="tarama-cizgisi" aria-hidden="true" />}
      {destek && (
        <button
          type="button"
          className="kamera-dugme"
          onClick={() => setKamera(kamera === 'acik' ? 'kapali' : 'acik')}
        >
          {kamera === 'acik' ? <CameraOff size={16} aria-hidden="true" /> : <Camera size={16} aria-hidden="true" />}
          {kamera === 'acik' ? 'Kamerayı kapat' : 'Kamerayla tara'}
        </button>
      )}
    </div>
  )
}

function Koseler() {
  return (
    <span className="koseler" aria-hidden="true">
      <i /><i /><i /><i />
    </span>
  )
}

/* EAN-13 benzeri çizgiler: yalnızca vizörün boş hâli için çizim */
function BarkodCizimi() {
  const desen = [3, 1, 1, 2, 3, 1, 2, 1, 1, 3, 2, 1, 1, 1, 3, 2, 1, 2, 1, 1, 3, 1, 2, 2, 1, 1, 3, 1, 1, 2, 1, 3]
  let x = 0
  return (
    <svg className="barkod-cizim" viewBox="0 0 120 56" aria-hidden="true">
      {desen.map((g, i) => {
        const cizgi = i % 2 === 0 ? <rect key={i} x={x} y={0} width={g * 1.4} height={44} rx={0.3} /> : null
        x += g * 1.6
        return cizgi
      })}
      <text x="60" y="55" textAnchor="middle">8 690526 075228</text>
    </svg>
  )
}

function useOnizleme(dosya: File | null) {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    if (!dosya) return setUrl(null)
    const u = URL.createObjectURL(dosya)
    setUrl(u)
    return () => URL.revokeObjectURL(u)
  }, [dosya])
  return url
}

function FotoSec({ dosya, setDosya, ocr }: { dosya: File | null; setDosya: (f: File | null) => void; ocr?: string | null }) {
  return (
    <>
      <label className="foto-sec">
        <input
          type="file"
          accept="image/*"
          onChange={(e) => setDosya(e.target.files?.[0] ?? null)}
        />
        <Camera size={22} aria-hidden="true" />
        <span>
          <b>{dosya ? dosya.name : 'Fotoğraf çek ya da seç'}</b>
          <small>{dosya ? `${boyut(dosya.size)} · değiştirmek için dokun` : 'JPG, PNG ya da HEIC · en çok 10 MB'}</small>
        </span>
      </label>
      <p className="ipucu">
        {ocr === 'vision'
          ? 'Fotoğraf bu bilgisayarda okunur, dışarı gönderilmez.'
          : ocr === 'tesseract'
            ? 'Bu kurulumdaki okuyucu (Tesseract) eğik ya da kıvrık etiketlerde zorlanır; okunmazsa metni yapıştır.'
            : ocr === null
              ? 'Bu kurulumda fotoğraf okuyucu yok; metni yapıştırarak deneyebilirsin.'
              : 'Fotoğraf bu bilgisayarda okunur, dışarı gönderilmez.'}
      </p>
    </>
  )
}

function boyut(bayt: number) {
  return bayt < 1024 * 1024
    ? `${Math.max(1, Math.round(bayt / 1024)).toLocaleString('tr-TR')} KB`
    : `${(bayt / 1024 / 1024).toLocaleString('tr-TR', { maximumFractionDigits: 1 })} MB`
}

function Ornekler({ onSec, disabled }: { onSec: (kod: string) => void; disabled: boolean }) {
  return (
    <div className="ornekler">
      <span className="ornekler-baslik">Denemek için</span>
      <div className="ornek-liste">
        {ORNEKLER.map((o) => (
          <button key={o.barkod} type="button" onClick={() => onSec(o.barkod)} disabled={disabled}>
            <b>{o.ad}</b>
            <small>{o.neden}</small>
          </button>
        ))}
      </div>
    </div>
  )
}

function AdArama({ onSec, yukleniyor, hata, yerelSayi }: { onSec: (kod: string) => void; yukleniyor: boolean; hata: string | null; yerelSayi?: number }) {
  const [q, setQ] = useState('')
  const [sonuc, setSonuc] = useState<AramaSonucu[] | null>(null)
  const [araniyor, setAraniyor] = useState(false)
  const [aramaHatasi, setAramaHatasi] = useState<string | null>(null)

  useEffect(() => {
    const sorgu = q.trim()
    if (sorgu.length < 2) {
      setSonuc(null)
      setAraniyor(false)
      return
    }
    const iptal = new AbortController()
    const zaman = setTimeout(async () => {
      setAraniyor(true)
      setAramaHatasi(null)
      try {
        setSonuc(await api.ara(sorgu, iptal.signal))
      } catch (e) {
        if (!iptal.signal.aborted) setAramaHatasi((e as Error).message)
      } finally {
        if (!iptal.signal.aborted) setAraniyor(false)
      }
    }, 220)
    return () => {
      clearTimeout(zaman)
      iptal.abort()
    }
  }, [q])

  return (
    <div className="ad-arama">
      <label className="alan-etiketi" htmlFor="ad">Ürün adı</label>
      <div className="girdi-kutu">
        {araniyor ? <Loader2 className="donen" size={20} aria-hidden="true" /> : <Search size={20} aria-hidden="true" />}
        <input
          id="ad"
          autoComplete="off"
          placeholder="Ürün adı ara… (ör. gofret, leblebi)"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          autoFocus
        />
        {q && (
          <button type="button" className="temizle" aria-label="Aramayı sil" onClick={() => setQ('')}>
            <X size={16} />
          </button>
        )}
      </div>
      {aramaHatasi && <p className="hata" role="alert">{aramaHatasi}</p>}
      {hata && <p className="hata" role="alert">{hata}</p>}
      {sonuc === null ? (
        <p className="ipucu">
          {yerelSayi ? `${yerelSayi.toLocaleString('tr-TR')} Türkiye ürünü arasında arar.` : 'Yerel ürün listesinde arar.'} En az 2 harf yaz.
        </p>
      ) : sonuc.length === 0 ? (
        <p className="ipucu">“{q.trim()}” adında ürün bulunamadı. Barkodla ya da etiket fotoğrafıyla dene.</p>
      ) : (
        <ul className="arama-sonuc" aria-label="Arama sonuçları">
          {sonuc.map((s) => (
            <li key={s.barkod}>
              <button type="button" onClick={() => onSec(s.barkod)} disabled={yukleniyor}>
                <UrunKucukResim gorsel={s.gorsel} ad={s.ad} />
                <span className="arama-metin">
                  <b>{s.ad}</b>
                  <small>{[s.marka, s.barkod].filter(Boolean).join(' · ')}</small>
                </span>
                {s.nutriscore && (
                  <span className={`ns-mini ns-${s.nutriscore.toLowerCase()}`} aria-label={`Nutri-Score ${s.nutriscore}`}>
                    {s.nutriscore}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function UrunKucukResim({ gorsel, ad }: { gorsel: string | null | undefined; ad: string }) {
  const [bozuk, setBozuk] = useState(false)
  if (!gorsel || bozuk) {
    return (
      <span className="kucuk-resim bos" aria-hidden="true">
        {ad.trim().charAt(0).toLocaleUpperCase('tr')}
      </span>
    )
  }
  return <img className="kucuk-resim" src={gorsel} alt="" loading="lazy" onError={() => setBozuk(true)} />
}

function Alt({
  children,
  llm,
  setLlm,
  saglik,
  yukleniyor,
  uyari,
  hata,
}: {
  children: React.ReactNode
  llm: boolean
  setLlm: (v: boolean) => void
  saglik: Saglik | null
  yukleniyor: boolean
  uyari: string | null
  hata: string | null
}) {
  const geminiYok = saglik !== null && !saglik.gemini_anahtari
  return (
    <div className="alt">
      {(uyari || hata) && <p className="hata" role="alert">{uyari ?? hata}</p>}
      <label className={`anahtar ${geminiYok ? 'pasif' : ''}`}>
        <input type="checkbox" checked={llm && !geminiYok} disabled={geminiYok} onChange={(e) => setLlm(e.target.checked)} />
        <span className="anahtar-kutu" aria-hidden="true" />
        <span>
          <span className="anahtar-baslik"><Sparkles size={14} aria-hidden="true" /> Açıklamayı Gemini yazsın</span>
          <small>{geminiYok ? 'Bu kurulumda Gemini anahtarı yok' : 'Bilgiler yine kurallardan gelir, Gemini yalnızca cümle kurar'}</small>
        </span>
      </label>
      <button className="ana-dugme" type="submit" disabled={yukleniyor}>
        {yukleniyor ? <Loader2 className="donen" size={18} aria-hidden="true" /> : null}
        {yukleniyor ? 'Analiz ediliyor…' : children}
        {!yukleniyor && <ArrowRight size={18} aria-hidden="true" />}
      </button>
    </div>
  )
}
