# WOLF PC Cleaner – PTGamingSK WOLF EDITION

Slovenský nástroj na analýzu úložiska a čistenie vybraných dočasných súborov. Verzia 1.2.0. Windows x64, bez administrátorských práv. Pred čistením zatvorte hry a prehliadače; schválené súbory sa odstraňujú natrvalo. Nejde o digitálne podpísaný program.

## Prvé vydanie

1. Vytvorte verejný repozitár `ptgamingsk/wolf-pc-cleaner`.
2. Nahrajte zdrojové súbory a `.github/workflows/windows-release.yml` (pri použití webu GitHub možno vytvoriť workflow samostatne cez Create new file s celou cestou).
3. V Actions → Windows EXE → Run workflow spustite zostavenie s `release_draft` zapnutým. Ak workflow nemá oprávnenia na vytvorenie vydania, skontrolujte nastavenia Actions alebo vytvorte draft ručne s oboma súbormi z artefaktu.
4. Z draftu alebo Actions artefaktu stiahnite EXE a otestujte ho na Windows 11 bez práv správcu. Pred verejným vydaním overte analýzu, čistenie na testovacích súboroch a aktualizácie. Draft nezobrazuje verejný aktualizačný kanál; reálnu aktualizáciu overte najprv v samostatnom testovacom kanáli alebo na vlastnom PC po zverejnení testovaných vydaní.
5. Až po kontrole publikujte draft. Trvalý odkaz pre web: `https://github.com/ptgamingsk/wolf-pc-cleaner/releases/latest/download/WOLF-PC-Cleaner.exe`.

## Ďalšie vydania

Zvýšte `VERSION` v `wolf_update.py` a upravte zobrazenú verziu v `.pyw`. Spustite rovnaký workflow. Vznikne nový draft s EXE a manifestom SHA-256. Po overení publikujte. Odkaz na webe sa nemení. Pri už existujúcom tagu workflow zlyhá namiesto prepisovania vydania.

Aktualizácia je dobrovoľná, s kontrolou veľkosti a SHA-256. SHA-256 nenahrádza podpis vydavateľa; chráňte účet GitHub pomocou 2FA. Windows SmartScreen môže upozorniť na nepodpísanú aplikáciu. Nevypínajte ochranu Windows.
