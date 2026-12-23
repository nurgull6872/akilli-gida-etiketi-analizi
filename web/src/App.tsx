import { useCallback, useEffect, useRef, useState } from 'react'
import { ScanBarcode, X } from 'lucide-react'
import { api, IptalHatasi, OkumaHatasi, ORNEKLER, type Analiz, type Saglik } from './api'
import Sonuc from './Sonuc'
import TaramaPaneli, { type Istek } from './TaramaPaneli'

// Fotoğraf okuma ve Gemini daha uzun sürer
const ZAMAN_ASIMI = { barkod: 30_000, metin: 30_000, foto: 90_000 }

const ilkBarkod = (() => {
  const b = new URLSearchParams(window.location.search).get('barkod')
  return b && /^\d{6,14}$/.test(b) ? b : null
})()

function adres(barkod: string | null) {
  const url = new URL(window.location.href)
  if (barkod) url.searchParams.set('barkod', barkod)
  else url.searchParams.delete('barkod')
  return url
}

const telefon = () => window.matchMedia('(max-width: 1023px)').matches

export default function App() {
  const [saglik, setSaglik] = useState<Saglik | null>(null)
  const [llm, setLlm] = useState(false)
  const [sonuc, setSonuc] = useState<Analiz | null>(null)
  const [yukleniyor, setYukleniyor] = useState(false)
  const [hata, setHata] = useState<string | null>(null)
  // İçindekiler bulunamayan fotoğrafta okunan metin: kullanıcı düzenleyip analiz edebilsin
  const [okunan, setOkunan] = useState<string | null>(null)
  // Telefonda tek ekran gösterilir: tarama ya da sonuç
  const [ekran, setEkran] = useState<'tara' | 'sonuc'>('tara')
  // Ekran okuyucuya kısa durum duyurusu (bütün sonuç alanı yerine)
  const [durum, setDurum] = useState('')
  const sonucAlani = useRef<HTMLDivElement>(null)
  const sira = useRef(0)
  const iptal = useRef<AbortController | null>(null)

  useEffect(() => {
    api.saglik().then(setSaglik).catch(() => setSaglik(null))
    // Geçersiz ?barkod= adresten silinir
    if (new URLSearchParams(window.location.search).has('barkod') && !ilkBarkod)
      window.history.replaceState(null, '', adres(null))
  }, [])

  // Telefonun geri tuşu sonuç ekranından taramaya döner (sayfadan çıkmaz)
  useEffect(() => {
    const geriGeldi = () => {
      setEkran('tara')
      window.history.replaceState(window.history.state, '', adres(null))
      window.scrollTo({ top: 0 })
    }
    window.addEventListener('popstate', geriGeldi)
    return () => window.removeEventListener('popstate', geriGeldi)
  }, [])

  const sonucEkraninaGec = useCallback(() => {
    if (telefon() && window.history.state?.ekran !== 'sonuc')
      window.history.pushState({ ekran: 'sonuc' }, '', window.location.href)
    setEkran('sonuc')
  }, [])

  const geri = useCallback(() => {
    if (window.history.state?.ekran === 'sonuc') return window.history.back()
    setEkran('tara')
    window.history.replaceState(window.history.state, '', adres(null))
    window.scrollTo({ top: 0 })
  }, [])

  const hatayiTemizle = useCallback(() => {
    setHata(null)
    setOkunan(null)
  }, [])

  const gonder = useCallback(
    async (istek: Istek) => {
      const no = ++sira.current
      iptal.current?.abort('kullanici')
      const denetim = new AbortController()
      iptal.current = denetim
      const zaman = window.setTimeout(() => denetim.abort('zaman'), ZAMAN_ASIMI[istek.tur])
      setYukleniyor(true)
      setHata(null)
      setOkunan(null)
      setDurum('Analiz ediliyor…')
      sonucEkraninaGec()
      try {
        const r =
          istek.tur === 'barkod'
            ? await api.urun(istek.barkod, llm, denetim.signal)
            : istek.tur === 'metin'
              ? await api.metin(istek.metin, llm, denetim.signal)
              : await api.foto(istek.dosya, llm, denetim.signal)
        if (no !== sira.current) return
        setSonuc(r)
        setDurum(`${r.urun_adi ?? 'Ürün'} analizi hazır.`)
        // Barkodla açılan ürünün bağlantısı paylaşılabilsin: ?barkod=...
        window.history.replaceState(window.history.state, '', adres(istek.tur === 'barkod' ? istek.barkod : null))
        requestAnimationFrame(() => {
          sonucAlani.current?.scrollTo({ top: 0 })
          window.scrollTo({ top: 0 })
        })
      } catch (e) {
        if (no !== sira.current) return
        // Eski sonuç yeni isteğin sonucuymuş gibi görünmesin
        setSonuc(null)
        if (e instanceof IptalHatasi) setDurum('Analiz iptal edildi.')
        else {
          setHata((e as Error).message)
          setDurum((e as Error).message)
          setOkunan(e instanceof OkumaHatasi && e.ocrMetni ? e.ocrMetni : null)
        }
        geri()
      } finally {
        clearTimeout(zaman)
        if (no === sira.current) setYukleniyor(false)
      }
    },
    [llm, sonucEkraninaGec, geri],
  )

  // Adreste ?barkod= varsa ürün doğrudan açılır
  const ilkAcilis = useRef(false)
  useEffect(() => {
    if (ilkAcilis.current) return
    ilkAcilis.current = true
    if (ilkBarkod) gonder({ tur: 'barkod', barkod: ilkBarkod })
  }, [gonder])

  return (
    <div className={`uygulama ekran-${ekran}`}>
      <p className="gorunmez" role="status" aria-live="polite">{durum}</p>
      <TaramaPaneli
        saglik={saglik}
        llm={llm}
        setLlm={setLlm}
        yukleniyor={yukleniyor}
        hata={hata}
        okunan={okunan}
        gonder={gonder}
        hatayiTemizle={hatayiTemizle}
        ilkBarkod={ilkBarkod}
      />
      <main className="sonuc-alani" ref={sonucAlani} aria-busy={yukleniyor}>
        {yukleniyor ? (
          <Iskelet vazgec={() => iptal.current?.abort('kullanici')} />
        ) : sonuc ? (
          <Sonuc r={sonuc} geri={geri} />
        ) : (
          <BosDurum onSec={(barkod) => gonder({ tur: 'barkod', barkod })} />
        )}
      </main>
    </div>
  )
}

