# Thermodynamic Databases (`data/thermo/`)

All database files and overlays used in `e2seal` are stored here with exact `SHA-256` checksums recorded in every run manifest (`SPEC.md` §5.5, §6.1).

| File | Source | Licence | SHA-256 | Notes |
| --- | --- | --- | --- | --- |
| `phreeqc.dat` | USGS `phreeqc-dev/phreeqc3` (`master/database/phreeqc.dat`) | Public Domain (USGS) | `55aaf30f63935e5d506004a8d856a4148e873bc78c8b0f2daeebcf222f5bb46f` | Standard USGS B-dot/ion-association database with Peng–Robinson and `-Vm`; lacks Mg-carbonate, C-S-H, and trace-metal coverage |
| `llnl.dat` | USGS `phreeqc-dev/phreeqc3` (`master/database/llnl.dat`) | Public Domain (USGS / LLNL) | `1324b807f0f864806fc42df308f6ca7c5e8ce2ed8060d76351452f76beeb819b` | LLNL thermo.com.V8.R6.230 conversion; lacks Peng–Robinson and `-Vm` |
| `PHREEQC_ThermoddemV1.10_15Dec2020.dat` | BRGM Thermoddem V1.10 via USGS `phreeqc-dev/phreeqc3` (`master/database/PHREEQC_ThermoddemV1.10_15Dec2020.dat`) | Public research database (BRGM, Blanc et al. 2012) | `063d44f93713d64798a9b629a91bdd423f57da3783b718b246cda6c403226a03` | Extensive mineral, cement/C-S-H, clay, and trace-element coverage; stock file lacks Peng–Robinson and `-Vm` |
| `thermoddem_hp_co2_overlay.dat` | Project overlay citing `appelo2014`, `neveu2017`, `parkhurst2013` | MIT (`e2seal`) | `dfe2d21a732079883c640b550d09c6f83d2b3cea99f6e6913d8a9c5a4d2c0fe0` | Adds `-use_phreeqc_dha_dhb True`, Peng–Robinson constants (`CO2(g)`, `H2O(g)`), `(CO2)2`, and `-Vm` molar volumes to Thermoddem V1.10 |
