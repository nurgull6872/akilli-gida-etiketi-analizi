# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React + Vite + TypeScript in `web/`; the built files are served by the existing FastAPI service (`src/gida/servis.py`), so running the interface needs only Python. Node.js is needed only to change the interface.

## Users

Two audiences, both confirmed:

- **Shoppers in Turkey** who read food labels because of an allergy, coeliac disease or a vegan diet, often standing in a supermarket aisle with a phone. Their job: "Is this product safe and suitable for me?" in a few seconds.
- **Project reviewers** (instructor, jury, employer) evaluating the system on a laptop. Their job: see what the system does and how trustworthy each part is (model, OCR, Gemini, validation).

The interface should look and work like a real consumer app, while letting a reviewer open up how each result was produced.

## Product Purpose

Turn the small print on the back of a food package into a plain-Turkish answer: allergens (contains / may contain), suitability (gluten-free, vegan), additives with what they do, nutrition levels and Nutri-Score. Input is a barcode, a pasted ingredients list, or a photo of the label.

Success: a shopper gets a correct, understandable answer without reading the label; a reviewer understands the pipeline and its limits.

## Positioning

Every fact comes from rules and a curated knowledge base, not from a language model. Gemini only rephrases, its output is validated in code, and the template is shown whenever validation fails. The system says only what is certain: absence of allergens is never presented as "safe", "vegan" or "gluten-free".

## Operating Context

- Phone in a supermarket, one hand, variable light; camera used for label photos.
- Laptop during a demo, with the FastAPI service running locally (`uvicorn gida.servis:app`) or in Docker.
- Data source: Open Food Facts (local Turkish subset, live API fallback for unknown barcodes).

## Capabilities and Constraints

- Endpoints: `GET /urun/{barkod}`, `POST /analiz`, `POST /ocr` (photo), `GET /saglik`; `llm=true` asks Gemini to write the explanation.
- Nutri-Score: the product's own value when known; otherwise a model prediction that must be labelled as a prediction with its probability, never presented as official.
- 14 legally required allergens; additives by E code with knowledge-base explanations for the 62 most common; EFSA over-consumption risk flag; FSA traffic-light levels for fat, saturated fat, sugar, salt.
- OCR: macOS Vision locally (good), Tesseract in Docker (weak, see README §13). Photos never leave the machine.
- Every result carries a disclaimer: automatic extraction may be wrong; people with allergies should check the package.
- Language: Turkish only.

## Brand Commitments

- Name: "Akıllı Gıda Etiketi".
- Concept flow in `docs/uygulama-akisi.svg`: Tara → Analiz et → Açıkla.
- Voice: plain, calm Turkish; no fear language ("zararlı", "tehlikeli"), no health claims.

## Evidence on Hand

- Real products: local Open Food Facts Turkish subset (17,415 products); sample barcodes 8691070634701 (helva), 3017620422003 (Nutella).
- Measured results in README (allergen test F1 0.95, additive test F1 0.98, OCR, Gemini trial). No testimonials, user counts or ratings exist; do not invent them.

## Product Principles

1. Answer "is it suitable for me?" first; details second.
2. Only state what is certain; label predictions and uncertainty as such.
3. Show where each answer came from, without making the shopper read it.
4. Never hide the disclaimer for people with allergies.

## Accessibility & Inclusion

Allergen and suitability status must never rely on colour alone (text labels and icons as well). Readable in bright supermarket light; large touch targets for one-handed phone use.
