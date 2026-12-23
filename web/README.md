# Akıllı Gıda Etiketi: web arayüzü

React + Vite + TypeScript. Yalnızca `src/gida/servis.py` servisini kullanır (ayrıntılar: ana README, 16. bölüm).

```bash
npm ci
npm run dev      # http://127.0.0.1:5173 (istekler 8000 portundaki servise gider)
npm run build    # web/dist: servis bunu http://127.0.0.1:8000/ adresinde sunar
npm run lint
```

| Dosya | İçerik |
|---|---|
| `src/api.ts` | Servisle konuşan fonksiyonlar ve veri tipleri |
| `src/TaramaPaneli.tsx` | Tarama paneli: barkod, ürün adı, etiket fotoğrafı |
| `src/Sonuc.tsx` | Analiz sonucu: alerjenler, Nutri-Score, besin değerleri, içindekiler, katkılar, açıklama |
| `src/App.tsx` | Ekranlar arası geçiş ve istek yönetimi |
| `src/styles.css` | Bütün stiller (telefon önce; 1024 px üstünde iki sütun) |
