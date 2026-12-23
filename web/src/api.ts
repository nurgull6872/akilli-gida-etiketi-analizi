// FastAPI servisinin cevap tipleri ve istekler (src/gida/servis.py)

export type Harf = 'A' | 'B' | 'C' | 'D' | 'E'

export interface NutriScore {
  deger: Harf | null
  kaynak: 'urun' | 'tahmin' | null
  olasiliklar: Record<Harf, number> | null
  not: string | null
}

export interface Alerjen {
  alerjen: string
  ad: string
  metindeki_ifade?: string | null
}

export interface Katki {
  kod: string
  ad: string
  siniflar: string[]
  metindeki_ifade: string
  aciklama: string | null
  not: string | null
  vegan: 'değil' | 'kaynağa bağlı' | null
  efsa_asiri_tuketim_riski: 'yüksek' | 'orta' | null
}

export interface BesinDuzeyi {
  anahtar: string
  ad: string
  deger: number
  duzey: 'düşük' | 'orta' | 'yüksek'
  esik_dusuk: number
  esik_yuksek: number
}

export interface Vurgu {
  ifade: string
  tur: 'alerjen' | 'katki'
  alerjen?: string
  kod?: string
}

export interface Analiz {
  urun_adi: string | null
  icindekiler: string | null
  nutriscore: NutriScore
  alerjenler: { icerir: Alerjen[]; icerebilir: Alerjen[] }
  katkilar: Katki[]
  besin_duzeyleri: BesinDuzeyi[]
  vurgular: Vurgu[]
  aciklama: {
    ozet: string
    bolumler: Record<string, string[]>
    uyari: string
    metin: string
    kaynak: 'sablon' | 'gemini'
    sablona_donus_sebebi: string | null
  }
  // Yalnızca barkodla gelen sonuçlarda
  barkod?: string
  urun_kaynagi?: 'yerel' | 'openfoodfacts'
  marka?: string | null
  gorsel?: string | null
  // Yalnızca fotoğraftan gelen sonuçlarda
  ocr_metni?: string
  // "baslik": İçindekiler başlığından sonrası; "model": başlık yoktu, model seçti
  icindekiler_kaynagi?: 'baslik' | 'model' | 'tamami'
}

export interface AramaSonucu {
  barkod: string
  ad: string
  marka: string | null
  gorsel: string | null
  nutriscore: Harf | null
}

export interface Saglik {
  nutriscore_modeli: boolean
  yerel_urun_sayisi: number
  gemini_anahtari: boolean
  ocr: string | null
}

// Fotoğraf okundu ama içinde içindekiler listesi bulunamadı: okunan metin de taşınır
export class OkumaHatasi extends Error {
  ocrMetni: string
  constructor(mesaj: string, ocrMetni: string) {
    super(mesaj)
    this.ocrMetni = ocrMetni
  }
}

// İptal edilen istek (kullanıcı "Vazgeç"e bastı ya da yeni istek gönderdi): hata gösterilmez
export class IptalHatasi extends Error {}

async function cevapOku<T>(istek: Promise<Response>, sinyal?: AbortSignal): Promise<T> {
  let cevap: Response
  try {
    cevap = await istek
  } catch {
    if (sinyal?.aborted) {
      if (sinyal.reason === 'zaman') throw new Error('Cevap çok uzun sürdü. Biraz sonra yeniden dene.')
      throw new IptalHatasi('İptal edildi')
    }
    throw new Error('Servise ulaşılamadı. Bilgisayarda servis çalışıyor mu? (uvicorn gida.servis:app)')
  }
  const veri = await cevap.json().catch(() => null)
  if (!cevap.ok) {
    const d = veri?.detail
    if (d && typeof d === 'object' && typeof d.mesaj === 'string') throw new OkumaHatasi(d.mesaj, d.ocr_metni ?? '')
    // FastAPI doğrulama hatası liste olarak gelebilir ([{msg, loc}]); ayrıntısı kullanıcıya anlamsız
    const detay = typeof d === 'string' ? d : Array.isArray(d) ? 'Girilen bilgi geçersiz; kontrol edip yeniden dene.' : null
    throw new Error(detay ?? `Bir hata oluştu (${cevap.status}). Biraz sonra yeniden dene.`)
  }
  return veri as T
}

export const api = {
  saglik: () => cevapOku<Saglik>(fetch('/saglik')),
  urun: (barkod: string, llm: boolean, sinyal?: AbortSignal) =>
    cevapOku<Analiz>(fetch(`/urun/${encodeURIComponent(barkod)}?llm=${llm}`, { signal: sinyal }), sinyal),
  ara: (q: string, sinyal?: AbortSignal) =>
    cevapOku<AramaSonucu[]>(fetch(`/ara?q=${encodeURIComponent(q)}`, { signal: sinyal }), sinyal),
  metin: (icindekiler: string, llm: boolean, sinyal?: AbortSignal) =>
    cevapOku<Analiz>(
      fetch('/analiz', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ icindekiler, llm }),
        signal: sinyal,
      }),
      sinyal,
    ),
  foto: (dosya: File, llm: boolean, sinyal?: AbortSignal) => {
    const veri = new FormData()
    veri.append('dosya', dosya)
    return cevapOku<Analiz>(fetch(`/ocr?llm=${llm}`, { method: 'POST', body: veri, signal: sinyal }), sinyal)
  },
}

// Denemek için gerçek ürünler (yerel veri kümesinden; Nutella yerelde yok, Open Food Facts'ten gelir)
export const ORNEKLER = [
  { barkod: '8690526075228', ad: 'Howbew', marka: 'Eti', neden: 'Çok alerjen ve katkı' },
  { barkod: '8691216022522', ad: 'Starmix Gummies', marka: 'Haribo', neden: 'Jelatin içeriyor' },
  { barkod: '8690787161029', ad: 'Tuzlu Sarı Leblebi', marka: 'Tadım', neden: 'Sade içerik' },
  { barkod: '3017620422003', ad: 'Nutella', marka: 'Ferrero', neden: "Open Food Facts'ten canlı" },
] as const

export const tr = (s: string) => s.charAt(0).toLocaleUpperCase('tr') + s.slice(1)
export const sayi = (n: number) =>
  n.toLocaleString('tr-TR', { maximumFractionDigits: n < 1 ? 2 : 1 })
