# Protect Vagt

**Protect Vagt** er en dansk Home Assistant-integration (HACS), der samler **Personvagt** og **Nummerpladevagt** i én samlet, generisk vagtcentral for dine kameraer.

Integrationen gør det let at få rolige, relevante alarmer uden støj: du får kun besked om personer på kameraerne i dine valgte tidsrum eller ved fravær/tilkoblet alarm, og nummerpladevagten skelner automatisk mellem kendte biler (velkomst) og ukendte biler (advarsel) med historik over de seneste aflæsninger.

---

## Hvad kan Protect Vagt?

### 1. Personvagt
- Overvåger én eller flere kamera-entiteter (`binary_sensor` eller `sensor`) for persondetektion.
- Kan kobles til en valgfri tilstedeværelses- eller alarm-entitet (`alarm_control_panel`, `zone`, `person`, `device_tracker`, `binary_sensor` eller `input_boolean`), så personvagten fx kun er skarp, når ingen er hjemme eller alarmen er tilkoblet.
- Understøtter et aktivt tidsrum (fx `22:00`–`06:00` over midnat eller `00:00`–`23:59` hele døgnet).
- Indbygget **cooldown** (fx 90 sekunder) mellem personbeskeder, så en person der bevæger sig foran flere kameraer ikke udløser gentagne push-notifikationer.
- **Tidsbegrænset pause** via knapper, service eller automationer: notifikationer holdes tilbage under pausen, mens hændelser stadig registreres i historik og døgn-tæller.

### 2. Nummerpladevagt
- Overvåger en nummerplade-sensor (`sensor`, læser både `state` og attributten `license_plate`).
- Sammenligner automatisk aflæste plader med en konfigurerbar whitelist i formatet `PLADE=Navn` (kommasepareret eller én pr. linje), fx `AB12345=Familie, CD67890=Gæst`.
- Normaliserer nummerplader automatisk (fjerner mellemrum og bindestreger, store bogstaver), så fx `ab 12-345` matcher `AB12345`.
- Sender valgfri velkomstbesked for kendte biler og advarsel ved ukendte nummerplader (kan slås til/fra i indstillingerne).
- Gemmer en rullende historik over de seneste 20 nummerplade-aflæsninger direkte på sensoren `sensor.protect_vagt_seneste_nummerplade`.

---

## Installation via HACS

1. Åbn **HACS** → **Integrationer** i Home Assistant.
2. Klik på menuen øverst til højre (⋮) → **Brugerdefinerede arkiver** (*Custom repositories*).
3. Indsæt URL'en: `https://github.com/MRDonnii/protect_vagt`
4. Vælg kategori **Integration** og klik **Tilføj**.
5. Søg efter **Protect Vagt**, klik **Hent**, og genstart Home Assistant.
6. Gå til **Indstillinger → Enheder og tjenester → Tilføj integration**, søg efter **Protect Vagt**, og følg opsætningen.

---

## Konfiguration (Opsætning & Indstillinger)

| Indstilling | Beskrivelse | Standard |
|---|---|---|
| `person_entities` | Liste af `binary_sensor` / `sensor` fra kameraer til persondetektion | `[]` |
| `presence_entity` | Valgfri entitet for fravær/alarm (tom = altid skarp i tidsrum) | `""` |
| `presence_mode` | Tolkning af tilstedeværelses-entitet (`auto`, `away`, `active_on`) | `auto` |
| `pause_minutes` | Standard varighed for pause i minutter | `30` |
| `cooldown_seconds` | Minimum antal sekunder mellem gentagne alarmer | `90` |
| `active_start` | Start på aktivt tidsrum (`TT:MM`) | `00:00` |
| `active_end` | Slut på aktivt tidsrum (`TT:MM`, understøtter nat-vinduer fx `22:00`–`06:00`) | `23:59` |
| `plate_sensor` | Valgfri `sensor` med nummerplader | `""` |
| `known_plates` | Kendte nummerplader som `PLADE=Navn`, fx `AB12345=Familie` | `""` |
| `unknown_plate_alert` | Aktivér advarsel og alarm-sensor ved ukendt nummerplade | `true` |
| `notify_known_plates` | Send velkomstbesked ved kendt nummerplade | `true` |
| `notify_services` | Liste af Home Assistant `notify.*`-tjenester | `[]` |
| `persistent_notifications` | Vis vedvarende notifikationer i Home Assistant | `true` |

---

## Entiteter

Integrationen opretter én samlet tjeneste-enhed (**Protect Vagt**) med følgende 10 entiteter:

### Kontakter (`switch`)
| Entity ID | Beskrivelse |
|---|---|
| `switch.protect_vagt_personvagt_aktiv` | Slår Personvagten til eller fra (tilstand huskes ved genstart) |
| `switch.protect_vagt_nummerpladevagt_aktiv` | Slår Nummerpladevagten til eller fra (tilstand huskes ved genstart) |

### Binære sensorer (`binary_sensor`)
| Entity ID | Beskrivelse |
|---|---|
| `binary_sensor.protect_vagt_person_detekteret` | `on`, når mindst ét overvåget kamera aktuelt registrerer en person |
| `binary_sensor.protect_vagt_ukendt_nummerplade` | `on`, når den seneste registrerede nummerplade er ukendt (nulstilles ved kendt plade) |
| `binary_sensor.protect_vagt_pauset` | `on`, mens notifikationer er sat på pause (attributter: `paused_until`, `remaining_minutes`) |

### Sensorer (`sensor`)
| Entity ID | Beskrivelse |
|---|---|
| `sensor.protect_vagt_seneste_haendelse` | Kort beskrivelse af den seneste person- eller nummerpladehændelse inkl. metadata i attributter |
| `sensor.protect_vagt_seneste_nummerplade` | Senest registrerede nummerplade med attributterne `known`, `owner`, `timestamp` og `history` (op til 20 poster) |
| `sensor.protect_vagt_haendelser_i_dag` | Samlet antal registrerede hændelser i dag (nulstilles automatisk ved midnat lokal tid) |

### Knapper (`button`)
| Entity ID | Beskrivelse |
|---|---|
| `button.protect_vagt_pause_30_min` | Sætter notifikationer på pause i 30 minutter |
| `button.protect_vagt_nulstil_pause` | Afslutter en aktiv pause med det samme |

---

## Services (Handlinger)

| Service | Parametre | Beskrivelse |
|---|---|---|
| `protect_vagt.pause` | `minutes` (valgfri, 1–1440) | Sætter notifikationer på pause i et valgt antal minutter (bruger konfigureret `pause_minutes`, hvis udeladt) |
| `protect_vagt.resume` | Ingen | Genoptager notifikationer med det samme |
| `protect_vagt.test_plate` | `plate` (påkrævet, fx `AB12345`) | Tester en nummerplade mod whitelist og opdaterer sensorer, historik og eventuelle notifikationer |

### Eksempel på brug i YAML-automation

```yaml
alias: "Protect Vagt – pause ved gæstetilstand"
trigger:
  - platform: state
    entity_id: input_boolean.gaester
    to: "on"
action:
  - action: protect_vagt.pause
    data:
      minutes: 180
```

---

## Hændelsesbus (`protect_vagt_event`)

Ved hver registreret hændelse udsender integrationen eventet `protect_vagt_event` på Home Assistants event-bus med felterne `type` (`person` / `plate`), `notified` samt kameranavn eller nummerplade-detaljer, så du nemt kan bygge egne opfølgende automationer.
