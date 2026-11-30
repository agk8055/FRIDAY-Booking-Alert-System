# BookMyShow Internal Showtimes API Documentation

Documentation for BookMyShow's internal showtimes JSON endpoint, verified against live responses for both upcoming (`ET00439706` — *Avengers: Doomsday*) and active (`ET00526356`) listings in Kochi (`KOCH`).

---

## 1. Endpoints

### 1.1 Showtimes Endpoint

```http
GET https://in.bookmyshow.com/api/movies-data/v4/showtimes-by-event/primary-dynamic
```

No browser automation or HTML scraping is required; standard HTTP `GET` requests with the expected desktop headers and region parameters return structured JSON directly.

> [!NOTE]
> Live browser traffic may also call the `v5` path (`/api/movies-data/v5/showtimes-by-event/primary-dynamic`), though the `v4` endpoint remains directly callable from plain HTTP clients.

### 1.2 Regions Metadata Endpoint (Dynamic Region Lookup)

Instead of hardcoding `regionCode`, `lat`, `lon`, and `geohash`, you can resolve any city dynamically from BookMyShow's public CDN cache:

```http
GET https://in.bmscdn.com/discovery-catalog/response-cache/regions.json
```

* **Headers:** Standard `User-Agent` and `Accept: application/json`.
* **Encoding Quirk:** `in.bmscdn.com` returns a **UTF-8 BOM**, so decode with `utf-8-sig` (in Python: `raw.decode("utf-8-sig")`) before `json.loads()`.
* **Response Shape:** Look under `BookMyShow.TopCities[]` where each city object provides:
  * `RegionCode` (e.g., `"KOCH"`)
  * `RegionSlug` (e.g., `"kochi"`)
  * `Alias[]` (alternative city names/slugs, e.g., `"delhi:..."` — split on `":"` and take index `0`)
  * `Lat`, `Long`, `GeoHash`

---

## 2. Request Specification

### Query Parameters

| Parameter | Type | Required | Example | Description |
| :--- | :--- | :--- | :--- | :--- |
| `eventCode` | string | Yes | `ET00439706` | BookMyShow event ID (extracted from movie URL, matches `^ET\d{8,}$`). Note: each language/format has its own `eventCode`. |
| `dateCode` | string | No | `20261217` | Target date in `YYYYMMDD` format. Pass `""` (empty string) to default to today's date. |
| `isDesktop` | string | Yes | `"true"` | `"true"` for desktop web payload structure. |
| `regionCode` | string | Yes | `"KOCH"` | BookMyShow internal region code (e.g., `KOCH`, `CHEN`, `MUMBAI`, `NCR`, `BANG`). |
| `xLocationShared` | string | No | `"false"` | Whether browser geolocation was shared. |
| `lat` | string | Yes | `"9.932"` | Latitude for the selected region. |
| `lon` | string | Yes | `"76.267"` | Longitude for the selected region. |
| `memberId` | string | No | `""` | Optional logged-in member ID (can be empty). |
| `lsId` | string | No | `""` | Optional local-storage session ID (can be empty). |
| `subCode` | string | No | `""` | Optional sub-region code (can be empty). |

### Required & Recommended Headers

```http
User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36
Accept: application/json, text/plain, */*
Accept-Language: en-US,en;q=0.9
Referer: https://in.bookmyshow.com/movies/{region_slug}/buytickets/{event_code}/
sec-ch-ua: "Chromium";v="145", "Not:A-Brand";v="99"
sec-ch-ua-mobile: ?0
sec-ch-ua-platform: "macOS"
x-app-code: WEB
x-region-code: KOCH
x-region-slug: kochi
x-geohash: t9z
x-latitude: 9.932
x-longitude: 76.267
x-location-selection: manual
x-lsid: 
```

### Known Region Parameters

