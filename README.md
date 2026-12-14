# Swiss Lake & River Swim Map · Badegewässer-Karte Schweiz

**Live map: https://divelux.github.io/swiss-lake-swim-map/**

A small static web map, built on Swiss open government data from [opendata.swiss](https://opendata.swiss/en), for people who swim in Swiss lakes and rivers:

- **Every official bathing water in Switzerland** (214 in the current FOEN data) with its EEA water quality rating: Excellent, Good, Sufficient, Poor or not classifiable, and the bathing season the rating refers to.
- **Latest cantonal results** for Zurich, Zug, Thurgau and Geneva: the assessment for each sampling date, the last samples in each popup, and for Zug the *E. coli* and enterococci counts per 100 mL. This adds 120 lidos and lake access points that are not on the federal list.
- A list of the bathing waters rated Poor or Sufficient, search, canton and lake/river filters, and colour by EEA rating or by latest cantonal result.
- English page with short German labels.

> **Check your canton's current bathing water information before you swim. This is not safety advice.** Results come from water sampled weeks or months ago and say nothing about the water today.

![Map of Switzerland with coloured markers for bathing waters in lakes and rivers](og-image.png)

## Data

| Dataset on opendata.swiss | Publisher | Terms of use | Used for |
|---|---|---|---|
| [Bathing water quality](https://opendata.swiss/en/dataset/badegewasserqualitat1) (geo.admin.ch download `ch.bafu.gewaesserschutz-badewasserqualitaet`) | Federal Office for the Environment FOEN | Open use | position, EEA classification, water body, canton, link to the cantonal office |
| [Badewasserqualität in öffentlichen Badeanstalten an Flüssen und Seen im Kanton Zürich](https://opendata.swiss/en/dataset/badewasserqualitat-in-offentlichen-badeanstalten-an-flussen-und-seen-im-kanton-zurich) | Gesundheitsdirektion Kanton Zürich | Open use. Must provide the source | assessment per sampling date |
| [Wasserqualität an Badeplätzen](https://opendata.swiss/en/dataset/wasserqualitat-an-badeplatzen) | Kanton Zug | Open use. Must provide the source | sites, *E. coli*, enterococci, assessment class |
| [Gewässerqualität an öffentlichen Badeplätzen im Kanton Thurgau](https://opendata.swiss/en/dataset/gewasserqualitat-an-offentlichen-badeplatzen-im-kanton-thurgau) + [Badegewässerqualität](https://opendata.swiss/en/dataset/badegewasserqualitat) (WFS positions) | Kanton Thurgau | Open use (must provide the source for the results) | class A–D per sampling date |
| [Qualité de l'eau des plages genevoises du lac](https://opendata.swiss/en/dataset/qualite-de-leau-des-plages-genevoises-du-lac1) | République et canton de Genève (SITG) | Open use | current status of each lake beach |

Sources: Federal Office for the Environment FOEN; Gesundheitsdirektion Kanton Zürich (Kantonales Labor Zürich); Kanton Zug; Kanton Thurgau; République et canton de Genève (SITG). Changes: Swiss LV95 coordinates converted to latitude and longitude (swisstopo approximation formulas); results grouped per place; a cantonal sampling point within 450 m of a FOEN bathing water in the same canton is shown as the same place. This project is independent and is not made or endorsed by the FOEN, opendata.swiss or any canton.

## How it stays current

The page reads `data/snapshot.json`, a copy saved by `update.py` (Python 3, standard library only):

```
python3 update.py
```

It downloads the five sources, reads the FOEN shapefile directly (no GIS libraries), and writes the snapshot with the date it was saved and each dataset's "last updated" date from the opendata.swiss catalogue API. Run it during the bathing season (June to September), then commit `data/snapshot.json`.

## Run locally

Any static server works, for example `python3 -m http.server` in this folder, then open http://localhost:8000/.

## Licence

Code: MIT License, © 2026 DIVELUX Inc. Data: see the table above. Map data © OpenStreetMap contributors. [Leaflet](https://leafletjs.com) 1.9, BSD 2-Clause (in `assets/leaflet`).

Made by [DIVELUX](https://diveluxsaunahat.com/pages/sauna-tools). The page and code were written with the help of an AI assistant and checked against the source data.