/* Bilgisayarda sağ sütun ilk açılışta boş kalmasın: ne yapılacağını anlatır, örnek ürün sunar */
function BosDurum({ onSec }: { onSec: (barkod: string) => void }) {
  return (
    <div className="bos-ekran">
      <ScanBarcode size={40} aria-hidden="true" />
      <h2>Bir ürün seç, içindekileri senin yerine okuyalım</h2>
      <p>
        Barkodu yaz, ürün adını ara ya da etiketin fotoğrafını yükle. Alerjenler, katkı maddeleri, Nutri-Score ve
        sade Türkçe bir açıklama burada görünür.
      </p>
      <div className="bos-ornekler">
        {ORNEKLER.map((o) => (
          <button key={o.barkod} type="button" onClick={() => onSec(o.barkod)}>
            <b>{o.marka} {o.ad}</b>
            <small>{o.neden}</small>
          </button>
        ))}
      </div>
    </div>
  )
}

function Iskelet({ vazgec }: { vazgec: () => void }) {
  return (
    <div className="iskelet" aria-label="Analiz ediliyor">
      <button type="button" className="vazgec" onClick={vazgec}>
        <X size={18} aria-hidden="true" /> Vazgeç
      </button>
      <div className="isk isk-gorsel" />
      <div className="isk isk-baslik" />
      <div className="isk isk-satir" />
      <div className="isk isk-kart" />
      <div className="isk isk-kart kisa" />
      <div className="isk isk-kart" />
    </div>
  )
}