| URL Slug | `regionCode` | `regionSlug` | `lat` | `lon` | `geohash` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `chennai` | `CHEN` | `chennai` | `13.056` | `80.206` | `tf3` |
| `mumbai` | `MUMBAI` | `mumbai` | `19.076` | `72.878` | `te7` |
| `delhi-ncr` / `delhi` | `NCR` | `delhi-ncr` | `28.613` | `77.209` | `ttn` |
| `bengaluru` / `bangalore` | `BANG` | `bengaluru` | `12.972` | `77.594` | `tdr` |
| `hyderabad` | `HYD` | `hyderabad` | `17.385` | `78.487` | `tep` |
| `kolkata` | `KOLK` | `kolkata` | `22.573` | `88.364` | `tun` |
| `pune` | `PUNE` | `pune` | `18.520` | `73.856` | `te2` |
| `kochi` | `KOCH` | `kochi` | `9.932` | `76.267` | `t9z` |

---

## 3. Response Structure

Top-level JSON keys:

```json
{
  "data": { ... },
  "metadata": {}
}
```

### `data` Keys

- **Active showtimes response**:
  `meta`, `header`, `bottomSheetData`, `additionalData`, `topStickyWidgets`, `showtimeWidgets`, `coachmarksState`, `addOnWidgets`, `availableFilters`
- **No showtimes / bookings not open response**:
  `bottomSheetData`, `additionalData`, `topStickyWidgets`, `showtimeWidgets`, `staticWidget`, `addOnWidgets`, `errors`

---

### 3.1 `data.header` (Active Movies)

Present when showtimes exist. Contains the movie title:

```json
"header": {
  "title": {
    "styleId": "header-title-v2",
    "text": "Hail Mary"
  }
}
```

---

### 3.2 `data.topStickyWidgets`

A list of sticky UI widgets containing the date selector and selected format/language.

#### Date Strip (`type: "horizontal-block-list"`)

Each item in `data` represents a day (typically a 7-day window starting from today):

```json
{
  "type": "vertical-text-list",
  "id": "20261130",
  "styleId": "date-disabled",
  "data": [
    { "text": "MON", "styleId": "weekday-title" },
    { "text": "30", "styleId": "date-title-disabled" },
    { "text": "NOV", "styleId": "date-subtitle-disabled" }
  ]
}
```

**Date `styleId` values:**

| `styleId` | Meaning |
| :--- | :--- |
| `date-selected` | Currently selected & bookable |
| `date-default` | Available / bookable |
| `date-disabled` | Bookings not open / no shows |

#### Language & Format (`type: "horizontal-text-list"`)

```json
{
  "type": "horizontal-text-list",
  "data": [
    {
      "styleId": "format-style",
      "leftText": {
        "data": [
          {
            "components": [
              { "type": "text", "styleId": "format-left-title", "text": "English  •  2D" }
            ]
          }
        ]
      }
    }
  ]
}
```

---

### 3.3 `data.bottomSheetData.format-selector` (Multi-Format Movies)

When a movie has multiple formats (e.g., 2D, 3D, 4DX, Dolby Cinema), `bottomSheetData["format-selector"].widgets` provides:
1. `vertical-text-list` with `styleId: "bottomsheet-subtitle"` containing the movie name (useful when `data.header` is absent).
2. `chip-list` entries listing every language/format and its specific `eventCode` under `cta.additionalData.eventCode` (e.g., `ET00526329` for `DOLBY CINEMA 2D`).

---

### 3.4 `data.showtimeWidgets`

#### Case A: Shows Available (`type: "groupList"`)

Hierarchy:
`showtimeWidgets` (`type == "groupList"`) → `data` (`type == "venueGroup"`) → `data` (`type == "venue-card"`).

Each `venue-card` contains:
- `additionalData.venueCode` (e.g. `"PVMF"`)
- `additionalData.venueName` (or `additionalData.regionalName`, e.g. `"PVR: Forum Mall, Kochi"`)
- `additionalData.isFnBAvailable` / `isMTicketAvailable` (booleans)
- `showtimes[]`: list of showtime objects (in some SSR/response shapes, `showtimes[]` is empty and chips are instead nested under `showtimesSections[].showtimes[]`)
- Screen/format labels on each showtime chip: `chip.screenAttr` and `chip.cta.analytics.format` (e.g. `"LUXE"`, `"PXL"`)

**Showtime Object Schema:**

