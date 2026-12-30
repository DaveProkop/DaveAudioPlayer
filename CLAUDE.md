# DaveAudioPlayer

Hudební přehrávač pro **Windows (PC)** a **Android**. Přehrává hudbu z lokálních složek,
které vybere uživatel. Rozpracované MVP: Rust jádro (`rust/`) a Flutter UI (`app/`).

## Komunikace
- S uživatelem mluv česky, stručně a věcně.
- Identifikátory v kódu, názvy crate a commit zprávy piš anglicky. Komentáře v kódu anglicky.
- Před většími rozhodnutími (nová závislost, změna architektury, změna schématu DB) se zeptej.

## Dokumentace (přečti před prací)
- `docs/01-koncept.md` – funkce, rozsah, Smart Mix (chytré přechody)
- `docs/02-architektura.md` – vlákna, crate, API Rust ↔ Flutter, platformní specifika
- `docs/03-databaze.md` – zdůvodnění návrhu databáze
- `db/schema.sql` – schéma SQLite (verze 1)

## Klíčová rozhodnutí (už odsouhlasená)
- **Stack:** Flutter (UI) + Rust (audio jádro, knihovna, analýza), propojení přes `flutter_rust_bridge`.
- **Jen lokální soubory.** Spotify a YouTube se NEintegrují (nejde je míchat do fronty s vlastním DSP).
- Hlavní Rust crate: symphonia (dekódování), cpal (výstup WASAPI/AAudio), rubato (resampling),
  rtrb (lock-free fronty), crossbeam-channel, rusqlite (bundled, FTS5), lofty (tagy),
  ebur128, Signalsmith Stretch (time-stretch, MIT, vendorovaný v crate `dap-stretch`), rusty-chromaprint, reqwest + tokio, notify, walkdir,
  image (jen jpeg/png/webp/bmp; náhledy obalů jako JPEG).
- Flutter: `audio_service` + `audio_session` pro Android (foreground service, notifikace, lock screen,
  audio focus). Windows SMTC je v Rustu (crate `windows`, modul `dap_api::media_controls`).
- Databáze: SQLite ve WAL režimu, jedno zapisující vlákno, více čtecích spojení.
- Android: přístup ke složkám přes `READ_MEDIA_AUDIO` a běžné cesty, ne SAF. `MainActivity` musí
  před startem Flutteru zavolat `initNative` (předá JavaVM a kontext do ndk-context pro cpal).
- Složky knihovny se nesmí překrývat (`dap_library::roots`).
- Opus se v MVP nepodporuje (symphonia ho nemá); doplní se později přes libopus.
- App ID `cz.daveprokop.daveaudioplayer`, minimální Android 8.0 (API 26).
- Bridge: flutter_rust_bridge 2.13; crate `api` se jmenuje `dap_api` (cargokit odvozuje název knihovny
  z názvu balíčku). Události do Dartu = jedna struktura `AppEvent` s `kind` (bez freezed).
- Sken knihovny běží po dávkách (`ScanJob`) jako úlohy jediného DB writer vlákna.

## Tvrdá pravidla
- **Audio vlákno (cpal callback) nesmí alokovat, zamykat ani dělat I/O.** Komunikuje jen přes lock-free fronty.
- Time-stretch a resampling běží v dekodérových vláknech decků, ne v callbacku.
- Inteligence přechodů je v plánovači (řídicí vlákno); mixer jen vyhodnocuje `TransitionPlan` (automatizační křivky).
- Na hranici FFI zachytávej panicky. Chyba dekódování = přeskočit track, nikdy pád aplikace.
- Ruční úpravy metadat (tabulka `tag_edit`) nesmí přepsat rescan souboru.
- Pozici přehrávání neposílat do Dartu každý frame – posílat čas + pozici + rychlost, Dart dopočítává.

## Vývoj (příkazy)
- Rust: `cd rust && cargo test --workspace && cargo clippy --workspace --all-targets`
- Flutter: `cd app && flutter run -d windows`, `flutter test`, `flutter test integration_test -d windows`
- Screenshoty UI na vygenerované knihovně: `flutter test integration_test/ui_screens_test.dart -d windows`
  (PNG do složky v proměnné `DAP_SHOTS`, jinak `%TEMP%\dap_shots`)
