# Aplikace Airtame 4.2.0 (není součástí repozitáře)

Pro gen1 dongle (DG1) funguje **stará desktopová aplikace Airtame 4.2.0** (protokol
„enet" přes TCP). Novější verze (4.16.x) s gen1 nekomunikují.

Instalátor `.deb` zde **není přiložen** (proprietární software Airtame). `../provoz/instalace.sh`
ho stáhne sám z oficiální adresy Airtame a ověří jeho otisk:

```
https://downloads.airtame.com/app/latest/linux/Airtame-4.2.0.deb
SHA-256 d0646434418ddcbe439c0faa90c5bac772f83f961533facacc4982f839ef1755
```

Kdyby adresa přestala fungovat, ulož soubor (třeba z web.archive.org) sem jako
`Airtame-4.2.0.deb` a spusť instalaci znovu; otisk musí sedět.