```json
{
  "title": "10:00 PM",
  "styleId": "orange-pill-with-border",
  "additionalData": {
    "sessionId": "47129",
    "availStatus": "2",
    "cutOffDateTime": "202611302245",
    "cutOffDateTimeEpoch": "1796058900",
    "showDateCode": "20261130",
    "showDateTime": "202611302200",
    "showTimeCode": "2200",
    "showTime": "10:00 PM",
    "categories": [
      {
        "priceCode": "RE",
        "curPrice": "500.00",
        "areaCatCode": "RE",
        "availStatus": "1",
        "seatLayout": true,
        "priceDesc": "RECLINER",
        "categoryRange": "1"
      }
    ]
  }
}
```

**`availStatus` Codes (Showtime & Category level):**

| Code | Meaning |
| :--- | :--- |
| `"0"` | Sold Out |
| `"1"` | Almost Full |
| `"2"` | Filling Fast |
| `"3"` | Available |

#### Case B: No Shows / Bookings Not Open (`type: "errorScreen"`)

```json
{
  "type": "errorScreen",
  "data": [
    {
      "title": "Uh-oh! We couldn't find anything.",
      "message": "There are no shows available for this date for the selected language format. Please try changing the date or the format of the movie.",
      "errorCode": "1a.6b.1103",
      "imageUrl": "https://assets-in.bmscdn.com/moviesmaster/movies-showtimes/v4/errors/no-showtimes-found-datecode.png"
    }
  ]
}
```

---

## 4. Minimal Python Example

```python
import requests

API_URL = "https://in.bookmyshow.com/api/movies-data/v4/showtimes-by-event/primary-dynamic"

headers = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://in.bookmyshow.com/movies/kochi/buytickets/ET00439706/",
    "x-app-code": "WEB",
    "x-region-code": "KOCH",
    "x-region-slug": "kochi",
    "x-geohash": "t9z",
    "x-latitude": "9.932",
    "x-longitude": "76.267",
    "x-location-selection": "manual",
}

params = {
    "eventCode": "ET00439706",
    "dateCode": "20261217",
    "isDesktop": "true",
    "regionCode": "KOCH",
    "xLocationShared": "false",
    "memberId": "",
    "lsId": "",
    "subCode": "",
    "lat": "9.932",
    "lon": "76.267",
}

resp = requests.get(API_URL, headers=headers, params=params, timeout=15)
resp.raise_for_status()
payload = resp.json()
```

---

## 5. Observed Quirks & Edge Cases

1. **Movie title location varies**: `data.header.title.text` is present when shows exist, but omitted in `errorScreen` responses. Conversely, `data.bottomSheetData["format-selector"]` only appears for multi-format movies. Check both when extracting the title.
2. **Date strip window**: `topStickyWidgets` (`horizontal-block-list`) only returns ~7 days starting from the current date, even if a `dateCode` further in the future (e.g., `20261217`) is queried.
3. **Per-format `eventCode` & variant-only venues**: Formats like `2D`, `3D`, `IMAX`, or `DOLBY CINEMA 2D` each have distinct `eventCode`s (listed in `format-selector`). Querying the base `eventCode` only returns showtimes for that specific format—venues selling only a variant (e.g., an IMAX-only cinema) will **not** appear in the base venue list. To get complete coverage, discover all `ET\d{5,}` codes in `format-selector` and union the results across variants.
4. **`dateCode` fallback & sole-date mismatch**: In `showtimes[].additionalData`, `showDateCode` is normally present, with `dateCode` or `cutOffDateTime[:8]` as fallbacks. Also check `data.additionalData.dateCode` against your requested `dateCode`—if the requested date isn't open yet, BookMyShow may return showtimes for a different active date instead.
5. **Event code verification**: Verify `data.additionalData.eventCode` matches the requested `eventCode` to guard against unexpected redirects/mismatches.
6. **Cloudflare / bot filtering**: Plain HTTP clients get `403`-challenged on HTML pages (`/explore/...`) and bare `curl`, whereas `/api/movies-data/v4/showtimes-by-event/primary-dynamic` passes when sending matching `User-Agent`, `sec-ch-ua`, `sec-ch-ua-platform`, `Referer`, and `x-*` headers (rotating macOS/Windows Chrome header pairs helps if a signature is rejected). If Cloudflare tightens to require a JS challenge, a **headed** browser (headless Chromium is blocked with `403`) is needed as a fallback, where the full payload can be read from `window.__INITIAL_STATE__.showtimesFunctionalApi` without DOM scraping.