- Po změně `rust/crates/api/src/api/*`: `cd app && flutter_rust_bridge_codegen generate`
- Release (postup v `app/README.md`): `flutter build windows --release` (+ VC++ runtime DLL, zip
  do `dist/`), `flutter build apk --release --split-per-abi`. Android se podepisuje klíčem
  `secrets/daveaudioplayer.jks` přes `app/android/key.properties` – obojí mimo git, hesla
  nečíst ani nevypisovat. Stejným klíčem musí být podepsaná každá aktualizace.
- Windows vyžaduje zapnutý Režim vývojáře (Flutter pluginy používají symlinky).
- Konzolové nástroje: `cargo run -p dap-engine --example player -- <db> <složka>`,
  `cargo run -p dap-library --example scan -- <db> <složka> [hledání]`,
  `cargo run --release -p dap-engine --example bounds_report -- <db> [počet]`,
  `cargo run --release -p dap-engine --example energy_report -- <db> [počet] [každá n-tá]`

## Plánovaná struktura repozitáře
```
DaveAudioPlayer/
  CLAUDE.md
  docs/                 koncept, architektura, rozhodnutí
  db/                   schema.sql, migrace
  rust/                 Cargo workspace
    crates/audio-io  dsp  mixer  analysis  library  tags  metadata  engine  api
  app/                  Flutter aplikace
  design/               mockupy UI
```

## Pořadí vývoje
1. **MVP:** skenování složek, knihovna + hledání, fronta s drag&drop, gapless, 10pásmový EQ,
   jednoduchý crossfade s vyrovnáním hlasitosti. Ověřit řetězec Rust ↔ Flutter na Windows i Androidu.
2. Metadata (MusicBrainz, AcoustID, Cover Art Archive, LRCLIB) a jejich editace.
3. Smart Mix (analýza + typy přechodů + auto-řazení fronty).
4. Rozšiřující funkce (chytré playlisty, statistiky, scrobbling, texty, dálkové ovládání z mobilu, sync).

