# WOLF PC Cleaner

**PTGamingSK – WOLF EDITION**

WOLF PC Cleaner je slovenská aplikácia pre Windows, ktorá pomáha uvoľniť miesto na disku a odstrániť vybrané nepotrebné súbory.

## Funkcie

- Prehľad kapacity diskov a voľného miesta.
- Analýza dočasných súborov.
- Čistenie vyrovnávacej pamäte Chrome, Edge a Firefox.
- Čistenie DirectX Shader Cache a chybových výpisov Windows.
- Výber kategórií a potvrdenie pred čistením.
- Kontrola dostupnosti nových verzií priamo v aplikácii.
- Slovenské rozhranie v dizajne WOLF EDITION.

## Stiahnutie

**Vydaná verzia: 1.4.0**

Verzia 1.4.0 je dostupná na stiahnutie.

[Stiahnuť WOLF PC Cleaner 1.4.0 (EXE)](https://github.com/ptgamingsk/wolf-pc-cleaner/releases/download/v1.4.0/WOLF-PC-Cleaner.exe)

[Prejsť na vydania aplikácie](https://github.com/ptgamingsk/wolf-pc-cleaner/releases)

Určené pre Windows 11 (64-bit). Hotová EXE aplikácia nevyžaduje inštaláciu Pythonu.

Pred čistením uložte rozpracovanú prácu a zatvorte hry a prehliadače. Potvrdené súbory sa odstraňujú natrvalo. Aplikácia zatiaľ nemá digitálny podpis.

## WOLF PC Cleaner 1.5.0 – Network Boost Update

Pripravovaná verzia pridáva sieťovú diagnostiku v slovenčine, češtine a angličtine. Aplikácia meria ICMP odozvu, stratu paketov a jitter, prenos dát cez HTTPS k serveru Cloudflare a odozvu jednotlivých DNS resolverov cez UDP. Streamovací režim používa sériu uploadov na odhad bitrate pre OBS, YouTube, Kick a Twitch. Diagnostiku vrátane údajov o adaptéroch je možné exportovať do JSON.

Smart Network Boost dovolí potvrdiť zmenu IPv4 DNS na aktívnej fyzickej karte s automatickým nastavením DNS a nameraným prínosom. Pred zmenou uloží pôvodný režim a identifikátor karty. Obnovenie vráti kartu do automatického režimu. Samostatné EXE vyžiada UAC na zmenu DNS alebo vyčistenie cache. Store balík poskytuje zálohu, otvorenie natívnych nastavení Windows a následné overenie ručnej zmeny. Na spravovaných sieťach alebo pri už ručne nastavenom DNS aplikácia poskytuje diagnostiku.

- Testy zdrojov spustíš cez `python -m unittest discover -s tests -v`.
- Workflow **Windows EXE** zostaví kontrolný artefakt s EXE a manifestom. Návrh GitHub Release vznikne iba pri manuálnom požiadavku s touto voľbou.
- Na fyzickom Windows 10 a 11 treba overiť zmenu a návrat DNS, UAC, ručný postup v MSIX, dlhší Live Ping a meranie cez Ethernet, Wi‑Fi a VPN. Speed Test používa službu [Cloudflare Speed Test](https://github.com/cloudflare/speedtest). Odporúčania streamu vychádzajú z dokumentácie [OBS](https://obsproject.com/kb/stream-connection-troubleshooting/), [YouTube](https://support.google.com/youtube/answer/2853702), [Kick](https://help.kick.com/en/articles/15159752-settings-and-stream-quality-on-the-kick-go-live-app) a [Twitch](https://help.twitch.tv/s/article/broadcasting-guidelines?language=en_US).

## Oficiálna stránka

[PTGamingSK](https://ptgamingsk.github.io/)

**PTGamingSK – WOLF EDITION**
