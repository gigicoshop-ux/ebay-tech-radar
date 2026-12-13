import base64
import os
import statistics
import requests

EBAY_CLIENT_ID = os.environ["EBAY_CLIENT_ID"]
EBAY_CLIENT_SECRET = os.environ["EBAY_CLIENT_SECRET"]
TG_TOKEN = os.environ["TG_TOKEN"]
TG_CHAT_ID = os.environ["TG_CHAT_ID"]

# Parametri personalizzabili
PRODOTTI_DA_CERCARE = [
    "Sony WH-1000XM5",
    "AirPods Pro 2",
    "Nintendo Switch OLED",
    "PlayStation 5 Slim",
    "Garmin Fenix 7",
]
PAROLE_ESCLUSE = [
    "cover",
    "custodia",
    "cavo",
    "scatola",
    "box",
    "rotto",
    "guasto",
    "ricambi",
    "manuale",
    "pellicola",
]
PROFITTO_MINIMO_EUR = 30.0
ROI_MINIMO_PCT = 20.0


def get_ebay_token():
  auth = base64.b64encode(
      f"{EBAY_CLIENT_ID}:{EBAY_CLIENT_SECRET}".encode()
  ).decode()
  headers = {
      "Authorization": f"Basic {auth}",
      "Content-Type": "application/x-www-form-urlencoded",
  }
  data = {
      "grant_type": "client_credentials",
      "scope": "https://api.ebay.com/oauth/api_scope",
  }
  r = requests.post(
      "https://api.ebay.com/identity/v1/oauth2/token",
      headers=headers,
      data=data,
      timeout=15,
  )
  r.raise_for_status()
  return r.json()["access_token"]


def cerca_su_ebay(token, query):
  headers = {
      "Authorization": f"Bearer {token}",
      "X-EBAY-C-MARKETPLACE-ID": "EBAY_IT",
  }
  params = {
      "q": query,
      "limit": "40",
      "filter": "buyingOptions:{FIXED_PRICE},itemLocationCountry:IT",
  }
  r = requests.get(
      "https://api.ebay.com/buy/browse/v1/item_summary/search",
      headers=headers,
      params=params,
      timeout=15,
  )
  r.raise_for_status()
  return r.json().get("itemSummaries", [])


def invia_telegram(messaggio):
  url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
  requests.post(
      url,
      json={
          "chat_id": TG_CHAT_ID,
          "text": messaggio,
          "parse_mode": "Markdown",
          "disable_web_page_preview": True,
      },
      timeout=15,
  )


def analizza():
  token = get_ebay_token()
  for query in PRODOTTI_DA_CERCARE:
    items = cerca_su_ebay(token, query)
    validi = []
    for it in items:
      titolo = it.get("title", "").lower()
      if any(bad in titolo for bad in PAROLE_ESCLUSE):
        continue
      prezzo_obj = it.get("price", {})
      if prezzo_obj.get("currency") != "EUR":
        continue
      prezzo = float(prezzo_obj.get("value", 0))
      sped_list = it.get("shippingOptions", [])
      sped = (
          float(sped_list[0].get("shippingCost", {}).get("value", 0))
          if sped_list
          else 0.0
      )
      totale = prezzo + sped
      if totale > 20:
        validi.append({
            "titolo": it.get("title"),
            "totale": totale,
            "url": it.get("itemWebUrl"),
            "condizione": it.get("condition", "N/D"),
        })

    # Servono almeno 6 inserzioni simili per stimare un prezzo di mercato attendibile
    if len(validi) < 6:
      continue

    prezzi = sorted([x["totale"] for x in validi])
    # Usiamo la mediana centrale (scartando gli estremi) come valore reale di rivendita
    valore_mercato = statistics.median(prezzi[1:-1])

    for offerta in validi:
      costo_acq = offerta["totale"]
      commissioni_ebay = valore_mercato * 0.12  # ~12% commissioni rivendita
      sped_imballo = 9.0  # Spedizione e scatola
      margine_rischio = valore_mercato * 0.05  # 5% sicurezza

      profitto = (
          valore_mercato
          - costo_acq
          - commissioni_ebay
          - sped_imballo
          - margine_rischio
      )
      roi = (profitto / costo_acq) * 100

      if profitto >= PROFITTO_MINIMO_EUR and roi >= ROI_MINIMO_PCT:
        link_venduti = f"https://www.ebay.it/sch/i.html?_nkw={requests.utils.quote(query)}&LH_Sold=1&LH_Complete=1"
        msg = (
            f"🔥 *POTENZIALE AFFARE EBAY*\n"
            f"📦 *{offerta['titolo']}*\n"
            f"🏷 Condizione: {offerta['condizione']}\n"
            f"💶 Acquisto (sped. incl.): *{costo_acq:.2f} €*\n"
            f"📈 Rivendita stimata: *{valore_mercato:.2f} €*\n"
            f"💰 Profitto netto: *{profitto:.2f} €* (ROI: {roi:.0f}%)\n"
            f"👉 [Apri Offerta]({offerta['url']}) | [Verifica Venduti Reali]({link_venduti})"
        )
        invia_telegram(msg)


if __name__ == "__main__":
  analizza()