## Stav a další krok
Hotovo: knihovna (sken, tagy, hledání), fronta v DB, gapless (dva decky), 10pásmový EQ, bridge
do Flutteru ověřený integračním testem na Windows, ověřovací UI, ovládání médií (Windows SMTC
v Rustu ověřené testem, Android `audio_service`), crossfade s vyrovnáním hlasitosti
(EBU R128, −18 LUFS, analýza na pozadí; navazující skladby alba gapless), obaly alb (z tagů
nebo složky, JPEG náhledy 64/256/1024 px; v UI, SMTC i Android notifikaci), sledování složek
(notify, debounce 3 s, sken jen dotčených kořenů + sken při startu), UI podle
`design/mockups.html` (tmavé, akcent z obalu; PC: navigace + obsah + fronta, mobil: spodní
navigace + mini přehrávač; knihovna, alba, interpreti, detail, právě hraje, fronta, EQ, nastavení).
Tónina (Camelot) u skladeb: z tagu (TKEY/INITIALKEY, i Open Key a názvy tónin), jinak odhad
z chromagramu v analýze na pozadí (jistota < 1; tag má 1); štítky v seznamech a frontě,
kompatibilní tóniny k právě hrané zvýrazněné.
Tempo (BPM) z detekce/tagů (tag jen když souhlasí), Smart Mix řazení fronty (tónina + tempo,
návrh s potvrzením). Beatmatch přechody (mřížka dob, time-stretch `dap-stretch`, nástup na
dobu, prohození basů, návrat tempa). Chytré přechody podle páru skladeb: beatmatch,
filter sweep (jiné tempo), echo out (jiné tempo i tónina), tvrdý střih (dvě energické
skladby), jinak crossfade; přepínač v nastavení. Energie skladby (hlasitost + tempo) ve
štítku a v řazení fronty. Náhled přechodu (typ, odpočet, skok 10 s před mix) a ruční volba přechodu pro dvojici skladeb.
Režimy mixu Album / Rádio / Párty / Chill (profil crossfadu, typů přechodů a směru energie
v řazení) místo posuvníku crossfadu a přepínače.
Ořez ticha a fade-outů: přechody končí ve skutečném konci skladby (u fade-outu po poklesu
o 20 dB), další skladba začne prvním zvukem.
Ověřeno na Androidu (Samsung Galaxy A53, Android 16): start jádra (AAudio přes ndk-context),
přehrávání se zhasnutým displejem, výběr složek z MediaStore i SD karty.
Release 0.2.0 (Windows zip, podepsané APK) je v `dist/` a běží na telefonu. Na Androidu se C++ runtime
(`dap-stretch`) linkuje staticky (`c++_static`), APK nemá `libc++_shared.so`.
Místní zarovnání dob před beat přechodem (vlákno `aligner`: fáze z krátkého okna u konce
odcházející a u první doby příchozí, zpřesněná na nástupy ve zvuku; ±3 ms i s chybou tempa
0,1 BPM; místní tempo z proložení nástupů; bez ≥ 8 zřetelných stabilních úderů v okně →
skladba „beat_unsure“ → místo beatmatche filtr; `--example beat_report`). Výběr jiné skladby během hraní: prolnout 1,5 s / hned / jako další
(`player.switch_mode`, `ReplaceQueue`). Procházení podle složek, potvrzení vyprázdnění
fronty, délka přechodu v nastavení, „Právě hraje“ na mobilu bez posouvání.
Chytré playlisty (`dap_library::smart`: pravidla JSON v `playlist.rules`, jen povolená pole,
hodnoty jako SQL parametry), hodnocení 0–5 hvězd (`track.rating` = 2×), přeskočení
(Next v 1. polovině → `skip_count` + `play_history.skipped`), stránka Statistiky.
Scrobbling na ListenBrainz (token v `scrobble.listenbrainz_token`, engine řadí dohrané do
`scrobble`, vlákno `scrobbler` v API posílá po 50, opakuje; před vypnutím enginu se zastaví).
Last.fm a AcoustID čekají na registraci aplikace (API klíče).
Obaly alb online: MusicBrainz (hledání vydání, 1 dotaz/s) + Cover Art Archive (front-500),
u alba bez obalu tlačítko, hromadně v nastavení; miss 30 dní (`metadata_cache` 'caa').
Ruční úprava údajů skladby (`catalog::edit_track`: změněná pole do `tag_edit` → zamčená
proti rescanu; volitelně zápis do tagů souboru přes `dap_tags::write_fields`).
Texty písní: tag → soubor `.lrc` → LRCLIB (`dap-metadata`, reqwest blocking + rustls;
`ui.lyrics_online`, miss 30 dní v `metadata_cache`), synchronizované v „Právě hraje“.
Výběr výstupního zařízení (`player.output_device`, za běhu nový výstup a mixer, skladba
pokračuje na místě; odpojené zařízení → výchozí).
Obnova výstupu (`Control::check_output`): ztracený stream (změna trasy zvuku, např. připojení
Bluetooth na Androidu) nebo zařízení, které 2 s nežádá o zvuk, se samo otevře znovu a skladba
pokračuje na místě. Test přes `NullFault`; ověřeno na telefonu s Bluetooth reproduktorem.
Náhodné zamíchání dalších skladeb ve frontě. „Právě hraje“ má pevné výšky (nic neskáče, hlídá
`ui_screens_test`), údaje v mřížce 3×2; hvězdy jsou v „Upravit údaje“.
Ikona DAP: `design/icon/make_icon.py` generuje Windows .ico i Android (adaptivní) ikony.
Playlisty (`dap_library::playlists`, zápisy přes `Engine::db()` na zapisovací vlákno;
seznam, detail s přesouváním, přidání z menu skladby nebo alba, uložení fronty).
Zbývá do MVP: na Androidu ověřit sledování složek na sdíleném úložišti, sluchátka a crossfade. Vlastní presety EQ (JSON v `setting` `ui.eq_user_presets`). MVP UI je kompletní.
