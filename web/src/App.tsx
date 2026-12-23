import { useCallback, useEffect, useRef, useState } from 'react'
import { ScanBarcode } from 'lucide-react'
import { api, OkumaHatasi, ORNEKLER, type Analiz, type Saglik } from './api'
import Sonuc from './Sonuc'
import TaramaPaneli, { type Istek } from './TaramaPaneli'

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
  const sonucAlani = useRef<HTMLDivElement>(null)
  const sira = useRef(0)

  useEffect(() => {
    api.saglik().then(setSaglik).catch(() => setSaglik(null))
  }, [])

  const gonder = useCallback(
    async (istek: Istek) => {
      const no = ++sira.current
      setYukleniyor(true)
      setHata(null)
      setOkunan(null)
      setEkran('sonuc')
      try {
        const r =
          istek.tur === 'barkod'
            ? await api.urun(istek.barkod, llm)
            : istek.tur === 'metin'
              ? await api.metin(istek.metin, llm)
              : await api.foto(istek.dosya, llm)
        if (no !== sira.current) return
        setSonuc(r)
        // Barkodla açılan ürünün bağlantısı paylaşılabilsin: ?barkod=...
        const url = new URL(window.location.href)
        if (istek.tur === 'barkod') url.searchParams.set('barkod', istek.barkod)
        else url.searchParams.delete('barkod')
        window.history.replaceState(null, '', url)
        requestAnimationFrame(() => {
          sonucAlani.current?.scrollTo({ top: 0 })
          window.scrollTo({ top: 0 })
        })
      } catch (e) {
        if (no !== sira.current) return
        setHata((e as Error).message)
        setOkunan(e instanceof OkumaHatasi && e.ocrMetni ? e.ocrMetni : null)
        setEkran('tara')
      } finally {
        if (no === sira.current) setYukleniyor(false)
      }
    },
    [llm],
  )

  // Adreste ?barkod= varsa ürün doğrudan açılır
  const ilkAcilis = useRef(false)
  useEffect(() => {
    if (ilkAcilis.current) return
    ilkAcilis.current = true
    const barkod = new URLSearchParams(window.location.search).get('barkod')
    if (barkod && /^\d{6,14}$/.test(barkod)) gonder({ tur: 'barkod', barkod })
  }, [gonder])

  return (
    <div className={`uygulama ekran-${ekran}`}>
      <TaramaPaneli saglik={saglik} llm={llm} setLlm={setLlm} yukleniyor={yukleniyor} hata={hata} okunan={okunan} gonder={gonder} />
      <main className="sonuc-alani" ref={sonucAlani} aria-busy={yukleniyor} aria-live="polite">
        {yukleniyor ? (
          <Iskelet />
        ) : sonuc ? (
          <Sonuc r={sonuc} geri={() => setEkran('tara')} />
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

function Iskelet() {
  return (
    <div className="iskelet" aria-label="Analiz ediliyor">
      <div className="isk isk-gorsel" />
      <div className="isk isk-baslik" />
      <div className="isk isk-satir" />
      <div className="isk isk-kart" />
      <div className="isk isk-kart kisa" />
      <div className="isk isk-kart" />
    </div>
  )
}
